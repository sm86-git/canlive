#!/usr/bin/env python3
"""
canlive v1.2 — Housing Precision Enrichment Pipeline

Enriches all 708 committed official areas across 6 Canadian metros with:
  1. StatCan 2021 Census Tract (CT) spatial join (3,814 CTs across 8 CMAs):
     - CT population & dwellings (Table 98-10-0014-01)
     - Household-weighted CT median total & after-tax income (Table 98-10-0058-01)
  2. Separated Tenure, Condominium Status & Structural Dwelling Type:
     - CSD-level Tenure x Structural Type (Table 98-10-0240-01)
     - Neighbourhood-level Tenure & Condo Status for Toronto 158 (Open Data XLSX)
     - CMA-level Condominium Status (Table 98-10-0256-01)
  3. Owner-estimated Median Dwelling Values (interpolated from 16 value brackets):
     - CSD-level Overall, Ground-Oriented & Apartment medians (Table 98-10-0257-01)
     - CMA fallback for municipalities < 5,000 population (Table 98-10-0256-01)
     - Recalculated priceToIncome ratios using sub-city income where available
  4. CMHC October 2026 Rental Market Report (RMR) Zone-Level Data:
     - Studio, 1BR, 2BR & 3BR+ average rents + quality letters (Table 1.1.2)
     - Zone vacancy rates (Table 1.1.1)
     - Rental condominium apartment rents where published (Table 4.1.2)
  5. Explicit housing confidence indicators ('high' | 'medium' | 'low')

Uses Python 3 stdlib only. Raw files are cached in scripts/raw/v12/ (gitignored).
"""

import csv
import http.client
import io
import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
RAW_DIR = os.path.join(os.path.dirname(__file__), 'raw')
V12_DIR = os.path.join(RAW_DIR, 'v12')
DATA_DIR = os.path.join(ROOT, 'data')

# Ordered 16 StatCan dwelling-value brackets from 98-10-0256 / 98-10-0257
VALUE_BRACKETS = [
    ('Less than $100,000', 0, 100000),
    ('$100,000 to $149,999', 100000, 150000),
    ('$150,000 to $199,999', 150000, 200000),
    ('$200,000 to $249,999', 200000, 250000),
    ('$250,000 to $299,999', 250000, 300000),
    ('$300,000 to $349,999', 300000, 350000),
    ('$350,000 to $399,999', 350000, 400000),
    ('$400,000 to $499,999', 400000, 500000),
    ('$500,000 to $599,999', 500000, 600000),
    ('$600,000 to $749,000', 600000, 750000),
    ('$750,000 to $999,999', 750000, 1000000),
    ('$1,000,000 to $1,249,999', 1000000, 1250000),
    ('$1,250,000 to $1,499,999', 1250000, 1500000),
    ('$1,500,000 to $1,749,999', 1500000, 1750000),
    ('$1,750,000 to $1,999,999', 1750000, 2000000),
    ('$2,000,000 and over', 2000000, 2500000),
]

BRACKET_MAP = {label: idx for idx, (label, _, _) in enumerate(VALUE_BRACKETS)}


def norm_dash(s):
    return re.sub(r'\s+', ' ', (s or '').replace('–', '-').replace('—', '-').replace('’', "'")).strip().lower()


def to_float(val):
    if val is None:
        return None
    s = str(val).strip().replace(',', '').replace('$', '').replace('%', '')
    if not s or s.upper() in ('..', '...', 'X', 'F', 'N/A', 'NA', 'NR', 'N/R', '**', '-', '—'):
        return None
    try:
        v = float(s)
        return v if math.isfinite(v) else None
    except ValueError:
        return None


def interpolate_bracket_median(bracket_counts):
    """Compute linear-interpolated median from ordered (low, high, count) value brackets.

    Returns integer rounded to nearest $1,000, or None when total count <= 0.
    For the open-ended top bracket ($2M+), returns midpoint/capped interpolation up to $2.5M.
    """
    valid = [(float(lo), float(hi), max(0.0, float(c or 0.0))) for lo, hi, c in bracket_counts]
    total = sum(c for _, _, c in valid)
    if total <= 0:
        return None
    target = total * 0.5
    cum = 0.0
    for lo, hi, c in valid:
        if c <= 0:
            continue
        if cum + c >= target:
            frac = (target - cum) / c
            est = lo + frac * (hi - lo)
            return int(round(est / 1000.0) * 1000)
        cum += c
    return int(round(valid[-1][0] / 1000.0) * 1000)


def classify_housing_confidence(income_scope, rent_scope, br2_quality, has_dwelling_value, has_tenure):
    """Classify housing data confidence level for a neighbourhood/area."""
    q = (br2_quality or '').strip().lower()
    if (
        income_scope in ('neighbourhood', 'census_tract')
        and rent_scope == 'zone'
        and q in ('a', 'b')
        and has_dwelling_value
        and has_tenure
    ):
        return 'high'
    if income_scope in ('neighbourhood', 'census_tract') and has_dwelling_value:
        return 'medium'
    return 'low'


def _xlsx_col_idx(ref):
    m = re.match(r'^([A-Z]+)', ref or '')
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def _read_xlsx_sheet_sparse(z, sheet_name):
    ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    wb = ET.fromstring(z.read('xl/workbook.xml'))
    rels = ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))
    rmap = {r.attrib['Id']: r.attrib['Target'] for r in rels}
    sst = []
    if 'xl/sharedStrings.xml' in z.namelist():
        root = ET.fromstring(z.read('xl/sharedStrings.xml'))
        for si in root.findall('m:si', ns):
            sst.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))
    for s in wb.findall('.//m:sheet', ns):
        if s.attrib['name'] == sheet_name:
            rid = s.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']
            tgt = rmap[rid].lstrip('/')
            if not tgt.startswith('xl/'):
                tgt = 'xl/' + tgt
            sh = ET.fromstring(z.read(tgt))
            rows = []
            for row in sh.findall('.//m:sheetData/m:row', ns):
                rm = {}
                for c in row.findall('m:c', ns):
                    ci = _xlsx_col_idx(c.attrib.get('r'))
                    t = c.attrib.get('t')
                    if t == 'inlineStr':
                        txt = ''.join(x.text or '' for x in c.findall('.//m:t', ns))
                    else:
                        v = c.find('m:v', ns)
                        if v is None or v.text is None:
                            txt = ''
                        elif t == 's':
                            txt = sst[int(v.text)]
                        else:
                            txt = v.text
                    if txt.strip():
                        rm[ci] = txt.strip()
                if rm:
                    rows.append(rm)
            return rows
    return []


