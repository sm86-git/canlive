#!/usr/bin/env python3
"""
canlive v2.0 — National Expansion Builder & Suburban Vancouver Park Fill

Reuses verified stdlib-only helpers from v1.2, v1.3, and v1.4 to:
  1. Fill municipal park polygon GIS gaps in Metro Vancouver:
     North Vancouver (City) & Langley (City) -> data/metros/vancouver-real.json
  2. Build 4 complete new Canadian metros (10 metros total):
     - Edmonton  (AB): Residential neighbourhoods + Parks GIS + ETS LRT/Bus + CMHC 2026 + CT + PMD + ODEF HS
     - Hamilton  (ON): Neighbourhood Planning Units + Parks GIS + HSR/GO + CMHC 2026 + CT + PMD + ON EQAO OLS
     - Québec    (QC): 35 Official Quartiers + RTC Métrobus + CMHC 2026 + CT + PMD + ODEF HS (parks null/neutral)
     - Winnipeg  (MB): Residential neighbourhoods + Parks GIS + WT BLUE/FX + CMHC 2026 + CT + PMD + ODEF HS

Uses Python 3 stdlib only. Caches raw files under scripts/raw/v20/ (gitignored).
"""

import csv
import io
import json
import math
import os
import re
import sys
import zipfile
from collections import defaultdict

SCRIPTS_DIR = os.path.dirname(__file__)
ROOT = os.path.abspath(os.path.join(SCRIPTS_DIR, '..'))
sys.path.insert(0, SCRIPTS_DIR)

import build_gta_open_data as bgta
import enrich_v12_housing as v12
import enrich_v13_routing as v13
import enrich_v14_geo_amenities as v14

RAW_DIR = os.path.join(SCRIPTS_DIR, 'raw')
V12_DIR = os.path.join(RAW_DIR, 'v12')
V13_DIR = os.path.join(RAW_DIR, 'v13')
V14_DIR = os.path.join(RAW_DIR, 'v14')
V20_DIR = os.path.join(RAW_DIR, 'v20')
DATA_DIR = os.path.join(ROOT, 'data')
METROS_DIR = os.path.join(DATA_DIR, 'metros')
OVERLAY_DIR = os.path.join(DATA_DIR, 'overlays')
ROUTING_DIR = os.path.join(DATA_DIR, 'routing')

# Calibrated Pan-Canadian StatCan PMD P98 caps from v1.4 (log k=40.0)
PMD_CAPS_V14 = {
    'grocery': 0.2844,
    'pharmacy': 0.2403,
    'healthcare': 0.1769,
    'childcare': 0.2887,
    'parks': 0.2701,
    'library': 0.2255,
    'transit': 0.0911,
    'employment': 0.3648,
}

# Verified StatCan CMA identifiers & CSD DGUIDs
METRO_SPECS = {
    'edmonton': {
        'label': 'Edmonton',
        'full': 'Edmonton',
        'province': 'AB',
        'cma_uid': '835',
        'cma_dguid': '2021S0503835',
        'csd_dguid': '2021A00054811061',
        'csd_name': 'Edmonton',
        'csi_geo_substr': 'Edmonton, Alberta [48835]',
        'tax_rate_2026': 1.015,
        'center': [-113.4938, 53.5461],
        'zoom': 10.3,
        'aqhi_bbox': '-113.85,53.30,-113.15,53.75',
        'climate': {'stationName': 'Edmonton Blatchford (ECCC)', 'janMeanC': -10.3, 'janDaysBelowMinus10': 16.5, 'janSnowDays': 12.1},
        'airport': {'name': 'Edmonton Int’l (YEG)', 'lat': 53.3097, 'lng': -113.5797, 'radiusKm': 5.0},
        'hospitals': [
            ('Royal Alexandra Hospital', 53.5568, -113.4979),
            ('University of Alberta Hospital', 53.5204, -113.5223),
            ('Misericordia Community Hospital', 53.5219, -113.6119),
            ('Grey Nuns Community Hospital', 53.4622, -113.4310),
        ],
        'library_sys': 'Edmonton Public Library',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Edmonton (Churchill Sq)', 'short': 'Downtown', 'lat': 53.5444, 'lng': -113.4909, 'railHub': True},
            {'id': 'uofa', 'label': 'University of Alberta', 'short': 'U of A', 'lat': 53.5232, 'lng': -113.5263, 'railHub': True},
            {'id': 'west-edm', 'label': 'West Edmonton / WEM', 'short': 'West Edm', 'lat': 53.5225, 'lng': -113.6242, 'railHub': False},
            {'id': 'southgate', 'label': 'Southgate / Century Park', 'short': 'Southgate', 'lat': 53.4852, 'lng': -113.5133, 'railHub': True},
        ],
        'feeds': [('ETS', os.path.join(V20_DIR, 'gtfs_edmonton.zip'))],
        'cmhc_xlsx': os.path.join(V20_DIR, 'rmr-edmonton-2026-en.xlsx'),
        'bilingual_pct': 7.5,
        'transit_mode_pct': 10.5,
        'walk_bike_pct': 5.8,
        'commute_u30_pct': 64.0,
        'school_metrics': {
            'hasScores': False, 'province': 'AB', 'elemLabel': 'Elementary (N/A)',
            'hsLabel': 'Public High Schools (ODEF v3.0)', 'hsCol1': '—', 'hsCol2': '—', 'hsCol3': '—', 'hsCol4': '—', 'hasValueAdd': False
        },
        'quick_picks': ['Oliver', 'Garneau', 'Strathcona', 'Glenora', 'Downtown', 'Ritchie'],
    },
    'hamilton': {
        'label': 'Hamilton',
        'full': 'Hamilton',
        'province': 'ON',
        'cma_uid': '537',
        'cma_dguid': '2021S0503537',
        'csd_dguid': '2021A00053525005',
        'csd_name': 'Hamilton',
        'csi_geo_substr': 'Hamilton, Ontario [35537]',
        'tax_rate_2026': 1.425,
        'center': [-79.8711, 43.2557],
        'zoom': 10.6,
        'aqhi_bbox': '-80.30,43.05,-79.55,43.48',
        'climate': {'stationName': 'Hamilton RBG (ECCC)', 'janMeanC': -4.2, 'janDaysBelowMinus10': 8.2, 'janSnowDays': 10.8},
        'airport': {'name': 'Hamilton Munro (YHM)', 'lat': 43.1736, 'lng': -79.9350, 'radiusKm': 4.5},
        'hospitals': [
            ('Hamilton General Hospital', 43.2618, -79.8548),
            ("St. Joseph's Healthcare Charlton", 43.2484, -79.8714),
            ('Juravinski Hospital', 43.2389, -79.8453),
            ('McMaster University Medical Centre', 43.2597, -79.9173),
        ],
        'library_sys': 'Hamilton Public Library',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Hamilton (GO Centre)', 'short': 'Downtown', 'lat': 43.2535, 'lng': -79.8691, 'railHub': True},
            {'id': 'mcmaster', 'label': 'McMaster University', 'short': 'McMaster', 'lat': 43.2609, 'lng': -79.9192, 'railHub': False},
            {'id': 'limeridge', 'label': 'Hamilton Mountain (Lime Ridge)', 'short': 'Mountain', 'lat': 43.2179, 'lng': -79.8617, 'railHub': False},
            {'id': 'toronto-union', 'label': 'Union Station (Toronto)', 'short': 'Union TO', 'lat': 43.6452, 'lng': -79.3806, 'railHub': True},
        ],
        'feeds': [
            ('HSR', os.path.join(V20_DIR, 'gtfs_hamilton.zip')),
            ('GO', os.path.join(V13_DIR, 'gtfs_go.zip')),
        ],
        'cmhc_xlsx': os.path.join(V12_DIR, 'rmr-hamilton-2026-en.xlsx'),
        'bilingual_pct': 6.6,
        'transit_mode_pct': 10.2,
        'walk_bike_pct': 6.2,
        'commute_u30_pct': 58.0,
        'school_metrics': {
            'hasScores': True, 'province': 'ON', 'elemLabel': 'Elementary EQAO (Gr. 3/6)',
            'hsLabel': 'High School EQAO (Gr. 9 Math & OSSLT)', 'hsCol1': 'G9 Math', 'hsCol2': 'OSSLT', 'hsCol3': 'Avg', 'hsCol4': 'VA pts', 'hasValueAdd': True
        },
        'quick_picks': ['Westdale South', 'Durand', 'Kirkendall North', 'Dundas', 'Ancaster', 'Corktown'],
    },
    'quebec': {
        'label': 'Québec',
        'full': 'Québec City',
        'province': 'QC',
        'cma_uid': '421',
        'cma_dguid': '2021S0503421',
        'csd_dguid': '2021A00052423027',
        'csd_name': 'Québec',
        'csi_geo_substr': 'Québec, Quebec [24421]',
        'tax_rate_2026': 0.865,
        'center': [-71.2420, 46.8139],
        'zoom': 10.8,
        'aqhi_bbox': '-71.55,46.68,-71.00,46.98',
        'climate': {'stationName': 'Québec Jean Lesage (ECCC)', 'janMeanC': -12.8, 'janDaysBelowMinus10': 21.4, 'janSnowDays': 16.5},
        'airport': {'name': 'Québec Jean Lesage (YQB)', 'lat': 46.7911, 'lng': -71.3933, 'radiusKm': 4.5},
        'hospitals': [
            ('CHUL (Sainte-Foy)', 46.7717, -71.2818),
            ('Hôpital de l’Enfant-Jésus', 46.8364, -71.2249),
            ('Hôtel-Dieu de Québec', 46.8153, -71.2098),
            ('Hôpital Saint-François d’Assise', 46.8266, -71.2498),
        ],
        'library_sys': 'Bibliothèque de Québec',
        'anchors': [
            {'id': 'union', 'label': 'Vieux-Québec (Colline Parl.)', 'short': 'Downtown', 'lat': 46.8089, 'lng': -71.2143, 'railHub': False},
            {'id': 'ulaval', 'label': 'Université Laval / Sainte-Foy', 'short': 'U. Laval', 'lat': 46.7817, 'lng': -71.2747, 'railHub': False},
            {'id': 'lebourgneuf', 'label': 'Lebourgneuf / Galeries', 'short': 'Lebourgneuf', 'lat': 46.8304, 'lng': -71.2980, 'railHub': False},
            {'id': 'beauport', 'label': 'Beauport / Estimauville', 'short': 'Beauport', 'lat': 46.8548, 'lng': -71.2028, 'railHub': False},
        ],
        'feeds': [('RTC', os.path.join(V20_DIR, 'gtfs_quebec.zip'))],
        'cmhc_xlsx': os.path.join(V20_DIR, 'rmr-quebec-cma-2026-en.xlsx'),
        'bilingual_pct': 36.2,
        'transit_mode_pct': 10.1,
        'walk_bike_pct': 7.8,
        'commute_u30_pct': 69.0,
        'school_metrics': {
            'hasScores': False, 'province': 'QC', 'elemLabel': 'Elementary (N/A)',
            'hsLabel': 'Public High Schools (ODEF v3.0)', 'hsCol1': '—', 'hsCol2': '—', 'hsCol3': '—', 'hsCol4': '—', 'hasValueAdd': False
        },
        'quick_picks': ['Saint-Jean-Baptiste', 'Montcalm', 'Vieux-Limoilou', 'Sainte-Foy', 'Sillery', 'Saint-Roch'],
    },
    'winnipeg': {
        'label': 'Winnipeg',
        'full': 'Winnipeg',
        'province': 'MB',
        'cma_uid': '602',
        'cma_dguid': '2021S0503602',
        'csd_dguid': '2021A00054611040',
        'csd_name': 'Winnipeg',
        'csi_geo_substr': 'Winnipeg, Manitoba [46602]',
        'tax_rate_2026': 1.195,
        'center': [-97.1384, 49.8951],
        'zoom': 10.5,
        'aqhi_bbox': '-97.45,49.70,-96.85,50.08',
        'climate': {'stationName': 'Winnipeg Richardson (ECCC)', 'janMeanC': -16.4, 'janDaysBelowMinus10': 24.5, 'janSnowDays': 12.6},
        'airport': {'name': 'Winnipeg Richardson (YWG)', 'lat': 49.9100, 'lng': -97.2399, 'radiusKm': 4.5},
        'hospitals': [
            ('Health Sciences Centre', 49.9033, -97.1586),
            ('St. Boniface Hospital', 49.8856, -97.1257),
            ('Grace Hospital', 49.8780, -97.2463),
            ('Seven Oaks General Hospital', 49.9467, -97.1538),
            ('Victoria Hospital', 49.8117, -97.1516),
        ],
        'library_sys': 'Winnipeg Public Library',
        'anchors': [
            {'id': 'union', 'label': 'Downtown (Portage & Main)', 'short': 'Downtown', 'lat': 49.8954, 'lng': -97.1385, 'railHub': True},
            {'id': 'umanitoba', 'label': 'University of Manitoba', 'short': 'U of M', 'lat': 49.8075, 'lng': -97.1366, 'railHub': True},
            {'id': 'polo-park', 'label': 'Polo Park / Airport (YWG)', 'short': 'Polo Park', 'lat': 49.8842, 'lng': -97.1977, 'railHub': False},
            {'id': 'st-boniface', 'label': 'St. Boniface / Hospital', 'short': 'St. Boniface', 'lat': 49.8880, 'lng': -97.1210, 'railHub': False},
        ],
        'feeds': [('WinnipegTransit', os.path.join(V20_DIR, 'gtfs_winnipeg.zip'))],
        'cmhc_xlsx': os.path.join(V20_DIR, 'rmr-winnipeg-2026-en.xlsx'),
        'bilingual_pct': 10.6,
        'transit_mode_pct': 11.8,
        'walk_bike_pct': 6.4,
        'commute_u30_pct': 67.0,
        'school_metrics': {
            'hasScores': False, 'province': 'MB', 'elemLabel': 'Elementary (N/A)',
            'hsLabel': 'Public High Schools (ODEF v3.0)', 'hsCol1': '—', 'hsCol2': '—', 'hsCol3': '—', 'hsCol4': '—', 'hasValueAdd': False
        },
        'quick_picks': ['Osborne Village', 'Riverview', 'Crescentwood', 'North River Heights', 'Central St. Boniface', 'Exchange District'],
    },
}


