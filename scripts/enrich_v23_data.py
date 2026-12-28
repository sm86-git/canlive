#!/usr/bin/env python3
"""
canlive v2.3 — Local Open-Data Assessments, Toronto Structure Calibration & Québec Parks GIS

Enriches committed metro datasets with:
  1. Halifax (16 HRM Districts): 2026 parcel assessments via ArcGIS FeatureServer
     (HRM_Parcel_Polygon_with_Accounts, simplified polygon intersection, P25/P50/P75).
  2. Montréal (19 City Boroughs): 2026 residential general tax-roll assessments
     (Données Montréal CKAN `taxes-municipales`, `q='2026 B00'`, exact P25/P50/P75).
     Leaves the 15 demerged island cities untouched at their CSD/CMA benchmarks.
  3. Toronto (158 Neighbourhoods): calibrates local ground-oriented and multi-unit
     apartment values from each neighbourhood's observed 2021 Census median dwelling
     value, local structural shares, and StatCan 98-10-0257's official Toronto ratio
     (`R = 817000 / 628000`). Keeps vintage honestly labelled `neighbourhood_census_2021`.
  4. Québec City (35 Quartiers): public parks & green-space polygon GIS from Ville de
     Québec's `vdq-schemagrandeaffectation.geojson` (`AFFECTATION == 'Parc et espace vert'`).

Caches raw API aggregates and GeoJSON under scripts/raw/v23/ (gitignored).
"""

import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.parse

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(SCRIPTS_DIR, '..'))
RAW_DIR = os.path.join(SCRIPTS_DIR, 'raw')
V23_DIR = os.path.join(RAW_DIR, 'v23')

sys.path.insert(0, SCRIPTS_DIR)
import enrich_v14_geo_amenities as v14
import enrich_v22_assessments as v22

MIN_PARCELS = 5
TORONTO_GROUND_TO_APT_RATIO = 817000.0 / 628000.0

HFX_PARCEL_URL = (
    'https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/'
    'HRM_Parcel_Polygon_with_Accounts/FeatureServer/0/query'
)
MTL_CKAN_PACKAGE_URL = 'https://donnees.montreal.ca/api/3/action/package_show?id=taxes-municipales'
MTL_CKAN_DATASTORE_URL = 'https://donnees.montreal.ca/api/3/action/datastore_search'
QC_LANDUSE_URL = (
    'https://www.donneesquebec.ca/recherche/dataset/'
    'ec849ced-33e2-48b2-870f-892fb303d7a8/resource/'
    'a77c7f07-4e7c-43ab-b848-fd146cc751b4/download/'
    'vdq-schemagrandeaffectation.geojson'
)


def _norm_ascii(s):
    if not s:
        return ''
    s = unicodedata.normalize('NFKD', str(s)).encode('ascii', 'ignore').decode('ascii')
    s = s.lower().strip()
    s = s.replace("'", ' ').replace('-', ' ').replace('–', ' ').replace('—', ' ')
    return re.sub(r'\s+', ' ', s).strip()


def _curl_json(url, params=None, retries=3, timeout=45, use_post=False):
    last_err = None
    for attempt in range(retries):
        try:
            if use_post and params:
                body = urllib.parse.urlencode(params, quote_via=urllib.parse.quote)
                out = subprocess.check_output(
                    ['curl', '-sS', '--max-time', str(timeout), '-H', 'Accept: application/json',
                     '-H', 'Content-Type: application/x-www-form-urlencoded',
                     '--data-binary', body, url],
                    text=True,
                )
            else:
                full_url = f'{url}?{urllib.parse.urlencode(params, quote_via=urllib.parse.quote)}' if params else url
                out = subprocess.check_output(
                    ['curl', '-sS', '--max-time', str(timeout), '-H', 'Accept: application/json', full_url],
                    text=True,
                )
            data = json.loads(out)
            if isinstance(data, dict) and data.get('error'):
                raise RuntimeError(f'API error: {data["error"]}')
            return data
        except Exception as err:
            last_err = err
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f'Failed fetching {url[:140]}: {last_err}')


def _round_k(val):
    if val is None or val <= 0:
        return None
    return int(round(float(val) / 1000.0) * 1000)


# ---------------------------------------------------------------------------
# 1. Halifax (16 HRM Districts) — ArcGIS 2026 Property Assessments
# ---------------------------------------------------------------------------

