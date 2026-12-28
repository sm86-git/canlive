#!/usr/bin/env python3
"""
Local QA benchmark: compare CanLive's open-data GTFS transit & OSRM driving estimates
against Google Maps (Routes API v2 with automatic fallback to Directions API).

Usage:
  GOOGLE_MAPS_API_KEY="..." python3 scripts/verify_google_commutes.py --preset post1
  GOOGLE_MAPS_API_KEY="..." python3 scripts/verify_google_commutes.py --preset gta
  GOOGLE_MAPS_API_KEY="..." python3 scripts/verify_google_commutes.py --preset national

Notes:
  - Strictly for local QA verification (never writes Google outputs into data/routing/*.json).
  - Never prints or logs the API key.
  - Uses a regular non-holiday weekday morning (Wed Jan 13, 2027: 08:30 AM arrival for transit,
    07:45 AM departure for TRAFFIC_AWARE driving).
"""

import argparse
import datetime
import json
import os
import subprocess
import sys
import urllib.parse

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))

# Standard UTC offset in winter (January) per metro
METRO_UTC_OFFSET_HOURS = {
    'gta': -5,
    'ottawa': -5,
    'hamilton': -5,
    'montreal': -5,
    'quebec': -5,
    'halifax': -4,
    'winnipeg': -6,
    'calgary': -7,
    'edmonton': -7,
    'vancouver': -8,
}

PRESETS = {
    'post1': [
        ('gta', 'gta-oakville-w3-old-oakville-eastlake'),
        ('gta', 'to-100'),
        ('gta', 'gta-mississauga-port-credit'),
        ('gta', 'gta-ajax-w1-west-pickering-village'),
        ('gta', 'to-160'),
    ],
    'gta': [
        ('gta', 'gta-oakville-w3-old-oakville-eastlake'),
        ('gta', 'to-100'),
        ('gta', 'gta-mississauga-port-credit'),
        ('gta', 'gta-ajax-w1-west-pickering-village'),
        ('gta', 'to-160'),
        ('gta', 'to-037'),
        ('gta', 'gta-markham-w3-unionville'),
        ('gta', 'gta-brampton-w1-downtown-queen-w'),
        ('gta', 'to-121'),
    ],
    'national': [
        ('gta', 'gta-oakville-w3-old-oakville-eastlake'),
        ('gta', 'gta-mississauga-port-credit'),
        ('gta', 'to-160'),
        ('vancouver', 'van-richmond'),
        ('montreal', 'mtl-lasalle'),
        ('ottawa', 'ott-vanier-north'),
        ('calgary', 'yyc-marlborough'),
        ('edmonton', 'yeg-north-glenora'),
        ('winnipeg', 'ywg-st-johns'),
        ('hamilton', 'yhm-gibson'),
    ],
}


def _future_wednesday_timestamps(metro_id):
    """Return ISO-8601 & Unix timestamps for Wed Jan 13, 2027 (08:30 arrival / 07:45 departure)."""
    off_h = METRO_UTC_OFFSET_HOURS.get(metro_id, -5)
    tz = datetime.timezone(datetime.timedelta(hours=off_h))
    arr_dt = datetime.datetime(2027, 1, 13, 8, 30, 0, tzinfo=tz).astimezone(datetime.timezone.utc)
    dep_dt = datetime.datetime(2027, 1, 13, 7, 45, 0, tzinfo=tz).astimezone(datetime.timezone.utc)
    return (
        arr_dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
        int(arr_dt.timestamp()),
        dep_dt.strftime('%Y-%m-%dT%H:%M:%SZ'),
        int(dep_dt.timestamp()),
    )


def _curl_json(url, method='GET', headers=None, body=None):
    cmd = ['curl', '-sS', '--max-time', '25', '-X', method]
    for k, v in (headers or {}).items():
        cmd.extend(['-H', f'{k}: {v}'])
    if body is not None:
        cmd.extend(['-d', json.dumps(body)])
    cmd.append(url)
    out = subprocess.check_output(cmd, text=True)
    return json.loads(out)


