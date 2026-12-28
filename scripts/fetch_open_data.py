#!/usr/bin/env python3
"""
canlive — Canadian Livability & Neighbourhood Open-Data Fetcher & Cache Audit CLI

Registry of all official Canadian federal, provincial, and municipal open-data
feeds consumed by the ETL scripts (`build_gta_open_data.py`,
`build_canada_metros.py`, and `build_overlays.py`).

Uses Python 3.11+ standard library only (zero external packages).

Usage:
  python3 scripts/fetch_open_data.py --list
  python3 scripts/fetch_open_data.py --check
  python3 scripts/fetch_open_data.py --download
  python3 scripts/fetch_open_data.py --download --only statcan
  python3 scripts/fetch_open_data.py --download --only gta --refresh
"""

import argparse
import hashlib
import http.client
import os
import sys
import urllib.error
import urllib.request

RAW_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'raw')

# Registry of upstream open-data feeds.
# `direct_url` is set for stable direct file downloads (e.g., Statistics Canada CSV ZIPs).
# Portal/ArcGIS feeds whose download URLs rotate list their canonical landing page in `portal_url`.
SOURCES = [
    # --- Federal / National (Statistics Canada & ECCC) ---
    {
        'id': 'statcan_17100155',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_17100155.zip',
        'label': 'StatCan Table 17-10-0155-01 — 2025 CSD Population Estimates',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/17100155-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1710015501',
    },
    {
        'id': 'statcan_34100133',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_34100133.zip',
        'label': 'StatCan Table 34-10-0133-01 — CMHC Average 2BR Rents',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/34100133-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3410013301',
    },
    {
        'id': 'statcan_35100026',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_35100026.zip',
        'label': 'StatCan Table 35-10-0026-01 — CMA Crime Severity Index (2025)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/35100026-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601',
    },
    {
        'id': 'statcan_35100188',
        'metro': 'gta',
        'group': 'statcan',
        'target': 'statcan_35100188.zip',
        'label': 'StatCan Table 35-10-0188-01 — Police Service CSI (GTA 2025)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/35100188-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510018801',
    },
    {
        'id': 'statcan_98100002',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_98100002.zip',
        'label': 'StatCan Census Table 98-10-0002-01 — Population & Dwellings',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100002-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810000201',
    },
    {
        'id': 'statcan_98100041',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_98100041.zip',
        'label': 'StatCan Census Table 98-10-0041-01 — Structural Dwelling Type',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100041-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810004101',
    },
    {
        'id': 'statcan_98100057',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_98100057.zip',
        'label': 'StatCan Census Table 98-10-0057-01 — Median Total Income',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100057-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810005701',
    },
    {
        'id': 'statcan_98100255',
        'metro': 'national',
        'group': 'statcan',
        'target': 'statcan_98100255.zip',
        'label': 'StatCan Census Table 98-10-0255-01 — Shelter Cost Stress',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100255-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025501',
    },
    {
        'id': 'eccc_climate_live',
        'metro': 'national',
        'group': 'eccc',
        'target': None,
        'label': 'ECCC MSC GeoMet API — Climate Normals & Live Hourly AQHI (live API, no cache)',
        'license': 'Open Government Licence – Canada',
        'direct_url': None,
        'portal_url': 'https://api.weather.gc.ca/',
    },
    # --- GTA & Ontario ---
    {
        'id': 'toronto_neighbourhoods',
        'metro': 'gta',
        'group': 'gta',
        'target': 'toronto_neighbourhoods.geojson',
        'label': 'City of Toronto 158 Official Neighbourhood Boundaries',
        'license': 'Open Government Licence – Toronto',
        'direct_url': None,
        'portal_url': 'https://open.toronto.ca/dataset/neighbourhoods/',
    },
    {
        'id': 'toronto_census_2021',
        'metro': 'gta',
        'group': 'gta',
        'target': 'toronto_census_2021.xlsx',
        'label': 'City of Toronto 2021 Census 158-Neighbourhood Profile',
        'license': 'Open Government Licence – Toronto',
        'direct_url': 'https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/6e19a90f-971c-46b3-852c-0c48c436d1fc/resource/19d4a806-7385-4889-acf2-256f1e079060/download/nbhd_2021_census_profile_full_158model.xlsx',
        'portal_url': 'https://open.toronto.ca/dataset/neighbourhood-profiles/',
    },
    {
        'id': 'toronto_crime',
        'metro': 'gta',
        'group': 'gta',
        'target': 'toronto_crime.csv',
        'label': 'Toronto Police Service Neighbourhood Crime Rates (2014–2025)',
        'license': 'Open Government Licence – Toronto',
        'direct_url': None,
        'portal_url': 'https://data.torontopolice.on.ca/',
    },
    {
        'id': 'toronto_greenspaces',
        'metro': 'gta',
        'group': 'gta',
        'target': 'toronto_greenspaces.geojson',
        'label': 'City of Toronto Green Spaces & Ravines GIS',
        'license': 'Open Government Licence – Toronto',
        'direct_url': None,
        'portal_url': 'https://open.toronto.ca/dataset/green-spaces/',
    },
    {
        'id': 'toronto_libraries',
        'metro': 'gta',
        'group': 'gta',
        'target': 'toronto_libraries.kml',
        'label': 'Toronto Public Library Branch Locations (KML)',
        'license': 'Open Government Licence – Toronto',
        'direct_url': None,
        'portal_url': 'https://open.toronto.ca/dataset/library-branch-general-information/',
    },
    {
        'id': 'ttc_gtfs',
        'metro': 'gta',
        'group': 'gta',
        'target': 'ttc_gtfs.zip',
        'label': 'TTC Merged GTFS Routes & Schedules',
        'license': 'Open Government Licence – Toronto',
        'direct_url': None,
        'portal_url': 'https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/',
    },
    {
        'id': 'go_gtfs',
        'metro': 'gta',
        'group': 'gta',
        'target': 'go_gtfs.zip',
        'label': 'Metrolinx GO Transit GTFS Schedules',
        'license': 'Open Government Licence – Ontario / Metrolinx',
        'direct_url': None,
        'portal_url': 'https://www.gotransit.com/en/partner-with-us/software-developers',
    },
    {
        'id': 'ontario_schools',
        'metro': 'gta',
        'group': 'ontario',
        'target': 'ontario_schools_2024_25.xlsx',
        'label': 'Ontario Ministry of Education 2024–25 EQAO & Demographics (GTA, Ottawa + Hamilton)',
        'license': 'Open Government Licence – Ontario',
        'direct_url': 'https://data.ontario.ca/dataset/d85f68c5-fcb0-4b4d-aec5-3047db47dcd5/resource/f75540ed-59eb-49ab-ac43-976d563b3a65/download/new_sif_data_2024_25_final_en_nov_2026.xlsx',
        'portal_url': 'https://data.ontario.ca/dataset/school-information-and-student-demographics',
    },
    {
        'id': 'ontario_lio_parks',
        'metro': 'gta',
        'group': 'ontario',
        'target': 'ontario_muni_parks.geojson',
        'label': 'Ontario LIO Municipal Parks GIS',
        'license': 'Open Government Licence – Ontario / Municipal',
        'direct_url': None,
        'portal_url': 'https://geohub.lio.gov.on.ca/',
    },
    {
        'id': 'ontario_prov_parks',
        'metro': 'gta',
        'group': 'ontario',
        'target': 'ontario_prov_parks.geojson',
        'label': 'Ontario LIO Regulated Provincial Parks GIS',
        'license': 'Open Government Licence – Ontario',
        'direct_url': None,
        'portal_url': 'https://geohub.lio.gov.on.ca/',
    },
    {
        'id': 'gta_905_municipalities',
        'metro': 'gta',
        'group': 'ontario',
        'target': 'gta_905_municipalities.geojson',
        'label': 'Ontario MNR Lower-Tier Municipal Boundaries (24 GTA 905)',
        'license': 'Open Government Licence – Ontario',
        'direct_url': None,
        'portal_url': 'https://geohub.lio.gov.on.ca/',
    },
    {
        'id': 'yrp_2024_by_muni',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/yrp_2024_by_muni.json',
        'label': 'York Regional Police 2024 Municipal Occurrences',
        'license': 'York Region Open Data Licence',
        'direct_url': None,
        'portal_url': 'https://data.yrp.ca/',
    },
    # --- GTA 905 Sub-City Boundaries (10 Major Cities) ---
    {
        'id': 'sub905_mississauga',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/mississauga.geojson',
        'label': 'City of Mississauga Character Area Boundaries',
        'license': 'Open Government Licence – Mississauga',
        'direct_url': None,
        'portal_url': 'https://data.mississauga.ca/',
    },
    {
        'id': 'sub905_brampton_wards',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/brampton_wards.geojson',
        'label': 'City of Brampton Ward Boundaries (10)',
        'license': 'Open Government Licence – Brampton',
        'direct_url': None,
        'portal_url': 'https://geohub.brampton.ca/',
    },
    {
        'id': 'sub905_burlington',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/burlington.geojson',
        'label': 'City of Burlington Neighbourhood Boundaries (20)',
        'license': 'Open Government Licence – Burlington',
        'direct_url': None,
        'portal_url': 'https://navburl-burlington.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_oakville',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/oakville.geojson',
        'label': 'Town of Oakville Ward Boundaries (7)',
        'license': 'Open Government Licence – Oakville',
        'direct_url': None,
        'portal_url': 'https://explore-oakville.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_markham',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/markham.geojson',
        'label': 'City of Markham Ward Boundaries (8)',
        'license': 'Open Government Licence – Markham',
        'direct_url': None,
        'portal_url': 'https://data-markham.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_vaughan',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/vaughan.geojson',
        'label': 'City of Vaughan Community Boundaries (5)',
        'license': 'Open Government Licence – Vaughan',
        'direct_url': None,
        'portal_url': 'https://data-vaughan.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_richmond_hill',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/richmond_hill.geojson',
        'label': 'City of Richmond Hill Ward Boundaries (6)',
        'license': 'Open Government Licence – Richmond Hill',
        'direct_url': None,
        'portal_url': 'https://geohub.richmondhill.ca/',
    },
    {
        'id': 'sub905_pickering',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/pickering.geojson',
        'label': 'City of Pickering Neighbourhood Boundaries (19)',
        'license': 'Open Government Licence – Pickering',
        'direct_url': None,
        'portal_url': 'https://data-pickering.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_whitby',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/whitby.geojson',
        'label': 'Town of Whitby Ward Boundaries (4)',
        'license': 'Open Government Licence – Whitby',
        'direct_url': None,
        'portal_url': 'https://opendata.whitby.ca/',
    },
    {
        'id': 'sub905_ajax',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/ajax.geojson',
        'label': 'Town of Ajax Ward Boundaries (3)',
        'license': 'Open Government Licence – Ajax',
        'direct_url': None,
        'portal_url': 'https://opendata.ajax.ca/',
    },
    # --- GTA 905 Dedicated Municipal Park GIS Layers (9 Cities) ---
    {
        'id': 'sub905_parks_mississauga',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_mississauga.geojson',
        'label': 'City of Mississauga Parks GIS',
        'license': 'Open Government Licence – Mississauga',
        'direct_url': None,
        'portal_url': 'https://data.mississauga.ca/',
    },
    {
        'id': 'sub905_parks_brampton',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_brampton.geojson',
        'label': 'City of Brampton Parks GIS',
        'license': 'Open Government Licence – Brampton',
        'direct_url': None,
        'portal_url': 'https://geohub.brampton.ca/',
    },
    {
        'id': 'sub905_parks_burlington',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_burlington.geojson',
        'label': 'City of Burlington Parks GIS',
        'license': 'Open Government Licence – Burlington',
        'direct_url': None,
        'portal_url': 'https://navburl-burlington.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_parks_oakville',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_oakville.geojson',
        'label': 'Town of Oakville Parks GIS',
        'license': 'Open Government Licence – Oakville',
        'direct_url': None,
        'portal_url': 'https://explore-oakville.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_parks_vaughan',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_vaughan.geojson',
        'label': 'City of Vaughan Parks GIS',
        'license': 'Open Government Licence – Vaughan',
        'direct_url': None,
        'portal_url': 'https://data-vaughan.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_parks_pickering',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_pickering.geojson',
        'label': 'City of Pickering Parks GIS',
        'license': 'Open Government Licence – Pickering',
        'direct_url': None,
        'portal_url': 'https://data-pickering.opendata.arcgis.com/',
    },
    {
        'id': 'sub905_parks_whitby',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_whitby.geojson',
        'label': 'Town of Whitby Parks GIS',
        'license': 'Open Government Licence – Whitby',
        'direct_url': None,
        'portal_url': 'https://opendata.whitby.ca/',
    },
    {
        'id': 'sub905_parks_ajax',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_ajax.geojson',
        'label': 'Town of Ajax Parks GIS',
        'license': 'Open Government Licence – Ajax',
        'direct_url': None,
        'portal_url': 'https://opendata.ajax.ca/',
    },
    {
        'id': 'sub905_parks_oshawa',
        'metro': 'gta',
        'group': 'gta',
        'target': 'sub905/parks_oshawa.geojson',
        'label': 'City of Oshawa Parks GIS',
        'license': 'Open Government Licence – Oshawa',
        'direct_url': None,
        'portal_url': 'https://open.oshawa.ca/',
    },
    # --- Metro Vancouver (BC) ---
    {
        'id': 'vancouver_areas',
        'metro': 'vancouver',
        'group': 'bc',
        'target': 'canada/vancouver_areas.geojson',
        'label': 'City of Vancouver 22 Local Area Boundaries',
        'license': 'Open Government Licence – Vancouver',
        'direct_url': None,
        'portal_url': 'https://opendata.vancouver.ca/',
    },
    {
        'id': 'metro_vancouver_munis',
        'metro': 'vancouver',
        'group': 'bc',
        'target': 'canada/metro_vancouver_munis.geojson',
        'label': 'Province of BC Metro Vancouver Municipalities (20)',
        'license': 'Open Government Licence – British Columbia',
        'direct_url': None,
        'portal_url': 'https://catalogue.data.gov.bc.ca/',
    },
    {
        'id': 'bc_fsa',
        'metro': 'vancouver',
        'group': 'bc',
        'target': 'canada/bc_fsa_2021_2026.csv',
        'label': 'BC Foundation Skills Assessment (Gr. 4/7, 2021/22–2025/26)',
        'license': 'Open Government Licence – British Columbia',
        'direct_url': None,
        'portal_url': 'https://open.canada.ca/data/en/dataset/5554165d-e365-422f-bf85-4f6e4c9167dc',
    },
    {
        'id': 'bc_grad',
        'metro': 'vancouver',
        'group': 'bc',
        'target': 'canada/bc_grad_assessments.csv',
        'label': 'BC Graduation Assessments (Num 10 & Lit 10/12, 2017/18–2024/25)',
        'license': 'Open Government Licence – British Columbia',
        'direct_url': None,
        'portal_url': 'https://open.canada.ca/data/en/dataset/1f27036d-51eb-4730-bc20-b1869da41cf6',
    },
    {
        'id': 'bc_schools',
        'metro': 'vancouver',
        'group': 'bc',
        'target': 'canada/bc_k12_schools.csv',
        'label': 'BC K-12 School Locations & MINCODE Directory',
        'license': 'Open Government Licence – British Columbia',
        'direct_url': None,
        'portal_url': 'https://catalogue.data.gov.bc.ca/',
    },
    # --- Greater Montréal (QC) ---
    {
        'id': 'montreal_boroughs',
        'metro': 'montreal',
        'group': 'qc',
        'target': 'canada/montreal_boroughs.geojson',
        'label': 'Ville de Montréal 19 Boroughs & 15 Linked Island Cities',
        'license': 'CC BY 4.0 (Données Montréal)',
        'direct_url': None,
        'portal_url': 'https://donnees.montreal.ca/',
    },
    {
        'id': 'odef_v21',
        'metro': 'montreal',
        'group': 'qc',
        'target': 'canada/ODEF_v2.1.zip',
        'label': 'StatCan Open Database of Educational Facilities (ODEF v2.1)',
        'license': 'Open Government Licence – Canada',
        'direct_url': None,
        'portal_url': 'https://www.statcan.gc.ca/en/lode/databases/odef',
    },
    {
        'id': 'montreal_sec_schools',
        'metro': 'montreal',
        'group': 'qc',
        'target': 'canada/montreal_sec_schools.geojson',
        'label': 'Montréal Public Secondary Schools (derived from StatCan ODEF v2.1 / Données Montréal)',
        'license': 'Open Government Licence – Canada / CC BY 4.0',
        'direct_url': None,
        'portal_url': 'https://www.statcan.gc.ca/en/lode/databases/odef',
    },
    # --- Calgary (AB) ---
    {
        'id': 'calgary_communities',
        'metro': 'calgary',
        'group': 'ab',
        'target': 'canada/calgary_communities.geojson',
        'label': 'City of Calgary 223 Official Residential Community Boundaries',
        'license': 'Open Government Licence – City of Calgary',
        'direct_url': None,
        'portal_url': 'https://data.calgary.ca/',
    },
    {
        'id': 'calgary_schools',
        'metro': 'calgary',
        'group': 'ab',
        'target': 'canada/calgary_schools.json',
        'label': 'City of Calgary School Locations Directory',
        'license': 'Open Government Licence – City of Calgary',
        'direct_url': None,
        'portal_url': 'https://data.calgary.ca/',
    },
    {
        'id': 'ab_pat',
        'metro': 'calgary',
        'group': 'ab',
        'target': 'canada/ab_pat_multiyear_sch.xlsx',
        'label': 'Alberta Education Provincial Achievement Tests (Gr. 6/9 Multiyear)',
        'license': 'Open Government Licence – Alberta',
        'direct_url': None,
        'portal_url': 'https://www.alberta.ca/provincial-achievement-tests',
    },
    {
        'id': 'ab_diploma',
        'metro': 'calgary',
        'group': 'ab',
        'target': 'canada/ab_diploma_multiyear_sch.xlsx',
        'label': 'Alberta Education Diploma Exam Results (Multiyear School Annual)',
        'license': 'Open Government Licence – Alberta',
        'direct_url': None,
        'portal_url': 'https://www.alberta.ca/administering-diploma-exams',
    },
    # --- Ottawa (ON) ---
    {
        'id': 'ottawa_ons',
        'metro': 'ottawa',
        'group': 'ontario',
        'target': 'canada/ottawa_ons.geojson',
        'label': 'City of Ottawa ONS Gen 3 Neighbourhood Boundaries (115)',
        'license': 'Open Government Licence – City of Ottawa',
        'direct_url': None,
        'portal_url': 'https://open.ottawa.ca/',
    },
    # --- Halifax (NS) ---
    {
        'id': 'halifax_districts',
        'metro': 'halifax',
        'group': 'ns',
        'target': 'canada/halifax_districts.geojson',
        'label': 'Halifax Regional Municipality 16 Official Districts',
        'license': 'Open Government Licence – Halifax',
        'direct_url': None,
        'portal_url': 'https://catalogue-hrm.opendata.arcgis.com/',
    },
    {
        'id': 'halifax_hrce_high',
        'metro': 'halifax',
        'group': 'ns',
        'target': 'canada/halifax_hrce_high.geojson',
        'label': 'HRCE English High School Catchments (17 schools)',
        'license': 'Open Government Licence – Halifax',
        'direct_url': None,
        'portal_url': 'https://catalogue-hrm.opendata.arcgis.com/',
    },
    # --- v1.2 Housing Precision (StatCan CT + Tenure/Condo/Values + CMHC Oct 2026 RMR) ---
    {
        'id': 'statcan_98100014',
        'metro': 'national',
        'group': 'housing_v12',
        'target': 'v12/statcan_98100014.zip',
        'label': 'StatCan Census Table 98-10-0014-01 — CT Population & Dwellings (2021)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100014-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810001401',
    },
    {
        'id': 'statcan_98100058',
        'metro': 'national',
        'group': 'housing_v12',
        'target': 'v12/statcan_98100058.zip',
        'label': 'StatCan Census Table 98-10-0058-01 — CT Household Income & After-Tax Income (2021)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100058-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810005801',
    },
    {
        'id': 'statcan_98100240',
        'metro': 'national',
        'group': 'housing_v12',
        'target': 'v12/statcan_98100240.zip',
        'label': 'StatCan Census Table 98-10-0240-01 — Structural Dwelling Type by Tenure (2021)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100240-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810024001',
    },
    {
        'id': 'statcan_98100256',
        'metro': 'national',
        'group': 'housing_v12',
        'target': 'v12/statcan_98100256.zip',
        'label': 'StatCan Census Table 98-10-0256-01 — Dwelling Value by Condominium Status & Structural Type (CMAs)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100256-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025601',
    },
    {
        'id': 'statcan_98100257',
        'metro': 'national',
        'group': 'housing_v12',
        'target': 'v12/statcan_98100257.zip',
        'label': 'StatCan Census Table 98-10-0257-01 — Dwelling Value by Structural Type (CSDs >= 5,000)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/tbl/csv/98100257-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025701',
    },
    {
        'id': 'statcan_ct_mapserver',
        'metro': 'national',
        'group': 'housing_v12',
        'target': None,
        'label': 'StatCan ArcGIS REST MapServer Layer 11 — 2021 Census Tract Boundaries',
        'license': 'Statistics Canada Open Licence',
        'direct_url': None,
        'portal_url': 'https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer/11',
    },
    {
        'id': 'cmhc_rmr_2026_toronto',
        'metro': 'gta',
        'group': 'housing_v12',
        'target': 'v12/rmr-toronto-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Toronto CMA (Zones & Condos)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-toronto-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_hamilton',
        'metro': 'gta',
        'group': 'housing_v12',
        'target': 'v12/rmr-hamilton-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Hamilton CMA (Burlington Zone 8)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-hamilton-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_oshawa',
        'metro': 'gta',
        'group': 'housing_v12',
        'target': 'v12/rmr-oshawa-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Oshawa CMA (Durham Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-oshawa-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_vancouver',
        'metro': 'vancouver',
        'group': 'housing_v12',
        'target': 'v12/rmr-vancouver-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Vancouver CMA (25 Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-vancouver-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_montreal',
        'metro': 'montreal',
        'group': 'housing_v12',
        'target': 'v12/rmr-montreal-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Montréal CMA (18 Island Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-montreal-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_calgary',
        'metro': 'calgary',
        'group': 'housing_v12',
        'target': 'v12/rmr-calgary-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Calgary CMA (9 City Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-calgary-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_ottawa',
        'metro': 'ottawa',
        'group': 'housing_v12',
        'target': 'v12/rmr-ottawa-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Ottawa CMA (14 Ottawa Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-ottawa-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_halifax',
        'metro': 'halifax',
        'group': 'housing_v12',
        'target': 'v12/rmr-halifax-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Halifax CMA (10 HRM Zones)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-halifax-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    # --- v1.3 Multi-Agency GTFS & OSM Road-Network Routing ---
    {
        'id': 'gtfs_go_transit',
        'metro': 'gta',
        'group': 'routing_v13',
        'target': 'v13/gtfs_go.zip',
        'label': 'Metrolinx GO Transit Static GTFS (Rail & Regional Bus)',
        'license': 'Open Government Licence – Ontario / Metrolinx',
        'direct_url': 'https://assets.metrolinx.com/raw/upload/Documents/Metrolinx/Open%20Data/GO-GTFS.zip',
        'portal_url': 'https://www.gotransit.com/en/partner-with-us/software-developers',
    },
    {
        'id': 'gtfs_ttc',
        'metro': 'gta',
        'group': 'routing_v13',
        'target': 'v13/gtfs_ttc.zip',
        'label': 'TTC Merged Static GTFS (Subway, Streetcar & Bus)',
        'license': 'Open Government Licence – Toronto',
        'direct_url': 'https://ckan0.cf.opendata.inter.prod-toronto.ca/dataset/7795b45e-e65a-4465-81fc-c36b9dfff169/resource/cfb6b2b8-6191-41e3-bda1-b175c51148cb/download/completegtfs.zip',
        'portal_url': 'https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/',
    },
    {
        'id': 'gtfs_miway',
        'metro': 'gta',
        'group': 'routing_v13',
        'target': 'v13/gtfs_miway.zip',
        'label': 'MiWay Mississauga Static GTFS',
        'license': 'Open Government Licence – Mississauga',
        'direct_url': 'https://www.miapp.ca/GTFS/google_transit.zip',
        'portal_url': 'https://www.mississauga.ca/miway-transit/developer-downloads/',
    },
    {
        'id': 'gtfs_brampton',
        'metro': 'gta',
        'group': 'routing_v13',
        'target': 'v13/gtfs_brampton.zip',
        'label': 'Brampton Transit Static GTFS',
        'license': 'Open Government Licence – Brampton',
        'direct_url': 'https://www.arcgis.com/sharing/rest/content/items/a355aabd5a8c490186bdce559c9c75fb/data',
        'portal_url': 'https://geohub.brampton.ca/',
    },
    {
        'id': 'gtfs_oakville',
        'metro': 'gta',
        'group': 'routing_v13',
        'target': 'v13/gtfs_oakville.zip',
        'label': 'Oakville Transit Static GTFS',
        'license': 'Open Government Licence – Oakville',
        'direct_url': 'https://www.arcgis.com/sharing/rest/content/items/d78a1c1ad6a940009de8b68839a8f606/data',
        'portal_url': 'https://explore-oakville.opendata.arcgis.com/',
    },
    {
        'id': 'gtfs_translink',
        'metro': 'vancouver',
        'group': 'routing_v13',
        'target': 'v13/gtfs_translink.zip',
        'label': 'TransLink Metro Vancouver Static GTFS (SkyTrain, SeaBus, WCE & Bus)',
        'license': 'TransLink Open Data Terms',
        'direct_url': 'https://gtfs-static.translink.ca/gtfs/google_transit.zip',
        'portal_url': 'https://www.translink.ca/about-us/doing-business-with-translink/app-developer-resources/gtfs/gtfs-data',
    },
    {
        'id': 'gtfs_stm',
        'metro': 'montreal',
        'group': 'routing_v13',
        'target': 'v13/gtfs_stm.zip',
        'label': 'STM Montréal Static GTFS (Métro & Bus)',
        'license': 'CC BY 4.0 (STM)',
        'direct_url': 'https://www.stm.info/sites/default/files/gtfs/gtfs_stm.zip',
        'portal_url': 'https://www.stm.info/en/about/developers',
    },
    {
        'id': 'gtfs_exo_trains',
        'metro': 'montreal',
        'group': 'routing_v13',
        'target': 'v13/gtfs_exo.zip',
        'label': 'exo Montréal Commuter Rail Static GTFS',
        'license': 'CC BY 4.0 (exo)',
        'direct_url': 'https://exo.quebec/uploads/ressources-telechargeables/a-propos/donnees-ouvertes/trains/google_transit.zip',
        'portal_url': 'https://exo.quebec/en/about/open-data',
    },
    {
        'id': 'gtfs_calgary',
        'metro': 'calgary',
        'group': 'routing_v13',
        'target': 'v13/gtfs_calgary.zip',
        'label': 'Calgary Transit Static GTFS (CTrain & Bus)',
        'license': 'Open Government Licence – City of Calgary',
        'direct_url': 'https://data.calgary.ca/download/npk7-z3bj/application%2Fzip',
        'portal_url': 'https://data.calgary.ca/Transportation-Transit/Calgary-Transit-Scheduling-Data/npk7-z3bj',
    },
    {
        'id': 'gtfs_octranspo',
        'metro': 'ottawa',
        'group': 'routing_v13',
        'target': 'v13/gtfs_octranspo.zip',
        'label': 'OC Transpo Ottawa Static GTFS (O-Train & Bus)',
        'license': 'Open Government Licence – City of Ottawa',
        'direct_url': 'https://oct-gtfs-emasagcnfmcgeham.z01.azurefd.net/public-access/GTFSExport.zip',
        'portal_url': 'https://open.ottawa.ca/datasets/oc-transpo-gtfs',
    },
    {
        'id': 'gtfs_halifax',
        'metro': 'halifax',
        'group': 'routing_v13',
        'target': 'v13/gtfs_halifax.zip',
        'label': 'Halifax Transit Static GTFS (Ferry & Bus)',
        'license': 'Open Government Licence – Halifax',
        'direct_url': 'https://gtfs.halifax.ca/static/google_transit.zip',
        'portal_url': 'https://catalogue-hrm.opendata.arcgis.com/',
    },
    {
        'id': 'osrm_osm_driving',
        'metro': 'national',
        'group': 'routing_v13',
        'target': None,
        'label': 'OSRM OpenStreetMap Road-Network Driving Table API (live build-time query)',
        'license': 'OpenStreetMap (ODbL)',
        'direct_url': None,
        'portal_url': 'https://router.project-osrm.org/table/v1/driving/',
    },
    # --- v1.4 Geographic Precision (Non-GTA Parks GIS + StatCan PMD) ---
    {
        'id': 'statcan_pmd_2020',
        'metro': 'national',
        'group': 'geo_v14',
        'target': 'v14/pmd-eng.zip',
        'label': 'StatCan Proximity Measures Database (Cat. 17-26-0002) — Dissemination Block Amenities',
        'license': 'Statistics Canada Open Licence',
        'direct_url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/2020001/csv/pmd-eng.zip',
        'portal_url': 'https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm',
    },
    {
        'id': 'parks_vancouver_city',
        'metro': 'vancouver',
        'group': 'geo_v14',
        'target': 'v14/parks_vancouver_city.geojson',
        'label': 'City of Vancouver Parks Polygon Representation',
        'license': 'Open Government Licence – Vancouver',
        'direct_url': 'https://opendata.vancouver.ca/api/explore/v2.1/catalog/datasets/parks-polygon-representation/exports/geojson',
        'portal_url': 'https://opendata.vancouver.ca/explore/dataset/parks-polygon-representation/',
    },
    {
        'id': 'parks_metro_vancouver',
        'metro': 'vancouver',
        'group': 'geo_v14',
        'target': 'v14/parks_metro_vancouver.geojson',
        'label': 'Metro Vancouver Regional Parks Boundaries (Layer 11)',
        'license': 'Open Government Licence – Metro Vancouver',
        'direct_url': 'https://services6.arcgis.com/56eqCzQ5SZhBaDST/arcgis/rest/services/Regional_Parks_Boundaries/FeatureServer/11/query?where=1%3D1&outFields=*&outSR=4326&f=geojson',
        'portal_url': 'https://services6.arcgis.com/56eqCzQ5SZhBaDST/arcgis/rest/services/Regional_Parks_Boundaries/FeatureServer',
    },
    {
        'id': 'parks_bc_lower_mainland',
        'metro': 'vancouver',
        'group': 'geo_v14',
        'target': 'v14/parks_bc_lower_mainland.geojson',
        'label': 'BC Provincial Parks & Protected Areas WFS (Lower Mainland bbox)',
        'license': 'Open Government Licence – British Columbia',
        'direct_url': 'https://openmaps.gov.bc.ca/geo/pub/WHSE_TANTALIS.TA_PARK_ECORES_PA_SVW/ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=pub:WHSE_TANTALIS.TA_PARK_ECORES_PA_SVW&outputFormat=json&bbox=-123.5,49.0,-122.4,49.55,EPSG:4326',
        'portal_url': 'https://catalogue.data.gov.bc.ca/dataset/bc-parks-ecological-reserves-and-protected-areas',
    },
    {
        'id': 'parks_montreal',
        'metro': 'montreal',
        'group': 'geo_v14',
        'target': 'v14/parks_montreal.geojson',
        'label': "Ville de Montréal — Grands parcs, parcs d'arrondissements et espaces publics",
        'license': 'CC BY 4.0 (Ville de Montréal)',
        'direct_url': 'https://donnees.montreal.ca/dataset/2e9e4d2f-173a-4c3d-a5e3-565d79baa27d/resource/35796624-15df-4503-a569-797665f8768e/download/espace_vert.json',
        'portal_url': 'https://donnees.montreal.ca/dataset/grands-parcs-parcs-d-arrondissements-et-espaces-publics',
    },
    {
        'id': 'parks_calgary',
        'metro': 'calgary',
        'group': 'geo_v14',
        'target': 'v14/parks_calgary.geojson',
        'label': 'City of Calgary — Parks Sites (Socrata kami-qbfh)',
        'license': 'Open Government Licence – City of Calgary',
        'direct_url': 'https://data.calgary.ca/resource/kami-qbfh.geojson?$limit=5000',
        'portal_url': 'https://data.calgary.ca/Recreation-and-Culture/Parks-Sites/kami-qbfh',
    },
    {
        'id': 'parks_ottawa',
        'metro': 'ottawa',
        'group': 'geo_v14',
        'target': 'v14/parks_ottawa.geojson',
        'label': 'City of Ottawa — Parks and Greenspace (Parks_Inventory/MapServer/24)',
        'license': 'Open Government Licence – City of Ottawa',
        'direct_url': 'https://maps.ottawa.ca/arcgis/rest/services/Parks_Inventory/MapServer/24/query?where=1%3D1&outFields=OBJECTID,NAME,PARK_TYPE&outSR=4326&f=geojson',
        'portal_url': 'https://maps.ottawa.ca/arcgis/rest/services/Parks_Inventory/MapServer/24',
    },
    {
        'id': 'parks_halifax',
        'metro': 'halifax',
        'group': 'geo_v14',
        'target': 'v14/parks_halifax.geojson',
        'label': 'Halifax Regional Municipality — HRM Parks (HRM_Parks_2/FeatureServer/0)',
        'license': 'Open Government Licence – Halifax',
        'direct_url': 'https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/HRM_Parks_2/FeatureServer/0/query?where=1%3D1&outFields=OBJECTID,PARK_NAME,PARK_TYPE,HECTARES&outSR=4326&f=geojson',
        'portal_url': 'https://services2.arcgis.com/11XBiaBYA9Ep0yNJ/arcgis/rest/services/HRM_Parks_2/FeatureServer/0',
    },
    # --- v2.0 National Expansion (Edmonton, Hamilton, Québec City, Winnipeg + CNV/Langley Parks) ---
    {
        'id': 'cmhc_rmr_2026_edmonton',
        'metro': 'edmonton',
        'group': 'v20_national',
        'target': 'v20/rmr-edmonton-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Edmonton CMA',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-edmonton-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_quebec',
        'metro': 'quebec',
        'group': 'v20_national',
        'target': 'v20/rmr-quebec-cma-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Québec CMA',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-quebec-cma-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'cmhc_rmr_2026_winnipeg',
        'metro': 'winnipeg',
        'group': 'v20_national',
        'target': 'v20/rmr-winnipeg-2026-en.xlsx',
        'label': 'CMHC Oct 2026 Rental Market Report Data Tables — Winnipeg CMA',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://assets.cmhc-schl.gc.ca/sites/cmhc/professional/housing-markets-data-and-research/housing-data-tables/rental-market/rental-market-report-data-tables/2026/rmr-winnipeg-2026-en.xlsx',
        'portal_url': 'https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables',
    },
    {
        'id': 'gtfs_edmonton_ets',
        'metro': 'edmonton',
        'group': 'v20_national',
        'target': 'v20/gtfs_edmonton.zip',
        'label': 'Edmonton Transit Service (ETS) Static GTFS (LRT & Bus)',
        'license': 'City of Edmonton Open Data Terms',
        'direct_url': 'https://gtfs.edmonton.ca/TMGTFSRealTimeWebService/GTFS/GTFS.zip',
        'portal_url': 'https://data.edmonton.ca/',
    },
    {
        'id': 'gtfs_hamilton_hsr',
        'metro': 'hamilton',
        'group': 'v20_national',
        'target': 'v20/gtfs_hamilton.zip',
        'label': 'Hamilton Street Railway (HSR) Static GTFS',
        'license': 'Open Government Licence – Hamilton',
        'direct_url': 'https://opendata.hamilton.ca/GTFS-Static/google_transit.zip',
        'portal_url': 'https://open.hamilton.ca/',
    },
    {
        'id': 'gtfs_quebec_rtc',
        'metro': 'quebec',
        'group': 'v20_national',
        'target': 'v20/gtfs_quebec.zip',
        'label': 'RTC Québec Static GTFS (Métrobus & Bus)',
        'license': 'CC BY 4.0 (RTC Québec)',
        'direct_url': 'https://cdn.rtcquebec.ca/Site_Internet/DonneesOuvertes/googletransit.zip',
        'portal_url': 'https://www.rtcquebec.ca/donnees-ouvertes',
    },
    {
        'id': 'gtfs_winnipeg',
        'metro': 'winnipeg',
        'group': 'v20_national',
        'target': 'v20/gtfs_winnipeg.zip',
        'label': 'Winnipeg Transit Static GTFS (BLUE Rapid Transit & Bus)',
        'license': 'Open Government Licence – Winnipeg',
        'direct_url': 'https://gtfs.winnipegtransit.com/google_transit.zip',
        'portal_url': 'https://data.winnipeg.ca/',
    },
    {
        'id': 'edmonton_neighbourhoods',
        'metro': 'edmonton',
        'group': 'v20_national',
        'target': 'v20/edmonton_neighbourhoods.geojson',
        'label': 'City of Edmonton — Official Neighbourhood Boundaries',
        'license': 'City of Edmonton Open Data Terms',
        'direct_url': 'https://data.edmonton.ca/resource/xu6q-xcmj.geojson?$limit=1000',
        'portal_url': 'https://data.edmonton.ca/City-Administration/Neighbourhood-Boundaries-2019/xu6q-xcmj',
    },
    {
        'id': 'edmonton_parks',
        'metro': 'edmonton',
        'group': 'v20_national',
        'target': 'v20/edmonton_parks.geojson',
        'label': 'City of Edmonton — Parks Polygon Layer (gdd9-eqv9)',
        'license': 'City of Edmonton Open Data Terms',
        'direct_url': 'https://data.edmonton.ca/resource/gdd9-eqv9.geojson?$limit=5000',
        'portal_url': 'https://data.edmonton.ca/Outdoor-Recreation/Parks/gdd9-eqv9',
    },
    {
        'id': 'hamilton_neighbourhoods',
        'metro': 'hamilton',
        'group': 'v20_national',
        'target': 'v20/hamilton_neighbourhoods.geojson',
        'label': 'City of Hamilton — Neighbourhood Planning Units (Layer 8)',
        'license': 'Open Government Licence – Hamilton',
        'direct_url': 'https://services.arcgis.com/rYz782eMbySr2srL/arcgis/rest/services/Neighborhoods/FeatureServer/8/query?where=1%3D1&outFields=OBJECTID,COMMUNITY,NEIGHBOURHOOD&outSR=4326&f=geojson',
        'portal_url': 'https://open.hamilton.ca/',
    },
    {
        'id': 'hamilton_parks',
        'metro': 'hamilton',
        'group': 'v20_national',
        'target': 'v20/hamilton_parks.geojson',
        'label': 'City of Hamilton — Parks Polygon Layer (Parks_OD/Layer 6)',
        'license': 'Open Government Licence – Hamilton',
        'direct_url': 'https://services.arcgis.com/rYz782eMbySr2srL/arcgis/rest/services/Parks_OD/FeatureServer/6/query?where=1%3D1&outFields=OBJECTID,NAME,PARK_CLASS,TYPE,AREA_HA&outSR=4326&f=geojson',
        'portal_url': 'https://open.hamilton.ca/',
    },
    {
        'id': 'quebec_quartiers',
        'metro': 'quebec',
        'group': 'v20_national',
        'target': 'v20/quebec_quartiers.geojson',
        'label': 'Ville de Québec — 35 Official Quartiers Boundaries',
        'license': 'CC BY 4.0 (Ville de Québec)',
        'direct_url': 'https://www.donneesquebec.ca/recherche/dataset/5b1ae6f2-6719-46df-bd2f-e57a7034c917/resource/436c85aa-88d9-4e57-9095-b72b776a71a0/download/vdq-quartier.geojson',
        'portal_url': 'https://www.donneesquebec.ca/recherche/dataset/vque_9',
    },
    {
        'id': 'winnipeg_neighbourhoods',
        'metro': 'winnipeg',
        'group': 'v20_national',
        'target': 'v20/winnipeg_neighbourhoods.geojson',
        'label': 'City of Winnipeg — Official Neighbourhood Boundaries (8k6x-xxsy)',
        'license': 'Open Government Licence – Winnipeg',
        'direct_url': 'https://data.winnipeg.ca/resource/8k6x-xxsy.geojson?$limit=1000',
        'portal_url': 'https://data.winnipeg.ca/City-Planning/Neighbourhoods/8k6x-xxsy',
    },
    {
        'id': 'winnipeg_parks',
        'metro': 'winnipeg',
        'group': 'v20_national',
        'target': 'v20/winnipeg_parks.geojson',
        'label': 'City of Winnipeg — Parks and Open Space Polygons (tx3d-pfxq)',
        'license': 'Open Government Licence – Winnipeg',
        'direct_url': 'https://data.winnipeg.ca/resource/tx3d-pfxq.geojson?$limit=5000',
        'portal_url': 'https://data.winnipeg.ca/Parks/Parks-and-Open-Space/tx3d-pfxq',
    },
    {
        'id': 'statcan_odef_v3',
        'metro': 'national',
        'group': 'v20_national',
        'target': 'v20/ODEF_v3.0.zip',
        'label': 'Statistics Canada Open Database of Educational Facilities (ODEF v3.0)',
        'license': 'Open Government Licence – Canada',
        'direct_url': 'https://www150.statcan.gc.ca/n1/pub/37-26-0001/2022001/ODEF_v3.0.zip',
        'portal_url': 'https://www.statcan.gc.ca/en/lode/databases/odef',
    },
    {
        'id': 'parks_north_vancouver_city',
        'metro': 'vancouver',
        'group': 'v20_national',
        'target': 'v20/parks_cnv.geojson',
        'label': 'City of North Vancouver — Municipal Parks Polygon Layer',
        'license': 'Open Government Licence – City of North Vancouver',
        'direct_url': 'https://services5.arcgis.com/Q4JfC7BraThG8umv/arcgis/rest/services/CNV_Auxiliary_Layers/FeatureServer/0/query?where=1%3D1&outFields=OBJECTID,PARK_NAME&outSR=4326&f=geojson',
        'portal_url': 'https://www.cnv.org/City-Hall/Open-Data',
    },
    {
        'id': 'parks_langley_city',
        'metro': 'vancouver',
        'group': 'v20_national',
        'target': 'v20/parks_langley_city.geojson',
        'label': 'City of Langley — Parks and Public Spaces Polygon Layer',
        'license': 'Open Government Licence – City of Langley',
        'direct_url': 'https://maps.langleycity.ca/server/rest/services/Maps/Open_Data/MapServer/187/query?where=1%3D1&outFields=*&outSR=4326&f=geojson',
        'portal_url': 'https://data-langleycity.opendata.arcgis.com/',
    },
    # --- v2.1 Data Accuracy & Analytical Integrity (CMHC 2026 Polygons + YRT/DRT GTFS) ---
    {
        'id': 'cmhc_survey_zones_2026',
        'metro': 'national',
        'group': 'v21_accuracy',
        'target': 'v21/cmhc_survey_zones_2026.geojson',
        'label': 'CMHC HMIP 2026 Rental Market Survey Zone Boundaries (11 CMAs)',
        'license': 'Open Government Licence – Canada / CMHC',
        'direct_url': 'https://geospatial.cmhc-schl.gc.ca/server/rest/services/CMHC_APPS/HMIP_CURRENT_CAWD/MapServer/2/query?where=metropolitan_major_area_cde+IN+(%270140%27,%270340%27,%270580%27,%270610%27,%271060%27,%271250%27,%271265%27,%271400%27,%272270%27,%272410%27,%272680%27)&outFields=metropolitan_major_area_cde,metropolitan_major_area_current_nm,survey_zone_cde,survey_zone_current_nm_en,survey_zone_current_nm_fr&outSR=4326&f=geojson',
        'portal_url': 'https://geospatial.cmhc-schl.gc.ca/server/rest/services/CMHC_APPS/HMIP_CURRENT_CAWD/MapServer/2',
    },
    {
        'id': 'gtfs_yrt',
        'metro': 'gta',
        'group': 'v21_accuracy',
        'target': 'v21/gtfs_yrt.zip',
        'label': 'York Region Transit (YRT/Viva) Static GTFS',
        'license': 'York Region Transit Open Data Licence',
        'direct_url': 'https://tirs.yrt.ca/google/google_transit.zip',
        'portal_url': 'https://www.yrt.ca/en/schedules-and-maps/open-data.aspx',
    },
    {
        'id': 'gtfs_drt',
        'metro': 'gta',
        'group': 'v21_accuracy',
        'target': 'v21/gtfs_drt.zip',
        'label': 'Durham Region Transit (DRT) Static GTFS',
        'license': 'Open Government Licence – Region of Durham',
        'direct_url': 'https://maps.durham.ca/OpenDataGTFS/GTFS_Durham_TXT.zip',
        'portal_url': 'https://opendata.durham.ca/',
    },
    # --- v2.2 Local 2026 Property-Specific Municipal Assessments ---
    {
        'id': 'assessments_calgary_2026',
        'metro': 'calgary',
        'group': 'v22_assessments',
        'target': 'v22/assessments_calgary.json',
        'label': 'City of Calgary — Current Year Property Assessments (Parcel 4bsw-nn7w, SoQL median aggregate)',
        'license': 'Open Government Licence – City of Calgary',
        'direct_url': None,
        'portal_url': 'https://data.calgary.ca/Government/Current-Year-Property-Assessments-Parcel-/4bsw-nn7w',
    },
    {
        'id': 'assessments_edmonton_2026',
        'metro': 'edmonton',
        'group': 'v22_assessments',
        'target': 'v22/assessments_edmonton.json',
        'label': 'City of Edmonton — Property Assessment Data (q7d6-ambg, SoQL median aggregate)',
        'license': 'City of Edmonton Open Data Terms',
        'direct_url': None,
        'portal_url': 'https://data.edmonton.ca/City-Administration/Property-Assessment-Data-Current-Calendar-Year-/q7d6-ambg',
    },
    {
        'id': 'assessments_winnipeg_2026',
        'metro': 'winnipeg',
        'group': 'v22_assessments',
        'target': 'v22/assessments_winnipeg.json',
        'label': 'City of Winnipeg — Assessment Parcels (d4mq-wa44, SoQL median aggregate)',
        'license': 'Open Government Licence – Winnipeg',
        'direct_url': None,
        'portal_url': 'https://data.winnipeg.ca/Assessment-Taxation-Corporate/Assessment-Parcels/d4mq-wa44',
    },
    {
        'id': 'assessments_vancouver_2026',
        'metro': 'vancouver',
        'group': 'v22_assessments',
        'target': 'v22/assessments_vancouver.json',
        'label': 'City of Vancouver — 2026 Property Tax Report (OpenDataSoft P25/P50/P75 aggregate)',
        'license': 'Open Government Licence – Vancouver',
        'direct_url': None,
        'portal_url': 'https://opendata.vancouver.ca/explore/dataset/property-tax-report/',
    },
    # --- v2.3 Halifax/Montréal 2026 Assessments & Québec City Parks GIS ---
    {
        'id': 'assessments_halifax_2026',
        'metro': 'halifax',
        'group': 'v23_data',
        'target': 'v23/assessments_halifax.json',
        'label': 'Halifax Regional Municipality — Parcel Polygon Assessments 2026 (ArcGIS P25/P50/P75)',
        'license': 'Open Government Licence – Halifax',
        'direct_url': None,
        'portal_url': 'https://catalogue-hrm.opendata.arcgis.com/',
    },
    {
        'id': 'assessments_montreal_2026',
        'metro': 'montreal',
        'group': 'v23_data',
        'target': 'v23/assessments_montreal.json',
        'label': 'Ville de Montréal — Taxes municipales 2026 B00 residential roll (CKAN datastore P25/P50/P75)',
        'license': 'CC BY 4.0 (Données Montréal)',
        'direct_url': None,
        'portal_url': 'https://donnees.montreal.ca/dataset/taxes-municipales',
    },
    {
        'id': 'parks_quebec_vdq',
        'metro': 'quebec',
        'group': 'v23_data',
        'target': 'v23/quebec_landuse.geojson',
        'label': 'Ville de Québec — Schéma de grande affectation (Parc et espace vert)',
        'license': 'CC BY 4.0 (Ville de Québec)',
        'direct_url': 'https://www.donneesquebec.ca/recherche/dataset/ec849ced-33e2-48b2-870f-892fb303d7a8/resource/a77c7f07-4e7c-43ab-b848-fd146cc751b4/download/vdq-schemagrandeaffectation.geojson',
        'portal_url': 'https://www.donneesquebec.ca/recherche/dataset/grandes-affectations-du-territoire',
    },
    # --- v2.4 StatCan 2021 Census Profile CT (98-401-X2021007) ---
    {
        'id': 'statcan_98401_ct_2021',
        'metro': 'national',
        'group': 'v24_ct_prices',
        'target': 'v24/ct_housing_2021.json',
        'label': 'Statistics Canada 2021 Census Profile — Census Tracts (98-401-X2021007: values, tenure, condo, shelter stress)',
        'license': 'Statistics Canada Open Licence',
        'direct_url': None,
        'portal_url': 'https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/details/download-telecharger.cfm?Lang=E',
    },
]


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(65536), b''):
            h.update(chunk)
    return h.hexdigest()


