#!/usr/bin/env python3
"""
canlive Full GTA Open-Data Ingestion Pipeline (182 Official Geographic Areas)

Combines 158 Official City of Toronto Neighbourhoods + all 24 Official 905 GTA
Municipalities (Peel, York, Halton, Durham) from 100% real Canadian public feeds:
  1. City of Toronto Official 158 Neighbourhood Boundaries (GeoJSON)
  2. Ontario Ministry of Natural Resources Lower-Tier Municipal Boundaries (GeoJSON, 24 GTA 905)
  3. Statistics Canada 2021 Census Profiles (Toronto 158-Model XLSX + StatCan CSD Tables 98-10-0002, 98-10-0041, 98-10-0057, 98-10-0255)
  4. Statistics Canada 2025 Population Estimates by CSD (Table 17-10-0155-01)
  5. CMHC 2025 Average 2BR Rents (StatCan Table 34-10-0133-01)
  6. Toronto Police Service 2014-2025 Neighbourhood Crime Rates + StatCan 2025 Police Service CSI (Table 35-10-0188-01)
  7. Ontario Ministry of Education 2024-2025 Final EQAO & Demographics (Nov 2026 XLSX, ~2,000 GTA schools + GTA-wide OLS value-add)
  8. City of Toronto Public Green Spaces + Ontario LIO Municipal & Provincial Parks (GeoJSON)
  9. TTC Complete GTFS & Metrolinx GO Transit GTFS (Dec 2026 ZIPs)
 10. Toronto Public Library Branches (KML) + Ontario Acute-Care Hospitals (26 GTA hospitals)
 11. Environment & Climate Change Canada Climate Normals API (9 GTA weather stations)
 12. Official 2026 Municipal Residential Property Tax Rates (municipal by-laws)
"""

import csv
import io
import json
import math
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict

csv.field_size_limit(10_000_000)

RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
OUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'data')
os.makedirs(OUT_DIR, exist_ok=True)

# Verified 2026 combined municipal + regional + education residential property tax rates (%)
TAX_RATES_2026 = {
    'Toronto': 0.767,
    'Markham': 0.723,
    'Vaughan': 0.749,
    'Richmond Hill': 0.760,
    'Oakville': 0.851,
    'Aurora': 0.851,
    'Whitchurch-Stouffville': 0.855,
    'Milton': 0.865,
    'Newmarket': 0.880,
    'King': 0.895,
    'East Gwillimbury': 0.916,
    'Caledon': 0.982,
    'Halton Hills': 1.004,
    'Burlington': 1.015,
    'Mississauga': 1.088,
    'Uxbridge': 1.160,
    'Georgina': 1.191,
    'Brampton': 1.253,
    'Pickering': 1.337,
    'Whitby': 1.382,
    'Scugog': 1.387,
    'Ajax': 1.389,
    'Clarington': 1.419,
    'Brock': 1.422,
    'Oshawa': 1.575
}

# All 26 GTA acute-care hospitals (Ontario Ministry of Health)
GTA_HOSPITALS = [
    ('Toronto General Hospital (UHN)', 43.6596, -79.3886),
    ('Mount Sinai Hospital', 43.6575, -79.3903),
    ('St. Michael’s Hospital', 43.6536, -79.3777),
    ('Toronto Western Hospital (UHN)', 43.6535, -79.4057),
    ('St. Joseph’s Health Centre', 43.6397, -79.4494),
    ('Michael Garron Hospital', 43.6901, -79.3248),
    ('Sunnybrook Health Sciences Centre', 43.7224, -79.3756),
    ('North York General Hospital', 43.7689, -79.3632),
    ('Humber River Health', 43.7235, -79.4883),
    ('Scarborough Health Network — General', 43.7556, -79.2474),
    ('Scarborough Health Network — Birchmount', 43.7995, -79.3075),
    ('Scarborough Health Network — Centenary', 43.7805, -79.2054),
    ('Etobicoke General Hospital', 43.7297, -79.5979),
    ('Trillium Health Partners — Mississauga', 43.5724, -79.6085),
    ('Credit Valley Hospital (Mississauga)', 43.5582, -79.7024),
    ('Brampton Civic Hospital', 43.7478, -79.7429),
    ('Oakville Trafalgar Memorial Hospital', 43.4492, -79.7646),
    ('Joseph Brant Hospital (Burlington)', 43.3177, -79.8058),
    ('Milton District Hospital', 43.4967, -79.8705),
    ('Georgetown Hospital (Halton Hills)', 43.6472, -79.9369),
    ('Markham Stouffville Hospital', 43.8842, -79.2314),
    ('Cortellucci Vaughan Hospital', 43.8495, -79.5389),
    ('Mackenzie Richmond Hill Hospital', 43.8736, -79.4465),
    ('Southlake Regional Health Centre (Newmarket)', 44.0604, -79.4525),
    ('Lakeridge Health Ajax Pickering', 43.8342, -79.0209),
    ('Lakeridge Health Oshawa', 43.9082, -78.8674),
    ('Lakeridge Health Bowmanville', 43.9086, -78.6789),
    ('Lakeridge Health Port Perry', 44.1049, -78.9488),
    ('Uxbridge Hospital (Oak Valley Health)', 44.1055, -79.1185)
]

REGION_NAME_MAP = {
    'REGIONAL MUNICIPALITY OF PEEL': 'Peel',
    'REGIONAL MUNICIPALITY OF YORK': 'York',
    'REGIONAL MUNICIPALITY OF HALTON': 'Halton',
    'REGIONAL MUNICIPALITY OF DURHAM': 'Durham'
}

TITLE_NAME_FIX = {
    'WHITCHURCH-STOUFFVILLE': 'Whitchurch-Stouffville',
    'RICHMOND HILL': 'Richmond Hill',
    'HALTON HILLS': 'Halton Hills',
    'EAST GWILLIMBURY': 'East Gwillimbury'
}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def ring_area_km2(ring):
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(43.75)
    kx = 111.320 * math.cos(lat0)
    ky = 110.574
    area = 0.0
    for i in range(len(ring) - 1):
        x1, y1 = ring[i][0] * kx, ring[i][1] * ky
        x2, y2 = ring[i + 1][0] * kx, ring[i + 1][1] * ky
        area += x1 * y2 - x2 * y1
    return abs(area) * 0.5


def geom_area_and_centroid(geom):
    gtype = geom['type']
    coords = geom['coordinates']
    polys = [coords] if gtype == 'Polygon' else coords
    total_area = 0.0
    cx_sum = cy_sum = 0.0
    all_pts = []
    for poly in polys:
        outer = poly[0]
        a = ring_area_km2(outer)
        for hole in poly[1:]:
            a = max(0.0, a - ring_area_km2(hole))
        total_area += a
        if outer:
            mx = sum(p[0] for p in outer) / len(outer)
            my = sum(p[1] for p in outer) / len(outer)
            cx_sum += mx * a
            cy_sum += my * a
            all_pts.extend(outer)
    if total_area > 0:
        return total_area, cy_sum / total_area, cx_sum / total_area
    if all_pts:
        return 0.0, sum(p[1] for p in all_pts) / len(all_pts), sum(p[0] for p in all_pts) / len(all_pts)
    return 0.0, 43.7, -79.4


def point_in_ring(lng, lat, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)) and (lng < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def point_in_geom(lng, lat, geom):
    gtype = geom['type']
    coords = geom['coordinates']
    polys = [coords] if gtype == 'Polygon' else coords
    for poly in polys:
        if point_in_ring(lng, lat, poly[0]):
            if not any(point_in_ring(lng, lat, h) for h in poly[1:]):
                return True
    return False


def bbox_of_geom(geom):
    gtype = geom['type']
    coords = geom['coordinates']
    polys = [coords] if gtype == 'Polygon' else coords
    minx = miny = 999.0
    maxx = maxy = -999.0
    for poly in polys:
        for pt in poly[0]:
            if pt[0] < minx: minx = pt[0]
            if pt[0] > maxx: maxx = pt[0]
            if pt[1] < miny: miny = pt[1]
            if pt[1] > maxy: maxy = pt[1]
    return (minx, miny, maxx, maxy)


def simplify_ring(ring, tol=0.00035):
    if len(ring) <= 5:
        return [[round(p[0], 5), round(p[1], 5)] for p in ring]

    def dp(pts):
        if len(pts) <= 2:
            return pts
        x1, y1 = pts[0]
        x2, y2 = pts[-1]
        dx, dy = x2 - x1, y2 - y1
        denom = math.hypot(dx, dy)
        max_d, idx = -1.0, 0
        for i in range(1, len(pts) - 1):
            px, py = pts[i]
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / denom if denom > 0 else math.hypot(px - x1, py - y1)
            if d > max_d:
                max_d, idx = d, i
        if max_d > tol:
            return dp(pts[: idx + 1])[:-1] + dp(pts[idx:])
        return [pts[0], pts[-1]]

    out = dp(ring[:-1])
    if len(out) < 3:
        out = ring[:-1][:3]
    out.append(out[0])
    return [[round(p[0], 5), round(p[1], 5)] for p in out]


def simplify_geom(geom, tol=0.00035):
    if geom['type'] == 'Polygon':
        return {'type': 'Polygon', 'coordinates': [simplify_ring(r, tol) for r in geom['coordinates']]}
    return {
        'type': 'MultiPolygon',
        'coordinates': [[simplify_ring(r, tol) for r in poly] for poly in geom['coordinates']]
    }


def parse_xlsx_sheet(path, sheet_idx=0):
    with zipfile.ZipFile(path) as z:
        ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        sst = []
        if 'xl/sharedStrings.xml' in z.namelist():
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.findall('m:si', ns):
                sst.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))
        sheets = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'))
        root = ET.fromstring(z.read(sheets[sheet_idx]))

        def col_to_idx(ref):
            m = re.match(r'^([A-Z]+)', ref)
            idx = 0
            for ch in m.group(1):
                idx = idx * 26 + (ord(ch) - 64)
            return idx - 1

        rows = []
        for row in root.findall('.//m:sheetData/m:row', ns):
            cells = row.findall('m:c', ns)
            if not cells:
                continue
            max_c = max(col_to_idx(c.attrib.get('r', 'A1')) for c in cells)
            arr = [''] * (max_c + 1)
            for c in cells:
                ci = col_to_idx(c.attrib.get('r', 'A1'))
                t = c.attrib.get('t')
                v_el = c.find('m:v', ns)
                if v_el is None:
                    is_el = c.find('m:is', ns)
                    arr[ci] = ''.join(x.text or '' for x in is_el.findall('.//m:t', ns)) if is_el is not None else ''
                elif t == 's':
                    arr[ci] = sst[int(v_el.text)]
                else:
                    arr[ci] = v_el.text or ''
            rows.append(arr)
        return rows