def _extract_cmhc_pair(row_dict, cur_col, prev_col):
    """Extract (numeric_value, quality_letter, used_fallback) from sparse CMHC row."""
    cur_val = to_float(row_dict.get(cur_col))
    cur_q = (row_dict.get(cur_col + 1) or '').strip().lower()
    if cur_val is not None:
        return cur_val, (cur_q if cur_q in ('a', 'b', 'c', 'd') else None), False
    if prev_col is not None:
        prev_val = to_float(row_dict.get(prev_col))
        prev_q = (row_dict.get(prev_col + 1) or '').strip().lower()
        if prev_val is not None:
            return prev_val, (prev_q if prev_q in ('a', 'b', 'c', 'd') else None), True
    return None, None, False


def _detect_cmhc_bedroom_cols(rows):
    """Locate (oct26_col, oct25_col) pairs for studio, br1, br2, br3, total from header rows."""
    group_starts = {}
    period_row = None
    for r in rows[:6]:
        vals_l = {c: v.lower() for c, v in r.items()}
        if any(v in ('studio', 'bachelor') for v in vals_l.values()):
            for c, v in vals_l.items():
                if v in ('studio', 'bachelor'):
                    group_starts['studio'] = c
                elif v.startswith('1 bedroom'):
                    group_starts['br1'] = c
                elif v.startswith('2 bedroom'):
                    group_starts['br2'] = c
                elif v.startswith('3 bedroom'):
                    group_starts['br3'] = c
                elif v == 'total':
                    group_starts['total'] = c
        elif any(v.startswith('oct-') for v in vals_l.values()):
            period_row = r
    if not group_starts or not period_row:
        return None
    # Match each group start to its latest two Oct-YY columns inside [start, next_start)
    ordered = sorted(group_starts.items(), key=lambda kv: kv[1])
    out = {}
    for idx, (key, start_col) in enumerate(ordered):
        end_col = ordered[idx + 1][1] if idx + 1 < len(ordered) else 999
        oct_cols = sorted(
            [(c, v) for c, v in period_row.items() if start_col <= c < end_col and v.lower().startswith('oct-')],
            key=lambda kv: kv[0]
        )
        if not oct_cols:
            continue
        cur_col, cur_lbl = oct_cols[-1]
        prev_col, prev_lbl = oct_cols[-2] if len(oct_cols) >= 2 else (None, None)
        out[key] = (cur_col, cur_lbl, prev_col, prev_lbl)
    return out


def _detect_cmhc_vacant_cols(rows):
    """Detect Table 1.1.9 bedroom columns: {bed_key: (vac_col, vac_q_col, occ_col, occ_q_col)}."""
    bed_hdr = None
    sub_hdr = None
    for r in rows[:8]:
        vals = {c: v.lower() for c, v in r.items()}
        if bed_hdr is None and any('2 bedroom' in v for v in vals.values()):
            bed_hdr = r
        elif bed_hdr is not None and any('vacant' in v for v in vals.values()) and any('occupied' in v for v in vals.values()):
            sub_hdr = r
            break
    if not bed_hdr or not sub_hdr:
        return {}

    groups = []
    for c, v in sorted(bed_hdr.items()):
        vl = v.lower()
        if 'studio' in vl or 'bachelor' in vl:
            groups.append(('studio', c))
        elif '1 bedroom' in vl:
            groups.append(('br1', c))
        elif '2 bedroom' in vl:
            groups.append(('br2', c))
        elif '3 bedroom' in vl:
            groups.append(('br3', c))
        elif vl.strip() == 'total':
            groups.append(('total', c))

    out = {}
    for idx, (key, start_c) in enumerate(groups):
        end_c = groups[idx + 1][1] if idx + 1 < len(groups) else 999
        vac_c = occ_c = None
        for c, v in sorted(sub_hdr.items()):
            if start_c <= c < end_c:
                vl = v.lower()
                if 'vacant' in vl and vac_c is None:
                    vac_c = c
                elif 'occupied' in vl and occ_c is None:
                    occ_c = c
        if vac_c is not None and occ_c is not None:
            out[key] = (vac_c, vac_c + 1, occ_c, occ_c + 1)
    return out


def _extract_cmhc_single(row_dict, val_col, q_col):
    """Extract a single numeric rent cell and quality code (a/b/c/d); never zero-fill suppressed cells."""
    val = to_float(row_dict.get(val_col))
    if val is None or val <= 0:
        return None, None
    q = (row_dict.get(q_col) or '').strip().lower()
    if q not in ('a', 'b', 'c', 'd'):
        q = None
    return int(round(val)), q


