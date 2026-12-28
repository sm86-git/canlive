#!/usr/bin/env python3
"""
canlive v2.1 — Data Accuracy & Analytical Integrity Enricher

1. Replaces all heuristic keyword / lat-lng CMHC zone assignments across all 10 metros
   (1,463 official areas) with official CMHC HMIP 2026 Survey_Zone polygon intersections
   population-weighted by Statistics Canada PMD Dissemination Blocks (`DBPOP`).
   - Preserves multi-zone crosswalk weights (`rentZones`) when an area spans >1 zone.
   - Records explicit per-bedroom `rentStatus` (`observed` | `cma_fallback` | `unavailable`)
     and NEVER silently copies `br2` into suppressed `studio` or `br3` cells.
   - Never marks `housing.confidence = 'high'` when a zone falls back to CMA totals.
2. Refreshes the 4 v2.0 routing bundles (`edmonton`, `hamilton`, `quebec`, `winnipeg`)
   using the fixed single-date GTFS calendar selector in `enrich_v13_routing.py`
   and records `gtfsServiceDates` per agency.
"""

import csv
import datetime
import io
import json
import math
import os
import re
import sys
import time
import zipfile
from collections import defaultdict

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(SCRIPTS_DIR, '..'))
RAW_DIR = os.path.join(SCRIPTS_DIR, 'raw')
V12_DIR = os.path.join(RAW_DIR, 'v12')
V13_DIR = os.path.join(RAW_DIR, 'v13')
V14_DIR = os.path.join(RAW_DIR, 'v14')
V20_DIR = os.path.join(RAW_DIR, 'v20')
V21_DIR = os.path.join(RAW_DIR, 'v21')
DATA_DIR = os.path.join(ROOT, 'data')
ROUTING_DIR = os.path.join(DATA_DIR, 'routing')

sys.path.insert(0, SCRIPTS_DIR)
import enrich_v12_housing as v12
import enrich_v13_routing as v13

CMA_WORKBOOKS = {
    '0140': ('calgary', os.path.join(V12_DIR, 'rmr-calgary-2026-en.xlsx'), 'Calgary CMA'),
    '0340': ('edmonton', os.path.join(V20_DIR, 'rmr-edmonton-2026-en.xlsx'), 'Edmonton CMA'),
    '0580': ('halifax', os.path.join(V12_DIR, 'rmr-halifax-2026-en.xlsx'), 'Halifax CMA'),
    '0610': ('hamilton', os.path.join(V12_DIR, 'rmr-hamilton-2026-en.xlsx'), 'Hamilton CMA'),
    '1060': ('montreal', os.path.join(V12_DIR, 'rmr-montreal-2026-en.xlsx'), 'Montréal CMA'),
    '1250': ('oshawa', os.path.join(V12_DIR, 'rmr-oshawa-2026-en.xlsx'), 'Oshawa CMA'),
    '1265': ('ottawa', os.path.join(V12_DIR, 'rmr-ottawa-2026-en.xlsx'), 'Ottawa CMA'),
    '1400': ('quebec', os.path.join(V20_DIR, 'rmr-quebec-cma-2026-en.xlsx'), 'Québec CMA'),
    '2270': ('toronto', os.path.join(V12_DIR, 'rmr-toronto-2026-en.xlsx'), 'Toronto CMA'),
    '2410': ('vancouver', os.path.join(V12_DIR, 'rmr-vancouver-2026-en.xlsx'), 'Vancouver CMA'),
    '2680': ('winnipeg', os.path.join(V20_DIR, 'rmr-winnipeg-2026-en.xlsx'), 'Winnipeg CMA'),
}

METRO_CMAS = {
    'gta': ['2270', '1250', '0610'],
    'vancouver': ['2410'],
    'montreal': ['1060'],
    'calgary': ['0140'],
    'ottawa': ['1265'],
    'halifax': ['0580'],
    'edmonton': ['0340'],
    'hamilton': ['0610'],
    'quebec': ['1400'],
    'winnipeg': ['2680'],
}

METRO_PATHS = {
    'gta': ('data/gta-real.json', 'data/gta-boundaries.geojson'),
    'vancouver': ('data/metros/vancouver-real.json', 'data/metros/vancouver-boundaries.geojson'),
    'montreal': ('data/metros/montreal-real.json', 'data/metros/montreal-boundaries.geojson'),
    'calgary': ('data/metros/calgary-real.json', 'data/metros/calgary-boundaries.geojson'),
    'ottawa': ('data/metros/ottawa-real.json', 'data/metros/ottawa-boundaries.geojson'),
    'halifax': ('data/metros/halifax-real.json', 'data/metros/halifax-boundaries.geojson'),
    'edmonton': ('data/metros/edmonton-real.json', 'data/metros/edmonton-boundaries.geojson'),
    'hamilton': ('data/metros/hamilton-real.json', 'data/metros/hamilton-boundaries.geojson'),
    'quebec': ('data/metros/quebec-real.json', 'data/metros/quebec-boundaries.geojson'),
    'winnipeg': ('data/metros/winnipeg-real.json', 'data/metros/winnipeg-boundaries.geojson'),
}