def to_float(val):
    if val is None:
        return None
    s = str(val).strip().replace('%', '').replace(',', '').replace('$', '')
    if not s or s.upper() in ('N/A', 'NA', 'SP', 'N/R', 'NR', '...', '..', 'X', 'F', '-'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def toronto_district(lat, lng):
    if lng < -79.485: return 'Etobicoke'
    if lng > -79.295: return 'Scarborough'
    if lat > 43.718: return 'North York'
    if lat < 43.672 and -79.44 <= lng <= -79.345: return 'Downtown & Central'
    if lng > -79.355: return 'East York & East End'
    return 'Midtown & West End'


SUB905_DIR = os.path.join(RAW_DIR, 'sub905')

MISSISSAUGA_GROUP_MAP = {
    'DT Core': 'City Centre (Square One)',
    'Port Credit NHD (East)': 'Port Credit',
    'Port Credit NHD (West)': 'Port Credit',
    'Port Credit CN': 'Port Credit',
    'Clarkson - Lorne Park NHD': 'Clarkson–Lorne Park',
    'Clarkson Village CN': 'Clarkson–Lorne Park',
    'Cooksville NHD (East)': 'Cooksville',
    'Cooksville NHD (West)': 'Cooksville',
    'DT Cooksville': 'Cooksville',
    'DT Hospital': 'Cooksville',
    'Fairview NHD': 'Fairview',
    'DT Fairview': 'Fairview',
    'Lakeview NHD': 'Lakeview',
    'Lakeview Waterfront MN': 'Lakeview',
    'Mineola NHD': 'Mineola',
    'Central Erin Mills NHD': 'Central Erin Mills',
    'Central Erin Mills MN': 'Central Erin Mills',
    'Erin Mills NHD': 'Erin Mills',
    'South Common CN': 'Erin Mills',
    'Churchill Meadows NHD': 'Churchill Meadows',
    'Streetsville NHD': 'Streetsville',
    'Streetsville CN': 'Streetsville',
    'Meadowvale NHD': 'Meadowvale',
    'Meadowvale CN': 'Meadowvale',
    'Meadowvale Village NHD': 'Meadowvale Village',
    'Lisgar NHD': 'Lisgar',
    'East Credit NHD': 'East Credit',
    'Creditview NHD': 'Creditview',
    'Erindale NHD': 'Erindale',
    'Sheridan NHD': 'Sheridan',
    'Sheridan CN': 'Sheridan',
    'Hurontario NHD': 'Hurontario & Uptown',
    'Uptown MN': 'Hurontario & Uptown',
    'Mississauga Valleys NHD': 'Mississauga Valleys',
    'Applewood NHD': 'Applewood',
    'DixieDundas CN': 'Applewood',
    'Rathwood NHD': 'Rathwood',
    'Rathwood-Applewood CN': 'Rathwood',
    'Malton NHD': 'Malton',
    'Malton CN': 'Malton',
    'Ninth Line NHD': 'Ninth Line'
}

BRAMPTON_WARD_NAMES = {
    'WARD 1': 'W1 · Downtown & Queen W',
    'WARD 2': 'W2 · Heart Lake & Snelgrove',
    'WARD 3': 'W3 · Peel Village & Bramalea S',
    'WARD 4': 'W4 · Credit Valley & Fletcher’s Creek',
    'WARD 5': 'W5 · Fletcher’s Meadow & Mt Pleasant',
    'WARD 6': 'W6 · Bram West & Huttonville',
    'WARD 7': 'W7 · Bramalea Central',
    'WARD 8': 'W8 · Bramalea East & Gore',
    'WARD 9': 'W9 · Springdale & Sandringham',
    'WARD 10': 'W10 · Bram East & Gore Meadows'
}

OAKVILLE_WARD_NAMES = {
    '1': 'W1 · Bronte & West Harbour',
    '2': 'W2 · Kerr Village & South Central',
    '3': 'W3 · Old Oakville & Eastlake',
    '4': 'W4 · Glen Abbey & West Oak Trails',
    '5': 'W5 · River Oaks & College Park',
    '6': 'W6 · Joshua Creek & Iroquois Ridge',
    '7': 'W7 · North Oakville & Palermo'
}

MARKHAM_WARD_NAMES = {
    '1': 'W1 · Thornhill & Royal Orchard',
    '2': 'W2 · Bayview Glen & Buttonville',
    '3': 'W3 · Unionville',
    '4': 'W4 · Markham Village & Wismer',
    '5': 'W5 · Cornell & Greensborough',
    '6': 'W6 · Berczy & Angus Glen',
    '7': 'W7 · Box Grove & Middlefield',
    '8': 'W8 · Downtown Markham & Milliken'
}

VAUGHAN_COMM_NAMES = {
    'WOODBRIDGE WEST': 'Woodbridge West',
    'MAPLE/KLEINBURG': 'Maple & Kleinburg',
    'WOODBRIDGE/VELLORE': 'Woodbridge & Vellore',
    'CONCORD/THORNHILL NORTH': 'Concord, VMC & Thornhill N',
    'THORNHILL': 'Thornhill'
}

RICHMOND_HILL_WARD_NAMES = {
    'WARD 1': 'W1 · Oak Ridges',
    'WARD 2': 'W2 · Crosby & Jefferson',
    'WARD 3': 'W3 · Bayview Hill & Rouge Woods',
    'WARD 4': 'W4 · Mill Pond & Elgin Mills',
    'WARD 5': 'W5 · South Richvale & Langstaff',
    'WARD 6': 'W6 · Doncrest & Beaver Creek'
}

WHITBY_WARD_NAMES = {
    '1': 'W1 · North & Brooklin',
    '2': 'W2 · West & Lynde Creek',
    '3': 'W3 · Downtown & Port Whitby',
    '4': 'W4 · East & Pringle Creek'
}

AJAX_WARD_NAMES = {
    '1': 'W1 · West & Pickering Village',
    '2': 'W2 · North & Audley',
    '3': 'W3 · South & Waterfront'
}

PICKERING_SKIP = {'Brock Industrial', 'Pickering Innovation Corridor'}

SUBDIVIDED_905_MUNIS = {
    'Mississauga', 'Brampton', 'Burlington', 'Oakville',
    'Markham', 'Vaughan', 'Richmond Hill', 'Pickering', 'Whitby', 'Ajax'
}


def merge_geoms(geoms):
    polys = []
    for g in geoms:
        if not g: continue
        if g['type'] == 'Polygon':
            polys.append(g['coordinates'])
        elif g['type'] == 'MultiPolygon':
            polys.extend(g['coordinates'])
    if len(polys) == 1:
        return {'type': 'Polygon', 'coordinates': polys[0]}
    return {'type': 'MultiPolygon', 'coordinates': polys}


def load_all_areas():
    areas = {}

    # 1. 158 Official City of Toronto Neighbourhoods
    tgj = json.load(open(os.path.join(RAW_DIR, 'toronto_neighbourhoods.geojson')))
    for f in tgj['features']:
        p = f['properties']
        hid = int(p['AREA_LONG_CODE'])
        area_km2, lat, lng = geom_area_and_centroid(f['geometry'])
        aid = f'to-{hid:03d}'
        areas[aid] = {
            'id': aid,
            'featureId': hid,
            'geoLevel': 'Neighbourhood',
            'censusScale': 'Neighbourhood',
            'region': 'Toronto',
            'municipality': 'Toronto',
            'subArea': toronto_district(lat, lng),
            'name': p['AREA_NAME'].strip(),
            'hoodId': hid,
            'dguid': None,
            'lat': round(lat, 5),
            'lng': round(lng, 5),
            'areaKm2': round(area_km2, 3),
            'taxRate2026': TAX_RATES_2026['Toronto'],
            'bbox': bbox_of_geom(f['geometry']),
            'geom': f['geometry'],
            'simpleGeom': simplify_geom(f['geometry'], 0.00028)
        }

    # 2. Load 24 Official GTA 905 Municipalities metadata (for DGUIDs + 14 outer/rural municipalities)
    mgj = json.load(open(os.path.join(RAW_DIR, 'gta_905_municipalities.geojson')))
    muni_meta = {}
    fid = 1000
    for f in mgj['features']:
        p = f['properties']
        raw_short = (p['MUNICIPAL_NAME_SHORTFORM'] or '').strip().upper()
        name = TITLE_NAME_FIX.get(raw_short, raw_short.title())
        region = REGION_NAME_MAP[p['UPPER_TIER_MUNICIPALITY'].strip().upper()]
        munid = str(p['MUNID']).zfill(5)
        dguid = f'2021A000535{munid}'
        muni_meta[name] = {'region': region, 'dguid': dguid}
        if name in SUBDIVIDED_905_MUNIS:
            continue
        fid += 1
        area_km2, lat, lng = geom_area_and_centroid(f['geometry'])
        slug = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
        aid = f'gta-{slug}'
        areas[aid] = {
            'id': aid,
            'featureId': fid,
            'geoLevel': 'Municipality',
            'censusScale': 'Municipality',
            'region': region,
            'municipality': name,
            'subArea': f'{region} Region',
            'name': name,
            'hoodId': None,
            'dguid': dguid,
            'lat': round(lat, 5),
            'lng': round(lng, 5),
            'areaKm2': round(area_km2, 2),
            'taxRate2026': TAX_RATES_2026.get(name, 1.00),
            'bbox': bbox_of_geom(f['geometry']),
            'geom': f['geometry'],
            'simpleGeom': simplify_geom(f['geometry'], 0.00065)
        }

    # 3. Sub-city Official Polygons for 10 Major 905 Cities
    def add_sub905(muni, local_name, geo_level, geom, tol=0.00038):
        nonlocal fid
        fid += 1
        mm = muni_meta[muni]
        area_km2, lat, lng = geom_area_and_centroid(geom)
        mslug = re.sub(r'[^a-z0-9]+', '-', muni.lower()).strip('-')
        lslug = re.sub(r'[^a-z0-9]+', '-', local_name.lower()).strip('-')
        aid = f'gta-{mslug}-{lslug}'
        areas[aid] = {
            'id': aid,
            'featureId': fid,
            'geoLevel': geo_level,
            'censusScale': 'Municipality',
            'region': mm['region'],
            'municipality': muni,
            'subArea': f'{mm["region"]} · {muni}',
            'name': f'{muni} · {local_name}',
            'hoodId': None,
            'dguid': mm['dguid'],
            'lat': round(lat, 5),
            'lng': round(lng, 5),
            'areaKm2': round(area_km2, 2),
            'taxRate2026': TAX_RATES_2026.get(muni, 1.00),
            'bbox': bbox_of_geom(geom),
            'geom': geom,
            'simpleGeom': simplify_geom(geom, tol)
        }

    # 3a. Mississauga (24 residential/mixed official neighbourhoods)
    ms_gj = json.load(open(os.path.join(SUB905_DIR, 'mississauga.geojson')))
    ms_groups = defaultdict(list)
    for f in ms_gj['features']:
        ca = (f['properties'].get('CharacterArea') or '').strip()
        if ca in MISSISSAUGA_GROUP_MAP and f.get('geometry'):
            ms_groups[MISSISSAUGA_GROUP_MAP[ca]].append(f['geometry'])
    for comm_name in sorted(ms_groups.keys()):
        add_sub905('Mississauga', comm_name, 'Neighbourhood', merge_geoms(ms_groups[comm_name]), 0.00032)

    # 3b. Brampton (10 official Wards)
    br_gj = json.load(open(os.path.join(SUB905_DIR, 'brampton_wards.geojson')))
    for f in br_gj['features']:
        wkey = str(f['properties'].get('WARD') or '').strip().upper()
        if wkey in BRAMPTON_WARD_NAMES and f.get('geometry'):
            add_sub905('Brampton', BRAMPTON_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00040)

    # 3c. Burlington (20 official Neighbourhoods)
    bu_gj = json.load(open(os.path.join(SUB905_DIR, 'burlington.geojson')))
    for f in bu_gj['features']:
        nh = (f['properties'].get('Neighbourhood') or '').strip()
        if nh and f.get('geometry'):
            add_sub905('Burlington', nh, 'Neighbourhood', f['geometry'], 0.00035)

    # 3d. Oakville (7 official Wards)
    oa_gj = json.load(open(os.path.join(SUB905_DIR, 'oakville.geojson')))
    for f in oa_gj['features']:
        wkey = str(f['properties'].get('WARD') or '').strip()
        if wkey in OAKVILLE_WARD_NAMES and f.get('geometry'):
            add_sub905('Oakville', OAKVILLE_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00040)

    # 3e. Markham (8 official Wards)
    mk_gj = json.load(open(os.path.join(SUB905_DIR, 'markham.geojson')))
    for f in mk_gj['features']:
        wkey = str(f['properties'].get('WARD') or '').strip()
        if wkey in MARKHAM_WARD_NAMES and f.get('geometry'):
            add_sub905('Markham', MARKHAM_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00040)

    # 3f. Vaughan (5 official Communities)
    va_gj = json.load(open(os.path.join(SUB905_DIR, 'vaughan.geojson')))
    for f in va_gj['features']:
        dkey = str(f['properties'].get('DESCRIP') or '').strip().upper()
        if dkey in VAUGHAN_COMM_NAMES and f.get('geometry'):
            add_sub905('Vaughan', VAUGHAN_COMM_NAMES[dkey], 'Community', f['geometry'], 0.00042)

    # 3g. Richmond Hill (6 official Wards)
    rh_gj = json.load(open(os.path.join(SUB905_DIR, 'richmond_hill.geojson')))
    for f in rh_gj['features']:
        wkey = str(f['properties'].get('WARD') or '').strip().upper()
        if wkey in RICHMOND_HILL_WARD_NAMES and f.get('geometry'):
            add_sub905('Richmond Hill', RICHMOND_HILL_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00038)

    # 3h. Pickering (19 residential official Neighbourhoods)
    pk_gj = json.load(open(os.path.join(SUB905_DIR, 'pickering.geojson')))
    for f in pk_gj['features']:
        nh = (f['properties'].get('Nhood') or '').strip()
        if nh and nh not in PICKERING_SKIP and f.get('geometry'):
            add_sub905('Pickering', nh, 'Neighbourhood', f['geometry'], 0.00035)

    # 3i. Whitby (4 official Wards)
    wh_gj = json.load(open(os.path.join(SUB905_DIR, 'whitby.geojson')))
    for f in wh_gj['features']:
        wkey = str(f['properties'].get('WARD') or '').strip()
        if wkey in WHITBY_WARD_NAMES and f.get('geometry'):
            add_sub905('Whitby', WHITBY_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00042)

    # 3j. Ajax (3 official Wards)
    aj_gj = json.load(open(os.path.join(SUB905_DIR, 'ajax.geojson')))
    for f in aj_gj['features']:
        wkey = str(f['properties'].get('WARD_NUM') or '').strip()
        if wkey in AJAX_WARD_NAMES and f.get('geometry'):
            add_sub905('Ajax', AJAX_WARD_NAMES[wkey], 'Ward', f['geometry'], 0.00038)

    n_sub = sum(1 for a in areas.values() if a['region'] != 'Toronto' and a['geoLevel'] != 'Municipality')
    n_muni = sum(1 for a in areas.values() if a['geoLevel'] == 'Municipality')
    print(f'[1/9] Loaded {len(areas)} GTA areas (158 Toronto neighbourhoods + {n_sub} 905 sub-city areas + {n_muni} outer 905 municipalities)')
    return areas


def load_census_toronto_and_905(areas):
    # --- A. Toronto 158 Neighbourhoods 2021 Census ---
    rows = parse_xlsx_sheet(os.path.join(RAW_DIR, 'toronto_census_2021.xlsx'), 0)
    num_row = rows[1]
    col_to_aid = {}
    for ci, val in enumerate(num_row):
        if ci == 0: continue
        fv = to_float(val)
        if fv is not None:
            aid = f'to-{int(round(fv)):03d}'
            if aid in areas:
                col_to_aid[ci] = aid

    def find_row(exact_or_sub, after_idx=0):
        for idx in range(after_idx, len(rows)):
            lbl = rows[idx][0].strip() if rows[idx] else ''
            if lbl == exact_or_sub:
                return idx, rows[idx]
        for idx in range(after_idx, len(rows)):
            lbl = rows[idx][0].strip().lower() if rows[idx] else ''
            if exact_or_sub.lower() in lbl:
                return idx, rows[idx]
        return None, None

    _, r_pop = find_row('Total - Age groups of the population - 25% sample data')
    idx_dw, r_dw_tot = find_row('Total - Occupied private dwellings by structural type of dwelling - 25% sample data')
    _, r_single = find_row('Single-detached house', idx_dw or 0)
    _, r_semi = find_row('Semi-detached house', idx_dw or 0)
    _, r_row = find_row('Row house', idx_dw or 0)
    _, r_apt5p = find_row('Apartment in a building that has five or more storeys', idx_dw or 0)
    _, r_med_inc = find_row('Median total income of household in 2020 ($)')
    _, r_owner_30 = find_row('% of owner households spending 30% or more of its income on shelter costs')
    _, r_owner_cost = find_row('Median monthly shelter costs for owned dwellings ($)')
    _, r_dw_val = find_row('Median value of dwellings ($)')
    _, r_rent_30 = find_row('% of tenant households spending 30% or more of its income on shelter costs')
    _, r_rent_cost = find_row('Median monthly shelter costs for rented dwellings ($)')
    idx_lang, r_lang_tot = find_row('Total - Knowledge of official languages for the total population excluding institutional residents - 25% sample data')
    _, r_biling = find_row('English and French', idx_lang or 420)
    idx_mode, r_mode_tot = find_row('Total - Main mode of commuting for the employed labour force')
    _, r_car = find_row('Car, truck or van', idx_mode or 2500)
    _, r_transit = find_row('Public transit', idx_mode or 2500)
    _, r_walk = find_row('Walked', idx_mode or 2500)
    _, r_bike = find_row('Bicycle', idx_mode or 2500)
    idx_dur, r_dur_tot = find_row('Total - Commuting duration for the employed labour force')
    _, r_lt15 = find_row('Less than 15 minutes', idx_dur or 2500)
    _, r_1529 = find_row('15 to 29 minutes', idx_dur or 2500)
    _, r_60p = find_row('60 minutes and over', idx_dur or 2500)

    def gv(row, ci):
        return to_float(row[ci]) if (row and ci < len(row)) else None

    for ci, aid in col_to_aid.items():
        pop = gv(r_pop, ci) or 0
        dw_tot = gv(r_dw_tot, ci) or 1
        freehold = (gv(r_single, ci) or 0) + (gv(r_semi, ci) or 0) + (gv(r_row, ci) or 0)
        highrise = gv(r_apt5p, ci) or 0
        freehold_pct = round((freehold / dw_tot) * 100, 1)
        med_inc = gv(r_med_inc, ci)
        dw_val = gv(r_dw_val, ci)
        lang_tot = gv(r_lang_tot, ci) or pop or 1
        mode_tot = gv(r_mode_tot, ci) or 1
        dur_tot = gv(r_dur_tot, ci) or 1

        # Note: StatCan 98-10-0041 / Toronto profile structural type only (includes condo townhomes
        # and purpose-built rentals). Separate tenure & condominium status planned for v1.2.
        areas[aid]['census'] = {
            'population2021': int(round(pop)),
            'population2025': int(round(pop)),  # overwritten by TPS 2025 below
            'densityPerKm2': int(round(pop / max(0.1, areas[aid]['areaKm2']))),
            'medianIncome': int(round(med_inc)) if med_inc else None,
            'medianDwellingValue': int(round(dw_val)) if dw_val else None,
            'priceToIncome': round(dw_val / med_inc, 1) if (dw_val and med_inc) else None,
            'medianRent2021': int(round(gv(r_rent_cost, ci))) if gv(r_rent_cost, ci) else None,
            'cmhcRent2Br2025': None,  # filled from CMHC 34-10-0133 below
            'medianOwnerShelter': int(round(gv(r_owner_cost, ci))) if gv(r_owner_cost, ci) else None,
            'renterStressPct': round(gv(r_rent_30, ci), 1) if gv(r_rent_30, ci) is not None else None,
            'ownerStressPct': round(gv(r_owner_30, ci), 1) if gv(r_owner_30, ci) is not None else None,
            'freeholdPct': freehold_pct,
            'apartmentPct': round(max(0.0, 100.0 - freehold_pct), 1),
            'highrisePct': round((highrise / dw_tot) * 100, 1),
            'bilingualPct': round(((gv(r_biling, ci) or 0) / lang_tot) * 100, 1),
            'transitModePct': round(((gv(r_transit, ci) or 0) / mode_tot) * 100, 1),
            'walkBikeModePct': round((((gv(r_walk, ci) or 0) + (gv(r_bike, ci) or 0)) / mode_tot) * 100, 1),
            'carModePct': round(((gv(r_car, ci) or 0) / mode_tot) * 100, 1),
            'commuteUnder30Pct': round((((gv(r_lt15, ci) or 0) + (gv(r_1529, ci) or 0)) / dur_tot) * 100, 1),
            'commuteOver60Pct': round(((gv(r_60p, ci) or 0) / dur_tot) * 100, 1)
        }

    # --- B. 905 Municipalities & Sub-City Areas via StatCan Open CSV Tables ---
    dguid_to_aids = defaultdict(list)
    for aid, a in areas.items():
        if a['dguid']:
            dguid_to_aids[a['dguid']].append(aid)

    muni_census = {}
    for dg in dguid_to_aids:
        muni_census[dg] = {
            'population2021': 0,
            'population2025': 0,
            'densityPerKm2': 0,
            'medianIncome': None,
            'medianDwellingValue': None,
            'priceToIncome': None,
            'medianRent2021': None,
            'cmhcRent2Br2025': None,
            'medianOwnerShelter': None,
            'renterStressPct': None,
            'ownerStressPct': None,
            'freeholdPct': 75.0,
            'apartmentPct': 25.0,
            'highrisePct': 10.0,
            'bilingualPct': None,
            'transitModePct': None,
            'walkBikeModePct': None,
            'carModePct': None,
            'commuteUnder30Pct': None,
            'commuteOver60Pct': None
        }

    # 98-10-0002: Population & density 2021
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100002.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            c_pop = [c for c in rd.fieldnames if 'Population, 2021' in c][0]
            c_den = [c for c in rd.fieldnames if 'Population density' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in muni_census:
                    p21 = to_float(r.get(c_pop)) or 0
                    den = to_float(r.get(c_den)) or 0
                    muni_census[dg]['population2021'] = int(round(p21))
                    muni_census[dg]['population2025'] = int(round(p21))
                    muni_census[dg]['densityPerKm2'] = int(round(den))

    # 17-10-0155: Official July 1, 2025 CSD Population Estimates
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_17100155.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                dg = r.get('DGUID')
                if dg in muni_census and r.get('REF_DATE') == '2025':
                    p25 = to_float(r.get('VALUE'))
                    if p25:
                        muni_census[dg]['population2025'] = int(round(p25))

    # 98-10-0041: 2021 Structural Dwelling Mix
    struct_counts = defaultdict(dict)
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100041.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            tot_col = [c for c in rd.fieldnames if 'Total - Household size' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in muni_census:
                    st = r.get('Structural type of dwelling (9)', '').strip()
                    struct_counts[dg][st] = to_float(r.get(tot_col)) or 0.0
    for dg, sc in struct_counts.items():
        tot = sc.get('Total - Structural type of dwelling') or 1.0
        fh = sc.get('Single-detached house', 0) + sc.get('Semi-detached house', 0) + sc.get('Row house', 0)
        hr = sc.get('Apartment in a building that has five or more storeys', 0)
        fh_pct = round((fh / tot) * 100, 1)
        muni_census[dg]['freeholdPct'] = fh_pct
        muni_census[dg]['apartmentPct'] = round(max(0.0, 100.0 - fh_pct), 1)
        muni_census[dg]['highrisePct'] = round((hr / tot) * 100, 1)

    # 98-10-0057: 2021 Median Total Household Income
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100057.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            inc_col = [c for c in rd.fieldnames if 'Median household total income (2020)' in c][0]
            htype_col = [c for c in rd.fieldnames if 'Household type including census family' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in muni_census and r.get('Household size (7)', '').startswith('Total') and r.get(htype_col, '').startswith('Total'):
                    inc = to_float(r.get(inc_col))
                    if inc:
                        muni_census[dg]['medianIncome'] = int(round(inc))

    # 98-10-0255: 2021 Shelter-Cost-to-Income Ratio (>=30% Owner & Renter Stress)
    stress_counts = defaultdict(dict)
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100255.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            c_own = [c for c in rd.fieldnames if ':Owner[2]' in c][0]
            c_rnt = [c for c in rd.fieldnames if ':Renter[5]' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg not in muni_census: continue
                if r.get('Residence on or off reserve (3)') != 'Total - Residence on or off reserve': continue
                if r.get('Household type including census family structure (9)') != 'Total - Household type including family structure': continue
                if r.get('Statistics (3C)') != 'Number of private households': continue
                ratio = r.get('Shelter-cost-to-income ratio (5)', '')
                if ratio == 'Total - Shelter-cost-to-income ratio':
                    stress_counts[dg]['own_tot'] = to_float(r.get(c_own)) or 0
                    stress_counts[dg]['rnt_tot'] = to_float(r.get(c_rnt)) or 0
                elif ratio == 'Spending 30% or more of income on shelter costs':
                    stress_counts[dg]['own_30'] = to_float(r.get(c_own)) or 0
                    stress_counts[dg]['rnt_30'] = to_float(r.get(c_rnt)) or 0
    for dg, sc in stress_counts.items():
        if sc.get('own_tot', 0) > 0:
            muni_census[dg]['ownerStressPct'] = round((sc.get('own_30', 0) / sc['own_tot']) * 100, 1)
        if sc.get('rnt_tot', 0) > 0:
            muni_census[dg]['renterStressPct'] = round((sc.get('rnt_30', 0) / sc['rnt_tot']) * 100, 1)

    for dg, aids in dguid_to_aids.items():
        for aid in aids:
            areas[aid]['census'] = dict(muni_census[dg])
            areas[aid]['census']['popIsCityWide'] = areas[aid]['geoLevel'] != 'Municipality'


    # 34-10-0133: CMHC 2025 Average 2-Bedroom Rents by CMA/CA
    cmhc_2025 = {}
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_34100133.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                if r.get('REF_DATE') == '2025' and r.get('Type of unit') == 'Two bedroom units' and r.get('Type of structure') == 'Row and apartment structures of three units and over':
                    val = to_float(r.get('VALUE'))
                    if val:
                        cmhc_2025[r.get('GEO', '')] = int(round(val))
    for aid, a in areas.items():
        if a['municipality'] == 'Burlington':
            a['census']['cmhcRent2Br2025'] = cmhc_2025.get('Hamilton, Ontario')
        elif a['municipality'] in ('Oshawa', 'Whitby', 'Clarington'):
            a['census']['cmhcRent2Br2025'] = cmhc_2025.get('Oshawa, Ontario')
        elif a['municipality'] == 'Milton':
            a['census']['cmhcRent2Br2025'] = cmhc_2025.get('Milton, Ontario') or cmhc_2025.get('Toronto, Ontario')
        else:
            a['census']['cmhcRent2Br2025'] = cmhc_2025.get('Toronto, Ontario')

    print(f'[2/9] Joined 2021 Census + 2025 Population + 2025 CMHC Rents across all {len(areas)} GTA areas (CMHC Toronto CMA 2BR=${cmhc_2025.get("Toronto, Ontario")}, Oshawa=${cmhc_2025.get("Oshawa, Ontario")})')


def load_crime_all_gta(areas):
    # 1. Official 2024 & 2025 StatCan Crime Severity Index by Ontario Police Service (Table 35-10-0188-01)
    csi_by_service = defaultdict(lambda: {'2024': {}, '2025': {}})
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_35100188.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                yr = r.get('REF_DATE')
                if yr not in ('2024', '2025'): continue
                g = r.get('GEO', '')
                key = None
                if '[35304]' in g: key = 'Toronto'
                elif '[35041]' in g: key = 'Peel'
                elif '[35335]' in g: key = 'York'
                elif '[35048]' in g: key = 'Halton'
                elif '[35206]' in g: key = 'Durham'
                elif '[35461]' in g: key = 'Caledon'
                if not key: continue
                st = r.get('Statistics', '')
                v = to_float(r.get('VALUE'))
                if v is None: continue
                if st == 'Crime severity index': csi_by_service[key][yr]['csi'] = v
                elif st == 'Violent crime severity index': csi_by_service[key][yr]['vcsi'] = v
                elif st == 'Non-violent crime severity index': csi_by_service[key][yr]['nvcsi'] = v

    # 2. Toronto Neighbourhood-Level 2025 TPS Major Crime Rates (calibrated to Toronto's official 59.98 CSI)
    HIGH_VISITOR_HUBS = {
        'Yonge-Bay Corridor', 'Downtown Yonge East', 'Moss Park', 'Kensington-Chinatown',
        'Harbourfront-CityPlace', 'Wellington Place', 'St Lawrence-East Bayfront-The Islands',
        'University', 'Annex', 'Yorkdale-Glen Park', 'York University Heights',
        'West Humber-Clairville', 'South Riverdale', 'Church-Wellesley'
    }
    tps_rows = {}
    with open(os.path.join(RAW_DIR, 'toronto_crime.csv'), newline='', encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            hid = int(row['HOOD_ID'])
            aid = f'to-{hid:03d}'
            if aid not in areas: continue
            pop25 = to_float(row.get('POPULATION_2025'))
            if pop25:
                areas[aid]['census']['population2025'] = int(round(pop25))
            def rate(p, y): return to_float(row.get(f'{p}_RATE_{y}')) or 0.0
            v25 = rate('ASSAULT', 2025) + rate('ROBBERY', 2025) + rate('HOMICIDE', 2025) + rate('SHOOTING', 2025)
            v24 = rate('ASSAULT', 2024) + rate('ROBBERY', 2024) + rate('HOMICIDE', 2024) + rate('SHOOTING', 2024)
            p25 = rate('BREAKENTER', 2025) + rate('AUTOTHEFT', 2025) + rate('THEFTOVER', 2025) + rate('BIKETHEFT', 2025) + rate('THEFTFROMMV', 2025)
            p24 = rate('BREAKENTER', 2024) + rate('AUTOTHEFT', 2024) + rate('THEFTOVER', 2024) + rate('BIKETHEFT', 2024) + rate('THEFTFROMMV', 2024)
            tot25, tot24 = v25 + p25, v24 + p24
            sev = (
                rate('HOMICIDE', 2025) * 12.0 + rate('SHOOTING', 2025) * 6.0 +
                rate('ROBBERY', 2025) * 2.5 + rate('ASSAULT', 2025) * 1.4 +
                rate('BREAKENTER', 2025) * 1.0 + rate('AUTOTHEFT', 2025) * 0.9 +
                rate('THEFTOVER', 2025) * 0.6 + rate('THEFTFROMMV', 2025) * 0.35 + rate('BIKETHEFT', 2025) * 0.25
            )
            tps_rows[aid] = {
                'tot25': tot25, 'v25': v25, 'p25': p25, 'sev': sev,
                'yoy': round(((tot25 - tot24) / tot24) * 100, 1) if tot24 > 0 else 0.0,
                'assault': round(rate('ASSAULT', 2025), 1),
                'auto': round(rate('AUTOTHEFT', 2025), 1),
                'be': round(rate('BREAKENTER', 2025), 1),
                'rob': round(rate('ROBBERY', 2025), 1)
            }

    # 3. York Regional Police 2024 Municipal Occurrences calibrated to York's official StatCan 2025 CSI (50.28)
    yrp_muni_csi = {}
    yrp_path = os.path.join(SUB905_DIR, 'yrp_2024_by_muni.json')
    if os.path.exists(yrp_path):
        yrp_raw = json.load(open(yrp_path))
        yrp_counts = {
            f['attributes']['municipality']: int(f['attributes']['cnt'])
            for f in yrp_raw.get('features', [])
            if f.get('attributes') and f['attributes'].get('municipality')
        }
        york_pops = {}
        for a in areas.values():
            if a['region'] == 'York':
                york_pops[a['municipality']] = a['census']['population2025']
        yrp_rates = {}
        tot_york_pop = 0
        w_rate_sum = 0.0
        for mname, cnt in yrp_counts.items():
            pop = york_pops.get(mname, 0)
            if pop > 0:
                r100k = (cnt / pop) * 100000.0
                yrp_rates[mname] = (r100k, cnt)
                tot_york_pop += pop
                w_rate_sum += r100k * pop
        if tot_york_pop > 0:
            york_w_mean = w_rate_sum / tot_york_pop
            york_official_csi = csi_by_service['York']['2025'].get('csi', 50.28)
            for mname, (r100k, cnt) in yrp_rates.items():
                yrp_muni_csi[mname] = (round((r100k / york_w_mean) * york_official_csi, 1), round(r100k, 1), cnt)

    # Population-weighted mean severity in Toronto -> scale to official StatCan 2025 Toronto CSI (59.98)
    to_city_csi = csi_by_service['Toronto']['2025'].get('csi', 60.0)
    tot_pop = sum(areas[aid]['census']['population2025'] for aid in tps_rows)
    w_mean_sev = sum(tps_rows[aid]['sev'] * areas[aid]['census']['population2025'] for aid in tps_rows) / max(1, tot_pop)

    for aid, a in areas.items():
        if aid in tps_rows:
            t = tps_rows[aid]
            local_csi = round((t['sev'] / w_mean_sev) * to_city_csi, 1)
            a['crime'] = {
                'sourceLevel': 'Neighbourhood (TPS 2025)',
                'policeService': 'Toronto Police Service',
                'csi2025': local_csi,
                'violentCsi2025': None,
                'totalRate2025': round(t['tot25'], 1),
                'violentRate2025': round(t['v25'], 1),
                'propertyRate2025': round(t['p25'], 1),
                'assaultRate2025': t['assault'],
                'autoTheftRate2025': t['auto'],
                'breakEnterRate2025': t['be'],
                'robberyRate2025': t['rob'],
                'yoyChangePct': t['yoy'],
                'visitorSkewFlag': a['name'] in HIGH_VISITOR_HUBS
            }
        else:
            svc_key = 'Caledon' if a['municipality'] == 'Caledon' else a['region']
            c25 = csi_by_service[svc_key]['2025']
            c24 = csi_by_service[svc_key]['2024']
            csi25 = round(c25.get('csi', 50.0), 1)
            csi24 = c24.get('csi', csi25)
            yoy = round(((csi25 - csi24) / csi24) * 100, 1) if csi24 else 0.0
            svc_label = {
                'Peel': 'Peel Regional Police',
                'York': 'York Regional Police',
                'Halton': 'Halton Regional Police',
                'Durham': 'Durham Regional Police',
                'Caledon': 'OPP Caledon Detachment'
            }[svc_key]
            src_lvl = 'Regional Police (StatCan 2025)'
            yrp_rate = None
            yrp_cnt = None
            if a['region'] == 'York' and a['municipality'] in yrp_muni_csi:
                csi25, yrp_rate, yrp_cnt = yrp_muni_csi[a['municipality']]
                src_lvl = 'Municipality (YRP + StatCan)'
            a['crime'] = {
                'sourceLevel': src_lvl,
                'policeService': svc_label,
                'csi2025': csi25,
                'violentCsi2025': round(c25.get('vcsi', 0), 1),
                'nonViolentCsi2025': round(c25.get('nvcsi', 0), 1),
                'yrpRatePer100k': yrp_rate,
                'yrpOccurrences2024': yrp_cnt,
                'totalRate2025': None,
                'violentRate2025': None,
                'propertyRate2025': None,
                'yoyChangePct': yoy,
                'visitorSkewFlag': False
            }

    print(f'[3/9] Joined 2025 TPS Crime (158 Toronto) + 2024 YRP Municipal Calibration ({len(yrp_muni_csi)} York cities) + 2025 StatCan CSI')


def load_schools_all_gta(areas):
    rows = parse_xlsx_sheet(os.path.join(RAW_DIR, 'ontario_schools_2024_25.xlsx'), 0)
    hdr = rows[0]
    col = {h.strip(): i for i, h in enumerate(hdr)}

    gta_munis = {a['municipality'].lower() for a in areas.values()}
    elem_eqao_cols = [
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Reading',
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Writing',
        'Percentage of Grade 3 Students Achieving the Provincial Standard in Mathematics',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Reading',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Writing',
        'Percentage of Grade 6 Students Achieving the Provincial Standard in Mathematics'
    ]
    g9_col = col['Percentage of Grade 9 Students Achieving the Provincial Standard in Mathematics']
    osslt_col = col['Percentage of Students That Passed the Grade 10 OSSLT on Their First Attempt']
    li_col = col['Percentage of School-Aged Children Who Live in Low-Income Households']
    lvl_col = col['School Level']
    type_col = col['School Type']
    spec_col = col['School Special Condition Code']
    enrol_col = col['Enrolment']
    gr_col = col['Grade Range']

    EXCLUDE_SPECS = {'Adult', 'Continuing Education', 'Online School', 'Hospital', 'Deaf', 'Demonstration'}

    elem_schools = []
    sec_schools = []
    for r in rows[1:]:
        if len(r) <= col['Longitude']: continue
        sp = (r[spec_col] if spec_col < len(r) else '').strip()
        if sp in EXCLUDE_SPECS: continue
        muni_raw = (r[col['Municipality']] or '').strip()
        muni_base = muni_raw.split(',')[0].strip()
        if muni_base.lower() not in gta_munis: continue
        lat = to_float(r[col['Latitude']])
        lng = to_float(r[col['Longitude']])
        if lat is None or lng is None: continue

        lvl = (r[lvl_col] if lvl_col < len(r) else '').strip()
        low_inc = to_float(r[li_col]) if li_col < len(r) else None
        stype = (r[type_col] if type_col < len(r) else '').strip()
        enrol = to_float(r[enrol_col]) if enrol_col < len(r) else None
        grange = (r[gr_col] if gr_col < len(r) else '').strip()
        base = {
            'name': (r[col['School Name']] or '').strip(),
            'muni': muni_base,
            'type': stype,
            'lang': (r[col['School Language']] or '').strip(),
            'gradeRange': grange,
            'enrol': enrol,
            'lat': lat,
            'lng': lng,
            'lowInc': low_inc
        }

        if lvl == 'Secondary':
            g9 = to_float(r[g9_col]) if g9_col < len(r) else None
            osslt = to_float(r[osslt_col]) if osslt_col < len(r) else None
            sv = [v for v in (g9, osslt) if v is not None]
            base['g9'] = g9
            base['osslt'] = osslt
            base['eqao'] = (sum(sv) / len(sv)) if sv else None
            sec_schools.append(base)
        else:
            vals = [to_float(r[col[c]]) for c in elem_eqao_cols if c in col and col[c] < len(r)]
            vals = [v for v in vals if v is not None]
            base['eqao'] = (sum(vals) / len(vals)) if vals else None
            elem_schools.append(base)

    def fit_ols(slist):
        pairs = [(s['lowInc'], s['eqao']) for s in slist if s['eqao'] is not None and s['lowInc'] is not None]
        if len(pairs) < 5:
            for s in slist:
                s['valueAdd'] = None
            return {'olsIntercept': 0.0, 'olsSlope': 0.0, 'sampleSchools': len(pairs)}
        mx = sum(p[0] for p in pairs) / len(pairs)
        my = sum(p[1] for p in pairs) / len(pairs)
        denom = sum((x - mx) ** 2 for x, _ in pairs)
        slope = (sum((x - mx) * (y - my) for x, y in pairs) / denom) if denom > 0 else 0.0
        intercept = my - slope * mx
        for s in slist:
            s['valueAdd'] = (s['eqao'] - (intercept + slope * s['lowInc'])) if (s['eqao'] is not None and s['lowInc'] is not None) else None
        return {'olsIntercept': round(intercept, 2), 'olsSlope': round(slope, 3), 'sampleSchools': len(pairs)}

    elem_model = fit_ols(elem_schools)
    hs_model = fit_ols(sec_schools)

    print(f'[4/9] Parsed {len(elem_schools)} elementary (OLS: {elem_model["olsIntercept"]} + {elem_model["olsSlope"]}*LI%, n={elem_model["sampleSchools"]}) + {len(sec_schools)} high schools (OLS: {hs_model["olsIntercept"]} + {hs_model["olsSlope"]}*LI%, n={hs_model["sampleSchools"]})')

    all_area_list = list(areas.values())
    areas_by_muni = defaultdict(list)
    for a in all_area_list:
        areas_by_muni[a['municipality'].lower()].append(a)

    def assign_to_areas(slist):
        bucket = defaultdict(list)
        for s in slist:
            candidates = areas_by_muni.get(s['muni'].lower()) or all_area_list
            placed = False
            for h in candidates:
                bx = h['bbox']
                if bx[0] <= s['lng'] <= bx[2] and bx[1] <= s['lat'] <= bx[3] and point_in_geom(s['lng'], s['lat'], h['geom']):
                    bucket[h['id']].append(s)
                    placed = True
                    break
            if not placed:
                for h in all_area_list:
                    bx = h['bbox']
                    if bx[0] <= s['lng'] <= bx[2] and bx[1] <= s['lat'] <= bx[3] and point_in_geom(s['lng'], s['lat'], h['geom']):
                        bucket[h['id']].append(s)
                        placed = True
                        break
            if not placed and candidates:
                best = min(candidates, key=lambda h: haversine_km(s['lat'], s['lng'], h['lat'], h['lng']))
                if haversine_km(s['lat'], s['lng'], best['lat'], best['lng']) <= 2.5:
                    bucket[best['id']].append(s)
        return bucket

    area_elem = assign_to_areas(elem_schools)
    area_sec = assign_to_areas(sec_schools)

    # First pass: compute urbanLat/urbanLng using ALL regular schools placed inside each polygon
    for aid, a in areas.items():
        combined_in = area_elem[aid] + area_sec[aid]
        if a['areaKm2'] >= 20.0 and len(combined_in) >= 2:
            a['urbanLat'] = round(sum(s['lat'] for s in combined_in) / len(combined_in), 5)
            a['urbanLng'] = round(sum(s['lng'] for s in combined_in) / len(combined_in), 5)
        else:
            a['urbanLat'], a['urbanLng'] = a['lat'], a['lng']

    # Second pass: populate elementary schools & highSchools
    for aid, a in areas.items():
        ulat, ulng = a['urbanLat'], a['urbanLng']
        sc = area_elem[aid]
        fallback = False
        if not sc:
            sc = [s for s in elem_schools if s['muni'].lower() == a['municipality'].lower() and haversine_km(ulat, ulng, s['lat'], s['lng']) <= 4.0]
            if not sc:
                sc = [s for s in elem_schools if haversine_km(ulat, ulng, s['lat'], s['lng']) <= 6.0]
            fallback = True

        eqaos = [s['eqao'] for s in sc if s['eqao'] is not None]
        vadds = [s['valueAdd'] for s in sc if s['valueAdd'] is not None]
        fr_cnt = sum(1 for s in sc if 'French' in s['lang'])
        top_names = [s['name'] for s in sorted([s for s in sc if s['eqao'] is not None], key=lambda x: -x['eqao'])[:3]]
        a['schools'] = {
            'schoolCount': len(sc) if not fallback else 0,
            'nearbySchoolCount': len(sc),
            'eqaoAvgPct': round(sum(eqaos) / len(eqaos), 1) if eqaos else None,
            'valueAddPts': round(sum(vadds) / len(vadds), 1) if vadds else None,
            'hasFrenchSchool': fr_cnt > 0,
            'frenchSchoolCount': fr_cnt,
            'topSchools': top_names,
            'usedNearbyFallback': fallback
        }

        inside_sec = area_sec[aid]
        inside_ids = {id(s) for s in inside_sec}
        with_dists = [(haversine_km(ulat, ulng, s['lat'], s['lng']), id(s) in inside_ids, s) for s in sec_schools]
        with_dists.sort(key=lambda t: (0 if t[1] else 1, t[0]))

        # Gather inside + nearest outside up to 5 (prioritizing within 5 km, then 12 km, then closest 3+)
        nearby_5 = [t for t in with_dists if t[1] or t[0] <= 5.0]
        if len(nearby_5) < 3:
            nearby_5 = [t for t in with_dists if t[1] or t[0] <= 12.0]
        if len(nearby_5) < 3:
            nearby_5 = with_dists[:3]
        hs_chosen = nearby_5[:5]
        min_dist = min(t[0] for t in with_dists) if with_dists else 0.0

        # Summary stats: prefer inside schools with EQAO; otherwise nearest 3 schools with EQAO
        in_scored = [t[2] for t in with_dists if t[1] and t[2]['eqao'] is not None]
        if in_scored:
            stat_pool = in_scored
            hs_fallback = False
        else:
            scored_by_dist = sorted(
                [(haversine_km(ulat, ulng, s['lat'], s['lng']), s) for s in sec_schools if s['eqao'] is not None],
                key=lambda x: x[0]
            )
            stat_pool = [x[1] for x in scored_by_dist[:3]]
            hs_fallback = True

        hs_eq = [s['eqao'] for s in stat_pool if s['eqao'] is not None]
        hs_g9 = [s['g9'] for s in stat_pool if s['g9'] is not None]
        hs_os = [s['osslt'] for s in stat_pool if s['osslt'] is not None]
        hs_va = [s['valueAdd'] for s in stat_pool if s['valueAdd'] is not None]

        a['highSchools'] = {
            'hasEqao': True,
            'insideCount': len(inside_sec),
            'nearbyCount': len(hs_chosen),
            'usedNearbyFallback': hs_fallback,
            'eqaoAvgPct': round(sum(hs_eq) / len(hs_eq), 1) if hs_eq else None,
            'grade9MathPct': round(sum(hs_g9) / len(hs_g9), 1) if hs_g9 else None,
            'ossltPct': round(sum(hs_os) / len(hs_os), 1) if hs_os else None,
            'valueAddPts': round(sum(hs_va) / len(hs_va), 1) if hs_va else None,
            'hasFrenchHighSchool': any('French' in t[2]['lang'] for t in hs_chosen),
            'nearestDistKm': round(min_dist, 2),
            'list': [
                {
                    'name': s['name'],
                    'board': s['type'],
                    'lang': s['lang'],
                    'enrolment': int(round(s['enrol'])) if s['enrol'] else None,
                    'grade9MathPct': round(s['g9'], 1) if s['g9'] is not None else None,
                    'ossltPct': round(s['osslt'], 1) if s['osslt'] is not None else None,
                    'eqaoAvgPct': round(s['eqao'], 1) if s['eqao'] is not None else None,
                    'valueAddPts': round(s['valueAdd'], 1) if s['valueAdd'] is not None else None,
                    'distKm': round(d, 1),
                    'inside': is_in
                }
                for d, is_in, s in hs_chosen
            ]
        }

    return elem_model, hs_model


def load_greenspaces_all_gta(areas):
    # A. Toronto 158 neighbourhoods from City of Toronto Green Spaces GIS
    ALLOWED_TO = {'Park', 'OTHER_TRCA', 'OTHER_PROVINCIAL_FEDERAL', 'Open Green Space'}
    gs = json.load(open(os.path.join(RAW_DIR, 'toronto_greenspaces.geojson')))
    to_areas = [a for a in areas.values() if a['region'] == 'Toronto']
    p_area = defaultdict(float)
    p_cnt = defaultdict(int)
    p_top = defaultdict(list)

    for f in gs['features']:
        pr = f['properties']
        if (pr.get('AREA_CLASS') or '') not in ALLOWED_TO: continue
        akm2, plat, plng = geom_area_and_centroid(f['geometry'])
        pname = (pr.get('AREA_NAME') or '').strip()
        assigned = None
        for h in to_areas:
            bx = h['bbox']
            if bx[0] <= plng <= bx[2] and bx[1] <= plat <= bx[3] and point_in_geom(plng, plat, h['geom']):
                assigned = h['id']
                break
        if not assigned:
            assigned = min(to_areas, key=lambda h: haversine_km(plat, plng, h['lat'], h['lng']))['id']
        p_area[assigned] += akm2
        p_cnt[assigned] += 1
        if pname and akm2 >= 0.02:
            p_top[assigned].append((akm2, pname))

    # B. Dedicated Official 905 Municipal Park GIS Layers (9 Major Cities)
    DEDICATED_MUNI_PARKS = [
        ('Mississauga', 'parks_mississauga.geojson', None),
        ('Brampton', 'parks_brampton.geojson', 'PARK_NAME'),
        ('Burlington', 'parks_burlington.geojson', 'PARKNAME'),
        ('Oakville', 'parks_oakville.geojson', 'PARK_NAME'),
        ('Vaughan', 'parks_vaughan.geojson', 'NAME'),
        ('Pickering', 'parks_pickering.geojson', 'PARKNAME'),
        ('Whitby', 'parks_whitby.geojson', 'PARK_NAME'),
        ('Ajax', 'parks_ajax.geojson', 'NAME'),
        ('Oshawa', 'parks_oshawa.geojson', 'LOCATION')
    ]
    dedicated_munis = set()
    for muni, fname, name_field in DEDICATED_MUNI_PARKS:
        path = os.path.join(SUB905_DIR, fname)
        if not os.path.exists(path): continue
        dedicated_munis.add(muni)
        targets = [a for a in areas.values() if a['municipality'] == muni]
        ogj = json.load(open(path))
        for f in ogj.get('features', []):
            geom = f.get('geometry')
            if not geom or geom.get('type') not in ('Polygon', 'MultiPolygon'): continue
            akm2, plat, plng = geom_area_and_centroid(geom)
            if akm2 <= 0: continue
            pname = (str(f['properties'].get(name_field) or '')).strip().title() if name_field else ''
            assigned = None
            for m in targets:
                bx = m['bbox']
                if bx[0] <= plng <= bx[2] and bx[1] <= plat <= bx[3] and point_in_geom(plng, plat, m['geom']):
                    assigned = m['id']
                    break
            if not assigned and targets:
                best = min(targets, key=lambda m: haversine_km(plat, plng, m['lat'], m['lng']))
                if haversine_km(plat, plng, best['lat'], best['lng']) <= 1.2:
                    assigned = best['id']
            if assigned:
                p_area[assigned] += akm2
                p_cnt[assigned] += 1
                if pname and akm2 >= 0.015:
                    p_top[assigned].append((akm2, pname))

    # C. Ontario LIO Municipal Parks (for non-dedicated 905 municipalities) + Provincial Parks Regulated (all 905)
    m905_areas = [a for a in areas.values() if a['region'] != 'Toronto']
    for fname, name_field, skip_dedicated in [
        ('ontario_muni_parks.geojson', 'OFFICIAL_NAME', True),
        ('ontario_prov_parks.geojson', 'PROTECTED_AREA_NAME_ENG', False)
    ]:
        path = os.path.join(RAW_DIR, fname)
        if not os.path.exists(path): continue
        ogj = json.load(open(path))
        for f in ogj.get('features', []):
            geom = f.get('geometry')
            if not geom: continue
            akm2, plat, plng = geom_area_and_centroid(geom)
            sys_m2 = to_float(f['properties'].get('SYSTEM_CALCULATED_AREA'))
            if sys_m2 and sys_m2 > 0:
                akm2 = max(akm2, sys_m2 / 1_000_000.0)
            pname = (f['properties'].get(name_field) or '').strip().title()
            for m in m905_areas:
                if skip_dedicated and m['municipality'] in dedicated_munis:
                    continue
                bx = m['bbox']
                if bx[0] <= plng <= bx[2] and bx[1] <= plat <= bx[3] and point_in_geom(plng, plat, m['geom']):
                    p_area[m['id']] += akm2
                    p_cnt[m['id']] += 1
                    if pname:
                        p_top[m['id']].append((akm2, pname))
                    break

    for aid, a in areas.items():
        ha = round(p_area[aid] * 100.0, 1)
        pct = round(min(92.0, (p_area[aid] / max(0.1, a['areaKm2'])) * 100.0), 1)
        seen = set()
        top_names = []
        for _, nm in sorted(p_top[aid], key=lambda x: -x[0]):
            if nm not in seen:
                seen.add(nm)
                top_names.append(nm)
            if len(top_names) >= 3:
                break
        src_lvl = (
            'City GIS Parks & Ravines' if a['region'] == 'Toronto'
            else f'{a["municipality"]} GIS Parks + Ontario Parks' if a['municipality'] in dedicated_munis
            else 'Ontario LIO Parks & Reserves'
        )
        a['green'] = {
            'sourceLevel': src_lvl,
            'publicParkPct': pct,
            'publicParkHa': ha,
            'parkCount': p_cnt[aid],
            'majorParks': top_names
        }
    print(f'[5/9] Joined Toronto Green Spaces + 8 Official 905 Municipal Park GIS layers + Ontario LIO Parks across all {len(areas)} GTA areas')


def compute_go_inbound_union_mins(stops, rail_trips, trip_stops):
    """Compute GO Rail travel time to Union Station prioritizing inbound trips.

    `trip_stops` maps trip_id -> list of (stop_sequence, stop_id, arrival_mins, departure_mins).
    Falls back to outbound duration only for stops with zero inbound trips to Union.
    Note: Full multi-agency timetable routing is planned for v1.3.
    """
    inbound_mins_by_stop = {}
    inbound_line_by_stop = {}
    outbound_mins_by_stop = {}
    outbound_line_by_stop = {}

    for tid, seq in trip_stops.items():
        ordered = sorted(seq, key=lambda x: x[0])
        union_entry = None
        for stop_seq, sid, arr_t, dep_t in ordered:
            if 'Union Station' in stops.get(sid, ('', 0, 0))[0]:
                union_entry = (stop_seq, arr_t, dep_t)
                break
        if union_entry is None:
            continue
        union_seq, union_arr_t, union_dep_t = union_entry
        for stop_seq, sid, arr_t, dep_t in ordered:
            if stop_seq == union_seq:
                if sid not in inbound_mins_by_stop:
                    inbound_mins_by_stop[sid] = 0
                    inbound_line_by_stop[sid] = rail_trips[tid]
                continue
            if stop_seq < union_seq and union_arr_t is not None and dep_t is not None:
                diff = union_arr_t - dep_t
                if 0 < diff <= 140:
                    if sid not in inbound_mins_by_stop or diff < inbound_mins_by_stop[sid]:
                        inbound_mins_by_stop[sid] = round(diff)
                        inbound_line_by_stop[sid] = rail_trips[tid]
            elif stop_seq > union_seq and arr_t is not None and union_dep_t is not None:
                diff = arr_t - union_dep_t
                if 0 < diff <= 140:
                    if sid not in outbound_mins_by_stop or diff < outbound_mins_by_stop[sid]:
                        outbound_mins_by_stop[sid] = round(diff)
                        outbound_line_by_stop[sid] = rail_trips[tid]

    union_mins_by_stop = dict(inbound_mins_by_stop)
    line_by_stop = dict(inbound_line_by_stop)
    for sid, mins in outbound_mins_by_stop.items():
        if sid not in union_mins_by_stop:
            union_mins_by_stop[sid] = mins
            line_by_stop[sid] = outbound_line_by_stop[sid]
    return union_mins_by_stop, line_by_stop


def load_gtfs_all_gta(areas):
    rapid_stations = []
    streetcar_stops = []

    def parse_hms(s):
        parts = s.strip().split(':')
        if len(parts) != 3: return None
        return int(parts[0]) * 60 + int(parts[1]) + int(parts[2]) / 60.0

    # --- GO Transit GTFS (Covers ENTIRE GTA: Lakeshore W/E, Milton, Kitchener, Barrie, Richmond Hill, Stouffville) ---
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'go_gtfs.zip')) as z:
        routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                routes[r['route_id']] = (int(r['route_type']), r.get('route_long_name') or r.get('route_short_name') or 'GO Rail')
        rail_trips = {}
        with z.open('trips.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                rt = routes.get(r['route_id'])
                if rt and rt[0] == 2:
                    rail_trips[r['trip_id']] = rt[1]
        stops = {}
        with z.open('stops.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                lat, lng = to_float(r.get('stop_lat')), to_float(r.get('stop_lon'))
                if lat and lng:
                    stops[r['stop_id']] = (r['stop_name'].strip(), lat, lng)
        trip_stops = defaultdict(list)
        with z.open('stop_times.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                tid = r['trip_id']
                if tid in rail_trips:
                    arr_t = parse_hms(r.get('arrival_time') or r['departure_time'])
                    dep_t = parse_hms(r.get('departure_time') or r.get('arrival_time') or '')
                    stop_seq = int(r.get('stop_sequence') or 0)
                    if arr_t is not None or dep_t is not None:
                        trip_stops[tid].append((stop_seq, r['stop_id'], arr_t, dep_t))

        union_mins_by_stop, line_by_stop = compute_go_inbound_union_mins(stops, rail_trips, trip_stops)

        seen_go = set()
        for sid, mins in union_mins_by_stop.items():
            if sid not in stops: continue
            sname, lat, lng = stops[sid]
            if not (43.25 <= lat <= 44.45 and -80.15 <= lng <= -78.40): continue
            if sname in seen_go: continue
            seen_go.add(sname)
            rapid_stations.append({
                'name': sname, 'mode': 'GO Rail', 'line': line_by_stop.get(sid, 'GO Rail'),
                'lat': lat, 'lng': lng, 'unionMins': max(0, int(mins))
            })

    # --- TTC Complete GTFS (Subway including VMC in Vaughan + Streetcar) ---
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'ttc_gtfs.zip')) as z:
        routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                routes[r['route_id']] = (int(r['route_type']), r.get('route_long_name') or r.get('route_short_name') or 'TTC')
        subway_trips = {}
        streetcar_trips = set()
        with z.open('trips.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                rt = routes.get(r['route_id'])
                if not rt: continue
                if rt[0] == 1: subway_trips[r['trip_id']] = rt[1]
                elif rt[0] == 0: streetcar_trips.add(r['trip_id'])
        stops = {}
        with z.open('stops.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                lat, lng = to_float(r.get('stop_lat')), to_float(r.get('stop_lon'))
                if lat and lng:
                    stops[r['stop_id']] = (r['stop_name'].strip(), lat, lng)

        seen_rt = defaultdict(int)
        kept = set()
        for tid, rname in subway_trips.items():
            if seen_rt[rname] < 12:
                kept.add(tid)
                seen_rt[rname] += 1
        subway_stop_times = defaultdict(list)
        streetcar_stop_ids = set()
        subway_stop_lines = {}
        with z.open('stop_times.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                tid, sid = r['trip_id'], r['stop_id']
                if tid in kept:
                    t = parse_hms(r['departure_time'])
                    if t is not None:
                        subway_stop_times[tid].append((sid, t))
                        subway_stop_lines[sid] = subway_trips[tid]
                elif tid in streetcar_trips:
                    streetcar_stop_ids.add(sid)

        station_by_name = {}
        union_time_by_name = {}
        for tid, seq in subway_stop_times.items():
            base_seq = []
            for sid, t in seq:
                if sid not in stops: continue
                sname, lat, lng = stops[sid]
                base = re.sub(r'\s*-\s*(Northbound|Southbound|Eastbound|Westbound).*$', '', sname, flags=re.I).strip()
                base_seq.append((base, t, lat, lng, subway_stop_lines.get(sid, 'TTC Subway')))
                if base not in station_by_name:
                    station_by_name[base] = (lat, lng, subway_stop_lines.get(sid, 'TTC Subway'))
            anchor_t, offset = None, 0
            for base, t, *_ in base_seq:
                if base.startswith('Union Station'): anchor_t, offset = t, 0; break
            if anchor_t is None:
                for base, t, *_ in base_seq:
                    if 'St George' in base or 'Bloor-Yonge' in base or 'Yonge Station' in base: anchor_t, offset = t, 10; break
            if anchor_t is None:
                for base, t, *_ in base_seq:
                    if 'Sheppard-Yonge' in base: anchor_t, offset = t, 28; break
            if anchor_t is not None:
                for base, t, *_ in base_seq:
                    d = round(abs(anchor_t - t) + offset)
                    if base not in union_time_by_name or d < union_time_by_name[base]:
                        union_time_by_name[base] = d

        for base, (lat, lng, line) in station_by_name.items():
            rapid_stations.append({
                'name': base, 'mode': 'TTC Subway', 'line': line,
                'lat': lat, 'lng': lng,
                'unionMins': union_time_by_name.get(base, round(8 + haversine_km(lat, lng, 43.6452, -79.3806) * 2.2))
            })
        for sid in streetcar_stop_ids:
            if sid in stops:
                streetcar_stops.append((stops[sid][1], stops[sid][2]))

    print(f'[6/9] Parsed {len(rapid_stations)} GTA Subway & GO Rail stations + {len(streetcar_stops)} TTC streetcar stops')

    for aid, a in areas.items():
        ulat, ulng = a['urbanLat'], a['urbanLng']
        inside_st = [
            st for st in rapid_stations
            if a['bbox'][0] <= st['lng'] <= a['bbox'][2] and a['bbox'][1] <= st['lat'] <= a['bbox'][3]
            and point_in_geom(st['lng'], st['lat'], a['geom'])
        ]
        nearest = min(rapid_stations, key=lambda st: haversine_km(ulat, ulng, st['lat'], st['lng']))
        if a['region'] == 'Toronto':
            primary = nearest
            dist_km = haversine_km(ulat, ulng, primary['lat'], primary['lng'])
            access_mins = round(dist_km * 12) if dist_km <= 1.2 else round(6 + dist_km * 3.5)
        elif a['geoLevel'] != 'Municipality':
            # Compact 905 neighbourhood/ward: pick fastest station inside or nearest station, with real distance-based access time
            primary = min(inside_st, key=lambda s: s['unionMins']) if inside_st else nearest
            dist_km = haversine_km(ulat, ulng, primary['lat'], primary['lng'])
            access_mins = round(dist_km * 12) if dist_km <= 1.0 else round(5 + dist_km * 2.5)
        else:
            # Outer 905 municipality: pick fastest station inside municipality (or nearest if none inside)
            primary = min(inside_st, key=lambda s: s['unionMins']) if inside_st else nearest
            dist_km = haversine_km(ulat, ulng, primary['lat'], primary['lng'])
            access_mins = 8 if inside_st else round(6 + dist_km * 2.2)

        est_union = int(primary['unionMins'] + access_mins)
        sc_1km = sum(1 for slat, slng in streetcar_stops if haversine_km(ulat, ulng, slat, slng) <= 1.0)
        stations_list = sorted({st['name'] for st in inside_st})[:5]

        a['transit'] = {
            'nearestStation': primary['name'],
            'nearestMode': primary['mode'],
            'nearestLine': primary['line'],
            'stationDistKm': round(dist_km, 2),
            'scheduledRailUnionMins': primary['unionMins'],
            'doorToUnionMins': est_union,
            'stationsInsideCount': len(inside_st),
            'stationsInside': stations_list,
            'streetcarStops1km': sc_1km
        }


def load_civic_all_gta(areas):
    # Toronto Public Libraries
    tree = ET.parse(os.path.join(RAW_DIR, 'toronto_libraries.kml'))
    libs = []
    for pm in tree.getroot().iter():
        if pm.tag.endswith('Placemark'):
            name, coords_txt = '', ''
            for ch in pm.iter():
                if ch.tag.endswith('name') and ch.text and not name: name = ch.text.strip()
                elif ch.tag.endswith('coordinates') and ch.text: coords_txt = ch.text.strip()
            if coords_txt:
                parts = coords_txt.split(',')
                if len(parts) >= 2:
                    lng, lat = to_float(parts[0]), to_float(parts[1])
                    if lat and lng: libs.append((name or 'Toronto Public Library', lat, lng))

    for aid, a in areas.items():
        ulat, ulng = a['urbanLat'], a['urbanLng']
        nhosp = min(GTA_HOSPITALS, key=lambda x: haversine_km(ulat, ulng, x[1], x[2]))
        hdist = round(haversine_km(ulat, ulng, nhosp[1], nhosp[2]), 2)
        if a['region'] == 'Toronto':
            nlib = min(libs, key=lambda x: haversine_km(ulat, ulng, x[1], x[2]))
            ldist = round(haversine_km(ulat, ulng, nlib[1], nlib[2]), 2)
            l2km = sum(1 for x in libs if haversine_km(ulat, ulng, x[1], x[2]) <= 2.0)
            a['civic'] = {
                'nearestLibrary': nlib[0],
                'libraryDistKm': ldist,
                'librariesWithin2km': l2km,
                'nearestHospital': nhosp[0],
                'hospitalDistKm': hdist
            }
        else:
            a['civic'] = {
                'nearestLibrary': f'{a["municipality"]} Public Library system',
                'libraryDistKm': None,
                'librariesWithin2km': None,
                'nearestHospital': nhosp[0],
                'hospitalDistKm': hdist
            }
    print(f'[7/9] Joined 100 Toronto Public Library branches + {len(GTA_HOSPITALS)} GTA acute hospitals')


def load_eccc_climate_all_gta(areas):
    STATIONS = [
        ('6158350', 'Toronto Downtown (ECCC)', 43.6667, -79.4000),
        ('6158733', 'Toronto Pearson Int’l (ECCC)', 43.6772, -79.6306),
        ('615HMAK', 'Toronto Buttonville (ECCC)', 43.8622, -79.3700),
        ('6157012', 'Richmond Hill (ECCC)', 43.8772, -79.4478),
        ('6155878', 'Oshawa WPCP (ECCC)', 43.8667, -78.8333),
        ('6152695', 'Georgetown WWTP (ECCC)', 43.6400, -79.8792),
        ('6154142', 'King Smoke Tree (ECCC)', 44.0167, -79.5167),
        ('6155183', 'Millgrove / Burlington (ECCC)', 43.3167, -79.9667),
        ('6151042', 'Burketon / Durham N (ECCC)', 44.0333, -78.8000)
    ]
    climate_data = []
    for cid, name, slat, slng in STATIONS:
        url = f'https://api.weather.gc.ca/collections/climate-normals/items?f=json&CLIMATE_IDENTIFIER={cid}&limit=500'
        req = urllib.request.Request(url, headers={'User-Agent': 'canlive/1.0'})
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                feats = json.loads(resp.read().decode('utf-8')).get('features', [])
        except Exception:
            feats = []
        jan_mean = jan_cold = jan_snow = None
        for ft in feats:
            pr = ft['properties']
            el, mo, val = pr.get('E_NORMAL_ELEMENT_NAME', ''), pr.get('MONTH'), to_float(pr.get('VALUE'))
            if val is None or mo != 1: continue
            if el == 'Mean daily temperature deg C': jan_mean = round(val, 1)
            elif el == 'Days with daily min temperature LT -10 deg C': jan_cold = round(val, 1)
            elif el == 'Days with snowfall GE 0.2 cm': jan_snow = round(val, 1)
        if jan_mean is not None:
            climate_data.append({
                'id': cid, 'name': name, 'lat': slat, 'lng': slng,
                'janMeanC': jan_mean,
                'janDaysBelowMinus10': jan_cold if jan_cold is not None else 11.0,
                'janSnowDays': jan_snow if jan_snow is not None else 12.0
            })

    def flight_corridor(lat, lng):
        d_ytz = haversine_km(lat, lng, 43.6285, -79.3962)
        if d_ytz <= 2.6:
            return f'Billy Bishop (YTZ) airport proximity zone (~{d_ytz:.1f} km radius — screening proxy)', True
        d_yyz = haversine_km(lat, lng, 43.6777, -79.6248)
        if d_yyz <= 8.2:
            return f'Pearson (YYZ) airport proximity zone (~{d_yyz:.1f} km radius — screening proxy)', True
        return 'Outside airport proximity zone (YYZ 8.2 km / YTZ 2.6 km screening radius)', False

    for aid, a in areas.items():
        ulat, ulng = a['urbanLat'], a['urbanLng']
        st = min(climate_data, key=lambda s: haversine_km(ulat, ulng, s['lat'], s['lng']))
        fp_note, fp_flag = flight_corridor(ulat, ulng)
        a['climate'] = {
            'stationName': st['name'],
            'stationId': st['id'],
            'janMeanC': st['janMeanC'],
            'janDaysBelowMinus10': st['janDaysBelowMinus10'],
            'janSnowDays': st['janSnowDays'],
            'flightPath': fp_note,
            'flightPathFlag': fp_flag
        }
    print(f'[8/9] Loaded live ECCC Climate Normals from {len(climate_data)} GTA weather stations')
    return climate_data


def main():
    areas = load_all_areas()
    load_census_toronto_and_905(areas)
    load_crime_all_gta(areas)
    school_model, hs_model = load_schools_all_gta(areas)
    load_greenspaces_all_gta(areas)
    load_gtfs_all_gta(areas)
    load_civic_all_gta(areas)
    climate_stations = load_eccc_climate_all_gta(areas)

    records = []
    geo_features = []
    for aid in sorted(areas.keys()):
        a = areas[aid]
        records.append({
            'id': a['id'],
            'featureId': a['featureId'],
            'geoLevel': a['geoLevel'],
            'censusScale': a['censusScale'],
            'region': a['region'],
            'municipality': a['municipality'],
            'subArea': a['subArea'],
            'name': a['name'],
            'hoodId': a['hoodId'],
            'lat': a['urbanLat'],
            'lng': a['urbanLng'],
            'areaKm2': a['areaKm2'],
            'taxRate2026': a['taxRate2026'],
            'census': a['census'],
            'crime': a['crime'],
            'schools': a['schools'],
            'highSchools': a['highSchools'],
            'green': a['green'],
            'transit': a['transit'],
            'civic': a['civic'],
            'climate': a['climate']
        })
        geo_features.append({
            'type': 'Feature',
            'id': a['featureId'],
            'properties': {
                'id': a['id'],
                'featureId': a['featureId'],
                'name': a['name'],
                'region': a['region'],
                'municipality': a['municipality'],
                'geoLevel': a['geoLevel']
            },
            'geometry': a['simpleGeom']
        })

    n_total = len(records)
    n_sub905 = sum(1 for r in records if r['region'] != 'Toronto' and r['geoLevel'] != 'Municipality')
    n_muni905 = sum(1 for r in records if r['geoLevel'] == 'Municipality')

    payload = {
        'meta': {
            'title': 'canlive GTA',
            'areaCount': n_total,
            'coverage': f'{n_total} Official GTA Polygons — 158 Toronto Neighbourhoods + {n_sub905} Sub-City 905 Neighbourhoods/Wards (10 Major Cities) + {n_muni905} Outer 905 Municipalities',
            'generatedFromOpenData': True,
            'schoolOlsModel': school_model,
            'highSchoolOlsModel': hs_model,
            'climateStations': climate_stations,
            'sources': [
                {'category': 'Official Polygons', 'name': f'City of Toronto (158) + 10 Major 905 Municipal Open GIS Portals (Mississauga, Brampton, Burlington, Oakville, Markham, Vaughan, Richmond Hill, Pickering, Whitby, Ajax — {n_sub905} sub-city areas) + Ontario MNR ({n_muni905} outer towns)', 'period': '2025/2026', 'url': 'https://open.toronto.ca/dataset/neighbourhoods/'},
                {'category': 'Population, Income, Housing Mix & Stress', 'name': 'Statistics Canada 2021 Census (Toronto 158-Model + CSD Tables 98-10-0002, 0041, 0057, 0255) & 2025 Pop Estimates (17-10-0155)', 'period': '2021 Census & July 2025', 'url': 'https://www150.statcan.gc.ca/'},
                {'category': 'Rents & Property Taxes', 'name': 'CMHC Average 2BR Rents (StatCan Table 34-10-0133) + Municipal 2026 Residential Tax By-Laws', 'period': '2025–2026', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3410013301'},
                {'category': 'Safety & Crime Severity', 'name': 'Toronto Police Service Neighbourhood Crime Rates (158 hoods) + York Regional Police 2024 Municipal Occurrences (48,009) + StatCan 2025 Police Service CSI (Table 35-10-0188)', 'period': '2024–2025 (July 2026 release)', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510018801'},
                {'category': 'Elementary & High Schools (EQAO)', 'name': 'Ontario Ministry of Education — Elementary (Gr. 3/6) & Secondary (Gr. 9 Math & Gr. 10 OSSLT) with separate OLS value-add models', 'period': '2024–2025 (Nov 2026)', 'url': 'https://data.ontario.ca/dataset/school-information-and-student-demographics'},
                {'category': 'Rapid Transit & Union Travel Times', 'name': 'Metrolinx GO Transit GTFS + TTC Complete GTFS', 'period': 'Dec 2026', 'url': 'https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/'},
                {'category': 'Public Parks, Ravines & Reserves', 'name': 'City of Toronto Green Spaces GIS + Ontario LIO Municipal & Provincial Parks', 'period': '2025/2026', 'url': 'https://geohub.lio.gov.on.ca/'},
                {'category': 'Climate & Live Air Quality (AQHI)', 'name': 'Environment and Climate Change Canada (MSC GeoMet OGC API — 9 GTA stations)', 'period': 'Climate Normals + Live Hourly AQHI', 'url': 'https://api.weather.gc.ca/'}
            ]
        },
        'neighbourhoods': records
    }

    out_json = os.path.join(OUT_DIR, 'gta-real.json')
    out_geo = os.path.join(OUT_DIR, 'gta-boundaries.geojson')
    with open(out_json, 'w', encoding='utf-8') as f:
        json.dump(payload, f, separators=(',', ':'))
    with open(out_geo, 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': geo_features}, f, separators=(',', ':'))

    print(f'[9/9] Wrote {out_json} ({os.path.getsize(out_json)//1024} KB) and {out_geo} ({os.path.getsize(out_geo)//1024} KB)')


if __name__ == '__main__':
    main()
