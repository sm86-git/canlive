import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

function loadModules() {
  const sandbox = { window: {}, Math, Number, Object, Array, Infinity };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(path.join(ROOT, 'public', 'affordability.js'), 'utf8'), sandbox, { filename: 'public/affordability.js' });
  vm.runInContext(fs.readFileSync(path.join(ROOT, 'public', 'scoring.js'), 'utf8'), sandbox, { filename: 'public/scoring.js' });
  return { A: sandbox.window.CanliveAffordability, S: sandbox.window.CanliveScoring };
}

const { A, S } = loadModules();

test('Canadian semi-annual mortgage compounding matches Bank Act formula', () => {
  const pmt = A.canadianMonthlyMortgage(500000, 5.0, 25);
  assert.ok(Math.abs(pmt - 2908.02) < 0.05, `Expected ~$2,908.02, got ${pmt.toFixed(2)}`);
  assert.equal(A.canadianMonthlyMortgage(0, 5.0, 25), 0);
  assert.equal(Math.round(A.canadianMonthlyMortgage(300000, 0, 25)), 1000);
});

test('Canadian minimum down payment and CMHC premium tiers (incl. $1.5M uninsured cap)', () => {
  assert.equal(A.minimumCanadianDownPayment(400000), 20000);
  assert.equal(A.minimumCanadianDownPayment(500000), 25000);
  assert.equal(A.minimumCanadianDownPayment(800000), 55000);
  assert.equal(A.minimumCanadianDownPayment(1499999), 125000);
  assert.equal(A.minimumCanadianDownPayment(1500000), 300000);

  assert.equal(A.cmhcInsurancePremium(500000, 25000), 19000);   // 4.0% on 475k
  assert.equal(A.cmhcInsurancePremium(800000, 80000), 22320);   // 3.1% on 720k
  assert.equal(A.cmhcInsurancePremium(800000, 120000), 19040);  // 2.8% on 680k
  assert.equal(A.cmhcInsurancePremium(800000, 160000), 0);      // 20% down -> $0
  assert.equal(A.cmhcInsurancePremium(1600000, 160000), 0);     // >= $1.5M uninsured -> $0
});

test('2026 federal/provincial net take-home reflects progressive brackets, dual-earner splitting, and QC abatement', () => {
  const on1 = A.estimateMonthlyNetIncome(120000, 'ON', 1);
  const on2 = A.estimateMonthlyNetIncome(120000, 'ON', 2);
  const ab1 = A.estimateMonthlyNetIncome(120000, 'AB', 1);
  const bc1 = A.estimateMonthlyNetIncome(120000, 'BC', 1);
  const qc1 = A.estimateMonthlyNetIncome(120000, 'QC', 1);
  const ns1 = A.estimateMonthlyNetIncome(120000, 'NS', 1);
  const mb1 = A.estimateMonthlyNetIncome(120000, 'MB', 1);
  const mb2 = A.estimateMonthlyNetIncome(120000, 'MB', 2);

  assert.ok(on2 > on1, 'Dual-earner household must keep more net income than single-earner');
  assert.ok(mb2 > mb1, 'Dual-earner MB household must keep more net income than single-earner');
  assert.ok(ab1 > on1, 'AB must yield higher net income than ON at $120k');
  assert.ok(ab1 > mb1, 'AB must yield higher net income than MB at $120k');
  assert.ok(ab1 > ns1 && bc1 > ns1 && on1 > ns1, 'NS must be lower than AB/BC/ON at $120k');
  assert.ok(ab1 > qc1 && on1 > qc1 && bc1 > qc1, 'QC must be lower than AB/ON/BC at $120k');
  for (const val of [on1, on2, ab1, bc1, qc1, ns1, mb1, mb2]) {
    assert.ok(Number.isFinite(val) && val > 5000 && val < 9500, `Unexpected monthly net income ${val}`);
  }
});