# StatCan PMD CMAUID -> CMHC CMA code (only used to restrict DB loading to our 11 CMAs)
PMD_CMA_SET = {'535', '532', '537', '933', '462', '825', '505', '205', '835', '421', '602'}
BED_KEYS = ('studio', 'br1', 'br2', 'br3')


# ---------------------------------------------------------------------------
# Pure geometry helpers (zero external dependencies)
# ---------------------------------------------------------------------------

def _ring_pip(x, y, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-18) + xi):
            inside = not inside
        j = i
    return inside


def _geom_bbox(geom):
    gtype = geom.get('type')
    polys = [geom['coordinates']] if gtype == 'Polygon' else (geom.get('coordinates') or [])
    minx = miny = float('inf')
    maxx = maxy = float('-inf')
    for poly in polys:
        if not poly:
            continue
        for pt in poly[0]:
            x, y = pt[0], pt[1]
            if x < minx:
                minx = x
            if x > maxx:
                maxx = x
            if y < miny:
                miny = y
            if y > maxy:
                maxy = y
    return (minx, miny, maxx, maxy)


def _geom_pip(x, y, geom, bbox=None):
    if bbox is not None:
        if x < bbox[0] or x > bbox[2] or y < bbox[1] or y > bbox[3]:
            return False
    gtype = geom.get('type')
    polys = [geom['coordinates']] if gtype == 'Polygon' else (geom.get('coordinates') or [])
    for poly in polys:
        if not poly or not _ring_pip(x, y, poly[0]):
            continue
        in_hole = any(_ring_pip(x, y, hole) for hole in poly[1:])
        if not in_hole:
            return True
    return False


def _dist_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * r * math.asin(math.sqrt(min(1.0, a)))


def _ring_centroid(ring):
    if not ring:
        return (0.0, 0.0)
    sx = sy = 0.0
    for pt in ring:
        sx += pt[0]
        sy += pt[1]
    k = len(ring)
    return (sx / k, sy / k)


def _geom_centroid(geom):
    gtype = geom.get('type')
    polys = [geom['coordinates']] if gtype == 'Polygon' else (geom.get('coordinates') or [])
    best_ring = max((p[0] for p in polys if p), key=len, default=None)
    return _ring_centroid(best_ring) if best_ring else (0.0, 0.0)


def _sample_interior_points(geom, bbox, grid_n=7):
    minx, miny, maxx, maxy = bbox
    dx = (maxx - minx) / (grid_n + 1)
    dy = (maxy - miny) / (grid_n + 1)
    pts = []
    if dx > 0 and dy > 0:
        for i in range(1, grid_n + 1):
            x = minx + i * dx
            for j in range(1, grid_n + 1):
                y = miny + j * dy
                if _geom_pip(x, y, geom, bbox):
                    pts.append((x, y))
    return pts


# ---------------------------------------------------------------------------
# CMHC Polygon Crosswalk & Strict Per-Bedroom Aggregation
# ---------------------------------------------------------------------------

def _find_zone_for_point(lng, lat, zones, max_snap_km=1.5):
    for z in zones:
        if _geom_pip(lng, lat, z['geom'], z['bbox']):
            return z
    # Tiny edge snap for simplified municipal boundaries vs CMHC survey polygons
    best = None
    best_d = max_snap_km
    for z in zones:
        minx, miny, maxx, maxy = z['bbox']
        # Quick bbox pad (~0.02 deg ~= 2 km)
        if lng < minx - 0.03 or lng > maxx + 0.03 or lat < miny - 0.03 or lat > maxy + 0.03:
            continue
        cx = min(max(lng, minx), maxx)
        cy = min(max(lat, miny), maxy)
        d = _dist_km(lat, lng, cy, cx)
        if d < best_d:
            best_d = d
            best = z
    return best


