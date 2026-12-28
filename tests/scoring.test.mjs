import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

function loadScoring() {
  const code = fs.readFileSync(path.join(ROOT, 'public', 'scoring.js'), 'utf8');
  const sandbox = { window: {}, Math, Number, Object, Array, Infinity };
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: 'public/scoring.js' });
  return sandbox.window.CanliveScoring;
}

const S = loadScoring();

function makeArea(overrides = {}) {
  return {
    id: overrides.id || 'area-1',
    name: overrides.name || 'Test Neighbourhood',
    lat: overrides.lat ?? 43.65,
    lng: overrides.lng ?? -79.38,
    taxRate2026: overrides.taxRate2026 ?? 0.9,
    census: {
      ownerStressPct: 22,
      renterStressPct: 38,
      medianDwellingValue: 950000,
      medianRent2021: 1650,
      cmhcRent2Br2025: 1950,
      apartmentPct: 45,
      freeholdPct: 55,
      transitModePct: 35,
      walkBikeModePct: 18,
      bilingualPct: 8,
      ...(overrides.census || {})
    },
    crime: { csi2025: 45, ...(overrides.crime || {}) },
    schools: {
      eqaoAvgPct: 78,
      valueAddPts: 4,
      hasFrenchSchool: true,
      metricLabel: 'Elementary EQAO',
      ...(overrides.schools || {})
    },
    highSchools: overrides.highSchools === undefined
      ? {
          eqaoAvgPct: 76,
          valueAddPts: 3,
          hasFrenchHighSchool: true,
          metricLabel: 'High School EQAO'
        }
      : overrides.highSchools,
    green: { publicParkPct: 15, publicParkHa: 120, ...(overrides.green || {}) },
    transit: {
      doorToUnionMins: 25,
      stationDistKm: 0.8,
      stationsInsideCount: 1,
      ...(overrides.transit || {})
    },
    civic: { hospitalDistKm: 2.5, libraryDistKm: 0.9, ...(overrides.civic || {}) },
    climate: { janMeanC: -3.5, janDaysBelowMinus10: 8, flightPathFlag: false, flightPath: '', ...(overrides.climate || {}) },
    housing: overrides.housing || null,
    amenities: overrides.amenities || null
  };
}

test('computeDimensionScores returns clamped integer scores in [0, 100]', () => {
  const extremeLow = makeArea({
    taxRate2026: 2.5,
    crime: { csi2025: 250 },
    schools: { eqaoAvgPct: 10, valueAddPts: -40, hasFrenchSchool: false },
    highSchools: { eqaoAvgPct: 10, valueAddPts: -40, hasFrenchHighSchool: false },
    green: { publicParkPct: 0, publicParkHa: 0 },
    transit: { doorToUnionMins: 180, stationDistKm: 50, stationsInsideCount: 0 },
    civic: { hospitalDistKm: 40, libraryDistKm: 20 },
    climate: { janMeanC: -30, janDaysBelowMinus10: 31 }
  });
  const extremeHigh = makeArea({
    taxRate2026: 0.2,
    crime: { csi2025: 5 },
    schools: { eqaoAvgPct: 99, valueAddPts: 40, hasFrenchSchool: true },
    highSchools: { eqaoAvgPct: 99, valueAddPts: 40, hasFrenchHighSchool: true },
    green: { publicParkPct: 60, publicParkHa: 5000 },
    transit: { doorToUnionMins: 2, stationDistKm: 0.05, stationsInsideCount: 5 },
    civic: { hospitalDistKm: 0.1, libraryDistKm: 0.05 },
    climate: { janMeanC: 10, janDaysBelowMinus10: 0 }
  });

  for (const area of [extremeLow, extremeHigh]) {
    const { dimScores } = S.computeDimensionScores(area);
    for (const [key, val] of Object.entries(dimScores)) {
      assert.equal(typeof val, 'number', `${key} must be numeric`);
      assert.ok(val >= 0 && val <= 100, `${key}=${val} out of bounds`);
      assert.ok(!Number.isNaN(val), `${key} must not be NaN`);
    }
  }
  assert.equal(S.computeDimensionScores(extremeLow).dimScores.safety, 0);
  assert.equal(S.computeDimensionScores(extremeHigh).dimScores.safety, 100);
});

