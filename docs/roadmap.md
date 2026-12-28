# `canlive` Roadmap

**`canlive`** is a static neighbourhood explorer and household location decision engine covering 708 official areas across 6 Canadian metros, built as a micro-geography follow-on to [`sm86-git/canpop`](https://github.com/sm86-git/canpop). See the [README](../README.md) for current features and [`docs/METHODOLOGY.md`](METHODOLOGY.md) for scoring and licensing details.

---

## Consolidated Release Plan

| Release | Focus | Deliverables |
| :--- | :--- | :--- |
| **`v1.1`** | **Correctness & regression hardening** *(shipped)* | Metro-aware downtown commute anchors (fixing non-GTA Union Station fallback); inbound-prioritized GO GTFS travel times; consistent rent scoring (no 2021/current vintage mixing); null-safe missing-parkland vetoes; cleared deal-breakers share-link fix and strict URL validation (`public/url-state.js`); airport proximity proxy labelling; complete ETL source registry; async metro-switch stale-response guards; pure HTML renderer extraction (`public/renderers.js`); regression and Python ETL unit tests. |
| **`v1.2`** | **Housing precision** *(shipped)* | Statistics Canada 2021 Census Tract (CT) spatial join (3,814 CTs across 8 CMAs) for sub-city income & population (`98-10-0014`, `98-10-0058`); CMHC October 2026 Rental Market Report zone-level rents by bedroom category (Studio, 1BR, 2BR, 3BR+), vacancy rates, and rental condo rents across all 708 areas; separated legal tenure (`98-10-0240`), condominium status (`98-10-0256` / Toronto 158-model), structural dwelling type, and owner-estimated median dwelling values (`98-10-0257` / `98-10-0256`); explicit `High / Medium / Low` housing confidence badges and `b=` URL bedroom selector. |
| **`v1.3`** | **Transportation & routing** *(shipped)* | Reverse Connection Scan Algorithm (RCSA) morning-peak multi-agency GTFS timetable routing across 11 official transit feeds (GO, TTC, MiWay, Brampton, Oakville, TransLink, STM, exo, Calgary Transit, OC Transpo, Halifax Transit) with cross-agency footpath transfers, paired with OpenStreetMap/OSRM road-network driving matrices (+22% peak calibration) loaded on demand per metro (`data/routing/<metro>-routing.json`), plus `Transit / Driving / Fastest` travel mode toggle (`cm=` URL param). |
| **`v1.4`** | **Geographic precision & local amenities** *(shipped)* | Rapid transit GTFS line and station overlays across all 6 metros (10 new GeoJSON overlays, 23 total: SkyTrain/WCE/SeaBus, STM Métro/exo Rail, CTrain, O-Train, Halifax Ferries/Corridor Bus); municipal & regional park polygon GIS outside GTA (Calgary `223/223`, Ottawa `115/115`, Halifax `16/16`, Vancouver `38/42`, Montréal `27/34`, keeping unmatched suburban/demerged jurisdictions `null`); population-weighted Statistics Canada Proximity Measures Database (PMD, Cat. `17-26-0002`) spatially joined across all 708 areas (`118,837` CMA DBs read, `83,336` matched, `6` nearby fallbacks) for grocery, pharmacy, healthcare, childcare, park, and library walking accessibility. |
| **`v1.5`** | **Household affordability decision engine** *(current)* | Pure client-side affordability calculator (`public/affordability.js`) combining CMHC Oct 2026 zone rents, owner-estimated dwelling values, 2026 municipal property tax rates, GTFS/OSM commute costs, Canadian semi-annual mortgage compounding, `$1.5M` CMHC insured-mortgage cap, OSFI B-20 stress testing (`max(5.25%, rate + 2%)`, GDS `≤ 39%`), 2026 federal/provincial net take-home estimates (`ON`, `BC`, `QC`, `AB`, `NS`), interactive `Budget` tab with hard monthly cost cap, dossier cost breakdown, and URL share params (`inc=`, `dp=`, `ir=`, `nc=`, `mb=`). |
| **`v2.0`** | **National expansion** *(in progress)* | Cross-metro side-by-side comparison *(done: pin up to 3 areas across metros, on-demand hydration, provincial 2026 net take-home, neutral cross-province exam rows, `c=metro:id` URLs)*; candidate CMAs (Edmonton, Québec City, Winnipeg, Hamilton); bilingual EN/FR interface. |

---

## Guardrails & Non-Goals

- **Static-only architecture:** Zero backend servers required, zero API keys, and reproducible builds on GitHub Pages (with `server.js` kept optional for local Node dev).
- **On-demand per-metro loading:** Rather than constraining all detailed future housing and transportation layers inside a single global `600 KB` gzipped ceiling, load detailed per-metro datasets on demand for the selected metro.
- **Open-government school data only:** Never scrape, reproduce, or link to proprietary third-party school rankings.
- **Non-compensatory transparency:** Keep missing provincial exam datasets strictly neutral (`50/100`), skip missing-data vetoes where GIS feeds are pending (e.g., unmatched regional-only suburban municipalities), and label structural, radius, and heuristic proxies explicitly.
