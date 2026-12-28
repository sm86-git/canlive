import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

const EXPECTED_METROS = [
  { id: 'gta', count: 278, elemScored: 273, hsScored: 278, neutral: false },
  { id: 'vancouver', count: 42, elemScored: 42, hsScored: 42, neutral: false },
  { id: 'montreal', count: 34, elemScored: 0, hsScored: 0, neutral: true },
  { id: 'calgary', count: 223, elemScored: 223, hsScored: 223, neutral: false },
  { id: 'ottawa', count: 115, elemScored: 115, hsScored: 115, neutral: false },
  { id: 'halifax', count: 16, elemScored: 0, hsScored: 0, neutral: true },
  { id: 'edmonton', count: 304, elemScored: 0, hsScored: 0, neutral: true },
  { id: 'hamilton', count: 209, elemScored: 207, hsScored: 199, neutral: false },
  { id: 'quebec', count: 35, elemScored: 0, hsScored: 0, neutral: true },
  { id: 'winnipeg', count: 207, elemScored: 0, hsScored: 0, neutral: true }
];

const EXPECTED_OVERLAYS = {
  'schools-gta': 1548,
  'high-schools-gta': 344,
  'schools-ottawa': 284,
  'high-schools-ottawa': 66,
  'schools-vancouver': 512,
  'high-schools-vancouver': 77,
  'schools-calgary': 319,
  'high-schools-calgary': 32,
  'schools-hamilton': 136,
  'high-schools-hamilton': 26,
  'high-schools-edmonton': 40,
  'high-schools-montreal': 118,
  'high-schools-quebec': 30,
  'high-schools-winnipeg': 77,
  'high-schools-halifax': 17,
  'transit-lines': 35,
  'transit-stations': 136,
  'transit-lines-vancouver': 5,
  'transit-stations-vancouver': 68,
  'transit-lines-montreal': 9,
  'transit-stations-montreal': 125,
  'transit-lines-calgary': 2,
  'transit-stations-calgary': 53,
  'transit-lines-ottawa': 3,
  'transit-stations-ottawa': 27,
  'transit-lines-halifax': 9,
  'transit-stations-halifax': 24,
  'transit-lines-edmonton': 3,
  'transit-stations-edmonton': 40,
  'transit-lines-hamilton': 4,
  'transit-stations-hamilton': 17,
  'transit-lines-quebec': 6,
  'transit-stations-quebec': 11,
  'transit-lines-winnipeg': 4,
  'transit-stations-winnipeg': 46,
  'risk-corridors': 30
};

function assertNoNonFinite(obj, ctx) {
  if (typeof obj === 'number') {
    assert.ok(Number.isFinite(obj), `Non-finite number in ${ctx}: ${obj}`);
  } else if (Array.isArray(obj)) {
    for (let i = 0; i < obj.length; i++) assertNoNonFinite(obj[i], `${ctx}[${i}]`);
  } else if (obj && typeof obj === 'object') {
    for (const [k, v] of Object.entries(obj)) assertNoNonFinite(v, `${ctx}.${k}`);
  }
}

function listFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === '.git' || entry.name === 'node_modules' || entry.name === 'site' || entry.name === '__pycache__' || entry.name === 'raw') continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listFiles(full));
    else if (entry.isFile()) out.push(full);
  }
  return out;
}

test('data/config.json defines all 10 metros, 7 dimensions, 5 personas, and 11 deal-breakers', () => {
  const cfg = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'config.json'), 'utf8'));
  assert.equal(cfg.metros.length, 10);
  assert.equal(cfg.dimensions.length, 7);
  assert.equal(cfg.personas.length, 5);
  assert.equal(cfg.dealBreakers.length, 11);
  assert.deepEqual(cfg.metros.map((m) => m.id), EXPECTED_METROS.map((m) => m.id));
});