test('housing modes differentiate renting vs freehold vs condo vs balanced', () => {
  const condoTower = makeArea({
    id: 'condo-area',
    census: {
      apartmentPct: 85,
      freeholdPct: 12,
      ownerStressPct: 30,
      renterStressPct: 31,
      medianRent2021: 1450,
      medianDwellingValue: 750000
    }
  });
  const freeholdSuburb = makeArea({
    id: 'freehold-area',
    census: {
      apartmentPct: 10,
      freeholdPct: 88,
      ownerStressPct: 18,
      renterStressPct: 48,
      medianRent2021: 2250,
      medianDwellingValue: 1350000
    }
  });

  const rentCondo = S.computeDimensionScores(condoTower, { housingMode: 'rent' }).dimScores.housing;
  const rentFree = S.computeDimensionScores(freeholdSuburb, { housingMode: 'rent' }).dimScores.housing;
  const condoCondo = S.computeDimensionScores(condoTower, { housingMode: 'condo' }).dimScores.housing;
  const freeFree = S.computeDimensionScores(freeholdSuburb, { housingMode: 'freehold' }).dimScores.housing;
  const freeCondo = S.computeDimensionScores(condoTower, { housingMode: 'freehold' }).dimScores.housing;
  const allCondo = S.computeDimensionScores(condoTower, { housingMode: 'all' }).dimScores.housing;

  assert.ok(rentCondo > rentFree, 'renter-friendly area must outscore freehold suburb in rent mode');
  assert.ok(freeFree > freeCondo, 'freehold suburb must outscore condo tower in freehold mode');
  assert.ok(condoCondo > freeCondo, 'condo tower must score higher in condo mode than freehold mode');
  assert.notEqual(allCondo, rentCondo, 'balanced mode must differ from rent mode');
});

test('commute anchor recalculates estimated minutes and transit score', () => {
  const northArea = makeArea({
    lat: 43.847,
    lng: -79.382,
    transit: { doorToUnionMins: 58, stationDistKm: 2.5, stationsInsideCount: 0 }
  });
  const unionAnchor = S.COMMUTE_ANCHORS.find((a) => a.id === 'union');
  const markhamAnchor = S.COMMUTE_ANCHORS.find((a) => a.id === 'markham-tech');

  const toUnion = S.computeDimensionScores(northArea, { commuteAnchor: unionAnchor });
  const toMarkham = S.computeDimensionScores(northArea, { commuteAnchor: markhamAnchor });

  assert.equal(toUnion.commute.isGtfsUnion, true);
  assert.equal(toUnion.commute.mins, 58);
  assert.equal(toMarkham.commute.isGtfsUnion, false);
  assert.ok(toMarkham.commute.mins < toUnion.commute.mins, 'nearby workplace anchor must cut commute minutes');
  assert.ok(toMarkham.dimScores.transit > toUnion.dimScores.transit, 'nearby workplace anchor must improve transit score');
});

test('hard non-compensatory vetoes fire and sort vetoed areas below passing areas', () => {
  const strongButVetoed = makeArea({
    id: 'vetoed',
    name: 'Alpha High-Score Vetoed',
    taxRate2026: 1.4,
    crime: { csi2025: 80 },
    schools: { eqaoAvgPct: 50, valueAddPts: 10, hasFrenchSchool: false },
    highSchools: { eqaoAvgPct: 45, valueAddPts: 10, hasFrenchHighSchool: false },
    census: { freeholdPct: 20 },
    transit: { doorToUnionMins: 60, stationDistKm: 3.0, stationsInsideCount: 0 },
    climate: { janMeanC: -2, janDaysBelowMinus10: 5, flightPathFlag: true, flightPath: 'YYZ Runway 23' }
  });
  const passing = makeArea({
    id: 'passing',
    name: 'Zulu Passing',
    taxRate2026: 0.85,
    crime: { csi2025: 40 },
    schools: { eqaoAvgPct: 80, valueAddPts: 2, hasFrenchSchool: true },
    highSchools: { eqaoAvgPct: 78, valueAddPts: 2, hasFrenchHighSchool: true },
    census: { freeholdPct: 60 },
    transit: { doorToUnionMins: 25, stationDistKm: 0.5, stationsInsideCount: 1 },
    climate: { janMeanC: -4, janDaysBelowMinus10: 9, flightPathFlag: false, flightPath: '' }
  });

  const vetoes = {
    maxTaxRate: 1.2,
    maxUnionMins: 40,
    maxCsi2025: 60,
    minEqaoPct: 60,
    minHsEqaoPct: 55,
    minFreeholdPct: 35,
    noFlightPath: true,
    requireFrenchSchool: true,
    requireStationInside: true
  };

  const weights = { housing: 3, transit: 3, safety: 3, schools: 3, green: 3, winterClimate: 3, civic: 3 };
  const ranked = S.scoreAll([strongButVetoed, passing], weights, vetoes);

  assert.equal(ranked[0].id, 'passing');
  assert.equal(ranked[0].isVetoed, false);
  assert.equal(ranked[1].id, 'vetoed');
  assert.equal(ranked[1].isVetoed, true);
  assert.equal(ranked[1].vetoReasons.length, 9, `expected all 9 vetoes to fire, got: ${ranked[1].vetoReasons.join('; ')}`);
});

