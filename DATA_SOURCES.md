# Data Sources & Open-Government Licensing Ledger

Every figure displayed in **canlive** comes from official federal, provincial, or municipal open-data releases — zero scraped proprietary rankings, zero paid API keys, and zero fabricated metrics. Pre-built JSON/GeoJSON payloads live in `data/`, with SHA-256 checksums published in `site/data/manifest.json` on each static build.

Use `python3 scripts/fetch_open_data.py --list` or `--check` to inspect the machine-readable registry and audit cached files under `scripts/raw/` (git-ignored).

---

## National / Federal Feeds

| Agency | Dataset / Table ID | Period | Licence | Official Portal / URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Statistics Canada | Table `17-10-0155-01` — CSD Population Estimates | July 2025 | [Statistics Canada Open Licence](https://www.statcan.gc.ca/en/reference/licence) | [Table 17-10-0155-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1710015501) | `statcan_17100155.zip` |
| Statistics Canada | Table `34-10-0133-01` — CMHC Average 2BR Rents | 2025 | Statistics Canada Open Licence | [Table 34-10-0133-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3410013301) | `statcan_34100133.zip` |
| Statistics Canada | Table `35-10-0026-01` — CMA Crime Severity Index | 2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | `statcan_35100026.zip` |
| Statistics Canada | Table `98-10-0002-01` — 2021 Census Population & Dwellings | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0002-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810000201) | `statcan_98100002.zip` |
| Statistics Canada | Table `98-10-0041-01` — Structural Dwelling Type | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0041-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810004101) | `statcan_98100041.zip` |
| Statistics Canada | Table `98-10-0057-01` — Median Total Income | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0057-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810005701) | `statcan_98100057.zip` |
| Statistics Canada | Table `98-10-0255-01` — Shelter Cost Stress (≥30% income) | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0255-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025501) | `statcan_98100255.zip` |
| Statistics Canada | Table `98-10-0014-01` — Census Tract Population & Dwellings | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0014-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810001401) | `v12/statcan_98100014.zip` |
| Statistics Canada | Table `98-10-0058-01` — Census Tract Household Income & After-Tax Income | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0058-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810005801) | `v12/statcan_98100058.zip` |
| Statistics Canada | Table `98-10-0240-01` — Structural Dwelling Type by Tenure | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0240-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810024001) | `v12/statcan_98100240.zip` |
| Statistics Canada | Table `98-10-0256-01` — Dwelling Value by Condominium Status & Structure, CMAs | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0256-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025601) | `v12/statcan_98100256.zip` |
| Statistics Canada | Table `98-10-0257-01` — Dwelling Value by Structure, CSDs ≥5,000 | 2021 Census | Statistics Canada Open Licence | [Table 98-10-0257-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=9810025701) | `v12/statcan_98100257.zip` |
| Statistics Canada | Product `98-401-X2021007` — 2021 Census Profile, Census Tracts (values, tenure, condo, shelter stress, structural mix; `4,489` CTs joined) | 2021 Census | Statistics Canada Open Licence | [Census Profile CT Download](https://www12.statcan.gc.ca/census-recensement/2021/dp-pd/prof/details/download-telecharger.cfm?Lang=E) | `v24/ct_housing_2021.json` |
| Statistics Canada | ArcGIS REST MapServer Layer 11 — 2021 CT Boundaries / Centroids | 2021 Census | Statistics Canada Open Licence | [StatCan CT MapServer](https://geo.statcan.gc.ca/geo_wa/rest/services/2021/Cartographic_boundary_files/MapServer/11) | `v12/ct_centroids_2021.json` |
| CMHC | October 2026 Rental Market Report Data Tables — 11 CMAs (`toronto`, `hamilton`, `oshawa`, `vancouver`, `montreal`, `calgary`, `ottawa`, `halifax`, `edmonton`, `quebec-cma`, `winnipeg`) + **HMIP 2026 `Survey_Zone` Polygons (191 polygons)** | Oct 2026 (Oct 2025 fallback on `**`) | Open Government Licence – Canada / CMHC | [CMHC RMR Data Tables](https://www.cmhc-schl.gc.ca/professionals/housing-markets-data-and-research/housing-data/data-tables/rental-market/rental-market-report-data-tables), [HMIP Survey_Zone MapServer/2](https://geospatial.cmhc-schl.gc.ca/server/rest/services/CMHC_APPS/HMIP_CURRENT_CAWD/MapServer/2) | `v12/rmr-*-2026-en.xlsx`, `v20/rmr-*-2026-en.xlsx`, `v21/cmhc_survey_zones_2026.geojson` |
| 17 Canadian Transit Agencies | Static GTFS Feeds (`GO`, `TTC`, `MiWay`, `Brampton`, `Oakville`, `YRT`, `DRT`, `TransLink`, `STM`, `exo`, `Calgary Transit`, `OC Transpo`, `Halifax Transit`, `ETS`, `HSR`, `RTC Québec`, `Winnipeg Transit`) | Single weekday service date (2026–2027) | Agency Open Data Licences / CC BY 4.0 | See `scripts/fetch_open_data.py` (`--only routing_v13` / `v20_national` / `v21_accuracy`) | `v13/gtfs_*.zip`, `v20/gtfs_*.zip`, `v21/gtfs_*.zip` |
| Statistics Canada | Open Database of Educational Facilities (ODEF v3.0 — Edmonton, Québec City & Winnipeg public secondary directories; neutral `50/100`) | 2022–2025 | Open Government Licence – Canada | [statcan.gc.ca/en/lode/databases/odef](https://www.statcan.gc.ca/en/lode/databases/odef) | `v20/ODEF_v3.0.zip` |
| OpenStreetMap / OSRM | Driving Table API Road-Network Durations & Distances (+22% peak calibration) | Live build-time query | OpenStreetMap (ODbL) | [router.project-osrm.org](https://router.project-osrm.org/table/v1/driving/) | `scripts/raw/v13/osrm_*.json` |
| Statistics Canada | Proximity Measures Database (`17-26-0002`) — Dissemination Block Amenities (8 CMAs) | 2020 | Statistics Canada Open Licence | [Cat. 17-26-0002](https://www150.statcan.gc.ca/n1/pub/17-26-0002/172600022023001-eng.htm) | `v14/pmd-eng.zip` |
| Municipal & Regional GIS (Non-GTA Parks) | Vancouver Parks, Metro Vancouver Regional Parks (Layer 11), BC Parks WFS, Montréal `espace_vert.json`, Calgary `kami-qbfh`, Ottawa `Parks_Inventory/24`, Halifax `HRM_Parks_2` | 2025/2026 | Municipal / Provincial Open Licences / CC BY 4.0 | See `scripts/fetch_open_data.py` (`--only geo_v14`) | `v14/parks_*.geojson` |
| Environment and Climate Change Canada | MSC GeoMet OGC API — Climate Normals & Real-time AQHI | Climate Normals + Live Hourly | [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada) | [api.weather.gc.ca](https://api.weather.gc.ca/) | Live browser CORS fetch (no cache) |

---

## Greater Toronto Area (GTA — 278 Areas)

*Built by [`scripts/build_gta_open_data.py`](scripts/build_gta_open_data.py) and [`scripts/build_overlays.py`](scripts/build_overlays.py).*

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Toronto | Official 158 Neighbourhood Boundaries | 2025/2026 | Open Government Licence – Toronto | [open.toronto.ca/dataset/neighbourhoods](https://open.toronto.ca/dataset/neighbourhoods/) | `toronto_neighbourhoods.geojson` |
| 10 Major 905 Municipalities + Ontario MNR | 106 sub-city polygons (Mississauga, Brampton, Burlington, Oakville, Markham, Vaughan, Richmond Hill, Pickering, Whitby, Ajax) + 14 outer lower-tier towns | 2025/2026 | Municipal Open Data / OGL – Ontario | Municipal GIS portals & [geohub.lio.gov.on.ca](https://geohub.lio.gov.on.ca/) | `sub905/*.geojson`, `gta_905_municipalities.geojson` |
| City of Toronto | 2021 Census 158-Neighbourhood Profile | 2021 Census | Open Government Licence – Toronto | [open.toronto.ca/dataset/neighbourhood-profiles](https://open.toronto.ca/dataset/neighbourhood-profiles/) | `toronto_census_2021.xlsx` |
| Toronto Police Service | Neighbourhood Crime Rates (158 hoods) | 2014–2025 | Open Government Licence – Toronto | [data.torontopolice.on.ca](https://data.torontopolice.on.ca/) | `toronto_crime.csv` |
| York Regional Police + StatCan | 48,009 municipal occurrences (2024) + StatCan Table `35-10-0188-01` Police Service CSI (2025) | 2024–2025 | OGL – Ontario / Statistics Canada Open Licence | [Table 35-10-0188-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510018801) | `sub905/yrp_2024_by_muni.json`, `statcan_35100188.zip` |
| Ontario Ministry of Education | Final EQAO & School Demographics (1,548 elem + 344 high schools in GTA) | 2024–2025 (Nov 2026) | Open Government Licence – Ontario | [data.ontario.ca](https://data.ontario.ca/dataset/school-information-and-student-demographics) | `ontario_schools_2024_25.xlsx` |
| Metrolinx & TTC | GO Transit GTFS + TTC Complete GTFS Routes & Schedules | Dec 2026 | OGL – Ontario / OGL – Toronto | [open.toronto.ca GTFS](https://open.toronto.ca/dataset/merged-gtfs-ttc-routes-and-schedules/) | `go_gtfs.zip`, `ttc_gtfs.zip` |
| City of Toronto + 8 905 Portals + Ontario LIO | Green Spaces, Ravines, Municipal & Provincial Parks | 2025/2026 | OGL – Toronto / OGL – Ontario / Municipal | [geohub.lio.gov.on.ca](https://geohub.lio.gov.on.ca/) | `toronto_greenspaces.geojson`, `sub905/parks_*.geojson`, `ontario_*_parks.geojson` |
| Toronto Public Library & Ontario MOH | Branch KML + 29 GTA acute-care hospital locations | 2025/2026 | OGL – Toronto / Public Health | [open.toronto.ca](https://open.toronto.ca/) | `toronto_libraries.kml` |
| GTA Municipal By-Laws | Combined municipal, regional & education 2026 residential property tax rates | 2026 | Public municipal tax by-laws | Official city finance schedules | Embedded in `build_gta_open_data.py` |

---

## Metro Vancouver (BC — 42 Areas)

*Built by [`scripts/build_canada_metros.py`](scripts/build_canada_metros.py) and [`scripts/build_overlays.py`](scripts/build_overlays.py).*

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Vancouver | 22 Official Local Area Boundaries | 2025/2026 | Open Government Licence – Vancouver | [opendata.vancouver.ca](https://opendata.vancouver.ca/) | `canada/vancouver_areas.geojson` |
| Province of BC | 20 Metro Vancouver Municipal Boundaries | 2025/2026 | Open Government Licence – BC | [catalogue.data.gov.bc.ca](https://catalogue.data.gov.bc.ca/) | `canada/metro_vancouver_munis.geojson` |
| BC Ministry of Education | Foundation Skills Assessment (Gr. 4/7, 450/512 schools scored) | 2025/2026 | [Open Government Licence – BC](https://www2.gov.bc.ca/gov/content/data/open-data/open-government-licence-bc) | [open.canada.ca — BC FSA](https://open.canada.ca/data/en/dataset/5554165d-e365-422f-bf85-4f6e4c9167dc) | `canada/bc_fsa_2021_2026.csv` |
| BC Ministry of Education | Graduation Assessments (Num 10 & Lit 10/12, 72/77 public secondary scored) | 2024/2025 | Open Government Licence – BC | [open.canada.ca — BC Grad Assessments](https://open.canada.ca/data/en/dataset/1f27036d-51eb-4730-bc20-b1869da41cf6) | `canada/bc_grad_assessments.csv` |
| BC Ministry of Education | K-12 School Locations (`MINCODE` directory) | 2025/2026 | Open Government Licence – BC | [catalogue.data.gov.bc.ca](https://catalogue.data.gov.bc.ca/) | `canada/bc_k12_schools.csv` |
| Statistics Canada | 2021 Census CSDs, July 2025 Pop, CMHC 2BR (`\$2,364`), 2025 CMA CSI (`83.5`) | 2021–2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | Shared StatCan ZIPs |
| City of North Vancouver & City of Langley | Municipal Parks Polygon Layers (`v2.0` gap fill → `40/42` Metro Vancouver areas) | 2025/2026 | OGL – City of North Vancouver / OGL – City of Langley | [cnv.org/City-Hall/Open-Data](https://www.cnv.org/City-Hall/Open-Data), [data-langleycity.opendata.arcgis.com](https://data-langleycity.opendata.arcgis.com/) | `v20/parks_cnv.geojson`, `v20/parks_langley_city.geojson` |
| City of Vancouver | 2026 Property Tax Report + Property Parcel Polygons (`v2.2` OpenDataSoft P25/P50/P75 aggregate incl. `CD-1` strata condos; `21/22` Local Areas) | 2026 | Open Government Licence – Vancouver | [property-tax-report](https://opendata.vancouver.ca/explore/dataset/property-tax-report/), [property-parcel-polygons](https://opendata.vancouver.ca/explore/dataset/property-parcel-polygons/) | `v22/assessments_vancouver.json` |

---

## Greater Montréal (QC — 34 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Ville de Montréal | 19 Boroughs + 15 Linked Island Cities | 2025/2026 | CC BY 4.0 (Données Montréal) | [donnees.montreal.ca](https://donnees.montreal.ca/) | `canada/montreal_boroughs.geojson` |
| Statistics Canada | Open Database of Educational Facilities (ODEF v2.1 — 118 Island public secondary schools; directory only, neutral `50/100`) | 2022–2025 | Open Government Licence – Canada | [statcan.gc.ca/en/lode/databases/odef](https://www.statcan.gc.ca/en/lode/databases/odef) | `canada/ODEF_v2.1.zip`, `canada/montreal_sec_schools.geojson` |
| Statistics Canada | 2021 Census CSDs, July 2025 Pop, CMHC 2BR (`\$1,346`), 2025 CMA CSI (`61.3`) | 2021–2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | Shared StatCan ZIPs |
| Ville de Montréal | Taxes municipales (`2026` residential `B00` roll via CKAN datastore; `19/19` boroughs with P25–P75 IQRs) | 2026 | CC BY 4.0 (Données Montréal) | [taxes-municipales](https://donnees.montreal.ca/dataset/taxes-municipales) | `v23/assessments_montreal.json` |

---

## Calgary (AB — 223 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Calgary | Official Residential Community Boundaries (223) | 2025/2026 | Open Government Licence – City of Calgary | [data.calgary.ca](https://data.calgary.ca/) | `canada/calgary_communities.geojson` |
| City of Calgary | School Locations Directory (CBE, Catholic & Francophone) | 2025/2026 | Open Government Licence – City of Calgary | [data.calgary.ca](https://data.calgary.ca/) | `canada/calgary_schools.json` |
| Alberta Education | Provincial Achievement Tests (Gr. 6/9, 268/319 schools scored) | 2025/2026 | [Open Government Licence – Alberta](https://open.alberta.ca/licence) | [alberta.ca/provincial-achievement-tests](https://www.alberta.ca/provincial-achievement-tests) | `canada/ab_pat_multiyear_sch.xlsx` |
| Alberta Education | Diploma Exam Results (32/32 regular senior high schools scored) | 2024/2025 | Open Government Licence – Alberta | [alberta.ca/administering-diploma-exams](https://www.alberta.ca/administering-diploma-exams) | `canada/ab_diploma_multiyear_sch.xlsx` |
| Statistics Canada | 2021 Census, July 2025 Pop, CMHC 2BR (`\$1,908`), 2025 CMA CSI (`61.7`) | 2021–2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | Shared StatCan ZIPs |
| City of Calgary | Current Year Property Assessments (`4bsw-nn7w`, `v2.2` SoQL median aggregate; `215/223` communities) | 2026 | Open Government Licence – City of Calgary | [4bsw-nn7w](https://data.calgary.ca/Government/Current-Year-Property-Assessments-Parcel-/4bsw-nn7w) | `v22/assessments_calgary.json` |

---

## Ottawa (ON — 115 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Ottawa | Ottawa Neighbourhood Study (ONS Gen 3, 115 neighbourhoods) | 2025/2026 | Open Government Licence – City of Ottawa | [open.ottawa.ca](https://open.ottawa.ca/) | `canada/ottawa_ons.geojson` |
| Ontario Ministry of Education | Final EQAO & Demographics (284 elem + 66 high schools, separate OLS value-add) | 2024–2025 (Nov 2026) | Open Government Licence – Ontario | [data.ontario.ca](https://data.ontario.ca/) | `ontario_schools_2024_25.xlsx` |
| Statistics Canada | 2021 Census, July 2025 Pop, CMHC 2BR (`\$1,916`), 2025 CMA CSI (`50.6`, ON part) | 2021–2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | Shared StatCan ZIPs |

---

## Halifax (NS — 16 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Halifax Regional Municipality | 16 Official District Boundaries | 2025/2026 | Open Government Licence – Halifax | [catalogue-hrm.opendata.arcgis.com](https://catalogue-hrm.opendata.arcgis.com/) | `canada/halifax_districts.geojson` |
| HRCE | English High School Catchments (17 high schools; directory only, neutral `50/100`) | 2025/2026 | Open Government Licence – Halifax | [catalogue-hrm.opendata.arcgis.com](https://catalogue-hrm.opendata.arcgis.com/) | `canada/halifax_hrce_high.geojson` |
| Statistics Canada | 2021 Census, July 2025 Pop, CMHC 2BR (`\$1,828`), 2025 CMA CSI (`68.6`) | 2021–2025 | Statistics Canada Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | Shared StatCan ZIPs |
| Halifax Regional Municipality | Parcel Polygon Assessments (`HRM_Parcel_Polygon_with_Accounts`, ArcGIS P25/P50/P75; `16/16` districts) | 2026 | Open Government Licence – Halifax | [catalogue-hrm.opendata.arcgis.com](https://catalogue-hrm.opendata.arcgis.com/) | `v23/assessments_halifax.json` |

---

## Edmonton (AB — 304 Areas)

*Built by [`scripts/build_v20_expansion.py`](scripts/build_v20_expansion.py).*

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Edmonton | Official Neighbourhood Boundaries (`xu6q-xcmj`) & Parks Polygons (`gdd9-eqv9`) | 2025/2026 | City of Edmonton Open Data Terms | [data.edmonton.ca](https://data.edmonton.ca/) | `v20/edmonton_neighbourhoods.geojson`, `v20/edmonton_parks.geojson` |
| Edmonton Transit Service (ETS) | Static GTFS (LRT & Bus — `297/304` downtown reachability) | 2026 | City of Edmonton Open Data Terms | [data.edmonton.ca](https://data.edmonton.ca/) | `v20/gtfs_edmonton.zip` |
| CMHC & Statistics Canada | Oct 2026 RMR (`5` zones, `br2 \$1,400–\$1,694`), ODEF v3.0 (`40` HS, neutral `50/100`), 2025 CMA CSI (`95.5`) | 2021–2026 | OGL – Canada / StatCan Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | `v20/rmr-edmonton-2026-en.xlsx`, `v20/ODEF_v3.0.zip` |
| City of Edmonton | Property Assessment Data (`q7d6-ambg`, `v2.2` SoQL median aggregate; `275/304` neighbourhoods) | 2026 | City of Edmonton Open Data Terms | [q7d6-ambg](https://data.edmonton.ca/City-Administration/Property-Assessment-Data-Current-Calendar-Year-/q7d6-ambg) | `v22/assessments_edmonton.json` |

---

## Hamilton (ON — 209 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Hamilton | Neighbourhood Planning Units (`Neighborhoods/Layer 8`) & Parks (`Parks_OD/Layer 6`) | 2025/2026 | Open Government Licence – Hamilton | [open.hamilton.ca](https://open.hamilton.ca/) | `v20/hamilton_neighbourhoods.geojson`, `v20/hamilton_parks.geojson` |
| HSR & Metrolinx GO | Static GTFS (`208/209` downtown reachability) | 2026 | OGL – Hamilton / OGL – Ontario | [open.hamilton.ca](https://open.hamilton.ca/) | `v20/gtfs_hamilton.zip`, `v13/gtfs_go.zip` |
| Ontario Ministry of Education | Final EQAO & Demographics (`136` elem + `26` HS, separate OLS value-add) | 2024–2025 (Nov 2026) | Open Government Licence – Ontario | [data.ontario.ca](https://data.ontario.ca/) | `ontario_schools_2024_25.xlsx` |
| CMHC & Statistics Canada | Oct 2026 RMR (`6` zones, `br2 \$1,396–\$1,728`), 2025 CMA CSI (`54.8`) | 2021–2026 | OGL – Canada / StatCan Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | `v12/rmr-hamilton-2026-en.xlsx` |

---

## Québec City (QC — 35 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Ville de Québec | 35 Official Quartiers Boundaries (`vque_9`) | 2025/2026 | CC BY 4.0 (Ville de Québec) | [donneesquebec.ca](https://www.donneesquebec.ca/recherche/dataset/vque_9) | `v20/quebec_quartiers.geojson` |
| RTC Québec | Static GTFS (Métrobus & Bus — `35/35` downtown reachability) | 2026 | CC BY 4.0 (RTC Québec) | [rtcquebec.ca/donnees-ouvertes](https://www.rtcquebec.ca/donnees-ouvertes) | `v20/gtfs_quebec.zip` |
| CMHC & Statistics Canada | Oct 2026 RMR (`9` zones, `br2 \$1,104–\$1,674`), ODEF v3.0 (`30` HS, neutral `50/100`), 2025 CMA CSI (`55.0`) | 2021–2026 | OGL – Canada / StatCan Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | `v20/rmr-quebec-cma-2026-en.xlsx`, `v20/ODEF_v3.0.zip` |
| Ville de Québec | Schéma de grande affectation (`128` `Parc et espace vert` polygons → `35/35` quartiers, `23` non-zero) | 2025/2026 | CC BY 4.0 (Ville de Québec) | [grandes-affectations-du-territoire](https://www.donneesquebec.ca/recherche/dataset/grandes-affectations-du-territoire) | `v23/quebec_landuse.geojson` |

---

## Winnipeg (MB — 207 Areas)

| Agency | Dataset | Period | Licence | Official URL | Raw Target |
| :--- | :--- | :--- | :--- | :--- | :--- |
| City of Winnipeg | Neighbourhood Boundaries (`8k6x-xxsy`) & Parks/Open Space (`tx3d-pfxq`) | 2025/2026 | Open Government Licence – Winnipeg | [data.winnipeg.ca](https://data.winnipeg.ca/) | `v20/winnipeg_neighbourhoods.geojson`, `v20/winnipeg_parks.geojson` |
| Winnipeg Transit | Static GTFS (BLUE Rapid Transit & Bus — `207/207` downtown reachability) | 2026 | Open Government Licence – Winnipeg | [data.winnipeg.ca](https://data.winnipeg.ca/) | `v20/gtfs_winnipeg.zip` |
| CMHC & Statistics Canada | Oct 2026 RMR (`4` zones, `br2 \$1,484–\$1,645`), ODEF v3.0 (`77` HS, neutral `50/100`), 2025 CMA CSI (`113.4`) | 2021–2026 | OGL – Canada / StatCan Open Licence | [Table 35-10-0026-01](https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3510002601) | `v20/rmr-winnipeg-2026-en.xlsx`, `v20/ODEF_v3.0.zip` |
| City of Winnipeg | Assessment Parcels (`d4mq-wa44`, `v2.2` SoQL median aggregate; `186/207` neighbourhoods) | 2026 | Open Government Licence – Winnipeg | [d4mq-wa44](https://data.winnipeg.ca/Assessment-Taxation-Corporate/Assessment-Parcels/d4mq-wa44) | `v22/assessments_winnipeg.json` |

---

## Basemap, Rendering & Third-Party Libraries

| Component | Licence | Source |
| :--- | :--- | :--- |
| Map Tiles (`positron` style) | OpenStreetMap (ODbL) / OpenMapTiles / OpenFreeMap | [tiles.openfreemap.org](https://tiles.openfreemap.org/styles/positron) |
| MapLibre GL JS `4.7.1` | BSD-3-Clause | [maplibre.org](https://maplibre.org/) |
| Google Fonts (`Fraunces`, `Plus Jakarta Sans`, `JetBrains Mono`) | SIL Open Font License 1.1 | [fonts.google.com](https://fonts.google.com/) |
| `express` & `compression` (optional local dev server only) | MIT | npm |

*Note on School Data Licensing:* **canlive** uses **only** official Open-Government-Licensed provincial assessment files (Ontario, BC, and Alberta) and public school directories (Québec and Nova Scotia). It does **not** reproduce, scrape, or link to proprietary third-party school rankings.
