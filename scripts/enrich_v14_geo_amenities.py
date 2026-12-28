#!/usr/bin/env python3
"""
canlive v1.4 — Geographic Precision & Local Amenities Enrichment

Three stdlib-only pillars across all 708 areas / 6 Canadian metros:
  1. Non-GTA Rapid Transit Overlays (10 GeoJSON files from cached v13 GTFS ZIPs):
     data/overlays/transit-lines-{vancouver,montreal,calgary,ottawa,halifax}.geojson
     data/overlays/transit-stations-{vancouver,montreal,calgary,ottawa,halifax}.geojson
  2. Non-GTA Municipal & Regional Park Polygons:
     Replaces `green.publicParkPct: null` with polygon-derived parkland %/ha/count/names
     across Calgary, Ottawa, Halifax, Vancouver (full municipal + regional/provincial),
     and Montréal (full city + agglomeration grands parcs), keeping suburban/demerged
     jurisdictions without matching regional polygons as `null`.
  3. Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002):
     Spatially joins 118,837 Dissemination Blocks (8 CMAs) into all 708 polygons
     for DBPOP-weighted Grocery, Pharmacy, Healthcare, Childcare, Parks, Library,
     Transit, and Employment proximity scores + amenity-dense share.

Uses Python 3 stdlib only (with curl fallback for TLS 1.3 / macOS cert chains).
Caches raw downloads under scripts/raw/v14/ (gitignored).
"""

import csv
import io
import json
import math
import os
import re
import subprocess
import sys
import urllib.parse
import zipfile
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
V13_DIR = os.path.join(RAW_DIR, 'v13')
V14_DIR = os.path.join(RAW_DIR, 'v14')
DATA_DIR = os.path.join(ROOT, 'data')
OVERLAY_DIR = os.path.join(DATA_DIR, 'overlays')

EARTH_RADIUS_KM = 6371.0088
EXCLUDE_RE = re.compile(r'\b(cemetery|cemeteries|cimeti[èe]re|cimeti[èe]res|golf)\b', re.I)

METRO_DATA_PATHS = {
    'gta': 'data/gta-real.json',
    'vancouver': 'data/metros/vancouver-real.json',
    'montreal': 'data/metros/montreal-real.json',
    'calgary': 'data/metros/calgary-real.json',
    'ottawa': 'data/metros/ottawa-real.json',
    'halifax': 'data/metros/halifax-real.json',
}

METRO_GEO_PATHS = {
    'gta': 'data/gta-boundaries.geojson',
    'vancouver': 'data/metros/vancouver-boundaries.geojson',
    'montreal': 'data/metros/montreal-boundaries.geojson',
    'calgary': 'data/metros/calgary-boundaries.geojson',
    'ottawa': 'data/metros/ottawa-boundaries.geojson',
    'halifax': 'data/metros/halifax-boundaries.geojson',
}

TARGET_CMAS = {'535', '537', '532', '933', '462', '825', '505', '205'}

PMD_FIELDS = [
    ('grocery', 'prox_idx_grocery'),
    ('pharmacy', 'prox_idx_pharma'),
    ('healthcare', 'prox_idx_health'),
    ('childcare', 'prox_idx_childcare'),
    ('parks', 'prox_idx_parks'),
    ('library', 'prox_idx_lib'),
    ('transit', 'prox_idx_transit'),
    ('employment', 'prox_idx_emp'),
]

# Log-anchored scaling parameters: score = round(100 * min(1, log1p(val * k) / log1p(cap * k)))
# Calibrated to ~P98 of the 708-area Pan-Canadian distribution (logged on run).
PMD_LOG_K = 40.0
DEFAULT_PMD_CAPS = {
    'grocery': 0.16,
    'pharmacy': 0.15,
    'healthcare': 0.09,
    'childcare': 0.14,
    'parks': 0.16,
    'library': 0.08,
    'transit': 0.16,
    'employment': 0.20,
}

PARK_URLS = {
    'vancouver_city': (
        'parks_vancouver_city.geojson',
        'https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/parks-polygon-representation/exports/geojson',
        'direct',
    ),
    'metro_vancouver': (
        'parks_metro_vancouver.geojson',
        'https://services6.arcgis.com/56eqCzQ5SZhBaDST/arcgis/rest/services/Regional_Parks_Boundaries/FeatureServer/11/query',
        'arcgis',
    ),
    'bc_parks': (
        'parks_bc_lower_mainland.geojson',
        'https://openmaps.gov.bc.ca/geo/pub/WHSE_TANTALIS.TA_PARK_ECORES_PA_SVW/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=pub:WHSE_TANTALIS.TA_PARK_ECORES_PA_SVW&outputFormat=json&bbox=-123.5,49.0,-122.4,49.55,EPSG:4326',
        'direct',
    ),
    'montreal': (
        'parks_montreal.geojson',
        'https://donnees.montreal.ca/dataset/2e9e4d2f-173a-4c3d-a5e3-565d79baa27d/resource/35796624-15df-4503-a569-797665f8768e/download/espace_vert.json',
        'direct',
    ),
    'calgary': (
        'parks_calgary.geojson',
        'https://data.calgary.ca/resource/kami-qbfh.geojson?$limit=5000',
        'direct',
    ),
    'ottawa': (
        'parks_ottawa.geojson',
        'https://maps.ottawa.ca/arcgis/rest/services/Parks_Inventory/MapServer/24/query',
        'arcgis',
    ),
    'halifax': (
        'parks_halifax.geojson',
        'https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/HRM_Parks_2/FeatureServer/0/query',
        'arcgis',
    ),
}

ARCGIS_OUT_FIELDS = {
    'metro_vancouver': '*',
    'ottawa': 'OBJECTID,NAME,PARK_TYPE',
    'halifax': 'OBJECTID,PARK_NAME,PARK_TYPE,HECTARES',
}

PMD_URL = 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/2020001/csv/pmd-eng.zip'


# ---------------------------------------------------------------------------
# Geometry & scaling helpers (pure stdlib, unit-tested in test_etl_helpers.py)
# ---------------------------------------------------------------------------

def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * EARTH_RADIUS_KM * math.asin(math.sqrt(min(1.0, a)))


def _perp_dist(pt, a, b):
    x, y = pt[0], pt[1]
    x1, y1 = a[0], a[1]
    x2, y2 = b[0], b[1]
    dx, dy = x2 - x1, y2 - y1
    if dx == 0.0 and dy == 0.0:
        return math.hypot(x - x1, y - y1)
    t = ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))