test('all 10 metro JSON/GeoJSON pairs match counts, IDs, coordinates, finite values, and school invariants', () => {
  const scoringCode = fs.readFileSync(path.join(ROOT, 'public', 'scoring.js'), 'utf8');
  const sandbox = { window: {}, Math, Number, Object, Array, Infinity };
  vm.createContext(sandbox);
  vm.runInContext(scoringCode, sandbox, { filename: 'public/scoring.js' });
  const S = sandbox.window.CanliveScoring;

  let totalAreas = 0;
  for (const spec of EXPECTED_METROS) {
    const dataPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const geoPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-boundaries.geojson')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-boundaries.geojson`);

    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    const geo = JSON.parse(fs.readFileSync(geoPath, 'utf8'));

    assert.equal(data.neighbourhoods.length, spec.count, `${spec.id} area count mismatch`);
    assert.equal(geo.type, 'FeatureCollection', `${spec.id} GeoJSON type`);
    totalAreas += data.neighbourhoods.length;

    const geoIds = new Set(geo.features.map((f) => f.properties && f.properties.id));
    let elemScored = 0;
    let hsScored = 0;

    for (const n of data.neighbourhoods) {
      assertNoNonFinite(n, `${spec.id}:${n.id}`);
      assert.ok(geoIds.has(n.id), `${spec.id}: missing GeoJSON feature for ${n.id}`);
      assert.ok(n.lat >= 42 && n.lat <= 56, `${spec.id}:${n.id} invalid lat ${n.lat}`);
      assert.ok(n.lng >= -125 && n.lng <= -62, `${spec.id}:${n.id} invalid lng ${n.lng}`);

      // v1.2 / v2.1 housing precision invariants (CMHC suppressed cells stay strictly null/unavailable)
      assert.ok(n.housing && n.housing.rentZone, `${spec.id}:${n.id} missing housing.rentZone`);
      assert.ok(
        n.housing.rents && (
          n.housing.rents.br2 > 0 ||
          (n.housing.rents.br2 === null && n.housing.rentStatus && n.housing.rentStatus.br2 === 'unavailable')
        ),
        `${spec.id}:${n.id} invalid housing.rents.br2`
      );
      assert.ok(n.housing.rents.br1 > 0 || n.housing.rents.br2 > 0, `${spec.id}:${n.id} missing both 1BR and 2BR rents`);
      assert.ok(['high', 'medium', 'low'].includes(n.housing.confidence), `${spec.id}:${n.id} invalid housing.confidence`);
      assert.ok(n.census.medianDwellingValue >= 50000, `${spec.id}:${n.id} missing/invalid medianDwellingValue`);
      assert.ok(
        n.census.ownerPct != null && n.census.renterPct != null &&
        n.census.ownerPct + n.census.renterPct >= 95 && n.census.ownerPct + n.census.renterPct <= 102.5,
        `${spec.id}:${n.id} invalid tenure sum (${n.census.ownerPct} + ${n.census.renterPct})`
      );

      if (n.schools && n.schools.eqaoAvgPct != null) elemScored++;
      if (n.highSchools && n.highSchools.eqaoAvgPct != null) hsScored++;

      if (spec.neutral) {
        assert.equal(n.schools.eqaoAvgPct, null, `${spec.id}:${n.id} elementary score must be null`);
        assert.equal(n.highSchools ? n.highSchools.eqaoAvgPct : null, null, `${spec.id}:${n.id} HS score must be null`);
        assert.equal(S.computeDimensionScores(n).dimScores.schools, 50, `${spec.id}:${n.id} school dim must be neutral 50`);
      }
    }

    assert.equal(elemScored, spec.elemScored, `${spec.id} elemScored mismatch`);
    assert.equal(hsScored, spec.hsScored, `${spec.id} hsScored mismatch`);
  }
  assert.equal(totalAreas, 1463);
});

test('all 36 GeoJSON overlays exist and match expected feature counts', () => {
  const overlayDir = path.join(ROOT, 'data', 'overlays');
  const actualFiles = fs.readdirSync(overlayDir).filter((f) => f.endsWith('.geojson')).sort();
  const expectedFiles = Object.keys(EXPECTED_OVERLAYS).map((k) => `${k}.geojson`).sort();
  assert.deepEqual(actualFiles, expectedFiles);

  for (const [name, expectedCount] of Object.entries(EXPECTED_OVERLAYS)) {
    const geo = JSON.parse(fs.readFileSync(path.join(overlayDir, `${name}.geojson`), 'utf8'));
    assert.equal(geo.type, 'FeatureCollection', `${name} must be a FeatureCollection`);
    assert.equal(geo.features.length, expectedCount, `${name} feature count mismatch`);
  }
});

