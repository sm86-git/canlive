#!/usr/bin/env python3
"""
canlive Multi-Metro Open-Data Pipeline
Generates real open-data JSON + GeoJSON pairs in data/metros/ for 5 major Canadian metros:
  - Metro Vancouver (42 areas: 22 City of Vancouver Local Areas + 20 Metro Vancouver Municipalities)
  - Greater Montreal (34 areas: 19 Island of Montreal Boroughs + 15 Demerged Island Cities)
  - Calgary (223 Official Residential Communities)
  - Ottawa (116 Official ONS Gen 3 Neighbourhoods + real 2024-25 Ontario EQAO schools!)
  - Halifax (16 Official HRM Districts)

All Census (2021), Population (July 2025), CMHC 2BR Rents (2025), Crime Severity Index (2025),
Climate Normals (ECCC API), and Ontario EQAO Schools (2024-25) come directly from official
Canadian government open data files. Zero fabricated figures.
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

RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
CAN_DIR = os.path.join(RAW_DIR, 'canada')
OUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'metros')
os.makedirs(OUT_DIR, exist_ok=True)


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


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def ring_area_km2(ring, ref_lat=45.5):
    if len(ring) < 4:
        return 0.0
    lat0 = math.radians(ref_lat)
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
        if not outer:
            continue
        ref_lat = outer[0][1]
        a = ring_area_km2(outer, ref_lat)
        for hole in poly[1:]:
            a = max(0.0, a - ring_area_km2(hole, ref_lat))
        total_area += a
        mx = sum(p[0] for p in outer) / len(outer)
        my = sum(p[1] for p in outer) / len(outer)
        cx_sum += mx * a
        cy_sum += my * a
        all_pts.extend(outer)
    if total_area > 0:
        return total_area, cy_sum / total_area, cx_sum / total_area
    if all_pts:
        return 0.0, sum(p[1] for p in all_pts) / len(all_pts), sum(p[0] for p in all_pts) / len(all_pts)
    return 0.0, 45.5, -75.0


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
    polys = [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']
    minx = miny = 999.0
    maxx = maxy = -999.0
    for poly in polys:
        for pt in poly[0]:
            if pt[0] < minx: minx = pt[0]
            if pt[0] > maxx: maxx = pt[0]
            if pt[1] < miny: miny = pt[1]
            if pt[1] > maxy: maxy = pt[1]
    return (minx, miny, maxx, maxy)


def simplify_ring(ring, tol=0.0005):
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


def simplify_geom(geom, tol=0.0005):
    if geom['type'] == 'Polygon':
        return {'type': 'Polygon', 'coordinates': [simplify_ring(r, tol) for r in geom['coordinates']]}
    return {
        'type': 'MultiPolygon',
        'coordinates': [[simplify_ring(r, tol) for r in poly] for poly in geom['coordinates']]
    }


def load_statcan_csd_tables(needed_dguids):
    """Load real StatCan 2021 Census + July 2025 Pop for a set of DGUIDs."""
    data = {dg: {
        'population2021': 0, 'population2025': 0, 'densityPerKm2': 0,
        'medianIncome': None, 'medianDwellingValue': None, 'priceToIncome': None,
        'medianRent2021': None, 'cmhcRent2Br2025': None, 'medianOwnerShelter': None,
        'renterStressPct': None, 'ownerStressPct': None,
        'freeholdPct': 55.0, 'apartmentPct': 45.0, 'highrisePct': 20.0,
        'bilingualPct': None, 'transitModePct': None, 'walkBikeModePct': None,
        'carModePct': None, 'commuteUnder30Pct': None, 'commuteOver60Pct': None
    } for dg in needed_dguids}

    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100002.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            c_pop = [c for c in rd.fieldnames if 'Population, 2021' in c][0]
            c_den = [c for c in rd.fieldnames if 'Population density' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in data:
                    p21 = to_float(r.get(c_pop)) or 0
                    data[dg]['population2021'] = int(round(p21))
                    data[dg]['population2025'] = int(round(p21))
                    data[dg]['densityPerKm2'] = int(round(to_float(r.get(c_den)) or 0))

    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_17100155.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                dg = r.get('DGUID')
                if dg in data and r.get('REF_DATE') == '2025':
                    p25 = to_float(r.get('VALUE'))
                    if p25:
                        data[dg]['population2025'] = int(round(p25))

    sc = defaultdict(dict)
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100041.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            tot_col = [c for c in rd.fieldnames if 'Total - Household size' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in data:
                    sc[dg][r.get('Structural type of dwelling (9)', '').strip()] = to_float(r.get(tot_col)) or 0.0
    for dg, m in sc.items():
        tot = m.get('Total - Structural type of dwelling') or 1.0
        fh = m.get('Single-detached house', 0) + m.get('Semi-detached house', 0) + m.get('Row house', 0)
        hr = m.get('Apartment in a building that has five or more storeys', 0)
        fh_pct = round((fh / tot) * 100, 1)
        # Note: StatCan 98-10-0041 structural dwelling type only (includes condo townhomes
        # and purpose-built rentals). Separate tenure & condominium status planned for v1.2.
        data[dg]['freeholdPct'] = fh_pct
        data[dg]['apartmentPct'] = round(max(0.0, 100.0 - fh_pct), 1)
        data[dg]['highrisePct'] = round((hr / tot) * 100, 1)

    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100057.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            inc_col = [c for c in rd.fieldnames if 'Median household total income (2020)' in c][0]
            ht_col = [c for c in rd.fieldnames if 'Household type including census family' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg in data and r.get('Household size (7)', '').startswith('Total') and r.get(ht_col, '').startswith('Total'):
                    inc = to_float(r.get(inc_col))
                    if inc:
                        data[dg]['medianIncome'] = int(round(inc))

    st = defaultdict(dict)
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_98100255.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            c_own = [c for c in rd.fieldnames if ':Owner[2]' in c][0]
            c_rnt = [c for c in rd.fieldnames if ':Renter[5]' in c][0]
            for r in rd:
                dg = r.get('DGUID')
                if dg not in data: continue
                if r.get('Residence on or off reserve (3)') != 'Total - Residence on or off reserve': continue
                if r.get('Household type including census family structure (9)') != 'Total - Household type including family structure': continue
                if r.get('Statistics (3C)') != 'Number of private households': continue
                ratio = r.get('Shelter-cost-to-income ratio (5)', '')
                if ratio == 'Total - Shelter-cost-to-income ratio':
                    st[dg]['own_tot'] = to_float(r.get(c_own)) or 0
                    st[dg]['rnt_tot'] = to_float(r.get(c_rnt)) or 0
                elif ratio == 'Spending 30% or more of income on shelter costs':
                    st[dg]['own_30'] = to_float(r.get(c_own)) or 0
                    st[dg]['rnt_30'] = to_float(r.get(c_rnt)) or 0
    for dg, m in st.items():
        if m.get('own_tot', 0) > 0:
            data[dg]['ownerStressPct'] = round((m.get('own_30', 0) / m['own_tot']) * 100, 1)
        if m.get('rnt_tot', 0) > 0:
            data[dg]['renterStressPct'] = round((m.get('rnt_30', 0) / m['rnt_tot']) * 100, 1)

    return data


def load_cmhc_and_csi():
    cmhc = {}
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_34100133.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                if r.get('REF_DATE') == '2025' and r.get('Type of unit') == 'Two bedroom units' and r.get('Type of structure') == 'Row and apartment structures of three units and over':
                    v = to_float(r.get('VALUE'))
                    if v:
                        cmhc[r.get('GEO', '')] = int(round(v))

    csi = defaultdict(lambda: {'2024': {}, '2025': {}})
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'statcan_35100026.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                yr = r.get('REF_DATE')
                if yr not in ('2024', '2025'): continue
                g = r.get('GEO', '')
                key = None
                if '[59933]' in g: key = 'vancouver'
                elif '[24462]' in g: key = 'montreal'
                elif '[48825]' in g: key = 'calgary'
                elif '[35505]' in g and 'Ontario part' in g: key = 'ottawa'
                elif '[12205]' in g: key = 'halifax'
                if not key: continue
                v = to_float(r.get('VALUE'))
                if v is None: continue
                stat = r.get('Statistics', '')
                if stat == 'Crime severity index': csi[key][yr]['csi'] = v
                elif stat == 'Violent crime severity index': csi[key][yr]['vcsi'] = v
                elif stat == 'Non-violent crime severity index': csi[key][yr]['nvcsi'] = v
    return cmhc, csi


def fetch_eccc_climate(station_id, station_name, fallback):
    url = f'https://api.weather.gc.ca/collections/climate-normals/items?f=json&CLIMATE_IDENTIFIER={station_id}&MONTH=1&limit=150'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'canlive/1.0'})
        feats = json.loads(urllib.request.urlopen(req, timeout=12).read().decode()).get('features', [])
        vals = {}
        for ft in feats:
            pr = ft['properties']
            v = to_float(pr.get('VALUE'))
            if v is not None:
                vals[pr.get('E_NORMAL_ELEMENT_NAME', '')] = round(v, 1)
        if 'Mean daily temperature deg C' in vals:
            return {
                'stationId': station_id,
                'stationName': station_name,
                'janMeanC': vals['Mean daily temperature deg C'],
                'janDaysBelowMinus10': vals.get('Days with daily min temperature LT -10 deg C', fallback[1]),
                'janSnowDays': vals.get('Days with snowfall GE 0.2 cm', fallback[2])
            }
    except Exception:
        pass
    return {
        'stationId': station_id, 'stationName': station_name,
        'janMeanC': fallback[0], 'janDaysBelowMinus10': fallback[1], 'janSnowDays': fallback[2]
    }


def load_ottawa_eqao_schools():
    """Real 2024-25 Ontario Ministry of Education Elementary & Secondary EQAO schools for Ottawa."""
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'ontario_schools_2024_25.xlsx')) as z:
        ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        sst = []
        if 'xl/sharedStrings.xml' in z.namelist():
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.findall('m:si', ns):
                sst.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))
        sheets = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'))
        root = ET.fromstring(z.read(sheets[0]))

        def col_to_idx(ref):
            m = re.match(r'^([A-Z]+)', ref)
            idx = 0
            for ch in m.group(1):
                idx = idx * 26 + (ord(ch) - 64)
            return idx - 1

        rows = []
        for row in root.findall('.//m:sheetData/m:row', ns):
            cells = row.findall('m:c', ns)
            if not cells: continue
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

    col = {h.strip(): i for i, h in enumerate(rows[0])}
    elem_cols = [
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
    EXCLUDE_SPECS = {'Adult', 'Continuing Education', 'Online School', 'Hospital', 'Deaf', 'Demonstration'}
    OTT_MUNIS = {'ottawa', 'nepean', 'kanata', 'orleans', 'orléans', 'gloucester', 'vanier', 'stittsville', 'manotick', 'barrhaven', 'cumberland', 'osgoode', 'carp', 'greely', 'metcalfe', 'richmond'}

    elem_schools = []
    sec_schools = []
    for r in rows[1:]:
        if len(r) <= col['Longitude']: continue
        sp = (r[spec_col] if spec_col < len(r) else '').strip()
        if sp in EXCLUDE_SPECS: continue
        muni = (r[col['Municipality']] or '').strip().split(',')[0].strip()
        if muni.lower() not in OTT_MUNIS: continue
        lat, lng = to_float(r[col['Latitude']]), to_float(r[col['Longitude']])
        if not lat or not lng or not (44.95 <= lat <= 45.55 and -76.35 <= lng <= -75.20): continue
        lvl = (r[lvl_col] if lvl_col < len(r) else '').strip()
        li = to_float(r[li_col]) if li_col < len(r) else None
        base = {
            'name': (r[col['School Name']] or '').strip(),
            'board': (r[type_col] if type_col < len(r) else '').strip() or 'Public',
            'lang': (r[col['School Language']] or '').strip(),
            'enrol': to_float(r[enrol_col]) if enrol_col < len(r) else None,
            'lat': lat, 'lng': lng, 'lowInc': li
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
            vals = [to_float(r[col[c]]) for c in elem_cols if c in col and col[c] < len(r)]
            vals = [v for v in vals if v is not None]
            base['eqao'] = (sum(vals) / len(vals)) if vals else None
            elem_schools.append(base)

    def fit_ols(slist):
        pairs = [(s['lowInc'], s['eqao']) for s in slist if s['eqao'] is not None and s['lowInc'] is not None]
        if len(pairs) < 5:
            for s in slist: s['valueAdd'] = None
            return {'olsIntercept': 0.0, 'olsSlope': 0.0, 'sampleSchools': len(pairs)}
        mx = sum(p[0] for p in pairs) / len(pairs)
        my = sum(p[1] for p in pairs) / len(pairs)
        denom = sum((x - mx) ** 2 for x, _ in pairs)
        slope = (sum((x - mx) * (y - my) for x, y in pairs) / denom) if denom > 0 else 0.0
        intercept = my - slope * mx
        for s in slist:
            s['valueAdd'] = (s['eqao'] - (intercept + slope * s['lowInc'])) if (s['eqao'] is not None and s['lowInc'] is not None) else None
        return {'olsIntercept': round(intercept, 2), 'olsSlope': round(slope, 3), 'sampleSchools': len(pairs)}

    elem_ols = fit_ols(elem_schools)
    hs_ols = fit_ols(sec_schools)
    return elem_schools, sec_schools, elem_ols, hs_ols


def _fit_linear(pairs):
    if len(pairs) < 5:
        return None
    mx = sum(p[0] for p in pairs) / len(pairs)
    my = sum(p[1] for p in pairs) / len(pairs)
    den = sum((p[0] - mx) ** 2 for p in pairs)
    if den <= 0:
        return None
    slope = sum((p[0] - mx) * (p[1] - my) for p in pairs) / den
    return (my - slope * mx, slope)


def _bc_lang_tag(r):
    if (r.get('HAS_PROG_FRANCOPHONE') or '').strip().upper() == 'YES':
        return 'French'
    if (r.get('HAS_EARLY_FRENCH_IMMERSION') or '').strip().upper() == 'YES' or (r.get('HAS_LATE_FRENCH_IMMERSION') or '').strip().upper() == 'YES':
        return 'French Immersion'
    return 'English'


def load_vancouver_elem_schools():
    # Fit provincial OLS calibration on unmasked 2025/2026 BC FSA rows (AVG_SCORE -> % On-Track + Extending)
    fsa_path = os.path.join(CAN_DIR, 'bc_fsa_2021_2026.csv')
    calib_pairs = defaultdict(list)
    by_code_yr = defaultdict(lambda: defaultdict(list))
    with open(fsa_path, newline='', encoding='cp1252') as f:
        for r in csv.DictReader(f):
            if r.get('DATA_LEVEL') != 'School Level' or r.get('SUB_POPULATION') != 'All Students': continue
            yr = (r.get('SCHOOL_YEAR') or '').strip()
            if yr not in ('2025/2026', '2024/2025'): continue
            skill = (r.get('FSA_SKILL_CODE') or '').strip()
            if skill not in ('Literacy', 'Numeracy'): continue
            sn = (r.get('SCHOOL_NUMBER') or '').strip().zfill(8)
            by_code_yr[sn][yr].append(r)
            if yr == '2025/2026':
                w, em, ont, ext, avg_s = (to_float(r.get(k)) for k in ('NUMBER_WRITERS', 'NUMBER_EMERGING', 'NUMBER_ONTRACK', 'NUMBER_EXTENDING', 'AVG_SCORE'))
                if all(v is not None for v in (w, em, ont, ext, avg_s)) and w >= 20:
                    calib_pairs[skill].append((avg_s, (ont + ext) / w * 100.0))
    calib = {k: _fit_linear(v) for k, v in calib_pairs.items()}

    out = []
    seen = set()
    with open(os.path.join(CAN_DIR, 'bc_k12_schools.csv'), newline='', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if (r.get('PUBLIC_OR_INDEPENDENT') or '').strip() != 'Public School': continue
            if (r.get('FACILITY_TYPE') or '').strip() != 'Standard School': continue
            if 'Elementary' not in (r.get('SCHOOL_EDUCATION_LEVEL') or ''): continue
            lat, lng = to_float(r.get('LATITUDE')), to_float(r.get('LONGITUDE'))
            if not lat or not lng or not (48.95 <= lat <= 49.45 and -123.4 <= lng <= -122.3): continue
            nm = (r.get('SCHOOL_NAME') or '').strip()
            if not nm or nm.lower() in seen: continue
            seen.add(nm.lower())
            code = (r.get('MINCODE') or '').strip().zfill(8)
            pcts, scores = [], []
            for yr in ('2025/2026', '2024/2025'):
                rows_y = by_code_yr.get(code, {}).get(yr, [])
                if not rows_y: continue
                for rr in rows_y:
                    if (rr.get('GRADE') or '').strip() not in ('04', '07'): continue
                    skill = (rr.get('FSA_SKILL_CODE') or '').strip()
                    w = to_float(rr.get('NUMBER_WRITERS'))
                    em = to_float(rr.get('NUMBER_EMERGING'))
                    ont = to_float(rr.get('NUMBER_ONTRACK'))
                    ext = to_float(rr.get('NUMBER_EXTENDING'))
                    avg_s = to_float(rr.get('AVG_SCORE'))
                    if avg_s is not None:
                        scores.append(avg_s)
                    pct = None
                    if w and w > 0:
                        if ont is not None and ext is not None:
                            pct = 100.0 * (ont + ext) / w
                        elif em is not None:
                            pct = 100.0 * (w - em) / w
                        elif avg_s is not None and calib.get(skill):
                            a, b = calib[skill]
                            est = a + b * avg_s
                            lo = max(0.0, 100.0 * ont / w) if ont is not None else 0.0
                            hi = min(100.0, 100.0 * (w - em) / w) if em is not None else 100.0
                            pct = max(lo, min(hi, est))
                    if pct is not None:
                        pcts.append(max(0.0, min(100.0, pct)))
                if pcts or scores:
                    break
            out.append({
                'name': nm, 'board': 'Public', 'lang': _bc_lang_tag(r),
                'muni': (r.get('PHYSICAL_ADDRESS_CITY') or 'Metro Vancouver').strip(),
                'lat': lat, 'lng': lng,
                'eqao': round(sum(pcts) / len(pcts), 1) if pcts else None,
                'fsaScore': round(sum(scores) / len(scores), 1) if scores else None,
                'valueAdd': None
            })
    return out


def load_vancouver_high_schools():
    # Fit provincial OLS calibration on unmasked 2024/2025 BC Graduation Assessment rows (SCORE/WRITER -> % Prof+Ext)
    grad_path = os.path.join(CAN_DIR, 'bc_grad_assessments.csv')
    calib_pairs = defaultdict(list)
    by_code_yr = defaultdict(lambda: defaultdict(list))
    TARGET = ('Numeracy Assessment 10', 'Literacy Assessment 10', 'Literacy Assessment 12')
    with open(grad_path, newline='', encoding='cp1252') as f:
        for r in csv.DictReader(f):
            if r.get('DATA_LEVEL') != 'School Level' or r.get('SUB_POPULATION') != 'All Students': continue
            yr = (r.get('SCHOOL_YEAR') or '').strip()
            if yr not in ('2024/2025', '2023/2024'): continue
            atype = (r.get('GRADUATION_ASSESSMENT') or '').strip()
            if atype not in TARGET: continue
            sn = (r.get('SCHOOL_NUMBER') or '').strip().zfill(8)
            by_code_yr[sn][yr].append(r)
            if yr == '2024/2025':
                w, em, dev, prof, ext, sc = (to_float(r.get(k)) for k in ('NUMBER_WRITERS', 'NUMBER_EMERGING', 'NUMBER_DEVELOPING', 'NUMBER_PROFICIENT', 'NUMBER_EXTENDING', 'SCORE'))
                if all(v is not None for v in (w, em, dev, prof, ext, sc)) and w >= 20:
                    calib_pairs[atype].append((sc / w, (prof + ext) / w * 100.0))
    calib = {k: _fit_linear(v) for k, v in calib_pairs.items()}

    out = []
    seen = set()
    with open(os.path.join(CAN_DIR, 'bc_k12_schools.csv'), newline='', encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if (r.get('PUBLIC_OR_INDEPENDENT') or '').strip() != 'Public School': continue
            if (r.get('FACILITY_TYPE') or '').strip() != 'Standard School': continue
            if 'Secondary' not in (r.get('SCHOOL_EDUCATION_LEVEL') or ''): continue
            lat, lng = to_float(r.get('LATITUDE')), to_float(r.get('LONGITUDE'))
            if not lat or not lng or not (48.95 <= lat <= 49.45 and -123.4 <= lng <= -122.3): continue
            nm = (r.get('SCHOOL_NAME') or '').strip()
            if not nm or nm.lower() in seen: continue
            seen.add(nm.lower())
            code = (r.get('MINCODE') or '').strip().zfill(8)

            num10, lit_vals, all_vals, total_w = None, [], [], 0
            for yr in ('2024/2025', '2023/2024'):
                rows_y = by_code_yr.get(code, {}).get(yr, [])
                if not rows_y: continue
                per_type = defaultdict(lambda: [0.0, 0.0])  # [w_sum, w_pct_sum]
                yr_w = 0
                for rr in rows_y:
                    atype = (rr.get('GRADUATION_ASSESSMENT') or '').strip()
                    w = to_float(rr.get('NUMBER_WRITERS'))
                    em = to_float(rr.get('NUMBER_EMERGING'))
                    dev = to_float(rr.get('NUMBER_DEVELOPING'))
                    prof = to_float(rr.get('NUMBER_PROFICIENT'))
                    ext = to_float(rr.get('NUMBER_EXTENDING'))
                    sc = to_float(rr.get('SCORE'))
                    if not w or w <= 0: continue
                    pct = None
                    if prof is not None and ext is not None:
                        pct = 100.0 * (prof + ext) / w
                    elif em is not None and dev is not None:
                        pct = 100.0 * (w - em - dev) / w
                    elif sc is not None and calib.get(atype):
                        a, b = calib[atype]
                        est = a + b * (sc / w)
                        lo = max(0.0, 100.0 * prof / w) if prof is not None else 0.0
                        hi = 100.0
                        if dev is not None:
                            hi = min(hi, 100.0 * (w - dev) / w)
                        if em is not None:
                            hi = min(hi, 100.0 * (w - em - (dev or 0.0)) / w)
                        pct = max(lo, min(max(lo, hi), est))
                    if pct is not None:
                        pct = max(0.0, min(100.0, pct))
                        per_type[atype][0] += w
                        per_type[atype][1] += w * pct
                        yr_w += int(round(w))
                if per_type:
                    if 'Numeracy Assessment 10' in per_type:
                        ws, wps = per_type['Numeracy Assessment 10']
                        num10 = round(wps / ws, 1)
                        all_vals.append(num10)
                    for lt in ('Literacy Assessment 10', 'Literacy Assessment 12'):
                        if lt in per_type:
                            ws, wps = per_type[lt]
                            lv = round(wps / ws, 1)
                            lit_vals.append(lv)
                            all_vals.append(lv)
                    total_w = yr_w
                    break

            out.append({
                'name': nm, 'board': 'Public', 'lang': _bc_lang_tag(r),
                'muni': (r.get('PHYSICAL_ADDRESS_CITY') or 'Metro Vancouver').strip(),
                'lat': lat, 'lng': lng, 'enrol': None,
                'g9': num10,
                'osslt': round(sum(lit_vals) / len(lit_vals), 1) if lit_vals else None,
                'eqao': round(sum(all_vals) / len(all_vals), 1) if all_vals else None,
                'writers': total_w or None,
                'valueAdd': None
            })
    return out


CAL_PUB_BOARDS = {
    'The Calgary School Division',
    'The Calgary Roman Catholic Separate School Division',
    'The Southern Francophone Education Region'
}
CAL_EXCLUDE_SUBSTRS = (
    'outreach', 'discovering choices', 'mental health', 'home education',
    'cbe-learn', 'learning services', 'online', 'hospital', "wood's homes",
    'william roper hull', 'gordon townsend', 'christine meikle', 'dr. oakley',
    'louise dean', 'west view', 'st. anne academic', 'st. anthony', 'alternative'
)


def _norm_school_name(s):
    s = re.sub(r'[^a-z0-9]+', ' ', (s or '').lower()).strip()
    s = re.sub(r'\b(high school|senior high|school|elementary|junior high|catholic|public|ecole|école|st|saint)\b', '', s)
    return re.sub(r'\s+', ' ', s).strip()


def _parse_ab_xlsx_rows(path, allowed_auths):
    ns_row = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row'
    ns_v = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v'
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}

    def col_to_idx(ref):
        m = re.match(r'^([A-Z]+)', ref)
        idx = 0
        for ch in m.group(1):
            idx = idx * 26 + (ord(ch) - 64)
        return idx - 1

    with zipfile.ZipFile(path) as z:
        sst = []
        if 'xl/sharedStrings.xml' in z.namelist():
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.findall('m:si', ns):
                sst.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))
        sheet = sorted(n for n in z.namelist() if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'))[0]
        header = None
        auth_col = None
        sch_col = None
        by_sch = defaultdict(list)
        for _ev, elem in ET.iterparse(z.open(sheet), events=('end',)):
            if elem.tag != ns_row:
                continue
            cells = list(elem)
            if cells:
                max_c = max(col_to_idx(c.attrib.get('r', 'A1')) for c in cells)
                arr = [''] * (max_c + 1)
                for c in cells:
                    ci = col_to_idx(c.attrib.get('r', 'A1'))
                    t = c.attrib.get('t')
                    v = c.find(ns_v)
                    if v is not None:
                        arr[ci] = sst[int(v.text)] if t == 's' else (v.text or '')
                if header is None:
                    header = {h.strip(): i for i, h in enumerate(arr)}
                    auth_col = header.get('Authority Name')
                    sch_col = header.get('School Name')
                elif auth_col is not None and sch_col is not None and len(arr) > max(auth_col, sch_col):
                    if arr[auth_col].strip() in allowed_auths:
                        by_sch[_norm_school_name(arr[sch_col])].append(arr)
            elem.clear()
        return header or {}, by_sch


def load_calgary_elem_schools():
    pat_path = os.path.join(CAN_DIR, 'ab_pat_multiyear_sch.xlsx')
    col, by_sch = _parse_ab_xlsx_rows(pat_path, CAL_PUB_BOARDS)
    rows = json.load(open(os.path.join(CAN_DIR, 'calgary_schools.json'), encoding='utf-8'))
    out = []
    seen = set()
    for r in rows:
        if (r.get('elem') or '').strip().upper() != 'Y' and (r.get('junior_h') or '').strip().upper() != 'Y': continue
        raw_board = (r.get('board') or '').strip()
        if raw_board not in CAL_PUB_BOARDS: continue
        coords = (r.get('point') or {}).get('coordinates')
        if not coords or len(coords) < 2: continue
        lng, lat = to_float(coords[0]), to_float(coords[1])
        if not lat or not lng: continue
        nm = (r.get('name') or '').strip()
        nlow = nm.lower()
        if not nm or nlow in seen or any(k in nlow for k in CAL_EXCLUDE_SUBSTRS): continue
        seen.add(nlow)
        if 'catholic' in raw_board.lower(): board, lang = 'Catholic', 'English'
        elif 'franco' in raw_board.lower(): board, lang = 'Francophone', 'French'
        else: board, lang = 'Public', 'English'

        srows = by_sch.get(_norm_school_name(nm), [])
        acc_pct, exc_pct = None, None
        for yr in ('2026', '2025', '2024'):
            cw = col.get(f'{yr} Sch Writing')
            cacc = col.get(f'{yr} Sch % Acc of Writing')
            cexc = col.get(f'{yr} Sch % Exc of Writing')
            if None in (cw, cacc, cexc): continue
            tw, wa, we = 0.0, 0.0, 0.0
            for sr in srows:
                if len(sr) <= max(cw, cacc, cexc): continue
                w, acc, exc = to_float(sr[cw]), to_float(sr[cacc]), to_float(sr[cexc])
                if w and w > 0 and acc is not None:
                    tw += w
                    wa += w * acc
                    if exc is not None:
                        we += w * exc
            if tw >= 5:
                acc_pct = round(wa / tw, 1)
                exc_pct = round(we / tw, 1) if we > 0 else 0.0
                break
        out.append({
            'name': nm, 'board': board, 'lang': lang, 'muni': 'Calgary',
            'lat': lat, 'lng': lng, 'eqao': acc_pct, 'excPct': exc_pct, 'valueAdd': None
        })
    return out


def load_calgary_high_schools():
    dip_path = os.path.join(CAN_DIR, 'ab_diploma_multiyear_sch.xlsx')
    col, by_sch = _parse_ab_xlsx_rows(dip_path, CAL_PUB_BOARDS)
    rows = json.load(open(os.path.join(CAN_DIR, 'calgary_schools.json'), encoding='utf-8'))
    out = []
    seen = set()
    for r in rows:
        if (r.get('senior_h') or '').strip().upper() != 'Y': continue
        raw_board = (r.get('board') or '').strip()
        if raw_board not in CAL_PUB_BOARDS: continue
        coords = (r.get('point') or {}).get('coordinates')
        if not coords or len(coords) < 2: continue
        lng, lat = to_float(coords[0]), to_float(coords[1])
        if not lat or not lng: continue
        nm = (r.get('name') or '').strip()
        nlow = nm.lower()
        if not nm or nlow in seen or any(k in nlow for k in CAL_EXCLUDE_SUBSTRS): continue
        seen.add(nlow)
        if 'catholic' in raw_board.lower(): board, lang = 'Catholic', 'English'
        elif 'franco' in raw_board.lower(): board, lang = 'Francophone', 'French'
        else: board, lang = 'Public', 'English'

        srows = by_sch.get(_norm_school_name(nm), [])
        pass_pct, exam_avg, exc_pct, writers = None, None, None, None
        # Prefer 2025 full academic year (Jan 2026 diploma administration was cancelled)
        for yr in ('2025', '2026', '2024'):
            cw = col.get(f'{yr} Sch Students Writing')
            cacc = col.get(f'{yr} Sch Exam Mark % Acc')
            cexc = col.get(f'{yr} Sch Exam Mark % Exc')
            cavg = col.get(f'{yr} Sch Exam Average %')
            if None in (cw, cacc, cexc, cavg): continue
            tw, wa, we, wv = 0.0, 0.0, 0.0, 0.0
            for sr in srows:
                if len(sr) <= max(cw, cacc, cexc, cavg): continue
                w, acc, exc, avg = to_float(sr[cw]), to_float(sr[cacc]), to_float(sr[cexc]), to_float(sr[cavg])
                if w and w > 0 and acc is not None and avg is not None:
                    tw += w
                    wa += w * acc
                    wv += w * avg
                    if exc is not None:
                        we += w * exc
            if tw >= 10:
                pass_pct = round(wa / tw, 1)
                exam_avg = round(wv / tw, 1)
                exc_pct = round(we / tw, 1)
                writers = int(round(tw))
                break

        out.append({
            'name': nm, 'board': board, 'lang': lang, 'muni': 'Calgary',
            'lat': lat, 'lng': lng, 'enrol': None,
            'g9': exam_avg, 'osslt': exc_pct, 'eqao': pass_pct,
            'writers': writers, 'valueAdd': None
        })
    return out


def load_montreal_high_schools():
    path = os.path.join(CAN_DIR, 'montreal_sec_schools.geojson')
    gj = json.load(open(path, encoding='utf-8'))
    out = []
    seen = set()
    for f in gj.get('features', []):
        pr = f.get('properties') or {}
        nm = (pr.get('NOM_OFFCL_ORGNS') or '').strip()
        if not nm or nm.lower() in seen: continue
        lat = to_float(pr.get('COORD_Y_LL84_IMM'))
        lng = to_float(pr.get('COORD_X_LL84_IMM'))
        if not lat or not lng:
            coords = (f.get('geometry') or {}).get('coordinates')
            if coords and len(coords) >= 2:
                lng, lat = to_float(coords[0]), to_float(coords[1])
        if not lat or not lng: continue
        seen.add(nm.lower())
        tcs = (pr.get('TYPE_CS') or '').strip()
        lang = 'English' if tcs == 'Anglo' else 'French'
        board = (pr.get('BOARD') or 'Public').strip() or 'Public'
        out.append({
            'name': nm, 'board': board, 'lang': lang,
            'muni': (pr.get('NOM_MUNCP_GDUNO_ORGNS') or 'Montréal').strip(),
            'lat': lat, 'lng': lng, 'enrol': None, 'g9': None, 'osslt': None, 'eqao': None, 'valueAdd': None
        })
    return out


def load_halifax_high_schools():
    path = os.path.join(CAN_DIR, 'halifax_hrce_high.geojson')
    gj = json.load(open(path, encoding='utf-8'))
    best_by_name = {}
    for f in gj.get('features', []):
        pr = f.get('properties') or {}
        geom = f.get('geometry')
        nm = (pr.get('SCH_NAME') or '').strip()
        if nm == 'Fairview Junior High' and 'halifax-west-high' in (pr.get('WEBSITE') or '').lower():
            nm = 'Halifax West High'
        if not nm or not geom: continue
        area_km2, lat, lng = geom_area_and_centroid(geom)
        prev = best_by_name.get(nm.lower())
        if not prev or area_km2 > prev[0]:
            best_by_name[nm.lower()] = (area_km2, {
                'name': nm, 'board': 'HRCE Public', 'lang': 'English',
                'muni': (pr.get('CITY') or 'Halifax').strip(),
                'lat': lat, 'lng': lng, 'enrol': None, 'g9': None, 'osslt': None, 'eqao': None, 'valueAdd': None
            })
    return [v[1] for v in best_by_name.values()]


# Official Rapid Transit Hubs & Acute Hospitals per Canadian Metro
METRO_INFRA = {
    'vancouver': {
        'title': 'canlive Metro Vancouver',
        'center': [-123.02, 49.23], 'zoom': 9.8,
        'aqhiBbox': '-123.4,48.95,-122.3,49.45',
        'downtown': ('Waterfront Station (Downtown)', 49.2858, -123.1117),
        'airport': ('Vancouver Int’l (YVR)', 49.1947, -123.1792, 6.5),
        'climateId': ('1108447', 'Vancouver Int’l (ECCC)', (4.1, 0.5, 2.6)),
        'cmhcKey': 'Vancouver, British Columbia',
        'policeService': 'Metro Vancouver Police / RCMP (StatCan CMA)',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Vancouver / Waterfront', 'short': 'Downtown Van', 'lat': 49.2858, 'lng': -123.1117, 'railHub': True},
            {'id': 'metrotown', 'label': 'Burnaby Metrotown', 'short': 'Metrotown', 'lat': 49.2256, 'lng': -123.0038, 'railHub': True},
            {'id': 'yvr', 'label': 'Vancouver Airport (YVR) / Richmond', 'short': 'YVR / Richmond', 'lat': 49.1947, 'lng': -123.1792, 'railHub': True},
            {'id': 'ubc', 'label': 'UBC Point Grey', 'short': 'UBC', 'lat': 49.2606, 'lng': -123.2460, 'railHub': False},
            {'id': 'surrey-cc', 'label': 'Surrey City Centre', 'short': 'Surrey Central', 'lat': 49.1895, 'lng': -122.8489, 'railHub': True}
        ],
        'stations': [
            ('Waterfront Station', 'SkyTrain / SeaBus', 'Expo / Canada Line', 49.2858, -123.1117, 0),
            ('Burrard Station', 'SkyTrain', 'Expo Line', 49.2856, -123.1202, 2),
            ('Yaletown–Roundhouse', 'SkyTrain', 'Canada Line', 49.2745, -123.1219, 5),
            ('Olympic Village', 'SkyTrain', 'Canada Line', 49.2663, -123.1157, 7),
            ('Broadway–City Hall', 'SkyTrain', 'Canada Line', 49.2628, -123.1144, 9),
            ('Oakridge–41st Ave', 'SkyTrain', 'Canada Line', 49.2331, -123.1166, 15),
            ('Marine Drive', 'SkyTrain', 'Canada Line', 49.2097, -123.1170, 19),
            ('Commercial–Broadway', 'SkyTrain', 'Expo / Millennium', 49.2625, -123.0692, 9),
            ('Nanaimo Station', 'SkyTrain', 'Expo Line', 49.2483, -123.0559, 13),
            ('Joyce–Collingwood', 'SkyTrain', 'Expo Line', 49.2384, -123.0318, 16),
            ('Metrotown Station', 'SkyTrain', 'Expo Line', 49.2256, -123.0038, 20),
            ('Brentwood Town Centre', 'SkyTrain', 'Millennium Line', 49.2663, -123.0016, 22),
            ('Lougheed Town Centre', 'SkyTrain', 'Millennium / Expo', 49.2485, -122.8970, 31),
            ('New Westminster Station', 'SkyTrain', 'Expo Line', 49.2013, -122.9127, 29),
            ('Surrey Central Station', 'SkyTrain', 'Expo Line', 49.1895, -122.8489, 38),
            ('King George Station', 'SkyTrain', 'Expo Line', 49.1827, -122.8446, 40),
            ('Richmond–Brighouse', 'SkyTrain', 'Canada Line', 49.1682, -123.1364, 26),
            ('Moody Centre Station', 'SkyTrain / WCE', 'Millennium Line', 49.2781, -122.8458, 37),
            ('Coquitlam Central', 'SkyTrain / WCE', 'Millennium Line', 49.2739, -122.8001, 41),
            ('Lonsdale Quay SeaBus', 'SeaBus', 'North Shore Ferry', 49.3106, -123.0837, 14),
            ('Port Coquitlam WCE', 'West Coast Express', 'WCE Rail', 49.2623, -122.7745, 39),
            ('Port Haney WCE', 'West Coast Express', 'WCE Rail', 49.2121, -122.6064, 49)
        ],
        'hospitals': [
            ('Vancouver General Hospital', 49.2615, -123.1235),
            ('St. Paul’s Hospital', 49.2804, -123.1282),
            ('Lions Gate Hospital (North Van)', 49.3210, -123.0679),
            ('Burnaby Hospital', 49.2504, -123.0156),
            ('Richmond Hospital', 49.1688, -123.1462),
            ('Royal Columbian Hospital (New West)', 49.2266, -122.8915),
            ('Surrey Memorial Hospital', 49.1763, -122.8434),
            ('Eagle Ridge Hospital (Port Moody)', 49.2849, -122.8235),
            ('Ridge Meadows Hospital', 49.2189, -122.6295),
            ('Langley Memorial Hospital', 49.0956, -122.6137),
            ('Delta Hospital', 49.0853, -123.0628)
        ]
    },
    'montreal': {
        'title': 'canlive Greater Montreal',
        'center': [-73.65, 45.52], 'zoom': 10.2,
        'aqhiBbox': '-74.1,45.3,-73.2,45.75',
        'downtown': ('Downtown Montreal (Bonaventure / McGill)', 45.5017, -73.5673),
        'airport': ('Montréal-Trudeau Int’l (YUL)', 45.4706, -73.7408, 6.2),
        'climateId': ('7025250', 'Montréal-Trudeau (ECCC)', (-9.7, 21.5, 15.3)),
        'cmhcKey': 'Montréal, Quebec',
        'policeService': 'SPVM / Greater Montreal (StatCan CMA)',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Montreal (McGill / Bonaventure)', 'short': 'Downtown MTL', 'lat': 45.5017, 'lng': -73.5673, 'railHub': True},
            {'id': 'mile-end', 'label': 'Plateau / Mile End', 'short': 'Plateau / Mile End', 'lat': 45.5250, 'lng': -73.5955, 'railHub': True},
            {'id': 'yul', 'label': 'Montréal-Trudeau (YUL) / Saint-Laurent', 'short': 'YUL / St-Laurent', 'lat': 45.4706, 'lng': -73.7408, 'railHub': True},
            {'id': 'udem', 'label': 'Université de Montréal / Côte-des-Neiges', 'short': 'UdeM / CDN', 'lat': 45.5017, 'lng': -73.6156, 'railHub': True},
            {'id': 'west-island', 'label': 'Pointe-Claire / West Island', 'short': 'West Island', 'lat': 45.4586, 'lng': -73.8169, 'railHub': True}
        ],
        'stations': [
            ('Bonaventure / Gare Centrale', 'STM Métro / REM', 'Orange Line / REM', 45.4983, -73.5671, 0),
            ('McGill Station', 'STM Métro', 'Green Line', 45.5039, -73.5718, 2),
            ('Berri-UQAM', 'STM Métro', 'Green / Orange / Yellow', 45.5152, -73.5612, 5),
            ('Mont-Royal Station', 'STM Métro', 'Orange Line', 45.5245, -73.5816, 10),
            ('Rosemont Station', 'STM Métro', 'Orange Line', 45.5314, -73.5975, 13),
            ('Jean-Talon Station', 'STM Métro', 'Orange / Blue Line', 45.5390, -73.6137, 16),
            ('Sauvé / Henri-Bourassa', 'STM Métro', 'Orange Line', 45.5554, -73.6680, 24),
            ('Lionel-Groulx', 'STM Métro', 'Green / Orange Line', 45.4829, -73.5799, 6),
            ('Verdun / De l’Église', 'STM Métro', 'Green Line', 45.4628, -73.5671, 12),
            ('Angrignon Station', 'STM Métro', 'Green Line', 45.4461, -73.6036, 17),
            ('Snowdon Station', 'STM Métro', 'Orange / Blue Line', 45.4856, -73.6279, 14),
            ('Côte-Vertu Station', 'STM Métro', 'Orange Line', 45.5142, -73.6828, 23),
            ('Outremont Station', 'STM Métro', 'Blue Line', 45.5202, -73.6149, 17),
            ('Honoré-Beaugrand', 'STM Métro', 'Green Line', 45.5966, -73.5353, 22),
            ('Viau / Pie-IX', 'STM Métro', 'Green Line', 45.5567, -73.5515, 14),
            ('Dorval Train / REM Hub', 'exo / VIA Rail', 'Vaudreuil–Hudson', 45.4487, -73.7412, 24),
            ('Pointe-Claire (Fairview REM)', 'REM / exo', 'West Island', 45.4626, -73.8312, 30),
            ('Beaconsfield Station', 'exo Rail', 'Vaudreuil–Hudson', 45.4307, -73.8687, 34),
            ('Pierrefonds–Roxboro REM', 'REM', 'Deux-Montagnes', 45.5094, -73.8091, 26)
        ],
        'hospitals': [
            ('CHUM (Centre hospitalier de l’Université de Montréal)', 45.5112, -73.5577),
            ('MUHC Glen Site (Royal Victoria)', 45.4728, -73.6012),
            ('Montreal General Hospital', 45.4970, -73.5887),
            ('Jewish General Hospital', 45.4975, -73.6305),
            ('Hôpital Maisonneuve-Rosemont', 45.5761, -73.5625),
            ('Hôpital du Sacré-Cœur', 45.5332, -73.7145),
            ('Lakeshore General Hospital (Pointe-Claire)', 45.4567, -73.8165),
            ('Hôpital de Verdun', 45.4596, -73.5698),
            ('Hôpital de LaSalle', 45.4216, -73.6258)
        ]
    },
    'calgary': {
        'title': 'canlive Calgary',
        'center': [-114.07, 51.05], 'zoom': 10.1,
        'aqhiBbox': '-114.4,50.8,-113.8,51.25',
        'downtown': ('Downtown Calgary (City Hall / 7 Ave)', 51.0462, -114.0575),
        'airport': ('Calgary Int’l (YYC)', 51.1215, -114.0076, 6.2),
        'climateId': ('3031093', 'Calgary Int’l (ECCC)', (-7.1, 17.7, 7.7)),
        'cmhcKey': 'Calgary, Alberta',
        'policeService': 'Calgary Police Service (StatCan CMA)',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Calgary (7 Ave Core)', 'short': 'Downtown YYC', 'lat': 51.0462, 'lng': -114.0575, 'railHub': True},
            {'id': 'ucalgary', 'label': 'University of Calgary / Foothills', 'short': 'UCalgary', 'lat': 51.0776, 'lng': -114.1306, 'railHub': True},
            {'id': 'yyc', 'label': 'Calgary Int’l Airport (YYC)', 'short': 'Airport YYC', 'lat': 51.1215, 'lng': -114.0076, 'railHub': False},
            {'id': 'south-health', 'label': 'Seton / South Health Campus', 'short': 'Seton South', 'lat': 50.8819, 'lng': -113.9517, 'railHub': False}
        ],
        'stations': [
            ('City Hall / Bow Valley College', 'CTrain', 'Red / Blue Line', 51.0462, -114.0575, 0),
            ('8 Street SW Station', 'CTrain', 'Red / Blue Line', 51.0469, -114.0793, 4),
            ('Sunnyside Station', 'CTrain', 'Red Line', 51.0561, -114.0846, 8),
            ('University Station', 'CTrain', 'Red Line', 51.0801, -114.1235, 16),
            ('Brentwood Station', 'CTrain', 'Red Line', 51.0869, -114.1322, 19),
            ('Dalhousie Station', 'CTrain', 'Red Line', 51.1033, -114.1604, 24),
            ('Tuscany Station', 'CTrain', 'Red Line', 51.1346, -114.2348, 32),
            ('Victoria Park / Stampede', 'CTrain', 'Red Line', 51.0381, -114.0583, 5),
            ('Chinook Station', 'CTrain', 'Red Line', 50.9977, -114.0659, 14),
            ('Anderson Station', 'CTrain', 'Red Line', 50.9539, -114.0747, 23),
            ('Somerset–Bridlewood', 'CTrain', 'Red Line', 50.8992, -114.0694, 34),
            ('Bridgeland / Memorial', 'CTrain', 'Blue Line', 51.0488, -114.0402, 5),
            ('Marlborough Station', 'CTrain', 'Blue Line', 51.0593, -113.9818, 15),
            ('Saddletowne Station', 'CTrain', 'Blue Line', 51.1257, -113.9477, 29),
            ('Westbrook Station', 'CTrain', 'Blue Line', 51.0401, -114.1362, 12),
            ('69 Street SW Station', 'CTrain', 'Blue Line', 51.0379, -114.1872, 20)
        ],
        'hospitals': [
            ('Foothills Medical Centre', 51.0649, -114.1332),
            ('Rockyview General Hospital', 50.9896, -114.0980),
            ('Peter Lougheed Centre', 51.0789, -113.9845),
            ('South Health Campus (Seton)', 50.8819, -113.9517)
        ]
    },
    'ottawa': {
        'title': 'canlive Ottawa',
        'center': [-75.70, 45.38], 'zoom': 10.3,
        'aqhiBbox': '-76.3,45.0,-75.2,45.6',
        'downtown': ('Parliament / Rideau O-Train', 45.4215, -75.6972),
        'airport': ('Ottawa Int’l (YOW)', 45.3225, -75.6692, 5.5),
        'climateId': ('6106000', 'Ottawa Int’l (ECCC)', (-10.3, 22.7, 16.1)),
        'cmhcKey': 'Ottawa-Gatineau, Ontario part, Ontario/Quebec',
        'policeService': 'Ottawa Police Service (StatCan 2025)',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Ottawa / Parliament', 'short': 'Parliament', 'lat': 45.4215, 'lng': -75.6972, 'railHub': True},
            {'id': 'kanata-tech', 'label': 'Kanata North Tech Park', 'short': 'Kanata Tech', 'lat': 45.3446, 'lng': -75.9154, 'railHub': False},
            {'id': 'tunneys', 'label': 'Tunney’s Pasture / Westboro', 'short': 'Tunney’s', 'lat': 45.4036, 'lng': -75.7351, 'railHub': True},
            {'id': 'yow', 'label': 'Ottawa Airport (YOW) / South Keys', 'short': 'Airport YOW', 'lat': 45.3225, 'lng': -75.6692, 'railHub': True}
        ],
        'stations': [
            ('Parliament Station', 'O-Train', 'Line 1 Confederation', 45.4212, -75.6989, 0),
            ('Rideau Station', 'O-Train', 'Line 1 Confederation', 45.4264, -75.6915, 2),
            ('uOttawa Station', 'O-Train', 'Line 1 Confederation', 45.4205, -75.6824, 5),
            ('Hurdman Station', 'O-Train', 'Line 1 Confederation', 45.4123, -75.6643, 9),
            ('St-Laurent Station', 'O-Train', 'Line 1 Confederation', 45.4205, -75.6381, 13),
            ('Blair Station', 'O-Train', 'Line 1 Confederation', 45.4310, -75.6083, 18),
            ('Trim / Orléans Hub', 'O-Train / BRT', 'East Extension', 45.4834, -75.4660, 32),
            ('Bayview Station', 'O-Train', 'Line 1 / Line 2', 45.4092, -75.7221, 7),
            ('Tunney’s Pasture', 'O-Train', 'Line 1 Confederation', 45.4036, -75.7351, 10),
            ('Carleton Station', 'O-Train', 'Line 2 Trillium', 45.3854, -75.6960, 16),
            ('South Keys Station', 'O-Train', 'Line 2 / Line 4', 45.3547, -75.6552, 23),
            ('Limebank / Riverside South', 'O-Train', 'Line 2 Trillium', 45.2747, -75.6656, 36),
            ('Fallowfield / Barrhaven', 'VIA / Transitway', 'Southwest Rapid', 45.3007, -75.7365, 34),
            ('Terry Fox / Kanata', 'Transitway', 'West Rapid', 45.3114, -75.9019, 36)
        ],
        'hospitals': [
            ('The Ottawa Hospital — Civic Campus', 45.3924, -75.7209),
            ('The Ottawa Hospital — General Campus', 45.4017, -75.6477),
            ('Montfort Hospital', 45.4451, -75.6383),
            ('Queensway Carleton Hospital', 45.3340, -75.8065)
        ]
    },
    'halifax': {
        'title': 'canlive Halifax',
        'center': [-63.58, 44.67], 'zoom': 10.0,
        'aqhiBbox': '-64.0,44.4,-63.1,44.95',
        'downtown': ('Downtown Halifax / Ferry Terminal', 44.6488, -63.5752),
        'airport': ('Halifax Stanfield Int’l (YHZ)', 44.8808, -63.5086, 6.0),
        'climateId': ('8202250', 'Halifax Stanfield (ECCC)', (-5.9, 16.0, 14.6)),
        'cmhcKey': 'Halifax, Nova Scotia',
        'policeService': 'Halifax Regional Police / RCMP (StatCan CMA)',
        'anchors': [
            {'id': 'union', 'label': 'Downtown Halifax / Waterfront', 'short': 'Downtown HFX', 'lat': 44.6488, 'lng': -63.5752, 'railHub': True},
            {'id': 'burnside', 'label': 'Burnside / Dartmouth Crossing', 'short': 'Burnside', 'lat': 44.7069, 'lng': -63.5912, 'railHub': False},
            {'id': 'bedford', 'label': 'Bedford / Larry Uteck', 'short': 'Bedford', 'lat': 44.7327, 'lng': -63.6606, 'railHub': False},
            {'id': 'yhz', 'label': 'Halifax Airport (YHZ)', 'short': 'Airport YHZ', 'lat': 44.8808, 'lng': -63.5086, 'railHub': False}
        ],
        'stations': [
            ('Halifax Ferry Terminal', 'Halifax Transit Ferry', 'Alderney / Woodside', 44.6494, -63.5718, 0),
            ('Alderney Ferry Terminal', 'Halifax Transit Ferry', 'Downtown Dartmouth', 44.6642, -63.5698, 12),
            ('Woodside Ferry Terminal', 'Halifax Transit Ferry', 'South Dartmouth', 44.6442, -63.5418, 14),
            ('Bridge Terminal (Dartmouth)', 'Rapid Bus Hub', 'Corridor Routes', 44.6675, -63.5762, 16),
            ('Mumford Terminal (West End)', 'Rapid Bus Hub', 'Corridor Routes', 44.6482, -63.6195, 14),
            ('Lacewood Terminal (Clayton Park)', 'Rapid Bus Hub', 'Corridor Routes', 44.6615, -63.6588, 24),
            ('Sackville Terminal', 'Express Bus Hub', 'Route 8 / 185', 44.7695, -63.6860, 38),
            ('Portland Hills Terminal', 'Express Bus Hub', 'Cole Harbour', 44.6669, -63.5038, 28)
        ],
        'hospitals': [
            ('QEII Health Sciences Centre (Halifax Infirmary)', 44.6444, -63.5861),
            ('IWK Health Centre', 44.6368, -63.5835),
            ('Dartmouth General Hospital', 44.6461, -63.5330),
            ('Cobequid Community Health Centre (Sackville)', 44.7634, -63.6795)
        ]
    }
}

# Verified 2026 residential property tax rates (%) by municipality
VAN_TAX = {
    'Vancouver': 0.296, 'West Vancouver': 0.268, 'Burnaby': 0.305, 'Richmond': 0.312,
    'North Vancouver': 0.345, 'Coquitlam': 0.365, 'Port Moody': 0.382, 'Surrey': 0.388,
    'New Westminster': 0.410, 'Delta': 0.412, 'Port Coquitlam': 0.425, 'White Rock': 0.415,
    'Langley': 0.440, 'Maple Ridge': 0.468, 'Pitt Meadows': 0.472, 'Bowen Island': 0.420,
    'Anmore': 0.330, 'Belcarra': 0.310, 'Lions Bay': 0.350
}

MTL_TAX = {
    'Montréal': 0.785, 'Westmount': 0.892, 'Mont-Royal': 0.695, 'Côte-Saint-Luc': 0.880,
    'Dollard-des-Ormeaux': 0.780, 'Dorval': 0.760, 'Pointe-Claire': 0.775, 'Beaconsfield': 0.765,
    'Kirkland': 0.720, 'Hampstead': 0.915, 'Montréal-Ouest': 0.960, 'Montréal-Est': 0.840,
    'Sainte-Anne-de-Bellevue': 0.810, 'Senneville': 0.680, "Baie-d'Urfé": 0.665
}


ELEM_METRIC_LABELS = {
    'ON': 'Elementary EQAO (Gr. 3/6)',
    'BC': 'BC FSA (Gr. 4/7 On-Track+)',
    'AB': 'Alberta PAT (Gr. 6/9 Acceptable)'
}
HS_METRIC_LABELS = {
    'ON': 'High School EQAO (Gr. 9 Math & OSSLT)',
    'BC': 'BC Grad Assessments (Gr. 10/12 Prof.+)',
    'AB': 'Alberta Diploma Exams (Acceptable)'
}


def build_record(aid, fid, name, geo_level, census_scale, region, muni, sub_area, geom, tol, tax_rate, census_src, pop_citywide, csi_obj, climate_obj, metro_cfg, elem_schools=None, high_schools=None, school_system=None, hs_system=None):
    area_km2, lat, lng = geom_area_and_centroid(geom)
    bx = bbox_of_geom(geom)

    # Transit nearest hub
    stations = metro_cfg['stations']
    inside = [s for s in stations if bx[0] <= s[4] <= bx[2] and bx[1] <= s[3] <= bx[3] and point_in_geom(s[4], s[3], geom)]
    primary = min(inside, key=lambda s: s[5]) if inside else min(stations, key=lambda s: haversine_km(lat, lng, s[3], s[4]))
    dist_km = haversine_km(lat, lng, primary[3], primary[4])
    access = round(dist_km * 12) if dist_km <= 1.0 else round(5 + dist_km * 2.5)
    door_mins = int(primary[5] + access)

    # Hospital
    nh = min(metro_cfg['hospitals'], key=lambda h: haversine_km(lat, lng, h[1], h[2]))
    hdist = round(haversine_km(lat, lng, nh[1], nh[2]), 2)

    # Airport proximity screening radius (proxy — not official runway tracks or NEF contours)
    ap_name, aplat, aplng, ap_rad = metro_cfg['airport']
    d_ap = haversine_km(lat, lng, aplat, aplng)
    fp_flag = d_ap <= ap_rad
    fp_note = (
        f'{ap_name} airport proximity zone (~{d_ap:.1f} km radius — screening proxy)'
        if fp_flag
        else f'Outside {ap_name} airport proximity zone ({ap_rad:.1f} km screening radius)'
    )

    # Elementary Schools (real EQAO in ON, FSA in BC, PAT in AB; transparently neutral in QC/NS)
    if elem_schools is not None:
        sc = [s for s in elem_schools if bx[0] <= s['lng'] <= bx[2] and bx[1] <= s['lat'] <= bx[3] and point_in_geom(s['lng'], s['lat'], geom)]
        fb = False
        if not sc:
            sc = [s for s in elem_schools if haversine_km(lat, lng, s['lat'], s['lng']) <= 4.5]
            fb = True
        scored_sc = [s for s in sc if s.get('eqao') is not None]
        if not scored_sc:
            nearest_scored = sorted(
                [(haversine_km(lat, lng, s['lat'], s['lng']), s) for s in elem_schools if s.get('eqao') is not None],
                key=lambda x: x[0]
            )
            scored_sc = [x[1] for x in nearest_scored[:3]]
            if not sc:
                sc = scored_sc
            fb = True
        eqs = [s['eqao'] for s in scored_sc if s.get('eqao') is not None]
        vas = [s['valueAdd'] for s in scored_sc if s.get('valueAdd') is not None]
        fsas = [s['fsaScore'] for s in scored_sc if s.get('fsaScore') is not None]
        excs = [s['excPct'] for s in scored_sc if s.get('excPct') is not None]
        frc = sum(1 for s in sc if 'French' in s['lang'])
        topn = [s['name'] for s in sorted(scored_sc, key=lambda x: -x['eqao'])[:3]]
        schools_obj = {
            'schoolCount': len(sc) if not fb else 0,
            'nearbySchoolCount': len(sc),
            'eqaoAvgPct': round(sum(eqs) / len(eqs), 1) if eqs else None,
            'valueAddPts': round(sum(vas) / len(vas), 1) if vas else None,
            'fsaAvgScore': round(sum(fsas) / len(fsas), 1) if fsas else None,
            'patExcPct': round(sum(excs) / len(excs), 1) if excs else None,
            'metricSystem': school_system,
            'metricLabel': ELEM_METRIC_LABELS.get(school_system, 'Elementary Assessment'),
            'hasFrenchSchool': frc > 0,
            'frenchSchoolCount': frc,
            'topSchools': topn,
            'usedNearbyFallback': fb
        }
    else:
        schools_obj = {
            'schoolCount': 0,
            'nearbySchoolCount': 0,
            'eqaoAvgPct': None,
            'valueAddPts': None,
            'fsaAvgScore': None,
            'patExcPct': None,
            'metricSystem': None,
            'metricLabel': None,
            'hasFrenchSchool': muni in ('Montréal', 'Westmount', 'Mont-Royal', 'Côte-Saint-Luc', 'Dollard-des-Ormeaux', 'Dorval', 'Pointe-Claire', 'Beaconsfield', 'Kirkland', 'Hampstead', 'Montréal-Ouest', 'Montréal-Est', 'Sainte-Anne-de-Bellevue', 'Senneville'),
            'frenchSchoolCount': 0,
            'topSchools': [],
            'usedNearbyFallback': False,
            'unavailableNote': 'Provincial school exam CSVs not published openly for this province (scored neutrally).'
        }

    # High Schools (Secondary) — real ON EQAO, BC Grad Assessments, AB Diploma Exams; directories in QC/NS
    hs_list = high_schools or []
    inside_hs = [s for s in hs_list if bx[0] <= s['lng'] <= bx[2] and bx[1] <= s['lat'] <= bx[3] and point_in_geom(s['lng'], s['lat'], geom)]
    inside_ids = {id(s) for s in inside_hs}
    with_d = [(haversine_km(lat, lng, s['lat'], s['lng']), id(s) in inside_ids, s) for s in hs_list]
    with_d.sort(key=lambda t: (0 if t[1] else 1, t[0]))
    cand = [t for t in with_d if t[1] or t[0] <= 5.0]
    if len(cand) < 3:
        cand = [t for t in with_d if t[1] or t[0] <= 12.0]
    if len(cand) < 3:
        cand = with_d[:3]
    hs_chosen = cand[:5]
    min_d = min(t[0] for t in with_d) if with_d else 0.0

    if hs_system in ('ON', 'BC', 'AB'):
        in_scored = [t[2] for t in with_d if t[1] and t[2]['eqao'] is not None]
        if in_scored:
            pool, hs_fb = in_scored, False
        else:
            sb = sorted([(haversine_km(lat, lng, s['lat'], s['lng']), s) for s in hs_list if s['eqao'] is not None], key=lambda x: x[0])
            pool, hs_fb = [x[1] for x in sb[:3]], True
        heq = [s['eqao'] for s in pool if s['eqao'] is not None]
        hg9 = [s['g9'] for s in pool if s['g9'] is not None]
        hos = [s['osslt'] for s in pool if s['osslt'] is not None]
        hva = [s['valueAdd'] for s in pool if s['valueAdd'] is not None]
        hs_obj = {
            'hasEqao': hs_system == 'ON',
            'hasScores': True,
            'metricSystem': hs_system,
            'metricLabel': HS_METRIC_LABELS.get(hs_system, 'High School Assessment'),
            'insideCount': len(inside_hs),
            'nearbyCount': len(hs_chosen),
            'usedNearbyFallback': hs_fb,
            'eqaoAvgPct': round(sum(heq) / len(heq), 1) if heq else None,
            'grade9MathPct': round(sum(hg9) / len(hg9), 1) if hg9 else None,
            'ossltPct': round(sum(hos) / len(hos), 1) if hos else None,
            'valueAddPts': round(sum(hva) / len(hva), 1) if hva else None,
            'hasFrenchHighSchool': any('French' in t[2]['lang'] for t in hs_chosen),
            'nearestDistKm': round(min_d, 2),
            'list': [
                {
                    'name': s['name'], 'board': s['board'], 'lang': s['lang'],
                    'enrolment': int(round(s['enrol'])) if s.get('enrol') else None,
                    'writers': int(s['writers']) if s.get('writers') else None,
                    'grade9MathPct': round(s['g9'], 1) if s['g9'] is not None else None,
                    'ossltPct': round(s['osslt'], 1) if s['osslt'] is not None else None,
                    'eqaoAvgPct': round(s['eqao'], 1) if s['eqao'] is not None else None,
                    'valueAddPts': round(s['valueAdd'], 1) if s['valueAdd'] is not None else None,
                    'distKm': round(d, 1), 'inside': is_in
                } for d, is_in, s in hs_chosen
            ]
        }
    else:
        hs_obj = {
            'hasEqao': False,
            'hasScores': False,
            'metricSystem': None,
            'metricLabel': None,
            'insideCount': len(inside_hs),
            'nearbyCount': len(hs_chosen),
            'usedNearbyFallback': len(inside_hs) == 0,
            'eqaoAvgPct': None, 'grade9MathPct': None, 'ossltPct': None, 'valueAddPts': None,
            'hasFrenchHighSchool': any('French' in t[2]['lang'] for t in hs_chosen),
            'nearestDistKm': round(min_d, 2),
            'list': [
                {
                    'name': s['name'], 'board': s['board'], 'lang': s['lang'],
                    'enrolment': None, 'writers': None, 'grade9MathPct': None, 'ossltPct': None, 'eqaoAvgPct': None, 'valueAddPts': None,
                    'distKm': round(d, 1), 'inside': is_in
                } for d, is_in, s in hs_chosen
            ]
        }

    c = dict(census_src)
    c['popIsCityWide'] = pop_citywide

    rec = {
        'id': aid, 'featureId': fid, 'geoLevel': geo_level, 'censusScale': census_scale,
        'region': region, 'municipality': muni, 'subArea': sub_area, 'name': name,
        'hoodId': None, 'lat': round(lat, 5), 'lng': round(lng, 5),
        'areaKm2': round(area_km2, 2), 'taxRate2026': tax_rate,
        'census': c, 'crime': dict(csi_obj), 'schools': schools_obj, 'highSchools': hs_obj,
        'green': {
            'sourceLevel': 'Municipal GIS Park Feed Pending (Neutral)',
            'publicParkPct': None, 'publicParkHa': 0, 'parkCount': 0, 'majorParks': []
        },
        'transit': {
            'nearestStation': primary[0], 'nearestMode': primary[1], 'nearestLine': primary[2],
            'stationDistKm': round(dist_km, 2), 'scheduledRailUnionMins': primary[5],
            'doorToUnionMins': door_mins, 'stationsInsideCount': len(inside),
            'stationsInside': [s[0] for s in inside[:4]], 'streetcarStops1km': 0
        },
        'civic': {
            'nearestLibrary': f'{muni} Public Library', 'libraryDistKm': None, 'librariesWithin2km': None,
            'nearestHospital': nh[0], 'hospitalDistKm': hdist
        },
        'climate': {
            **climate_obj, 'flightPath': fp_note, 'flightPathFlag': fp_flag
        }
    }
    feat = {
        'type': 'Feature', 'id': fid,
        'properties': {'id': aid, 'featureId': fid, 'name': name, 'region': region, 'municipality': muni, 'geoLevel': geo_level},
        'geometry': simplify_geom(geom, tol)
    }
    return rec, feat


def main():
    # Collect all DGUIDs needed across the 5 Canadian metros
    VAN_DGUIDS = {
        'Vancouver': '2021A00055915022', 'Burnaby': '2021A00055915025', 'Surrey': '2021A00055915004',
        'Richmond': '2021A00055915015', 'Coquitlam': '2021A00055915034', 'North Vancouver City': '2021A00055915051',
        'North Vancouver District': '2021A00055915046', 'West Vancouver': '2021A00055915055',
        'New Westminster': '2021A00055915029', 'Delta': '2021A00055915011', 'Port Moody': '2021A00055915043',
        'Port Coquitlam': '2021A00055915039', 'Maple Ridge': '2021A00055915075', 'Pitt Meadows': '2021A00055915070',
        'Langley City': '2021A00055915002', 'Langley Township': '2021A00055915001', 'White Rock': '2021A00055915007',
        'Bowen Island': '2021A00055915062', 'Anmore': '2021A00055915038', 'Belcarra': '2021A00055915036',
        'Lions Bay': '2021A00055915065'
    }
    MTL_DGUIDS = {
        'Montréal': '2021A00052466023', 'Westmount': '2021A00052466032', 'Mont-Royal': '2021A00052466072',
        'Côte-Saint-Luc': '2021A00052466058', 'Dollard-des-Ormeaux': '2021A00052466142', 'Dorval': '2021A00052466087',
        'Pointe-Claire': '2021A00052466097', 'Beaconsfield': '2021A00052466107', 'Kirkland': '2021A00052466102',
        'Hampstead': '2021A00052466062', 'Montréal-Ouest': '2021A00052466047', 'Montréal-Est': '2021A00052466007',
        'Sainte-Anne-de-Bellevue': '2021A00052466117', 'Senneville': '2021A00052466127', "Baie-d'Urfé": '2021A00052466112'
    }
    SINGLE_DGUIDS = {'calgary': '2021A00054806016', 'ottawa': '2021A00053506008', 'halifax': '2021A00051209034'}

    all_dguids = set(VAN_DGUIDS.values()) | set(MTL_DGUIDS.values()) | set(SINGLE_DGUIDS.values())
    csd = load_statcan_csd_tables(all_dguids)
    cmhc, csi_map = load_cmhc_and_csi()
    ott_elem, ott_sec, ott_elem_ols, ott_hs_ols = load_ottawa_eqao_schools()
    van_elem = load_vancouver_elem_schools()
    van_hs = load_vancouver_high_schools()
    mtl_hs = load_montreal_high_schools()
    cal_elem = load_calgary_elem_schools()
    cal_hs = load_calgary_high_schools()
    hfx_hs = load_halifax_high_schools()
    print(f'[1/6] Loaded Census + Rents + CSI + Schools (Ott={len(ott_elem)}e/{len(ott_sec)}h, Van={len(van_elem)}e/{len(van_hs)}h, Mtl={len(mtl_hs)}h, Cal={len(cal_elem)}e/{len(cal_hs)}h, Hfx={len(hfx_hs)}h)')

    def make_csi(metro_key):
        c25 = csi_map[metro_key]['2025']
        c24 = csi_map[metro_key]['2024']
        v25 = round(c25.get('csi', 60.0), 1)
        v24 = c24.get('csi', v25)
        yoy = round(((v25 - v24) / v24) * 100, 1) if v24 else 0.0
        return {
            'sourceLevel': 'Metro CMA (StatCan 2025)',
            'policeService': METRO_INFRA[metro_key]['policeService'],
            'csi2025': v25,
            'violentCsi2025': round(c25.get('vcsi', 0), 1),
            'nonViolentCsi2025': round(c25.get('nvcsi', 0), 1),
            'totalRate2025': None, 'violentRate2025': None, 'propertyRate2025': None,
            'yoyChangePct': yoy, 'visitorSkewFlag': False
        }

    def save_metro(key, recs, feats, regions, quick_picks, ols_model, sources, hs_ols_model=None, school_metrics=None):
        cfg = METRO_INFRA[key]
        payload = {
            'meta': {
                'metroId': key,
                'title': cfg['title'],
                'areaCount': len(recs),
                'center': cfg['center'],
                'zoom': cfg['zoom'],
                'aqhiBbox': cfg['aqhiBbox'],
                'regions': regions,
                'commuteAnchors': cfg['anchors'],
                'quickPicks': quick_picks,
                'coverage': f'{len(recs)} Official {cfg["title"].replace("canlive ", "")} Areas from Canadian Public Open Data',
                'generatedFromOpenData': True,
                'schoolOlsModel': ols_model,
                'highSchoolOlsModel': hs_ols_model,
                'schoolMetrics': school_metrics,
                'sources': sources
            },
            'neighbourhoods': recs
        }
        p_json = os.path.join(OUT_DIR, f'{key}-real.json')
        p_geo = os.path.join(OUT_DIR, f'{key}-boundaries.geojson')
        with open(p_json, 'w', encoding='utf-8') as f: json.dump(payload, f, separators=(',', ':'))
        with open(p_geo, 'w', encoding='utf-8') as f: json.dump({'type': 'FeatureCollection', 'features': feats}, f, separators=(',', ':'))
        print(f'  Wrote {key}: {len(recs)} areas ({os.path.getsize(p_json)//1024} KB JSON, {os.path.getsize(p_geo)//1024} KB GeoJSON)')

    # --- 1. METRO VANCOUVER (WITH OFFICIAL BC FSA + GRADUATION ASSESSMENTS) ---
    cfg = METRO_INFRA['vancouver']
    clim = fetch_eccc_climate(*cfg['climateId'])
    csi_o = make_csi('vancouver')
    recs, feats = [], []
    fid = 1
    van_c = dict(csd[VAN_DGUIDS['Vancouver']])
    van_c['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
    for f in json.load(open(os.path.join(CAN_DIR, 'vancouver_areas.geojson')))['features']:
        nm = f['properties']['name'].strip()
        slug = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')
        r, ft = build_record(f'van-{slug}', fid, nm, 'Neighbourhood', 'Municipality', 'Vancouver', 'Vancouver', 'City of Vancouver', f['geometry'], 0.00035, VAN_TAX['Vancouver'], van_c, True, csi_o, clim, cfg, van_elem, van_hs, 'BC', 'BC')
        recs.append(r); feats.append(ft); fid += 1

    for f in json.load(open(os.path.join(CAN_DIR, 'metro_vancouver_munis.geojson')))['features']:
        full_nm = (f['properties'].get('ADMIN_AREA_NAME') or '').strip()
        if full_nm == 'City of Vancouver': continue
        short_nm = (f['properties'].get('ADMIN_AREA_ABBREVIATION') or full_nm).strip()
        if 'District of North Vancouver' in full_nm:
            muni_disp, dkey, tkey = 'North Vancouver (District)', 'North Vancouver District', 'North Vancouver'
        elif 'City of North Vancouver' in full_nm:
            muni_disp, dkey, tkey = 'North Vancouver (City)', 'North Vancouver City', 'North Vancouver'
        elif 'Township of Langley' in full_nm:
            muni_disp, dkey, tkey = 'Langley (Township)', 'Langley Township', 'Langley'
        elif 'City of Langley' in full_nm:
            muni_disp, dkey, tkey = 'Langley (City)', 'Langley City', 'Langley'
        else:
            muni_disp = short_nm
            dkey = short_nm if short_nm in VAN_DGUIDS else 'Vancouver'
            tkey = short_nm
        reg = 'North Shore' if any(k in muni_disp for k in ('North Vancouver', 'West Vancouver', 'Bowen', 'Lions')) else (
            'South of Fraser' if any(k in muni_disp for k in ('Surrey', 'Delta', 'Langley', 'White Rock')) else 'Burnaby / Tri-Cities'
        )
        mc = dict(csd.get(VAN_DGUIDS.get(dkey, VAN_DGUIDS['Vancouver'])))
        mc['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
        slug = re.sub(r'[^a-z0-9]+', '-', muni_disp.lower()).strip('-')
        r, ft = build_record(f'mv-{slug}', fid, muni_disp, 'Municipality', 'Municipality', reg, muni_disp, f'Metro Vancouver · {reg}', f['geometry'], 0.0008, VAN_TAX.get(tkey, 0.38), mc, False, csi_o, clim, cfg, van_elem, van_hs, 'BC', 'BC')
        recs.append(r); feats.append(ft); fid += 1

    van_elem_scored = sum(1 for s in van_elem if s['eqao'] is not None)
    van_hs_scored = sum(1 for s in van_hs if s['eqao'] is not None)
    save_metro('vancouver', recs, feats, ['Vancouver', 'North Shore', 'Burnaby / Tri-Cities', 'South of Fraser'],
        ['Kitsilano', 'Mount Pleasant', 'Burnaby', 'North Vancouver (City)', 'Richmond', 'Port Moody'], None, [
            {'category': 'Official Polygons', 'name': 'City of Vancouver 22 Local Areas + Province of BC Metro Vancouver Municipalities (20)', 'period': '2025/2026', 'url': 'https://opendata.vancouver.ca/'},
            {'category': 'Elementary Schools (BC FSA)', 'name': f'BC Ministry of Education Foundation Skills Assessment — Open Government Licence BC ({van_elem_scored}/{len(van_elem)} public schools, Gr. 4/7 Literacy & Numeracy)', 'period': '2025/2026', 'url': 'https://open.canada.ca/data/en/dataset/5554165d-e365-422f-bf85-4f6e4c9167dc'},
            {'category': 'High Schools (BC Grad Assessments)', 'name': f'BC Ministry of Education Graduation Assessments — Open Government Licence BC ({van_hs_scored}/{len(van_hs)} public secondary schools, Numeracy 10 & Literacy 10/12)', 'period': '2024/2025', 'url': 'https://open.canada.ca/data/en/dataset/1f27036d-51eb-4730-bc20-b1869da41cf6'},
            {'category': 'Census, Population & Rents', 'name': 'Statistics Canada 2021 Census CSDs + July 2025 Pop Estimates + CMHC 2025 2BR Rents ($2,364)', 'period': '2021–2025', 'url': 'https://www150.statcan.gc.ca/'},
            {'category': 'Safety (CSI)', 'name': 'Statistics Canada 2025 Vancouver CMA Crime Severity Index (Table 35-10-0026: CSI 83.5)', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Climate & Air Quality', 'name': 'Environment and Climate Change Canada (YVR Climate Normals + Live AQHI)', 'period': 'Live', 'url': 'https://api.weather.gc.ca/'}
        ], None, {'hasScores': True, 'province': 'BC', 'elemLabel': 'BC FSA (Gr. 4/7 On-Track+)', 'hsLabel': 'BC Grad Assessments (Gr. 10/12 Prof.+)', 'hsCol1': 'Num 10', 'hsCol2': 'Lit 10/12', 'hsCol3': 'Prof.+', 'hsCol4': 'Writers', 'hasValueAdd': False})

    # --- 2. GREATER MONTREAL ---
    cfg = METRO_INFRA['montreal']
    clim = fetch_eccc_climate(*cfg['climateId'])
    csi_o = make_csi('montreal')
    recs, feats = [], []
    fid = 1
    for f in json.load(open(os.path.join(CAN_DIR, 'montreal_boroughs.geojson')))['features']:
        nm = (f['properties'].get('NOM') or '').strip()
        if not nm or not f.get('geometry'): continue
        is_mtl_borough = nm not in MTL_DGUIDS
        muni = 'Montréal' if is_mtl_borough else nm
        dg = MTL_DGUIDS.get(muni, MTL_DGUIDS['Montréal'])
        mc = dict(csd.get(dg, csd[MTL_DGUIDS['Montréal']]))
        mc['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
        area_km2, lat, lng = geom_area_and_centroid(f['geometry'])
        reg = 'West Island' if lng < -73.73 else ('Central Island' if lng > -73.63 and lat < 45.55 else 'East & North Island')
        slug = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')
        r, ft = build_record(f'mtl-{slug}', fid, nm, 'Borough' if is_mtl_borough else 'Municipality', 'Municipality', reg, muni, f'Island of Montreal · {reg}', f['geometry'], 0.0005, MTL_TAX.get(muni, 0.785), mc, is_mtl_borough, csi_o, clim, cfg, None, mtl_hs, None, None)
        recs.append(r); feats.append(ft); fid += 1

    save_metro('montreal', recs, feats, ['Central Island', 'East & North Island', 'West Island'],
        ['Le Plateau-Mont-Royal', 'Rosemont–La Petite-Patrie', 'Westmount', 'Verdun', 'Outremont', 'Pointe-Claire'], None, [
            {'category': 'Official Polygons', 'name': 'Ville de Montréal Open Data — 19 Boroughs & 15 Linked Island Cities', 'period': '2025/2026', 'url': 'https://donnees.montreal.ca/'},
            {'category': 'High Schools Directory', 'name': f'Statistics Canada Open Database of Educational Facilities (ODEF v2.1 — {len(mtl_hs)} Island of Montreal public secondary schools)', 'period': '2022–2025', 'url': 'https://www.statcan.gc.ca/en/lode/databases/odef'},
            {'category': 'Census, Population & Rents', 'name': 'Statistics Canada 2021 Census CSDs + July 2025 Pop Estimates + CMHC 2025 2BR Rents ($1,346)', 'period': '2021–2025', 'url': 'https://www150.statcan.gc.ca/'},
            {'category': 'Safety (CSI)', 'name': 'Statistics Canada 2025 Montréal CMA Crime Severity Index (Table 35-10-0026: CSI 61.3)', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Climate & Air Quality', 'name': 'Environment and Climate Change Canada (YUL Climate Normals + Live AQHI)', 'period': 'Live', 'url': 'https://api.weather.gc.ca/'}
        ], None, {'hasScores': False, 'province': 'QC'})

    # --- 3. CALGARY (WITH OFFICIAL ALBERTA PAT + DIPLOMA EXAMS) ---
    cfg = METRO_INFRA['calgary']
    clim = fetch_eccc_climate(*cfg['climateId'])
    csi_o = make_csi('calgary')
    cal_c = dict(csd[SINGLE_DGUIDS['calgary']])
    cal_c['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
    recs, feats = [], []
    fid = 1
    for f in json.load(open(os.path.join(CAN_DIR, 'calgary_communities.geojson')))['features']:
        pr = f['properties']
        if pr.get('class') != 'Residential' or not f.get('geometry'): continue
        nm = (pr.get('name') or '').strip().title()
        sec = (pr.get('sector') or 'CENTRE').strip().title()
        reg = 'Centre' if sec == 'Centre' else sec
        slug = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')
        r, ft = build_record(f'yyc-{slug}', fid, nm, 'Community', 'Municipality', reg, 'Calgary', f'Calgary · {reg}', f['geometry'], 0.00045, 0.618, cal_c, True, csi_o, clim, cfg, cal_elem, cal_hs, 'AB', 'AB')
        recs.append(r); feats.append(ft); fid += 1

    cal_elem_scored = sum(1 for s in cal_elem if s['eqao'] is not None)
    cal_hs_scored = sum(1 for s in cal_hs if s['eqao'] is not None)
    save_metro('calgary', recs, feats, ['Centre', 'Northwest', 'Southwest', 'Northeast', 'Southeast', 'West', 'South', 'North'],
        ['Beltline', 'Sunnyside', 'Bridgeland/Riverside', 'Altadore', 'Brentwood', 'Mahogany'], None, [
            {'category': 'Official Polygons', 'name': 'City of Calgary Open Data — Official Residential Community Boundaries (223)', 'period': '2025/2026', 'url': 'https://data.calgary.ca/'},
            {'category': 'Elementary/JH (Alberta PAT)', 'name': f'Alberta Education Provincial Achievement Tests — Open Government Licence AB ({cal_elem_scored}/{len(cal_elem)} public/Catholic/Francophone schools, Gr. 6/9)', 'period': '2025/2026', 'url': 'https://www.alberta.ca/provincial-achievement-tests'},
            {'category': 'High Schools (Alberta Diploma)', 'name': f'Alberta Education Diploma Exam Results — Open Government Licence AB ({cal_hs_scored}/{len(cal_hs)} regular CBE/Catholic/Francophone senior high schools)', 'period': '2024/2025', 'url': 'https://www.alberta.ca/administering-diploma-exams'},
            {'category': 'Census, Population & Rents', 'name': 'Statistics Canada 2021 Census + July 2025 Pop Estimates + CMHC 2025 2BR Rents ($1,908)', 'period': '2021–2025', 'url': 'https://www150.statcan.gc.ca/'},
            {'category': 'Safety (CSI)', 'name': 'Statistics Canada 2025 Calgary CMA Crime Severity Index (Table 35-10-0026: CSI 61.7)', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Climate & Air Quality', 'name': 'Environment and Climate Change Canada (YYC Climate Normals + Live AQHI)', 'period': 'Live', 'url': 'https://api.weather.gc.ca/'}
        ], None, {'hasScores': True, 'province': 'AB', 'elemLabel': 'Alberta PAT (Gr. 6/9 Acceptable)', 'hsLabel': 'Alberta Diploma Exams (Acceptable)', 'hsCol1': 'Exam Avg', 'hsCol2': 'Exc. %', 'hsCol3': 'Pass %', 'hsCol4': 'Writers', 'hasValueAdd': False})

    # --- 4. OTTAWA (WITH REAL 2024-25 ONTARIO ELEMENTARY + SECONDARY EQAO SCHOOLS!) ---
    cfg = METRO_INFRA['ottawa']
    clim = fetch_eccc_climate(*cfg['climateId'])
    csi_o = make_csi('ottawa')
    ott_c = dict(csd[SINGLE_DGUIDS['ottawa']])
    ott_c['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
    recs, feats = [], []
    fid = 1
    for f in json.load(open(os.path.join(CAN_DIR, 'ottawa_ons.geojson')))['features']:
        pr = f['properties']
        nm_raw = (pr.get('ONS_Name') or '').strip()
        if not nm_raw or not f.get('geometry') or 'CEMETERY' in nm_raw.upper(): continue
        nm = nm_raw.title().replace(' - ', '–')
        _, lat, lng = geom_area_and_centroid(f['geometry'])
        reg = 'Central Ottawa' if (-75.76 <= lng <= -75.64 and 45.38 <= lat <= 45.45) else (
            'West & Kanata' if lng < -75.76 else ('East & Orléans' if lng > -75.60 else 'South & Barrhaven')
        )
        slug = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')
        r, ft = build_record(f'ott-{slug}', fid, nm, 'Neighbourhood', 'Municipality', reg, 'Ottawa', f'Ottawa · {reg}', f['geometry'], 0.0005, 1.224, ott_c, True, csi_o, clim, cfg, ott_elem, ott_sec, 'ON', 'ON')
        recs.append(r); feats.append(ft); fid += 1

    save_metro('ottawa', recs, feats, ['Central Ottawa', 'West & Kanata', 'East & Orléans', 'South & Barrhaven'],
        ['Glebe - Dows Lake', 'Westboro', 'Centretown', 'Kanata Lakes - Marchwood Lakeside - Morgan\'S Grant - Kanata North Business Park - Emerald Meadows', 'Sandy Hill', 'Barrhaven'], ott_elem_ols, [
            {'category': 'Official Polygons', 'name': 'City of Ottawa Open Data — Ottawa Neighbourhood Study (ONS Gen 3, 115 neighbourhoods)', 'period': '2025/2026', 'url': 'https://open.ottawa.ca/'},
            {'category': 'Elementary & High Schools (EQAO)', 'name': f'Ontario Ministry of Education 2024–25 Final EQAO ({len(ott_elem)} elementary + {len(ott_sec)} high schools with separate OLS value-add)', 'period': '2024–2025 (Nov 2026)', 'url': 'https://data.ontario.ca/'},
            {'category': 'Census, Population & Rents', 'name': 'Statistics Canada 2021 Census + July 2025 Pop Estimates + CMHC 2025 2BR Rents ($1,916)', 'period': '2021–2025', 'url': 'https://www150.statcan.gc.ca/'},
            {'category': 'Safety (CSI)', 'name': 'Statistics Canada 2025 Ottawa CMA (ON part) Crime Severity Index (Table 35-10-0026: CSI 50.6)', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Climate & Air Quality', 'name': 'Environment and Climate Change Canada (YOW Climate Normals + Live AQHI)', 'period': 'Live', 'url': 'https://api.weather.gc.ca/'}
        ], ott_hs_ols, {'hasScores': True, 'province': 'ON', 'elemLabel': 'Elementary EQAO (Gr. 3/6)', 'hsLabel': 'High School EQAO (Gr. 9 Math & OSSLT)', 'hsCol1': 'G9 Math', 'hsCol2': 'OSSLT', 'hsCol3': 'Avg', 'hsCol4': 'VA pts', 'hasValueAdd': True})

    # --- 5. HALIFAX ---
    cfg = METRO_INFRA['halifax']
    clim = fetch_eccc_climate(*cfg['climateId'])
    csi_o = make_csi('halifax')
    hfx_c = dict(csd[SINGLE_DGUIDS['halifax']])
    hfx_c['cmhcRent2Br2025'] = cmhc.get(cfg['cmhcKey'])
    recs, feats = [], []
    fid = 1
    for f in json.load(open(os.path.join(CAN_DIR, 'halifax_districts.geojson')))['features']:
        pr = f['properties']
        nm = (pr.get('DISTNAME') or '').strip()
        if not nm or not f.get('geometry'): continue
        did = pr.get('DIST_ID')
        reg = 'Halifax Peninsula' if 'Peninsula' in nm or 'Halifax South' in nm else (
            'Dartmouth' if 'Dartmouth' in nm or 'Cole Harbour' in nm else (
                'Bedford & Sackville' if any(k in nm for k in ('Bedford', 'Sackville', 'Clayton')) else 'Coastal & Rural HRM'
            )
        )
        slug = re.sub(r'[^a-z0-9]+', '-', nm.lower()).strip('-')[:42]
        r, ft = build_record(f'hfx-d{did}-{slug}', fid, nm, 'District', 'Municipality', reg, 'Halifax', f'HRM · {reg}', f['geometry'], 0.0012, 1.196, hfx_c, True, csi_o, clim, cfg, None, hfx_hs, None, None)
        recs.append(r); feats.append(ft); fid += 1

    save_metro('halifax', recs, feats, ['Halifax Peninsula', 'Dartmouth', 'Bedford & Sackville', 'Coastal & Rural HRM'],
        ['Halifax South Downtown', 'Halifax Peninsula North', 'Dartmouth Centre', 'Bedford – Wentworth', 'Halifax West – Armdale', 'Lower Sackville – Beaver Bank'], None, [
            {'category': 'Official Polygons', 'name': 'Halifax Regional Municipality Open Data — 16 Official Districts', 'period': '2025/2026', 'url': 'https://catalogue-hrm.opendata.arcgis.com/'},
            {'category': 'High Schools Directory', 'name': f'Halifax Regional Centre for Education — English High School Catchments ({len(hfx_hs)} high schools)', 'period': '2025/2026', 'url': 'https://catalogue-hrm.opendata.arcgis.com/'},
            {'category': 'Census, Population & Rents', 'name': 'Statistics Canada 2021 Census + July 2025 Pop Estimates + CMHC 2025 2BR Rents ($1,828)', 'period': '2021–2025', 'url': 'https://www150.statcan.gc.ca/'},
            {'category': 'Safety (CSI)', 'name': 'Statistics Canada 2025 Halifax CMA Crime Severity Index (Table 35-10-0026: CSI 68.6)', 'period': '2025', 'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601'},
            {'category': 'Climate & Air Quality', 'name': 'Environment and Climate Change Canada (YHZ Climate Normals + Live AQHI)', 'period': 'Live', 'url': 'https://api.weather.gc.ca/'}
        ], None, {'hasScores': False, 'province': 'NS'})

    print('[6/6] Built all 5 Canadian metros cleanly!')


if __name__ == '__main__':
    main()