test('schools score is strictly neutral 50 when both elementary and high school scores are null', () => {
  const noExamArea = makeArea({
    schools: { eqaoAvgPct: null, valueAddPts: null, hasFrenchSchool: true },
    highSchools: { eqaoAvgPct: null, valueAddPts: null, hasFrenchHighSchool: true }
  });
  const noExamNoFr = makeArea({
    schools: { eqaoAvgPct: null, valueAddPts: null, hasFrenchSchool: false },
    highSchools: null
  });
  assert.equal(S.computeDimensionScores(noExamArea).dimScores.schools, 50);
  assert.equal(S.computeDimensionScores(noExamNoFr).dimScores.schools, 50);
});

test('all 10 metros resolve their own downtown commute anchor (Calgary Cityscape regression)', () => {
  const metros = ['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg'];
  for (const metroId of metros) {
    const file = metroId === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${metroId}-real.json`);
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    const defaultAnchor = (data.meta && Array.isArray(data.meta.commuteAnchors) && data.meta.commuteAnchors[0])
      ? data.meta.commuteAnchors[0]
      : S.COMMUTE_ANCHORS[0];

    for (const n of data.neighbourhoods) {
      const { commute, dataPrecision } = S.computeDimensionScores(n, { commuteAnchor: defaultAnchor });
      assert.ok(commute.distKm < 120, `${metroId}:${n.id} implausible downtown distance ${commute.distKm} km`);
      if (metroId !== 'gta') {
        assert.notEqual(commute.anchorLabel, 'Union Station (Downtown)', `${metroId}:${n.id} leaked Union Station label`);
        assert.equal(commute.method, 'station_estimate');
        assert.ok(['polygon_gis', 'pending'].includes(dataPrecision.parks), `${metroId}:${n.id} unexpected parks precision ${dataPrecision.parks}`);
      } else {
        assert.equal(commute.method, 'gtfs_scheduled');
        assert.equal(dataPrecision.parks, 'polygon_gis');
      }
      if (metroId === 'calgary' && /cityscape/i.test(n.name)) {
        assert.ok(commute.distKm < 25, `Calgary Cityscape distance ${commute.distKm} km should be < 25 km`);
        assert.equal(commute.anchorLabel, 'Downtown Calgary (7 Ave Core)');
      }
    }
  }
});

test('housing score uses consistent 2025 CMHC rent without mixing 2021 Census median rent', () => {
  const with2021 = makeArea({ census: { medianRent2021: 1650, cmhcRent2Br2025: 2045 } });
  const without2021 = makeArea({ census: { medianRent2021: null, cmhcRent2Br2025: 2045 } });
  for (const housingMode of ['all', 'rent', 'condo', 'freehold']) {
    const a = S.computeDimensionScores(with2021, { housingMode }).dimScores.housing;
    const b = S.computeDimensionScores(without2021, { housingMode }).dimScores.housing;
    assert.equal(a, b, `housingMode=${housingMode} must not change when only medianRent2021 differs`);
  }
});

test('missing parkland (null) does not trigger minParkPct veto while mapped parks < 2% are vetoed across all 10 metros', () => {
  const weights = { housing: 3, transit: 3, safety: 3, schools: 3, green: 3, winterClimate: 3, civic: 3 };
  let totalNull = 0;
  let totalLow = 0;
  for (const metroId of ['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg']) {
    const file = metroId === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${metroId}-real.json`);
    const data = JSON.parse(fs.readFileSync(file, 'utf8'));
    const expectedLow = data.neighbourhoods.filter((n) => n.green.publicParkPct != null && n.green.publicParkPct < 2).length;
    const expectedNull = data.neighbourhoods.filter((n) => n.green.publicParkPct == null).length;
    const ranked = S.scoreAll(data.neighbourhoods, weights, { minParkPct: 2 });
    const vetoed = ranked.filter((n) => n.isVetoed);
    assert.equal(vetoed.length, expectedLow, `${metroId}: vetoed=${vetoed.length}, expected ${expectedLow} mapped <2%`);
    for (const n of ranked) {
      assert.ok(!n.vetoReasons.some((r) => r.includes('null%')), `${metroId}:${n.id} leaked null% veto reason`);
      if (n.green.publicParkPct == null) {
        assert.equal(n.isVetoed, false, `${metroId}:${n.id} null parkland must not be vetoed`);
        assert.equal(n.dimScores.green, 50, `${metroId}:${n.id} null parkland must remain neutral 50`);
      }
    }
    totalNull += expectedNull;
    totalLow += expectedLow;
  }
  assert.ok(totalNull > 0, 'expected regional-only non-GTA areas with pending local park GIS');
  assert.ok(totalLow > 0, 'expected mapped areas with parkland < 2% to be vetoed');
});

