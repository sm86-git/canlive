#!/usr/bin/env python3
"""
Builds compact, real open-data GeoJSON map overlays for canlive (GTA & multi-metro):
  1. data/overlays/transit-lines.geojson    — TTC Subway, TTC Streetcar & Metrolinx GO Rail lines (from official GTFS shapes.txt)
  2. data/overlays/transit-stations.geojson — 136 TTC Subway & Metrolinx GO Rail stations with Union scheduled minutes
  3. data/overlays/risk-corridors.geojson   — Pearson (YYZ) & Billy Bishop (YTZ) approach corridors + TRCA/Provincial valley corridors
  4. data/overlays/schools-gta.geojson      — 1,996 Ontario Ministry of Education 2024–25 EQAO & OLS Value-Add schools
"""

import csv
import json
import math
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict

RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
OUT_DIR = os.path.join(os.path.dirname(__file__), '..', 'data', 'overlays')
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
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def dp_simplify(pts, tol=0.00035):
    if len(pts) <= 2:
        return [[round(p[0], 5), round(p[1], 5)] for p in pts]

    def rec(arr):
        if len(arr) <= 2:
            return arr
        x1, y1 = arr[0]
        x2, y2 = arr[-1]
        dx, dy = x2 - x1, y2 - y1
        denom = math.hypot(dx, dy)
        max_d, idx = -1.0, 0
        for i in range(1, len(arr) - 1):
            px, py = arr[i]
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / denom if denom > 0 else math.hypot(px - x1, py - y1)
            if d > max_d:
                max_d, idx = d, i
        if max_d > tol:
            return rec(arr[: idx + 1])[:-1] + rec(arr[idx:])
        return [arr[0], arr[-1]]

    return [[round(p[0], 5), round(p[1], 5)] for p in rec(pts)]


def simplify_ring(ring, tol=0.00055):
    if len(ring) <= 5:
        return [[round(p[0], 5), round(p[1], 5)] for p in ring]
    out = dp_simplify(ring[:-1], tol)
    if len(out) < 3:
        out = [[round(p[0], 5), round(p[1], 5)] for p in ring[:-1][:3]]
    out.append(out[0])
    return out


def simplify_geom(geom, tol=0.00055):
    if geom['type'] == 'Polygon':
        return {'type': 'Polygon', 'coordinates': [simplify_ring(r, tol) for r in geom['coordinates']]}
    return {
        'type': 'MultiPolygon',
        'coordinates': [[simplify_ring(r, tol) for r in poly] for poly in geom['coordinates']]
    }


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


def parse_hms(s):
    parts = s.strip().split(':')
    if len(parts) != 3:
        return None
    return int(parts[0]) * 60 + int(parts[1]) + int(parts[2]) / 60.0