def filter_sources(only):
    if not only:
        return SOURCES
    key = only.lower()
    return [
        s for s in SOURCES
        if key in (s['id'].lower(), s['metro'].lower(), s['group'].lower())
    ]


def cmd_list(only):
    items = filter_sources(only)
    print(f'{"ID":<24} {"Metro":<10} {"Mode":<8} {"License":<40} Label')
    print('-' * 120)
    for s in items:
        mode = 'direct' if s['direct_url'] else ('live' if s['target'] is None else 'portal')
        print(f'{s["id"]:<24} {s["metro"]:<10} {mode:<8} {s["license"]:<40} {s["label"]}')
    print(f'\nTotal listed: {len(items)} sources (direct={sum(1 for s in items if s["direct_url"])}, '
          f'portal={sum(1 for s in items if not s["direct_url"] and s["target"])}, '
          f'live={sum(1 for s in items if s["target"] is None)})')


def cmd_check(only):
    items = [s for s in filter_sources(only) if s['target'] is not None]
    present = 0
    missing = 0
    print(f'Auditing raw cache under {RAW_DIR}\n')
    for s in items:
        full = os.path.join(RAW_DIR, s['target'])
        if os.path.isfile(full):
            size_mb = os.path.getsize(full) / (1024 * 1024)
            digest = sha256_file(full)[:16]
            print(f'  [present] {s["target"]:<40} {size_mb:6.2f} MB  sha256:{digest}...')
            present += 1
        else:
            print(f'  [missing] {s["target"]:<40} -> {s["portal_url"]}')
            missing += 1
    print(f'\nSummary: {present} present, {missing} missing (of {len(items)} cached file inputs).')
    print('Note: Pre-built JSON/GeoJSON outputs are already committed in ./data/, so raw downloads')
    print('      are only required to re-run the Python ETL scripts.')