def parse_cmhc_rmr_workbook(xlsx_bytes):
    """Parse CMHC RMR XLSX bytes into {zones, vacantZones, vacancy, condoRents, period}."""
    with zipfile.ZipFile(io.BytesIO(xlsx_bytes)) as z:
        zones = {}
        period = 'Oct 2026'
        fallback_period = 'Oct 2025'

        rent_rows = _read_xlsx_sheet_sparse(z, 'Table 1.1.2')
        bcols = _detect_cmhc_bedroom_cols(rent_rows)
        if bcols and 'br2' in bcols:
            period = bcols['br2'][1].replace('-', ' 20')
            if bcols['br2'][3]:
                fallback_period = bcols['br2'][3].replace('-', ' 20')
            for r in rent_rows:
                zname = (r.get(0) or '').strip()
                if not zname or zname.startswith('1.1.2') or zname == 'Zone' or zname.startswith('§'):
                    continue
                if zname.startswith(('Quality', 'a —', '**', 'Source:', '©')):
                    continue
                rents = {}
                quality = {}
                used_fb = False
                for key in ('studio', 'br1', 'br2', 'br3', 'total'):
                    if key not in bcols:
                        continue
                    cur_c, _, prev_c, _ = bcols[key]
                    val, q, fb = _extract_cmhc_pair(r, cur_c, prev_c)
                    if val is not None:
                        rents[key] = int(round(val))
                        if q:
                            quality[key] = q
                        if fb:
                            used_fb = True
                if rents:
                    zones[zname] = {
                        'rents': rents,
                        'quality': quality,
                        'usedFallbackPeriod': used_fb,
                        'fallbackPeriod': fallback_period if used_fb else None,
                    }

        vacancy = {}
        vac_rows = _read_xlsx_sheet_sparse(z, 'Table 1.1.1')
        vcols = _detect_cmhc_bedroom_cols(vac_rows)
        if vcols and 'total' in vcols:
            cur_c, _, prev_c, _ = vcols['total']
            for r in vac_rows:
                zname = (r.get(0) or '').strip()
                if not zname or zname.startswith('1.1.1') or zname == 'Zone' or zname.startswith('§'):
                    continue
                if zname.startswith(('Quality', 'a —', '**', 'Source:', '©')):
                    continue
                val, q, _ = _extract_cmhc_pair(r, cur_c, prev_c)
                if val is not None:
                    vacancy[zname] = {'vacancyPct': round(val, 1), 'quality': q}

        condo_rents = {}
        c_rows = _read_xlsx_sheet_sparse(z, 'Table 4.1.2')
        if c_rows:
            # Find 'Rental Condo Apts.' columns under 1 Bedroom / 2 Bedroom headers
            group_cols = {}
            sub_hdr = None
            for r in c_rows[:6]:
                vl = {c: v.lower() for c, v in r.items()}
                if any('2 bedroom' in v for v in vl.values()):
                    for c, v in vl.items():
                        if '1 bedroom' in v:
                            group_cols['br1'] = c
                        elif '2 bedroom' in v:
                            group_cols['br2'] = c
                        elif '3 bedroom' in v:
                            group_cols['br3'] = c
                elif any('rental condo' in v for v in vl.values()):
                    sub_hdr = r
            if group_cols and sub_hdr:
                ordered = sorted(group_cols.items(), key=lambda kv: kv[1])
                c_map = {}
                for idx, (k, start_c) in enumerate(ordered):
                    end_c = ordered[idx + 1][1] if idx + 1 < len(ordered) else 999
                    for c, v in sub_hdr.items():
                        if start_c <= c < end_c and 'rental condo' in v.lower():
                            c_map[k] = c
                            break
                for r in c_rows:
                    sub = (r.get(0) or '').strip()
                    if not sub or sub.startswith(('4.1.2', 'Condo Sub Area', '§', 'Quality', 'a —', '**', 'Other', 'Δ', '–', 'Source:', '©')):
                        continue
                    entry = {}
                    for k, cc in c_map.items():
                        val = to_float(r.get(cc))
                        if val is not None:
                            entry[k] = int(round(val))
                    if entry:
                        condo_rents[sub] = entry

        vacant_zones = {}
        t119_rows = _read_xlsx_sheet_sparse(z, 'Table 1.1.9')
        v119_cols = _detect_cmhc_vacant_cols(t119_rows) if t119_rows else {}
        if v119_cols:
            for r in t119_rows:
                zname = (r.get(0) or '').strip()
                if not zname or zname == 'Zone' or zname.startswith(('1.1.9', 'Y/N:', '§')):
                    continue
                if zname.startswith(('Quality', 'a —', '**', 'Source:', '©')):
                    continue
                vac_rents = {}
                vac_q = {}
                occ_rents = {}
                occ_q = {}
                for key in ('studio', 'br1', 'br2', 'br3', 'total'):
                    if key not in v119_cols:
                        continue
                    vc, vqc, oc, oqc = v119_cols[key]
                    vv, vq = _extract_cmhc_single(r, vc, vqc)
                    ov, oq = _extract_cmhc_single(r, oc, oqc)
                    if vv is not None:
                        vac_rents[key] = vv
                        if vq:
                            vac_q[key] = vq
                    if ov is not None:
                        occ_rents[key] = ov
                        if oq:
                            occ_q[key] = oq
                if vac_rents or occ_rents:
                    vacant_zones[zname] = {
                        'vacant': vac_rents,
                        'vacantQuality': vac_q,
                        'occupied': occ_rents,
                        'occupiedQuality': occ_q,
                    }

        return {
            'period': period,
            'fallbackPeriod': fallback_period,
            'zones': zones,
            'vacantZones': vacant_zones,
            'vacancy': vacancy,
            'condoRents': condo_rents,
        }


def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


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
    gt = geom['type']
    coords = geom['coordinates']
    polys = [coords] if gt == 'Polygon' else coords
    for poly in polys:
        if not poly:
            continue
        if point_in_ring(lng, lat, poly[0]):
            if not any(point_in_ring(lng, lat, hole) for hole in poly[1:]):
                return True
    return False


def geom_bbox(geom):
    gt = geom['type']
    coords = geom['coordinates']
    polys = [coords] if gt == 'Polygon' else coords
    minx = miny = 999.0
    maxx = maxy = -999.0
    for poly in polys:
        for pt in poly[0]:
            if pt[0] < minx: minx = pt[0]
            if pt[0] > maxx: maxx = pt[0]
            if pt[1] < miny: miny = pt[1]
            if pt[1] > maxy: maxy = pt[1]
    return (minx, miny, maxx, maxy)