def _simplify_ring_stride(ring, max_pts=40):
    if not ring:
        return []
    pts = list(ring)
    if len(pts) > max_pts:
        step = max(1, len(pts) // max_pts)
        pts = pts[::step]
        if pts[-1] != ring[-1]:
            pts.append(ring[-1])
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    return [[round(p[0], 5), round(p[1], 5)] for p in pts]


def _geom_to_esri_polygon(geom):
    gtype = geom.get('type')
    coords = geom.get('coordinates') or []
    rings = []
    if gtype == 'Polygon' and coords:
        rings.append(_simplify_ring_stride(coords[0]))
    elif gtype == 'MultiPolygon':
        # Keep the largest rings up to 4 parts so URL stays compact
        parts = sorted([p[0] for p in coords if p], key=len, reverse=True)[:4]
        for r in parts:
            rings.append(_simplify_ring_stride(r, max_pts=28))
    return {'rings': rings, 'spatialReference': {'wkid': 4326}}


def _fetch_halifax_district(geom):
    esri_poly = json.dumps(_geom_to_esri_polygon(geom), separators=(',', ':'))
    where = 'ASSESSMENT>50000 AND ASSESSMENT<5000000'
    base = {
        'where': where,
        'geometry': esri_poly,
        'geometryType': 'esriGeometryPolygon',
        'inSR': '4326',
        'spatialRel': 'esriSpatialRelIntersects',
        'returnGeometry': 'false',
        'f': 'json',
    }
    cnt_res = _curl_json(HFX_PARCEL_URL, {**base, 'returnCountOnly': 'true'}, timeout=45, use_post=True)
    cnt = int(cnt_res.get('count') or 0)
    if cnt < MIN_PARCELS:
        # Fallback to bounding envelope if complex polygon failed silently
        parts = v14.geom_to_parts(geom)
        if not parts:
            return None
        minx = min(b[0] for b, _ in parts)
        miny = min(b[1] for b, _ in parts)
        maxx = max(b[2] for b, _ in parts)
        maxy = max(b[3] for b, _ in parts)
        base['geometry'] = f'{minx:.5f},{miny:.5f},{maxx:.5f},{maxy:.5f}'
        base['geometryType'] = 'esriGeometryEnvelope'
        cnt_res = _curl_json(HFX_PARCEL_URL, {**base, 'returnCountOnly': 'true'}, timeout=45, use_post=True)
        cnt = int(cnt_res.get('count') or 0)
        if cnt < MIN_PARCELS:
            return None

    def fetch_at(offset):
        res = _curl_json(HFX_PARCEL_URL, {
            **base,
            'outFields': 'ASSESSMENT',
            'orderByFields': 'ASSESSMENT ASC',
            'resultOffset': str(max(0, min(cnt - 1, offset))),
            'resultRecordCount': '1',
        }, timeout=45, use_post=True)
        feats = res.get('features') or []
        if not feats:
            return None
        val = feats[0].get('attributes', {}).get('ASSESSMENT')
        return int(round(float(val))) if val else None

    p25 = fetch_at(cnt // 4)
    p50 = fetch_at(cnt // 2)
    p75 = fetch_at((cnt * 3) // 4)
    if not p50:
        return None
    return {
        'all': {'count': cnt, 'median': p50, 'p25': p25, 'p75': p75},
        'ground': None,
        'condo': None,
    }


def enrich_halifax_assessments():
    cache_path = os.path.join(V23_DIR, 'assessments_halifax.json')
    if os.path.exists(cache_path):
        with open(cache_path, encoding='utf-8') as f:
            agg = json.load(f)
        print(f'[1/4] Halifax cache loaded ({len(agg)} districts)')
    else:
        geo = json.load(open(os.path.join(ROOT, 'data/metros/halifax-boundaries.geojson'), encoding='utf-8'))
        agg = {}
        for ft in geo['features']:
            did = ft['properties']['id']
            dname = ft['properties']['name']
            rec = _fetch_halifax_district(ft['geometry'])
            if rec:
                agg[did] = rec
                print(f'  HFX {dname[:38]:38s} n={rec["all"]["count"]:6d} P50=${rec["all"]["median"]:,} (P25=${rec["all"]["p25"]:,}, P75=${rec["all"]["p75"]:,})')
            else:
                print(f'  HFX {dname[:38]:38s} SKIPPED')
        os.makedirs(V23_DIR, exist_ok=True)
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(agg, f, indent=2)

    path = os.path.join(ROOT, 'data/metros/halifax-real.json')
    data = json.load(open(path, encoding='utf-8'))
    applied = 0
    for n in data['neighbourhoods']:
        rec = agg.get(n['id'])
        if rec and v22.apply_assessment_record(n, rec, 'Halifax HRM Parcel Assessments 2026'):
            applied += 1
    meta_sources = data.setdefault('meta', {}).setdefault('sources', [])
    src_name = 'HRM Open Data — Property Parcel Polygon Assessments (2026)'
    if not any(s.get('name') == src_name for s in meta_sources):
        meta_sources.append({
            'category': 'Property Assessments',
            'name': src_name,
            'period': '2026',
            'url': 'https://catalogue-hrm.opendata.arcgis.com/',
        })
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f'[1/4] Halifax assessments applied: {applied}/{len(data["neighbourhoods"])}')
    return applied


# ---------------------------------------------------------------------------
# 2. Montréal (19 City Boroughs) — 2026 Residential Tax-Roll (`q='2026 B00'`)
# ---------------------------------------------------------------------------

def _fetch_montreal_borough(rid):
    res0 = _curl_json(MTL_CKAN_DATASTORE_URL, {
        'resource_id': rid,
        'q': '2026 B00',
        'limit': '1',
        'offset': '0',
    }, timeout=45)
    result0 = res0.get('result') or {}
    total = int(result0.get('total') or 0)
    if total < MIN_PARCELS:
        return None
    val_type = next(
        (f.get('type') for f in (result0.get('fields') or []) if f.get('id') == 'VAL_IMPOSABLE'),
        'numeric',
    )

    if val_type != 'numeric':
        # Some boroughs (Lachine, Le Plateau-Mont-Royal, Verdun) store VAL_IMPOSABLE as text;
        # paginate and sort numerically in Python so lexicographic ordering never corrupts P25/P50/P75.
        vals = []
        offset = 0
        page = 5000
        while offset < total:
            res = _curl_json(MTL_CKAN_DATASTORE_URL, {
                'resource_id': rid,
                'q': '2026 B00',
                'limit': str(page),
                'offset': str(offset),
            }, timeout=60)
            recs = (res.get('result') or {}).get('records') or []
            if not recs:
                break
            for r in recs:
                raw = r.get('VAL_IMPOSABLE')
                if raw is None:
                    continue
                try:
                    fv = float(str(raw).replace(',', '').strip())
                except ValueError:
                    continue
                if fv > 0:
                    vals.append(fv)
            offset += len(recs)
        if len(vals) < MIN_PARCELS:
            return None
        vals.sort()
        n = len(vals)
        p25 = int(round(vals[n // 4]))
        p50 = int(round(vals[n // 2]))
        p75 = int(round(vals[(n * 3) // 4]))
        if p50 < 50000:
            return None
        return {
            'all': {'count': n, 'median': p50, 'p25': p25, 'p75': p75},
            'ground': None,
            'condo': None,
        }

    def fetch_at(offset):
        res = _curl_json(MTL_CKAN_DATASTORE_URL, {
            'resource_id': rid,
            'q': '2026 B00',
            'sort': 'VAL_IMPOSABLE asc',
            'limit': '1',
            'offset': str(max(0, min(total - 1, offset))),
        }, timeout=45)
        recs = (res.get('result') or {}).get('records') or []
        if not recs:
            return None
        val = recs[0].get('VAL_IMPOSABLE')
        return int(round(float(val))) if val and float(val) > 0 else None

    p25 = fetch_at(total // 4)
    p50 = fetch_at(total // 2)
    p75 = fetch_at((total * 3) // 4)
    if not p50 or p50 < 50000:
        return None
    return {
        'all': {'count': total, 'median': p50, 'p25': p25, 'p75': p75},
        'ground': None,
        'condo': None,
    }


def enrich_montreal_assessments():
    cache_path = os.path.join(V23_DIR, 'assessments_montreal.json')
    if os.path.exists(cache_path):
        with open(cache_path, encoding='utf-8') as f:
            agg = json.load(f)
        print(f'[2/4] Montréal cache loaded ({len(agg)} boroughs)')
    else:
        pkg = _curl_json(MTL_CKAN_PACKAGE_URL, timeout=60)
        resources = (pkg.get('result') or {}).get('resources') or []
        agg = {}
        for r in resources:
            raw_name = r.get('name', '').replace('Taxes municipales :', '').strip()
            rid = r.get('id')
            if not raw_name or not rid:
                continue
            rec = _fetch_montreal_borough(rid)
            if rec:
                agg[_norm_ascii(raw_name)] = {'rawName': raw_name, **rec}
                print(f'  MTL {raw_name[:38]:38s} n={rec["all"]["count"]:6d} P50=${rec["all"]["median"]:,} (P25=${rec["all"]["p25"]:,}, P75=${rec["all"]["p75"]:,})')
            else:
                print(f'  MTL {raw_name[:38]:38s} SKIPPED')
        os.makedirs(V23_DIR, exist_ok=True)
        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(agg, f, ensure_ascii=False, indent=2)

    path = os.path.join(ROOT, 'data/metros/montreal-real.json')
    data = json.load(open(path, encoding='utf-8'))
    applied = 0
    for n in data['neighbourhoods']:
        nk = _norm_ascii(n['name'])
        rec = agg.get(nk)
        if not rec:
            # Handle missing leading L' on Île-Bizard–Sainte-Geneviève
            stripped = re.sub(r'^l\s+', '', nk)
            rec = agg.get(stripped)
        if rec and v22.apply_assessment_record(n, rec, 'Ville de Montréal Tax Roll 2026 (B00 residential ≤5 units)'):
            applied += 1
    meta_sources = data.setdefault('meta', {}).setdefault('sources', [])
    src_name = 'Données Montréal — Taxes municipales (2026 residential B00 roll)'
    if not any(s.get('name') == src_name for s in meta_sources):
        meta_sources.append({
            'category': 'Property Assessments',
            'name': src_name,
            'period': '2026',
            'url': 'https://donnees.montreal.ca/dataset/taxes-municipales',
        })
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f'[2/4] Montréal borough assessments applied: {applied}/{len(data["neighbourhoods"])}')
    return applied


# ---------------------------------------------------------------------------
# 3. Toronto (158 Neighbourhoods) — Local Ground vs. Condo Calibration
# ---------------------------------------------------------------------------

def calibrate_toronto_structure_record(n, ratio=TORONTO_GROUND_TO_APT_RATIO):
    """Calibrate local ground/apt dwelling benchmarks from observed 2021 Census median.

    Preserves honest 2021 Census vintage (`neighbourhood_census_2021`) so it is
    never misrepresented as a 2026 parcel assessment roll.
    """
    if n.get('region') != 'Toronto':
        return False
    c = n.get('census') or {}
    h = n.setdefault('housing', {})
    med = c.get('medianDwellingValue')
    scope = h.get('dwellingValueScope') or ''
    if not med or med <= 0 or scope not in ('neighbourhood', 'neighbourhood_census_2021'):
        return False

    grd_pct = c.get('freeholdPct')
    apt_pct = c.get('apartmentPct')
    if grd_pct is None or apt_pct is None:
        return False
    grd_share = max(0.0, min(1.0, float(grd_pct) / 100.0))
    apt_share = max(0.0, min(1.0, float(apt_pct) / 100.0))
    denom = max(0.25, apt_share + grd_share * ratio)

    apt_raw = med / denom
    apt_clamped = max(0.55 * med, min(float(med), apt_raw))
    grd_clamped = max(float(med), min(1.65 * med, apt_clamped * ratio))

    c['medianApartmentValue'] = _round_k(apt_clamped)
    c['medianGroundOrientedValue'] = _round_k(grd_clamped)
    if c.get('medianIncome'):
        c['priceToIncome'] = round(float(med) / float(c['medianIncome']), 1)

    h['dwellingValueScope'] = 'neighbourhood_census_2021'
    h['structureCalibration'] = 'statcan_98_10_0257_ratio'
    ev = h.setdefault('evidence', {})
    ev['price'] = 'neighbourhood_census_2021'
    return True


def calibrate_toronto_structure_values():
    path = os.path.join(ROOT, 'data/gta-real.json')
    data = json.load(open(path, encoding='utf-8'))
    applied = 0
    for n in data['neighbourhoods']:
        if calibrate_toronto_structure_record(n):
            applied += 1
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f'[3/4] Toronto structure-calibrated local benchmarks: {applied}/158')
    return applied


# ---------------------------------------------------------------------------
# 4. Québec City (35 Quartiers) — Parks & Green Space GIS
# ---------------------------------------------------------------------------

def enrich_quebec_parks():
    os.makedirs(V23_DIR, exist_ok=True)
    lu_path = os.path.join(V23_DIR, 'quebec_landuse.geojson')
    if not os.path.exists(lu_path):
        subprocess.check_call(['curl', '-sS', '-L', '--max-time', '60', '-o', lu_path, QC_LANDUSE_URL])
    lu = json.load(open(lu_path, encoding='utf-8'))
    park_feats = [
        ft for ft in lu.get('features', [])
        if (ft.get('properties') or {}).get('AFFECTATION') == 'Parc et espace vert'
    ]
    print(f'[4/4] Québec land-use loaded: {len(park_feats)} "Parc et espace vert" polygons')

    qb_geo = json.load(open(os.path.join(ROOT, 'data/metros/quebec-boundaries.geojson'), encoding='utf-8'))
    areas = []
    for ft in qb_geo['features']:
        parts = v14.geom_to_parts(ft['geometry'])
        area_ha = v14.geometry_area_ha(ft['geometry'])
        bbox = (
            min(b[0] for b, _ in parts),
            min(b[1] for b, _ in parts),
            max(b[2] for b, _ in parts),
            max(b[3] for b, _ in parts),
        )
        areas.append({'id': ft['properties']['id'], 'parts': parts, 'bbox': bbox, 'area_ha': area_ha})

    park_ha = {a['id']: 0.0 for a in areas}
    park_cnt = {a['id']: 0 for a in areas}

    for pft in park_feats:
        pgeom = pft.get('geometry')
        pparts = v14.geom_to_parts(pgeom)
        if not pparts:
            continue
        parea = v14.geometry_area_ha(pgeom)
        if parea <= 0:
            continue
        pminx = min(b[0] for b, _ in pparts)
        pminy = min(b[1] for b, _ in pparts)
        pmaxx = max(b[2] for b, _ in pparts)
        pmaxy = max(b[3] for b, _ in pparts)

        if parea <= 25.0:
            cx, cy = v14.geom_centroid(pparts)
            for a in areas:
                if a['bbox'][0] <= cx <= a['bbox'][2] and a['bbox'][1] <= cy <= a['bbox'][3]:
                    if v14.point_in_geom(cx, cy, a['parts']):
                        park_ha[a['id']] += parea
                        park_cnt[a['id']] += 1
                        break
        else:
            # 16x16 interior grid weighting (matches enrich_v14_geo_amenities.py)
            n_steps = 16
            dx = (pmaxx - pminx) / n_steps
            dy = (pmaxy - pminy) / n_steps
            hits = {}
            total_in_park = 0
            for ix in range(n_steps):
                gx = pminx + (ix + 0.5) * dx
                for iy in range(n_steps):
                    gy = pminy + (iy + 0.5) * dy
                    if not v14.point_in_geom(gx, gy, pparts):
                        continue
                    total_in_park += 1
                    for a in areas:
                        if a['bbox'][0] <= gx <= a['bbox'][2] and a['bbox'][1] <= gy <= a['bbox'][3]:
                            if v14.point_in_geom(gx, gy, a['parts']):
                                hits[a['id']] = hits.get(a['id'], 0) + 1
                                break
            if total_in_park > 0:
                for aid, hcnt in hits.items():
                    park_ha[aid] += parea * (hcnt / total_in_park)
                    park_cnt[aid] += 1

    path = os.path.join(ROOT, 'data/metros/quebec-real.json')
    data = json.load(open(path, encoding='utf-8'))
    mapped = 0
    for n in data['neighbourhoods']:
        aid = n['id']
        a_ha = max(1.0, (n.get('areaKm2') or 1.0) * 100.0)
        ha = round(park_ha.get(aid, 0.0), 1)
        pct = round(min(100.0, (ha / a_ha) * 100.0), 1)
        n['green'] = {
            'publicParkPct': pct,
            'publicParkHa': ha,
            'parkCount': int(park_cnt.get(aid, 0)),
            'majorParks': [],
            'sourceLevel': 'Ville de Québec (Schéma d’aménagement — Parc et espace vert)',
        }
        mapped += 1

    meta_sources = data.setdefault('meta', {}).setdefault('sources', [])
    src_name = 'Ville de Québec — Schéma de grande affectation (Parc et espace vert)'
    if not any(s.get('name') == src_name for s in meta_sources):
        meta_sources.append({
            'category': 'Parks GIS',
            'name': src_name,
            'period': '2025/2026',
            'url': 'https://www.donneesquebec.ca/recherche/dataset/grandes-affectations-du-territoire',
        })
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    print(f'[4/4] Québec City parks GIS applied: {mapped}/35 (non-zero={sum(1 for n in data["neighbourhoods"] if n["green"]["publicParkPct"] > 0)})')
    return mapped


def main():
    enrich_halifax_assessments()
    enrich_montreal_assessments()
    calibrate_toronto_structure_values()
    enrich_quebec_parks()


if __name__ == '__main__':
    main()