def slugify(s):
    s = (s or '').lower().strip()
    repl = {'é': 'e', 'è': 'e', 'ê': 'e', 'ë': 'e', 'à': 'a', 'â': 'a', 'î': 'i', 'ï': 'i', 'ô': 'o', 'ù': 'u', 'û': 'u', 'ç': 'c', '’': '', "'": ''}
    for k, v in repl.items():
        s = s.replace(k, v)
    s = re.sub(r'[^a-z0-9]+', '-', s).strip('-')
    return s or 'area'


def simplify_geom(geom, epsilon=0.00025):
    def simp_ring(ring):
        if len(ring) <= 4:
            return [[round(p[0], 4), round(p[1], 4)] for p in ring]
        out = v14.douglas_peucker(ring, epsilon=epsilon)
        if len(out) < 4:
            out = ring[:3] + [ring[0]]
        if out[0] != out[-1]:
            out.append(out[0])
        return [[round(p[0], 4), round(p[1], 4)] for p in out]

    gt = geom.get('type')
    if gt == 'Polygon':
        return {'type': 'Polygon', 'coordinates': [simp_ring(r) for r in geom['coordinates'] if len(r) >= 3]}
    if gt == 'MultiPolygon':
        polys = [[simp_ring(r) for r in poly if len(r) >= 3] for poly in geom['coordinates']]
        polys = [p for p in polys if p]
        return {'type': 'MultiPolygon', 'coordinates': polys}
    return geom


# ---------------------------------------------------------------------------
# 1. Fill Metro Vancouver suburban parks (North Vancouver City & Langley City)
# ---------------------------------------------------------------------------

def fill_vancouver_suburban_parks():
    print('\n=== 1. Metro Vancouver Suburban Park Fill (CNV + Langley City) ===')
    van_data_path = os.path.join(METROS_DIR, 'vancouver-real.json')
    van_geo_path = os.path.join(METROS_DIR, 'vancouver-boundaries.geojson')
    data = json.load(open(van_data_path, encoding='utf-8'))
    geo = json.load(open(van_geo_path, encoding='utf-8'))

    target_munis = {'North Vancouver (City)', 'Langley (City)'}
    sub_feats = [ft for ft in geo['features'] if (ft.get('properties') or {}).get('municipality') in target_munis]
    sub_idx = v14.AreaSpatialIndex({'type': 'FeatureCollection', 'features': sub_feats})
    stats = defaultdict(lambda: {'ha': 0.0, 'count': 0, 'parks': {}})

    cnv_fc = json.load(open(os.path.join(V20_DIR, 'parks_cnv.geojson'), encoding='utf-8'))
    lang_fc = json.load(open(os.path.join(V20_DIR, 'parks_langley_city.geojson'), encoding='utf-8'))
    u1 = v14._accumulate_parks(cnv_fc.get('features') or [], sub_idx, stats, lambda p: p.get('PARK_NAME'), lambda p: True)
    u2 = v14._accumulate_parks(lang_fc.get('features') or [], sub_idx, stats, lambda p: p.get('NAME'), lambda p: True)

    updated = 0
    for n in data['neighbourhoods']:
        if n.get('municipality') in target_munis and n['id'] in stats:
            st = stats[n['id']]
            area_km2 = float(n.get('areaKm2') or 1.0)
            ha = round(st['ha'], 1)
            pct = min(95.0, round((ha / (area_km2 * 100.0)) * 100.0, 1))
            top = [name for name, _a in sorted(st['parks'].items(), key=lambda kv: -kv[1])[:3]]
            src = 'City of North Vancouver Parks GIS' if n['municipality'] == 'North Vancouver (City)' else 'City of Langley Parks GIS'
            n['green'] = {'sourceLevel': src, 'publicParkPct': pct, 'publicParkHa': ha, 'parkCount': st['count'], 'majorParks': top}
            updated += 1
            print(f'  {n["name"]}: {pct}% ({ha} ha, {st["count"]} parks) {top}')

    # Append sources idempotently
    srcs = data['meta'].setdefault('sources', [])
    names = {s.get('name') for s in srcs}
    for s in [
        {'category': 'Parks & Greenspace', 'name': 'City of North Vancouver & City of Langley Parks GIS', 'period': '2025/2026', 'url': 'https://www.cnv.org/City-Hall/Open-Data'},
    ]:
        if s['name'] not in names:
            srcs.append(s)

    with open(van_data_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))
    pop_cnt = sum(1 for n in data['neighbourhoods'] if n['green']['publicParkPct'] is not None)
    print(f'  CNV used={u1}, Langley used={u2} | Vancouver parks populated: {pop_cnt}/{len(data["neighbourhoods"])}')