test('transit vs driving monthly commute cost scales properly across all 6 metros', () => {
  const gtaGo = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['GO'], distKm: 30, isGtfsUnion: true }, 'gta', 1);
  const gtaTtc = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['TTC'], distKm: 8, isGtfsUnion: true }, 'gta', 1);
  const gtaDrive = A.computeCommuteMonthlyCost({ effectiveMode: 'drive', driveKm: 20, isGtfsUnion: true }, 'gta', 1);
  const gtaDrive2 = A.computeCommuteMonthlyCost({ effectiveMode: 'drive', driveKm: 20, isGtfsUnion: true }, 'gta', 2);

  assert.ok(gtaGo.monthly > gtaTtc.monthly, 'GO regional pass must exceed TTC pass');
  assert.ok(gtaDrive.monthly > gtaGo.monthly, 'Downtown driving + parking must exceed GO pass');
  assert.ok(gtaDrive2.monthly > gtaDrive.monthly, '2 commuters must cost more than 1');

  const van1 = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', distKm: 5 }, 'vancouver', 1);
  const van3 = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', distKm: 24 }, 'vancouver', 1);
  assert.ok(van3.monthly > van1.monthly, 'TransLink 3-zone must exceed 1-zone');

  const mtlLocal = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['STM'], distKm: 6 }, 'montreal', 1);
  const mtlExo = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['STM', 'exo'], distKm: 22 }, 'montreal', 1);
  assert.ok(mtlExo.monthly > mtlLocal.monthly, 'exo commuter rail must exceed STM Zone A');

  const edmTr = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['ETS'], distKm: 8 }, 'edmonton', 1);
  const hamHsr = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['HSR'], distKm: 6 }, 'hamilton', 1);
  const hamGo = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['HSR', 'GO'], distKm: 18 }, 'hamilton', 1);
  const qcTr = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['RTC'], distKm: 6 }, 'quebec', 1);
  const wpgTr = A.computeCommuteMonthlyCost({ effectiveMode: 'transit', agencies: ['WinnipegTransit'], distKm: 7 }, 'winnipeg', 1);
  assert.ok(edmTr.monthly > 0 && qcTr.monthly > 0 && wpgTr.monthly > 0, 'v2.0 metro transit passes must be positive');
  assert.ok(hamGo.monthly > hamHsr.monthly, 'Hamilton GO commuter option must exceed local HSR pass');
});

test('hard monthly budget cap veto fires when enabled and skips when enforceCap is false', () => {
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8'));
  const sample = gta.neighbourhoods.slice(0, 15);
  const weights = { housing: 3, transit: 3, safety: 3, schools: 3, green: 3, winterClimate: 3, civic: 3 };

  const uncapped = S.scoreAll(sample, weights, {}, {
    metroId: 'gta',
    housingMode: 'rent',
    budget: { ...A.DEFAULT_BUDGET, enforceCap: false, maxMonthlyCost: 1500 }
  });
  assert.equal(uncapped.filter((n) => n.isVetoed).length, 0);

  const capped = S.scoreAll(sample, weights, {}, {
    metroId: 'gta',
    housingMode: 'rent',
    budget: { ...A.DEFAULT_BUDGET, enforceCap: true, maxMonthlyCost: 1500 }
  });
  assert.equal(capped.filter((n) => n.isVetoed).length, sample.length);
  assert.ok(capped[0].vetoReasons.some((r) => r.includes('exceeds $1,500/mo budget')));
});

test('all 1463 areas x 4 housing modes yield valid affordability statuses with zero silent fallbacks', () => {
  const metros = ['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg'];
  const validStatuses = new Set(['comfortable', 'stretched', 'over_budget', 'insufficient_evidence']);
  const weights = { housing: 3, transit: 3, safety: 3, schools: 3, green: 3, winterClimate: 3, civic: 3 };
  let total = 0;

  for (const metroId of metros) {
    const dataPath = metroId === 'gta'
      ? path.join(ROOT, 'data', 'gta-real.json')
      : path.join(ROOT, 'data', 'metros', `${metroId}-real.json`);
    const routingPath = path.join(ROOT, 'data', 'routing', `${metroId}-routing.json`);
    const data = JSON.parse(fs.readFileSync(dataPath, 'utf8'));
    const routing = JSON.parse(fs.readFileSync(routingPath, 'utf8'));
    total += data.neighbourhoods.length;

    for (const housingMode of ['all', 'rent', 'condo', 'freehold']) {
      const scored = S.scoreAll(data.neighbourhoods, weights, {}, {
        metroId,
        housingMode,
        routingMatrix: routing,
        commuteAnchor: routing.anchors[0],
        budget: A.DEFAULT_BUDGET
      });
      for (const n of scored) {
        const af = n.affordability;
        assert.ok(af, `${metroId}:${n.id}:${housingMode} missing affordability`);
        assert.ok(validStatuses.has(af.status), `${metroId}:${n.id}:${housingMode} invalid status ${af.status}`);
        assert.ok(Number.isFinite(af.grossMonthly) && Number.isFinite(af.netMonthly));
        if (af.status === 'insufficient_evidence') {
          assert.equal(af.totalMonthly, null, `${metroId}:${n.id}:${housingMode} insufficient must have null totalMonthly`);
          assert.ok(af.unavailableReason && af.unavailableReason.length > 0, `${metroId}:${n.id}:${housingMode} missing unavailableReason`);
        } else {
          for (const field of ['housingMonthly', 'commuteMonthly', 'totalMonthly', 'leftoverMonthly', 'grossSharePct', 'netSharePct']) {
            assert.ok(Number.isFinite(af[field]), `${metroId}:${n.id}:${housingMode} non-finite ${field}=${af[field]}`);
          }
          assert.ok(af.totalMonthly > 500 && af.totalMonthly < 30000, `${metroId}:${n.id}:${housingMode} implausible totalMonthly=${af.totalMonthly}`);
        }
      }
    }
  }
  assert.equal(total, 1463);
});