def crosswalk_area_to_zones(area_geom, area_bbox, fallback_lng, fallback_lat, candidate_zones, db_points):
    """Assign an area polygon to CMHC 2026 Survey Zones using DB population weights.

    Returns (normalized_zones_list, weight_basis) where:
      - normalized_zones_list: list of {'cma': ..., 'zoneCode': int, 'zoneName': ..., 'weight': float}
      - weight_basis: 'db_pop' | 'interior_grid' | 'centroid'
    """
    counts = defaultdict(float)
    zone_meta = {}
    matched_dbs = 0

    minx, miny, maxx, maxy = area_bbox
    for lon, lat, pop in db_points:
        if lon < minx or lon > maxx or lat < miny or lat > maxy:
            continue
        if not _geom_pip(lon, lat, area_geom, area_bbox):
            continue
        z = _find_zone_for_point(lon, lat, candidate_zones)
        if z is None:
            continue
        key = (z['cma'], z['zoneCode'])
        counts[key] += max(1.0, float(pop))
        zone_meta[key] = z
        matched_dbs += 1

    weight_basis = 'db_pop'
    if not counts:
        pts = _sample_interior_points(area_geom, area_bbox, grid_n=7)
        if pts:
            weight_basis = 'interior_grid'
            for px, py in pts:
                z = _find_zone_for_point(px, py, candidate_zones)
                if z is None:
                    continue
                key = (z['cma'], z['zoneCode'])
                counts[key] += 1.0
                zone_meta[key] = z

    if not counts:
        z = _find_zone_for_point(fallback_lng, fallback_lat, candidate_zones, max_snap_km=25.0)
        if z is not None:
            key = (z['cma'], z['zoneCode'])
            counts[key] = 1.0
            zone_meta[key] = z
            weight_basis = 'centroid'

    if not counts:
        return [], 'none'

    total = sum(counts.values())
    ranked = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    # Retain zones representing >= 5% of population weight (always keeping top zone)
    kept = [(k, v / total) for k, v in ranked if (v / total) >= 0.05]
    if not kept:
        kept = [(ranked[0][0], 1.0)]
    kept_sum = sum(w for _, w in kept)
    norm = []
    for k, w in kept:
        z = zone_meta[k]
        norm.append({
            'cma': z['cma'],
            'cmaName': z['cmaName'],
            'zoneCode': z['zoneCode'],
            'zoneLabel': z['zoneLabel'],
            'weight': round(w / kept_sum, 3),
        })
    # Fix rounding residual on largest zone so sum == 1.000
    diff = round(1.0 - sum(item['weight'] for item in norm), 3)
    if norm and diff != 0:
        norm[0]['weight'] = round(norm[0]['weight'] + diff, 3)
    return norm, weight_basis


def _parse_zone_range_groups(vacant_zones):
    """Parse CMHC Table 1.1.9 parent summary rows like 'North York (Zones 13-17)' or '(Zones 25-29, 39)'.

    Returns list of (zone_code_set, row_label, row_dict) ordered smallest group first so any
    suppressed zone bedroom falls back to its narrowest enclosing CMHC vacant summary row.
    """
    groups = []
    for label, row in (vacant_zones or {}).items():
        if label.startswith('Zone '):
            continue
        m = re.search(r'\(zones?\s+([0-9,\s\-–]+)\)', label, re.I)
        if not m:
            continue
        zset = set()
        for tok in re.split(r'[,\s]+', m.group(1).strip()):
            if not tok:
                continue
            rm = re.match(r'^(\d+)[-–](\d+)$', tok)
            if rm:
                lo, hi = int(rm.group(1)), int(rm.group(2))
                if lo <= hi:
                    zset.update(range(lo, hi + 1))
            elif tok.isdigit():
                zset.add(int(tok))
        if zset:
            groups.append((zset, label, row))
    groups.sort(key=lambda item: (len(item[0]), item[1]))
    return groups


