#!/usr/bin/env python3
"""
canlive v2.4 — Statistics Canada 2021 Census Tract Profile (98-401-X2021007) Enricher

Streams the official 2021 Census Profile CT CSV directly from ZIP(s) placed in
`scripts/raw/v24/`, caches extracted CT records under `scripts/raw/v24/ct_housing_2021.json`,
and spatially joins them across all 10 Canadian metros to upgrade:
  - Local CT-level dwelling values (`census_tract_2021`), ground/apartment calibrated
    benchmarks, and CT-spread IQRs for ALL areas without 2026 municipal property
    assessments or Toronto's 158-neighbourhood profile.
  - Local CT-level legal tenure (`ownerPct`/`renterPct`), condominium status (`condoPct`),
    shelter stress (`ownerStressPct`/`renterStressPct`), and structural dwelling mix
    (`freeholdPct`/`apartmentPct`/`highrisePct`/`groundOrientedPct`) across all non-Toronto
    neighbourhoods (while preserving every 2026 municipal assessment price untouched!).
"""

import csv
import glob
import io
import json
import math
import os
import sys
import zipfile

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(SCRIPTS_DIR, '..'))
RAW_DIR = os.path.join(SCRIPTS_DIR, 'raw')
V24_DIR = os.path.join(RAW_DIR, 'v24')
CACHE_PATH = os.path.join(V24_DIR, 'ct_housing_2021.json')

sys.path.insert(0, SCRIPTS_DIR)
import enrich_v14_geo_amenities as v14

TARGET_CIDS = {
    '41': 'st_tot',
    '42': 'st_det',
    '43': 'st_semi',
    '44': 'st_row',
    '45': 'st_dup',
    '46': 'st_apt_lt5',
    '47': 'st_apt_5p',
    '1414': 'ten_tot',
    '1415': 'ten_own',
    '1416': 'ten_rnt',
    '1418': 'cnd_tot',
    '1419': 'cnd_yes',
    '1420': 'cnd_no',
    '1482': 'own_hh',
    '1484': 'own_stress',
    '1488': 'med_val',
    '1489': 'avg_val',
    '1490': 'rnt_hh',
    '1492': 'rnt_stress',
}

METRO_SPECS = [
    ('gta', {'535', '532', '537'}, 'data/gta-real.json', 'data/gta-boundaries.geojson'),
    ('vancouver', {'933'}, 'data/metros/vancouver-real.json', 'data/metros/vancouver-boundaries.geojson'),
    ('montreal', {'462'}, 'data/metros/montreal-real.json', 'data/metros/montreal-boundaries.geojson'),
    ('calgary', {'825'}, 'data/metros/calgary-real.json', 'data/metros/calgary-boundaries.geojson'),
    ('ottawa', {'505'}, 'data/metros/ottawa-real.json', 'data/metros/ottawa-boundaries.geojson'),
    ('halifax', {'205'}, 'data/metros/halifax-real.json', 'data/metros/halifax-boundaries.geojson'),
    ('edmonton', {'835'}, 'data/metros/edmonton-real.json', 'data/metros/edmonton-boundaries.geojson'),
    ('hamilton', {'537'}, 'data/metros/hamilton-real.json', 'data/metros/hamilton-boundaries.geojson'),
    ('quebec', {'421'}, 'data/metros/quebec-real.json', 'data/metros/quebec-boundaries.geojson'),
    ('winnipeg', {'602'}, 'data/metros/winnipeg-real.json', 'data/metros/winnipeg-boundaries.geojson'),
]

MIN_HH = 30
FALLBACK_MAX_KM = 3.5