test('v1.4 StatCan PMD amenities differentiate winterClimate and civic while preserving neutral green when park GIS is null', () => {
  const highAccess = makeArea({
    green: { publicParkPct: null, publicParkHa: 0 },
    amenities: { grocery: 92, pharmacy: 88, healthcare: 84, childcare: 80, parks: 90, library: 85, walkAccessScore: 88, amenityDensePct: 80, dbCount: 40, scope: 'dissemination_block' }
  });
  const lowAccess = makeArea({
    green: { publicParkPct: null, publicParkHa: 0 },
    amenities: { grocery: 18, pharmacy: 12, healthcare: 10, childcare: 14, parks: 20, library: null, walkAccessScore: 16, amenityDensePct: 0, dbCount: 12, scope: 'dissemination_block' }
  });
  const hi = S.computeDimensionScores(highAccess);
  const lo = S.computeDimensionScores(lowAccess);
  assert.equal(hi.dimScores.green, 50);
  assert.equal(lo.dimScores.green, 50);
  assert.ok(hi.dimScores.winterClimate > lo.dimScores.winterClimate);
  assert.ok(hi.dimScores.civic > lo.dimScores.civic);
  assert.equal(hi.dataPrecision.amenities, 'dissemination_block');
});

test('dataPrecision and honest veto wording reflect structural and airport proxy terminology', () => {
  const torontoArea = makeArea({ censusScale: 'Neighbourhood', census: { popIsCityWide: false, freeholdPct: 20 }, climate: { flightPathFlag: true, flightPath: 'Pearson (YYZ) airport proximity zone (~4.1 km radius — screening proxy)' } });
  const muniArea = makeArea({ censusScale: 'Municipality', census: { popIsCityWide: true } });

  assert.equal(S.computeDimensionScores(torontoArea).dataPrecision.housing, 'neighbourhood');
  assert.equal(S.computeDimensionScores(muniArea).dataPrecision.housing, 'municipality');

  const reasons = S.evaluateVetoes(torontoArea, { minFreeholdPct: 45, noFlightPath: true });
  assert.ok(reasons.some((r) => r.includes('Ground-oriented')), `expected Ground-oriented wording, got: ${reasons.join('; ')}`);
  assert.ok(reasons.some((r) => r.includes('Airport proximity')), `expected Airport proximity wording, got: ${reasons.join('; ')}`);
});