def cmd_download(only, refresh):
    items = filter_sources(only)
    if not items:
        print(f'No sources matched --only {only!r}', file=sys.stderr)
        sys.exit(1)

    os.makedirs(RAW_DIR, exist_ok=True)
    downloaded = 0
    skipped = 0
    failed = 0
    manual = []

    for s in items:
        if s['target'] is None:
            continue
        if not s['direct_url']:
            manual.append(s)
            continue
        dest = os.path.join(RAW_DIR, s['target'])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.isfile(dest) and not refresh:
            print(f'  [skip]     {s["target"]} (exists; use --refresh to re-download)')
            skipped += 1
            continue
        print(f'  [fetch]    {s["direct_url"]} -> {s["target"]}')
        try:
            req = urllib.request.Request(s['direct_url'], headers={'User-Agent': 'canlive/1.0'})
            with urllib.request.urlopen(req, timeout=120) as resp, open(dest, 'wb') as out:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
            print(f'             saved ({os.path.getsize(dest) / 1024:.1f} KB, sha256:{sha256_file(dest)[:16]}...)')
            downloaded += 1
        except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as err:
            print(f'  [error]    {s["id"]}: {err}', file=sys.stderr)
            if os.path.exists(dest) and os.path.getsize(dest) == 0:
                os.remove(dest)
            failed += 1

    print(f'\nDirect downloads: {downloaded} fetched, {skipped} skipped, {failed} failed.')
    if manual:
        print('\nPortal/ArcGIS exports (download from canonical portal URL into scripts/raw/<target>):')
        for s in manual:
            print(f'  - {s["target"]}: {s["portal_url"]}')

    if failed > 0:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description='canlive open-data source registry and fetcher')
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--list', action='store_true', help='List all registered upstream sources and licences')
    group.add_argument('--check', action='store_true', help='Audit scripts/raw/ cache and print SHA-256 digests')
    group.add_argument('--download', action='store_true', help='Download direct public CSV ZIP endpoints')
    parser.add_argument('--only', default=None, help='Filter by source id, metro (gta/vancouver/montreal/calgary/ottawa/halifax/national), or group (statcan/ontario/bc/qc/ab/ns)')
    parser.add_argument('--refresh', action='store_true', help='Re-download existing cached files')
    args = parser.parse_args()

    if args.list:
        cmd_list(args.only)
    elif args.check:
        cmd_check(args.only)
    elif args.download:
        cmd_download(args.only, args.refresh)


if __name__ == '__main__':
    main()
