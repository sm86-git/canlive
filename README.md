# Canadian Livability & Neighbourhood Explorer (`canlive`)

[![Deploy GitHub Pages](https://github.com/sm86-git/canlive/actions/workflows/deploy-pages.yml/badge.svg)](https://github.com/sm86-git/canlive/actions/workflows/deploy-pages.yml)
[![Live Explorer](https://img.shields.io/badge/Live_Explorer-GitHub_Pages-0F5C6E?style=flat)](https://sm86-git.github.io/canlive/)
[![Open Government Data](https://img.shields.io/badge/Data-Open_Government_Licences-247896?style=flat)](DATA_SOURCES.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-0D9488?style=flat)](LICENSE)

[**Open the live explorer**](https://sm86-git.github.io/canlive/)

Compare **1,463 official neighbourhoods, boroughs, quartiers, wards, communities, and municipalities** across 10 major Canadian metros using official open government data — zero backend servers, zero API keys, bilingual English/French (`EN`/`FR`) interface, and live hourly Environment and Climate Change Canada (ECCC) Air Quality Health Index (AQHI) observations directly in the browser.

> **Follow-on to [`canpop`](https://github.com/sm86-git/canpop):** While `canpop` tracks **macro** provincial population flows, housing starts, shelter inflation, real GDP per capita, and healthcare access across 13 provinces and territories, **`canlive`** zooms down to the **micro** urban level — turning federal, provincial, and municipal open data into a transparent, non-compensatory neighbourhood trade-off explorer.

![canlive — Greater Toronto Area explorer with GO Rail/TTC Subway and High Schools overlays](docs/screenshots/gta-explorer.png)

---

## Find a view

Shareable URLs encode metro, profile, custom weights, active deal-breaker guardrails, commute anchor, housing mode, and compared areas — and work cleanly under GitHub Pages subpaths:

- **[GTA (278 areas)](https://sm86-git.github.io/canlive/?m=gta)** — 158 Toronto neighbourhoods + 106 sub-city 905 neighbourhoods/wards + 14 outer municipalities, with GO/TTC General Transit Feed Specification (GTFS) rapid transit, airport proximity zones & valley corridors, parks geographic information system (GIS) polygons, and separate Elementary/Secondary Education Quality and Accountability Office (EQAO) ordinary least squares (OLS) value-add models.
- **[Metro Vancouver (42 areas)](https://sm86-git.github.io/canlive/?m=vancouver)** — 22 City of Vancouver Local Areas + 20 Metro Vancouver municipalities with official BC Foundation Skills Assessment (FSA, Gr. 4/7), Graduation Assessments (Gr. 10/12), SkyTrain/SeaBus/West Coast Express overlays, and municipal/regional parks GIS.
- **[Greater Montréal (34 areas)](https://sm86-git.github.io/canlive/?m=montreal)** — 19 boroughs + 15 linked island cities with 118 Open Database of Educational Facilities (ODEF v2.1) public secondary schools (neutral `50/100` scoring — no open provincial exam CSV), STM Métro/exo Rail overlays, and City of Montréal parks GIS.
- **[Calgary (223 areas)](https://sm86-git.github.io/canlive/?m=calgary)** — 223 official residential communities with Alberta Provincial Achievement Tests (PAT, Gr. 6/9), Diploma Exams (32/32 regular senior high schools), CTrain overlays, and municipal parks GIS.
- **[Ottawa (115 areas)](https://sm86-git.github.io/canlive/?m=ottawa)** — Ottawa Neighbourhood Study (ONS Gen 3) neighbourhoods with Ontario EQAO elementary + secondary OLS value-add models, O-Train overlays, and municipal parks GIS.
- **[Halifax (16 areas)](https://sm86-git.github.io/canlive/?m=halifax)** — Halifax Regional Municipality (HRM) districts with 17 Halifax Regional Centre for Education (HRCE) English high school catchments (neutral `50/100` scoring), ferry/corridor bus overlays, and municipal parks GIS.
- **[Edmonton (304 areas)](https://sm86-git.github.io/canlive/?m=edmonton)** — Official City of Edmonton neighbourhoods with 40 Open Database of Educational Facilities (ODEF v3.0) public secondary schools (neutral `50/100` scoring), Edmonton Transit Service (ETS) LRT overlays, and municipal parks GIS (`304/304`).
- **[Hamilton (209 areas)](https://sm86-git.github.io/canlive/?m=hamilton)** — City of Hamilton neighbourhood planning units with Ontario EQAO elementary + secondary OLS value-add models (`136` elem / `26` HS pins), Hamilton Street Railway (HSR) + GO Transit overlays, and municipal parks GIS (`209/209`).
- **[Québec City (35 areas)](https://sm86-git.github.io/canlive/?m=quebec)** — Official Ville de Québec quartiers with 30 ODEF v3.0 public secondary schools (neutral `50/100` scoring), RTC Métrobus overlays, and CMHC Oct 2026 zone rents (park GIS pending, neutral `50/100`).
- **[Winnipeg (207 areas)](https://sm86-git.github.io/canlive/?m=winnipeg)** — Official City of Winnipeg neighbourhoods with 77 ODEF v3.0 public secondary schools (neutral `50/100` scoring), Winnipeg Transit BLUE/FX rapid transit overlays, Manitoba 2026 tax brackets, and municipal parks GIS (`207/207`).
- **[Growing Family preset](https://sm86-git.github.io/canlive/?m=gta&p=family)** · **[Rail & Subway Commuter](https://sm86-git.github.io/canlive/?m=gta&p=commuter)** · **[Tax & Shelter Value](https://sm86-git.github.io/canlive/?m=gta&p=value)** · **[Parks, Safety & Quiet](https://sm86-git.github.io/canlive/?m=gta&p=quietgreen)** · **[Cross-metro compare](https://sm86-git.github.io/canlive/?m=gta&c=to-087,calgary:yyc-beltline)** · **[French UI (`?lang=fr`)](https://sm86-git.github.io/canlive/?m=quebec&lang=fr)**

---

## Multi-Metro Snapshots

| Metro Vancouver — Official BC Grad Assessments | Calgary — Official Alberta Diploma Exams |
| :---: | :---: |
| ![Metro Vancouver explorer with BC Graduation Assessments high schools overlay](docs/screenshots/vancouver-bc-schools.png) | ![Calgary explorer with Alberta Diploma Exams high schools overlay](docs/screenshots/calgary-ab-schools.png) |

![Side-by-side 3-area comparison modal showing anchored scores and open-data provenance](docs/screenshots/compare-modal.png)

---

## Why This Exists

Canadian neighbourhood guides typically either hide scores behind black-box "A+" grades, triple-rank percentiles within a single city (breaking cross-area comparisons), or rely on scraped proprietary school rankings.

**`canlive`** takes the same verification-first approach as `canpop`:

- **Anchored 0–100 benchmarks** across 7 dimensions (`housing`, `transit`, `safety`, `schools`, `green`, `winterClimate`, `civic`), adapting to `Balanced`, `Renting`, `Condo`, and `Freehold` housing modes, Canada Mortgage and Housing Corporation (CMHC) October 2026 bedroom unit selector (`Studio`, `1BR`, `2BR`, `3BR+`) and rent basis toggle (`New lease / vacant` from Table 1.1.9 default, `Existing / occupied` from Table 1.1.2, and `Condo` from Table 4.1.2; `rb=` URL param), multi-agency GTFS / OpenStreetMap (OSM) road-network commute mode (`Transit`, `Driving`, `Fastest`) with official Metrolinx GO Transit GTFS station fares (PRESTO 15.7% discount, 40-trip monthly loyalty cap, and Ontario One Fare) and peak driving uncertainty ranges, custom & **2nd-commuter workplace anchors** (`a2=`), **hybrid office days/week (`0–5`, `od=`)**, **7 selectable MapLibre choropleth layers** (`Fit Score`, `Monthly Cost`, `Monthly Leftover`, `Purchase Price`, `Commute Time`, `Housing Evidence`, `Passes Guardrails`; `l=` URL param), a **dossier explainability & sensitivity card** (top 2 strengths, top 2 trade-offs, `+1.0%` rate stress, and Rent vs. Buy spread), and an interactive **`Budget`** calculator modeling Canadian semi-annual mortgage compounding, CMHC insured-mortgage rules, Office of the Superintendent of Financial Institutions (OSFI) B-20 stress testing, 2026 federal/provincial net take-home estimates (`ON`, `BC`, `QC`, `AB`, `NS`, `MB`), monthly transit/driving commute costs, an optional hard monthly cost cap, and a one-click **`Where can I afford?`** onboarding button.
- **11 non-compensatory hard deal-breakers** (plus the optional monthly cost cap) so strong averages never mask non-negotiable flaws (max 2026 tax rate, max commute mins, max 2025 Crime Severity Index (CSI), min Elementary/High School exam %, min ground-oriented structural %, min parkland %, max hospital km, station inside, exclude airport proximity zone, French school).
- **Compact static payload:** all 10 metros (1,463 polygons), 10 on-demand routing bundles (17 GTFS agencies), and 36 GeoJSON overlays total **9.3 MB raw / 956.9 KB gzipped**, loaded on demand per metro from GitHub Pages with SHA-256 verification in `site/data/manifest.json`.
- **Cross-metro side-by-side comparison & full bilingual UI:** Pin up to 3 areas across different metros (e.g., `GTA` vs. `Calgary` vs. `Montréal`) with an explicit comparison basis switcher (`cb=`: `Downtown equiv.` | `Remote ($0)` | `Active custom`), on-demand data hydration, provincial 2026 net take-home figures, and neutral cross-province exam rows (`c=to-087,calgary:yyc-beltline`), plus a complete **EN/FR** toggle (`?lang=fr`, `public/i18n.js`) covering sidebar controls, tabs, map layers/legends, list cards, dossiers, modals, and tooltips.
- **Live hourly ECCC AQHI** fetched straight from `api.weather.gc.ca` (`Access-Control-Allow-Origin: *`) — zero proxy or API key needed.

---

## 10-Metro Open-Data Coverage

| Metro | Province | Official Areas | Elementary Overlay | High School Overlay | School Exam System | 2025 CSI Reference |
| :--- | :---: | ---: | ---: | ---: | :--- | :--- |
| **GTA** | ON | 278 | 1,548 pins (`273/278` areas) | 344 pins (`278/278` areas) | Ontario EQAO + separate OLS value-add | TPS + YRP + StatCan `35-10-0188` |
| **Metro Vancouver** | BC | 42 | 512 pins (`42/42` areas) | 77 pins (`42/42` areas) | BC FSA (`2025/26`) & Grad (`2024/25`), OGL-BC | StatCan CMA `35-10-0026` (`83.5`) |
| **Greater Montréal** | QC | 34 | — | 118 pins (directory) | ODEF v2.1 public secondary · neutral `50/100` | StatCan CMA `35-10-0026` (`61.3`) |
| **Calgary** | AB | 223 | 319 pins (`223/223` areas) | 32 pins (`223/223` areas) | AB PAT (`2025/26`) & Diploma (`2024/25`), OGL-AB | StatCan CMA `35-10-0026` (`61.7`) |
| **Ottawa** | ON | 115 | 284 pins (`115/115` areas) | 66 pins (`115/115` areas) | Ontario EQAO + separate OLS value-add | StatCan CMA `35-10-0026` (`50.6`) |
| **Halifax** | NS | 16 | — | 17 pins (directory) | HRCE English catchments · neutral `50/100` | StatCan CMA `35-10-0026` (`68.6`) |
| **Edmonton** | AB | 304 | — | 40 pins (directory) | ODEF v3.0 public secondary · neutral `50/100` | StatCan CMA `35-10-0026` (`95.5`) |
| **Hamilton** | ON | 209 | 136 pins (`207/209` areas) | 26 pins (`199/209` areas) | Ontario EQAO + separate OLS value-add | StatCan CMA `35-10-0026` (`54.8`) |
| **Québec City** | QC | 35 | — | 30 pins (directory) | ODEF v3.0 public secondary · neutral `50/100` | StatCan CMA `35-10-0026` (`55.0`) |
| **Winnipeg** | MB | 207 | — | 77 pins (directory) | ODEF v3.0 public secondary · neutral `50/100` | StatCan CMA `35-10-0026` (`113.4`) |
| **Total** | **6 provinces** | **1,463** | **2,799 pins** | **827 pins** | **Open-Government-Licensed only** | **Unified 2025 CSI scale** |

*(All 10 metros include Rapid Transit GTFS line and station overlays — `36` GeoJSON overlays total, including GTA `risk-corridors`.)*

---

## Caveats & Limitations

- **Full technical notes:** See [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) for exact benchmark anchor ranges, all 11 deal-breaker predicates, Ontario OLS value-add equations, BC `Msk` complementary-suppression handling, Alberta Diploma year selection, CSI calibration, and the household affordability model.
- **Complete source & licence ledger:** See [`DATA_SOURCES.md`](DATA_SOURCES.md).
- **Roadmap & non-goals:** See [`docs/roadmap.md`](docs/roadmap.md).
- **National Census Tract housing precision (`v2.4`):** Streamed Statistics Canada's official 2021 Census Profile for Census Tracts (`98-401-X2021007`, `4,489` CTs / `85,045` characteristic rows) via `scripts/enrich_v24_ct_prices.py`, upgrading legal tenure, condominium status, shelter stress, and structural dwelling mix across **`1,289`** non-Toronto areas and adding local `census_tract_2021` dwelling values (+ CT-spread IQRs & structure-calibrated ground/apartment benchmarks) across **`557`** areas lacking 2026 municipal assessment rolls (`GTA 905 118`, `Ottawa 114`, `Hamilton 201`, `Québec City 35`, `Montréal suburbs 15`, `Metro Vancouver suburbs 19`, plus unassessed `Calgary/Edmonton/Winnipeg` fringe areas). All 2026 municipal property assessments remain untouched, reaching **`1,447 / 1,463` (`98.9%`)** local purchase-price coverage across Canada.
- **Local 2026 municipal assessments, Toronto structure calibration & Québec parks (`v2.2`–`v2.3`):** Parcel-level 2026 open property assessment rolls (`scripts/enrich_v22_assessments.py`, `scripts/enrich_v23_data.py`, minimum 5 parcels per bucket) add neighbourhood-specific purchase benchmarks across **Calgary** (`215/223` communities; `182` distinct overall / `176` ground / `109` condo medians; `211` high confidence), **Edmonton** (`275/304` neighbourhoods with all `304` official names restored from numeric codes; `195`/`201`/`162` distinct; `189` high confidence), **Winnipeg** (`186/207` neighbourhoods; `150`/`146`/`87` distinct; `112` high confidence), **City of Vancouver** (`21/22` City Local Areas — `21/42` Metro Vancouver areas — including `CD-1` strata condos with P25–P75 interquartile ranges; `37`/`36`/`39` distinct; `21` high confidence), **Halifax** (`16/16` HRM districts, P25–P75 IQRs; `16` distinct; `13` high confidence), and **City of Montréal** (`19/19` boroughs from the 2026 residential `B00` tax roll, P25–P75 IQRs; `32` distinct metro-wide; `11` high confidence; numeric sort handling for `text`-typed boroughs `Lachine`, `Le Plateau-Mont-Royal`, and `Verdun`). Toronto's `158` neighbourhoods calibrate local ground/apartment values from observed 2021 Census medians, local structural shares, and StatCan `98-10-0257`'s official ratio (`45` overall / `149` ground / `145` apartment distinct, retaining honest `neighbourhood_census_2021` vintage). Ville de Québec's `vdq-schemagrandeaffectation.geojson` (`128` `Parc et espace vert` polygons) adds parks GIS across `35/35` Québec City quartiers (`23` non-zero).
- **Parks GIS & local amenities:** Municipal and regional park polygon GIS now covers **all 10 metros**: GTA (`278/278`), Calgary (`223/223`), Ottawa (`115/115`), Halifax (`16/16`), Edmonton (`304/304`), Hamilton (`209/209`), Winnipeg (`207/207`), Québec City (`35/35`), Vancouver (`40/42`, adding City of North Vancouver & Langley City), and Montréal (`27/34`); only **9** unmatched areas nationally (White Rock, Lions Bay, and 7 demerged Montréal cities) remain `null` and neutrally scored (`50/100`) so they are never coerced to zero. Population-weighted local amenity scores join Statistics Canada's Proximity Measures Database (PMD, Cat. `17-26-0002`, 2020: `105,421` matched dissemination blocks across all 10 metros).
- **Scale & housing precision (`v2.1`):** Sub-city household income and population are spatially joined from Statistics Canada 2021 Census Tracts (`98-10-0014`, `98-10-0058`). CMHC October 2026 rental zones across all 1,463 areas are assigned via **official CMHC HMIP 2026 `Survey_Zone` polygon intersections population-weighted by `124,542` StatCan PMD Dissemination Blocks** (multi-zone weights preserved in `rentZones`; zero keyword/lat-lng heuristics). Suppressed bedroom cells remain strictly `null` (`unavailable` / `cma_fallback`) — never silently replaced with 2BR rent — and missing purchase prices never fall back to a hardcoded figure. Legal tenure and condominium status are tracked separately from structural dwelling type with multi-axis `housing.evidence` (`income`, `rent`, `price`); `high` confidence is strictly reserved for areas with neighbourhood-level purchase prices alongside CT/neighbourhood income and observed zone-level CMHC rent (`a`/`b`).
- **Routing & commute estimates (`v2.1`):** Preset workplace anchors use morning-peak Reverse Connection Scan Algorithm (RCSA) transit routing across **17 official GTFS agencies** (including **York Region Transit (YRT)** and **Durham Region Transit (DRT)** in the GTA), each evaluated on a **single concrete non-holiday mid-week service date** (`gtfsServiceDates`, avoiding Dec 22–Jan 3 when regular dates exist) so mutually exclusive weekday schedules are never merged, paired with OpenStreetMap/OSRM driving matrices (`+22%` peak calibration). Strict **`Transit`** mode never silently substitutes driving when no AM-peak GTFS route exists (returning `No transit` / `Insufficient data`; substitution occurs only under **`Fastest`**). Household **`Earners`** (`1 | 2`) and **`Commuters`** (`0` Remote | `1 | 2`) are modeled independently so dual-earner remote households compute accurate take-home pay and `$0` commute cost. User-picked custom workplace areas fall back to straight-line heuristics labelled explicitly as non-timetable estimates.
- **Parks GIS & local amenities:** Municipal and regional park polygon GIS covers GTA (`278/278`), Calgary (`223/223`), Ottawa (`115/115`), Halifax (`16/16`), Edmonton (`304/304`), Hamilton (`209/209`), Winnipeg (`207/207`), Vancouver (`40/42`, adding City of North Vancouver & Langley City), and Montréal (`27/34`); the 44 unmatched areas (White Rock, Lions Bay, 7 demerged Montréal cities, and 35 Québec City quartiers) remain `null` and neutrally scored (`50/100`) so they are never coerced to zero. Population-weighted local amenity scores join Statistics Canada's Proximity Measures Database (PMD, Cat. `17-26-0002`, 2020: `105,421` matched dissemination blocks across all 10 metros).
- **Proxies, publication lags & cross-province exams:** Airport proximity flags are distance-radius screening proxies (not official noise exposure forecast contours). School exams are scored only where open-government school-level provincial assessments are published (GTA, Ottawa, Hamilton, Vancouver, Calgary); Montréal, Halifax, Edmonton, Québec City, and Winnipeg show public secondary directories with neutral `50/100` scoring. Cross-province school exam percentages measure different provincial standards and should primarily be compared within the same metro. Household budget figures are planning estimates from public benchmarks — not lender pre-approval, mortgage quotes, or tax advice.

---

## Quick Start

**Prerequisites:** Node.js 22+ (zero npm dependencies required to build the static bundle; `express` & `compression` are only for optional local `npm start`). Python 3.11+ is only needed for browser verification and ETL rebuilds.

### Build & Preview the Static Site (GitHub Pages mode)

```bash
git clone https://github.com/sm86-git/canlive.git
cd canlive
npm run build:site
python3 -m http.server 8000 --directory site
```

Open `http://127.0.0.1:8000/`. To preview under the exact Express dual-mode dev server instead (`/` + `/data/*` + `/api/*`):

```bash
npm install
npm start
```

### Run Verification Checks

```bash
npm run check                                       # Syntax + scoring + data-integrity + hygiene + manifest SHA-256
python3 tests/verify_browser.py                     # Headless Chromium check served strictly under /canlive/
python3 tests/verify_browser.py --screenshots docs/screenshots
```

### Audit or Rebuild Raw Open Data (ETL)

Pre-built outputs are already committed under `data/`, so raw downloads (~250 MB) are only needed to regenerate from upstream portals:

```bash
python3 scripts/fetch_open_data.py --list           # Inspect all 117 registered sources & licences
python3 scripts/fetch_open_data.py --check          # Audit local scripts/raw/ cache with SHA-256 digests
python3 scripts/fetch_open_data.py --download --only statcan
python3 scripts/build_gta_open_data.py
python3 scripts/build_canada_metros.py
python3 scripts/build_overlays.py
python3 scripts/enrich_v12_housing.py
python3 scripts/enrich_v13_routing.py
python3 scripts/enrich_v14_geo_amenities.py
python3 scripts/build_v20_expansion.py
python3 scripts/enrich_v21_accuracy.py
python3 scripts/enrich_v22_assessments.py
python3 scripts/enrich_v23_data.py
python3 scripts/enrich_v24_ct_prices.py
npm run build:site && npm run check
```

---

## Project Layout

```text
├── .github/workflows/deploy-pages.yml  # Build, Node tests, Playwright subpath test & Pages deploy
├── data/
│   ├── config.json                     # Shared metros, dimensions, starter profiles & deal-breakers
│   ├── gta-real.json                   # 278 official GTA areas
│   ├── gta-boundaries.geojson          # 278 simplified GTA polygons
│   ├── metros/                         # 9 additional metro JSON + GeoJSON pairs (1,185 areas)
│   ├── overlays/                       # 36 GeoJSON overlays (schools, rapid transit, flight/valley corridors)
│   └── routing/                        # 10 on-demand GTFS + OSM routing bundles
├── docs/
│   ├── METHODOLOGY.md                  # Scoring formulas, OLS models, BC Msk, CSI & affordability model
│   ├── roadmap.md                      # Release roadmap (v1.1–v2.3)
│   └── screenshots/                    # Verified 1440×900 static-build captures
├── public/                             # Zero-build HTML/CSS/JS frontend (i18n, affordability, scoring, url-state, renderers, app)
├── scripts/
│   ├── build_site.mjs                  # Zero-dependency static bundler + SHA-256 manifest generator
│   ├── fetch_open_data.py              # Source registry (117 sources), cache auditor & StatCan/CMHC/GTFS downloader
│   ├── enrich_v12_housing.py           # CT spatial join, tenure/condo/values & CMHC Oct 2026 zone enricher
│   ├── enrich_v13_routing.py           # Reverse CSA multi-agency GTFS (single-date, 17 agencies incl. YRT/DRT) & OSRM router
│   ├── enrich_v14_geo_amenities.py     # Rapid transit overlays, non-GTA parks GIS & StatCan PMD enricher
│   ├── build_v20_expansion.py          # Edmonton, Hamilton, Québec City, Winnipeg & CNV/Langley park fill
│   ├── enrich_v21_accuracy.py          # CMHC 2026 polygon crosswalks & v2.0 single-date GTFS refresh
│   ├── enrich_v22_assessments.py       # 2026 municipal property assessment roll enricher (CGY, EDM, WPG, VAN)
│   ├── enrich_v23_data.py              # Halifax/Montréal 2026 assessments, Toronto structure calibration & Québec parks GIS
│   ├── enrich_v24_ct_prices.py         # StatCan 2021 CT profile (98-401-X2021007) local prices, tenure, condo & stress
│   ├── build_gta_open_data.py          # GTA ETL pipeline (Toronto + 10 sub-city 905 + 14 towns)
│   ├── build_canada_metros.py          # Vancouver, Montréal, Calgary, Ottawa & Halifax ETL
│   └── build_overlays.py               # GTFS, corridor & multi-province school overlay generator
├── tests/
│   ├── affordability.test.mjs          # Canadian mortgage, CMHC, OSFI, tax & 1,463×4 sweep tests
│   ├── i18n.test.mjs                   # EN/FR parity, config/layer translations & FR renderer smoke tests
│   ├── scoring.test.mjs                # Unit & regression tests for scoring, anchors, rent vintage & vetoes
│   ├── url_state.test.mjs              # URL state round-trip, cleared-vetoes & strict validation tests
│   ├── data_integrity.test.mjs         # Schema, registry, hygiene, static-path & manifest SHA-256 checks
│   ├── test_etl_helpers.py             # Python ETL unit tests (GO GTFS, CMHC/housing, Reverse CSA, geometry & PMD)
│   └── verify_browser.py               # Playwright check strictly mounted at /canlive/
├── DATA_SOURCES.md                     # Full agency, table ID, URL & open-licence ledger
├── LICENSE                             # MIT License (Copyright 2026 sm86-git)
└── server.js                           # Optional Express server sharing data/config.json
```

---

## Fork & Self-Host on GitHub Pages

1. Fork this repository with default branch `main`.
2. In **Settings → Pages → Build and deployment → Source**, select **GitHub Actions**.
3. Push to `main` (or run **Actions → Build, Verify & Deploy GitHub Pages** manually). Every run rebuilds `site/` + `site/data/manifest.json`, runs `npm run check`, verifies the bundle in headless Chromium under `/canlive/`, and publishes directly to `https://<username>.github.io/<repo>/`.

---

## License & Data Attribution

- **Code:** Released under the [MIT License](LICENSE).
- **Data:** Sourced exclusively from Canadian federal, provincial, and municipal open-data releases (Statistics Canada Open Licence, Open Government Licence – Canada / Ontario / BC / Alberta / Toronto / Vancouver / Calgary / Ottawa / Halifax, and CC BY 4.0 Données Montréal). Full attribution is in [`DATA_SOURCES.md`](DATA_SOURCES.md), and exact file SHA-256 checksums are emitted in `site/data/manifest.json`.
- **No proprietary school rankings:** Neither scraped rankings nor outbound links to restricted third-party ranking sites are included.