def _to_float(val):
    if val is None:
        return None
    s = str(val).strip()
    if not s or s in ('...', 'x', 'F', '..'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _round_k(val):
    if val is None or val <= 0:
        return None
    return int(round(float(val) / 1000.0) * 1000)


def _haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(min(1.0, math.sqrt(a)))


def load_ct_centroids():
    by_dguid = {}
    p12 = os.path.join(RAW_DIR, 'v12', 'ct_centroids_2021.json')
    if os.path.exists(p12):
        d12 = json.load(open(p12, encoding='utf-8'))
        for dguid, rec in d12.items():
            by_dguid[dguid] = {
                'ctuid': rec['ctuid'],
                'cma': str(rec['cma']),
                'lat': float(rec['lat']),
                'lng': float(rec['lng']),
            }
    p20 = os.path.join(RAW_DIR, 'v20', 'ct_centroids_v20.json')
    if os.path.exists(p20):
        d20 = json.load(open(p20, encoding='utf-8'))
        for rec in d20:
            dg = rec['dguid']
            by_dguid[dg] = {
                'ctuid': rec['ctuid'],
                'cma': str(rec['cma']),
                'lat': float(rec['lat']),
                'lng': float(rec['lng']),
            }
    return by_dguid


def extract_ct_housing(ct_by_dguid):
    if os.path.exists(CACHE_PATH):
        data = json.load(open(CACHE_PATH, encoding='utf-8'))
        print(f'[1/2] Loaded CT housing cache ({len(data)} tracts)')
        return data

    zips = sorted(glob.glob(os.path.join(V24_DIR, '98-401-X2021007*.zip')))
    if not zips:
        raise FileNotFoundError(f'No 98-401-X2021007*.zip found in {V24_DIR}')

    out = {}
    for zp in zips:
        print(f'[1/2] Streaming {os.path.basename(zp)} ...')
        with zipfile.ZipFile(zp) as z:
            csv_name = next(
                n for n in z.namelist()
                if n.lower().endswith('.csv') and 'csv_data' in n.lower()
            )
            with z.open(csv_name) as f:
                reader = csv.reader(io.TextIOWrapper(f, encoding='latin-1'))
                next(reader)
                matched = 0
                for row in reader:
                    if len(row) < 12:
                        continue
                    dguid = row[1]
                    if dguid not in ct_by_dguid:
                        continue
                    cid = row[8]
                    key = TARGET_CIDS.get(cid)
                    if not key:
                        continue
                    val = _to_float(row[11])
                    if val is None:
                        continue
                    rec = out.get(dguid)
                    if rec is None:
                        rec = {}
                        out[dguid] = rec
                    rec[key] = val
                    matched += 1
                print(f'      matched {matched:,} characteristic rows across {len(out):,} CTs')

    os.makedirs(V24_DIR, exist_ok=True)
    with open(CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump(out, f, separators=(',', ':'))
    print(f'[1/2] Cached {len(out):,} CT records -> {CACHE_PATH}')
    return out


def apply_ct_aggregate_to_area(n, matched_cts, ratio=1.30, skip_toronto=True):
    """Apply aggregated CT housing metrics to one area dict.

    Preserves Toronto's 158-neighbourhood profile and preserves ALL
    2026 municipal property assessment prices untouched.
    Returns (updated_attrs: bool, updated_price: bool).
    """
    if skip_toronto and n.get('region') == 'Toronto':
        return (False, False)
    if not matched_cts:
        return (False, False)

    c = n.setdefault('census', {})
    h = n.setdefault('housing', {})
    ev = h.setdefault('evidence', {})

    updated_attrs = False
    updated_price = False

    # 1. Tenure (use ten_own + ten_rnt denominator so StatCan base-5 rounding never pushes sum != 100%)
    ten_own = sum(r.get('ten_own', 0) for r in matched_cts)
    ten_rnt = sum(r.get('ten_rnt', 0) for r in matched_cts)
    ten_denom = ten_own + ten_rnt
    if ten_denom >= MIN_HH:
        own_pct = round((ten_own / ten_denom) * 100.0, 1)
        c['ownerPct'] = own_pct
        c['renterPct'] = round(100.0 - own_pct, 1)
        h['tenureScope'] = 'census_tract'
        updated_attrs = True

    # 2. Condominium status (use cnd_yes + cnd_no denominator)
    cnd_yes = sum(r.get('cnd_yes', 0) for r in matched_cts)
    cnd_no = sum(r.get('cnd_no', 0) for r in matched_cts)
    cnd_denom = cnd_yes + cnd_no
    if cnd_denom >= MIN_HH:
        cnd_pct = round((cnd_yes / cnd_denom) * 100.0, 1)
        c['condoPct'] = cnd_pct
        c['nonCondoPct'] = round(100.0 - cnd_pct, 1)
        h['condoScope'] = 'census_tract'
        updated_attrs = True

    # 3. Structural dwelling mix (use st_grd + st_apt denominator)
    st_grd = sum(r.get('st_det', 0) + r.get('st_semi', 0) + r.get('st_row', 0) for r in matched_cts)
    st_apt = sum(r.get('st_dup', 0) + r.get('st_apt_lt5', 0) + r.get('st_apt_5p', 0) for r in matched_cts)
    st_hi = sum(r.get('st_apt_5p', 0) for r in matched_cts)
    st_denom = st_grd + st_apt
    if st_denom >= MIN_HH:
        grd_pct = round((st_grd / st_denom) * 100.0, 1)
        apt_pct = round(100.0 - grd_pct, 1)
        hi_pct = round(min(apt_pct, (st_hi / st_denom) * 100.0), 1)
        c['freeholdPct'] = grd_pct
        c['groundOrientedPct'] = grd_pct
        c['apartmentPct'] = apt_pct
        c['highrisePct'] = hi_pct
        if c.get('ownerPct') is not None:
            c['ownerGroundOrientedPct'] = round(c['ownerPct'] * grd_pct / 100.0, 1)
            c['ownerApartmentPct'] = round(c['ownerPct'] * apt_pct / 100.0, 1)
        updated_attrs = True

    # 4. Shelter stress (owner-hh & tenant-hh weighted)
    own_sw = sum(r['own_hh'] for r in matched_cts if r.get('own_hh', 0) > 0 and r.get('own_stress') is not None)
    if own_sw >= MIN_HH:
        own_st = sum(r['own_hh'] * r['own_stress'] for r in matched_cts if r.get('own_hh', 0) > 0 and r.get('own_stress') is not None)
        c['ownerStressPct'] = round(own_st / own_sw, 1)
        updated_attrs = True

    rnt_sw = sum(r['rnt_hh'] for r in matched_cts if r.get('rnt_hh', 0) > 0 and r.get('rnt_stress') is not None)
    if rnt_sw >= MIN_HH:
        rnt_st = sum(r['rnt_hh'] * r['rnt_stress'] for r in matched_cts if r.get('rnt_hh', 0) > 0 and r.get('rnt_stress') is not None)
        c['renterStressPct'] = round(rnt_st / rnt_sw, 1)
        updated_attrs = True

    # 5. Local CT dwelling values — NEVER overwrite 2026 municipal assessments!
    if h.get('dwellingValueScope') != 'neighbourhood_assessment_2026':
        val_rows = []
        for r in matched_cts:
            w = r.get('own_hh', 0)
            v = r.get('med_val') or r.get('avg_val')
            if w > 0 and v and v >= 50000:
                val_rows.append((w, float(v)))
        tot_w = sum(w for w, _ in val_rows)
        if tot_w >= MIN_HH:
            med_val = _round_k(sum(w * v for w, v in val_rows) / tot_w)
            if med_val and med_val >= 50000:
                c['medianDwellingValue'] = med_val

                # Structure-calibrated ground/apartment benchmarks from local CT shares & metro ratio
                grd_share = max(0.0, min(1.0, float(c.get('freeholdPct') or 50.0) / 100.0))
                apt_share = max(0.0, min(1.0, float(c.get('apartmentPct') or 50.0) / 100.0))
                denom = max(0.25, apt_share + grd_share * ratio)
                apt_clamped = max(0.55 * med_val, min(float(med_val), med_val / denom))
                grd_clamped = max(float(med_val), min(1.65 * med_val, apt_clamped * ratio))
                c['medianApartmentValue'] = _round_k(apt_clamped)
                c['medianGroundOrientedValue'] = _round_k(grd_clamped)

                if c.get('medianIncome'):
                    c['priceToIncome'] = round(med_val / float(c['medianIncome']), 1)

                # Monotonic CT-spread IQR when >= 3 CTs with distinct values exist
                raw_vals = sorted(_round_k(v) for _, v in val_rows if _round_k(v))
                if len(set(raw_vals)) >= 3:
                    p25 = min(med_val, raw_vals[len(raw_vals) // 4])
                    p75 = max(med_val, raw_vals[(len(raw_vals) * 3) // 4])
                    h['priceRange'] = {'p25': int(p25), 'p75': int(p75)}

                h['dwellingValueScope'] = 'census_tract_2021'
                h['priceYear'] = 2021
                h['priceSource'] = 'StatCan 2021 Census Profile CT (98-401-X2021007)'
                ev['price'] = 'census_tract_2021'
                h['ctCountPrice'] = len(val_rows)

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
                updated_price = True

    return (updated_attrs, updated_price)


def enrich_metro(metro_id, cmas, data_rel, geo_rel, ct_by_dguid, ct_housing):
    data_path = os.path.join(ROOT, data_rel)
    geo_path = os.path.join(ROOT, geo_rel)
    data = json.load(open(data_path, encoding='utf-8'))
    geo = json.load(open(geo_path, encoding='utf-8'))

    # Compute metro baseline ground-to-apartment ratio from existing CSD/CMA values
    ratios = []
    for n in data['neighbourhoods']:
        g = (n.get('census') or {}).get('medianGroundOrientedValue')
        a = (n.get('census') or {}).get('medianApartmentValue')
        if g and a and a > 0 and 1.05 <= (g / a) <= 2.2:
            ratios.append(g / a)
    metro_ratio = sorted(ratios)[len(ratios) // 2] if ratios else 1.30

    # Filter CTs belonging to this metro's CMA(s)
    metro_cts = [
        (meta['lat'], meta['lng'], ct_housing[dg])
        for dg, meta in ct_by_dguid.items()
        if meta['cma'] in cmas and dg in ct_housing
    ]

    # Build polygon spatial index
    polys = {}
    for ft in geo['features']:
        parts = v14.geom_to_parts(ft['geometry'])
        if not parts:
            continue
        bbox = (
            min(b[0] for b, _ in parts),
            min(b[1] for b, _ in parts),
            max(b[2] for b, _ in parts),
            max(b[3] for b, _ in parts),
        )
        polys[ft['properties']['id']] = (bbox, parts)

    assigned = {n['id']: [] for n in data['neighbourhoods']}
    for lat, lng, rec in metro_cts:
        for aid, (bbox, parts) in polys.items():
            if bbox[0] <= lng <= bbox[2] and bbox[1] <= lat <= bbox[3]:
                if v14.point_in_geom(lng, lat, parts):
                    assigned[aid].append(rec)
                    break

    # Nearest-centroid fallback (<= 3.5 km) for tiny polygons containing 0 CT centroids
    for n in data['neighbourhoods']:
        if assigned[n['id']]:
            continue
        best = None
        best_d = FALLBACK_MAX_KM
        for lat, lng, rec in metro_cts:
            d = _haversine_km(n['lat'], n['lng'], lat, lng)
            if d < best_d:
                best_d = d
                best = rec
        if best is not None:
            assigned[n['id']].append(best)

    n_attrs = 0
    n_price = 0
    for n in data['neighbourhoods']:
        ua, up = apply_ct_aggregate_to_area(n, assigned[n['id']], ratio=metro_ratio, skip_toronto=(metro_id == 'gta'))
        if ua:
            n_attrs += 1
        if up:
            n_price += 1

    meta_sources = data.setdefault('meta', {}).setdefault('sources', [])
    src_name = 'Statistics Canada 2021 Census Profile — Census Tracts (98-401-X2021007)'
    if n_price > 0 and not any('98-401-X2021007' in (s.get('name') or '') for s in meta_sources):
        meta_sources.append({
            'category': 'Housing (CT)',
            'name': src_name,
            'period': '2021 Census',
            'url': 'https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/details/download-telecharger.cfm?Lang=E',
        })

    with open(data_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))

    non_assess = sum(
        1 for n in data['neighbourhoods']
        if not (metro_id == 'gta' and n.get('region') == 'Toronto')
        and (n.get('housing') or {}).get('dwellingValueScope') != 'neighbourhood_assessment_2026'
    )
    distinct_all = len({n['census'].get('medianDwellingValue') for n in data['neighbourhoods'] if n['census'].get('medianDwellingValue')})
    hi_conf = sum(1 for n in data['neighbourhoods'] if (n.get('housing') or {}).get('confidence') == 'high')
    print(
        f'  {metro_id:10s}: attrs={n_attrs:3d} price_ct={n_price:3d} '
        f'(non2026_left={non_assess:3d}) distinct_price={distinct_all:3d} high_conf={hi_conf:3d} ratio={metro_ratio:.2f}'
    )
    return n_attrs, n_price


def main():
    ct_by_dguid = load_ct_centroids()
    print(f'[1/2] Loaded {len(ct_by_dguid):,} CT centroids')
    ct_housing = extract_ct_housing(ct_by_dguid)
    print('[2/2] Joining CT housing profile across all 10 metros ...')
    tot_a = 0
    tot_p = 0
    for metro_id, cmas, data_rel, geo_rel in METRO_SPECS:
        a, p = enrich_metro(metro_id, cmas, data_rel, geo_rel, ct_by_dguid, ct_housing)
        tot_a += a
        tot_p += p
    print(f'Done: updated attrs={tot_a}, updated CT prices={tot_p}')


if __name__ == '__main__':
    main()