test('v2.1 affordability returns insufficient_evidence for no-transit-route, suppressed rent, and missing price (never $750k)', () => {
  // 1. No transit route (Dunrobin in transit mode)
  const ottawa = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'metros', 'ottawa-real.json'), 'utf8'));
  const ottRouting = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'routing', 'ottawa-routing.json'), 'utf8'));
  const dunrobin = ottawa.neighbourhoods.find((n) => /dunrobin/i.test(n.name));
  const dunRes = S.computeDimensionScores(dunrobin, {
    metroId: 'ottawa',
    housingMode: 'rent',
    commuteMode: 'transit',
    commuteAnchor: ottRouting.anchors[0],
    routingMatrix: ottRouting,
    budget: A.DEFAULT_BUDGET
  });
  assert.equal(dunRes.affordability.commuteMonthly, null);
  assert.equal(dunRes.affordability.totalMonthly, null);
  assert.equal(dunRes.affordability.status, 'insufficient_evidence');

  // 2. Suppressed 3BR+ occupied rent (never substitutes 2BR) & suppressed condo Studio
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const sup3 = gta.find((n) => n.housing && n.housing.rents && n.housing.rents.br3 === null);
  const supRes = A.computeHouseholdCost(sup3, { effectiveMode: 'transit', status: 'routed', distKm: 10 }, {
    metroId: 'gta',
    housingMode: 'rent',
    rentBedrooms: '3br',
    rentBasis: 'occupied',
    budget: A.DEFAULT_BUDGET
  });
  assert.equal(supRes.rent.monthlyRent, null);
  assert.equal(supRes.totalMonthly, null);
  assert.equal(supRes.status, 'insufficient_evidence');

  const supCondoStudio = A.computeHouseholdCost(sup3, { effectiveMode: 'transit', status: 'routed', distKm: 10 }, {
    metroId: 'gta',
    housingMode: 'rent',
    rentBedrooms: 'studio',
    rentBasis: 'condo',
    budget: A.DEFAULT_BUDGET
  });
  assert.equal(supCondoStudio.rent.monthlyRent, null);
  assert.equal(supCondoStudio.status, 'insufficient_evidence');

  // 3. Missing purchase price (never fabricates $750,000)
  const noPriceArea = { ...sup3, census: { ...sup3.census, medianDwellingValue: null, medianApartmentValue: null, medianGroundOrientedValue: null } };
  const noPriceRes = A.computeHouseholdCost(noPriceArea, { effectiveMode: 'transit', status: 'routed', distKm: 10 }, {
    metroId: 'gta',
    housingMode: 'freehold',
    budget: A.DEFAULT_BUDGET
  });
  assert.equal(noPriceRes.own.price, null);
  assert.equal(noPriceRes.own.status, 'insufficient_evidence');
  assert.equal(noPriceRes.totalMonthly, null);
  assert.equal(noPriceRes.status, 'insufficient_evidence');

  // 4. Decoupled earners vs commuters (0 = remote worker): net income depends ONLY on earners
  const e1c0 = A.computeHouseholdCost(sup3, { effectiveMode: 'transit', status: 'no_transit_route', distKm: 30 }, {
    metroId: 'ottawa', housingMode: 'rent', rentBedrooms: '2br', budget: { ...A.DEFAULT_BUDGET, earners: 1, commuters: 0 }
  });
  const e1c1 = A.computeHouseholdCost(sup3, { effectiveMode: 'transit', status: 'routed', distKm: 10 }, {
    metroId: 'ottawa', housingMode: 'rent', rentBedrooms: '2br', budget: { ...A.DEFAULT_BUDGET, earners: 1, commuters: 1 }
  });
  const e2c0 = A.computeHouseholdCost(sup3, { effectiveMode: 'transit', status: 'no_transit_route', distKm: 30 }, {
    metroId: 'ottawa', housingMode: 'rent', rentBedrooms: '2br', budget: { ...A.DEFAULT_BUDGET, earners: 2, commuters: 0 }
  });
  assert.equal(e1c0.netMonthly, e1c1.netMonthly, 'Changing commuters must NOT change take-home pay');
  assert.ok(e2c0.netMonthly > e1c0.netMonthly, 'Changing earners 1->2 MUST increase take-home pay');
  assert.equal(e1c0.commuteMonthly, 0, 'Remote worker (commuters=0) must have $0 commute cost even without GTFS route');
  assert.equal(e1c0.commute.mode, 'remote');
  assert.ok(e1c0.totalMonthly != null && e1c0.status !== 'insufficient_evidence', 'Remote worker should not be blocked by no_transit_route');
});

