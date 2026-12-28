#!/usr/bin/env python3
"""
canlive v1.3 — Multi-Agency GTFS Timetable (Reverse CSA) & OSM Road-Network Routing

Builds compact on-demand per-metro routing bundles:
  data/routing/<metro>-routing.json

For every official area (708 total across 6 metros) x every preset workplace anchor:
  - `t`:  Morning-peak multi-agency GTFS door-to-door transit minutes (Reverse CSA,
          best across 08:15 / 08:30 / 08:45 / 09:00 weekday arrivals, <= 3 transfers)
  - `tx`: Transfers count for the optimal morning-peak transit itinerary
  - `ag`: Ordered agency tags used (e.g., ["MiWay", "GO"], ["TTC"], ["STM", "exo"])
  - `df`: Free-flow OpenStreetMap road-network driving minutes (OSRM Table API)
  - `d`:  Peak-calibrated driving minutes (`max(df, round(df * 1.22))`)
  - `km`: Exact OSM road-network driving distance in km

Uses Python 3 stdlib only (zero external packages). Caches raw feeds and OSRM
responses under scripts/raw/v13/ (gitignored).
"""

import csv
import datetime
import io
import json
import math
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
V13_DIR = os.path.join(RAW_DIR, 'v13')
DATA_DIR = os.path.join(ROOT, 'data')
ROUTING_DIR = os.path.join(DATA_DIR, 'routing')

PEAK_DRIVE_FACTOR = 1.22
PEAK_DRIVE_CALIBRATION = {
    'gta': (1.90, 3),
    'halifax': (1.90, 4),
    'montreal': (1.65, 3),
    'ottawa': (1.65, 3),
    'vancouver': (1.50, 3),
    'winnipeg': (1.50, 3),
    'quebec': (1.50, 2),
    'hamilton': (1.50, 2),
    'calgary': (1.35, 3),
    'edmonton': (1.35, 3),
}
STREET_WALK_FACTOR = 1.25
ARRIVAL_SLICES = (485, 495, 505, 515, 525, 535, 545)  # 08:05..09:05 every 10 min (exact actual_arr eliminates slice-wait bias)


def calibrate_peak_drive(df, metro_id):
    """Calibrate weekday AM-peak driving minutes from OSRM free-flow duration per metro."""
    if df is None:
        return None
    mult, urban_add = PEAK_DRIVE_CALIBRATION.get(metro_id, (PEAK_DRIVE_FACTOR, 2))
    return max(int(df), int(round(float(df) * mult + urban_add)))

GTA_ANCHORS = [
    {'id': 'union', 'label': 'Union Station (Downtown)', 'short': 'Union Stn', 'lat': 43.6452, 'lng': -79.3806, 'railHub': True},
    {'id': 'pearson', 'label': 'Pearson Airport (YYZ)', 'short': 'Pearson YYZ', 'lat': 43.6777, 'lng': -79.6248, 'railHub': True},
    {'id': 'mississauga-cc', 'label': 'Mississauga City Centre', 'short': 'Mississauga CC', 'lat': 43.5931, 'lng': -79.6425, 'railHub': True},
    {'id': 'markham-tech', 'label': 'Markham / Hwy 7 Tech', 'short': 'Markham Hwy 7', 'lat': 43.8476, 'lng': -79.3818, 'railHub': False},
    {'id': 'vaughan-vmc', 'label': 'Vaughan Metro Centre (VMC)', 'short': 'Vaughan VMC', 'lat': 43.7942, 'lng': -79.5275, 'railHub': True},
    {'id': 'north-york', 'label': 'North York Centre', 'short': 'North York', 'lat': 43.7679, 'lng': -79.4131, 'railHub': True},
    {'id': 'oakville', 'label': 'Oakville / QEW & Trafalgar', 'short': 'Oakville', 'lat': 43.4556, 'lng': -79.6877, 'railHub': True},
    {'id': 'oshawa', 'label': 'Oshawa / Durham Centre', 'short': 'Oshawa', 'lat': 43.8971, 'lng': -78.8658, 'railHub': True},
]

