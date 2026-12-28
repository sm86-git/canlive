# Canadian Livability & Neighbourhood Explorer (`canlive`) — Methodology & Engineering Notes

## 1. Companion Relationship to `canpop`

[`sm86-git/canpop`](https://github.com/sm86-git/canpop) tracks **macro** Canadian demographic and economic balance across all 13 provinces and territories using 17 Statistics Canada tables (population components, interprovincial corridors, housing starts, shelter inflation, real GDP per capita, crime severity, and healthcare access).

**`canlive`** is its **micro** urban follow-on: given that you have narrowed in on a Canadian metro, how do its **1,463 official neighbourhoods, boroughs, quartiers, wards, communities, and municipalities** across 10 metros compare across housing stress, property taxes, transit commute, safety, schools, parks, winter climate, and civic access? Both projects share the same engineering guardrails:

- **Zero backend server & zero API keys** (GitHub Pages static bundle + optional Express dev server).
- **Reproducible, verifiable data artifacts** with SHA-256 checksums in `site/data/manifest.json`.
- **Transparent period & geography labelling** — never fabricating sub-city precision where only municipal or CMA figures exist.

---

## 2. Anchored Benchmark Scoring (vs. Triple-Ranked Percentiles)

Naive neighbourhood scorers often percentile-rank every raw metric *within* a city, combine those percentiles into a composite, and then rank the composite again. That amplifies tiny noise near the median and breaks cross-metro comparability (e.g., an average neighbourhood in a safe city can look "low safety").

[`public/scoring.js`](../public/scoring.js) instead maps every metric linearly onto a fixed **0–100 Canadian benchmark anchor** (`anchor(x, low, high, invert)`), clamped strictly to `[0, 100]`. Missing inputs are excluded from the numerator and denominator (`weightedAvg`), preventing missing data from dragging an area down or inventing values.

### Dimension Benchmarks & Weights

| Dimension | Inputs & Fixed Anchors (`0 → 100`) | Mode / Context Adjustments |
| :--- | :--- | :--- |
| **`housing`** | 2026 tax rate (`1.58% → 0.72%`), owner shelter stress (`38% → 14%`), renter stress (`56% → 28%`), owner-estimated median dwelling value (`\$1.95M → \$480k`; house `\$2.10M → \$550k`; apt/condo `\$1.15M → \$320k`), `priceToIncome` (`16× → 4.5×`; condo `11.5× → 3.5×`; house `17× → 4.5×`), CMHC Oct 2026 zone-level bedroom rent (Studio `\$950–\$2,100`, 1BR `\$1,050–\$2,350`, 2BR `\$1,300–\$2,850`, 3BR+ `\$1,550–\$3,400`), zone vacancy rate (`0.5% → 4.5%`), separated legal tenure (`ownerPct`/`renterPct`), condominium status (`condoPct`), and structural type | **`all`:** 0.25 tax, 0.20 owner stress, 0.20 renter stress, 0.15 value, 0.12 CMHC zone rent, 0.08 price/income<br>**`rent`:** 0.35 renter stress, 0.35 CMHC bedroom rent, 0.20 renter share, 0.10 vacancy<br>**`condo`:** 0.22 condo/owner-apt share, 0.22 tax, 0.20 condo price/income, 0.18 owner stress, 0.18 apt value<br>**`freehold`:** 0.26 owner ground-oriented share, 0.22 tax, 0.20 house price/income, 0.16 owner stress, 0.16 house value<br>*(2021 Census median rent is shown as dated historical context only and is never mixed into CMHC rent scoring.)* |
| **`transit`** | Morning-peak multi-agency GTFS timetable minutes (`88 → 10` downtown; `80 → 10` alternate anchors) or OSM/OSRM peak driving minutes (`65 → 8`), nearest station distance (`12 km → 0.3 km`), stations inside bonus (`25` base; `62 + 12×count` capped at `100`), transit commute mode share (`12% → 52%`) | Preset workplace anchors across all 10 metros load on-demand `data/routing/<metro>-routing.json` bundles (17 GTFS agencies incl. YRT & DRT via Reverse CSA on a single concrete mid-week service date per agency across `08:15–09:00` arrivals, `≤3` transfers, cross-agency footpath transfers; OSM/OSRM driving `+22%` peak calibration). **Transit** mode stays strictly transit (`status: 'no_transit_route'`, `commScore = 0` when unreachable; never substitutes driving). **Drive/Best:** mode substitution is permitted exclusively under `Fastest` (`best`). Custom clicked `area:<id>` anchors disclose straight-line heuristic estimates explicitly. |
| **`safety`** | $\log_{10}(\max(18, \text{CSI}_{2025}))$ anchored `2.22 → 1.38` | Log-scaling prevents extreme downtown commercial CSI outliers from crushing variation among residential neighbourhoods |
| **`schools`** | Elementary exam % (`50 → 92`), elementary OLS value-add (`-14 → +14`), high school exam % (ON/AB `52 → 95`; BC `36 → 84`), high school OLS value-add (`-16 → +16`), French-language school bonus (`90` vs `50`) | **0.32** elem, **0.20** elem VA, **0.24** HS, **0.16** HS VA, **0.08** French. When *both* elem & HS exam scores are `null` (Montréal, Halifax, Edmonton, Québec City & Winnipeg), score is strictly neutral **`50/100`** |
| **`green`** | Public park share (`1% → 32%`), $\log_{10}(\text{park ha} + 1)$ (`0.4 → 3.0`), and StatCan PMD walkable park proximity (`0–100`) | 0.50 share + 0.35 log hectares + 0.15 PMD parks; strictly neutral `50` where municipal GIS park feeds are absent (`2` Vancouver + `7` Montréal + `35` Québec City areas) |
| **`winterClimate`** | ECCC Jan mean temp (`-11.5°C → +4.5°C`), Jan days below `-10°C` (`24 → 0.5`), walk/bike commute share (`1.5% → 34%`), and StatCan PMD `walkAccessScore` (`0–100`) | 0.35 Jan mean + 0.20 cold days + 0.20 walk/bike + 0.25 PMD `walkAccessScore` |
| **`civic`** | Nearest acute-care hospital (`16 km → 0.8 km`), nearest library branch (`3.0 km → 0.3 km`), mean of StatCan PMD daily amenities (`grocery`, `pharmacy`, `healthcare`, `childcare`), and bilingual share (`3% → 15%`) | 0.35 hospital + 0.15 library + 0.40 PMD daily amenities + 0.10 bilingual |

The overall **Fit Score** is the weighted mean of the 7 dimensions using user-controlled weights (`0 = Ignore` to `5 = Crucial`). Separate intra-metro percentile ranks (`P0–P100`) are displayed *alongside* — never replacing — the anchored score.

---

## 3. Non-Compensatory Hard Deal-Breaker Guardrails

Weighted averages allow an exceptionally high score in one dimension to mask a non-negotiable flaw in another. `canlive` enforces **11 explicit hard vetoes** in `evaluateVetoes()`:

1. `maxTaxRate` — Max 2026 combined residential property tax rate (%)
2. `maxUnionMins` — Max commute minutes to active workplace anchor (min)
3. `maxCsi2025` — Max 2025 Crime Severity Index
4. `minEqaoPct` — Min Elementary exam score (EQAO / FSA / PAT %)
5. `minHsEqaoPct` — Min High School exam score (EQAO / Grad / Diploma %)
6. `minFreeholdPct` — Min ground-oriented structural dwelling share (detached/semi/row, %)
7. `minParkPct` — Min public parkland / reserve share (%; skipped when municipal park GIS is pending/`null`)
8. `maxHospitalKm` — Max distance to nearest acute-care hospital (km)
9. `requireStationInside` — At least 1 rapid transit station inside boundary
10. `noFlightPath` — Exclude airport proximity radius zone (screening proxy)
11. `requireFrenchSchool` — Require a local French-language school

Areas breaching any active guardrail (or the optional hard monthly cost cap in the `Budget` tab) are marked **`Vetoed`**, dimmed on the choropleth, listed with exact failure reasons, and sorted below all passing areas regardless of fit score. Missing-data guards prevent pending GIS fields (such as unmatched regional-only suburban municipalities where `publicParkPct` is `null`) from being coerced to zero and falsely vetoing areas.

---

## 4. Provincial School Exam Methodology & Data Ethics

`canlive` uses **only official Open-Government-Licensed provincial exam datasets** and public school directories — no proprietary third-party rankings are reproduced, scraped, or linked.

### Ontario — Separate Elementary & Secondary OLS Value-Add (GTA, Ottawa & Hamilton)
Raw test scores correlate heavily with household income. Using Ontario Ministry of Education 2024–25 Final EQAO and school demographic data, [`build_gta_open_data.py`](../scripts/build_gta_open_data.py), [`build_canada_metros.py`](../scripts/build_canada_metros.py), and [`build_v20_expansion.py`](../scripts/build_v20_expansion.py) fit separate ordinary least squares (OLS) regressions predicting expected exam score from each school's percentage of students in low-income households:

$$\text{expected} = \hat{\beta}_0 + \hat{\beta}_1 \times \text{LowIncome\%}, \qquad \text{ValueAdd} = \text{Actual} - \text{Expected}$$

Fitted models in the current release:

| Metro | Level | Equation | Schools (`n`) |
| :--- | :--- | :--- | ---: |
| **GTA** | Elementary (Gr. 3/6) | $\text{expected} = 78.51\% - 0.771 \times \text{LI\%}$ | 1,548 |
| **GTA** | Secondary (Gr. 9 Math & OSSLT) | $\text{expected} = 83.63\% - 1.180 \times \text{LI\%}$ | 286 |
| **Ottawa** | Elementary (Gr. 3/6) | $\text{expected} = 81.53\% - 0.904 \times \text{LI\%}$ | 235 |
| **Ottawa** | Secondary (Gr. 9 Math & OSSLT) | $\text{expected} = 83.43\% - 1.178 \times \text{LI\%}$ | 55 |
| **Hamilton** | Elementary (Gr. 3/6) | $\text{expected} = 78.03\% - 0.892 \times \text{LI\%}$ | 132 |
| **Hamilton** | Secondary (Gr. 9 Math & OSSLT) | $\text{expected} = 77.82\% - 1.011 \times \text{LI\%}$ | 22 |

### British Columbia — FSA & Graduation Assessments (`Msk` Suppression Handling)
- **Source files:** `bc_fsa_2021_2026.csv` (Gr. 4/7 Foundation Skills Assessment, 2025/2026) and `bc_grad_assessments.csv` (Numeracy 10, Literacy 10 & Literacy 12, 2024/2025), decoded as `cp1252` and joined to `bc_k12_schools.csv` via zero-padded 8-digit `MINCODE` → `SCHOOL_NUMBER`.
- **Complementary suppression trap:** BC masks small cells (`Msk`). At very high-performing secondary schools, both `NUMBER_EMERGING` and `NUMBER_EXTENDING` can be masked simultaneously even when `PROFICIENT` and total `WRITERS` are published. Treating masked `EXTENDING` as `0` would systematically under-score top schools.
- **Solution:** Exact unmasked counts are used whenever present. When masked, a provincial OLS calibration fitted on unmasked rows maps `SCORE / WRITERS` (Grad Assessments) or `AVG_SCORE` (FSA) to `% Proficient+` / `% On-Track+`, **strictly clamped** inside exact mathematical bounds inferred from the unmasked columns.
- **Coverage:** `450/512` Metro Vancouver elementary schools and `72/77` public secondary schools scored across `42/42` areas.

### Alberta — PAT & Diploma Exams (Calgary)
- **Source files:** `ab_pat_multiyear_sch.xlsx` (Gr. 6/9 Provincial Achievement Tests) and `ab_diploma_multiyear_sch.xlsx` (Diploma Exams).
- **Year selection:** PAT uses `2025/2026` (`2026` preference). Diploma Exams use the full-year `2024/2025` (`2025`) release because the January 2026 diploma administration was cancelled.
- **Regular-school filtering:** Raw `senior_h == 'Y'` in Calgary's directory contains outreach, weekend/private, mental-health, and alternative programs; filtering to regular public (CBE), Catholic, and Francophone senior high schools yields **32/32 scored regular senior high schools** (plus `268/319` elementary/junior-high schools) across `223/223` communities.

### Québec, Nova Scotia & ODEF v3.0 Directories — Transparent Neutral Scoring
Neither Québec nor Nova Scotia publishes an open, school-level standardized provincial exam CSV under an Open Government Licence, and Edmonton/Winnipeg open-portal secondary school exam tables are not yet integrated in this release. Rather than inventing proxies or scraping restricted rankings:
- **Montréal** maps **118 Island of Montreal public secondary schools** from Statistics Canada ODEF v2.1 (excluding private `Installation` facilities and off-island suburbs, repairing encoding accents) with `eqaoAvgPct = null` and strictly neutral **`50/100`**.
- **Halifax** maps **17 HRCE English high school catchments** (normalizing a mislabelled `Fairview Junior High` polygon whose official URL points to Halifax West High) with `eqaoAvgPct = null` and strictly neutral **`50/100`**.
- **Edmonton (`40`), Québec City (`30`), and Winnipeg (`77`)** map public secondary schools from Statistics Canada ODEF v3.0 with `eqaoAvgPct = null` and strictly neutral **`50/100`**.

---

## 5. Unified 2025 Crime Severity Index (CSI) Calibration

- **Toronto (158 hoods):** Official 2025 Toronto Police Service neighbourhood crime rates calibrated to Toronto's official StatCan 2025 CSI (`60.0`).
- **York Region (9 municipalities):** 48,009 official 2024 York Regional Police occurrences per capita calibrated to York's official StatCan 2025 CSI (`50.3`).
- **Peel, Halton, Caledon OPP & Durham:** Official 2025 StatCan Police Service CSI (Table `35-10-0188-01`): Peel `59.4`, Halton `30.6`, Caledon OPP `38.9`, Durham `43.2`.
- **Other 9 Metros:** Official 2025 StatCan CMA CSI (Table `35-10-0026-01`): Vancouver `83.5`, Montréal `61.3`, Calgary `61.7`, Ottawa (ON part) `50.6`, Halifax `68.6`, Edmonton `95.5`, Hamilton `54.8`, Québec City `55.0`, Winnipeg `113.4`.

---

## 6. Household Affordability & Monthly Cost Model (`v1.5`–`v2.0`)

[`public/affordability.js`](../public/affordability.js) provides a zero-dependency client-side planning calculator combining shelter and commute costs into an estimated monthly household budget:

- **Canadian Mortgage Compounding:** Uses statutory semi-annual compounding ($r_{\text{mo}} = (1 + r_{\text{ann}}/2)^{1/6} - 1$), 25-year amortization, minimum Canadian down-payment tiers (`5%` up to `$500k`, `10%` on `$500k–$1.5M`, `20%` at `$1.5M+`), and CMHC default insurance (`2.8% / 3.1% / 4.0%`, `$0` when `≥20%` down or `≥$1.5M`).
- **OSFI B-20 Stress Test:** Evaluates Gross Debt Service (GDS) at $\max(5.25\%, r + 2.0\%)$ against `39%` of gross monthly income (mortgage P&I + municipal property tax + heating + `50%` condo fee where applicable).
- **2026 Federal & Provincial Net Take-Home:** Applies progressive 2026 brackets, Basic Personal Amounts, Ontario surtax, Quebec `16.5%` federal abatement, Manitoba (`MB`: `10.8% / 12.75% / 17.4%`, BPA `$15,780`), CPP/QPP, CPP2/QPP2, and EI payroll deductions across `ON`, `BC`, `QC`, `AB`, `NS`, and `MB`, split evenly by **`earners` (`1 | 2`, `ne=` URL param)** — decoupled from **`commuters` (`0` Remote | `1 | 2`, `nc=` URL param)**.
- **Commute Costs:** Uses published adult monthly transit pass baselines (`GTA` TTC `$156` / GO distance-scaled up to `$365`, `Vancouver` `$107 / $143 / $194`, `Montréal` STM `$100` / exo `$160`, `Calgary` `$118`, `Ottawa` `$135`, `Halifax` `$90`, `Edmonton` `$100`, `Hamilton` HSR `$121` / GO distance-scaled up to `$365`, `Québec City` `$98`, `Winnipeg` `$112`). Setting `commuters = 0` (Remote) sets commute cost to `$0/mo` even when no AM-peak GTFS route exists. Driving mode adds `$0.24/km` marginal cost (`21` workdays/mo round-trip), `$380/mo` baseline vehicle fixed cost, and `$180/mo` downtown parking when commuting to the default downtown anchor.
- **Status Thresholds:** `comfortable` (total `≤ 32%` gross and buying GDS `≤ 32%`), `stretched` (`32–40%` rent / `32–42%` buy or GDS `32–39%`), and `over_budget` (exceeds enabled hard monthly cap, down-payment shortfall, GDS `> 39%`, or gross share `> 40%` rent / `> 42%` buy).

*Caveat:* These figures are planning estimates built from public benchmarks — not lender pre-approval, mortgage quotes, or tax advice.

---

## 7. Geographic Scale Transparency & Known Caveats

- **Sub-city vs. municipal scale:** Across all 10 metros, **schools, rapid transit overlays, public parks (where municipal GIS is published), hospitals, and airport proximity zones** are spatially joined to exact area polygons, and sub-city household income and population are spatially joined from 2021 Census Tracts (`98-10-0014`, `98-10-0058`). Municipal property tax rates and shelter stress reflect citywide totals where tract-level tables are not published.
- **Housing precision, official polygon crosswalks & strict unavailable states (`v1.2`–`v2.1`):** Sub-city household income and population are spatially joined from Statistics Canada 2021 Census Tract centroids across 11 CMAs (`98-10-0014`, `98-10-0058`). Starting in `v2.1`, all heuristic keyword/lat-lng CMHC zone rules are replaced by **official CMHC HMIP 2026 `Survey_Zone` polygon intersections (`191` polygons) population-weighted by `124,542` StatCan PMD Dissemination Blocks (`DBPOP`)** (`scripts/enrich_v21_accuracy.py`). Multi-zone weights are retained in `rentZones`; per-bedroom rents (`studio`, `br1`, `br2`, `br3`) carry explicit `rentStatus` (`observed` | `cma_fallback` | `unavailable`), and suppressed CMHC cells (e.g. `br2` in Montréal's `Zone 6 - Plateau-Mont-Royal`, `studio`/`br3` in suburban zones) stay `null` rather than silently copying `br2`. Affordability returns `status: 'insufficient_evidence'` whenever requested bedroom rent, purchase price (no `$750,000` fallback), or strict transit route is unavailable. Each area reports a multi-axis `housing.evidence` record (`income`, `rent`, `price`) and overall confidence badge: **`high`** requires neighbourhood/CT income + observed zone-level CMHC rent (`a`/`b`) **AND** neighbourhood-level purchase prices; **`medium`** covers CT/neighbourhood income with municipal/CMA-level purchase prices or CMA rent fallbacks; **`low`** indicates municipal-level income or missing values.
- **2026 municipal property assessments & selectable map layers (`v2.2`):** [`scripts/enrich_v22_assessments.py`](../scripts/enrich_v22_assessments.py) queries official Socrata SoQL and OpenDataSoft aggregate endpoints (`MIN_PARCELS = 5` per bucket so tiny non-residential areas never overwrite prices) and caches aggregates under `scripts/raw/v22/`:
  - **Calgary (`4bsw-nn7w`, 2026 roll):** `215/223` communities (`182` distinct overall / `176` ground / `109` condo medians; `211` upgraded to `high` confidence).
  - **Edmonton (`q7d6-ambg`, 2026 roll):** `275/304` neighbourhoods (`195` / `201` / `162` distinct; `189` `high` confidence) alongside restoring all `304` official neighbourhood names from raw numeric codes in both JSON/GeoJSON and `scripts/build_v20_expansion.py`.
  - **Winnipeg (`d4mq-wa44`, 2026 roll):** `186/207` neighbourhoods (`150` / `146` / `87` distinct; `112` `high` confidence).
  - **City of Vancouver (`property-tax-report` + `property-parcel-polygons` point-in-polygon, `report_year='2026'`):** `21/22` City Local Areas (`21/42` Metro Vancouver areas; `37` / `36` / `39` distinct; `21` `high` confidence), including `Comprehensive Development` (`CD-1`) `STRATA` condos and publishing P25–P75 interquartile ranges (`priceRange`).
  - **MapLibre choropleth layers (`l=` URL param):** `VALID_MAP_LAYERS` in [`public/scoring.js`](../public/scoring.js) supports `fit`, `monthly_cost`, `leftover`, `price` (adapts to `condo`/`freehold`), `commute`, `evidence`, and `guardrails` with dynamic bilingual legends and layer-aware hover tooltips.
- **Halifax/Montréal assessments, Toronto structure calibration, Québec parks & `v2.3` decision engine:**
  - [`scripts/enrich_v23_data.py`](../scripts/enrich_v23_data.py) adds **Halifax** 2026 parcel assessments (`16/16` HRM districts, `16` distinct, `13` high confidence, P25–P75 IQRs via ArcGIS POST polygon intersection), **City of Montréal** 2026 residential `B00` tax-roll assessments (`19/19` boroughs, `32` distinct metro-wide, `11` high confidence, P25–P75 IQRs via CKAN datastore — detecting and numerically sorting the 3 `text`-typed boroughs `Lachine`, `Le Plateau-Mont-Royal`, and `Verdun`), **Toronto** structure-calibrated local benchmarks (`158/158` neighbourhoods calibrated from observed 2021 Census medians, local structural shares, and StatCan `98-10-0257` ratio `R = 817/628` → `149` ground / `145` apartment distinct, retaining honest `neighbourhood_census_2021` vintage), and **Québec City** parks GIS (`128` Ville de Québec `Parc et espace vert` polygons → `35/35` quartiers, `23` non-zero).
  - **Hybrid commuting & 2nd workplace (`public/affordability.js`, `public/scoring.js`):** `officeDays` (`0–5`, `od=`) scales driving fuel/maintenance/parking proportionally and switches transit to pay-per-ride (`round((fullPass/36) * 2 * workdays)`) when cheaper than a monthly pass. When `commuters = 2`, `a2=` enables an independent 2nd preset workplace anchor, blending transit commute scores across both destinations while keeping household fixed vehicle cost counted once.
  - **Peak driving uncertainty range, cross-metro basis & sensitivity:** Driving durations report `driveRange: [max(ff, round(ff * 1.08)), max(peak + 2, round(ff * (km >= 15 ? 1.38 : 1.32)))]`. Cross-metro comparisons support an explicit `compareBasis` (`cb=`: `downtown` | `remote` | `custom`). Dossiers include an explainability & sensitivity card (`explainRankDrivers`: top 2 strengths & top 2 trade-offs; `computeSensitivity`: `+1.0%` mortgage rate stress delta + stressed GDS%, Rent vs. Buy monthly spread, and price-to-annual-rent ratio).
- **StatCan 2021 Census Tract Profile enrichment (`v2.4`):** [`scripts/enrich_v24_ct_prices.py`](../scripts/enrich_v24_ct_prices.py) streams Statistics Canada's official 2021 Census Profile CT CSV (`98-401-X2021007`, `4,489` matched CTs / `85,045` characteristic rows) and spatially joins it across all 10 metros. It upgrades local legal tenure, condominium status, shelter stress, and structural dwelling mix across `1,289` non-Toronto areas and upgrades local dwelling values (`census_tract_2021` + CT-spread P25–P75 IQRs + structure-calibrated ground/apartment benchmarks) across `557` areas lacking 2026 municipal assessment rolls (`GTA 905: 118`, `Ottawa: 114`, `Hamilton: 201`, `Québec City: 35`, `Montréal demerged cities: 15`, `Metro Vancouver suburbs: 19`, plus unassessed `Calgary/Edmonton/Winnipeg` fringe areas). All 2026 municipal property assessments and Toronto's 158-neighbourhood profile remain strictly preserved. Total local purchase-price coverage across Canada: **`1,447 / 1,463` (`98.9%`)**.
- **Geographic precision, parks GIS & StatCan PMD (`v1.4`–`v2.0`):**
  - **Rapid transit overlays:** Generated directly from cached GTFS `shapes.txt` and `stops.txt` (`scripts/enrich_v14_geo_amenities.py`, `scripts/build_v20_expansion.py`), simplified with Douglas-Peucker (`ε = 0.0004°`, 4-decimal rounding) for all 10 metros (SkyTrain/WCE/SeaBus, STM Métro/exo Rail, CTrain, O-Train, Halifax Ferries/Corridor Bus, Edmonton ETS LRT, Hamilton HSR/GO, Québec City RTC Métrobus, Winnipeg Transit BLUE/FX).
  - **Non-GTA park polygons:** Excludes retired parks, private spaces, cemeteries, and golf courses. Small/medium parks (`≤ 25 ha`) assign by centroid point-in-polygon (nearest fallback `≤ 150 m`); large parks (`> 25 ha`) distribute area across enclosing polygons using a `16×16` interior grid divided by total points inside the park polygon (preventing spillover outside city boundaries from inflating edge neighbourhoods). Coverage: Calgary `223/223`, Ottawa `115/115`, Halifax `16/16`, Edmonton `304/304`, Hamilton `209/209`, Winnipeg `207/207`, Vancouver `40/42` (adding North Vancouver City & Langley City), Montréal `27/34`, Québec City `0/35` (neutral `50/100`).
  - **Population-weighted amenities:** Joins `105,421` matched Statistics Canada Proximity Measures Database (PMD, Cat. `17-26-0002`, 2020) Dissemination Blocks across all 10 metros (`6` areas using 5-nearest-DB fallback within `2 km` in the v1.4 metros). Raw `DBPOP`-weighted indices are converted to `0–100` via $\text{round}\!\left(100 \cdot \min\!\left(1,\; \frac{\ln(1 + 40 x)}{\ln(1 + 40 \cdot \text{cap})}\right)\right)$ using calibrated Pan-Canadian P98 caps: `grocery=0.2844`, `pharmacy=0.2403`, `healthcare=0.1769`, `childcare=0.2887`, `parks=0.2701`, `library=0.2255`, `transit=0.0911`, `employment=0.3648`. `walkAccessScore` weights `0.30` grocery, `0.20` pharmacy, `0.20` parks, `0.15` childcare, `0.15` library (re-normalizing if a sub-index is `null`).
- **Publication lags:** 2021 Census attributes reflect May 2021; CMHC Rental Market Report zone rents reflect October 2026 (with Oct 2025 fallback on suppressed cells); StatCan PMD reflects the 2020 Dissemination Block release; school datasets reflect 2024–25 (ON, BC Grad, AB Diploma) or 2025–26 (BC FSA, AB PAT); ECCC AQHI is fetched live hourly in the browser.
- **Cross-province exam scales are not identical:** Ontario EQAO, BC FSA/Grad Assessments, and Alberta PAT/Diploma Exams measure different provincial standards and grades. Compare schools primarily *within* the same metro rather than treating a BC `%` as directly equivalent to an Ontario `%`.
- **Decision support, not advice:** Anchored fit scores summarize public indicators under user-chosen weights; they do not predict future property values, school admissions, or safety at the block level.