test('v2.3 hybrid officeDays, 2-workplace dual commuter, and sensitivity analysis behave accurately', () => {
  const cm1 = { effectiveMode: 'transit', status: 'routed', distKm: 10, agencies: ['TTC'] };
  const cm2 = { effectiveMode: 'drive', status: 'routed', driveKm: 15, distKm: 12, isGtfsUnion: false };

  // Hybrid transit: 5d = full $156 pass; 2d = pay-per-ride < $156; 0d = $0 remote
  const t5 = A.computeCommuteMonthlyCost(cm1, 'gta', 1, 5);
  const t2 = A.computeCommuteMonthlyCost(cm1, 'gta', 1, 2);
  const t0 = A.computeCommuteMonthlyCost(cm1, 'gta', 1, 0);
  assert.equal(t5.monthly, 156);
  assert.ok(t2.monthly > 0 && t2.monthly < 156 && t2.breakdown.payPerRide === true);
  assert.equal(t0.monthly, 0);
  assert.equal(t0.mode, 'remote');

  // Hybrid driving scales fuel/parking with office days while preserving fixed vehicle baseline
  const d5 = A.computeCommuteMonthlyCost(cm2, 'gta', 1, 5);
  const d2 = A.computeCommuteMonthlyCost(cm2, 'gta', 1, 2);
  assert.ok(d2.monthly > A.DRIVE_ASSUMPTIONS.fixedVehicleMonthly && d2.monthly < d5.monthly);

  // Dual commuter with 2 distinct workplaces sums both commutes cleanly
  const two = A.computeCommuteMonthlyCost(cm1, 'gta', 2, 5, cm2);
  assert.equal(two.available, true);
  assert.equal(two.breakdown.usesTwoWorkplaces, true);
  assert.equal(two.monthly, t5.monthly + d5.monthly);

  // Sensitivity analysis: +1.0% rate stress + rent-vs-buy spread
  const sampleArea = {
    taxRate2026: 0.72,
    census: { medianDwellingValue: 750000, apartmentPct: 40, freeholdPct: 60 },
    housing: { rents: { br2: 2400 }, rentStatus: { br2: 'observed' } }
  };
  const af = A.computeHouseholdCost(sampleArea, cm1, {
    metroId: 'gta',
    housingMode: 'all',
    rentBedrooms: '2br',
    budget: { ...A.DEFAULT_BUDGET, interestRate: 4.5 }
  });
  assert.ok(af.sensitivity && af.sensitivity.ratePlus1 && af.sensitivity.rentVsBuy);
  assert.equal(af.sensitivity.ratePlus1.newRate, 5.5);
  assert.equal(af.own.interestMonthly + af.own.principalMonthly, af.own.mortgageMonthly);
  assert.equal(af.own.unrecoverableTotalMonthly, af.totalMonthly - af.own.principalMonthly);
  assert.equal(af.sensitivity.rentVsBuy.propertyMismatch, true);

  // Qualifying income must satisfy OSFI GDS <= 39.0% at the stress rate
  const afFree = A.computeHouseholdCost(
    { taxRate2026: 0.72, census: { medianDwellingValue: 1233000, medianGroundOrientedValue: 1233000, medianApartmentValue: 650000, apartmentPct: 30, freeholdPct: 70 }, housing: { rents: { br2: 1805 }, rentStatus: { br2: 'observed' } } },
    cm1,
    { metroId: 'gta', housingMode: 'freehold', rentBedrooms: '2br', budget: { ...A.DEFAULT_BUDGET, grossIncome: 120000, downPayment: 100000 } }
  );
  assert.equal(afFree.sensitivity.rentVsBuy.propertyMismatch, true);
  assert.ok(afFree.own.minQualifyingIncome >= 250000);
  const afQual = A.computeHouseholdCost(
    { taxRate2026: 0.72, census: { medianDwellingValue: 1233000, medianGroundOrientedValue: 1233000, medianApartmentValue: 650000, apartmentPct: 30, freeholdPct: 70 }, housing: { rents: { br2: 1805 }, rentStatus: { br2: 'observed' } } },
    cm1,
    { metroId: 'gta', housingMode: 'freehold', rentBedrooms: '2br', budget: { ...A.DEFAULT_BUDGET, grossIncome: afFree.own.minQualifyingIncome, downPayment: 100000 } }
  );
  assert.ok(afQual.own.gdsPct <= 39.0, `Expected GDS <= 39.0 at qualifying income, got ${afQual.own.gdsPct}`);

  const afCondo = A.computeHouseholdCost(
    { taxRate2026: 0.72, census: { medianDwellingValue: 900000, medianApartmentValue: 650000, apartmentPct: 70, freeholdPct: 30 }, housing: { rents: { br2: 2300 }, rentStatus: { br2: 'observed' } } },
    cm1,
    { metroId: 'gta', housingMode: 'condo', rentBedrooms: '2br', budget: A.DEFAULT_BUDGET }
  );
  assert.equal(afCondo.sensitivity.rentVsBuy.propertyMismatch, false);
  assert.equal(afCondo.own.interestMonthly + afCondo.own.principalMonthly, afCondo.own.mortgageMonthly);
  assert.ok(af.sensitivity.ratePlus1.deltaMonthly > 0);
  assert.equal(af.sensitivity.rentVsBuy.ownMinusRent, af.ownTotalMonthly - af.rentTotalMonthly);
  assert.ok(af.sensitivity.rentVsBuy.priceToAnnualRent > 20);
});