def load_ct_tables():
    # 98-10-0014: CT pop & dwellings
    ct_pop = {}
    with zipfile.ZipFile(os.path.join(V12_DIR, 'statcan_98100014.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            c_pop = [c for c in rd.fieldnames if 'Population, 2021' in c][0]
            c_dw = [c for c in rd.fieldnames if 'Total private dwellings, 2021' in c][0]
            for r in rd:
                dg = r.get('DGUID') or ''
                if dg.startswith('2021S0507'):
                    p = to_float(r.get(c_pop))
                    dw = to_float(r.get(c_dw))
                    ct_pop[dg] = {
                        'pop2021': int(round(p)) if p is not None else 0,
                        'dwellings2021': int(round(dw)) if dw is not None else 0,
                    }

    # 98-10-0058: CT household median income & after-tax income
    ct_inc = {}
    with zipfile.ZipFile(os.path.join(V12_DIR, 'statcan_98100058.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(io.TextIOWrapper(f, encoding='utf-8-sig'))
            col_sz = [c for c in rd.fieldnames if 'Household size' in c][0]
            col_ht = [c for c in rd.fieldnames if 'Household type' in c][0]
            col_hh = [c for c in rd.fieldnames if 'Number of households (2021)' in c][0]
            col_tot = [c for c in rd.fieldnames if 'Median household total income (2020)' in c][0]
            col_at = [c for c in rd.fieldnames if 'Median household after-tax income (2020)' in c][0]
            for r in rd:
                dg = r.get('DGUID') or ''
                if not dg.startswith('2021S0507'):
                    continue
                if not norm_dash(r.get(col_sz)).startswith('total -'):
                    continue
                if not norm_dash(r.get(col_ht)).startswith('total -'):
                    continue
                hh = to_float(r.get(col_hh))
                inc = to_float(r.get(col_tot))
                at = to_float(r.get(col_at))
                if inc is not None:
                    ct_inc[dg] = {
                        'hh2021': int(round(hh)) if hh else 0,
                        'medianIncome': inc,
                        'afterTaxIncome': at,
                    }

    print(f'[1/5] Loaded StatCan CT tables: {len(ct_pop)} pop CTs, {len(ct_inc)} income CTs')
    return ct_pop, ct_inc


def norm_muni_key(name):
    s = norm_dash(name)
    # Preserve explicit City/Township/District disambiguators in parentheses
    s = re.sub(r'\(\s*(city|township|district)\s*\)', r' \1', s)
    s = re.sub(r'\s*\([^)]*\)\s*$', '', s)
    s = re.sub(r'\s*-\s*gatineau.*$', '', s)
    s = re.sub(r'[-]+', ' ', s)
    s = re.sub(r'\s+', ' ', s)
    return s.strip()


DISAMBIG_DGUIDS = {
    '2021A00055915001': ('59', 'langley township'),
    '2021A00055915002': ('59', 'langley city'),
    '2021A00055915046': ('59', 'north vancouver district'),
    '2021A00055915051': ('59', 'north vancouver city'),
}


def _fast_statcan_lines(raw_file, must_contain_all):
    text = io.TextIOWrapper(raw_file, encoding='utf-8-sig')
    header = next(text, None)
    if header is not None:
        yield header
    for line in text:
        if all(tok in line for tok in must_contain_all):
            yield line


def load_csd_tenure_and_values():
    # 98-10-0240: Tenure x Structural type by CSD
    tenure_by_key = defaultdict(lambda: {
        'total': 0.0, 'owner': 0.0, 'renter': 0.0,
        'owner_go': 0.0, 'owner_apt': 0.0, 'renter_apt': 0.0,
    })
    go_types = {'single-detached house', 'semi-detached house', 'row house'}
    apt_types = {
        'apartment in a building that has five or more storeys',
        'apartment in a building that has fewer than five storeys',
        'apartment or flat in a duplex',
    }
    target_dguid_prefixes = ('2021A0005',)  # CSDs

    with zipfile.ZipFile(os.path.join(V12_DIR, 'statcan_98100240.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(_fast_statcan_lines(f, ('2021A0005', 'Number of private households', 'Total - Household size', 'Total - Number of bedrooms')))
            c_sz = [c for c in rd.fieldnames if 'Household size' in c][0]
            c_br = [c for c in rd.fieldnames if 'Number of bedrooms' in c][0]
            c_st = [c for c in rd.fieldnames if 'Statistics' in c][0]
            c_ty = [c for c in rd.fieldnames if 'Structural type of dwelling' in c][0]
            c_tot = [c for c in rd.fieldnames if 'Tenure (4):Total' in c][0]
            c_own = [c for c in rd.fieldnames if 'Tenure (4):Owner' in c][0]
            c_rnt = [c for c in rd.fieldnames if 'Tenure (4):Renter' in c][0]
            for r in rd:
                dg = r.get('DGUID') or ''
                if not dg.startswith(target_dguid_prefixes):
                    continue
                if not norm_dash(r.get(c_sz)).startswith('total -'):
                    continue
                if not norm_dash(r.get(c_br)).startswith('total -'):
                    continue
                if (r.get(c_st) or '').strip().lower() != 'number of private households':
                    continue
                st_type = norm_dash(r.get(c_ty))
                geo_raw = r.get('GEO') or ''
                # Parse CSD code prefix (2021A00053520005 -> PR 35)
                pr = dg[9:11]
                if pr not in ('35', '59', '24', '48', '12', '46'):
                    continue
                muni_clean = re.sub(r'\s*\(\d+\).*$', '', geo_raw)
                muni_clean = re.sub(r'\s+(CY|T|TP|V|VL|C|DM|MU|RGM|RM|MD|M|PE)$', '', muni_clean).strip()
                k = DISAMBIG_DGUIDS.get(dg) or (pr, norm_muni_key(muni_clean))
                rec = tenure_by_key[k]

                tot_v = to_float(r.get(c_tot)) or 0.0
                own_v = to_float(r.get(c_own)) or 0.0
                rnt_v = to_float(r.get(c_rnt)) or 0.0
                if st_type.startswith('total -'):
                    rec['total'] = tot_v
                    rec['owner'] = own_v
                    rec['renter'] = rnt_v
                elif st_type in go_types:
                    rec['owner_go'] += own_v
                elif st_type in apt_types:
                    rec['owner_apt'] += own_v
                    rec['renter_apt'] += rnt_v

    tenure_out = {}
    for k, rec in tenure_by_key.items():
        if rec['total'] > 0:
            own_p = round(rec['owner'] / rec['total'] * 100, 1)
            rnt_p = round(rec['renter'] / rec['total'] * 100, 1)
            tenure_out[k] = {
                'ownerPct': own_p,
                'renterPct': rnt_p,
                'ownerGroundOrientedPct': round(rec['owner_go'] / rec['total'] * 100, 1),
                'ownerApartmentPct': round(rec['owner_apt'] / rec['total'] * 100, 1),
                'renterApartmentPct': round(rec['renter_apt'] / rec['total'] * 100, 1),
            }

    # 98-10-0257: Dwelling values by structural type (CSDs >= 5,000)
    val_csd_raw = defaultdict(lambda: {
        'all': [0.0] * len(VALUE_BRACKETS),
        'go': [0.0] * len(VALUE_BRACKETS),
        'apt': [0.0] * len(VALUE_BRACKETS),
    })
    with zipfile.ZipFile(os.path.join(V12_DIR, 'statcan_98100257.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(_fast_statcan_lines(f, ('2021A0005', 'Number of private households', 'Total - Age', 'Total - Presence', 'Total - Number of bedrooms')))
            c_age = [c for c in rd.fieldnames if 'Age of primary' in c][0]
            c_mtg = [c for c in rd.fieldnames if 'Presence of mortgage' in c][0]
            c_br = [c for c in rd.fieldnames if 'Number of bedrooms' in c][0]
            c_st = [c for c in rd.fieldnames if 'Statistics' in c][0]
            c_val = [c for c in rd.fieldnames if 'Value (owner-estimated)' in c][0]
            c_tot = [c for c in rd.fieldnames if 'Total - Structural type' in c][0]
            c_sdet = [c for c in rd.fieldnames if 'Single-detached house' in c][0]
            c_semi = [c for c in rd.fieldnames if 'Semi-detached house' in c][0]
            c_row = [c for c in rd.fieldnames if 'Row house' in c][0]
            c_a5p = [c for c in rd.fieldnames if 'five or more storeys' in c][0]
            c_a5m = [c for c in rd.fieldnames if 'fewer than five storeys' in c][0]
            c_dup = [c for c in rd.fieldnames if 'duplex' in c.lower()][0]
            for r in rd:
                dg = r.get('DGUID') or ''
                if not dg.startswith('2021A0005'):
                    continue
                pr = dg[9:11]
                if pr not in ('35', '59', '24', '48', '12', '46'):
                    continue
                if not norm_dash(r.get(c_age)).startswith('total -'):
                    continue
                if not norm_dash(r.get(c_mtg)).startswith('total -'):
                    continue
                if not norm_dash(r.get(c_br)).startswith('total -'):
                    continue
                if (r.get(c_st) or '').strip().lower() != 'number of private households':
                    continue
                blbl = (r.get(c_val) or '').strip()
                if blbl not in BRACKET_MAP:
                    continue
                bi = BRACKET_MAP[blbl]
                geo_raw = r.get('GEO') or ''
                muni_clean = re.sub(r'\s*\(\d+\).*$', '', geo_raw)
                muni_clean = re.sub(r'\s+(CY|T|TP|V|VL|C|DM|MU|RGM|RM|MD|M|PE)$', '', muni_clean).strip()
                k = DISAMBIG_DGUIDS.get(dg) or (pr, norm_muni_key(muni_clean))

                rec = val_csd_raw[k]
                rec['all'][bi] += to_float(r.get(c_tot)) or 0.0
                rec['go'][bi] += (
                    (to_float(r.get(c_sdet)) or 0.0)
                    + (to_float(r.get(c_semi)) or 0.0)
                    + (to_float(r.get(c_row)) or 0.0)
                )
                rec['apt'][bi] += (
                    (to_float(r.get(c_a5p)) or 0.0)
                    + (to_float(r.get(c_a5m)) or 0.0)
                    + (to_float(r.get(c_dup)) or 0.0)
                )

    def finalize_val_map(raw_map):
        out = {}
        for k, rec in raw_map.items():
            all_b = [(lo, hi, rec['all'][i]) for i, (_, lo, hi) in enumerate(VALUE_BRACKETS)]
            go_b = [(lo, hi, rec['go'][i]) for i, (_, lo, hi) in enumerate(VALUE_BRACKETS)]
            apt_b = [(lo, hi, rec['apt'][i]) for i, (_, lo, hi) in enumerate(VALUE_BRACKETS)]
            out[k] = {
                'medianDwellingValue': interpolate_bracket_median(all_b),
                'medianGroundOrientedValue': interpolate_bracket_median(go_b),
                'medianApartmentValue': interpolate_bracket_median(apt_b),
            }
        return out

    val_csd = finalize_val_map(val_csd_raw)

    # 98-10-0256: CMA-level Condominium Status & fallback dwelling values
    cma_condo_raw = defaultdict(lambda: {'total': 0.0, 'condo': 0.0, 'non_condo': 0.0})
    cma_val_raw = defaultdict(lambda: {
        'all': [0.0] * len(VALUE_BRACKETS),
        'go': [0.0] * len(VALUE_BRACKETS),
        'apt': [0.0] * len(VALUE_BRACKETS),
    })
    want_cmas = {'535', '537', '532', '933', '462', '825', '505', '205', '835', '421', '602'}
    with zipfile.ZipFile(os.path.join(V12_DIR, 'statcan_98100256.zip')) as z:
        cn = [n for n in z.namelist() if n.endswith('.csv') and 'MetaData' not in n][0]
        with z.open(cn) as f:
            rd = csv.DictReader(_fast_statcan_lines(f, ('2021S0503', 'Number of private households', 'Total - Age', 'Total - Presence', 'Total - Number of bedrooms')))
            c_cnd = [c for c in rd.fieldnames if 'Condominium status' in c][0]
            c_age = [c for c in rd.fieldnames if 'Age of primary' in c][0]
            c_mtg = [c for c in rd.fieldnames if 'Presence of mortgage' in c][0]
            c_br = [c for c in rd.fieldnames if 'Number of bedrooms' in c][0]
            c_st = [c for c in rd.fieldnames if 'Statistics' in c][0]
            c_val = [c for c in rd.fieldnames if 'Value (owner-estimated)' in c][0]
            c_tot = [c for c in rd.fieldnames if 'Total - Structural type' in c][0]
            c_sdet = [c for c in rd.fieldnames if 'Single-detached house' in c][0]
            c_semi = [c for c in rd.fieldnames if 'Semi-detached house' in c][0]
            c_row = [c for c in rd.fieldnames if 'Row house' in c][0]
            c_a5p = [c for c in rd.fieldnames if 'five or more storeys' in c][0]
            c_a5m = [c for c in rd.fieldnames if 'fewer than five storeys' in c][0]
            c_dup = [c for c in rd.fieldnames if 'duplex' in c.lower()][0]
            for r in rd:
                dg = r.get('DGUID') or ''
                if not dg.startswith('2021S0503'):
                    continue
                cma = dg[9:12]
                if cma not in want_cmas:
                    continue
                if not norm_dash(r.get(c_age)).startswith('total -'):
                    continue
                if not norm_dash(r.get(c_mtg)).startswith('total -'):
                    continue
                if not norm_dash(r.get(c_br)).startswith('total -'):
                    continue
                if (r.get(c_st) or '').strip().lower() != 'number of private households':
                    continue
                cnd = norm_dash(r.get(c_cnd))
                blbl = (r.get(c_val) or '').strip()
                tot_v = to_float(r.get(c_tot)) or 0.0
                if blbl.startswith('Total -'):
                    if cnd.startswith('total -'):
                        cma_condo_raw[cma]['total'] = tot_v
                    elif cnd == 'condominium':
                        cma_condo_raw[cma]['condo'] = tot_v
                    elif cnd == 'not condominium':
                        cma_condo_raw[cma]['non_condo'] = tot_v
                elif cnd.startswith('total -') and blbl in BRACKET_MAP:
                    bi = BRACKET_MAP[blbl]
                    rec = cma_val_raw[cma]
                    rec['all'][bi] += tot_v
                    rec['go'][bi] += (
                        (to_float(r.get(c_sdet)) or 0.0)
                        + (to_float(r.get(c_semi)) or 0.0)
                        + (to_float(r.get(c_row)) or 0.0)
                    )
                    rec['apt'][bi] += (
                        (to_float(r.get(c_a5p)) or 0.0)
                        + (to_float(r.get(c_a5m)) or 0.0)
                        + (to_float(r.get(c_dup)) or 0.0)
                    )

    cma_condo = {}
    for cma, rec in cma_condo_raw.items():
        if rec['total'] > 0:
            cma_condo[cma] = {
                'condoPct': round(rec['condo'] / rec['total'] * 100, 1),
                'nonCondoPct': round(rec['non_condo'] / rec['total'] * 100, 1),
            }
    cma_val = finalize_val_map(cma_val_raw)

    print(f'[2/5] Loaded CSD tenure ({len(tenure_out)}), CSD values ({len(val_csd)}), CMA condo ({len(cma_condo)})')
    return tenure_out, val_csd, cma_condo, cma_val


def load_toronto_nbhd_tenure_condo():
    """Extract exact neighbourhood-level Owner %, Renter %, Condo % from Toronto 158-model XLSX."""
    path = os.path.join(RAW_DIR, 'toronto_census_2021.xlsx')
    if not os.path.exists(path):
        return {}
    out = {}
    with zipfile.ZipFile(path) as z:
        ns = {'m': 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        sst = []
        if 'xl/sharedStrings.xml' in z.namelist():
            root = ET.fromstring(z.read('xl/sharedStrings.xml'))
            for si in root.findall('m:si', ns):
                sst.append(''.join(t.text or '' for t in si.findall('.//m:t', ns)))
        sh = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
        rows = {}
        for i, row in enumerate(sh.findall('.//m:sheetData/m:row', ns)):
            if i > 320:
                break
            rm = {}
            for c in row.findall('m:c', ns):
                ci = _xlsx_col_idx(c.attrib.get('r'))
                t = c.attrib.get('t')
                v = c.find('m:v', ns)
                if v is None or v.text is None:
                    continue
                rm[ci] = sst[int(v.text)] if t == 's' else v.text
            rows[i] = rm

        num_row = rows.get(1, {})
        col_to_hood = {}
        for ci, val in num_row.items():
            if ci == 0:
                continue
            fv = to_float(val)
            if fv is not None:
                col_to_hood[ci] = int(round(fv))

        def find_row(substr):
            for idx, rm in rows.items():
                lbl = (rm.get(0) or '').strip().lower()
                if substr in lbl:
                    return rm
            return {}

        r_ten_tot = find_row('total - private households by tenure')
        r_owner = rows.get(300, {})
        r_renter = rows.get(301, {})
        r_cnd_tot = find_row('total - occupied private dwellings by condominium status')
        r_condo = rows.get(304, {})
        r_noncondo = rows.get(305, {})

        for ci, hid in col_to_hood.items():
            ttot = to_float(r_ten_tot.get(ci)) or 0.0
            ctot = to_float(r_cnd_tot.get(ci)) or 0.0
            if ttot <= 0:
                continue
            rec = {
                'ownerPct': round((to_float(r_owner.get(ci)) or 0.0) / ttot * 100, 1),
                'renterPct': round((to_float(r_renter.get(ci)) or 0.0) / ttot * 100, 1),
            }
            if ctot > 0:
                rec['condoPct'] = round((to_float(r_condo.get(ci)) or 0.0) / ctot * 100, 1)
                rec['nonCondoPct'] = round((to_float(r_noncondo.get(ci)) or 0.0) / ctot * 100, 1)
            out[hid] = rec
    print(f'[3/5] Loaded Toronto 158-model tenure/condo for {len(out)} neighbourhoods')
    return out


# ---------------------------------------------------------------------------
# CMHC Zone Assignment — Delegated to Official Polygon Crosswalk (enrich_v21_accuracy.py)
# All heuristic keyword / lat-lng zone tables were removed in v2.1.
# ---------------------------------------------------------------------------

METRO_SPECS = [
    ('gta', '35', '535', None, 'data/gta-real.json', 'data/gta-boundaries.geojson'),
    ('vancouver', '59', '933', None, 'data/metros/vancouver-real.json', 'data/metros/vancouver-boundaries.geojson'),
    ('montreal', '24', '462', None, 'data/metros/montreal-real.json', 'data/metros/montreal-boundaries.geojson'),
    ('calgary', '48', '825', None, 'data/metros/calgary-real.json', 'data/metros/calgary-boundaries.geojson'),
    ('ottawa', '35', '505', None, 'data/metros/ottawa-real.json', 'data/metros/ottawa-boundaries.geojson'),
    ('halifax', '12', '205', None, 'data/metros/halifax-real.json', 'data/metros/halifax-boundaries.geojson'),
]


def main():
    # Ensure cached raw files exist
    required = [
        'statcan_98100014.zip', 'statcan_98100058.zip', 'statcan_98100240.zip',
        'statcan_98100256.zip', 'statcan_98100257.zip', 'ct_centroids_2021.json',
        'rmr-toronto-2026-en.xlsx', 'rmr-hamilton-2026-en.xlsx', 'rmr-oshawa-2026-en.xlsx',
        'rmr-vancouver-2026-en.xlsx', 'rmr-montreal-2026-en.xlsx', 'rmr-calgary-2026-en.xlsx',
        'rmr-ottawa-2026-en.xlsx', 'rmr-halifax-2026-en.xlsx',
    ]
    missing = [f for f in required if not os.path.isfile(os.path.join(V12_DIR, f))]
    if missing:
        print(f'ERROR: Missing v1.2 cached files in {V12_DIR}: {missing}', file=sys.stderr)
        print('Run: python3 scripts/fetch_open_data.py --download --only housing_v12', file=sys.stderr)
        sys.exit(1)

    ct_pop, ct_inc = load_ct_tables()
    tenure_csd, val_csd, cma_condo, cma_val = load_csd_tenure_and_values()
    to_nbhd_tc = load_toronto_nbhd_tenure_condo()

    with open(os.path.join(V12_DIR, 'ct_centroids_2021.json'), 'r', encoding='utf-8') as f:
        ct_centroids = json.load(f)

    # Parse all 8 CMHC October 2026 workbooks
    cmhc_books = {}
    for slug in ('toronto', 'hamilton', 'oshawa', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax'):
        with open(os.path.join(V12_DIR, f'rmr-{slug}-2026-en.xlsx'), 'rb') as f:
            cmhc_books[slug] = parse_cmhc_rmr_workbook(f.read())
    print(f'[4/5] Parsed 8 CMHC Oct 2026 RMR workbooks ({sum(len(b["zones"]) for b in cmhc_books.values())} total zones)')

    # Group CT centroids by CMA for fast spatial join
    cts_by_cma = defaultdict(list)
    for dg, info in ct_centroids.items():
        inc_rec = ct_inc.get(dg)
        pop_rec = ct_pop.get(dg)
        cts_by_cma[info['cma']].append({
            'dguid': dg,
            'lat': info['lat'],
            'lng': info['lng'],
            'pop2021': pop_rec['pop2021'] if pop_rec else 0,
            'dwellings2021': pop_rec['dwellings2021'] if pop_rec else 0,
            'hh2021': inc_rec['hh2021'] if inc_rec else 0,
            'medianIncome': inc_rec['medianIncome'] if inc_rec else None,
            'afterTaxIncome': inc_rec['afterTaxIncome'] if inc_rec else None,
        })

    for metro_id, pr_code, default_cma, zone_fn, rel_json, rel_geo in METRO_SPECS:
        jpath = os.path.join(ROOT, rel_json)
        gpath = os.path.join(ROOT, rel_geo)
        with open(jpath, 'r', encoding='utf-8') as f:
            data = json.load(f)
        with open(gpath, 'r', encoding='utf-8') as f:
            geo = json.load(f)

        geom_by_id = {ft['properties']['id']: ft['geometry'] for ft in geo['features']}
        # GTA spans CMAs 535 (Toronto), 537 (Burlington/Hamilton), and 532 (Oshawa/Durham)
        cma_pool = (
            cts_by_cma['535'] + cts_by_cma['537'] + cts_by_cma['532']
            if metro_id == 'gta'
            else cts_by_cma[default_cma]
        )

        # Compute municipality 2025/2021 pop growth ratios before updating sub-city pop2021
        muni_growth = {}
        for n in data['neighbourhoods']:
            c = n['census']
            if c.get('population2021', 0) > 0 and n['municipality'] not in muni_growth:
                muni_growth[n['municipality']] = c['population2025'] / c['population2021']

        conf_counts = defaultdict(int)
        ct_upgraded = 0
        val_filled = 0
        distinct_zones = set()

        for n in data['neighbourhoods']:
            c = n['census']
            muni = n['municipality']
            mkey = (pr_code, norm_muni_key(muni))
            area_cma = default_cma
            if metro_id == 'gta':
                if muni == 'Burlington':
                    area_cma = '537'
                elif muni in ('Oshawa', 'Whitby', 'Clarington'):
                    area_cma = '532'

            # 1. Spatial join to 2021 Census Tracts
            geom = geom_by_id.get(n['id'])
            matched_cts = []
            ct_method = 'none'
            if geom:
                bx = geom_bbox(geom)
                for ct in cma_pool:
                    if bx[0] <= ct['lng'] <= bx[2] and bx[1] <= ct['lat'] <= bx[3]:
                        if point_in_geom(ct['lng'], ct['lat'], geom):
                            matched_cts.append(ct)
                if matched_cts:
                    ct_method = 'inside'
                else:
                    nearest = min(cma_pool, key=lambda ct: haversine_km(n['lat'], n['lng'], ct['lat'], ct['lng']))
                    if haversine_km(n['lat'], n['lng'], nearest['lat'], nearest['lng']) <= 2.5:
                        matched_cts = [nearest]
                        ct_method = 'nearest'

            hh_inc = [(ct['hh2021'], ct['medianIncome']) for ct in matched_cts if ct['hh2021'] > 0 and ct['medianIncome'] is not None]
            hh_at = [(ct['hh2021'], ct['afterTaxIncome']) for ct in matched_cts if ct['hh2021'] > 0 and ct['afterTaxIncome'] is not None]
            ct_med_inc = int(round(sum(w * v for w, v in hh_inc) / sum(w for w, _ in hh_inc))) if hh_inc else None
            ct_at_inc = int(round(sum(w * v for w, v in hh_at) / sum(w for w, _ in hh_at))) if hh_at else None
            ct_pop_sum = sum(ct['pop2021'] for ct in matched_cts)

            is_toronto_hood = metro_id == 'gta' and n['region'] == 'Toronto'
            if is_toronto_hood:
                income_scope = 'neighbourhood'
                if ct_at_inc is not None:
                    c['afterTaxIncome'] = ct_at_inc
            elif n['geoLevel'] != 'Municipality' and ct_med_inc is not None:
                c['medianIncome'] = ct_med_inc
                if ct_at_inc is not None:
                    c['afterTaxIncome'] = ct_at_inc
                income_scope = 'census_tract'
                ct_upgraded += 1
                if ct_method == 'inside' and ct_pop_sum > 0:
                    gf = muni_growth.get(muni, 1.0)
                    c['population2021'] = ct_pop_sum
                    c['population2025'] = int(round(ct_pop_sum * gf))
                    c['densityPerKm2'] = int(round(ct_pop_sum / max(0.1, n['areaKm2'])))
                    c['popIsCityWide'] = False
            else:
                income_scope = 'municipality'
                if ct_at_inc is not None:
                    c['afterTaxIncome'] = ct_at_inc

            # 2. Tenure & Condominium Status
            trec = tenure_csd.get(mkey)
            if is_toronto_hood and n.get('hoodId') in to_nbhd_tc:
                ntc = to_nbhd_tc[n['hoodId']]
                c['ownerPct'] = ntc['ownerPct']
                c['renterPct'] = ntc['renterPct']
                if 'condoPct' in ntc:
                    c['condoPct'] = ntc['condoPct']
                    c['nonCondoPct'] = ntc['nonCondoPct']
                    condo_scope = 'neighbourhood'
                else:
                    condo_scope = 'cma'
                tenure_scope = 'neighbourhood'
                if trec:
                    c['ownerGroundOrientedPct'] = trec['ownerGroundOrientedPct']
                    c['ownerApartmentPct'] = trec['ownerApartmentPct']
                    c['renterApartmentPct'] = trec['renterApartmentPct']
            elif trec:
                c['ownerPct'] = trec['ownerPct']
                c['renterPct'] = trec['renterPct']
                c['ownerGroundOrientedPct'] = trec['ownerGroundOrientedPct']
                c['ownerApartmentPct'] = trec['ownerApartmentPct']
                c['renterApartmentPct'] = trec['renterApartmentPct']
                tenure_scope = 'municipality'
                cc = cma_condo.get(area_cma)
                if cc:
                    c['condoPct'] = cc['condoPct']
                    c['nonCondoPct'] = cc['nonCondoPct']
                    condo_scope = 'cma'
                else:
                    condo_scope = 'unavailable'
            else:
                tenure_scope = 'unavailable'
                condo_scope = 'unavailable'

            # 3. Owner-estimated Median Dwelling Values (preserve Toronto neighbourhood values)
            vrec = val_csd.get(mkey) or cma_val.get(area_cma)
            if is_toronto_hood and c.get('medianDwellingValue'):
                val_scope = 'neighbourhood'
                if vrec:
                    c['medianGroundOrientedValue'] = vrec['medianGroundOrientedValue']
                    c['medianApartmentValue'] = vrec['medianApartmentValue']
            elif vrec and vrec.get('medianDwellingValue'):
                c['medianDwellingValue'] = vrec['medianDwellingValue']
                c['medianGroundOrientedValue'] = vrec['medianGroundOrientedValue']
                c['medianApartmentValue'] = vrec['medianApartmentValue']
                val_scope = 'municipality' if mkey in val_csd else 'cma'
                val_filled += 1
            else:
                val_scope = 'unavailable'

            if c.get('medianDwellingValue') and c.get('medianIncome'):
                c['priceToIncome'] = round(c['medianDwellingValue'] / c['medianIncome'], 1)

            # 4. CMHC Oct 2026 Zone-Level Rents — delegated to enrich_v21_accuracy.run_cmhc_crosswalk()
            if zone_fn is None:
                n.setdefault('housing', {}).update({
                    'ctCount': len(matched_cts),
                    'ctMatchMethod': ct_method,
                    'incomeScope': income_scope,
                    'tenureScope': tenure_scope,
                    'condoScope': condo_scope,
                    'dwellingValueScope': val_scope,
                })
                continue
            book_slug, zname, condo_sub, rent_scope = zone_fn(n)
            book = cmhc_books[book_slug]
            zdata = book['zones'].get(zname)
            if not zdata:
                raise RuntimeError(f'{metro_id}:{n["id"]} mapped to missing CMHC zone {book_slug}:{zname!r} (available: {list(book["zones"].keys())[:6]})')
            # If br2 is suppressed at the zone level, fall back to CMA aggregate br2
            rents = dict(zdata['rents'])
            quality = dict(zdata['quality'])
            if 'br2' not in rents:
                cma_key = [k for k in book['zones'] if k.endswith('CMA')]
                if cma_key and 'br2' in book['zones'][cma_key[0]]['rents']:
                    rents['br2'] = book['zones'][cma_key[0]]['rents']['br2']
                    quality['br2'] = book['zones'][cma_key[0]]['quality'].get('br2')
            if 'br2' not in rents:
                raise RuntimeError(f'{metro_id}:{n["id"]} zone {book_slug}:{zname} missing br2 rent')

            vinfo = book['vacancy'].get(zname) or {}
            condo_rent = book['condoRents'].get(condo_sub) if condo_sub else None
            distinct_zones.add(f'{book_slug}:{zname}')

            confidence = classify_housing_confidence(
                income_scope=income_scope,
                rent_scope=rent_scope,
                br2_quality=quality.get('br2'),
                has_dwelling_value=c.get('medianDwellingValue') is not None,
                has_tenure=c.get('ownerPct') is not None and c.get('renterPct') is not None,
            )
            conf_counts[confidence] += 1

            # Sync legacy cmhcRent2Br2025 key for backward compatibility
            c['cmhcRent2Br2025'] = rents['br2']

            n['housing'] = {
                'rentZone': zname,
                'rentZoneSource': book_slug.title() + ' RMR',
                'rentPeriod': book['period'],
                'rentScope': rent_scope,
                'usedFallbackPeriod': bool(zdata.get('usedFallbackPeriod')),
                'rents': rents,
                'rentQuality': quality,
                'vacancyPct': vinfo.get('vacancyPct'),
                'vacancyQuality': vinfo.get('quality'),
                'condoRents': condo_rent,
                'ctCount': len(matched_cts),
                'ctMatchMethod': ct_method,
                'incomeScope': income_scope,
                'tenureScope': tenure_scope,
                'condoScope': condo_scope,
                'dwellingValueScope': val_scope,
                'confidence': confidence,
            }

        # Update meta.sources cleanly
        sources = data.get('meta', {}).get('sources', [])
        kept = [s for s in sources if s.get('category') not in ('Housing & Rents (v1.2)', 'Census Tracts (v1.2)')]
        kept.append({
            'category': 'Housing & Rents (v1.2)',
            'name': 'CMHC Oct 2026 Rental Market Report Zone Tables (Studio/1BR/2BR/3BR+, Vacancy & Condo Rents) + StatCan 98-10-0240 / 98-10-0256 / 98-10-0257',
            'period': 'Oct 2026 / 2021 Census',
            'url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
        })
        kept.append({
            'category': 'Census Tracts (v1.2)',
            'name': 'Statistics Canada 2021 Census Tract Population (98-10-0014) & Household Income (98-10-0058)',
            'period': '2021 Census',
            'url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810005801',
        })
        data['meta']['sources'] = kept

        with open(jpath, 'w', encoding='utf-8') as f:
            json.dump(data, f, separators=(',', ':'), ensure_ascii=False)

        print(
            f'  -> {metro_id:<10}: {len(data["neighbourhoods"]):>3} areas | '
            f'CT-upgraded={ct_upgraded:>3} | val-filled={val_filled:>3} | '
            f'zones={len(distinct_zones):>2} | conf={dict(sorted(conf_counts.items()))}'
        )

    import enrich_v21_accuracy as v21
    v21.run_cmhc_crosswalk()
    print('[5/5] v1.2 housing + official CMHC 2026 polygon crosswalk complete.')


if __name__ == '__main__':
    main()