test('hygiene: zero Fraser Institute refs, zero internal GCP configs/keys, zero leftover northline branding', () => {
  for (const dir of ['public', 'data']) {
    for (const file of listFiles(path.join(ROOT, dir))) {
      const text = fs.readFileSync(file, 'utf8');
      assert.ok(
        !/fraser\s*institute|compareschoolrankings/i.test(text),
        `Unexpected Fraser Institute reference in ${path.relative(ROOT, file)}`
      );
    }
  }
  assert.ok(!fs.existsSync(path.join(ROOT, '.firebaserc')), '.firebaserc must not exist in public repo');
  assert.ok(!fs.existsSync(path.join(ROOT, '.gcloudignore')), '.gcloudignore must not exist in public repo');
  for (const file of listFiles(ROOT)) {
    const rel = path.relative(ROOT, file);
    if (rel === 'tests/data_integrity.test.mjs' || rel === '.gitignore') continue;
    if (/\.(png|jpg|jpeg|webp|ico)$/i.test(rel)) continue;
    const text = fs.readFileSync(file, 'utf8');
    assert.ok(!text.includes('.firebaserc'), `Unexpected .firebaserc reference in ${rel}`);
    assert.ok(!/BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY/.test(text), `Unexpected private key in ${rel}`);
    assert.ok(!/"type"\s*:\s*"service_account"/.test(text), `Unexpected service account key in ${rel}`);
    assert.ok(!/northline/i.test(text), `Unexpected leftover legacy branding in ${rel}`);
  }
});