test('v2.5 official Metrolinx GO PRESTO loyalty formula & CMHC Table 1.1.9 vacant vs occupied vs condo rentBasis', () => {
  // Port Credit GO -> Union official cash fare $7.15:
  // Trips 1-35: 15.7% off => $6.03/trip; Trips 36-40: 88.3% off => $0.84/trip; Trips 41+: $0
  const pc5 = A.computeGoPrestoMonthlyCost(7.15, 42);
  const pc5Cap = A.computeGoPrestoMonthlyCost(7.15, 60);
  const pc2 = A.computeGoPrestoMonthlyCost(7.15, 17);
  assert.equal(pc5.prestoSingle, 6.03);
  assert.equal(pc5.monthly, 215);
  assert.equal(pc5Cap.monthly, 215, 'Trips 41+ must be free under Metrolinx 40-trip cap');
  assert.equal(pc2.monthly, Math.round(17 * 6.03));

  // Verify computeCommuteMonthlyCost uses exact GTFS GO fare when present
  const goComm = A.computeCommuteMonthlyCost(
    { effectiveMode: 'transit', status: 'routed', agencies: ['GO'], distKm: 24, goCashFare: 7.15 },
    'gta', 1, 5
  );
  assert.equal(goComm.monthly, 215);
  assert.equal(goComm.breakdown.fareSource, 'gtfs_go_presto');
  assert.match(goComm.label, /GO PRESTO \(\$215\)/);

  // Verify Port Credit rentBasis switching (vacant asking vs occupied existing vs condo stock)
  const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8')).neighbourhoods;
  const pc = gta.find((n) => /Port Credit/i.test(n.name));
  assert.ok(pc);
  const cm = { effectiveMode: 'transit', status: 'routed', agencies: ['GO'], distKm: 22, goCashFare: 7.15 };
  const rVac = A.computeHouseholdCost(pc, cm, { metroId: 'gta', housingMode: 'rent', rentBedrooms: '2br', rentBasis: 'vacant', budget: A.DEFAULT_BUDGET });
  const rOcc = A.computeHouseholdCost(pc, cm, { metroId: 'gta', housingMode: 'rent', rentBedrooms: '2br', rentBasis: 'occupied', budget: A.DEFAULT_BUDGET });
  const rCon = A.computeHouseholdCost(pc, cm, { metroId: 'gta', housingMode: 'rent', rentBedrooms: '2br', rentBasis: 'condo', budget: A.DEFAULT_BUDGET });
  assert.equal(rVac.rent.monthlyRent, 2346);
  assert.equal(rOcc.rent.monthlyRent, 1893);
  assert.equal(rCon.rent.monthlyRent, 2619);
  assert.equal(rVac.rentBasis, 'vacant');
  assert.equal(rOcc.rentBasis, 'occupied');
  assert.equal(rCon.rentBasis, 'condo');
});