def douglas_peucker(coords, epsilon=0.0004):
    """Iterative Douglas-Peucker line simplification."""
    if len(coords) <= 2:
        return list(coords)
    keep = [False] * len(coords)
    keep[0] = True
    keep[-1] = True
    stack = [(0, len(coords) - 1)]
    while stack:
        start, end = stack.pop()
        if end - start <= 1:
            continue
        max_d = -1.0
        max_i = start
        a, b = coords[start], coords[end]
        for i in range(start + 1, end):
            d = _perp_dist(coords[i], a, b)
            if d > max_d:
                max_d = d
                max_i = i
        if max_d > epsilon:
            keep[max_i] = True
            stack.append((start, max_i))
            stack.append((max_i, end))
    return [pt for pt, k in zip(coords, keep) if k]


def ring_area_ha(ring):
    """Unsigned planar-projected area in hectares using cosine-latitude projection."""
    if not ring or len(ring) < 3:
        return 0.0
    lat0 = sum(p[1] for p in ring) / len(ring)
    cos_lat = math.cos(math.radians(lat0))
    deg_to_km = math.pi * EARTH_RADIUS_KM / 180.0
    kx = deg_to_km * cos_lat
    ky = deg_to_km
    area2 = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i][0] * kx, ring[i][1] * ky
        x2, y2 = ring[(i + 1) % n][0] * kx, ring[(i + 1) % n][1] * ky
        area2 += x1 * y2 - x2 * y1
    km2 = abs(area2) * 0.5
    return km2 * 100.0


def geometry_area_ha(geom):
    """Compute net area in hectares for GeoJSON Polygon or MultiPolygon (outer minus holes)."""
    if not geom:
        return 0.0
    gtype = geom.get('type')
    coords = geom.get('coordinates') or []
    if gtype == 'Polygon':
        if not coords:
            return 0.0
        outer = ring_area_ha(coords[0])
        holes = sum(ring_area_ha(h) for h in coords[1:])
        return max(0.0, outer - holes)
    if gtype == 'MultiPolygon':
        total = 0.0
        for poly in coords:
            if not poly:
                continue
            outer = ring_area_ha(poly[0])
            holes = sum(ring_area_ha(h) for h in poly[1:])
            total += max(0.0, outer - holes)
        return total
    return 0.0


def ring_bbox(ring):
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def point_in_ring(lon, lat, ring):
    inside = False
    n = len(ring)
    j = n - 1
    for i in range(n):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if ((yi > lat) != (yj > lat)):
            x_int = (xj - xi) * (lat - yi) / ((yj - yi) or 1e-15) + xi
            if lon < x_int:
                inside = not inside
        j = i
    return inside


def point_in_poly_coords(lon, lat, poly_coords):
    if not poly_coords or not point_in_ring(lon, lat, poly_coords[0]):
        return False
    for hole in poly_coords[1:]:
        if point_in_ring(lon, lat, hole):
            return False
    return True


def point_in_geom(lon, lat, geom_parts):
    """geom_parts: list of (bbox, poly_coords) tuples."""
    for (minx, miny, maxx, maxy), poly in geom_parts:
        if minx <= lon <= maxx and miny <= lat <= maxy:
            if point_in_poly_coords(lon, lat, poly):
                return True
    return False


def geom_to_parts(geom):
    parts = []
    if not geom:
        return parts
    gtype = geom.get('type')
    coords = geom.get('coordinates') or []
    if gtype == 'Polygon' and coords:
        parts.append((ring_bbox(coords[0]), coords))
    elif gtype == 'MultiPolygon':
        for poly in coords:
            if poly:
                parts.append((ring_bbox(poly[0]), poly))
    return parts


def ring_centroid(ring):
    """Area-weighted ring centroid, falling back to vertex mean if degenerate."""
    if not ring:
        return (0.0, 0.0)
    n = len(ring)
    area2 = 0.0
    cx = 0.0
    cy = 0.0
    for i in range(n):
        x1, y1 = ring[i][0], ring[i][1]
        x2, y2 = ring[(i + 1) % n][0], ring[(i + 1) % n][1]
        cross = x1 * y2 - x2 * y1
        area2 += cross
        cx += (x1 + x2) * cross
        cy += (y1 + y2) * cross
    if abs(area2) > 1e-12:
        return (cx / (3.0 * area2), cy / (3.0 * area2))
    return (sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n)


def geom_centroid(geom_parts):
    """Area-weighted centroid across Polygon/MultiPolygon parts."""
    tot_w = 0.0
    sx = 0.0
    sy = 0.0
    for _bbox, poly in geom_parts:
        w = max(0.0, ring_area_ha(poly[0]))
        cx, cy = ring_centroid(poly[0])
        if w > 0:
            sx += cx * w
            sy += cy * w
            tot_w += w
    if tot_w > 0:
        return (sx / tot_w, sy / tot_w)
    if geom_parts and geom_parts[0][1][0]:
        return ring_centroid(geom_parts[0][1][0])
    return (0.0, 0.0)


def scale_pmd_score(val, cap, k=PMD_LOG_K):
    """Log-anchored [0, 100] score for a raw StatCan PMD proximity index."""
    if val is None or cap is None or cap <= 0:
        return None
    if val <= 0:
        return 0
    denom = math.log1p(cap * k)
    if denom <= 0:
        return 0
    return int(round(100.0 * min(1.0, math.log1p(val * k) / denom)))


def quantile(sorted_vals, q):
    if not sorted_vals:
        return 0.0
    pos = (len(sorted_vals) - 1) * q
    lo = int(math.floor(pos))
    hi = min(len(sorted_vals) - 1, lo + 1)
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


# ---------------------------------------------------------------------------
# Spatial index over metro area boundary polygons
# ---------------------------------------------------------------------------

class AreaSpatialIndex:
    def __init__(self, geo_fc, cell_deg=0.05):
        self.cell_deg = cell_deg
        self.areas = {}
        self.grid = defaultdict(list)
        self.centroids = {}
        for ft in geo_fc.get('features', []):
            aid = (ft.get('properties') or {}).get('id')
            if not aid:
                continue
            parts = geom_to_parts(ft.get('geometry'))
            if not parts:
                continue
            self.areas[aid] = parts
            self.centroids[aid] = geom_centroid(parts)
            for (minx, miny, maxx, maxy), _poly in parts:
                ix0 = int(math.floor(minx / cell_deg))
                ix1 = int(math.floor(maxx / cell_deg))
                iy0 = int(math.floor(miny / cell_deg))
                iy1 = int(math.floor(maxy / cell_deg))
                for ix in range(ix0, ix1 + 1):
                    for iy in range(iy0, iy1 + 1):
                        self.grid[(ix, iy)].append(aid)

    def find(self, lon, lat):
        key = (int(math.floor(lon / self.cell_deg)), int(math.floor(lat / self.cell_deg)))
        seen = set()
        for aid in self.grid.get(key, ()):
            if aid in seen:
                continue
            seen.add(aid)
            if point_in_geom(lon, lat, self.areas[aid]):
                return aid
        return None

    def nearest_within(self, lon, lat, max_km=0.15):
        best_id = None
        best_d = max_km
        for aid, (clon, clat) in self.centroids.items():
            d = haversine_km(lat, lon, clat, clon)
            if d < best_d:
                best_d = d
                best_id = aid
        return best_id