def _aggregate_vacant_rents(zone_weights, wb_by_cma):
    """Aggregate CMHC Table 1.1.9 vacant asking rents with strict, transparent fallback status.

    Hierarchy per bedroom (NEVER copies occupied rent or 2BR into vacant cells):
      1. 'observed'         — population-weighted zone-level vacant asking rent (obs_w >= 0.50)
      2. 'subarea_fallback' — narrowest enclosing Table 1.1.9 (Zones ...) vacant summary row
      3. 'cma_fallback'     — CMA-level Table 1.1.9 vacant summary row
      4. 'unavailable'      — None when suppressed at all levels
    """
    primary = zone_weights[0]
    p_wb = wb_by_cma[primary['cma']]
    p_zcode = primary['zoneCode']
    cma_key = p_wb['cmaFallbackKey']
    vac_zones = p_wb['parsed'].get('vacantZones') or {}
    vac_by_num = p_wb.get('vacantZoneByNum') or {}
    parent_groups = p_wb.get('vacantParentGroups') or []
    cma_row = vac_zones.get(cma_key) or {}
    q_rank = {'a': 0, 'b': 1, 'c': 2, 'd': 3}

    vac_rents = {}
    vac_status = {}
    vac_quality = {}
    for bk in BED_KEYS:
        obs_w = 0.0
        obs_num = 0.0
        worst_q = None
        for zw in zone_weights:
            z_wb = wb_by_cma[zw['cma']]
            z_name = (z_wb.get('vacantZoneByNum') or {}).get(zw['zoneCode'])
            if not z_name:
                continue
            row = (z_wb['parsed'].get('vacantZones') or {}).get(z_name) or {}
            val = (row.get('vacant') or {}).get(bk)
            if val is None or val <= 0:
                continue
            w = float(zw['weight'])
            obs_w += w
            obs_num += w * float(val)
            q = (row.get('vacantQuality') or {}).get(bk)
            if q and (worst_q is None or q_rank.get(q, 9) > q_rank.get(worst_q, 9)):
                worst_q = q
        if obs_w >= 0.50:
            vac_rents[bk] = int(round(obs_num / obs_w))
            vac_status[bk] = 'observed'
            vac_quality[bk] = worst_q
            continue

        # Try narrowest enclosing Table 1.1.9 (Zones ...) vacant parent group
        found_sub = False
        for zset, _, grp_row in parent_groups:
            if p_zcode in zset:
                val = (grp_row.get('vacant') or {}).get(bk)
                if val is not None and val > 0:
                    vac_rents[bk] = int(round(val))
                    vac_status[bk] = 'subarea_fallback'
                    vac_quality[bk] = (grp_row.get('vacantQuality') or {}).get(bk)
                    found_sub = True
                    break
        if found_sub:
            continue

        # Try CMA-level Table 1.1.9 vacant row
        cma_val = (cma_row.get('vacant') or {}).get(bk)
        if cma_val is not None and cma_val > 0:
            vac_rents[bk] = int(round(cma_val))
            vac_status[bk] = 'cma_fallback'
            vac_quality[bk] = (cma_row.get('vacantQuality') or {}).get(bk)
        else:
            vac_rents[bk] = None
            vac_status[bk] = 'unavailable'
            vac_quality[bk] = None

    br2_st = vac_status.get('br2')
    vac_scope = (
        'zone' if br2_st == 'observed'
        else 'subarea' if br2_st == 'subarea_fallback'
        else 'cma' if br2_st == 'cma_fallback'
        else 'unavailable'
    )
    return vac_rents, vac_status, vac_quality, vac_scope


def aggregate_zone_rents(zone_weights, wb_by_cma):
    """Aggregate per-bedroom CMHC rents strictly across observed zones for that bedroom.

    NEVER silently copies `br2` into suppressed `studio` or `br3` cells.
    Returns dict with:
      rents, rentStatus, rentQuality, vacantRents, vacantRentStatus, vacantRentQuality,
      vacantRentScope, vacancyPct, rentScope, rentGeoMethod, rentZone,
      usedFallbackPeriod, fallbackPeriod, condoSubArea
    """
    primary = zone_weights[0]
    p_cma = primary['cma']
    wb = wb_by_cma[p_cma]
    cma_key = wb['cmaFallbackKey']
    cma_row = wb['parsed']['zones'].get(cma_key) or {}
    rem_row = wb['parsed']['zones'].get('Remaining CMA (Zones 18-31)') or cma_row
    vac_rents, vac_status, vac_quality, vac_scope = _aggregate_vacant_rents(zone_weights, wb_by_cma)

    # Check whether the primary zone itself exists in the workbook (e.g. Caledon Z24, Ottawa Z15 are absent/suppressed)
    any_zone_in_wb = any(
        zw['zoneCode'] in wb_by_cma[zw['cma']]['zoneByNum']
        for zw in zone_weights
    )

    if not any_zone_in_wb:
        # Explicit CMA-level fallback (never labelled as zone-level or high confidence)
        rents = {}
        rent_status = {}
        rent_quality = {}
        for bk in BED_KEYS:
            val = (rem_row.get('rents') or {}).get(bk)
            q = (rem_row.get('quality') or {}).get(bk)
            if val is not None and val > 0:
                rents[bk] = int(round(val))
                rent_status[bk] = 'cma_fallback'
                rent_quality[bk] = q
            else:
                rents[bk] = None
                rent_status[bk] = 'unavailable'
                rent_quality[bk] = None
        vac_row = wb['parsed']['vacancy'].get(cma_key) or {}
        vac_pct = vac_row.get('vacancyPct') if vac_row.get('vacancyPct') is not None else vac_row.get('rate')
        return {
            'rentZone': primary['zoneLabel'],
            'rentGeoMethod': 'polygon_crosswalk_cma_fallback',
            'rentScope': 'cma',
            'rents': rents,
            'rentStatus': rent_status,
            'rentQuality': rent_quality,
            'vacantRents': vac_rents,
            'vacantRentStatus': vac_status,
            'vacantRentQuality': vac_quality,
            'vacantRentScope': vac_scope,
            'vacancyPct': vac_pct,
            'usedFallbackPeriod': bool(rem_row.get('usedFallbackPeriod')),
            'fallbackPeriod': rem_row.get('fallbackPeriod'),
            'rentPeriod': wb['parsed'].get('period') or 'Oct 2026',
            'primaryCma': p_cma,
            'primaryZoneCode': primary['zoneCode'],
            'primaryWorkbook': wb['name'],
        }

    rents = {}
    rent_status = {}
    rent_quality = {}
    used_fb_period = False
    fb_period = None

    q_rank = {'a': 0, 'b': 1, 'c': 2, 'd': 3}
    for bk in BED_KEYS:
        obs_w = 0.0
        obs_num = 0.0
        worst_q = None
        for zw in zone_weights:
            z_wb = wb_by_cma[zw['cma']]
            z_name = z_wb['zoneByNum'].get(zw['zoneCode'])
            if not z_name:
                continue
            row = z_wb['parsed']['zones'].get(z_name) or {}
            val = (row.get('rents') or {}).get(bk)
            if val is None or val <= 0:
                continue
            w = float(zw['weight'])
            obs_w += w
            obs_num += w * float(val)
            q = (row.get('quality') or {}).get(bk)
            if q and (worst_q is None or q_rank.get(q, 9) > q_rank.get(worst_q, 9)):
                worst_q = q
            if row.get('usedFallbackPeriod'):
                used_fb_period = True
                fb_period = row.get('fallbackPeriod') or fb_period
        if obs_w >= 0.50:
            rents[bk] = int(round(obs_num / obs_w))
            rent_status[bk] = 'observed'
            rent_quality[bk] = worst_q
        else:
            rents[bk] = None
            rent_status[bk] = 'unavailable'
            rent_quality[bk] = None

    # Weighted vacancy across observed zones
    vac_w = 0.0
    vac_num = 0.0
    for zw in zone_weights:
        z_wb = wb_by_cma[zw['cma']]
        z_name = z_wb['zoneByNum'].get(zw['zoneCode'])
        if not z_name:
            continue
        v_row = z_wb['parsed']['vacancy'].get(z_name) or {}
        v_val = v_row.get('vacancyPct') if v_row.get('vacancyPct') is not None else v_row.get('rate')
        if v_val is not None:
            w = float(zw['weight'])
            vac_w += w
            vac_num += w * float(v_val)
    vacancy_pct = round(vac_num / vac_w, 1) if vac_w >= 0.50 else None

    return {
        'rentZone': primary['zoneLabel'],
        'rentGeoMethod': 'polygon_crosswalk',
        'rentScope': 'zone',
        'rents': rents,
        'rentStatus': rent_status,
        'rentQuality': rent_quality,
        'vacantRents': vac_rents,
        'vacantRentStatus': vac_status,
        'vacantRentQuality': vac_quality,
        'vacantRentScope': vac_scope,
        'vacancyPct': vacancy_pct,
        'usedFallbackPeriod': used_fb_period,
        'fallbackPeriod': fb_period,
        'rentPeriod': wb['parsed'].get('period') or 'Oct 2026',
        'primaryCma': p_cma,
        'primaryZoneCode': primary['zoneCode'],
        'primaryWorkbook': wb['name'],
    }