def query_routes_v2(api_key, orig, dest, mode, arr_iso, dep_iso):
    url = 'https://routes.googleapis.com/directions/v2:computeRoutes'
    body = {
        'origin': {'location': {'latLng': {'latitude': orig[0], 'longitude': orig[1]}}},
        'destination': {'location': {'latLng': {'latitude': dest[0], 'longitude': dest[1]}}},
        'travelMode': 'TRANSIT' if mode == 'transit' else 'DRIVE',
    }
    if mode == 'transit':
        body['arrivalTime'] = arr_iso
        field_mask = 'routes.duration,routes.distanceMeters,routes.legs.steps.transitDetails'
    else:
        body['routingPreference'] = 'TRAFFIC_AWARE'
        body['departureTime'] = dep_iso
        field_mask = 'routes.duration,routes.staticDuration,routes.distanceMeters'

    headers = {
        'Content-Type': 'application/json',
        'X-Goog-Api-Key': api_key,
        'X-Goog-FieldMask': field_mask,
    }
    res = _curl_json(url, method='POST', headers=headers, body=body)
    if 'error' in res:
        return None, f"routes_v2_err:{res['error'].get('status') or res['error'].get('message')}"
    routes = res.get('routes') or []
    if not routes:
        return None, 'routes_v2_empty'
    r0 = routes[0]
    dur_s = int(str(r0.get('duration', '0s')).rstrip('s') or 0)
    dist_km = round((r0.get('distanceMeters') or 0) / 1000.0, 1)
    stat_s = int(str(r0.get('staticDuration', '0s')).rstrip('s') or 0) if r0.get('staticDuration') else None
    lines = []
    if mode == 'transit':
        for leg in r0.get('legs') or []:
            for st in leg.get('steps') or []:
                td = st.get('transitDetails')
                if td and td.get('transitLine'):
                    tl = td['transitLine']
                    nm = tl.get('nameShort') or tl.get('name') or ''
                    if nm and nm not in lines:
                        lines.append(nm)
    return {
        'mins': int(round(dur_s / 60.0)),
        'staticMins': int(round(stat_s / 60.0)) if stat_s else None,
        'km': dist_km,
        'lines': lines,
        'api': 'routes_v2',
    }, None


def query_directions_legacy(api_key, orig, dest, mode, arr_unix, dep_unix):
    params = {
        'origin': f'{orig[0]:.5f},{orig[1]:.5f}',
        'destination': f'{dest[0]:.5f},{dest[1]:.5f}',
        'mode': 'transit' if mode == 'transit' else 'driving',
        'key': api_key,
    }
    if mode == 'transit':
        params['arrival_time'] = str(arr_unix)
    else:
        params['departure_time'] = str(dep_unix)
        params['traffic_model'] = 'best_guess'
    url = 'https://maps.googleapis.com/maps/api/directions/json?' + urllib.parse.urlencode(params)
    res = _curl_json(url)
    if res.get('status') != 'OK':
        return None, f"directions_err:{res.get('status')}:{res.get('error_message', '')[:80]}"
    leg = res['routes'][0]['legs'][0]
    dur_obj = leg.get('duration_in_traffic') if mode == 'drive' and leg.get('duration_in_traffic') else leg.get('duration')
    dur_s = dur_obj['value']
    stat_s = leg['duration']['value'] if mode == 'drive' else None
    dist_km = round(leg['distance']['value'] / 1000.0, 1)
    lines = []
    if mode == 'transit':
        for st in leg.get('steps') or []:
            td = st.get('transit_details')
            if td and td.get('line'):
                nm = td['line'].get('short_name') or td['line'].get('name') or ''
                if nm and nm not in lines:
                    lines.append(nm)
    return {
        'mins': int(round(dur_s / 60.0)),
        'staticMins': int(round(stat_s / 60.0)) if stat_s else None,
        'km': dist_km,
        'lines': lines,
        'api': 'directions_legacy',
    }, None