def build_transit_overlays():
    line_features = []
    station_features = []

    # --- 1. Metrolinx GO Rail Lines & Stations ---
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'go_gtfs.zip')) as z:
        rail_routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                if int(r['route_type']) == 2:
                    rail_routes[r['route_id']] = {
                        'name': (r.get('route_long_name') or r.get('route_short_name') or 'GO Rail').strip(),
                        'color': '#' + (r.get('route_color') or '15803D').lstrip('#')
                    }

        route_shapes = defaultdict(set)
        rail_trips = {}
        with z.open('trips.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                rid = r['route_id']
                if rid in rail_routes:
                    rail_trips[r['trip_id']] = rail_routes[rid]['name']
                    if r.get('shape_id'):
                        route_shapes[rid].add(r['shape_id'])

        needed_shapes = {sid for sids in route_shapes.values() for sid in sids}
        shape_pts = defaultdict(list)
        with z.open('shapes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                sid = r['shape_id']
                if sid in needed_shapes:
                    lat, lon = to_float(r['shape_pt_lat']), to_float(r['shape_pt_lon'])
                    seq = int(r['shape_pt_sequence'])
                    if lat and lon:
                        shape_pts[sid].append((seq, lon, lat))

        for rid, meta in rail_routes.items():
            cands = [shape_pts[sid] for sid in route_shapes[rid] if shape_pts.get(sid)]
            if not cands:
                continue
            best = max(cands, key=len)
            best.sort(key=lambda x: x[0])
            # Clip cleanly to wider GTHA viewport
            coords = [(lon, lat) for _, lon, lat in best if 43.20 <= lat <= 44.50 and -80.25 <= lon <= -78.30]
            if len(coords) >= 2:
                line_features.append({
                    'type': 'Feature',
                    'properties': {
                        'name': meta['name'] + ' GO',
                        'mode': 'GO Rail',
                        'color': '#15803D'
                    },
                    'geometry': {'type': 'LineString', 'coordinates': dp_simplify(coords, 0.00055)}
                })

        # GO Rail stations
        stops = {}
        with z.open('stops.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                lat, lng = to_float(r.get('stop_lat')), to_float(r.get('stop_lon'))
                if lat and lng:
                    stops[r['stop_id']] = (r['stop_name'].strip(), lat, lng)
        # Note: Prioritize inbound trips to Union Station; fall back to outbound only if no inbound exists.
        # Full multi-agency timetable routing is planned for v1.3.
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
                    if 0 < diff <= 140 and (sid not in inbound_mins_by_stop or diff < inbound_mins_by_stop[sid]):
                        inbound_mins_by_stop[sid] = round(diff)
                        inbound_line_by_stop[sid] = rail_trips[tid]
                elif stop_seq > union_seq and arr_t is not None and union_dep_t is not None:
                    diff = arr_t - union_dep_t
                    if 0 < diff <= 140 and (sid not in outbound_mins_by_stop or diff < outbound_mins_by_stop[sid]):
                        outbound_mins_by_stop[sid] = round(diff)
                        outbound_line_by_stop[sid] = rail_trips[tid]
        union_mins_by_stop = dict(inbound_mins_by_stop)
        line_by_stop = dict(inbound_line_by_stop)
        for sid, mins in outbound_mins_by_stop.items():
            if sid not in union_mins_by_stop:
                union_mins_by_stop[sid] = mins
                line_by_stop[sid] = outbound_line_by_stop[sid]

        seen_go = set()
        for sid, mins in union_mins_by_stop.items():
            if sid not in stops:
                continue
            sname, lat, lng = stops[sid]
            if not (43.25 <= lat <= 44.45 and -80.15 <= lng <= -78.40) or sname in seen_go:
                continue
            seen_go.add(sname)
            station_features.append({
                'type': 'Feature',
                'properties': {
                    'name': sname,
                    'mode': 'GO Rail',
                    'line': line_by_stop.get(sid, 'GO Rail'),
                    'unionMins': max(0, int(mins)),
                    'color': '#15803D'
                },
                'geometry': {'type': 'Point', 'coordinates': [round(lng, 5), round(lat, 5)]}
            })

    # --- 2. TTC Subway & Streetcar Lines + Subway Stations ---
    SUBWAY_COLORS = {
        '1': '#D4A106',
        '2': '#00853F',
        '4': '#A42480',
        '5': '#E87722',
        '6': '#64748B'
    }
    with zipfile.ZipFile(os.path.join(RAW_DIR, 'ttc_gtfs.zip')) as z:
        ttc_routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                rtype = int(r['route_type'])
                if rtype in (0, 1):
                    short = (r.get('route_short_name') or '').strip()
                    longn = (r.get('route_long_name') or short).strip()
                    ttc_routes[r['route_id']] = {
                        'type': rtype,
                        'short': short,
                        'name': f'Line {short} {longn}' if rtype == 1 and not longn.lower().startswith('line') else longn,
                        'color': SUBWAY_COLORS.get(short, '#0F5C6E') if rtype == 1 else '#C84B31'
                    }

        route_shapes = defaultdict(set)
        subway_trips = {}
        with z.open('trips.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                rid = r['route_id']
                if rid in ttc_routes:
                    if r.get('shape_id'):
                        route_shapes[rid].add(r['shape_id'])
                    if ttc_routes[rid]['type'] == 1:
                        subway_trips[r['trip_id']] = ttc_routes[rid]['name']

        needed_shapes = {sid for sids in route_shapes.values() for sid in sids}
        shape_pts = defaultdict(list)
        with z.open('shapes.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                sid = r['shape_id']
                if sid in needed_shapes:
                    lat, lon = to_float(r['shape_pt_lat']), to_float(r['shape_pt_lon'])
                    seq = int(r['shape_pt_sequence'])
                    if lat and lon:
                        shape_pts[sid].append((seq, lon, lat))

        seen_sc_names = set()
        for rid, meta in ttc_routes.items():
            cands = [shape_pts[sid] for sid in route_shapes[rid] if shape_pts.get(sid)]
            if not cands:
                continue
            best = max(cands, key=len)
            best.sort(key=lambda x: x[0])
            coords = [(lon, lat) for _, lon, lat in best]
            if meta['type'] == 0:
                if meta['short'] in seen_sc_names:
                    continue
                seen_sc_names.add(meta['short'])
            line_features.append({
                'type': 'Feature',
                'properties': {
                    'name': meta['name'],
                    'mode': 'TTC Subway' if meta['type'] == 1 else 'TTC Streetcar',
                    'color': meta['color']
                },
                'geometry': {'type': 'LineString', 'coordinates': dp_simplify(coords, 0.00025 if meta['type'] == 1 else 0.00035)}
            })

        # TTC Subway stations
        stops = {}
        with z.open('stops.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                lat, lng = to_float(r.get('stop_lat')), to_float(r.get('stop_lon'))
                if lat and lng:
                    stops[r['stop_id']] = (r['stop_name'].strip(), lat, lng)
        seen_rt = defaultdict(int)
        kept = set()
        for tid, rname in subway_trips.items():
            if seen_rt[rname] < 10:
                kept.add(tid)
                seen_rt[rname] += 1
        subway_stop_times = defaultdict(list)
        subway_stop_lines = {}
        with z.open('stop_times.txt') as f:
            for r in csv.DictReader(line.decode('utf-8-sig') for line in f):
                tid, sid = r['trip_id'], r['stop_id']
                if tid in kept:
                    t = parse_hms(r['departure_time'])
                    if t is not None:
                        subway_stop_times[tid].append((sid, t))
                        subway_stop_lines[sid] = subway_trips[tid]

        station_by_name = {}
        union_time_by_name = {}
        for tid, seq in subway_stop_times.items():
            base_seq = []
            for sid, t in seq:
                if sid not in stops:
                    continue
                sname, lat, lng = stops[sid]
                base = re.sub(r'\s*-\s*(Northbound|Southbound|Eastbound|Westbound).*$', '', sname, flags=re.I).strip()
                base_seq.append((base, t, lat, lng, subway_stop_lines.get(sid, 'TTC Subway')))
                if base not in station_by_name:
                    station_by_name[base] = (lat, lng, subway_stop_lines.get(sid, 'TTC Subway'))
            anchor_t, offset = None, 0
            for base, t, *_ in base_seq:
                if base.startswith('Union Station'):
                    anchor_t, offset = t, 0
                    break
            if anchor_t is None:
                for base, t, *_ in base_seq:
                    if 'St George' in base or 'Bloor-Yonge' in base or 'Yonge Station' in base:
                        anchor_t, offset = t, 10
                        break
            if anchor_t is None:
                for base, t, *_ in base_seq:
                    if 'Sheppard-Yonge' in base:
                        anchor_t, offset = t, 28
                        break
            if anchor_t is not None:
                for base, t, *_ in base_seq:
                    d = round(abs(anchor_t - t) + offset)
                    if base not in union_time_by_name or d < union_time_by_name[base]:
                        union_time_by_name[base] = d

        for base, (lat, lng, line) in station_by_name.items():
            station_features.append({
                'type': 'Feature',
                'properties': {
                    'name': base,
                    'mode': 'TTC Subway',
                    'line': line,
                    'unionMins': union_time_by_name.get(base, round(8 + haversine_km(lat, lng, 43.6452, -79.3806) * 2.2)),
                    'color': '#0F5C6E'
                },
                'geometry': {'type': 'Point', 'coordinates': [round(lng, 5), round(lat, 5)]}
            })

    p_lines = os.path.join(OUT_DIR, 'transit-lines.geojson')
    p_st = os.path.join(OUT_DIR, 'transit-stations.geojson')
    with open(p_lines, 'w') as f:
        json.dump({'type': 'FeatureCollection', 'features': line_features}, f, separators=(',', ':'))
    with open(p_st, 'w') as f:
        json.dump({'type': 'FeatureCollection', 'features': station_features}, f, separators=(',', ':'))
    print(f'[1/3] Transit overlays: {len(line_features)} lines ({os.path.getsize(p_lines)//1024} KB), {len(station_features)} stations ({os.path.getsize(p_st)//1024} KB)')


def circle_poly(lat, lng, radius_km, steps=48):
    lat_r = math.radians(lat)
    dlat = radius_km / 110.574
    dlng = radius_km / (111.320 * math.cos(lat_r))
    ring = []
    for i in range(steps):
        ang = (2 * math.pi * i) / steps
        ring.append([round(lng + dlng * math.cos(ang), 5), round(lat + dlat * math.sin(ang), 5)])
    ring.append(ring[0])
    return {'type': 'Polygon', 'coordinates': [ring]}


def runway_corridor_poly(lat, lng, bearing_deg, length_km, half_width_km):
    """Build an oriented rectangular flight approach corridor centered on (lat, lng)."""
    lat_r = math.radians(lat)
    kx = 111.320 * math.cos(lat_r)
    ky = 110.574
    rad = math.radians(90 - bearing_deg)
    ux, uy = math.cos(rad), math.sin(rad)
    px, py = -uy, ux
    corners = []
    for along, perp in [
        (-length_km, -half_width_km),
        (length_km, -half_width_km),
        (length_km, half_width_km),
        (-length_km, half_width_km),
        (-length_km, -half_width_km)
    ]:
        dx_km = along * ux + perp * px
        dy_km = along * uy + perp * py
        corners.append([round(lng + dx_km / kx, 5), round(lat + dy_km / ky, 5)])
    return {'type': 'Polygon', 'coordinates': [corners]}


def build_risk_corridors():
    feats = []
    # 1. Pearson International (YYZ) 8.2 km Airport Proximity Radius (proxy) + Approximate Runway Axes (illustrative)
    feats.append({
        'type': 'Feature',
        'properties': {'kind': 'flight-zone', 'name': 'Toronto Pearson (YYZ) Airport Proximity Radius (8.2 km proxy)'},
        'geometry': circle_poly(43.6777, -79.6248, 8.2, 56)
    })
    feats.append({
        'type': 'Feature',
        'properties': {'kind': 'flight-runway', 'name': 'Pearson (YYZ) Approximate Runway Axis 05/23 & 06/24 (illustrative)'},
        'geometry': runway_corridor_poly(43.6777, -79.6248, 57.0, 14.5, 1.4)
    })
    feats.append({
        'type': 'Feature',
        'properties': {'kind': 'flight-runway', 'name': 'Pearson (YYZ) Approximate Runway Axis 15/33 (illustrative)'},
        'geometry': runway_corridor_poly(43.6777, -79.6248, 147.0, 11.0, 1.1)
    })
    # 2. Billy Bishop (YTZ) 2.6 km Airport Proximity Radius (proxy) + Approximate Runway Axis (illustrative)
    feats.append({
        'type': 'Feature',
        'properties': {'kind': 'flight-zone', 'name': 'Billy Bishop (YTZ) Airport Proximity Radius (2.6 km proxy)'},
        'geometry': circle_poly(43.6285, -79.3962, 2.6, 40)
    })
    feats.append({
        'type': 'Feature',
        'properties': {'kind': 'flight-runway', 'name': 'Billy Bishop (YTZ) Approximate Runway Axis 08/26 (illustrative)'},
        'geometry': runway_corridor_poly(43.6285, -79.3962, 76.0, 5.5, 0.55)
    })

    # 3. Real TRCA Valley & Floodplain Conservation Lands (Toronto >=0.08 km2) + Ontario Provincial Parks
    gs = json.load(open(os.path.join(RAW_DIR, 'toronto_greenspaces.geojson')))
    for f in gs['features']:
        pr = f['properties']
        if (pr.get('AREA_CLASS') or '') not in ('OTHER_TRCA', 'OTHER_PROVINCIAL_FEDERAL'):
            continue
        geom = f['geometry']
        outer = geom['coordinates'][0] if geom['type'] == 'Polygon' else geom['coordinates'][0][0]
        if ring_area_km2(outer) < 0.08:
            continue
        feats.append({
            'type': 'Feature',
            'properties': {
                'kind': 'valley',
                'name': (pr.get('AREA_NAME') or 'TRCA Valley / Floodplain Corridor').strip()
            },
            'geometry': simplify_geom(geom, 0.00055)
        })

    pp_path = os.path.join(RAW_DIR, 'ontario_prov_parks.geojson')
    if os.path.exists(pp_path):
        pp = json.load(open(pp_path))
        for f in pp.get('features', []):
            geom = f.get('geometry')
            if not geom:
                continue
            feats.append({
                'type': 'Feature',
                'properties': {
                    'kind': 'valley',
                    'name': (f['properties'].get('PROTECTED_AREA_NAME_ENG') or 'Ontario Protected Reserve').strip().title()
                },
                'geometry': simplify_geom(geom, 0.0008)
            })

    p_risk = os.path.join(OUT_DIR, 'risk-corridors.geojson')
    with open(p_risk, 'w') as f:
        json.dump({'type': 'FeatureCollection', 'features': feats}, f, separators=(',', ':'))
    print(f'[2/3] Risk & valley corridors: {len(feats)} features ({os.path.getsize(p_risk)//1024} KB)')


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


def build_schools_overlay():
    gta = json.load(open(os.path.join(OUT_DIR, '..', 'gta-real.json')))
    gta_munis = {n['municipality'].lower() for n in gta['neighbourhoods']}
    elem_ols = gta['meta']['schoolOlsModel']
    e_int, e_slope = elem_ols['olsIntercept'], elem_ols['olsSlope']

    hs_ols = gta['meta'].get('highSchoolOlsModel') or {'olsIntercept': 83.63, 'olsSlope': -1.18}
    h_int, h_slope = hs_ols['olsIntercept'], hs_ols['olsSlope']

    ott = json.load(open(os.path.join(OUT_DIR, '..', 'metros', 'ottawa-real.json')))
    ott_hs_ols = ott['meta'].get('highSchoolOlsModel') or hs_ols
    oh_int, oh_slope = ott_hs_ols['olsIntercept'], ott_hs_ols['olsSlope']

    rows = parse_xlsx_sheet(os.path.join(RAW_DIR, 'ontario_schools_2024_25.xlsx'), 0)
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

    elem_gta_feats = []
    hs_gta_feats = []
    hs_ott_feats = []

    for r in rows[1:]:
        if len(r) <= col['Longitude']: continue
        sp = (r[spec_col] if spec_col < len(r) else '').strip()
        if sp in EXCLUDE_SPECS: continue
        muni = (r[col['Municipality']] or '').strip().split(',')[0].strip()
        mlow = muni.lower()
        lat, lng = to_float(r[col['Latitude']]), to_float(r[col['Longitude']])
        if lat is None or lng is None: continue

        lvl = (r[lvl_col] if lvl_col < len(r) else '').strip()
        li = to_float(r[li_col]) if li_col < len(r) else None
        nm = (r[col['School Name']] or '').strip()
        board = (r[type_col] if type_col < len(r) else '').strip() or 'Public'
        is_fr = 'French' in (r[col['School Language']] or '')
        enr = to_float(r[enrol_col]) if enrol_col < len(r) else None

        if mlow in gta_munis and lvl != 'Secondary':
            vals = [to_float(r[col[c]]) for c in elem_cols if c in col and col[c] < len(r)]
            vals = [v for v in vals if v is not None]
            if vals:
                eqao = round(sum(vals) / len(vals), 1)
                va = round(eqao - (e_int + e_slope * li), 1) if li is not None else None
                elem_gta_feats.append({
                    'type': 'Feature',
                    'properties': {'n': nm, 'm': muni, 'e': eqao, 'v': va, 'f': is_fr, 'lvl': 'E', 'sys': 'ON'},
                    'geometry': {'type': 'Point', 'coordinates': [round(lng, 5), round(lat, 5)]}
                })
        elif lvl == 'Secondary':
            g9 = to_float(r[g9_col]) if g9_col < len(r) else None
            oslt = to_float(r[osslt_col]) if osslt_col < len(r) else None
            sv = [v for v in (g9, oslt) if v is not None]
            eqao = round(sum(sv) / len(sv), 1) if sv else None
            props = {
                'n': nm, 'm': muni, 'b': board, 'f': is_fr, 'sys': 'ON',
                'enr': int(round(enr)) if enr else None,
                'g9': round(g9, 1) if g9 is not None else None,
                'os': round(oslt, 1) if oslt is not None else None,
                'e': eqao
            }
            if mlow in gta_munis:
                props['v'] = round(eqao - (h_int + h_slope * li), 1) if (eqao is not None and li is not None) else None
                hs_gta_feats.append({'type': 'Feature', 'properties': props, 'geometry': {'type': 'Point', 'coordinates': [round(lng, 5), round(lat, 5)]}})
            elif mlow in OTT_MUNIS and (44.95 <= lat <= 45.55 and -76.35 <= lng <= -75.20):
                props['v'] = round(eqao - (oh_int + oh_slope * li), 1) if (eqao is not None and li is not None) else None
                hs_ott_feats.append({'type': 'Feature', 'properties': props, 'geometry': {'type': 'Point', 'coordinates': [round(lng, 5), round(lat, 5)]}})

    def write_geo(name, feats):
        p = os.path.join(OUT_DIR, name)
        with open(p, 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': feats}, f, ensure_ascii=False, separators=(',', ':'))
        print(f'  Wrote {name}: {len(feats)} features ({os.path.getsize(p)//1024} KB)')

    import sys
    sys.path.insert(0, os.path.dirname(__file__))
    from build_canada_metros import (
        load_ottawa_eqao_schools,
        load_vancouver_elem_schools,
        load_vancouver_high_schools,
        load_calgary_elem_schools,
        load_calgary_high_schools,
        load_montreal_high_schools,
        load_halifax_high_schools,
    )

    print('[3/3] Schools & High Schools overlays:')
    write_geo('schools-gta.geojson', elem_gta_feats)
    write_geo('high-schools-gta.geojson', hs_gta_feats)
    write_geo('high-schools-ottawa.geojson', hs_ott_feats)

    ott_elem, _, _, _ = load_ottawa_eqao_schools()
    write_geo('schools-ottawa.geojson', [
        {
            'type': 'Feature',
            'properties': {
                'n': s['name'], 'm': s.get('muni') or 'Ottawa',
                'e': round(s['eqao'], 1) if s.get('eqao') is not None else None,
                'v': round(s['valueAdd'], 1) if s.get('valueAdd') is not None else None,
                'f': 'French' in (s.get('lang') or ''), 'lvl': 'E', 'sys': 'ON'
            },
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in ott_elem
    ])

    van_elem = load_vancouver_elem_schools()
    write_geo('schools-vancouver.geojson', [
        {
            'type': 'Feature',
            'properties': {
                'n': s['name'], 'm': s['muni'],
                'e': s['eqao'], 'sc': s.get('fsaScore'),
                'f': 'French' in (s.get('lang') or ''), 'lvl': 'E', 'sys': 'BC'
            },
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in van_elem
    ])

    van_hs = load_vancouver_high_schools()
    write_geo('high-schools-vancouver.geojson', [
        {
            'type': 'Feature',
            'properties': {
                'n': s['name'], 'm': s['muni'], 'b': s['board'],
                'f': 'French' in (s.get('lang') or ''), 'sys': 'BC',
                'e': s['eqao'], 'c1': s['g9'], 'c2': s['osslt'], 'w': s.get('writers')
            },
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in van_hs
    ])

    cal_elem = load_calgary_elem_schools()
    write_geo('schools-calgary.geojson', [
        {
            'type': 'Feature',
            'properties': {
                'n': s['name'], 'm': 'Calgary',
                'e': s['eqao'], 'ex': s.get('excPct'),
                'f': 'French' in (s.get('lang') or ''), 'lvl': 'E', 'sys': 'AB'
            },
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in cal_elem
    ])

    cal_hs = load_calgary_high_schools()
    write_geo('high-schools-calgary.geojson', [
        {
            'type': 'Feature',
            'properties': {
                'n': s['name'], 'm': 'Calgary', 'b': s['board'],
                'f': 'French' in (s.get('lang') or ''), 'sys': 'AB',
                'e': s['eqao'], 'c1': s['g9'], 'c2': s['osslt'], 'w': s.get('writers')
            },
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in cal_hs
    ])

    mtl_hs = load_montreal_high_schools()
    write_geo('high-schools-montreal.geojson', [
        {
            'type': 'Feature',
            'properties': {'n': s['name'], 'm': s['muni'], 'b': s['board'], 'f': 'French' in (s.get('lang') or ''), 'sys': 'DIR'},
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in mtl_hs
    ])

    hfx_hs = load_halifax_high_schools()
    write_geo('high-schools-halifax.geojson', [
        {
            'type': 'Feature',
            'properties': {'n': s['name'], 'm': s['muni'], 'b': s['board'], 'f': False, 'sys': 'DIR'},
            'geometry': {'type': 'Point', 'coordinates': [round(s['lng'], 5), round(s['lat'], 5)]}
        } for s in hfx_hs
    ])


if __name__ == '__main__':
    build_transit_overlays()
    build_risk_corridors()
    build_schools_overlay()