def map_toronto_condo_subarea(cma_code, zone_code):
    if cma_code != '2270':
        return None
    if zone_code in (1, 2, 3, 4, 8, 9):
        return 'Former City of Toronto, York and East York'
    if zone_code in (5, 6, 7):
        return 'Etobicoke'
    if zone_code in (10, 11, 12):
        return 'Scarborough'
    if zone_code in (13, 14, 15, 16, 17):
        return 'North York'
    if zone_code in (18, 19, 20, 21, 22, 24):
        return 'Peel Region'
    if zone_code in (23, 29):
        return 'Halton Region'
    if zone_code in (25, 26, 27):
        return 'York Region'
    if zone_code == 28:
        return 'Durham Region'
    return None


def load_cmhc_zones_and_workbooks():
    zp = os.path.join(V21_DIR, 'cmhc_survey_zones_2026.geojson')
    if not os.path.isfile(zp):
        raise FileNotFoundError(f'Missing {zp}. Run: python3 scripts/fetch_open_data.py --download --only v21_accuracy')
    fc = json.load(open(zp, encoding='utf-8'))

    wb_by_cma = {}
    for cma_code, (name, path, fallback_key) in CMA_WORKBOOKS.items():
        parsed = v12.parse_cmhc_rmr_workbook(open(path, 'rb').read())
        zone_by_num = {}
        for k in parsed['zones'].keys():
            m = re.match(r'^Zone\s+(\d+)\b', k, re.I)
            if m:
                zone_by_num[int(m.group(1))] = k
        vac_zone_by_num = {}
        for k in (parsed.get('vacantZones') or {}).keys():
            m = re.match(r'^Zone\s+(\d+)\b', k, re.I)
            if m:
                vac_zone_by_num[int(m.group(1))] = k
        wb_by_cma[cma_code] = {
            'name': name,
            'parsed': parsed,
            'zoneByNum': zone_by_num,
            'vacantZoneByNum': vac_zone_by_num,
            'vacantParentGroups': _parse_zone_range_groups(parsed.get('vacantZones')),
            'cmaFallbackKey': fallback_key,
        }

    zones_by_cma = defaultdict(list)
    for f in fc['features']:
        geom = f.get('geometry')
        if not geom:
            continue
        p = f.get('properties') or {}
        cma = str(p.get('metropolitan_major_area_cde') or '').strip()
        if cma not in wb_by_cma:
            continue
        z_num = int(str(p.get('survey_zone_cde') or '0').strip())
        wb_label = wb_by_cma[cma]['zoneByNum'].get(z_num) or f"Zone {z_num} - {p.get('survey_zone_current_nm_en', '')}"
        zones_by_cma[cma].append({
            'cma': cma,
            'cmaName': wb_by_cma[cma]['name'],
            'zoneCode': z_num,
            'zoneLabel': wb_label,
            'geom': geom,
            'bbox': _geom_bbox(geom),
        })
    return zones_by_cma, wb_by_cma