def query_google(api_key, orig, dest, mode, arr_iso, arr_unix, dep_iso, dep_unix):
    res, err = query_routes_v2(api_key, orig, dest, mode, arr_iso, dep_iso)
    if res is not None:
        return res, None
    res2, err2 = query_directions_legacy(api_key, orig, dest, mode, arr_unix, dep_unix)
    if res2 is not None:
        return res2, None
    return None, f'{err} | {err2}'


def load_metro(metro_id):
    dp = os.path.join(ROOT, 'data', 'gta-real.json' if metro_id == 'gta' else f'metros/{metro_id}-real.json')
    rp = os.path.join(ROOT, 'data', 'routing', f'{metro_id}-routing.json')
    data = json.load(open(dp, encoding='utf-8'))
    rt = json.load(open(rp, encoding='utf-8'))
    by_id = {n['id']: n for n in data['neighbourhoods']}
    return by_id, rt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--preset', choices=sorted(PRESETS.keys()), default='post1')
    args = ap.parse_args()

    api_key = os.environ.get('GOOGLE_MAPS_API_KEY', '').strip()
    if not api_key:
        print('Missing GOOGLE_MAPS_API_KEY environment variable.', file=sys.stderr)
        sys.exit(2)

    cache = {}
    print(f'Benchmarking preset={args.preset} (Wed Jan 13, 2027 · 08:30 AM transit / 07:45 AM drive)\n')
    hdr = f"{'Area':<36} | {'CL Tr':>6} {'GM Tr':>6} {'ΔTr':>5} {'GM Lines':<18} | {'CL Dr':>6} {'GM Dr':>6} {'ΔDr':>5} {'km(CL/GM)':>11}"
    print(hdr)
    print('-' * len(hdr))

    for metro_id, area_id in PRESETS[args.preset]:
        if metro_id not in cache:
            cache[metro_id] = load_metro(metro_id)
        by_id, rt = cache[metro_id]
        n = by_id.get(area_id)
        if not n:
            # Fallback substring search
            n = next((x for x in by_id.values() if area_id.split('-')[-1] in x['id']), None)
        if not n:
            print(f'  [skip] {metro_id}:{area_id} not found')
            continue
        anc = rt['anchors'][0]
        cl = rt['routes'][n['id']][anc['id']]
        orig = (n['lat'], n['lng'])
        dest = (anc['lat'], anc['lng'])
        arr_iso, arr_unix, dep_iso, dep_unix = _future_wednesday_timestamps(metro_id)

        gm_tr, err_tr = query_google(api_key, orig, dest, 'transit', arr_iso, arr_unix, dep_iso, dep_unix)
        gm_dr, err_dr = query_google(api_key, orig, dest, 'drive', arr_iso, arr_unix, dep_iso, dep_unix)

        cl_t = cl.get('t')
        cl_d = cl.get('d')
        cl_km = cl.get('km')
        tr_s = f"{gm_tr['mins']}m" if gm_tr else 'ERR'
        tr_diff = f"{cl_t - gm_tr['mins']:+d}m" if (gm_tr and cl_t is not None) else '—'
        lines_s = ','.join((gm_tr or {}).get('lines') or [])[:18] or (err_tr[:18] if err_tr else '')
        dr_s = f"{gm_dr['mins']}m" if gm_dr else 'ERR'
        dr_diff = f"{cl_d - gm_dr['mins']:+d}m" if (gm_dr and cl_d is not None) else '—'
        km_s = f"{cl_km}/{gm_dr['km']}" if gm_dr else f"{cl_km}/ERR"

        print(f"{n['name'][:36]:<36} | {str(cl_t)+'m':>6} {tr_s:>6} {tr_diff:>5} {lines_s:<18} | {str(cl_d)+'m':>6} {dr_s:>6} {dr_diff:>5} {km_s:>11}")
        if err_tr or err_dr:
            print(f"    detail: tr={err_tr} | dr={err_dr}")


if __name__ == '__main__':
    main()