# ---------------------------------------------------------------------------
# Download helpers (curl -sSL for TLS 1.3 & macOS cert chain compatibility)
# ---------------------------------------------------------------------------

def curl_download_file(url, dest, timeout=180):
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.tmp'
    cmd = ['curl', '-sSL', '--fail', '--max-time', str(timeout), '-A', 'canlive-v14/1.0', '-o', tmp, url]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise RuntimeError(f'curl failed ({proc.returncode}) for {url}: {proc.stderr.strip()[:240]}')
    os.replace(tmp, dest)
    return os.path.getsize(dest)


def curl_get_json(url, timeout=120):
    cmd = ['curl', '-sSL', '--fail', '--max-time', str(timeout), '-A', 'canlive-v14/1.0', url]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f'curl failed ({proc.returncode}) for {url}: {proc.stderr.decode("utf-8","ignore")[:240]}')
    return json.loads(proc.stdout.decode('utf-8'))


def fetch_arcgis_geojson_paginated(base_url, out_fields, dest, page_size=1000):
    features = []
    offset = 0
    while True:
        params = urllib.parse.urlencode({
            'where': '1=1',
            'outFields': out_fields,
            'outSR': '4326',
            'f': 'geojson',
            'resultRecordCount': str(page_size),
            'resultOffset': str(offset),
        })
        url = f'{base_url}?{params}'
        page = curl_get_json(url, timeout=120)
        if 'error' in page:
            raise RuntimeError(f'ArcGIS error at {url}: {page["error"]}')
        batch = page.get('features') or []
        features.extend(batch)
        if not batch:
            break
        exceeded = bool(page.get('exceededTransferLimit') or (page.get('properties') or {}).get('exceededTransferLimit'))
        if not exceeded and len(batch) < page_size:
            break
        offset += len(batch)
        if offset > 50000:
            break
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, 'w', encoding='utf-8') as f:
        json.dump({'type': 'FeatureCollection', 'features': features}, f, separators=(',', ':'))
    return len(features)


def ensure_v14_downloads():
    os.makedirs(V14_DIR, exist_ok=True)
    pmd_dest = os.path.join(V14_DIR, 'pmd-eng.zip')
    if not os.path.isfile(pmd_dest) or os.path.getsize(pmd_dest) < 1_000_000:
        print(f'Downloading StatCan PMD -> {pmd_dest} ...')
        sz = curl_download_file(PMD_URL, pmd_dest, timeout=180)
        print(f'  saved {sz / (1024 * 1024):.2f} MB')
    else:
        print(f'  [cached] pmd-eng.zip ({os.path.getsize(pmd_dest) / (1024 * 1024):.2f} MB)')

    for key, (fname, url, mode) in PARK_URLS.items():
        dest = os.path.join(V14_DIR, fname)
        if os.path.isfile(dest) and os.path.getsize(dest) > 1000:
            print(f'  [cached] {fname} ({os.path.getsize(dest) / 1024:.1f} KB)')
            continue
        print(f'Downloading parks [{key}] -> {fname} ...')
        if mode == 'arcgis':
            cnt = fetch_arcgis_geojson_paginated(url, ARCGIS_OUT_FIELDS[key], dest)
            print(f'  saved {cnt} features ({os.path.getsize(dest) / 1024:.1f} KB)')
        else:
            sz = curl_download_file(url, dest, timeout=180)
            print(f'  saved {sz / 1024:.1f} KB')


# ---------------------------------------------------------------------------
# Pillar 1: Non-GTA Rapid Transit Overlays from cached v13 GTFS
# ---------------------------------------------------------------------------

def _norm_color(raw, fallback):
    s = (raw or '').strip().lstrip('#')
    if re.fullmatch(r'[0-9A-Fa-f]{6}', s):
        return '#' + s.upper()
    return fallback


def _norm_name(name):
    return re.sub(r'\s+', ' ', (name or '').strip()).lower()