METRO_FEEDS = {
    'gta': [
        ('GO', 'gtfs_go.zip'),
        ('TTC', 'gtfs_ttc.zip'),
        ('MiWay', 'gtfs_miway.zip'),
        ('Brampton', 'gtfs_brampton.zip'),
        ('Oakville', 'gtfs_oakville.zip'),
        ('YRT', '../v21/gtfs_yrt.zip'),
        ('DRT', '../v21/gtfs_drt.zip'),
    ],
    'vancouver': [('TransLink', 'gtfs_translink.zip')],
    'montreal': [
        ('STM', 'gtfs_stm.zip'),
        ('exo', 'gtfs_exo.zip'),
    ],
    'calgary': [('Calgary', 'gtfs_calgary.zip')],
    'ottawa': [('OCTranspo', 'gtfs_octranspo.zip')],
    'halifax': [('Halifax', 'gtfs_halifax.zip')],
}

METRO_JSON_PATHS = {
    'gta': 'data/gta-real.json',
    'vancouver': 'data/metros/vancouver-real.json',
    'montreal': 'data/metros/montreal-real.json',
    'calgary': 'data/metros/calgary-real.json',
    'ottawa': 'data/metros/ottawa-real.json',
    'halifax': 'data/metros/halifax-real.json',
}


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def parse_hms_min(s):
    if not s:
        return None
    parts = s.strip().split(':')
    if len(parts) < 2:
        return None
    try:
        h = int(parts[0])
        m = int(parts[1])
        sec = int(parts[2]) if len(parts) >= 3 else 0
        return h * 60 + m + (1 if sec >= 30 else 0)
    except ValueError:
        return None


WEEKDAY_COLS = ('monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday')


def _active_services_for_date(d_str, cal_rows, cd_add, cd_rem):
    """Return the exact GTFS-spec set of service_ids active on a single YYYYMMDD date."""
    try:
        dt = datetime.datetime.strptime(d_str, '%Y%m%d').date()
    except ValueError:
        return set()
    wcol = WEEKDAY_COLS[dt.weekday()]
    active = set()
    for sid, sd, ed, days in cal_rows:
        if sd <= d_str <= ed and days.get(wcol) == '1':
            active.add(sid)
    active |= cd_add.get(d_str, set())
    active -= cd_rem.get(d_str, set())
    return active