def load_pmd_db_points():
    pmd_path = os.path.join(V14_DIR, 'pmd-eng.zip')
    pts_by_cma_uid = defaultdict(list)
    with zipfile.ZipFile(pmd_path) as z:
        with z.open('PMD-en/PMD-en.csv') as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            for r in reader:
                cmauid = (r.get('CMAUID') or '').strip()
                if cmauid not in PMD_CMA_SET:
                    continue
                try:
                    lon = float(r['lon'])
                    lat = float(r['lat'])
                except (ValueError, KeyError):
                    continue
                raw_pop = (r.get('DBPOP') or '0').replace(',', '').strip()
                try:
                    pop = float(raw_pop)
                except ValueError:
                    pop = 0.0
                if pop <= 0:
                    continue
                pts_by_cma_uid[cmauid].append((lon, lat, pop))
    total = sum(len(v) for v in pts_by_cma_uid.values())
    print(f'Loaded {total:,} populated StatCan PMD DB centroids across {len(pts_by_cma_uid)} CMAs.')
    return pts_by_cma_uid


METRO_TO_PMD_CMA = {
    'gta': ['535', '532', '537'],
    'vancouver': ['933'],
    'montreal': ['462'],
    'calgary': ['825'],
    'ottawa': ['505'],
    'halifax': ['205'],
    'edmonton': ['835'],
    'hamilton': ['537'],
    'quebec': ['421'],
    'winnipeg': ['602'],
}