test('v1.2 housing enrichment restores differentiation across Mississauga, Brampton, Calgary, and Ottawa', () => {
  const weights = { housing: 5, transit: 1, safety: 1, schools: 1, green: 1, winterClimate: 1, civic: 1 };
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const calgary = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'calgary-real.json'), 'utf8')).neighbourhoods;
  const ottawa = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'ottawa-real.json'), 'utf8')).neighbourhoods;

  function distinctHousing(areas, housingMode) {
    const scored = S.scoreAll(areas, weights, {}, { housingMode });
    return new Set(scored.map((n) => n.dimScores.housing)).size;
  }

  const miss = gta.filter((n) => n.municipality === 'Mississauga');
  const bram = gta.filter((n) => n.municipality === 'Brampton');

  assert.ok(distinctHousing(miss, 'all') >= 5, 'Mississauga balanced housing must differentiate');
  assert.ok(distinctHousing(miss, 'rent') >= 3, 'Mississauga rent housing must differentiate');
  assert.ok(distinctHousing(miss, 'condo') >= 2, 'Mississauga condo housing must differentiate');
  assert.ok(distinctHousing(miss, 'freehold') >= 2, 'Mississauga freehold housing must differentiate');

  assert.ok(distinctHousing(bram, 'all') >= 3, 'Brampton balanced housing must differentiate');
  assert.ok(distinctHousing(bram, 'rent') >= 2, 'Brampton rent housing must differentiate');

  assert.ok(distinctHousing(calgary, 'all') >= 6, 'Calgary balanced housing must differentiate');
  assert.ok(distinctHousing(calgary, 'rent') >= 5, 'Calgary rent housing must differentiate');
  assert.ok(distinctHousing(calgary, 'condo') >= 5, 'Calgary condo housing must differentiate');
  assert.ok(distinctHousing(calgary, 'freehold') >= 8, 'Calgary freehold housing must differentiate');

  assert.ok(distinctHousing(ottawa, 'all') >= 9, 'Ottawa balanced housing must differentiate');
  assert.ok(distinctHousing(ottawa, 'rent') >= 10, 'Ottawa rent housing must differentiate');
  assert.ok(distinctHousing(ottawa, 'condo') >= 9, 'Ottawa condo housing must differentiate');
  assert.ok(distinctHousing(ottawa, 'freehold') >= 10, 'Ottawa freehold housing must differentiate');
});

test('v1.2 bedroom rent selector and tenure/condo separation behave accurately', () => {
  const purposeBuilt = makeArea({
    id: 'pbr',
    census: { apartmentPct: 80, renterPct: 78, ownerPct: 22, ownerApartmentPct: 10, condoPct: 12, medianApartmentValue: 550000, medianDwellingValue: 700000 },
    housing: { rents: { studio: 1200, br1: 1550, br2: 2050, br3: 2700 }, vacancyPct: 3.5, condoScope: 'neighbourhood', rentZone: 'Zone A', rentPeriod: 'Oct 2026', confidence: 'high' }
  });
  const ownerCondo = makeArea({
    id: 'condo',
    census: { apartmentPct: 80, renterPct: 28, ownerPct: 72, ownerApartmentPct: 62, condoPct: 62, medianApartmentValue: 550000, medianDwellingValue: 700000 },
    housing: { rents: { studio: 1200, br1: 1550, br2: 2050, br3: 2700 }, vacancyPct: 3.5, condoScope: 'neighbourhood', rentZone: 'Zone A', rentPeriod: 'Oct 2026', confidence: 'high' }
  });

  assert.equal(S.computeDimensionScores(purposeBuilt, { rentBedrooms: 'studio' }).dataPrecision.activeRent, 1200);
  assert.equal(S.computeDimensionScores(purposeBuilt, { rentBedrooms: '1br' }).dataPrecision.activeRent, 1550);
  assert.equal(S.computeDimensionScores(purposeBuilt, { rentBedrooms: '3br' }).dataPrecision.activeRent, 2700);

  const rentPbr = S.computeDimensionScores(purposeBuilt, { housingMode: 'rent' }).dimScores.housing;
  const rentCondo = S.computeDimensionScores(ownerCondo, { housingMode: 'rent' }).dimScores.housing;
  assert.ok(rentPbr > rentCondo, 'purpose-built rental area must outscore owner-condo area in rent mode');

  const condoPbr = S.computeDimensionScores(purposeBuilt, { housingMode: 'condo' }).dimScores.housing;
  const condoOwner = S.computeDimensionScores(ownerCondo, { housingMode: 'condo' }).dimScores.housing;
  assert.ok(condoOwner > condoPbr, 'owner-occupied condo area must outscore purpose-built rental area in condo mode');
});