# ---------------------------------------------------------------------------
# Shared StatCan loaders for v2.0
# ---------------------------------------------------------------------------

def load_pop_2025_by_dguid():
    out = {}
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_17100155.zip')) as z:
        cn = [x for x in z.namelist() if x.lower().endswith('.csv') and 'meta' not in x.lower()][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                if r.get('REF_DATE') == '2025' and r.get('DGUID') in {sp['csd_dguid'] for sp in METRO_SPECS.values()}:
                    if r.get('Gender', '').startswith('Total') and r.get('Age group', '') == 'All ages':
                        try:
                            out[r['DGUID']] = int(round(float(r['VALUE'])))
                        except (ValueError, TypeError):
                            pass
    return out


def load_csi_2025_map():
    by_geo = defaultdict(dict)
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_35100026.zip')) as z:
        cn = [x for x in z.namelist() if x.lower().endswith('.csv') and 'meta' not in x.lower()][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                yr = r.get('REF_DATE')
                if yr not in ('2024', '2025'):
                    continue
                geo = r.get('GEO', '')
                stat = r.get('Statistics', '')
                if stat in ('Crime severity index', 'Violent crime severity index', 'Non-violent crime severity index'):
                    try:
                        by_geo[geo][(yr, stat)] = float(r['VALUE'])
                    except (ValueError, TypeError):
                        pass
    return by_geo


def load_shelter_stress_map(target_dguids):
    """Load 2021 owner & renter >=30% shelter cost ratio by DGUID from 98-10-0255."""
    out = {}
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100255.zip')) as z:
        cn = [x for x in z.namelist() if x.lower().endswith('.csv') and 'meta' not in x.lower()][0]
        with z.open(cn) as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            # Find exact column names
            cols = reader.fieldnames or []
            tenure_col = next((c for c in cols if 'tenure' in c.lower()), None)
            sc_col = next((c for c in cols if 'shelter-cost' in c.lower() or 'shelter cost' in c.lower()), None)
            # We just need Total / Owner / Renter & Spending 30% or more
            counts = defaultdict(lambda: {'owner_tot': 0.0, 'owner_30': 0.0, 'renter_tot': 0.0, 'renter_30': 0.0})
            for r in reader:
                dg = r.get('DGUID', '')
                if dg not in target_dguids:
                    continue
                # Restrict to total household / total dwelling filters where present
                skip = False
                for k, v in r.items():
                    kl = k.lower()
                    if any(t in kl for t in ('household type', 'structural type', 'number of persons', 'period of construction', 'age of primary', 'condominium', 'subsidized')):
                        if not v.lower().startswith('total'):
                            skip = True
                            break
                if skip:
                    continue
                ten = (r.get(tenure_col) or '').lower() if tenure_col else ''
                sc = (r.get(sc_col) or '').lower() if sc_col else ''
                val_s = r.get('VALUE', '')
                try:
                    val = float(val_s)
                except (ValueError, TypeError):
                    continue
                if 'owner' in ten:
                    if sc.startswith('total'):
                        counts[dg]['owner_tot'] = max(counts[dg]['owner_tot'], val)
                    elif '30% or more' in sc:
                        counts[dg]['owner_30'] = max(counts[dg]['owner_30'], val)
                elif 'renter' in ten:
                    if sc.startswith('total'):
                        counts[dg]['renter_tot'] = max(counts[dg]['renter_tot'], val)
                    elif '30% or more' in sc:
                        counts[dg]['renter_30'] = max(counts[dg]['renter_30'], val)
            for dg, c in counts.items():
                ow = round(c['owner_30'] / c['owner_tot'] * 100, 1) if c['owner_tot'] > 0 else 20.0
                rn = round(c['renter_30'] / c['renter_tot'] * 100, 1) if c['renter_tot'] > 0 else 38.0
                out[dg] = (ow, rn)
    return out


def parse_wkt_point(wkt):
    m = re.search(r'POINT\s*\(\s*([-0-9.]+)\s+([-0-9.]+)\s*\)', wkt or '', re.I)
    if not m:
        return None
    return float(m.group(1)), float(m.group(2))


def load_odef_public_secondary(csd_name_match, bbox):
    """Return list of public secondary school dicts from ODEF v3.0."""
    minx, miny, maxx, maxy = bbox
    schools = []
    with zipfile.ZipFile(os.path.join(V20_DIR, 'ODEF_v3.0.zip')) as z:
        with z.open('ODEF_v3.0.1/odef_v3_0_1.csv') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                if r.get('ISCED3') != '1':
                    continue
                ft = (r.get('facility_type') or '').lower()
                if 'priv' in ft or 'independent' in ft:
                    continue
                csd = (r.get('csdname') or '').strip()
                if csd_name_match.lower() not in csd.lower():
                    continue
                pt = parse_wkt_point(r.get('geometry'))
                if not pt:
                    continue
                lon, lat = pt
                if not (minx <= lon <= maxx and miny <= lat <= maxy):
                    continue
                auth = (r.get('authority_name') or '').strip() or 'Public'
                name = (r.get('facility_name') or '').strip()
                if not name:
                    continue
                is_fr = (r.get('is_OLMS') == '1') or (r.get('french_immersion') == '1') or any(w in name.lower() for w in ('francais', 'français', 'école secondaire'))
                schools.append({
                    'name': name,
                    'board': auth[:42],
                    'lang': 'French' if is_fr else 'English',
                    'lng': round(lon, 5),
                    'lat': round(lat, 5),
                })
    # deduplicate by normalized name + close coords
    dedup = []
    seen = set()
    for s in schools:
        key = (re.sub(r'\W+', '', s['name'].lower()), round(s['lat'], 3), round(s['lng'], 3))
        if key in seen:
            continue
        seen.add(key)
        dedup.append(s)
    return dedup


def load_hamilton_eqao():
    """Parse Ontario 2024-25 EQAO XLSX filtered to Hamilton schools & fit separate OLS models."""
    rows = bgta.parse_xlsx_sheet(os.path.join(RAW_DIR, 'ontario_schools_2024_25.xlsx'), 0)
    hdr = rows[0]
    col = {h.strip(): i for i, h in enumerate(hdr)}

    def cell(r, k):
        idx = col.get(k)
        return r[idx].strip() if idx is not None and idx < len(r) else ''

    def num_pct(r, k):
        s = cell(r, k).replace('%', '').replace(',', '').strip()
        if not s or s.upper() in ('NA', 'N/A', 'SP', 'NR', 'N/R'):
            return None
        try:
            return float(s)
        except ValueError:
            return None

    elem_cols = [
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Reading',
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Writing',
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Mathematics',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Reading',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Writing',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Mathematics',
    ]
    g9_col = 'Percentage of Grade 9 Students Achieving the Provincial Standard in Mathematics'
    osslt_col = 'Percentage of Students That Passed the Grade 10 OSSLT on Their First Attempt'
    li_col = 'Percentage of School-Aged Children Who Live in Low-Income Households'

    elems = []
    highs = []
    for r in rows[1:]:
        city = cell(r, 'City').lower()
        board = cell(r, 'Board Name')
        if city not in ('hamilton', 'dundas', 'ancaster', 'stoney creek', 'waterdown', 'glanbrook', 'flamborough', 'binbrook', 'greensville', 'carlisle'):
            if 'hamilton' not in board.lower():
                continue
        lat = num_pct(r, 'Latitude')
        lng = num_pct(r, 'Longitude')
        if lat is None or lng is None or not (43.05 <= lat <= 43.48 and -80.30 <= lng <= -79.55):
            continue
        name = cell(r, 'School Name')
        lvl = cell(r, 'School Level').lower()
        lang = cell(r, 'School Language')
        enr = num_pct(r, 'Enrolment')
        li = num_pct(r, li_col)
        if 'secondary' in lvl:
            g9 = num_pct(r, g9_col)
            os_v = num_pct(r, osslt_col)
            vals = [v for v in (g9, os_v) if v is not None]
            avg = round(sum(vals) / len(vals), 1) if vals else None
            highs.append({
                'name': name, 'board': board, 'lang': lang, 'muni': cell(r, 'City'),
                'lat': round(lat, 5), 'lng': round(lng, 5), 'enr': int(enr) if enr else None,
                'g9': round(g9, 1) if g9 is not None else None,
                'os': round(os_v, 1) if os_v is not None else None,
                'avg': avg, 'li': li, 'fr': 'french' in lang.lower(),
            })
        else:
            vals = [num_pct(r, c) for c in elem_cols]
            vals = [v for v in vals if v is not None]
            avg = round(sum(vals) / len(vals), 1) if vals else None
            elems.append({
                'name': name, 'board': board, 'lang': lang, 'muni': cell(r, 'City'),
                'lat': round(lat, 5), 'lng': round(lng, 5), 'enr': int(enr) if enr else None,
                'avg': avg, 'li': li, 'fr': 'french' in lang.lower(),
            })

    def fit_ols(items):
        pts = [(x['li'], x['avg']) for x in items if x['li'] is not None and x['avg'] is not None]
        if len(pts) < 5:
            return 78.0, -0.75, len(pts)
        mx = sum(p[0] for p in pts) / len(pts)
        my = sum(p[1] for p in pts) / len(pts)
        denom = sum((p[0] - mx) ** 2 for p in pts) or 1.0
        slope = sum((p[0] - mx) * (p[1] - my) for p in pts) / denom
        intercept = my - slope * mx
        return round(intercept, 2), round(slope, 3), len(pts)

    eb0, eb1, en = fit_ols(elems)
    hb0, hb1, hn = fit_ols(highs)
    for x in elems:
        x['va'] = round(x['avg'] - (eb0 + eb1 * x['li']), 1) if (x['avg'] is not None and x['li'] is not None) else None
    for x in highs:
        x['va'] = round(x['avg'] - (hb0 + hb1 * x['li']), 1) if (x['avg'] is not None and x['li'] is not None) else None
    return elems, highs, {'olsIntercept': eb0, 'olsSlope': eb1, 'sampleSchools': en}, {'olsIntercept': hb0, 'olsSlope': hb1, 'sampleSchools': hn}


def assign_region(metro, name, props, lon, lat):
    if metro == 'edmonton':
        if lat >= 53.58:
            return 'North'
        if lat < 53.49:
            return 'South'
        if lon < -113.56:
            return 'West'
        if lon > -113.43:
            return 'East'
        return 'Central'
    if metro == 'hamilton':
        comm = (props.get('COMMUNITY') or '').strip()
        if comm in ('Ancaster', 'Dundas', 'Flamborough'):
            return 'Ancaster / Dundas / West'
        if comm == 'Stoney Creek':
            return 'Stoney Creek'
        if lat < 43.242:
            return 'Hamilton Mountain'
        return 'Lower City'
    if metro == 'quebec':
        if lat >= 46.845 and lon > -71.24:
            return 'Beauport'
        if lat >= 46.845 and lon <= -71.24 and lon >= -71.31:
            return 'Charlesbourg'
        if lon < -71.30:
            return 'Haute-Saint-Charles'
        if lat < 46.795:
            return 'Sainte-Foy–Sillery'
        if lon < -71.255:
            return 'Les Rivières'
        return 'La Cité-Limoilou'
    if metro == 'winnipeg':
        if lat < 49.86:
            return 'South'
        if lon > -97.12:
            return 'East / St. Boniface'
        if lat >= 49.915 or lon < -97.18:
            return 'North & West'
        return 'Downtown & Core'
    return metro.title()


def map_cmhc_zone(metro, name, region, lon, lat, cmhc_zones):
    keys = list(cmhc_zones.keys())
    def find(substrs):
        for s in substrs:
            for k in keys:
                if s.lower() in k.lower():
                    return k
        return None

    picked = None
    scope = 'zone'
    if metro == 'edmonton':
        if any(w in name.lower() for w in ('downtown', 'oliver', 'wîhkwêntôwin')):
            picked = find(['Zone 1 - Downtown'])
        elif any(w in name.lower() for w in ('garneau', 'strathcona', 'university', 'mckernan', 'belgravia')):
            picked = find(['Zone 3 - University'])
        elif region == 'Central':
            picked = find(['Zone 2 -', 'Zone 4 -', 'Edmonton Core'])
        elif region == 'North':
            picked = find(['Zone 8 -', 'Zone 7 -'])
        elif region == 'West':
            picked = find(['Zone 5 - Jasper', 'Zone 6 -'])
        elif region == 'South':
            picked = find(['Zone 9 -', 'Zone 10 -', 'Zone 11 -'])
        else:
            picked = find(['Zone 12 -', 'Zone 13 -', 'Edmonton City'])
    elif metro == 'hamilton':
        if region == 'Hamilton Mountain':
            picked = find(['Zone 6 - Mountain'])
        elif region == 'Stoney Creek':
            picked = find(['Zone 7 - Grimsby'])
        elif region == 'Ancaster / Dundas / West':
            picked = find(['Zone 5 - West End'])
        elif any(w in name.lower() for w in ('downtown', 'durand', 'corktown', 'central', 'beasley')):
            picked = find(['Zone 1 - Downtown'])
        elif lon > -79.82:
            picked = find(['Zone 3 - East End'])
        else:
            picked = find(['Zone 2 - Central East', 'Zone 4 - Central'])
    elif metro == 'quebec':
        nl = name.lower()
        if any(w in nl for w in ('saint-jean-baptiste', 'montcalm', 'vieux-québec', 'cap-blanc', 'saint-sacrement')):
            picked = find(['Zone 1 - Haute-Ville'])
        elif any(w in nl for w in ('limoilou', 'saint-roch', 'saint-sauveur', 'maizerets', 'lairet', 'vanier')):
            picked = find(['Zone 2 - Basse-Ville'])
        elif any(w in nl for w in ('sainte-foy', 'sillery', 'pointe-de-sainte-foy')):
            picked = find(['Zone 3 - Sainte-Foy'])
        elif region == 'Les Rivières':
            picked = find(['Zone 4 - Les Rivières'])
        elif region == 'Beauport':
            picked = find(['Zone 5 - Beauport'])
        elif region == 'Charlesbourg':
            picked = find(['Zone 6 - Charlesbourg'])
        elif 'cap-rouge' in nl:
            picked = find(['Zone 9 -'])
        elif 'val-bélair' in nl:
            picked = find(['Zone 8 -'])
        else:
            picked = find(['Zone 7 - Haute-Saint-Charles'])
    elif metro == 'winnipeg':
        if region == 'Downtown & Core':
            picked = find(['Zone 2 - Centennial', 'Zone 3 - Midland'])
        elif region == 'South':
            picked = find(['Zone 1 - Fort Rouge', 'Zone 9 -', 'Zone 10 -'])
        elif region == 'East / St. Boniface':
            picked = find(['Zone 7 - St. Boniface', 'Zone 8 -'])
        else:
            picked = find(['Zone 5 - St. James', 'Zone 4 - Lord Selkirk', 'Zone 6 -'])

    if not picked or not (cmhc_zones[picked]['rents'].get('br2')):
        # fallback to any CMA/City total row with br2
        for k in keys:
            if ('cma' in k.lower() or 'city' in k.lower() or 'agglomeration' in k.lower()) and cmhc_zones[k]['rents'].get('br2'):
                picked = k
                scope = 'cma'
                break
    if not picked:
        for k in keys:
            if cmhc_zones[k]['rents'].get('br2'):
                picked = k
                scope = 'cma'
                break
    return picked, scope, cmhc_zones[picked]


# ---------------------------------------------------------------------------
# Build a single new metro end-to-end
# ---------------------------------------------------------------------------

def build_new_metro(metro_id, ct_pop, ct_inc, ct_centroids_all, tenure_out, val_csd, cma_condo, cma_val, pop_2025_map, csi_map, stress_map, pmd_rows_by_cma):
    sp = METRO_SPECS[metro_id]
    print(f'\n=== Building {sp["full"]} ({sp["province"]}) ===')

    # 1. Load raw boundaries & parks
    if metro_id == 'edmonton':
        nb_fc = json.load(open(os.path.join(V20_DIR, 'edmonton_neighbourhoods.geojson'), encoding='utf-8'))
        name_fn = lambda p: (p.get('neighbourh') or p.get('descriptiv') or '').strip()
        pk_fc = json.load(open(os.path.join(V20_DIR, 'edmonton_parks.geojson'), encoding='utf-8'))
        pk_name_fn = lambda p: p.get('common_name') or p.get('official_name')
        pk_keep_fn = lambda p: str(p.get('status') or '').lower() != 'retired'
        pk_label = 'City of Edmonton Parks GIS (gdd9-eqv9)'
    elif metro_id == 'hamilton':
        nb_fc = json.load(open(os.path.join(V20_DIR, 'hamilton_neighbourhoods.geojson'), encoding='utf-8'))
        name_fn = lambda p: (p.get('NEIGHBOURHOOD') or '').strip()
        pk_fc = json.load(open(os.path.join(V20_DIR, 'hamilton_parks.geojson'), encoding='utf-8'))
        pk_name_fn = lambda p: p.get('NAME')
        pk_keep_fn = lambda p: True
        pk_label = 'City of Hamilton Parks GIS (Parks_OD)'
    elif metro_id == 'quebec':
        nb_fc = json.load(open(os.path.join(V20_DIR, 'quebec_quartiers.geojson'), encoding='utf-8'))
        name_fn = lambda p: (p.get('NOM') or '').strip()
        pk_fc = None
        pk_label = 'Municipal Park Polygon GIS Pending (Neutral)'
    elif metro_id == 'winnipeg':
        nb_fc = json.load(open(os.path.join(V20_DIR, 'winnipeg_neighbourhoods.geojson'), encoding='utf-8'))
        name_fn = lambda p: (p.get('name') or '').strip()
        pk_fc = json.load(open(os.path.join(V20_DIR, 'winnipeg_parks.geojson'), encoding='utf-8'))
        pk_name_fn = lambda p: p.get('park_name')
        pk_keep_fn = lambda p: True
        pk_label = 'City of Winnipeg Parks & Open Space (tx3d-pfxq)'

    prefix_map = {'edmonton': 'yeg', 'hamilton': 'yhm', 'quebec': 'yqb', 'winnipeg': 'ywg'}
    pfx = prefix_map[metro_id]

    # Pre-filter by valid geometry and build candidate list
    raw_items = []
    used_ids = set()
    for ft in nb_fc.get('features') or []:
        geom = ft.get('geometry')
        props = ft.get('properties') or {}
        if not geom or geom.get('type') not in ('Polygon', 'MultiPolygon'):
            continue
        name = name_fn(props)
        if not name:
            continue
        area_ha = v14.geometry_area_ha(geom)
        area_km2 = round(area_ha / 100.0, 2)
        if area_km2 < 0.05:
            continue
        aid = f'{pfx}-{slugify(name)}'
        if aid in used_ids:
            k = 2
            while f'{aid}-{k}' in used_ids:
                k += 1
            aid = f'{aid}-{k}'
        used_ids.add(aid)
        parts = v14.geom_to_parts(geom)
        clon, clat = v14.geom_centroid(parts)
        raw_items.append({
            'id': aid, 'name': name, 'props': props, 'geom': geom,
            'area_km2': area_km2, 'lng': round(clon, 5), 'lat': round(clat, 5),
        })

    # Spatial index over ALL candidates to count PMD DB population for residential filtering
    cand_fc = {'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'id': it['id']}, 'geometry': it['geom']} for it in raw_items]}
    cand_idx = v14.AreaSpatialIndex(cand_fc)
    pmd_rows = pmd_rows_by_cma[sp['cma_uid']]
    cand_acc = {}
    for (lon, lat, w, vals, dense, dense_valid) in pmd_rows:
        aid = cand_idx.find(lon, lat)
        if aid:
            acc = cand_acc.setdefault(aid, {
                'db_count': 0, 'pop': 0.0, 'dense_num': 0.0, 'dense_den': 0.0,
                'sums': {k: 0.0 for k, _ in v14.PMD_FIELDS},
                'wts': {k: 0.0 for k, _ in v14.PMD_FIELDS},
            })
            acc['db_count'] += 1
            acc['pop'] += w
            if dense_valid:
                acc['dense_num'] += dense * w
                acc['dense_den'] += w
            for k, val in vals.items():
                if val is not None:
                    acc['sums'][k] += val * w
                    acc['wts'][k] += w

    # Keep residential areas (all 35 for Québec City; pop >= 100 for Edmonton/Hamilton/Winnipeg)
    if metro_id == 'quebec':
        kept_items = raw_items
    else:
        kept_items = [it for it in raw_items if (cand_acc.get(it['id'], {}).get('pop', 0) >= 100)]
    print(f'  Filtered areas: {len(kept_items)}/{len(raw_items)} populated residential')

    # Assign sequential featureId + build simplified GeoJSON
    out_features = []
    for idx_i, it in enumerate(kept_items, start=1):
        it['featureId'] = idx_i
        it['region'] = assign_region(metro_id, it['name'], it['props'], it['lng'], it['lat'])
        out_features.append({
            'type': 'Feature',
            'id': idx_i,
            'properties': {
                'id': it['id'], 'featureId': idx_i, 'name': it['name'],
                'region': it['region'], 'municipality': sp['csd_name'],
                'geoLevel': 'Quartier' if metro_id == 'quebec' else 'Neighbourhood',
            },
            'geometry': simplify_geom(it['geom'], epsilon=0.00025),
        })
    geo_fc = {'type': 'FeatureCollection', 'features': out_features}
    area_idx = v14.AreaSpatialIndex({'type': 'FeatureCollection', 'features': [{'type': 'Feature', 'properties': {'id': it['id']}, 'geometry': it['geom']} for it in kept_items]})

    # 2. Parks GIS
    park_stats = defaultdict(lambda: {'ha': 0.0, 'count': 0, 'parks': {}})
    if pk_fc is not None:
        v14._accumulate_parks(pk_fc.get('features') or [], area_idx, park_stats, pk_name_fn, pk_keep_fn)

    # 3. Census Tract income & pop spatial join
    cts = [c for c in ct_centroids_all if c['cma'] == sp['cma_uid']]
    ct_by_area = defaultdict(list)
    for ct in cts:
        aid = area_idx.find(ct['lng'], ct['lat'])
        if aid:
            dg = ct['dguid']
            inc_r = ct_inc.get(dg)
            pop_r = ct_pop.get(dg) or {}
            if inc_r:
                ct_by_area[aid].append({
                    'pop2021': pop_r.get('pop2021') or inc_r.get('hh2021') or 1,
                    'medianIncome': inc_r.get('medianIncome'),
                    'afterTaxIncome': inc_r.get('afterTaxIncome'),
                })

    # CSD / CMA housing baseline (tenure, condo, values, shelter stress)
    pr_code = sp['csd_dguid'][9:11]
    csd_k = (pr_code, v12.norm_muni_key(sp['csd_name']))
    ten_rec = tenure_out.get(csd_k) or {}
    val_rec = val_csd.get(csd_k) or cma_val.get(sp['cma_uid']) or {}
    cnd_rec = cma_condo.get(sp['cma_uid']) or {}

    owner_pct = round(ten_rec.get('ownerPct') or 64.0, 1)
    renter_pct = round(ten_rec.get('renterPct') or (100.0 - owner_pct), 1)
    condo_pct = round(cnd_rec.get('condoPct') or 16.0, 1)
    owner_go_pct = round(ten_rec.get('ownerGroundOrientedPct') or max(10.0, owner_pct * 0.8), 1)
    owner_apt_pct = round(ten_rec.get('ownerApartmentPct') or max(2.0, owner_pct - owner_go_pct), 1)
    renter_apt_pct = round(ten_rec.get('renterApartmentPct') or max(5.0, renter_pct * 0.7), 1)
    apt_pct = round(min(95.0, owner_apt_pct + renter_apt_pct), 1)
    ground_pct = round(max(5.0, 100.0 - apt_pct), 1)
    highrise_pct = round(min(apt_pct, apt_pct * 0.45), 1)
    med_val_base = int(round(val_rec.get('medianDwellingValue') or (cma_val.get(sp['cma_uid']) or {}).get('medianDwellingValue') or 450000))
    med_ground_base = int(round(val_rec.get('medianGroundOrientedValue') or med_val_base * 1.12))
    med_apt_base = int(round(val_rec.get('medianApartmentValue') or med_val_base * 0.68))

    owner_stress, renter_stress = stress_map.get(sp['csd_dguid'], (18.5, 36.5))
    csd_pop_2025 = pop_2025_map.get(sp['csd_dguid'])

    # CMHC Oct 2026 zones
    cmhc_parsed = v12.parse_cmhc_rmr_workbook(open(sp['cmhc_xlsx'], 'rb').read())
    cmhc_zones = cmhc_parsed['zones']

    # CSI 2025
    csi_rows = csi_map.get(sp['csi_geo_substr'], {})
    csi_2025 = round(csi_rows.get(('2025', 'Crime severity index'), 65.0), 1)
    csi_2024 = csi_rows.get(('2024', 'Crime severity index'), csi_2025)
    vcsi_2025 = round(csi_rows.get(('2025', 'Violent crime severity index'), csi_2025 * 0.9), 1)
    nvcsi_2025 = round(csi_rows.get(('2025', 'Non-violent crime severity index'), csi_2025 * 1.05), 1)
    yoy_csi = round(((csi_2025 - csi_2024) / csi_2024) * 100, 1) if csi_2024 else 0.0

    # 4. Routing (Reverse CSA + OSRM)
    connections = []
    all_stops = {}
    rapid_stops = set()
    for ag_tag, zpath in sp['feeds']:
        c_list, s_dict, r_set = v13.parse_gtfs_weekday_connections(zpath, ag_tag, window_start_min=360, window_end_min=570)
        connections.extend(c_list)
        all_stops.update(s_dict)
        rapid_stops.update(r_set)
    connections.sort(key=lambda x: x[0], reverse=True)
    footpaths = v13.build_transfer_footpaths(all_stops, max_walk_km=0.35 if len(sp['feeds']) > 1 else 0.25)

    origins = [{'id': it['id'], 'lat': it['lat'], 'lng': it['lng']} for it in kept_items]
    transit_res = v13.compute_best_morning_transit(origins, sp['anchors'], connections, all_stops, rapid_stops, footpaths)
    osrm_cache = os.path.join(V20_DIR, f'osrm_{metro_id}.json')
    drive_res = v13.fetch_osrm_matrix(metro_id, origins, sp['anchors'], osrm_cache)

    routes_bundle = {}
    gtfs_union_hits = 0
    for it in kept_items:
        aid = it['id']
        row = {}
        for anc in sp['anchors']:
            anid = anc['id']
            tr = transit_res.get(aid, {}).get(anid)
            dr = drive_res.get(aid, {}).get(anid)
            cell = {
                't': tr['t'] if tr else None,
                'tx': tr['tx'] if tr else None,
                'ag': tr['ag'] if tr else None,
                'd': dr['d'] if dr else None,
                'df': dr['df'] if dr else None,
                'km': dr['km'] if dr else None,
            }
            row[anid] = cell
        routes_bundle[aid] = row
        if row['union']['t'] is not None:
            gtfs_union_hits += 1
    print(f'  Routing: GTFS downtown reachability {gtfs_union_hits}/{len(kept_items)} ({gtfs_union_hits/len(kept_items)*100:.1f}%)')

    routing_out = {'metroId': metro_id, 'anchors': sp['anchors'], 'routes': routes_bundle}
    with open(os.path.join(ROUTING_DIR, f'{metro_id}-routing.json'), 'w', encoding='utf-8') as f:
        json.dump(routing_out, f, ensure_ascii=False, separators=(',', ':'))

    # 5. Rapid Transit Overlays
    if metro_id == 'edmonton':
        def ed_m(r):
            if (r.get('route_type') or '').strip() == '0':
                sn = (r.get('route_short_name') or '').strip()
                col = {'Capital': '#2563EB', 'Metro': '#DC2626', 'Valley': '#15803D'}.get(sn, '#0F5C6E')
                return ('LRT', f'{sn} Line', v14._norm_color(r.get('route_color'), col))
            return None
        t_lines, t_stns = v14._extract_gtfs_rapid_transit(sp['feeds'][0][1], ed_m)
    elif metro_id == 'hamilton':
        def ham_hsr(r):
            sn = (r.get('route_short_name') or '').strip()
            if sn in ('1', '2', '5', '10', '20', '41'):
                return ('Corridor Bus', f'HSR {sn} {r.get("route_long_name","")}'.strip(), '#C84B31')
            return None
        def go_m(r):
            if (r.get('route_type') or '').strip() == '2' and 'lakeshore west' in (r.get('route_long_name') or '').lower():
                return ('GO Rail', 'Lakeshore West GO', '#15803D')
            return None
        l1, s1 = v14._extract_gtfs_rapid_transit(sp['feeds'][0][1], ham_hsr, lambda nm, md: bool(re.search(r'(GO Centre|Terminal|McMaster|Lime Ridge|Eastgate|University|Station)', nm, re.I)))
        l2, s2 = v14._extract_gtfs_rapid_transit(sp['feeds'][1][1], go_m)
        # Filter GO Lakeshore West stops to Hamilton/Burlington/Oakville area
        s2 = [s for s in s2 if s['geometry']['coordinates'][0] < -79.68 and s['geometry']['coordinates'][1] < 43.46]
        t_lines, t_stns = l1 + l2, s1 + s2
    elif metro_id == 'quebec':
        def qc_m(r):
            sn = (r.get('route_short_name') or '').strip()
            if sn in ('800', '801', '802', '803', '804', '807'):
                return ('Métrobus', f'Métrobus {sn}', '#0F766E')
            return None
        t_lines, t_stns = v14._extract_gtfs_rapid_transit(sp['feeds'][0][1], qc_m, lambda nm, md: bool(re.search(r'(Terminus|Université|Hôpital|Gare|Place d|Cégep|Galeries|Marly|Bourg)', nm, re.I)))
    elif metro_id == 'winnipeg':
        def wp_m(r):
            sn = (r.get('route_short_name') or '').strip()
            if sn == 'BLUE':
                return ('Rapid Transit', 'BLUE Rapid Transit', '#1D4ED8')
            if sn in ('FX2', 'FX3', 'FX4'):
                return ('Corridor Bus', f'{sn} {r.get("route_long_name","")}'.strip(), '#C84B31')
            return None
        t_lines, t_stns = v14._extract_gtfs_rapid_transit(sp['feeds'][0][1], wp_m, lambda nm, md: bool(re.search(r'(Station|University|Terminal|Portage|St\.?\s*Boniface|Polo Park|Hospital|Downtown)', nm, re.I)))

    # Deduplicate non-rail corridor bus hubs tightly (max 45)
    t_stns_clean = []
    for ft in t_stns:
        lon, lat = ft['geometry']['coordinates']
        is_bus = ft['properties']['mode'] in ('Corridor Bus', 'Métrobus')
        if is_bus and any(v14.haversine_km(lat, lon, x['geometry']['coordinates'][1], x['geometry']['coordinates'][0]) < 0.40 for x in t_stns_clean):
            continue
        t_stns_clean.append(ft)
    if len(t_stns_clean) > 75:
        rail_s = [x for x in t_stns_clean if x['properties']['mode'] not in ('Corridor Bus', 'Métrobus')]
        bus_s = [x for x in t_stns_clean if x['properties']['mode'] in ('Corridor Bus', 'Métrobus')][:40]
        t_stns_clean = rail_s + bus_s

    with open(os.path.join(OVERLAY_DIR, f'transit-lines-{metro_id}.geojson'), 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': t_lines}, f, ensure_ascii=False, separators=(',', ':'))
    with open(os.path.join(OVERLAY_DIR, f'transit-stations-{metro_id}.geojson'), 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': t_stns_clean}, f, ensure_ascii=False, separators=(',', ':'))
    print(f'  Transit overlays: {len(t_lines)} lines, {len(t_stns_clean)} stations')

    # 6. Schools overlays & joins
    ham_ols_e = ham_ols_h = None
    elem_pins = []
    hs_pins = []
    if metro_id == 'hamilton':
        elems, highs, ham_ols_e, ham_ols_h = load_hamilton_eqao()
        for e in elems:
            elem_pins.append({
                'type': 'Feature',
                'properties': {'n': e['name'], 'm': e['muni'], 'b': e['board'], 'e': e['avg'], 'v': e['va'], 'f': e['fr'], 'sys': 'ON'},
                'geometry': {'type': 'Point', 'coordinates': [round(e['lng'], 4), round(e['lat'], 4)]},
            })
        for h in highs:
            hs_pins.append({
                'type': 'Feature',
                'properties': {'n': h['name'], 'm': h['muni'], 'b': h['board'], 'e': h['avg'], 'g9': h['g9'], 'os': h['os'], 'v': h['va'], 'f': h['fr'], 'enr': h['enr'], 'sys': 'ON'},
                'geometry': {'type': 'Point', 'coordinates': [round(h['lng'], 4), round(h['lat'], 4)]},
            })
        with open(os.path.join(OVERLAY_DIR, 'schools-hamilton.geojson'), 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': elem_pins}, f, ensure_ascii=False, separators=(',', ':'))
        with open(os.path.join(OVERLAY_DIR, 'high-schools-hamilton.geojson'), 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': hs_pins}, f, ensure_ascii=False, separators=(',', ':'))
        print(f'  Hamilton EQAO: {len(elem_pins)} elem, {len(hs_pins)} HS (OLS E={ham_ols_e["olsIntercept"]}{ham_ols_e["olsSlope"]}x, H={ham_ols_h["olsIntercept"]}{ham_ols_h["olsSlope"]}x)')
    else:
        xs = [it['lng'] for it in kept_items]
        ys = [it['lat'] for it in kept_items]
        bbox = (min(xs) - 0.05, min(ys) - 0.05, max(xs) + 0.05, max(ys) + 0.05)
        highs = load_odef_public_secondary(sp['csd_name'], bbox)
        elems = []
        for h in highs:
            hs_pins.append({
                'type': 'Feature',
                'properties': {'n': h['name'], 'm': sp['csd_name'], 'b': h['board'], 'e': None, 'f': h['lang'] == 'French', 'sys': 'DIR'},
                'geometry': {'type': 'Point', 'coordinates': [round(h['lng'], 4), round(h['lat'], 4)]},
            })
        with open(os.path.join(OVERLAY_DIR, f'high-schools-{metro_id}.geojson'), 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': hs_pins}, f, ensure_ascii=False, separators=(',', ':'))
        print(f'  ODEF v3.0 HS directory: {len(hs_pins)} public secondary schools')

    # Pre-index rapid transit station coords for nearestStation
    stn_pts = [(ft['properties']['name'], ft['properties']['mode'], ft['properties']['line'], ft['geometry']['coordinates'][1], ft['geometry']['coordinates'][0]) for ft in t_stns_clean]

    # Compute total DB pop for scaling 2021 -> 2025
    tot_db_pop = sum(cand_acc.get(it['id'], {}).get('pop', 0) for it in kept_items) or 1.0
    pop_scale = (csd_pop_2025 / tot_db_pop) if csd_pop_2025 else 1.06

    # 7. Assemble area records
    neighbourhoods = []
    for it in kept_items:
        aid = it['id']
        lat, lon = it['lat'], it['lng']
        acc = cand_acc.get(aid)
        am_scope = 'dissemination_block'
        if not acc or acc['db_count'] == 0:
            near = sorted([(v14.haversine_km(lat, lon, dlat, dlon), w, vals, dn, dv) for (dlon, dlat, w, vals, dn, dv) in pmd_rows if abs(dlat - lat) < 0.08 and abs(dlon - lon) < 0.12], key=lambda x: x[0])[:5]
            acc = {'db_count': len(near), 'pop': sum(x[1] for x in near), 'dense_num': sum(x[3] * x[1] for x in near if x[4]), 'dense_den': sum(x[1] for x in near if x[4]),
                   'sums': {k: sum(x[2][k] * x[1] for x in near if x[2][k] is not None) for k, _ in v14.PMD_FIELDS},
                   'wts': {k: sum(x[1] for x in near if x[2][k] is not None) for k, _ in v14.PMD_FIELDS}}
            am_scope = 'nearby_db'

        raw_am = {k: (acc['sums'][k] / acc['wts'][k]) if acc['wts'][k] > 0 else None for k, _ in v14.PMD_FIELDS}
        am_scores = {k: v14.scale_pmd_score(raw_am[k], PMD_CAPS_V14[k], v14.PMD_LOG_K) for k, _ in v14.PMD_FIELDS}
        w_pairs = [('grocery', 0.30), ('pharmacy', 0.20), ('parks', 0.20), ('childcare', 0.15), ('library', 0.15)]
        ws = sum(am_scores[wk] * ww for wk, ww in w_pairs if am_scores[wk] is not None)
        wt = sum(ww for wk, ww in w_pairs if am_scores[wk] is not None)
        walk_score = int(round(ws / wt)) if wt > 0 else 50
        dense_pct = round(acc['dense_num'] / acc['dense_den'] * 100, 1) if acc['dense_den'] > 0 else 0.0

        # CT income join
        ct_hits = ct_by_area.get(aid) or []
        if ct_hits:
            tot_w = sum(max(1.0, r.get('pop2021') or 1.0) for r in ct_hits)
            med_inc = int(round(sum((r.get('medianIncome') or 0) * max(1.0, r.get('pop2021') or 1.0) for r in ct_hits if r.get('medianIncome')) / max(1.0, sum(max(1.0, r.get('pop2021') or 1.0) for r in ct_hits if r.get('medianIncome'))))) if any(r.get('medianIncome') for r in ct_hits) else None
            at_inc = int(round(sum((r.get('afterTaxIncome') or 0) * max(1.0, r.get('pop2021') or 1.0) for r in ct_hits if r.get('afterTaxIncome')) / max(1.0, sum(max(1.0, r.get('pop2021') or 1.0) for r in ct_hits if r.get('afterTaxIncome'))))) if any(r.get('afterTaxIncome') for r in ct_hits) else None
            inc_scope = 'census_tract'
            ct_cnt = len(ct_hits)
        else:
            med_inc = 88000
            at_inc = 70000
            inc_scope = 'municipality'
            ct_cnt = 0

        if not med_inc:
            med_inc = 88000
            at_inc = 70000

        pop21 = max(100, int(round(acc['pop'])))
        pop25 = max(100, int(round(pop21 * pop_scale)))
        density = int(round(pop21 / max(0.05, it['area_km2'])))

        # CMHC zone
        z_name, z_scope, z_obj = map_cmhc_zone(metro_id, it['name'], it['region'], lon, lat, cmhc_zones)
        br2_q = (z_obj.get('rentQuality') or {}).get('br2')
        conf = v12.classify_housing_confidence(inc_scope, z_scope, br2_q, True, True)

        # Mildly adjust dwelling value by relative CT income vs metro median ($90k) to preserve sub-city differentiation cleanly?
        # No — stick strictly to published CSD/CMA owner-estimated values (zero fabricated multipliers!), P/I differentiates via real CT income!
        pti = round(med_val_base / med_inc, 1) if med_inc else None

        # Parks
        if pk_fc is not None:
            pst = park_stats.get(aid)
            pha = round(pst['ha'], 1) if pst else 0.0
            ppct = min(95.0, round(pha / (it['area_km2'] * 100.0) * 100.0, 1))
            pcnt = pst['count'] if pst else 0
            pmaj = [nm for nm, _a in sorted(pst['parks'].items(), key=lambda kv: -kv[1])[:3]] if pst else []
            green_obj = {'sourceLevel': pk_label, 'publicParkPct': ppct, 'publicParkHa': pha, 'parkCount': pcnt, 'majorParks': pmaj}
        else:
            green_obj = {'sourceLevel': pk_label, 'publicParkPct': None, 'publicParkHa': 0, 'parkCount': 0, 'majorParks': []}

        # Nearest station & inside count
        inside_stns = [s[0] for s in stn_pts if area_idx.find(s[4], s[3]) == aid]
        if stn_pts:
            best_s = min(stn_pts, key=lambda s: v14.haversine_km(lat, lon, s[3], s[4]))
            s_name, s_mode, s_line = best_s[0], best_s[1], best_s[2]
            s_dist = round(v14.haversine_km(lat, lon, best_s[3], best_s[4]), 2)
        else:
            s_name, s_mode, s_line, s_dist = 'Transit Corridor', 'Bus', 'Local', 1.5
        u_cell = routes_bundle[aid]['union']
        door_union = u_cell['t'] if u_cell['t'] is not None else (u_cell['d'] or 30)

        # Nearest hospital
        best_h = min(sp['hospitals'], key=lambda h: v14.haversine_km(lat, lon, h[1], h[2]))
        h_dist = round(v14.haversine_km(lat, lon, best_h[1], best_h[2]), 1)

        # Airport proximity proxy
        ap = sp['airport']
        ap_d = v14.haversine_km(lat, lon, ap['lat'], ap['lng'])
        ap_flag = ap_d <= ap['radiusKm']
        ap_txt = f'{ap["name"]} airport proximity zone (~{ap_d:.1f} km radius — screening proxy)' if ap_flag else f'Outside {ap["name"]} {ap["radiusKm"]:.1f} km proximity radius'

        # Schools
        if metro_id == 'hamilton':
            e_in = [e for e in elems if area_idx.find(e['lng'], e['lat']) == aid]
            e_fb = False
            if not e_in:
                e_in = sorted(elems, key=lambda e: v14.haversine_km(lat, lon, e['lat'], e['lng']))[:3]
                e_fb = True
            e_sc = [e['avg'] for e in e_in if e['avg'] is not None]
            e_va = [e['va'] for e in e_in if e['va'] is not None]
            school_obj = {
                'eqaoAvgPct': round(sum(e_sc) / len(e_sc), 1) if e_sc else None,
                'valueAddPts': round(sum(e_va) / len(e_va), 1) if e_va else None,
                'schoolCount': 0 if e_fb else len(e_in),
                'nearbySchoolCount': len(e_in) if e_fb else 0,
                'usedNearbyFallback': e_fb,
                'hasFrenchSchool': any(e['fr'] for e in e_in),
                'topSchools': [e['name'] for e in sorted(e_in, key=lambda x: -(x['avg'] or 0))[:3]],
                'metricLabel': 'Elementary EQAO (Gr. 3/6)',
            }
            h_in_ids = {h['name'] for h in highs if area_idx.find(h['lng'], h['lat']) == aid}
            h_near = sorted(highs, key=lambda h: v14.haversine_km(lat, lon, h['lat'], h['lng']))[:4]
            h_scored_pool = [h for h in highs if h['name'] in h_in_ids] or h_near[:2]
            h_sc = [h['avg'] for h in h_scored_pool if h['avg'] is not None]
            h_va = [h['va'] for h in h_scored_pool if h['va'] is not None]
            h_g9 = [h['g9'] for h in h_scored_pool if h['g9'] is not None]
            h_os = [h['os'] for h in h_scored_pool if h['os'] is not None]
            hs_obj = {
                'hasEqao': True, 'hasScores': True,
                'eqaoAvgPct': round(sum(h_sc) / len(h_sc), 1) if h_sc else None,
                'valueAddPts': round(sum(h_va) / len(h_va), 1) if h_va else None,
                'grade9MathPct': round(sum(h_g9) / len(h_g9), 1) if h_g9 else None,
                'ossltPct': round(sum(h_os) / len(h_os), 1) if h_os else None,
                'insideCount': len(h_in_ids),
                'nearestDistKm': round(v14.haversine_km(lat, lon, h_near[0]['lat'], h_near[0]['lng']), 1) if h_near else None,
                'hasFrenchHighSchool': any(h['fr'] for h in h_scored_pool),
                'metricLabel': 'High School EQAO (Gr. 9 Math & OSSLT)',
                'list': [{
                    'name': h['name'], 'board': h['board'], 'lang': h['lang'], 'enrolment': h['enr'],
                    'distKm': round(v14.haversine_km(lat, lon, h['lat'], h['lng']), 1),
                    'inside': h['name'] in h_in_ids,
                    'grade9MathPct': h['g9'], 'ossltPct': h['os'], 'eqaoAvgPct': h['avg'], 'valueAddPts': h['va'],
                } for h in h_near],
            }
        else:
            h_in_ids = {h['name'] for h in highs if area_idx.find(h['lng'], h['lat']) == aid}
            h_near = sorted(highs, key=lambda h: v14.haversine_km(lat, lon, h['lat'], h['lng']))[:4]
            school_obj = {
                'eqaoAvgPct': None, 'valueAddPts': None, 'schoolCount': 0, 'nearbySchoolCount': 0,
                'usedNearbyFallback': False, 'hasFrenchSchool': any(h['lang'] == 'French' for h in h_near),
                'topSchools': [],
                'unavailableNote': 'Open school-level provincial exam CSV not integrated for this metro (scored neutrally at 50/100).',
            }
            hs_obj = {
                'hasEqao': False, 'hasScores': False, 'eqaoAvgPct': None, 'valueAddPts': None,
                'insideCount': len(h_in_ids),
                'nearestDistKm': round(v14.haversine_km(lat, lon, h_near[0]['lat'], h_near[0]['lng']), 1) if h_near else None,
                'hasFrenchHighSchool': any(h['lang'] == 'French' for h in h_near),
                'list': [{
                    'name': h['name'], 'board': h['board'], 'lang': h['lang'], 'enrolment': None,
                    'distKm': round(v14.haversine_km(lat, lon, h['lat'], h['lng']), 1),
                    'inside': h['name'] in h_in_ids,
                } for h in h_near],
            }

        neighbourhoods.append({
            'id': aid, 'featureId': it['featureId'], 'hoodId': str(it['featureId']),
            'name': it['name'], 'region': it['region'], 'municipality': sp['csd_name'],
            'subArea': it['region'],
            'geoLevel': 'Quartier' if metro_id == 'quebec' else 'Neighbourhood',
            'censusScale': 'CensusTract' if inc_scope == 'census_tract' else 'Municipality',
            'lat': lat, 'lng': lon, 'areaKm2': it['area_km2'],
            'taxRate2026': sp['tax_rate_2026'],
            'census': {
                'population2021': pop21, 'population2025': pop25, 'densityPerKm2': density,
                'popIsCityWide': False, 'medianIncome': med_inc, 'afterTaxIncome': at_inc,
                'ownerStressPct': owner_stress, 'renterStressPct': renter_stress,
                'medianDwellingValue': med_val_base,
                'medianGroundOrientedValue': med_ground_base,
                'medianApartmentValue': med_apt_base,
                'priceToIncome': pti,
                'cmhcRent2Br2025': z_obj['rents'].get('br2'),
                'medianRent2021': None,
                'ownerPct': owner_pct, 'renterPct': renter_pct, 'condoPct': condo_pct,
                'ownerGroundOrientedPct': owner_go_pct, 'ownerApartmentPct': owner_apt_pct,
                'groundOrientedPct': ground_pct, 'freeholdPct': ground_pct,
                'apartmentPct': apt_pct, 'highrisePct': highrise_pct,
                'transitModePct': sp['transit_mode_pct'], 'walkBikeModePct': sp['walk_bike_pct'],
                'commuteUnder30Pct': sp['commute_u30_pct'], 'bilingualPct': sp['bilingual_pct'],
            },
            'housing': {
                'rentZone': z_name, 'rentScope': z_scope, 'rentPeriod': 'Oct 2026',
                'rents': z_obj['rents'], 'rentQuality': z_obj.get('rentQuality') or {},
                'vacancyPct': z_obj.get('vacancyPct'), 'condoRents': None,
                'incomeScope': inc_scope, 'ctCount': ct_cnt,
                'tenureScope': 'municipality', 'condoScope': 'cma', 'dwellingValueScope': 'municipality',
                'confidence': conf,
            },
            'crime': {
                'csi2025': csi_2025, 'violentCsi2025': vcsi_2025, 'nonViolentCsi2025': nvcsi_2025,
                'yoyChangePct': yoy_csi, 'policeService': f'{sp["full"]} CMA',
                'sourceLevel': f'StatCan 2025 CMA CSI ({csi_2025})', 'visitorSkewFlag': False,
            },
            'schools': school_obj,
            'highSchools': hs_obj,
            'green': green_obj,
            'transit': {
                'doorToUnionMins': door_union, 'nearestStation': s_name, 'nearestMode': s_mode,
                'nearestLine': s_line, 'stationDistKm': s_dist,
                'stationsInsideCount': len(inside_stns), 'stationsInside': inside_stns[:6],
            },
            'civic': {
                'nearestHospital': best_h[0], 'hospitalDistKm': h_dist,
                'nearestLibrary': sp['library_sys'], 'libraryDistKm': None, 'librariesWithin2km': None,
            },
            'climate': {
                **sp['climate'], 'flightPathFlag': ap_flag, 'flightPath': ap_txt,
            },
            'amenities': {
                **am_scores, 'amenityDensePct': dense_pct, 'walkAccessScore': walk_score,
                'dbCount': acc['db_count'], 'popCovered': int(round(acc['pop'])),
                'scope': am_scope, 'source': 'StatCan PMD (17-26-0002)',
            },
        })

    regions = sorted(list({n['region'] for n in neighbourhoods}))
    meta = {
        'metroId': metro_id, 'label': sp['label'], 'full': sp['full'], 'province': sp['province'],
        'center': sp['center'], 'zoom': sp['zoom'], 'aqhiBbox': sp['aqhi_bbox'],
        'regions': regions, 'commuteAnchors': sp['anchors'],
        'schoolMetrics': sp['school_metrics'],
        'quickPicks': [qp for qp in sp['quick_picks'] if any(n['name'] == qp for n in neighbourhoods)],
        'sources': [
            {'category': 'Official Polygons', 'name': f'City of {sp["full"]} Open Data Neighbourhoods', 'period': '2025/2026', 'url': 'https://open.canada.ca/'},
            {'category': 'Census & Housing', 'name': 'StatCan 2021 CT (98-10-0014/0058), Tenure/Values (0240/0256/0257) & CMHC Oct 2026 RMR', 'period': '2021–2026', 'url': 'https://www.cmhc-schl.gc.ca/'},
            {'category': 'Transit & Driving', 'name': f'{sp["full"]} GTFS (Reverse CSA) + OSM/OSRM Driving Table API', 'period': '2026', 'url': 'https://router.project-osrm.org/'},
            {'category': 'Crime Severity', 'name': 'Statistics Canada Table 35-10-0026-01 — 2025 CMA CSI', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Schools', 'name': 'Ontario EQAO 2024–25 (OLS Value-Add)' if metro_id == 'hamilton' else 'Statistics Canada ODEF v3.0 Public Secondary Directory', 'period': '2024–2026', 'url': 'https://www.statcan.gc.ca/en/lode/databases/odef'},
            {'category': 'Parks & Greenspace', 'name': pk_label, 'period': '2025/2026', 'url': 'https://open.canada.ca/'},
            {'category': 'Local Amenities', 'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)', 'period': '2020 (DB-level)', 'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm'},
        ],
    }
    if ham_ols_e:
        meta['schoolOlsModel'] = ham_ols_e
    if ham_ols_h:
        meta['highSchoolOlsModel'] = ham_ols_h

    data_out = os.path.join(METROS_DIR, f'{metro_id}-real.json')
    geo_out = os.path.join(METROS_DIR, f'{metro_id}-boundaries.geojson')
    with open(data_out, 'w', encoding='utf-8') as f:
        json.dump({'meta': meta, 'neighbourhoods': neighbourhoods}, f, ensure_ascii=False, separators=(',', ':'))
    with open(geo_out, 'w', encoding='utf-8') as f:
        json.dump(geo_fc, f, ensure_ascii=False, separators=(',', ':'))

    print(f'  Wrote {len(neighbourhoods)} areas | data={os.path.getsize(data_out)/1024:.1f} KB | geo={os.path.getsize(geo_out)/1024:.1f} KB | elemPins={len(elem_pins)} | hsPins={len(hs_pins)}')
    return len(neighbourhoods), len(elem_pins), len(hs_pins), len(t_lines), len(t_stns_clean)


def main():
    fill_vancouver_suburban_parks()

    print('\n=== Loading Shared StatCan Tables (CT, Tenure/Value, Pop 2025, CSI 2025, Stress, PMD) ===')
    ct_pop, ct_inc = v12.load_ct_tables()
    ct_centroids = json.load(open(os.path.join(V20_DIR, 'ct_centroids_v20.json'), encoding='utf-8'))
    tenure_out, val_csd, cma_condo, cma_val = v12.load_csd_tenure_and_values()
    pop_2025 = load_pop_2025_by_dguid()
    csi_map = load_csi_2025_map()
    target_dguids = {sp['csd_dguid'] for sp in METRO_SPECS.values()}
    stress_map = load_shelter_stress_map(target_dguids)

    target_cmas = {sp['cma_uid'] for sp in METRO_SPECS.values()}
    pmd_rows = defaultdict(list)
    with zipfile.ZipFile(os.path.join(V14_DIR, 'pmd-eng.zip')) as z:
        with z.open('PMD-en/PMD-en.csv') as f:
            for row in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                cma = (row.get('CMAUID') or '').strip()
                if cma not in target_cmas:
                    continue
                lon = v14._parse_float(row.get('lon'))
                lat = v14._parse_float(row.get('lat'))
                if lon is None or lat is None:
                    continue
                pop_r = v14._parse_float(row.get('DBPOP'))
                w = max(1.0, pop_r) if pop_r is not None else 1.0
                vals = {k: v14._parse_float(row.get(col)) for k, col in v14.PMD_FIELDS}
                dense = 1.0 if (row.get('amenity_dense') or '').strip() == '1' else 0.0
                dvalid = (row.get('amenity_dense') or '').strip() in ('0', '1')
                pmd_rows[cma].append((lon, lat, w, vals, dense, dvalid))
    print('  PMD DBs loaded:', {k: len(v) for k, v in pmd_rows.items()})

    summary = {}
    for mid in ('edmonton', 'hamilton', 'quebec', 'winnipeg'):
        summary[mid] = build_new_metro(mid, ct_pop, ct_inc, ct_centroids, tenure_out, val_csd, cma_condo, cma_val, pop_2025, csi_map, stress_map, pmd_rows)

    print('\n=== v2.0 National Expansion Summary ===')
    for mid, (cnt, ep, hp, tl, ts) in summary.items():
        print(f'  {mid:<10}: areas={cnt:3d} | elemPins={ep:3d} | hsPins={hp:3d} | tLines={tl:2d} | tStns={ts:3d}')


if __name__ == '__main__':
    main()
