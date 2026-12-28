#!/usr/bin/env python3
"""
canlive v2.2 — Local 2026 Property-Specific Municipal Assessments Enricher

Queries official open-government municipal property assessment rolls (Socrata
SoQL / OpenDataSoft aggregate APIs — zero full-roll multi-hundred-MB downloads),
caches aggregates under scripts/raw/v22/, and updates neighbourhood-level
purchase price benchmarks (`medianDwellingValue`, `medianGroundOrientedValue`,
`medianApartmentValue`, `priceToIncome`, `priceSamples`, `priceRange`) across:
  - Calgary   (4bsw-nn7w, 2026 roll — ground vs. condo)
  - Edmonton  (q7d6-ambg, 2026 roll — suite/condo vs. non-suite/ground)
  - Winnipeg  (d4mq-wa44, 2026 roll — residential ground vs. CNAPT condo)
  - Vancouver (property-tax-report, 2026 roll — LAND vs. STRATA with P25/P50/P75,
               spatially joined via property-parcel-polygons to 22 Local Areas)

Enforces a minimum sample threshold (MIN_PARCELS = 5) so tiny industrial or
park parcels never overwrite valid prices or fabricate misleading medians.
"""

import json
import os
import re
import subprocess
import sys
import time
import urllib.parse
from collections import defaultdict

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(SCRIPTS_DIR, '..'))
RAW_DIR = os.path.join(SCRIPTS_DIR, 'raw')
V22_DIR = os.path.join(RAW_DIR, 'v22')

sys.path.insert(0, SCRIPTS_DIR)
import enrich_v21_accuracy as v21

MIN_PARCELS = 5


def norm_area_name(name):
    if not name:
        return ''
    s = str(name).upper().strip()
    s = s.replace('\u2019', "'").replace('\u2018', "'")
    s = s.replace('\u2013', '-').replace('\u2014', '-')
    s = re.sub(r'[^A-Z0-9]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip()


def _curl_json(url, params=None, retries=3):
    if params:
        qs = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
        full_url = f'{url}?{qs}'
    else:
        full_url = url
    last_err = None
    for attempt in range(retries):
        try:
            out = subprocess.check_output(
                ['curl', '-sS', '--max-time', '45', '-H', 'Accept: application/json', full_url],
                text=True,
            )
            data = json.loads(out)
            if isinstance(data, dict) and data.get('error'):
                raise RuntimeError(f'API error: {data}')
            return data
        except Exception as err:
            last_err = err
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f'Failed fetching {full_url}: {last_err}')


def _round_k(val):
    if val is None:
        return None
    v = float(val)
    if v <= 0:
        return None
    return int(round(v / 1000.0) * 1000)


# ---------------------------------------------------------------------------
# Socrata SoQL fetchers (Calgary, Edmonton, Winnipeg)
# ---------------------------------------------------------------------------

def _fetch_socrata_three_buckets(url, group_col, val_col, where_all, where_ground, where_condo):
    def run_bucket(where_clause):
        rows = _curl_json(url, {
            '$select': f'{group_col} as area, count(*) as cnt, median({val_col}) as med',
            '$where': where_clause,
            '$group': group_col,
            '$limit': '2000',
        })
        out = {}
        for r in rows:
            nm = r.get('area')
            if not nm:
                continue
            key = norm_area_name(nm)
            try:
                cnt = int(float(r.get('cnt') or 0))
                med = float(r.get('med')) if r.get('med') is not None else None
            except ValueError:
                continue
            if cnt > 0 and med and med > 0:
                out[key] = {'rawName': nm, 'count': cnt, 'median': int(round(med))}
        return out

    b_all = run_bucket(where_all)
    b_ground = run_bucket(where_ground)
    b_condo = run_bucket(where_condo)

    merged = {}
    for k in set(b_all) | set(b_ground) | set(b_condo):
        merged[k] = {
            'all': b_all.get(k),
            'ground': b_ground.get(k),
            'condo': b_condo.get(k),
        }
    return merged