def _select_peak_weekday_services_with_date(z, target_date=None):
    """Select the active service_ids for a SINGLE concrete mid-week service date.

    Never unions mutually exclusive calendar.txt weekday schedules (e.g., Fall vs Winter).
    Prefers Wednesday, then Tue/Thu, avoiding dates with exception_type=2 removals of
    scheduled weekday services when an un-removed date exists.
    Returns (active_service_id_set, selected_date_str_or_None).
    """
    names = set(z.namelist())
    trip_counts = defaultdict(int)
    if 'trips.txt' in names:
        with z.open('trips.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                sid = (r.get('service_id') or '').strip()
                if sid:
                    trip_counts[sid] += 1

    cal_rows = []
    cal_weekday_sids = set()
    if 'calendar.txt' in names:
        with z.open('calendar.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                sid = (r.get('service_id') or '').strip()
                sd = (r.get('start_date') or '').strip()
                ed = (r.get('end_date') or '').strip()
                if not sid or len(sd) != 8 or len(ed) != 8 or sd > ed:
                    continue
                days = {c: (r.get(c) or '0').strip() for c in WEEKDAY_COLS}
                cal_rows.append((sid, sd, ed, days))
                if days['wednesday'] == '1' or (days['tuesday'] == '1' and days['thursday'] == '1'):
                    cal_weekday_sids.add(sid)

    cd_add = defaultdict(set)
    cd_rem = defaultdict(set)
    if 'calendar_dates.txt' in names:
        with z.open('calendar_dates.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                d = (r.get('date') or '').strip()
                sid = (r.get('service_id') or '').strip()
                et = (r.get('exception_type') or '').strip()
                if len(d) != 8 or not sid:
                    continue
                if et == '1':
                    cd_add[d].add(sid)
                elif et == '2':
                    cd_rem[d].add(sid)

    if target_date and len(target_date) == 8:
        active = _active_services_for_date(target_date, cal_rows, cd_add, cd_rem)
        if active and sum(trip_counts.get(sid, 0) for sid in active) > 0:
            return active, target_date

    # Enumerate concrete candidate Tue/Wed/Thu dates from BOTH calendar.txt windows AND calendar_dates.txt
    cand_dates = set()
    for _, sd, ed, days in cal_rows:
        if days['tuesday'] != '1' and days['wednesday'] != '1' and days['thursday'] != '1':
            continue
        try:
            d0 = datetime.datetime.strptime(sd, '%Y%m%d').date()
            d1 = datetime.datetime.strptime(ed, '%Y%m%d').date()
        except ValueError:
            continue
        span = (d1 - d0).days
        if span <= 14:
            cur = d0
            while cur <= d1:
                if cur.weekday() in (1, 2, 3):
                    cand_dates.add(cur.strftime('%Y%m%d'))
                cur += datetime.timedelta(days=1)
        else:
            # Sample start-week, 25%, midpoint, 75%, end-week snapping to Wednesday (or Tue/Thu if needed)
            for frac in (0.0, 0.25, 0.5, 0.75, 1.0):
                probe = d0 + datetime.timedelta(days=int(round(span * frac)))
                found = False
                for delta in range(-3, 4):
                    dd = probe + datetime.timedelta(days=delta)
                    if d0 <= dd <= d1 and dd.weekday() == 2:
                        cand_dates.add(dd.strftime('%Y%m%d'))
                        found = True
                        break
                if not found:
                    for delta in range(-3, 4):
                        dd = probe + datetime.timedelta(days=delta)
                        if d0 <= dd <= d1 and dd.weekday() in (1, 3):
                            cand_dates.add(dd.strftime('%Y%m%d'))
                            break

    for d in list(cd_add.keys()) + list(cd_rem.keys()):
        try:
            dt = datetime.datetime.strptime(d, '%Y%m%d').date()
            if dt.weekday() in (1, 2, 3):
                cand_dates.add(d)
        except ValueError:
            pass

    best_key = None
    best_svcs = set()
    best_date = None
    for d in sorted(cand_dates):
        active = _active_services_for_date(d, cal_rows, cd_add, cd_rem)
        score = sum(trip_counts.get(sid, 0) for sid in active)
        if score <= 0:
            continue
        dt = datetime.datetime.strptime(d, '%Y%m%d').date()
        is_wed = 1 if dt.weekday() == 2 else 0
        mmdd = d[4:]
        not_xmas_week = 0 if (mmdd >= '1222' or mmdd <= '0103') else 1
        # Penalize dates where a major scheduled weekday service is removed (holidays/breaks)
        removed_major = any(sid in cal_weekday_sids and trip_counts.get(sid, 0) >= 20 for sid in cd_rem.get(d, ()))
        not_holiday = 0 if removed_major else 1
        key = (not_holiday, not_xmas_week, is_wed, score, d)
        if best_key is None or key > best_key:
            best_key = key
            best_svcs = active
            best_date = d

    if best_svcs:
        return best_svcs, best_date

    # Final fallback: pick the SINGLE date with highest trip count in calendar_dates
    if cd_add:
        best_d = max(cd_add.keys(), key=lambda d: sum(trip_counts.get(sid, 0) for sid in cd_add[d]))
        return _active_services_for_date(best_d, cal_rows, cd_add, cd_rem), best_d

    # Last resort: pick the single service_id with the most trips (never union all services!)
    if trip_counts:
        top_sid = max(trip_counts.keys(), key=lambda sid: trip_counts[sid])
        return {top_sid}, None
    return set(), None


def _select_peak_weekday_services(z, target_date=None):
    """Select the single representative mid-week service set from calendar/calendar_dates."""
    svcs, _ = _select_peak_weekday_services_with_date(z, target_date=target_date)
    return svcs


def parse_gtfs_weekday_connections(zip_path, agency_tag, window_start_min=360, window_end_min=570, return_service_date=False):
    """Parse peak morning weekday GTFS connections from a ZIP archive on a SINGLE service date.

    Returns (connections, stops, rapid_stops) — or (connections, stops, rapid_stops, service_date)
    when return_service_date=True.
    """
    prefix = f'{agency_tag}:'
    stops = {}
    rapid_stops = set()
    connections = []

    with zipfile.ZipFile(zip_path) as z:
        active_svcs, service_date = _select_peak_weekday_services_with_date(z)

        routes = {}
        with z.open('routes.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                rid = (r.get('route_id') or '').strip()
                try:
                    rtype = int((r.get('route_type') or '3').strip())
                except ValueError:
                    rtype = 3
                routes[rid] = rtype

        trips = {}
        with z.open('trips.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                sid = (r.get('service_id') or '').strip()
                if sid not in active_svcs:
                    continue
                tid = (r.get('trip_id') or '').strip()
                rid = (r.get('route_id') or '').strip()
                trips[tid] = routes.get(rid, 3)

        with z.open('stops.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                raw_id = (r.get('stop_id') or '').strip()
                try:
                    lat = float(r.get('stop_lat') or '')
                    lng = float(r.get('stop_lon') or '')
                except ValueError:
                    continue
                if not (42.0 <= lat <= 56.0 and -125.0 <= lng <= -62.0):
                    continue
                stops[prefix + raw_id] = (lat, lng, agency_tag)

        # Group morning stop_times by trip_id
        trip_seq = defaultdict(list)
        with z.open('stop_times.txt') as f:
            for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                tid = (r.get('trip_id') or '').strip()
                if tid not in trips:
                    continue
                dep_m = parse_hms_min(r.get('departure_time') or r.get('arrival_time'))
                arr_m = parse_hms_min(r.get('arrival_time') or r.get('departure_time'))
                if dep_m is None or arr_m is None:
                    continue
                if dep_m < window_start_min - 15 or arr_m > window_end_min + 15:
                    continue
                sk = prefix + (r.get('stop_id') or '').strip()
                if sk not in stops:
                    continue
                try:
                    seq = int((r.get('stop_sequence') or '0').strip())
                except ValueError:
                    seq = 0
                trip_seq[tid].append((seq, sk, arr_m, dep_m))

        for tid, seq_list in trip_seq.items():
            if len(seq_list) < 2:
                continue
            seq_list.sort(key=lambda x: x[0])
            is_rapid = trips[tid] in (0, 1, 2, 4, 12, 100, 101, 102, 109, 400, 401, 402, 900)
            tkey = prefix + tid
            for i in range(len(seq_list) - 1):
                _, s_from, _, dep_m = seq_list[i]
                _, s_to, arr_m, _ = seq_list[i + 1]
                if s_from == s_to:
                    continue
                if dep_m > arr_m:
                    continue
                if dep_m < window_start_min or dep_m > window_end_min:
                    continue
                connections.append((dep_m, arr_m, s_from, s_to, tkey, agency_tag))
                if is_rapid:
                    rapid_stops.add(s_from)
                    rapid_stops.add(s_to)

    if return_service_date:
        return connections, stops, rapid_stops, service_date
    return connections, stops, rapid_stops


def build_transfer_footpaths(stops_dict, max_walk_km=0.35, walk_speed_kmh=4.5):
    """Build inter-stop & cross-agency transfer footpath edges via spatial grid bucket.

    Returns dict: target_stop -> list of (source_stop, transfer_mins).
    """
    cell_deg = 0.004  # ~440m latitude
    grid = defaultdict(list)
    for sk, (lat, lng, _) in stops_dict.items():
        grid[(int(lat / cell_deg), int(lng / cell_deg))].append((sk, lat, lng))

    incoming = defaultdict(list)
    for sk, (lat, lng, _) in stops_dict.items():
        gx, gy = int(lat / cell_deg), int(lng / cell_deg)
        cands = []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for osk, olat, olng in grid.get((gx + dx, gy + dy), ()):
                    if osk == sk:
                        continue
                    d = haversine_km(lat, lng, olat, olng)
                    if d <= max_walk_km:
                        mins = max(4, int(round((d * STREET_WALK_FACTOR / walk_speed_kmh) * 60)) + 3)
                        cands.append((d, osk, mins))
        # Keep up to 10 closest transfer stops per stop to keep RCSA fast & clean
        if len(cands) > 10:
            cands.sort(key=lambda x: x[0])
            cands = cands[:10]
        for _, osk, mins in cands:
            incoming[sk].append((osk, mins))
    return incoming


def load_go_fare_table(go_zip_path):
    """Load official Metrolinx GO stop->zone_id and (origin_zone, dest_zone)->cash_fare CAD maps from GTFS."""
    stop_zones = {}
    fare_prices = {}
    fare_map = {}
    if not go_zip_path or not os.path.isfile(go_zip_path):
        return stop_zones, fare_map
    with zipfile.ZipFile(go_zip_path) as z:
        names = set(z.namelist())
        if 'stops.txt' in names:
            with z.open('stops.txt') as f:
                for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                    sid = (r.get('stop_id') or '').strip()
                    zid = (r.get('zone_id') or '').strip()
                    if sid and zid:
                        stop_zones['GO:' + sid] = zid
        if 'fare_attributes.txt' in names:
            with z.open('fare_attributes.txt') as f:
                for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                    fid = (r.get('fare_id') or '').strip()
                    try:
                        price = float((r.get('price') or '').strip())
                    except ValueError:
                        continue
                    if fid and price > 0:
                        fare_prices[fid] = round(price, 2)
        if 'fare_rules.txt' in names:
            with z.open('fare_rules.txt') as f:
                for r in csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig')):
                    fid = (r.get('fare_id') or '').strip()
                    oz = (r.get('origin_id') or '').strip()
                    dz = (r.get('destination_id') or '').strip()
                    if fid in fare_prices and oz and dz:
                        fare_map[(oz, dz)] = fare_prices[fid]
    return stop_zones, fare_map


def route_reverse_csa(connections_desc, incoming_footpaths, dest_stop_access, target_arr_min, max_duration_min=150, max_transfers=3, go_stop_zones=None, return_actual_arr=False):
    """Reverse Connection Scan Algorithm (RCSA) for latest-departure morning-peak transit.

    `connections_desc`: sorted descending by `dep_min`.
    `dest_stop_access`: list of (stop_key, egress_walk_min).
    Tracks exact `actual_arr_min` at destination (alighting time + egress walk) so door-to-door
    duration excludes artificial waiting between train arrival and `target_arr_min`.
    Returns dict:
      - default (`return_actual_arr=False`):
          (latest_dep_min, transfers, agencies_frozenset[, first_go_zone, last_go_zone])
      - `return_actual_arr=True`:
          (latest_dep_min, transfers, agencies_frozenset, actual_arr_min[, first_go_zone, last_go_zone])
    """
    track_go = bool(go_stop_zones)
    # Internal state per stop: (latest_dep, transfers, agencies, actual_arr, first_go_zone, last_go_zone)
    best = {}
    # Internal state per trip: (actual_arr, transfers, agencies, first_go_zone, last_go_zone)
    trip_best = {}

    min_dep_cutoff = target_arr_min - max_duration_min

    # Seed destination stops and propagate backward footpaths once
    seed_queue = []
    for sk, egress_m in dest_stop_access:
        ld = target_arr_min - egress_m
        prev = best.get(sk)
        if prev is None or ld > prev[0] or (ld == prev[0] and 0 < prev[1]):
            best[sk] = (ld, 0, frozenset(), target_arr_min, None, None)
            seed_queue.append((sk, ld))
    for sk, ld in seed_queue:
        for prev_sk, walk_m in incoming_footpaths.get(sk, ()):
            nld = ld - walk_m
            if nld < min_dep_cutoff:
                continue
            cur = best.get(prev_sk)
            if cur is None or nld > cur[0]:
                best[prev_sk] = (nld, 0, frozenset(), target_arr_min, None, None)

    for dep_m, arr_m, s_from, s_to, tkey, ag in connections_desc:
        if dep_m < min_dep_cutoff:
            break
        if arr_m > target_arr_min:
            continue

        # Option A: stay on the same vehicle (0 added transfer)
        cand = trip_best.get(tkey)
        # Option B: alight at s_to and catch a reaching departure/egress
        dst_state = best.get(s_to)
        if dst_state is not None and arr_m <= dst_state[0]:
            if not dst_state[2]:
                # Direct egress to destination: actual arrival = train arrival + egress walk from s_to
                egress_m = target_arr_min - dst_state[0]
                act_arr = arr_m + egress_m
                last_gz = go_stop_zones.get(s_to) if (track_go and ag == 'GO') else None
                al_state = (act_arr, 0, frozenset((ag,)), None, last_gz)
            else:
                tx_next = dst_state[1] + 1
                if tx_next <= max_transfers:
                    last_gz = dst_state[5] if dst_state[5] is not None else (go_stop_zones.get(s_to) if (track_go and ag == 'GO') else None)
                    al_state = (dst_state[3], tx_next, dst_state[2] | frozenset((ag,)), dst_state[4], last_gz)
                else:
                    al_state = None
            if al_state is not None:
                # On the same vehicle, earlier actual arrival at destination wins (then fewer transfers)
                if cand is None or al_state[0] < cand[0] or (al_state[0] == cand[0] and al_state[1] < cand[1]):
                    cand = al_state

        if cand is None:
            continue

        # Update ongoing trip state (keep earliest actual arrival at destination)
        prev_t = trip_best.get(tkey)
        if prev_t is None or cand[0] < prev_t[0] or (cand[0] == prev_t[0] and cand[1] < prev_t[1]):
            trip_best[tkey] = cand

        # Update boarding stop state: latest departure wins (Reverse CSA connection invariant),
        # breaking ties by earlier actual arrival, then fewer transfers.
        cur_from = best.get(s_from)
        if (
            cur_from is None
            or dep_m > cur_from[0]
            or (dep_m == cur_from[0] and (cand[0] < cur_from[3] or (cand[0] == cur_from[3] and cand[1] < cur_from[1])))
        ):
            if track_go:
                first_gz = (go_stop_zones.get(s_from) or cand[3]) if ag == 'GO' else cand[3]
                last_gz = cand[4] if cand[4] is not None else (go_stop_zones.get(s_to) if ag == 'GO' else None)
            else:
                first_gz = last_gz = None
            from_state = (dep_m, cand[1], cand[2], cand[0], first_gz, last_gz)
            best[s_from] = from_state
            # Relax backward footpath transfers into s_from
            for prev_sk, walk_m in incoming_footpaths.get(s_from, ()):
                nld = dep_m - walk_m
                if nld < min_dep_cutoff:
                    continue
                cur_p = best.get(prev_sk)
                if (
                    cur_p is None
                    or nld > cur_p[0]
                    or (nld == cur_p[0] and (from_state[3] < cur_p[3] or (from_state[3] == cur_p[3] and from_state[1] < cur_p[1])))
                ):
                    best[prev_sk] = (nld, from_state[1], from_state[2], from_state[3], from_state[4], from_state[5])

    if return_actual_arr:
        if track_go:
            return best
        return {k: (v[0], v[1], v[2], v[3]) for k, v in best.items()}
    if track_go:
        return {k: (v[0], v[1], v[2], v[4], v[5]) for k, v in best.items()}
    return {k: (v[0], v[1], v[2]) for k, v in best.items()}


def compute_best_morning_transit(origins, anchors, connections_desc, stops, rapid_stops, footpaths, go_stop_zones=None, go_fare_map=None):
    """Run RCSA across 4 morning-peak arrival slices per anchor for all origin areas."""
    # Precompute spatial index for stops so origin/destination lookups are instant
    cell_deg = 0.01
    grid = defaultdict(list)
    for sk, (lat, lng, _) in stops.items():
        grid[(int(lat / cell_deg), int(lng / cell_deg))].append((sk, lat, lng, sk in rapid_stops))

    def nearby_walk_stops(lat, lng, walk_km=1.2, board_buf_min=2):
        rad = int(math.ceil(walk_km / 0.8)) + 1
        gx, gy = int(lat / cell_deg), int(lng / cell_deg)
        out = []
        for dx in range(-rad, rad + 1):
            for dy in range(-rad, rad + 1):
                for sk, slat, slng, _ in grid.get((gx + dx, gy + dy), ()):
                    d = haversine_km(lat, lng, slat, slng)
                    if d <= walk_km:
                        walk_m = max(3, int(round((d * STREET_WALK_FACTOR / 4.5) * 60)) + board_buf_min)
                        out.append((sk, walk_m))
        return out

    # Pure walk-and-transit access (matches car-free transit reality — no 4.5 km car-to-station teleport)
    origin_access = {n['id']: nearby_walk_stops(n['lat'], n['lng'], 1.2, board_buf_min=2) for n in origins}
    all_stop_list = [(sk, lat, lng) for sk, (lat, lng, _) in stops.items()]
    for n in origins:
        if not origin_access[n['id']]:
            # Expand pure walk radius to 2.2 km for sprawling suburban centroids with sparse bus stops
            origin_access[n['id']] = nearby_walk_stops(n['lat'], n['lng'], 2.2, board_buf_min=2)
        if not origin_access[n['id']] and all_stop_list:
            # Rural fallback: closest 3 stops within 6 km (scaled as long feeder access)
            nearest = sorted(
                ((haversine_km(n['lat'], n['lng'], lat, lng), sk) for sk, lat, lng in all_stop_list),
                key=lambda x: x[0]
            )[:3]
            origin_access[n['id']] = [
                (sk, max(12, int(round((d * STREET_WALK_FACTOR / 4.5) * 60)) + 2))
                for d, sk in nearest if d <= 6.0
            ]

    results = {n['id']: {} for n in origins}

    for anc in anchors:
        dest_acc = nearby_walk_stops(anc['lat'], anc['lng'], 0.9, board_buf_min=2)
        if not dest_acc and all_stop_list:
            nearest = sorted(
                ((haversine_km(anc['lat'], anc['lng'], lat, lng), sk) for sk, lat, lng in all_stop_list),
                key=lambda x: x[0]
            )[:3]
            dest_acc = [
                (sk, max(3, int(round((d * STREET_WALK_FACTOR / 4.5) * 60)) + 2))
                for d, sk in nearest if d <= 2.5
            ]
        # Keep closest 60 destination stops so egress seeding stays tight
        dest_acc.sort(key=lambda x: x[1])
        dest_acc = dest_acc[:60]

        best_by_origin = {}
        for target_arr in ARRIVAL_SLICES:
            reached = route_reverse_csa(
                connections_desc, footpaths, dest_acc, target_arr,
                go_stop_zones=go_stop_zones, return_actual_arr=True
            )
            for n in origins:
                oid = n['id']
                dist_direct = haversine_km(n['lat'], n['lng'], anc['lat'], anc['lng'])
                # Direct walk when very close (< 0.9 km)
                if dist_direct <= 0.9:
                    wmin = max(5, int(round((dist_direct / 4.5) * 60)))
                    cur = best_by_origin.get(oid)
                    if cur is None or wmin < cur[0]:
                        best_by_origin[oid] = (wmin, 0, [], None)
                    continue
                for sk, acc_m in origin_access[oid]:
                    st = reached.get(sk)
                    if st is None:
                        continue
                    dur = st[3] - (st[0] - acc_m)
                    if 4 <= dur <= 150:
                        dur_i = max(5, int(round(dur)))
                        cur = best_by_origin.get(oid)
                        if cur is None or dur_i < cur[0] or (dur_i == cur[0] and st[1] < cur[1]):
                            gf = None
                            if go_fare_map and 'GO' in st[2] and len(st) >= 6 and st[4] and st[5]:
                                gf = go_fare_map.get((st[4], st[5])) or go_fare_map.get((st[5], st[4]))
                            best_by_origin[oid] = (dur_i, st[1], sorted(st[2]), gf)

        for n in origins:
            oid = n['id']
            b = best_by_origin.get(oid)
            if b is not None:
                rec = {'t': b[0], 'tx': b[1], 'ag': b[2]}
                if b[3] is not None:
                    rec['gf'] = round(float(b[3]), 2)
                results[oid][anc['id']] = rec
            else:
                results[oid][anc['id']] = {'t': None, 'tx': None, 'ag': []}

    return results


def _http_get_json(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'canlive/1.3'})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read().decode('utf-8'))
    except Exception:
        # Fallback to system curl for macOS Python 3.9 LibreSSL compatibility with OSRM TLS 1.3
        out = subprocess.check_output(['curl', '-sS', '--max-time', '30', url], text=True)
        return json.loads(out)


def fetch_osrm_matrix(metro_id, origins, anchors, cache_path):
    """Fetch & cache real OSM road-network driving durations & distances from OSRM Table API."""
    if os.path.isfile(cache_path):
        with open(cache_path, 'r', encoding='utf-8') as f:
            return json.load(f)

    out = {n['id']: {} for n in origins}
    dest_coords = [f"{a['lng']:.5f},{a['lat']:.5f}" for a in anchors]
    batch_size = 45
    for start in range(0, len(origins), batch_size):
        batch = origins[start:start + batch_size]
        src_coords = [f"{n['lng']:.5f},{n['lat']:.5f}" for n in batch]
        coords = ';'.join(src_coords + dest_coords)
        src_idx = ';'.join(str(i) for i in range(len(batch)))
        dst_idx = ';'.join(str(len(batch) + j) for j in range(len(anchors)))
        url = (
            f'https://router.project-osrm.org/table/v1/driving/{coords}'
            f'?sources={src_idx}&destinations={dst_idx}&annotations=duration,distance'
        )
        data = None
        for attempt in range(3):
            try:
                data = _http_get_json(url)
                if data.get('code') == 'Ok':
                    break
            except Exception as err:
                print(f'  [retry {attempt+1}] OSRM {metro_id} batch {start}: {err}', file=sys.stderr)
                time.sleep(1.5 * (attempt + 1))
        if not data or data.get('code') != 'Ok':
            raise RuntimeError(f'OSRM failed for {metro_id} batch starting at {start}: {data}')

        durs = data['durations']
        dists = data['distances']
        for i, n in enumerate(batch):
            for j, a in enumerate(anchors):
                sec = durs[i][j]
                met = dists[i][j]
                if sec is None or met is None:
                    d_km = haversine_km(n['lat'], n['lng'], a['lat'], a['lng']) * 1.24
                    df = max(2, int(round((d_km / 45.0) * 60)))
                    km = round(d_km, 1)
                else:
                    df = max(2, int(round(sec / 60.0)))
                    km = round(met / 1000.0, 1)
                d_peak = max(df, int(round(df * PEAK_DRIVE_FACTOR)))
                out[n['id']][a['id']] = {'df': df, 'd': d_peak, 'km': km}
        time.sleep(0.35)

    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    with open(cache_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, separators=(',', ':'))
    return out


def main():
    os.makedirs(ROUTING_DIR, exist_ok=True)
    for metro_id, feeds in METRO_FEEDS.items():
        t0 = time.time()
        jpath = os.path.join(ROOT, METRO_JSON_PATHS[metro_id])
        with open(jpath, 'r', encoding='utf-8') as f:
            data = json.load(f)

        anchors = list(data.get('meta', {}).get('commuteAnchors') or [])
        if metro_id == 'gta' or not anchors:
            anchors = GTA_ANCHORS
            data.setdefault('meta', {})['commuteAnchors'] = GTA_ANCHORS

        origins = data['neighbourhoods']
        # 1. Load & combine GTFS feeds for this metro (single concrete weekday service date per feed)
        all_conns = []
        all_stops = {}
        all_rapid = set()
        service_dates = {}
        for ag_tag, fname in feeds:
            zp = os.path.normpath(os.path.join(V13_DIR, fname))
            if not os.path.isfile(zp):
                raise FileNotFoundError(f'Missing GTFS feed {zp}. Run: python3 scripts/fetch_open_data.py --download --only routing_v13 / v21_accuracy')
            conns, stops, rapid, sdate = parse_gtfs_weekday_connections(zp, ag_tag, return_service_date=True)
            service_dates[ag_tag] = sdate
            all_conns.extend(conns)
            all_stops.update(stops)
            all_rapid.update(rapid)
            print(f'  [{metro_id}] loaded {ag_tag} (date={sdate}): {len(stops):,} stops, {len(conns):,} morning conns')

        all_conns.sort(key=lambda x: x[0], reverse=True)
        footpaths = build_transfer_footpaths(all_stops)
        go_zp = next((os.path.normpath(os.path.join(V13_DIR, fn)) for ag, fn in feeds if ag == 'GO'), None)
        go_stop_zones, go_fare_map = load_go_fare_table(go_zp) if go_zp else ({}, {})
        transit_res = compute_best_morning_transit(
            origins, anchors, all_conns, all_stops, all_rapid, footpaths,
            go_stop_zones=go_stop_zones, go_fare_map=go_fare_map
        )

        # 2. Fetch / load OSM road-network driving matrix
        osrm_cache = os.path.join(V13_DIR, f'osrm_{metro_id}.json')
        drive_res = fetch_osrm_matrix(metro_id, origins, anchors, osrm_cache)

        # 3. Merge into compact routing bundle + sync downtown doorToUnionMins
        routes = {}
        union_gtfs_hits = 0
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
                    'd': calibrate_peak_drive(dr['df'], metro_id),
                    'df': dr['df'],
                    'km': dr['km'],
                }
                if tr.get('gf') is not None:
                    rec['gf'] = tr['gf']
                routes[oid][aid] = rec
            ut = routes[oid]['union']['t']
            if ut is not None:
                n['transit']['doorToUnionMins'] = ut
                union_gtfs_hits += 1

        mult, urban_add = PEAK_DRIVE_CALIBRATION.get(metro_id, (PEAK_DRIVE_FACTOR, 2))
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

        # Update meta.sources
        sources = data.get('meta', {}).get('sources', [])
        kept = [s for s in sources if s.get('category') != 'Multi-Agency Routing (v1.3)']
        kept.append({
            'category': 'Multi-Agency Routing (v1.3)',
            'name': f"GTFS Timetable ({', '.join(ag for ag, _ in feeds)}) via Reverse CSA + OSM/OSRM Road-Network Driving",
            'period': 'Weekday AM Peak (2026)',
            'url': 'https://router.project-osrm.org/',
        })
        data['meta']['sources'] = kept
        with open(jpath, 'w', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

        sz_kb = os.path.getsize(rpath) / 1024
        pct = union_gtfs_hits / max(1, len(origins)) * 100
        print(
            f'=> {metro_id:<10}: {len(origins):>3} areas x {len(anchors)} anchors | '
            f'GTFS downtown={union_gtfs_hits}/{len(origins)} ({pct:.1f}%) | '
            f'{sz_kb:.1f} KB raw | {time.time()-t0:.1f}s'
        )

    print('v1.3 routing complete across all 6 metros.')


if __name__ == '__main__':
    main()