def _extract_gtfs_rapid_transit(zip_path, route_matcher, station_filter=None):
    """
    route_matcher(row) -> (mode, line_name, color_hex) or None.
    station_filter(stop_name, mode) -> bool (optional).
    Returns (line_features, station_features).
    """
    with zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                m = route_matcher(r)
                if m is not None:
                    routes[r['route_id'].strip()] = m

        if not routes:
            return [], []

        # Map trips -> route_id, collect candidate shape_ids per (route_id, direction_id)
        trip_to_route = {}
        route_dir_shapes = defaultdict(lambda: defaultdict(int))
        with z.open('trips.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                rid = r.get('route_id', '').strip()
                if rid not in routes:
                    continue
                tid = r.get('trip_id', '').strip()
                trip_to_route[tid] = rid
                sid = r.get('shape_id', '').strip()
                did = r.get('direction_id', '').strip() or '0'
                if sid:
                    route_dir_shapes[(rid, did)][sid] += 1

        # Pick top shape per route (group by logical line_name+mode so duplicate route_ids don't spam)
        wanted_shapes = set()
        for (_rid, _did), counts in route_dir_shapes.items():
            # take most frequent shape
            top_sid = max(counts.items(), key=lambda kv: kv[1])[0]
            wanted_shapes.add(top_sid)

        shapes_pts = defaultdict(list)
        if 'shapes.txt' in names and wanted_shapes:
            with z.open('shapes.txt') as f:
                for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                    sid = r.get('shape_id', '').strip()
                    if sid not in wanted_shapes:
                        continue
                    try:
                        seq = int(r['shape_pt_sequence'])
                        lat = float(r['shape_pt_lat'])
                        lon = float(r['shape_pt_lon'])
                        shapes_pts[sid].append((seq, lon, lat))
                    except (KeyError, ValueError):
                        continue

        # Select the single longest shape per (mode, line_name, direction_id) — or keep both only if endpoints differ
        best_line_shapes = {}
        for (rid, did), counts in route_dir_shapes.items():
            mode, line_name, color = routes[rid]
            top_sid = max(counts.items(), key=lambda kv: kv[1])[0]
            pts = shapes_pts.get(top_sid)
            if not pts or len(pts) < 2:
                continue
            pts.sort(key=lambda t: t[0])
            coords = [[lon, lat] for _s, lon, lat in pts]
            # Calculate polyline length
            length = sum(haversine_km(coords[i][1], coords[i][0], coords[i + 1][1], coords[i + 1][0]) for i in range(len(coords) - 1))
            key = (mode, line_name)
            prev = best_line_shapes.get(key)
            if prev is None or length > prev[0]:
                best_line_shapes[key] = (length, color, coords)

        line_features = []
        for (mode, line_name), (_length, color, coords) in sorted(best_line_shapes.items()):
            simp = douglas_peucker(coords, epsilon=0.0004)
            if len(simp) < 2:
                continue
            rounded = [[round(x, 4), round(y, 4)] for x, y in simp]
            line_features.append({
                'type': 'Feature',
                'properties': {'name': line_name, 'mode': mode, 'color': color},
                'geometry': {'type': 'LineString', 'coordinates': rounded},
            })

        # Stops used by matched trips
        stop_to_lines = defaultdict(set)
        # Keep at most 15 trips per route to stay fast while still covering every stop
        trips_per_route = defaultdict(int)
        sampled_trips = {}
        for tid, rid in trip_to_route.items():
            if trips_per_route[rid] < 25:
                sampled_trips[tid] = rid
                trips_per_route[rid] += 1

        with z.open('stop_times.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                tid = r.get('trip_id', '').strip()
                rid = sampled_trips.get(tid)
                if not rid:
                    continue
                sid = r.get('stop_id', '').strip()
                if sid:
                    stop_to_lines[sid].add(rid)

        stops_meta = {}
        with z.open('stops.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                sid = r.get('stop_id', '').strip()
                try:
                    lat = float(r['stop_lat'])
                    lon = float(r['stop_lon'])
                except (KeyError, ValueError):
                    continue
                stops_meta[sid] = {
                    'name': (r.get('stop_name') or '').strip(),
                    'lat': lat,
                    'lon': lon,
                    'parent': (r.get('parent_station') or '').strip(),
                }

        # Deduplicate stations by parent_station or normalized name + 120m proximity per line
        station_entries = []
        seen_parent_line = set()
        seen_coords_line = defaultdict(list)

        for sid, rids in sorted(stop_to_lines.items()):
            meta = stops_meta.get(sid)
            if not meta or not meta['name']:
                continue
            lat, lon, name, parent = meta['lat'], meta['lon'], meta['name'], meta['parent']
            # Use parent station coords/name if available
            if parent and parent in stops_meta:
                pm = stops_meta[parent]
                lat, lon = pm['lat'], pm['lon']
                name = pm['name'] or name

            for rid in sorted(rids):
                mode, line_name, color = routes[rid]
                if station_filter is not None and not station_filter(name, mode):
                    continue
                # Clean noisy platform suffixes
                clean_name = re.sub(r'\s+(Platform|Bay|Track|Quai|NB|SB|EB|WB)\b.*$', '', name, flags=re.I).strip()
                clean_name = re.sub(r'\s*@\s*.*$', '', clean_name).strip() if mode in ('SkyTrain', 'STM Métro', 'CTrain', 'O-Train') else clean_name
                if not clean_name:
                    clean_name = name
                pkey = (parent or _norm_name(clean_name), line_name)
                if parent and pkey in seen_parent_line:
                    continue
                # Check proximity dedup (120m for rail/metro/ferry, 280m for corridor bus hubs)
                dedup_km = 0.28 if mode == 'Corridor Bus' else 0.12
                too_close = False
                for (elat, elon) in seen_coords_line[(mode, line_name)]:
                    if haversine_km(lat, lon, elat, elon) < dedup_km:
                        too_close = True
                        break
                if too_close:
                    continue
                if parent:
                    seen_parent_line.add(pkey)
                seen_coords_line[(mode, line_name)].append((lat, lon))
                station_entries.append({
                    'type': 'Feature',
                    'properties': {'name': clean_name, 'mode': mode, 'line': line_name, 'color': color},
                    'geometry': {'type': 'Point', 'coordinates': [round(lon, 4), round(lat, 4)]},
                })

        return line_features, station_entries


def build_non_gta_transit_overlays():
    os.makedirs(OVERLAY_DIR, exist_ok=True)
    results = {}

    # 1. Vancouver (TransLink: SkyTrain, WCE, SeaBus)
    def van_match(r):
        rt = (r.get('route_type') or '').strip()
        long_n = (r.get('route_long_name') or '').strip()
        if rt == '1':
            default_col = '#005DAA' if 'Expo' in long_n else ('#FFCC00' if 'Millennium' in long_n else '#009AC8')
            return ('SkyTrain', long_n or 'SkyTrain', _norm_color(r.get('route_color'), default_col))
        if rt == '2':
            return ('Commuter Rail', long_n or 'West Coast Express', '#7C3AED')
        if rt == '4':
            return ('SeaBus', long_n or 'SeaBus', '#0F766E')
        return None

    v_lines, v_stns = _extract_gtfs_rapid_transit(os.path.join(V13_DIR, 'gtfs_translink.zip'), van_match)
    results['vancouver'] = (v_lines, v_stns)

    # 2. Montréal (STM Métro + exo Commuter Rail)
    def stm_match(r):
        if (r.get('route_type') or '').strip() == '1':
            long_n = (r.get('route_long_name') or '').strip()
            short_n = (r.get('route_short_name') or '').strip()
            fb = {'1': '#008E4F', '2': '#F58220', '4': '#FFD100', '5': '#0082C9'}.get(short_n, '#008E4F')
            return ('STM Métro', long_n or f'Métro {short_n}', _norm_color(r.get('route_color'), fb))
        return None

    def exo_match(r):
        if (r.get('route_type') or '').strip() == '2':
            long_n = (r.get('route_long_name') or '').strip()
            return ('exo Rail', long_n or r.get('route_short_name', 'exo'), _norm_color(r.get('route_color'), '#15803D'))
        return None

    m_lines1, m_stns1 = _extract_gtfs_rapid_transit(os.path.join(V13_DIR, 'gtfs_stm.zip'), stm_match)
    m_lines2, m_stns2 = _extract_gtfs_rapid_transit(os.path.join(V13_DIR, 'gtfs_exo.zip'), exo_match)
    results['montreal'] = (m_lines1 + m_lines2, m_stns1 + m_stns2)

    # 3. Calgary (CTrain Red/Blue)
    def cal_match(r):
        if (r.get('route_type') or '').strip() == '0':
            sn = (r.get('route_short_name') or '').strip()
            if sn == '201':
                return ('CTrain', 'Red Line (201)', '#DC2626')
            if sn == '202':
                return ('CTrain', 'Blue Line (202)', '#2563EB')
            return ('CTrain', (r.get('route_long_name') or sn).strip(), _norm_color(r.get('route_color'), '#DC2626'))
        return None

    c_lines, c_stns = _extract_gtfs_rapid_transit(os.path.join(V13_DIR, 'gtfs_calgary.zip'), cal_match)
    results['calgary'] = (c_lines, c_stns)

    # 4. Ottawa (O-Train Lines 1, 2, 4)
    def ott_match(r):
        if (r.get('route_type') or '').strip() == '0':
            sn = (r.get('route_short_name') or '').strip()
            ln = (r.get('route_long_name') or '').strip()
            fb = {'1': '#DC2626', '2': '#15803D', '4': '#0284C7'}.get(sn, '#DC2626')
            return ('O-Train', f'Line {sn}: {ln}' if ln else f'Line {sn}', _norm_color(r.get('route_color'), fb))
        return None

    o_lines, o_stns = _extract_gtfs_rapid_transit(os.path.join(V13_DIR, 'gtfs_octranspo.zip'), ott_match)
    results['ottawa'] = (o_lines, o_stns)

    # 5. Halifax (Ferry + Corridor Bus routes 1,2,3,4,8,9A,9B,10)
    hfx_corridors = {'1', '2', '3', '4', '8', '9A', '9B', '10'}

    def hfx_match(r):
        rt = (r.get('route_type') or '').strip()
        sn = (r.get('route_short_name') or '').strip()
        ln = (r.get('route_long_name') or '').strip()
        if rt == '4':
            return ('Ferry', ln or sn, '#0F766E')
        if rt == '3' and sn in hfx_corridors:
            return ('Corridor Bus', f'Route {sn} {ln}'.strip(), '#C84B31')
        return None

    hub_re = re.compile(r'\b(Terminal|Ferry|Bridge Terminal|Mumford|Micmac|Lacewood|Penhorn|Scotia|Dalhousie|Saint Mary|Hospital|Centre|Dartmouth|Cobequid|Sackville)\b', re.I)

    def hfx_station_filter(stop_name, mode):
        if mode == 'Ferry':
            return True
        return bool(hub_re.search(stop_name))

    h_lines, h_stns = _extract_gtfs_rapid_transit(
        os.path.join(V13_DIR, 'gtfs_halifax.zip'),
        hfx_match,
        station_filter=hfx_station_filter,
    )
    # Deduplicate Halifax corridor bus hub dots across routes within 250m and cap cleanly
    h_stns_dedup = []
    for ft in h_stns:
        lon, lat = ft['geometry']['coordinates']
        is_ferry = ft['properties']['mode'] == 'Ferry'
        if not is_ferry:
            if any(
                haversine_km(lat, lon, x['geometry']['coordinates'][1], x['geometry']['coordinates'][0]) < 0.35
                for x in h_stns_dedup
            ):
                continue
        h_stns_dedup.append(ft)
    # Keep all ferries + up to 42 major corridor hubs
    ferry_pts = [x for x in h_stns_dedup if x['properties']['mode'] == 'Ferry']
    bus_pts = [x for x in h_stns_dedup if x['properties']['mode'] != 'Ferry'][:42]
    results['halifax'] = (h_lines, ferry_pts + bus_pts)

    print('\n=== Pillar 1: Non-GTA Rapid Transit Overlays ===')
    total_raw = 0
    for metro_id, (lines, stns) in results.items():
        l_path = os.path.join(OVERLAY_DIR, f'transit-lines-{metro_id}.geojson')
        s_path = os.path.join(OVERLAY_DIR, f'transit-stations-{metro_id}.geojson')
        with open(l_path, 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': lines}, f, separators=(',', ':'))
        with open(s_path, 'w', encoding='utf-8') as f:
            json.dump({'type': 'FeatureCollection', 'features': stns}, f, separators=(',', ':'))
        l_kb = os.path.getsize(l_path) / 1024
        s_kb = os.path.getsize(s_path) / 1024
        total_raw += l_kb + s_kb
        print(f'  {metro_id:<10}: lines={len(lines):2d} ({l_kb:5.1f} KB) | stations={len(stns):3d} ({s_kb:5.1f} KB)')
    print(f'  Total 10 overlays raw size: {total_raw:.1f} KB')
    return results


# ---------------------------------------------------------------------------
# Pillar 2: Non-GTA Municipal & Regional Park Polygons
# ---------------------------------------------------------------------------

def _assign_park_to_areas(geom_parts, area_ha, name, idx, stats, grid_n=16):
    if area_ha <= 0.01:
        return
    if area_ha <= 25.0:
        clon, clat = geom_centroid(geom_parts)
        aid = idx.find(clon, clat) or idx.nearest_within(clon, clat, max_km=0.15)
        if aid:
            st = stats[aid]
            st['ha'] += area_ha
            st['count'] += 1
            if name:
                st['parks'][name] = st['parks'].get(name, 0.0) + area_ha
        return

    # Large park (> 25 ha): distribute proportionally across enclosing polygons via sample grid
    minx = min(b[0] for b, _ in geom_parts)
    miny = min(b[1] for b, _ in geom_parts)
    maxx = max(b[2] for b, _ in geom_parts)
    maxy = max(b[3] for b, _ in geom_parts)
    dx = (maxx - minx) / grid_n
    dy = (maxy - miny) / grid_n
    if dx <= 0 or dy <= 0:
        return

    hits = defaultdict(int)
    park_pts = 0
    for ix in range(grid_n):
        lon = minx + (ix + 0.5) * dx
        for iy in range(grid_n):
            lat = miny + (iy + 0.5) * dy
            if point_in_geom(lon, lat, geom_parts):
                park_pts += 1
                aid = idx.find(lon, lat)
                if aid:
                    hits[aid] += 1

    if not hits:
        clon, clat = geom_centroid(geom_parts)
        aid = idx.find(clon, clat) or idx.nearest_within(clon, clat, max_km=0.15)
        if aid:
            hits[aid] = 1
            park_pts = max(1, park_pts)

    if park_pts == 0 or not hits:
        return
    for aid, hcount in hits.items():
        share_ha = area_ha * (hcount / park_pts)
        st = stats[aid]
        st['ha'] += share_ha
        st['count'] += 1
        if name:
            st['parks'][name] = st['parks'].get(name, 0.0) + share_ha


def _load_geojson(fname):
    with open(os.path.join(V14_DIR, fname), 'r', encoding='utf-8') as f:
        return json.load(f)


def _accumulate_parks(features, idx, stats, name_fn, keep_fn):
    used = 0
    for ft in features:
        props = ft.get('properties') or {}
        geom = ft.get('geometry')
        if not geom:
            continue
        if not keep_fn(props):
            continue
        name = (name_fn(props) or '').strip()
        # Exclude cemeteries & golf courses across all feeds
        combined = name + ' ' + ' '.join(str(props.get(k) or '') for k in ('PARK_TYPE', 'TYPO1', 'TYPO2', 'type_description', 'minortype', 'classification', 'PROTECTED_LANDS_DESIGNATION'))
        if EXCLUDE_RE.search(combined):
            continue
        parts = geom_to_parts(geom)
        if not parts:
            continue
        area_ha = geometry_area_ha(geom)
        if area_ha <= 0.01:
            continue
        _assign_park_to_areas(parts, area_ha, name, idx, stats)
        used += 1
    return used


def enrich_non_gta_parks():
    print('\n=== Pillar 2: Non-GTA Municipal & Regional Park Polygons ===')
    summary = {}

    specs = [
        {
            'metro': 'vancouver',
            'feeds': [
                ('parks_vancouver_city.geojson',
                 lambda p: p.get('park_name'),
                 lambda p: True),
                ('parks_metro_vancouver.geojson',
                 lambda p: p.get('parkname') or p.get('parkshortname') or p.get('PARK_NAME') or p.get('NAME'),
                 lambda p: True),
                ('parks_bc_lower_mainland.geojson',
                 lambda p: p.get('PROTECTED_LANDS_NAME'),
                 lambda p: 'ECOLOGICAL RESERVE' not in str(p.get('PROTECTED_LANDS_DESIGNATION') or '').upper()),
            ],
            'full_jurisdiction': lambda n: n.get('municipality') == 'Vancouver',
            'full_label': 'City of Vancouver Parks + Metro Vancouver Regional + BC Parks',
            'partial_label': 'Metro Vancouver Regional Parks + BC Parks (regional/provincial only; local municipal GIS pending)',
        },
        {
            'metro': 'montreal',
            'feeds': [
                ('parks_montreal.geojson',
                 lambda p: p.get('Nom'),
                 lambda p: str(p.get('COMPETENCE') or '').strip().lower() != 'privé'
                           and str(p.get('PROPRIETE') or '').strip().lower() != 'privé'),
            ],
            'full_jurisdiction': lambda n: n.get('geoLevel') == 'Borough',
            'full_label': 'Ville de Montréal Grands parcs, parcs d\'arrondissements & espaces publics',
            'partial_label': 'Agglomération de Montréal Grands parcs (regional parks only; local municipal GIS pending)',
        },
        {
            'metro': 'calgary',
            'feeds': [
                ('parks_calgary.geojson',
                 lambda p: p.get('site_name'),
                 lambda p: str(p.get('life_cycle_status') or '').strip().upper() != 'RETIRED'),
            ],
            'full_jurisdiction': lambda n: True,
            'full_label': 'City of Calgary Parks Sites (kami-qbfh)',
            'partial_label': 'City of Calgary Parks Sites (kami-qbfh)',
        },
        {
            'metro': 'ottawa',
            'feeds': [
                ('parks_ottawa.geojson',
                 lambda p: p.get('NAME'),
                 lambda p: True),
            ],
            'full_jurisdiction': lambda n: True,
            'full_label': 'City of Ottawa Parks & Greenspace (Parks_Inventory)',
            'partial_label': 'City of Ottawa Parks & Greenspace (Parks_Inventory)',
        },
        {
            'metro': 'halifax',
            'feeds': [
                ('parks_halifax.geojson',
                 lambda p: p.get('PARK_NAME'),
                 lambda p: True),
            ],
            'full_jurisdiction': lambda n: True,
            'full_label': 'HRM Parks Polygon Layer (HRM_Parks_2)',
            'partial_label': 'HRM Parks Polygon Layer (HRM_Parks_2)',
        },
    ]

    for spec in specs:
        metro = spec['metro']
        data_path = os.path.join(ROOT, METRO_DATA_PATHS[metro])
        geo_path = os.path.join(ROOT, METRO_GEO_PATHS[metro])
        with open(data_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        with open(geo_path, 'r', encoding='utf-8') as f:
            geo = json.load(f)

        idx = AreaSpatialIndex(geo)
        stats = defaultdict(lambda: {'ha': 0.0, 'count': 0, 'parks': {}})
        total_used = 0
        for fname, name_fn, keep_fn in spec['feeds']:
            fc = _load_geojson(fname)
            used = _accumulate_parks(fc.get('features') or [], idx, stats, name_fn, keep_fn)
            total_used += used

        populated = 0
        kept_null = 0
        for n in data['neighbourhoods']:
            aid = n['id']
            st = stats.get(aid)
            is_full = spec['full_jurisdiction'](n)
            area_km2 = float(n.get('areaKm2') or 0) or 1.0
            if is_full:
                ha = round(st['ha'], 1) if st else 0.0
                pct = min(95.0, round((ha / (area_km2 * 100.0)) * 100.0, 1)) if area_km2 > 0 else 0.0
                cnt = st['count'] if st else 0
                top = [name for name, _a in sorted(st['parks'].items(), key=lambda kv: -kv[1])[:3]] if st else []
                n['green'] = {
                    'sourceLevel': spec['full_label'],
                    'publicParkPct': pct,
                    'publicParkHa': ha,
                    'parkCount': cnt,
                    'majorParks': top,
                }
                populated += 1
            else:
                if st and st['count'] > 0 and st['ha'] >= 1.0:
                    ha = round(st['ha'], 1)
                    pct = min(95.0, round((ha / (area_km2 * 100.0)) * 100.0, 1))
                    top = [name for name, _a in sorted(st['parks'].items(), key=lambda kv: -kv[1])[:3]]
                    n['green'] = {
                        'sourceLevel': spec['partial_label'],
                        'publicParkPct': pct,
                        'publicParkHa': ha,
                        'parkCount': st['count'],
                        'majorParks': top,
                    }
                    populated += 1
                else:
                    n['green'] = {
                        'sourceLevel': 'Municipal GIS Park Feed Pending (Neutral)',
                        'publicParkPct': None,
                        'publicParkHa': 0,
                        'parkCount': 0,
                        'majorParks': [],
                    }
                    kept_null += 1

        with open(data_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, separators=(',', ':'))

        pcts = [n['green']['publicParkPct'] for n in data['neighbourhoods'] if n['green']['publicParkPct'] is not None]
        sp = sorted(pcts)
        summary[metro] = {'populated': populated, 'null': kept_null, 'parks_used': total_used}
        print(
            f'  {metro:<10}: parks_used={total_used:4d} | populated={populated:3d}/{len(data["neighbourhoods"]):3d} '
            f'| null={kept_null:2d} | park% P50={quantile(sp, 0.5):.1f}% P90={quantile(sp, 0.9):.1f}% max={max(sp):.1f}%'
        )
    return summary


# ---------------------------------------------------------------------------
# Pillar 3: StatCan PMD Population-Weighted Local Amenities (All 708 Areas)
# ---------------------------------------------------------------------------

def _parse_float(s):
    if s is None:
        return None
    s = s.strip()
    if not s or s in ('..', '...', 'x', 'X', 'F', 'NA'):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def enrich_statcan_pmd():
    print('\n=== Pillar 3: StatCan PMD Population-Weighted Local Amenities ===')
    pmd_zip = os.path.join(V14_DIR, 'pmd-eng.zip')

    # Load all 6 metro spatial indices
    metro_data = {}
    metro_idx = {}
    for metro, dpath in METRO_DATA_PATHS.items():
        with open(os.path.join(ROOT, dpath), 'r', encoding='utf-8') as f:
            metro_data[metro] = json.load(f)
        with open(os.path.join(ROOT, METRO_GEO_PATHS[metro]), 'r', encoding='utf-8') as f:
            metro_idx[metro] = AreaSpatialIndex(json.load(f))

    cma_to_metros = {
        '535': ['gta'],
        '537': ['gta'],
        '532': ['gta'],
        '933': ['vancouver'],
        '462': ['montreal'],
        '825': ['calgary'],
        '505': ['ottawa'],
        '205': ['halifax'],
    }

    # Accumulate DBPOP-weighted sums per (metro, area_id)
    area_acc = {}
    metro_dbs = defaultdict(list)  # for tiny polygons missing inside DBs

    matched_dbs = 0
    total_cma_dbs = 0

    with zipfile.ZipFile(pmd_zip) as z:
        with z.open('PMD-en/PMD-en.csv') as f:
            reader = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            for row in reader:
                cma = (row.get('CMAUID') or '').strip()
                if cma not in TARGET_CMAS:
                    continue
                total_cma_dbs += 1
                lon = _parse_float(row.get('lon'))
                lat = _parse_float(row.get('lat'))
                if lon is None or lat is None:
                    continue
                pop_raw = _parse_float(row.get('DBPOP'))
                w = max(1.0, pop_raw) if pop_raw is not None else 1.0
                vals = {key: _parse_float(row.get(col)) for key, col in PMD_FIELDS}
                dense = 1.0 if (row.get('amenity_dense') or '').strip() == '1' else 0.0
                dense_valid = (row.get('amenity_dense') or '').strip() in ('0', '1')

                for metro in cma_to_metros[cma]:
                    metro_dbs[metro].append((lon, lat, w, vals, dense, dense_valid))
                    aid = metro_idx[metro].find(lon, lat)
                    if aid:
                        matched_dbs += 1
                        acc = area_acc.setdefault((metro, aid), {
                            'db_count': 0,
                            'pop': 0.0,
                            'dense_num': 0.0,
                            'dense_den': 0.0,
                            'sums': {k: 0.0 for k, _ in PMD_FIELDS},
                            'wts': {k: 0.0 for k, _ in PMD_FIELDS},
                        })
                        acc['db_count'] += 1
                        acc['pop'] += w
                        if dense_valid:
                            acc['dense_num'] += dense * w
                            acc['dense_den'] += w
                        for k, v in vals.items():
                            if v is not None:
                                acc['sums'][k] += v * w
                                acc['wts'][k] += w

    print(f'  PMD DBs read in 8 CMAs: {total_cma_dbs:,} | matched inside 708 polygons: {matched_dbs:,}')

    # Compute raw DBPOP-weighted means per area (with 5-nearest-DB fallback within 2 km)
    raw_by_area = {}
    fallback_areas = 0
    for metro, d in metro_data.items():
        dbs = metro_dbs[metro]
        for n in d['neighbourhoods']:
            aid = n['id']
            acc = area_acc.get((metro, aid))
            scope = 'dissemination_block'
            if not acc or acc['db_count'] == 0:
                # fallback to 5 nearest DBs within 2 km (expand to 6 km only if needed)
                nlat, nlon = n['lat'], n['lng']
                near = []
                for (lon, lat, w, vals, dense, dense_valid) in dbs:
                    if abs(lat - nlat) > 0.08 or abs(lon - nlon) > 0.12:
                        continue
                    dist = haversine_km(nlat, nlon, lat, lon)
                    if dist <= 2.0:
                        near.append((dist, w, vals, dense, dense_valid))
                near.sort(key=lambda x: x[0])
                picks = near[:5]
                if not picks:
                    # wider local safety net
                    near2 = [(haversine_km(nlat, nlon, lat, lon), w, vals, dense, dense_valid)
                             for (lon, lat, w, vals, dense, dense_valid) in dbs
                             if abs(lat - nlat) <= 0.15 and abs(lon - nlon) <= 0.2]
                    near2.sort(key=lambda x: x[0])
                    picks = near2[:5]
                acc = {
                    'db_count': len(picks),
                    'pop': 0.0,
                    'dense_num': 0.0,
                    'dense_den': 0.0,
                    'sums': {k: 0.0 for k, _ in PMD_FIELDS},
                    'wts': {k: 0.0 for k, _ in PMD_FIELDS},
                }
                for _dist, w, vals, dense, dense_valid in picks:
                    acc['pop'] += w
                    if dense_valid:
                        acc['dense_num'] += dense * w
                        acc['dense_den'] += w
                    for k, v in vals.items():
                        if v is not None:
                            acc['sums'][k] += v * w
                            acc['wts'][k] += w
                scope = 'nearby_db'
                fallback_areas += 1

            raw = {
                k: (acc['sums'][k] / acc['wts'][k]) if acc['wts'][k] > 0 else None
                for k, _ in PMD_FIELDS
            }
            dense_pct = round((acc['dense_num'] / acc['dense_den']) * 100.0, 1) if acc['dense_den'] > 0 else 0.0
            raw_by_area[(metro, aid)] = {
                'raw': raw,
                'dense_pct': dense_pct,
                'db_count': acc['db_count'],
                'pop': int(round(acc['pop'])),
                'scope': scope,
            }

    print(f'  Areas using nearby_db fallback: {fallback_areas}')

    # Compute P10/P50/P90/P98 across all 708 areas and derive exact calibrated caps
    print('  PMD raw DBPOP-weighted distributions (708 areas, log k=40.0):')
    caps = {}
    for k, _col in PMD_FIELDS:
        vals = sorted(v['raw'][k] for v in raw_by_area.values() if v['raw'][k] is not None)
        p10, p50, p90, p98 = quantile(vals, 0.10), quantile(vals, 0.50), quantile(vals, 0.90), quantile(vals, 0.98)
        cap = round(max(0.01, p98), 4)
        caps[k] = cap
        print(f'    {k:<11}: n={len(vals):3d} | P10={p10:.4f} P50={p50:.4f} P90={p90:.4f} P98={p98:.4f} -> cap={cap:.4f}')

    # Write amenities block + update meta.sources idempotently
    walk_weights = [
        ('grocery', 0.30),
        ('pharmacy', 0.20),
        ('parks', 0.20),
        ('childcare', 0.15),
        ('library', 0.15),
    ]
    v14_source_entries = {
        'gta': [
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
        'vancouver': [
            {
                'category': 'Parks & Greenspace',
                'name': 'City of Vancouver Parks + Metro Vancouver Regional Parks + BC Parks WFS',
                'period': '2025/2026',
                'url': 'https://opendata.vancouver.ca/explore/dataset/parks-polygon-representation/',
            },
            {
                'category': 'Rapid Transit Overlay',
                'name': 'TransLink GTFS Shapes & Stops (SkyTrain, WCE & SeaBus)',
                'period': '2026',
                'url': 'https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-data',
            },
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
        'montreal': [
            {
                'category': 'Parks & Greenspace',
                'name': "Ville de Montréal Grands parcs, parcs d'arrondissements et espaces publics",
                'period': '2025/2026',
                'url': 'https://donnees.montreal.ca/dataset/grands-parcs-parcs-d-arrondissements-et-espaces-publics',
            },
            {
                'category': 'Rapid Transit Overlay',
                'name': 'STM Métro & exo Commuter Rail GTFS Shapes & Stops',
                'period': '2026',
                'url': 'https://www.stm.info/en/about/developers',
            },
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
        'calgary': [
            {
                'category': 'Parks & Greenspace',
                'name': 'City of Calgary Parks Sites (Socrata kami-qbfh)',
                'period': '2025/2026',
                'url': 'https://data.calgary.ca/Recreation-and-Culture/Parks-Sites/kami-qbfh',
            },
            {
                'category': 'Rapid Transit Overlay',
                'name': 'Calgary Transit GTFS Shapes & Stops (CTrain Red & Blue Lines)',
                'period': '2026',
                'url': 'https://data.calgary.ca/Transportation-Transit/Calgary-Transit-Scheduling-Data/npk7-z3bj',
            },
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
        'ottawa': [
            {
                'category': 'Parks & Greenspace',
                'name': 'City of Ottawa Parks & Greenspace (Parks_Inventory MapServer/24)',
                'period': '2025/2026',
                'url': 'https://maps.ottawa.ca/arcgis/rest/services/Parks_Inventory/MapServer/24',
            },
            {
                'category': 'Rapid Transit Overlay',
                'name': 'OC Transpo GTFS Shapes & Stops (O-Train Lines 1, 2 & 4)',
                'period': '2026',
                'url': 'https://open.ottawa.ca/datasets/oc-transpo-gtfs',
            },
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
        'halifax': [
            {
                'category': 'Parks & Greenspace',
                'name': 'Halifax Regional Municipality Parks Polygon Layer (HRM_Parks_2)',
                'period': '2025/2026',
                'url': 'https://catalogue-hrm.opendata.arcgis.com/',
            },
            {
                'category': 'Rapid Transit Overlay',
                'name': 'Halifax Transit GTFS Shapes & Stops (Ferries & Corridor Bus Routes)',
                'period': '2026',
                'url': 'https://catalogue-hrm.opendata.arcgis.com/',
            },
            {
                'category': 'Local Amenities',
                'name': 'Statistics Canada Proximity Measures Database (PMD, Cat. 17-26-0002)',
                'period': '2020 (DB-level)',
                'url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
            },
        ],
    }

    total_written = 0
    for metro, d in metro_data.items():
        walk_scores = []
        for n in d['neighbourhoods']:
            info = raw_by_area[(metro, n['id'])]
            raw = info['raw']
            scores = {k: scale_pmd_score(raw[k], caps[k], PMD_LOG_K) for k, _ in PMD_FIELDS}
            wsum = 0.0
            wtot = 0.0
            for wk, ww in walk_weights:
                if scores[wk] is not None:
                    wsum += scores[wk] * ww
                    wtot += ww
            walk_score = int(round(wsum / wtot)) if wtot > 0 else 50
            walk_scores.append(walk_score)
            n['amenities'] = {
                'grocery': scores['grocery'],
                'pharmacy': scores['pharmacy'],
                'healthcare': scores['healthcare'],
                'childcare': scores['childcare'],
                'parks': scores['parks'],
                'library': scores['library'],
                'transit': scores['transit'],
                'employment': scores['employment'],
                'amenityDensePct': info['dense_pct'],
                'walkAccessScore': walk_score,
                'dbCount': info['db_count'],
                'popCovered': info['pop'],
                'scope': info['scope'],
                'source': 'StatCan PMD (17-26-0002)',
            }
            total_written += 1

        # Idempotently append v1.4 sources
        srcs = d['meta'].setdefault('sources', [])
        existing_names = {s.get('name') for s in srcs}
        for s_entry in v14_source_entries.get(metro, []):
            if s_entry['name'] not in existing_names:
                srcs.append(s_entry)

        out_path = os.path.join(ROOT, METRO_DATA_PATHS[metro])
        with open(out_path, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, separators=(',', ':'))
        sw = sorted(walk_scores)
        print(f'  {metro:<10}: amenities written={len(walk_scores):3d} | walkAccess P10={quantile(sw,0.1):.0f} P50={quantile(sw,0.5):.0f} P90={quantile(sw,0.9):.0f} | distinct={len(set(walk_scores))}')

    print(f'  Total amenities blocks written: {total_written}/708')
    return caps


def main():
    ensure_v14_downloads()
    build_non_gta_transit_overlays()
    enrich_non_gta_parks()
    enrich_statcan_pmd()
    print('\nv1.4 enrichment complete.')


if __name__ == '__main__':
    main()