test('static-path invariants: public/index.html and all public/*.js avoid /api/ and root-relative links', () => {
  const html = fs.readFileSync(path.join(ROOT, 'public', 'index.html'), 'utf8');
  assert.ok(!/(href|src)="\/(?!\/)/.test(html), 'public/index.html must not use root-relative href="/..." or src="/..."');

  const jsFiles = fs.readdirSync(path.join(ROOT, 'public')).filter((f) => f.endsWith('.js'));
  assert.ok(jsFiles.includes('app.js') && jsFiles.includes('scoring.js') && jsFiles.includes('url-state.js') && jsFiles.includes('renderers.js') && jsFiles.includes('affordability.js') && jsFiles.includes('i18n.js'));
  for (const jf of jsFiles) {
    const code = fs.readFileSync(path.join(ROOT, 'public', jf), 'utf8');
    assert.ok(!/\/api\//.test(code), `public/${jf} must not call /api/ endpoints in static mode`);
    assert.ok(!/window\.location\.origin\}\/\$\{/.test(code), `public/${jf} must preserve window.location.pathname`);
  }
});

test('airport proximity wording invariant: zero committed areas claim primary approach/noise corridor', () => {
  for (const spec of EXPECTED_METROS) {
    const dataPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    for (const n of data.neighbourhoods) {
      assert.ok(
        !/primary approach\/noise corridor|low-altitude approaches/i.test(n.climate.flightPath || ''),
        `${spec.id}:${n.id} has overstated flight-corridor wording: ${n.climate.flightPath}`
      );
    }
  }
});

test('ETL source registry covers every raw file target referenced across build scripts', () => {
  const fetchSrc = fs.readFileSync(path.join(ROOT, 'scripts', 'fetch_open_data.py'), 'utf8');
  const registered = new Set([...fetchSrc.matchAll(/'target'\s*:\s*'([^']+)'/g)].map((m) => m[1]));

  const etlScripts = ['build_gta_open_data.py', 'build_canada_metros.py', 'build_overlays.py', 'enrich_v12_housing.py', 'enrich_v13_routing.py', 'enrich_v14_geo_amenities.py', 'build_v20_expansion.py', 'enrich_v21_accuracy.py', 'enrich_v22_assessments.py'];
  const missing = [];
  for (const fn of etlScripts) {
    const txt = fs.readFileSync(path.join(ROOT, 'scripts', fn), 'utf8');
    for (const m of txt.matchAll(/RAW_DIR,\s*'([^']+)'/g)) {
      if (['sub905', 'canada', 'v12', 'v13', 'v14', 'v20', 'v21', 'v22'].includes(m[1])) continue;
      if (!registered.has(m[1])) missing.push(`${fn}: ${m[1]}`);
    }
    for (const m of txt.matchAll(/V12_DIR,\s*'([^']+)'/g)) {
      if (m[1] === 'ct_centroids_2021.json') continue;
      const target = `v12/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/V13_DIR,\s*'([^']+)'/g)) {
      const target = `v13/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/V14_DIR,\s*'([^']+)'/g)) {
      const target = `v14/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/V20_DIR,\s*'([^']+)'/g)) {
      if (m[1] === 'ct_centroids_v20.json' || /^osrm_.*\.json$/.test(m[1])) continue;
      const target = `v20/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/V21_DIR,\s*'([^']+)'/g)) {
      const target = `v21/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/V22_DIR,\s*'([^']+)'/g)) {
      const target = `v22/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/'(gtfs_[a-z]+\.zip)'/g)) {
      if (!registered.has(`v13/${m[1]}`) && !registered.has(`v20/${m[1]}`) && !registered.has(`v21/${m[1]}`)) {
        missing.push(`${fn}: gtfs/${m[1]}`);
      }
    }
    for (const m of txt.matchAll(/(?:SUB905_DIR),\s*'([^']+)'/g)) {
      const target = `sub905/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    for (const m of txt.matchAll(/(?:CAN_DIR),\s*'([^']+)'/g)) {
      const target = `canada/${m[1]}`;
      if (!registered.has(target)) missing.push(`${fn}: ${target}`);
    }
    if (fn === 'build_gta_open_data.py' || fn === 'build_overlays.py') {
      for (const m of txt.matchAll(/'(parks_[a-z]+\.geojson)'/g)) {
        const target = `sub905/${m[1]}`;
        if (!registered.has(target)) missing.push(`${fn}: ${target}`);
      }
    }
    if (fn === 'enrich_v14_geo_amenities.py') {
      for (const m of txt.matchAll(/'(parks_[a-z_]+\.geojson)'/g)) {
        const target = `v14/${m[1]}`;
        if (!registered.has(target)) missing.push(`${fn}: ${target}`);
      }
    }
  }
  assert.deepEqual(missing, [], `Unregistered ETL raw targets: ${missing.join(', ')}`);
});

test('v1.3 routing bundles cover all 1463 areas x preset anchors with finite OSM driving and >=85% GTFS downtown reachability', () => {
  for (const spec of EXPECTED_METROS) {
    const dataPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const routingPath = path.join(ROOT, 'data', 'routing', `${spec.id}-routing.json`);
    assert.ok(fs.existsSync(routingPath), `Missing routing bundle: ${routingPath}`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    const routing = JSON.parse(fs.readFileSync(routingPath, 'utf8'));

    assert.equal(routing.metroId, spec.id);
    assert.ok(routing.anchors.length >= 4, `${spec.id} expected >= 4 anchors`);
    let unionHits = 0;
    for (const n of data.neighbourhoods) {
      const row = routing.routes[n.id];
      assert.ok(row, `${spec.id}: missing routing entry for ${n.id}`);
      for (const a of routing.anchors) {
        const cell = row[a.id];
        assert.ok(cell, `${spec.id}:${n.id} missing anchor ${a.id}`);
        assert.ok(Number.isFinite(cell.d) && cell.d >= 2, `${spec.id}:${n.id}:${a.id} invalid drive peak mins`);
        assert.ok(Number.isFinite(cell.df) && cell.df >= 2 && cell.d >= cell.df, `${spec.id}:${n.id}:${a.id} invalid drive free-flow mins`);
        assert.ok(Number.isFinite(cell.km) && cell.km >= 0, `${spec.id}:${n.id}:${a.id} invalid drive km`);
        if (cell.t != null) {
          assert.ok(Number.isFinite(cell.t) && cell.t >= 4 && cell.t <= 150, `${spec.id}:${n.id}:${a.id} invalid transit mins ${cell.t}`);
        }
      }
      if (row.union && row.union.t != null) unionHits++;
    }
    const pct = unionHits / data.neighbourhoods.length;
    const minPct = spec.id === 'halifax' ? 0.80 : 0.85;
    assert.ok(pct >= minPct, `${spec.id} GTFS downtown reachability ${(pct * 100).toFixed(1)}% < ${Math.round(minPct * 100)}%`);
  }
});

test('v1.4 StatCan PMD amenities and non-GTA municipal park GIS coverage invariants', () => {
  const scoringCode = fs.readFileSync(path.join(ROOT, 'public', 'scoring.js'), 'utf8');
  const sandbox = { window: {}, Math, Number, Object, Array, Infinity };
  vm.createContext(sandbox);
  vm.runInContext(scoringCode, sandbox, { filename: 'public/scoring.js' });
  const S = sandbox.window.CanliveScoring;

  const minParks = {
    calgary: { populated: 223, distinctGreen: 10 },
    ottawa: { populated: 115, distinctGreen: 10 },
    halifax: { populated: 16, distinctGreen: 5 },
    vancouver: { populated: 40, distinctGreen: 5 },
    montreal: { populated: 19, distinctGreen: 5 },
    edmonton: { populated: 304, distinctGreen: 10 },
    hamilton: { populated: 209, distinctGreen: 10 },
    quebec: { populated: 35, distinctGreen: 8 },
    winnipeg: { populated: 207, distinctGreen: 10 }
  };

  let totalAmenities = 0;
  for (const spec of EXPECTED_METROS) {
    const dataPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));

    let parkPopulated = 0;
    const greenScores = new Set();
    for (const n of data.neighbourhoods) {
      const am = n.amenities;
      assert.ok(am && typeof am === 'object', `${spec.id}:${n.id} missing amenities`);
      assert.ok(Number.isFinite(am.walkAccessScore) && am.walkAccessScore >= 0 && am.walkAccessScore <= 100, `${spec.id}:${n.id} invalid walkAccessScore`);
      assert.ok(Number.isFinite(am.dbCount) && am.dbCount > 0, `${spec.id}:${n.id} invalid dbCount`);
      for (const k of ['grocery', 'pharmacy', 'healthcare', 'childcare', 'parks', 'library', 'transit', 'employment']) {
        assert.ok(am[k] === null || (Number.isFinite(am[k]) && am[k] >= 0 && am[k] <= 100), `${spec.id}:${n.id} invalid amenities.${k}=${am[k]}`);
      }
      totalAmenities++;
      if (n.green.publicParkPct != null) parkPopulated++;
      greenScores.add(S.computeDimensionScores(n).dimScores.green);
    }
    if (minParks[spec.id]) {
      assert.ok(parkPopulated >= minParks[spec.id].populated, `${spec.id}: parkPopulated=${parkPopulated} < ${minParks[spec.id].populated}`);
      assert.ok(greenScores.size >= minParks[spec.id].distinctGreen, `${spec.id}: distinct green scores=${greenScores.size} < ${minParks[spec.id].distinctGreen}`);
    }
  }
  assert.equal(totalAmenities, 1463);
});

test('site/data/manifest.json checksums match built static assets when site/ exists', () => {
  const manifestPath = path.join(ROOT, 'site', 'data', 'manifest.json');
  if (!fs.existsSync(manifestPath)) return;
  const manifest = JSON.parse(fs.readFileSync(manifestPath, 'utf8'));
  assert.equal(manifest.name, 'canlive');
  assert.equal(manifest.totalAreas, 1463);
  assert.equal(manifest.metros.length, 10);
  for (const [rel, meta] of Object.entries(manifest.files)) {
    const full = path.join(ROOT, 'site', 'data', rel);
    assert.ok(fs.existsSync(full), `Missing manifest file: ${rel}`);
    const actualHash = crypto.createHash('sha256').update(fs.readFileSync(full)).digest('hex');
    assert.equal(actualHash, meta.sha256, `SHA-256 mismatch for ${rel}`);
  }
});

test('v2.1 CMHC 2026 polygon crosswalk, strict rentStatus, YRT/DRT GTA routing, and gtfsServiceDates invariants', () => {
  for (const spec of EXPECTED_METROS) {
    const dataPath = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const routingPath = path.join(ROOT, 'data', 'routing', `${spec.id}-routing.json`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    const routing = JSON.parse(fs.readFileSync(routingPath, 'utf8'));

    assert.ok(routing.gtfsServiceDates && typeof routing.gtfsServiceDates === 'object', `${spec.id} missing gtfsServiceDates`);
    for (const ag of routing.agencies) {
      assert.ok(/^\d{8}$/.test(routing.gtfsServiceDates[ag] || ''), `${spec.id}:${ag} invalid service date ${routing.gtfsServiceDates[ag]}`);
    }
    if (spec.id === 'gta') {
      assert.ok(routing.agencies.includes('YRT'), 'GTA routing must include YRT');
      assert.ok(routing.agencies.includes('DRT'), 'GTA routing must include DRT');
    }

    for (const n of data.neighbourhoods) {
      const h = n.housing;
      assert.ok(h && typeof h.rentGeoMethod === 'string' && h.rentGeoMethod.startsWith('polygon_crosswalk'), `${spec.id}:${n.id} missing polygon_crosswalk rentGeoMethod`);
      assert.ok(Array.isArray(h.rentZones) && h.rentZones.length >= 1, `${spec.id}:${n.id} missing rentZones`);
      const wSum = h.rentZones.reduce((acc, z) => acc + (z.weight || 0), 0);
      assert.ok(Math.abs(wSum - 1.0) <= 0.02, `${spec.id}:${n.id} rentZones weight sum ${wSum} != 1.0`);
      assert.ok(h.rentStatus && typeof h.rentStatus === 'object', `${spec.id}:${n.id} missing rentStatus`);
      for (const bk of ['studio', 'br1', 'br2', 'br3']) {
        const st = h.rentStatus[bk];
        assert.ok(['observed', 'cma_fallback', 'unavailable'].includes(st), `${spec.id}:${n.id} invalid rentStatus.${bk}=${st}`);
        if (st === 'unavailable') assert.equal(h.rents[bk], null, `${spec.id}:${n.id} unavailable ${bk} must be null`);
        else assert.ok(Number.isFinite(h.rents[bk]) && h.rents[bk] > 0, `${spec.id}:${n.id} ${st} ${bk} must be positive`);
      }
      if (h.rentScope === 'cma') {
        assert.notEqual(h.confidence, 'high', `${spec.id}:${n.id} CMA fallback must not be labelled high confidence`);
      }
      if (!['neighbourhood', 'neighbourhood_census_2021', 'census_tract_2021', 'neighbourhood_assessment_2026'].includes(h.dwellingValueScope)) {
        assert.notEqual(h.confidence, 'high', `${spec.id}:${n.id} flat municipal/CMA price (${h.dwellingValueScope}) must not be labelled high confidence`);
      }
      assert.ok(h.evidence && h.evidence.income && h.evidence.rent && h.evidence.price, `${spec.id}:${n.id} missing housing.evidence`);
    }
  }

  // Anti-slop UI/copy checks: no stale v1.5 counts or Ontario-only leaks in shared templates
  const indexHtml = fs.readFileSync(path.join(ROOT, 'public', 'index.html'), 'utf8');
  for (const stale of ['708 official', 'across 6 Canadian metros', '11 official GTFS', '83,336', '38/42']) {
    assert.ok(!indexHtml.includes(stale), `Stale string in public/index.html: ${stale}`);
  }
  const renderersSrc = fs.readFileSync(path.join(ROOT, 'public', 'renderers.js'), 'utf8');
  assert.ok(!renderersSrc.includes('on $750k MPAC'), 'public/renderers.js must not leak Ontario MPAC label outside ON');
  assert.ok(renderersSrc.includes("sm.province === 'ON' ? 'Ontario avg = 57.2, Canada = 75.0' : 'Canada avg = 75.0'"), 'Ontario CSI avg must be gated to ON');

  // Known Toronto P0 geography regressions must match official CMHC 2026 polygons
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const byName = (sub) => gta.find((x) => x.name.includes(sub));
  assert.equal(byName('Centennial Scarborough').housing.rentZone, 'Zone 12 - Scarborough (East)');
  assert.equal(byName('Yorkdale-Glen Park').housing.rentZone, 'Zone 15 - North York (Southwest)');
  assert.equal(byName('North Riverdale').housing.rentZone, 'Zone 2 - Toronto (East)');
});

test('v2.2 local 2026 municipal property assessments and Edmonton official names invariants', () => {
  const specs = [
    ['calgary', 150, 150, 50],
    ['edmonton', 180, 180, 80],
    ['winnipeg', 140, 140, 40],
    ['vancouver', 20, 20, 20],
  ];
  for (const [mId, minAll, minGrd, minCnd] of specs) {
    const ns = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', `${mId}-real.json`), 'utf8')).neighbourhoods;
    const sAll = new Set(ns.map((n) => n.census.medianDwellingValue).filter(Boolean));
    const sGrd = new Set(ns.map((n) => n.census.medianGroundOrientedValue).filter(Boolean));
    const sCnd = new Set(ns.map((n) => n.census.medianApartmentValue).filter(Boolean));
    assert.ok(sAll.size >= minAll, `${mId}: distinct medianDwellingValue=${sAll.size} < ${minAll}`);
    assert.ok(sGrd.size >= minGrd, `${mId}: distinct medianGroundOrientedValue=${sGrd.size} < ${minGrd}`);
    assert.ok(sCnd.size >= minCnd, `${mId}: distinct medianApartmentValue=${sCnd.size} < ${minCnd}`);
    if (mId === 'edmonton') {
      assert.ok(ns.every((n) => !/^\d+$/.test(n.name)), 'Edmonton neighbourhood names must not be raw numeric codes');
    }
  }
});

test('v2.3 Halifax/Montréal 2026 assessments, Toronto local structure prices, Québec parks, and monotonic IQRs', () => {
  const hfx = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'halifax-real.json'), 'utf8')).neighbourhoods;
  assert.equal(hfx.filter((n) => n.housing.dwellingValueScope === 'neighbourhood_assessment_2026').length, 16);
  assert.ok(new Set(hfx.map((n) => n.census.medianDwellingValue)).size >= 14);

  const mtl = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'montreal-real.json'), 'utf8')).neighbourhoods;
  assert.equal(mtl.filter((n) => n.housing.dwellingValueScope === 'neighbourhood_assessment_2026').length, 19);
  assert.ok(new Set(mtl.map((n) => n.census.medianDwellingValue)).size >= 18);

  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const to = gta.filter((n) => n.region === 'Toronto');
  assert.ok(new Set(to.map((n) => n.census.medianGroundOrientedValue)).size >= 40, 'Toronto ground values must differentiate locally');
  assert.ok(new Set(to.map((n) => n.census.medianApartmentValue)).size >= 40, 'Toronto apartment values must differentiate locally');
  assert.ok(to.every((n) => n.housing.dwellingValueScope === 'neighbourhood_census_2021'), 'Toronto calibrated prices must retain 2021 Census vintage');

  const qc = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'quebec-real.json'), 'utf8')).neighbourhoods;
  assert.equal(qc.filter((n) => n.green.publicParkPct != null).length, 35);
  assert.ok(qc.filter((n) => n.green.publicParkPct > 0).length >= 20);

  // Strict monotonic IQR invariant across all 10 metros
  for (const spec of EXPECTED_METROS) {
    const p = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const ns = JSON.parse(fs.readFileSync(p, 'utf8')).neighbourhoods;
    for (const n of ns) {
      const pr = n.housing && n.housing.priceRange;
      const med = n.census && n.census.medianDwellingValue;
      if (pr && med) {
        assert.ok(pr.p25 <= med && med <= pr.p75, `${spec.id}:${n.id} inverted IQR p25=${pr.p25} med=${med} p75=${pr.p75}`);
      }
    }
  }
});

test('v2.4 StatCan 2021 CT profile (98-401-X2021007) enriches remaining metros without overwriting 2026 assessments', () => {
  const minDistinctAll = {
    gta: 120,
    vancouver: 38,
    montreal: 30,
    calgary: 180,
    ottawa: 70,
    halifax: 16,
    edmonton: 195,
    hamilton: 40,
    quebec: 30,
    winnipeg: 150
  };
  let localCount = 0;
  for (const spec of EXPECTED_METROS) {
    const p = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const ns = JSON.parse(fs.readFileSync(p, 'utf8')).neighbourhoods;
    const distinct = new Set(ns.map((n) => n.census.medianDwellingValue).filter(Boolean)).size;
    assert.ok(distinct >= minDistinctAll[spec.id], `${spec.id}: distinct medianDwellingValue=${distinct} < ${minDistinctAll[spec.id]}`);
    for (const n of ns) {
      const sc = (n.housing && n.housing.dwellingValueScope) || '';
      if (['neighbourhood_assessment_2026', 'neighbourhood_census_2021', 'census_tract_2021'].includes(sc)) {
        localCount++;
      }
    }
  }
  assert.ok(localCount >= 1440, `Expected >= 1440/1463 areas with local price scope, got ${localCount}`);

  // Confirm 2026 municipal assessments were preserved untouched
  const cal = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'calgary-real.json'), 'utf8')).neighbourhoods;
  assert.equal(cal.filter((n) => n.housing.dwellingValueScope === 'neighbourhood_assessment_2026').length, 215);
  const hfx = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'halifax-real.json'), 'utf8')).neighbourhoods;
  assert.equal(hfx.filter((n) => n.housing.dwellingValueScope === 'neighbourhood_assessment_2026').length, 16);
  const mtl = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'montreal-real.json'), 'utf8')).neighbourhoods;
  assert.equal(mtl.filter((n) => n.housing.dwellingValueScope === 'neighbourhood_assessment_2026').length, 19);
});

test('v2.5 CMHC Table 1.1.9 vacant asking rents across 1,463 areas and official Metrolinx GO GTFS fares', () => {
  let zoneObserved2br = 0;
  for (const spec of EXPECTED_METROS) {
    const p = spec.id === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${spec.id}-real.json`);
    const ns = JSON.parse(fs.readFileSync(p, 'utf8')).neighbourhoods;
    for (const n of ns) {
      const h = n.housing || {};
      assert.ok(h.vacantRents && typeof h.vacantRents === 'object', `${spec.id}:${n.id} missing housing.vacantRents`);
      assert.ok(h.vacantRentStatus && typeof h.vacantRentStatus === 'object', `${spec.id}:${n.id} missing housing.vacantRentStatus`);
      assert.ok(Number.isFinite(h.vacantRents.br2) && h.vacantRents.br2 >= 1000, `${spec.id}:${n.id} invalid vacantRents.br2=${h.vacantRents.br2}`);
      if (h.vacantRentStatus.br2 === 'observed') zoneObserved2br++;
    }
  }
  assert.ok(zoneObserved2br >= 1400, `Expected >=1400 zone-observed vacant 2BR rents, got ${zoneObserved2br}`);

  // 100% of GTA & Hamilton GO Transit routes must include exact official GTFS cash fare (gf)
  for (const mid of ['gta', 'hamilton']) {
    const rt = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'routing', `${mid}-routing.json`), 'utf8'));
    let goCount = 0;
    let gfCount = 0;
    for (const areaRoutes of Object.values(rt.routes)) {
      for (const entry of Object.values(areaRoutes)) {
        if (Array.isArray(entry.ag) && entry.ag.includes('GO')) {
          goCount++;
          if (typeof entry.gf === 'number' && entry.gf >= 4.0 && entry.gf <= 35.0) gfCount++;
        }
      }
    }
    assert.ok(goCount > 0, `${mid} expected GO routes`);
    assert.equal(gfCount, goCount, `${mid}: every GO route must carry official GTFS cash fare gf (${gfCount}/${goCount})`);
  }
});