def run_cmhc_crosswalk():
    zones_by_cma, wb_by_cma = load_cmhc_zones_and_workbooks()
    db_by_pmd = load_pmd_db_points()

    overall_changed = 0
    overall_total = 0
    overall_status = {bk: defaultdict(int) for bk in BED_KEYS}

    for metro_id, (data_rel, geo_rel) in METRO_PATHS.items():
        data_path = os.path.join(ROOT, data_rel)
        geo_path = os.path.join(ROOT, geo_rel)
        data = json.load(open(data_path, encoding='utf-8'))
        geo = json.load(open(geo_path, encoding='utf-8'))
        geom_by_id = {f['properties']['id']: f['geometry'] for f in geo['features'] if f.get('properties') and f.get('geometry')}

        cand_zones = []
        for cma in METRO_CMAS[metro_id]:
            cand_zones.extend(zones_by_cma[cma])

        db_pts = []
        for pmd_uid in METRO_TO_PMD_CMA[metro_id]:
            db_pts.extend(db_by_pmd[pmd_uid])

        changed = 0
        multi_zone = 0
        basis_counts = defaultdict(int)
        for n in data['neighbourhoods']:
            oid = n['id']
            geom = geom_by_id.get(oid)
            if not geom:
                continue
            bbox = _geom_bbox(geom)
            zw, basis = crosswalk_area_to_zones(geom, bbox, n['lng'], n['lat'], cand_zones, db_pts)
            basis_counts[basis] += 1
            if not zw:
                raise RuntimeError(f'Failed to match CMHC zone for {metro_id}:{oid}')
            if len(zw) > 1:
                multi_zone += 1

            agg = aggregate_zone_rents(zw, wb_by_cma)
            h = n.setdefault('housing', {})
            old_zone = h.get('rentZone')
            if old_zone != agg['rentZone']:
                changed += 1
                if metro_id == 'gta' and any(k in n['name'] for k in ('Centennial', 'Yorkdale', 'Lawrence Park North', 'North Riverdale', 'Humber Bay')):
                    print(f"    [FIX] {n['name']}: {old_zone!r} (${(h.get('rents') or {}).get('br2')}) -> {agg['rentZone']!r} (${agg['rents'].get('br2')}) [{basis}, zones={len(zw)}]")

            h['rentZone'] = agg['rentZone']
            h['rentZones'] = [
                {'zone': z['zoneLabel'], 'zoneCode': z['zoneCode'], 'cma': z['cmaName'], 'weight': z['weight']}
                for z in zw
            ]
            h['rentGeoMethod'] = agg['rentGeoMethod']
            h['rentWeightBasis'] = basis
            h['rentScope'] = agg['rentScope']
            h['rentPeriod'] = agg['rentPeriod']
            h['rents'] = agg['rents']
            h['rentStatus'] = agg['rentStatus']
            h['rentQuality'] = agg['rentQuality']
            h['vacantRents'] = agg['vacantRents']
            h['vacantRentStatus'] = agg['vacantRentStatus']
            h['vacantRentQuality'] = agg['vacantRentQuality']
            h['vacantRentScope'] = agg['vacantRentScope']
            h['vacancyPct'] = agg['vacancyPct']
            h['usedFallbackPeriod'] = agg['usedFallbackPeriod']
            h['fallbackPeriod'] = agg['fallbackPeriod']

            # Update condoRents from CMHC Table 4.1.2 (sub-area for Toronto; CMA fallback for other CMAs)
            p_cma = agg['primaryCma']
            c_map = wb_by_cma[p_cma]['parsed'].get('condoRents') or {}
            if p_cma == '2270':
                sub_area = map_toronto_condo_subarea('2270', agg['primaryZoneCode'])
                if sub_area and sub_area in c_map:
                    h['condoRents'] = c_map[sub_area]
                    h['condoRentScope'] = 'subarea'
                elif 'Toronto CMA' in c_map:
                    h['condoRents'] = c_map['Toronto CMA']
                    h['condoRentScope'] = 'cma'
            elif c_map:
                cma_key = wb_by_cma[p_cma]['cmaFallbackKey']
                cma_condo = c_map.get(cma_key) or next(
                    (v for k, v in c_map.items() if 'cma' in k.lower()),
                    None
                )
                if cma_condo:
                    h['condoRents'] = cma_condo
                    h['condoRentScope'] = 'cma'

            # Keep legacy census.cmhcRent2Br2025 synchronized with corrected zone 2BR
            if agg['rents'].get('br2') is not None:
                n['census']['cmhcRent2Br2025'] = agg['rents']['br2']

            # Recompute honest multi-axis housing confidence:
            # 'high' requires neighbourhood/CT income + observed zone-level CMHC rent (a/b)
            # AND neighbourhood-level purchase prices (NEVER flat municipal/CMA CSD values).
            inc_scope = h.get('incomeScope') or 'municipality'
            val_scope = h.get('dwellingValueScope') or 'municipality'
            q2 = (agg['rentQuality'] or {}).get('br2')
            has_val = bool(n['census'].get('medianDwellingValue'))
            h['evidence'] = {
                'income': inc_scope,
                'rent': 'zone_polygon' if agg['rentScope'] == 'zone' else 'cma_fallback',
                'price': val_scope,
            }
            if (
                agg['rentScope'] == 'zone'
                and agg['rentStatus'].get('br2') == 'observed'
                and q2 in ('a', 'b')
                and inc_scope in ('neighbourhood', 'census_tract')
                and val_scope == 'neighbourhood'
                and has_val
            ):
                h['confidence'] = 'high'
            elif inc_scope in ('neighbourhood', 'census_tract') and has_val:
                h['confidence'] = 'medium'
            else:
                h['confidence'] = 'low'

            for bk in BED_KEYS:
                overall_status[bk][agg['rentStatus'][bk]] += 1

        # Update meta.sources note
        sources = data.get('meta', {}).get('sources', [])
        kept = [s for s in sources if s.get('category') != 'CMHC Survey Zone Crosswalk (v2.1)']
        kept.append({
            'category': 'CMHC Survey Zone Crosswalk (v2.1)',
            'name': 'CMHC HMIP 2026 Survey_Zone Polygons weighted by StatCan PMD DBPOP (Table 1.1.9 vacant asking + Table 1.1.2 occupied + Table 4.1.2 condo rents)',
            'period': 'Oct 2026',
            'url': 'https://geospatial.cmhc-schl.gc.ca/server/rest/services/CMHC_APPS/HMIP_CURRENT_CAWD/MapServer/2',
        })
        data['meta']['sources'] = kept

        with open(data_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

        n_tot = len(data['neighbourhoods'])
        overall_total += n_tot
        overall_changed += changed
        print(f'  [{metro_id:<10}] {n_tot:>3} areas | zone_changed={changed:>3} | multi_zone={multi_zone:>3} | basis={dict(basis_counts)}')

    print(f'CMHC 2026 polygon crosswalk complete: {overall_changed}/{overall_total} areas updated.')
    for bk in BED_KEYS:
        print(f'  rentStatus[{bk:<6}]: {dict(overall_status[bk])}')


def refresh_v20_routing_single_date():
    """Rebuild the 4 v2.0 routing bundles using fixed single-date GTFS calendar + cached OSRM."""
    specs = [
        ('edmonton', [('ETS', os.path.join(V20_DIR, 'gtfs_edmonton.zip'))]),
        ('hamilton', [('HSR', os.path.join(V20_DIR, 'gtfs_hamilton.zip')), ('GO', os.path.join(V13_DIR, 'gtfs_go.zip'))]),
        ('quebec', [('RTC', os.path.join(V20_DIR, 'gtfs_quebec.zip'))]),
        ('winnipeg', [('WinnipegTransit', os.path.join(V20_DIR, 'gtfs_winnipeg.zip'))]),
    ]
    for metro_id, feeds in specs:
        t0 = time.time()
        jpath = os.path.join(ROOT, METRO_PATHS[metro_id][0])
        data = json.load(open(jpath, encoding='utf-8'))
        anchors = list(data.get('meta', {}).get('commuteAnchors') or [])
        origins = data['neighbourhoods']

        all_conns = []
        all_stops = {}
        all_rapid = set()
        service_dates = {}
        for ag_tag, zp in feeds:
            conns, stops, rapid, sdate = v13.parse_gtfs_weekday_connections(zp, ag_tag, return_service_date=True)
            service_dates[ag_tag] = sdate
            all_conns.extend(conns)
            all_stops.update(stops)
            all_rapid.update(rapid)
            print(f'  [{metro_id}] loaded {ag_tag} (date={sdate}): {len(stops):,} stops, {len(conns):,} morning conns')

        all_conns.sort(key=lambda x: x[0], reverse=True)
        footpaths = v13.build_transfer_footpaths(all_stops)
        go_zp = next((zp for ag, zp in feeds if ag == 'GO'), None)
        go_stop_zones, go_fare_map = v13.load_go_fare_table(go_zp) if go_zp else ({}, {})
        transit_res = v13.compute_best_morning_transit(
            origins, anchors, all_conns, all_stops, all_rapid, footpaths,
            go_stop_zones=go_stop_zones, go_fare_map=go_fare_map
        )

        osrm_cache = os.path.join(V20_DIR, f'osrm_{metro_id}.json')
        drive_res = json.load(open(osrm_cache, encoding='utf-8'))

        routes = {}
        union_hits = 0
        for n in origins:
            oid = n['id']
            routes[oid] = {}
            for a in anchors:
                aid = a['id']
                tr = transit_res[oid][aid]
                dr = drive_res[oid][aid]
                rec = {
                    't': tr['t'],
                    'tx': tr['tx'],
                    'ag': tr['ag'],
                    'd': v13.calibrate_peak_drive(dr['df'], metro_id),
                    'df': dr['df'],
                    'km': dr['km'],
                }
                if tr.get('gf') is not None:
                    rec['gf'] = tr['gf']
                routes[oid][aid] = rec
            ut = routes[oid]['union']['t']
            if ut is not None:
                n['transit']['doorToUnionMins'] = ut
                union_hits += 1

        mult, urban_add = v13.PEAK_DRIVE_CALIBRATION.get(metro_id, (v13.PEAK_DRIVE_FACTOR, 2))
        bundle = {
            'metroId': metro_id,
            'generatedAtUtc': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'transitMethod': 'Reverse CSA morning-peak walk+transit GTFS (single weekday service date, exact arrival tracking across 08:05-09:05, <=3 transfers)',
            'drivingMethod': f'OSRM OpenStreetMap road network (AM-peak calibrated: free-flow x {mult:.2f} + {urban_add}m urban overhead)',
            'agencies': [ag for ag, _ in feeds],
            'gtfsServiceDates': service_dates,
            'anchors': anchors,
            'routes': routes,
        }
        if go_zp:
            bundle['goFareSource'] = 'Metrolinx GO GTFS fare_attributes.txt + fare_rules.txt (exact station-zone cash fare CAD)'
        rpath = os.path.join(ROUTING_DIR, f'{metro_id}-routing.json')
        with open(rpath, 'w', encoding='utf-8') as f:
            json.dump(bundle, f, separators=(',', ':'), ensure_ascii=False)
        with open(jpath, 'w', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

        pct = union_hits / max(1, len(origins)) * 100
        print(f'=> {metro_id:<10}: GTFS downtown={union_hits}/{len(origins)} ({pct:.1f}%) | dates={service_dates} | {time.time()-t0:.1f}s')


def main():
    print('=== [1/2] Official CMHC 2026 Survey_Zone Polygon Crosswalk ===')
    run_cmhc_crosswalk()
    print('=== [2/2] Refreshing v2.0 Routing Bundles (Single-Date GTFS) ===')
    refresh_v20_routing_single_date()
    print('v2.1 accuracy enrichment complete.')


if __name__ == '__main__':
    main()