test('v1.3 routing bundles resolve preset anchors via GTFS/OSM and support transit/drive/best modes', () => {
  const metros = ['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg'];
  for (const metroId of metros) {
    const dataPath = metroId === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${metroId}-real.json`);
    const routingPath = path.join(ROOT, 'data', 'routing', `${metroId}-routing.json`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    const routing = JSON.parse(fs.readFileSync(routingPath, 'utf8'));

    const sample = data.neighbourhoods[0];
    const anc = routing.anchors[0];

    const trRes = S.computeDimensionScores(sample, { commuteAnchor: anc, commuteMode: 'transit', routingMatrix: routing });
    const drRes = S.computeDimensionScores(sample, { commuteAnchor: anc, commuteMode: 'drive', routingMatrix: routing });
    const bsRes = S.computeDimensionScores(sample, { commuteAnchor: anc, commuteMode: 'best', routingMatrix: routing });

    assert.ok(['gtfs_timetable', 'osm_road_network'].includes(trRes.commute.method), `${metroId}: expected routed method, got ${trRes.commute.method}`);
    assert.equal(drRes.commute.method, 'osm_road_network');
    assert.equal(drRes.commute.effectiveMode, 'drive');
    assert.ok(bsRes.commute.mins <= drRes.commute.mins, `${metroId}: best mode must be <= drive mins`);
    if (trRes.commute.transitMins != null) {
      assert.equal(bsRes.commute.mins, Math.min(trRes.commute.transitMins, drRes.commute.driveMins));
    }

    // Custom clicked workplace area without matrix entry must still disclose straight-line heuristic
    const customRes = S.computeDimensionScores(sample, {
      commuteAnchor: { id: 'area:custom-x', label: 'Custom X', short: 'Custom X', lat: sample.lat + 0.1, lng: sample.lng + 0.1 },
      routingMatrix: routing
    });
    assert.equal(customRes.commute.method, 'straight_line_heuristic');
  }
});

test('v2.1 strict transit mode never substitutes driving and missing bedroom rent never substitutes 2BR', () => {
  // Dunrobin (Ottawa) has no AM-peak GTFS route to downtown; must remain transit + null mins + vetoed
  const ottawa = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'ottawa-real.json'), 'utf8'));
  const ottRouting = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'routing', 'ottawa-routing.json'), 'utf8'));
  const dunrobin = ottawa.neighbourhoods.find((n) => /dunrobin/i.test(n.name));
  assert.ok(dunrobin, 'Expected Dunrobin area in Ottawa');

  const tr = S.computeDimensionScores(dunrobin, {
    commuteAnchor: ottRouting.anchors[0],
    commuteMode: 'transit',
    routingMatrix: ottRouting
  });
  assert.equal(tr.commute.effectiveMode, 'transit');
  assert.equal(tr.commute.status, 'no_transit_route');
  assert.equal(tr.commute.mins, null);
  const vReasons = S.evaluateVetoes(dunrobin, { maxUnionMins: 60 }, tr.commute);
  assert.ok(vReasons.some((r) => /No AM-peak GTFS route/i.test(r)), `Expected no-transit veto, got: ${vReasons.join('; ')}`);

  const best = S.computeDimensionScores(dunrobin, {
    commuteAnchor: ottRouting.anchors[0],
    commuteMode: 'best',
    routingMatrix: ottRouting
  });
  assert.equal(best.commute.effectiveMode, 'drive');
  assert.equal(best.commute.method, 'osm_road_network');
  assert.ok(Number.isFinite(best.commute.mins) && best.commute.mins > 0);

  // Suppressed 3BR+ occupied rent must stay null / unavailable (never silently return br2)
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const suppressed3br = gta.find((n) => n.housing && n.housing.rents && n.housing.rents.br3 === null);
  assert.ok(suppressed3br, 'Expected at least one GTA area with suppressed 3BR+ rent');
  const info = S.resolveActiveRentInfo(suppressed3br, '3br', 'occupied');
  assert.equal(info.rent, null);
  assert.equal(info.status, 'unavailable');

  // Vacant vs occupied vs condo rentBasis resolve distinct verified CMHC tiers
  const pc = gta.find((n) => /Port Credit/i.test(n.name));
  assert.equal(S.resolveActiveRentInfo(pc, '2br', 'vacant').rent, 2346);
  assert.equal(S.resolveActiveRentInfo(pc, '2br', 'occupied').rent, 1893);
  assert.equal(S.resolveActiveRentInfo(pc, '2br', 'condo').rent, 2619);
  assert.equal(S.resolveActiveRentInfo(pc, 'studio', 'condo').rent, null);
});

test('v2.2 mapLayerColor returns valid colors across all 7 selectable choropleth layers', () => {
  assert.deepEqual([...S.VALID_MAP_LAYERS], ['fit', 'monthly_cost', 'leftover', 'price', 'commute', 'evidence', 'guardrails']);
  const good = {
    fitScore: 70,
    isVetoed: false,
    census: { medianDwellingValue: 380000, medianApartmentValue: 320000, medianGroundOrientedValue: 550000 },
    commute: { mins: 20, status: 'routed' },
    affordability: { totalMonthly: 2100, leftoverMonthly: 3800 },
    housing: { confidence: 'high' }
  };
  const missing = {
    fitScore: 40,
    isVetoed: true,
    census: { medianDwellingValue: null },
    commute: { mins: null, status: 'no_transit_route' },
    affordability: { totalMonthly: null, leftoverMonthly: null },
    housing: { confidence: 'low' }
  };
  assert.equal(S.mapLayerColor(good, 'fit'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'fit'), '#B8422B');
  assert.equal(S.mapLayerColor(good, 'monthly_cost'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'monthly_cost'), '#94A3B8');
  assert.equal(S.mapLayerColor(good, 'leftover'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'leftover'), '#94A3B8');
  assert.equal(S.mapLayerColor(good, 'price', 'freehold'), '#247896');
  assert.equal(S.mapLayerColor(missing, 'price'), '#94A3B8');
  assert.equal(S.mapLayerColor(good, 'commute'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'commute'), '#94A3B8');
  assert.equal(S.mapLayerColor(good, 'evidence'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'evidence'), '#C84B31');
  assert.equal(S.mapLayerColor(good, 'guardrails'), '#0F5C6E');
  assert.equal(S.mapLayerColor(missing, 'guardrails'), '#C84B31');
});

test('v2.3 driveRange bounds, 2nd commuter anchor blending, and explainRankDrivers', () => {
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8'));
  const gtaRouting = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'routing', 'gta-routing.json'), 'utf8'));
  const sample = gta.neighbourhoods.find((n) => n.id === 'to-100') || gta.neighbourhoods[0];
  const a1 = gtaRouting.anchors[0];
  const a2 = gtaRouting.anchors[1];

  const one = S.computeDimensionScores(sample, {
    commuteAnchor: a1,
    commuteMode: 'drive',
    routingMatrix: gtaRouting,
    budget: { grossIncome: 120000, downPayment: 100000, interestRate: 4.5, earners: 1, commuters: 1, officeDays: 5 }
  });
  assert.ok(Array.isArray(one.commute.driveRange) && one.commute.driveRange.length === 2);
  assert.ok(one.commute.driveRange[0] >= one.commute.driveFreeFlowMins);
  assert.ok(one.commute.driveRange[0] <= one.commute.driveMins && one.commute.driveMins <= one.commute.driveRange[1]);
  assert.ok(one.commute.driveRange[1] > one.commute.driveRange[0]);
  assert.equal(one.commute2, null);

  const two = S.computeDimensionScores(sample, {
    commuteAnchor: a1,
    commuteAnchor2: a2,
    commuteMode: 'drive',
    routingMatrix: gtaRouting,
    budget: { grossIncome: 120000, downPayment: 100000, interestRate: 4.5, earners: 2, commuters: 2, officeDays: 5 }
  });
  assert.ok(two.commute2 && two.commute2.anchorShort === a2.short);
  assert.notEqual(two.dimScores.transit, one.dimScores.transit);

  const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'config.json'), 'utf8'));
  const drv = S.explainRankDrivers({ dimScores: { housing: 82, transit: 90, safety: 41, schools: 35, green: 60, winterClimate: 55, civic: 70 } }, config.dimensions, config.personas[0].weights);
  assert.equal(drv.strengths.length, 2);
  assert.equal(drv.strengths[0].id, 'transit');
  assert.equal(drv.tradeoffs.length, 2);
  assert.equal(drv.tradeoffs[0].id, 'schools');
});