def load_or_fetch_calgary():
    cache = os.path.join(V22_DIR, 'assessments_calgary.json')
    if os.path.isfile(cache):
        return json.load(open(cache, encoding='utf-8'))
    print('  [fetch] Calgary 2026 Property Assessments (4bsw-nn7w)...')
    url = 'https://data.calgary.ca/resource/4bsw-nn7w.json'
    data = _fetch_socrata_three_buckets(
        url, 'comm_name', 'assessed_value',
        "assessment_class='RE' AND sub_property_use IN ('R110','R120','R401','R402','R201','R202','R301','R302') AND assessed_value > 50000",
        "assessment_class='RE' AND sub_property_use IN ('R110','R120','R401','R402') AND assessed_value > 50000",
        "assessment_class='RE' AND sub_property_use IN ('R201','R202','R301','R302') AND assessed_value > 50000",
    )
    os.makedirs(V22_DIR, exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    print(f'          saved {len(data)} Calgary communities')
    return data


def load_or_fetch_edmonton():
    cache = os.path.join(V22_DIR, 'assessments_edmonton.json')
    if os.path.isfile(cache):
        return json.load(open(cache, encoding='utf-8'))
    print('  [fetch] Edmonton 2026 Property Assessments (q7d6-ambg)...')
    url = 'https://data.edmonton.ca/resource/q7d6-ambg.json'
    data = _fetch_socrata_three_buckets(
        url, 'neighbourhood_id', 'assessed_value',
        "tax_class='Residential' AND assessed_value > 50000",
        "tax_class='Residential' AND suite IS NULL AND assessed_value > 50000",
        "tax_class='Residential' AND suite IS NOT NULL AND assessed_value > 50000",
    )
    os.makedirs(V22_DIR, exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    print(f'          saved {len(data)} Edmonton neighbourhoods (by neighbourhood_id)')
    return data


def fix_edmonton_names():
    """Replace numeric Edmonton neighbourhood codes ('2260') with official names ('Evansdale')."""
    src_path = os.path.join(RAW_DIR, 'v20', 'edmonton_neighbourhoods.geojson')
    if not os.path.isfile(src_path):
        return 0
    src_fc = json.load(open(src_path, encoding='utf-8'))
    code_to_name = {}
    for f in src_fc.get('features', []):
        p = f.get('properties') or {}
        code = str(p.get('neighbourh') or '').strip()
        nm = str(p.get('descriptiv') or '').strip()
        if code and nm:
            code_to_name[code] = nm

    rpath = os.path.join(ROOT, 'data', 'metros', 'edmonton-real.json')
    gpath = os.path.join(ROOT, 'data', 'metros', 'edmonton-boundaries.geojson')
    rdata = json.load(open(rpath, encoding='utf-8'))
    gdata = json.load(open(gpath, encoding='utf-8'))

    fixed = 0
    for n in rdata['neighbourhoods']:
        code = n['id'].replace('yeg-', '')
        real_name = code_to_name.get(code)
        if real_name and n.get('name') != real_name:
            n['name'] = real_name
            fixed += 1
    for f in gdata['features']:
        p = f.get('properties') or {}
        code = str(p.get('id') or '').replace('yeg-', '')
        if code in code_to_name:
            p['name'] = code_to_name[code]

    # Update quickPicks to valid official names
    avail = {n['name'] for n in rdata['neighbourhoods']}
    picks = [nm for nm in ['Downtown', 'Garneau', 'Strathcona', 'Wîhkwêntôwin', 'Oliver', 'Glenora', 'Ritchie', 'Westmount', 'Crestwood', 'Bonnie Doon', 'Terasar'] if nm in avail][:6]
    if picks:
        rdata.setdefault('meta', {})['quickPicks'] = picks

    if fixed:
        with open(rpath, 'w', encoding='utf-8') as f:
            json.dump(rdata, f, separators=(',', ':'), ensure_ascii=False)
        with open(gpath, 'w', encoding='utf-8') as f:
            json.dump(gdata, f, separators=(',', ':'), ensure_ascii=False)
    print(f'  [edmonton  ] fixed {fixed} numeric codes -> official neighbourhood names (quickPicks={picks[:4]})')
    return fixed


def load_or_fetch_winnipeg():
    cache = os.path.join(V22_DIR, 'assessments_winnipeg.json')
    if os.path.isfile(cache):
        return json.load(open(cache, encoding='utf-8'))
    print('  [fetch] Winnipeg 2026 Assessment Parcels (d4mq-wa44)...')
    url = 'https://data.winnipeg.ca/resource/d4mq-wa44.json'
    ground_codes = "('RESSD - DETACHED SINGLE DWELLING','RESSS - SIDE BY SIDE','RESRH - ROW HOUSING','RESDU - DUPLEX','CNRES - CONDO RESIDENTIAL')"
    all_codes = "('RESSD - DETACHED SINGLE DWELLING','RESSS - SIDE BY SIDE','RESRH - ROW HOUSING','RESDU - DUPLEX','CNRES - CONDO RESIDENTIAL','CNAPT - CONDO APARTMENT')"
    data = _fetch_socrata_three_buckets(
        url, 'neighbourhood_area', 'total_assessed_value',
        f"property_use_code IN {all_codes} AND total_assessed_value > 50000",
        f"property_use_code IN {ground_codes} AND total_assessed_value > 50000",
        "property_use_code='CNAPT - CONDO APARTMENT' AND total_assessed_value > 50000",
    )
    os.makedirs(V22_DIR, exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))
    print(f'          saved {len(data)} Winnipeg neighbourhoods')
    return data


# ---------------------------------------------------------------------------
# City of Vancouver OpenDataSoft fetcher (P25/P50/P75 + parcel PIP mapping)
# ---------------------------------------------------------------------------

def load_or_fetch_vancouver():
    cache = os.path.join(V22_DIR, 'assessments_vancouver.json')
    if os.path.isfile(cache):
        return json.load(open(cache, encoding='utf-8'))
    print('  [fetch] Vancouver 2026 Property Tax Report + Local Area PIP join...')
    tax_url = 'https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/property-tax-report/records'
    parcel_url = 'https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/property-parcel-polygons/records'

    # 1. Fetch P25 / P50 / P75 aggregates by neighbourhood_code and legal_type
    # Include Comprehensive Development (CD-1) for STRATA condos (Downtown, Yaletown, Coal Harbour, False Creek)
    # while keeping LAND parcels restricted to Residential zones so commercial/industrial towers don't skew medians.
    agg_resp = _curl_json(tax_url, {
        'select': 'neighbourhood_code,legal_type,count(*) as cnt,'
                  'percentile(current_land_value + current_improvement_value, 25) as p25,'
                  'percentile(current_land_value + current_improvement_value, 50) as p50,'
                  'percentile(current_land_value + current_improvement_value, 75) as p75',
        'where': "report_year='2026' AND ("
                 "(legal_type='STRATA' AND (zoning_classification like '%Residential%' OR zoning_classification like '%Comprehensive%') AND (current_land_value + current_improvement_value) >= 150000 AND (current_land_value + current_improvement_value) <= 5000000) "
                 "OR (legal_type='LAND' AND zoning_classification like '%Residential%' AND (current_land_value + current_improvement_value) >= 150000 AND (current_land_value + current_improvement_value) <= 10000000)"
                 ")",
        'group_by': 'neighbourhood_code,legal_type',
        'limit': '100',
    })
    by_code = defaultdict(dict)
    for r in agg_resp.get('results', []):
        code = str(r.get('neighbourhood_code') or '').strip()
        lt = str(r.get('legal_type') or '').strip().upper()
        if not code or lt not in ('LAND', 'STRATA'):
            continue
        cnt = int(r.get('cnt') or 0)
        if cnt <= 0:
            continue
        by_code[code][lt] = {
            'count': cnt,
            'p25': int(round(float(r['p25']))) if r.get('p25') is not None else None,
            'median': int(round(float(r['p50']))) if r.get('p50') is not None else None,
            'p75': int(round(float(r['p75']))) if r.get('p75') is not None else None,
        }

    # 2. Load the 22 City of Vancouver Local Area polygons
    van_geo = json.load(open(os.path.join(ROOT, 'data', 'metros', 'vancouver-boundaries.geojson'), encoding='utf-8'))
    local_polys = []
    for f in van_geo['features']:
        p = f.get('properties') or {}
        if p.get('region') != 'Vancouver' or p.get('geoLevel') != 'Neighbourhood':
            continue
        geom = f.get('geometry')
        if geom:
            local_polys.append((p['id'], p.get('name', p['id']), geom, v21._geom_bbox(geom)))

    # 3. Map each neighbourhood_code -> Local Area using up to 15 sample land_coordinates per code
    code_to_local = {}
    for code in sorted(by_code.keys()):
        samp = _curl_json(tax_url, {
            'select': 'land_coordinate',
            'where': f"report_year='2026' AND neighbourhood_code='{code}' AND land_coordinate IS NOT NULL",
            'limit': '25',
        })
        coords = list({str(r['land_coordinate']).strip() for r in samp.get('results', []) if r.get('land_coordinate')})[:15]
        if not coords:
            continue
        in_list = ','.join(f"'{c}'" for c in coords)
        parc = _curl_json(parcel_url, {
            'select': 'tax_coord,geo_point_2d',
            'where': f'tax_coord IN ({in_list})',
            'limit': '25',
        })
        votes = defaultdict(int)
        for pr in parc.get('results', []):
            gp = pr.get('geo_point_2d')
            if not gp:
                continue
            lon, lat = float(gp['lon']), float(gp['lat'])
            for lid, _nm, geom, bbox in local_polys:
                if v21._geom_pip(lon, lat, geom, bbox):
                    votes[lid] += 1
                    break
        if votes:
            winner = max(votes.items(), key=lambda kv: kv[1])[0]
            code_to_local[code] = winner

    # 4. Aggregate codes into Local Area buckets (parcel-count weighted)
    local_buckets = defaultdict(lambda: {'LAND': [], 'STRATA': []})
    for code, data in by_code.items():
        lid = code_to_local.get(code)
        if not lid:
            continue
        for lt in ('LAND', 'STRATA'):
            if lt in data:
                local_buckets[lid][lt].append(data[lt])

    def w_agg(items):
        if not items:
            return None
        tot = sum(x['count'] for x in items)
        if tot <= 0:
            return None
        med = int(round(sum(x['count'] * x['median'] for x in items if x['median']) / sum(x['count'] for x in items if x['median'])))
        p25s = [x for x in items if x['p25']]
        p75s = [x for x in items if x['p75']]
        p25 = int(round(sum(x['count'] * x['p25'] for x in p25s) / sum(x['count'] for x in p25s))) if p25s else None
        p75 = int(round(sum(x['count'] * x['p75'] for x in p75s) / sum(x['count'] for x in p75s))) if p75s else None
        return {'count': tot, 'median': med, 'p25': p25, 'p75': p75}

    out = {}
    for lid, b in local_buckets.items():
        grd = w_agg(b['LAND'])
        cnd = w_agg(b['STRATA'])
        both = w_agg(b['LAND'] + b['STRATA'])
        out[lid] = {'all': both, 'ground': grd, 'condo': cnd}

    payload = {'codeToLocalArea': code_to_local, 'byLocalAreaId': out}
    os.makedirs(V22_DIR, exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(payload, f, separators=(',', ':'))
    print(f'          mapped {len(code_to_local)}/{len(by_code)} Vancouver codes -> {len(out)} Local Areas')
    return payload


# ---------------------------------------------------------------------------
# Strict record application (unit-testable)
# ---------------------------------------------------------------------------

def apply_assessment_record(n, rec, source_label, min_parcels=MIN_PARCELS):
    """Apply a 2026 municipal assessment aggregate record to an area dict.

    Returns True if applied (all.count >= min_parcels), False otherwise.
    Never fabricates condo/ground values from flat citywide constants.
    """
    if not rec:
        return False
    b_all = rec.get('all')
    if not b_all or (b_all.get('count') or 0) < min_parcels or not b_all.get('median'):
        return False

    c = n.setdefault('census', {})
    h = n.setdefault('housing', {})

    med_all = _round_k(b_all['median'])
    if not med_all:
        return False

    b_grd = rec.get('ground')
    b_cnd = rec.get('condo')
    grd_ok = bool(b_grd and (b_grd.get('count') or 0) >= min_parcels and b_grd.get('median'))
    cnd_ok = bool(b_cnd and (b_cnd.get('count') or 0) >= min_parcels and b_cnd.get('median'))

    c['medianDwellingValue'] = med_all
    c['medianGroundOrientedValue'] = _round_k(b_grd['median']) if grd_ok else None
    c['medianApartmentValue'] = _round_k(b_cnd['median']) if cnd_ok else None
    if c.get('medianIncome'):
        c['priceToIncome'] = round(med_all / c['medianIncome'], 1)

    h['dwellingValueScope'] = 'neighbourhood_assessment_2026'
    h['priceYear'] = 2026
    h['priceSource'] = source_label
    h['priceSamples'] = {
        'all': int(b_all['count']),
        'ground': int(b_grd['count']) if b_grd else 0,
        'condo': int(b_cnd['count']) if b_cnd else 0,
    }
    if b_all.get('p25') and b_all.get('p75'):
        h['priceRange'] = {'p25': _round_k(b_all['p25']), 'p75': _round_k(b_all['p75'])}
    if grd_ok and b_grd.get('p25') and b_grd.get('p75'):
        h['groundPriceRange'] = {'p25': _round_k(b_grd['p25']), 'p75': _round_k(b_grd['p75'])}
    if cnd_ok and b_cnd.get('p25') and b_cnd.get('p75'):
        h['condoPriceRange'] = {'p25': _round_k(b_cnd['p25']), 'p75': _round_k(b_cnd['p75'])}

    ev = h.setdefault('evidence', {})
    ev['price'] = 'neighbourhood_assessment_2026'

    inc_scope = h.get('incomeScope') or 'municipality'
    rent_scope = h.get('rentScope') or 'cma'
    q2 = (h.get('rentQuality') or {}).get('br2')
    r2_st = (h.get('rentStatus') or {}).get('br2')
    if (
        rent_scope == 'zone'
        and r2_st == 'observed'
        and q2 in ('a', 'b')
        and inc_scope in ('neighbourhood', 'census_tract')
    ):
        h['confidence'] = 'high'
    elif inc_scope in ('neighbourhood', 'census_tract'):
        h['confidence'] = 'medium'
    else:
        h['confidence'] = 'low'

    return True


def enrich_metro_json(metro_id, lookup, source_label, portal_url, match_by='name'):
    rel = f'data/metros/{metro_id}-real.json'
    path = os.path.join(ROOT, rel)
    data = json.load(open(path, encoding='utf-8'))
    applied = 0
    ground_set = set()
    condo_set = set()
    all_set = set()
    for n in data['neighbourhoods']:
        if match_by == 'id':
            rec = lookup.get(n['id'])
        elif match_by == 'edmonton_code':
            rec = lookup.get(norm_area_name(n['id'].replace('yeg-', '')))
        else:
            rec = lookup.get(norm_area_name(n['name']))
        if apply_assessment_record(n, rec, source_label):
            applied += 1
        all_set.add(n['census'].get('medianDwellingValue'))
        if n['census'].get('medianGroundOrientedValue') is not None:
            ground_set.add(n['census']['medianGroundOrientedValue'])
        if n['census'].get('medianApartmentValue') is not None:
            condo_set.add(n['census']['medianApartmentValue'])

    sources = data.get('meta', {}).get('sources', [])
    kept = [s for s in sources if s.get('category') != 'Municipal Property Assessments (v2.2)']
    kept.append({
        'category': 'Municipal Property Assessments (v2.2)',
        'name': source_label,
        'period': '2026 Roll',
        'url': portal_url,
    })
    data['meta']['sources'] = kept

    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

    print(
        f'  [{metro_id:<10}] applied={applied:>3}/{len(data["neighbourhoods"]):>3} | '
        f'distinct: all={len(all_set):>3} ground={len(ground_set):>3} condo={len(condo_set):>3}'
    )
    return applied


def main():
    print('=== v2.2 Local 2026 Municipal Property Assessments ===')
    cal = load_or_fetch_calgary()
    enrich_metro_json(
        'calgary', cal,
        'City of Calgary 2026 Property Assessments (4bsw-nn7w, OGL-Calgary)',
        'https://data.calgary.ca/Government/Current-Year-Property-Assessments-Parcel-/4bsw-nn7w',
        match_by='name',
    )

    fix_edmonton_names()
    edm = load_or_fetch_edmonton()
    enrich_metro_json(
        'edmonton', edm,
        'City of Edmonton 2026 Property Assessment Data (q7d6-ambg)',
        'https://data.edmonton.ca/City-Administration/Property-Assessment-Data-Current-Calendar-Year-/q7d6-ambg',
        match_by='edmonton_code',
    )

    wpg = load_or_fetch_winnipeg()
    enrich_metro_json(
        'winnipeg', wpg,
        'City of Winnipeg 2026 Assessment Parcels (d4mq-wa44, OGL-Winnipeg)',
        'https://data.winnipeg.ca/Assessment-Taxation-Corporate/Assessment-Parcels/d4mq-wa44',
        match_by='name',
    )

    van = load_or_fetch_vancouver()
    enrich_metro_json(
        'vancouver', van['byLocalAreaId'],
        'City of Vancouver 2026 Property Tax Report (OpenDataSoft, OGL-Vancouver)',
        'https://opendata.vancouver.ca/explore/dataset/property-tax-report/',
        match_by='id',
    )
    print('v2.2 property assessments enrichment complete.')


if __name__ == '__main__':
    main()
