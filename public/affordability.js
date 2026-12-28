'use strict';

/**
 * canlive — Pure Canadian Household Affordability & Monthly Cost Engine
 *
 * Models monthly housing + commute outlays using:
 *   - Exact Canadian semi-annual mortgage compounding (Bank Act / Interest Act)
 *   - Canadian minimum down-payment rules & $1.5M CMHC insured-mortgage cap
 *   - OSFI B-20 stress test (max(5.25%, contractRate + 2.0%), GDS <= 39%)
 *   - 2026 Federal + Provincial (ON, BC, QC, AB, NS, MB) progressive income tax,
 *     CPP/QPP, CPP2/QPP2, and EI payroll deductions (split by earners=1|2)
 *   - Published adult monthly transit pass baselines & driving operating costs
 *     (scaled independently by commuters=0|1|2; 0 = remote worker)
 *
 * Zero external dependencies. Attaches window.CanliveAffordability.
 */
(function (global) {
  const DEFAULT_BUDGET = Object.freeze({
    grossIncome: 120000,
    downPayment: 100000,
    interestRate: 4.5,
    earners: 1,
    commuters: 1,
    officeDays: 5,
    enforceCap: false,
    maxMonthlyCost: null
  });

  const PROVINCE_BY_METRO = Object.freeze({
    gta: 'ON',
    vancouver: 'BC',
    montreal: 'QC',
    calgary: 'AB',
    ottawa: 'ON',
    halifax: 'NS',
    edmonton: 'AB',
    hamilton: 'ON',
    quebec: 'QC',
    winnipeg: 'MB'
  });

  const TRANSIT_PASS_BY_METRO = Object.freeze({
    gta: { local: 156, regionalBase: 156, regionalPerKm: 6.0, regionalCap: 365 },
    vancouver: { local: 107, zone2: 143, zone3: 194 },
    montreal: { local: 100, regional: 160 },
    calgary: { local: 118 },
    ottawa: { local: 135 },
    halifax: { local: 90 },
    edmonton: { local: 100 },
    hamilton: { local: 121, regionalBase: 121, regionalPerKm: 5.5, regionalCap: 365 },
    quebec: { local: 98 },
    winnipeg: { local: 112 }
  });

  const CONDO_FEE_BY_BEDROOM = Object.freeze({
    studio: 420,
    '1br': 540,
    '2br': 720,
    '3br': 920
  });

  const DRIVE_ASSUMPTIONS = Object.freeze({
    workdaysPerMonth: 21,
    marginalPerKm: 0.24,
    fixedVehicleMonthly: 380,
    downtownParkingMonthly: 180
  });

  const RENT_KEY_BY_BEDROOM = Object.freeze({
    studio: 'studio',
    '1br': 'br1',
    '2br': 'br2',
    '3br': 'br3'
  });

  // 2026 Federal + Provincial progressive bracket tables (lower-bound thresholds)
  const FEDERAL_2026 = {
    bpa: 16129,
    bpaRate: 0.15,
    brackets: [
      [0, 0.15],
      [57375, 0.205],
      [114750, 0.26],
      [177882, 0.29],
      [253414, 0.33]
    ]
  };

  const PROV_2026 = {
    ON: {
      bpa: 12747,
      bpaRate: 0.0505,
      brackets: [
        [0, 0.0505],
        [52886, 0.0915],
        [105775, 0.1116],
        [150000, 0.1216],
        [220000, 0.1316]
      ],
      surtax: [
        [5710, 0.20],
        [7307, 0.36]
      ]
    },
    BC: {
      bpa: 12932,
      bpaRate: 0.0506,
      brackets: [
        [0, 0.0506],
        [49279, 0.077],
        [98560, 0.105],
        [113158, 0.1229],
        [137407, 0.147],
        [186306, 0.168],
        [259829, 0.205]
      ]
    },
    QC: {
      bpa: 18571,
      bpaRate: 0.14,
      brackets: [
        [0, 0.14],
        [53255, 0.19],
        [106495, 0.24],
        [129590, 0.2575]
      ]
    },
    AB: {
      bpa: 22323,
      bpaRate: 0.08,
      brackets: [
        [0, 0.08],
        [60000, 0.10],
        [151234, 0.12],
        [181481, 0.13],
        [241974, 0.14],
        [362961, 0.15]
      ]
    },
    NS: {
      bpa: 11744,
      bpaRate: 0.0879,
      brackets: [
        [0, 0.0879],
        [30507, 0.1495],
        [61015, 0.1667],
        [95883, 0.175],
        [154650, 0.21]
      ]
    },
    MB: {
      bpa: 15780,
      bpaRate: 0.108,
      brackets: [
        [0, 0.108],
        [47000, 0.1275],
        [100000, 0.174]
      ]
    }
  };

  function progressiveTax(income, brackets) {
    if (income <= 0) return 0;
    let tax = 0;
    for (let i = 0; i < brackets.length; i++) {
      const lower = brackets[i][0];
      const rate = brackets[i][1];
      const upper = i + 1 < brackets.length ? brackets[i + 1][0] : Infinity;
      if (income <= lower) break;
      const slice = Math.min(income, upper) - lower;
      if (slice > 0) tax += slice * rate;
    }
    return tax;
  }

  function estimateSingleEarnerTaxAndPayroll(income, province) {
    if (income <= 0) return 0;
    const prov = PROV_2026[province] ? province : 'ON';
    const pTable = PROV_2026[prov];

    // Federal income tax (less BPA credit; apply 16.5% Quebec abatement for QC)
    let fed = Math.max(0, progressiveTax(income, FEDERAL_2026.brackets) - FEDERAL_2026.bpa * FEDERAL_2026.bpaRate);
    if (prov === 'QC') {
      fed *= (1 - 0.165);
    }

    // Provincial income tax (less BPA credit; add Ontario surtax where applicable)
    let provTax = Math.max(0, progressiveTax(income, pTable.brackets) - pTable.bpa * pTable.bpaRate);
    if (pTable.surtax) {
      let sur = 0;
      for (let i = 0; i < pTable.surtax.length; i++) {
        const thresh = pTable.surtax[i][0];
        const sRate = pTable.surtax[i][1];
        if (provTax > thresh) sur += (provTax - thresh) * sRate;
      }
      provTax += sur;
    }

    // CPP / QPP + CPP2 / QPP2
    const cppBaseRate = prov === 'QC' ? 0.064 : 0.0595;
    const cppBase = Math.max(0, Math.min(income, 71300) - 3500) * cppBaseRate;
    const cpp2 = Math.max(0, Math.min(income, 81200) - 71300) * 0.04;

    // EI (lower employee rate in QC)
    const eiRate = prov === 'QC' ? 0.0131 : 0.0164;
    const ei = Math.max(0, Math.min(income, 65700)) * eiRate;

    return fed + provTax + cppBase + cpp2 + ei;
  }

  function estimateMonthlyNetIncome(grossIncome, province = 'ON', earners = 1) {
    const gross = Number(grossIncome);
    if (!Number.isFinite(gross) || gross <= 0) return 0;
    const nEarners = earners === 2 ? 2 : 1;
    const perEarner = gross / nEarners;
    const totalTax = estimateSingleEarnerTaxAndPayroll(perEarner, province) * nEarners;
    return Math.round(Math.max(0, gross - totalTax) / 12);
  }

  /**
   * Exact Canadian semi-annual compounding monthly mortgage payment.
   */
  function canadianMonthlyMortgage(principal, annualRatePct, amortYears = 25) {
    const p = Number(principal);
    const r = Number(annualRatePct);
    const yrs = Number(amortYears) || 25;
    if (!Number.isFinite(p) || p <= 0) return 0;
    const n = yrs * 12;
    if (!Number.isFinite(r) || r <= 0) return p / n;
    const rSemi = (r / 100) / 2;
    const rMonth = Math.pow(1 + rSemi, 1 / 6) - 1;
    const factor = Math.pow(1 + rMonth, n);
    return p * (rMonth * factor) / (factor - 1);
  }

  /**
   * Canadian minimum down-payment rules (including Dec 2024 $1.5M insured cap).
   */
  function minimumCanadianDownPayment(price) {
    const p = Number(price);
    if (!Number.isFinite(p) || p <= 0) return 0;
    if (p <= 500000) return Math.round(p * 0.05);
    if (p < 1500000) return Math.round(25000 + (p - 500000) * 0.10);
    return Math.round(p * 0.20);
  }

  /**
   * CMHC mortgage default insurance premium (0 when >=20% down or >=$1.5M price).
   */
  function cmhcInsurancePremium(price, downPayment) {
    const p = Number(price);
    const dp = Number(downPayment);
    if (!Number.isFinite(p) || p <= 0 || p >= 1500000) return 0;
    if (!Number.isFinite(dp) || dp >= p * 0.20) return 0;
    const loan = Math.max(0, p - Math.max(0, dp));
    const ltv = loan / p;
    const rate = ltv <= 0.85 ? 0.028 : ltv <= 0.90 ? 0.031 : 0.040;
    return Math.round(loan * rate);
  }

  const VALID_RENT_BASES = new Set(['vacant', 'occupied', 'condo']);

  /**
   * Official Metrolinx GO Transit PRESTO monthly fare with loyalty tiers & One Fare ($0 local transfer):
   *   - Trips  1–35: 15.7% off cash single adult fare (x 0.843)
   *   - Trips 36–40: 88.3% off cash single adult fare (x 0.117)
   *   - Trips 41+  : 100% off ($0.00 monthly cap)
   */
  function computeGoPrestoMonthlyCost(cashFare, tripsPerMonth = 42) {
    const cf = Number(cashFare);
    const trips = Math.max(0, Math.round(Number(tripsPerMonth) || 0));
    if (!Number.isFinite(cf) || cf <= 0 || trips <= 0) {
      return { monthly: 0, prestoSingle: 0, fullCapMonthly: 0, trips: 0 };
    }
    const prestoSingle = Math.round(cf * (1 - 0.157) * 100) / 100;
    const tier2Single = Math.round(cf * (1 - 0.883) * 100) / 100;
    const t1 = Math.min(trips, 35);
    const t2 = Math.max(0, Math.min(trips, 40) - 35);
    const monthly = Math.round(t1 * prestoSingle + t2 * tier2Single);
    const fullCapMonthly = Math.round(35 * prestoSingle + 5 * tier2Single);
    return { monthly, prestoSingle, fullCapMonthly, trips };
  }

  function singleTransitPassPrice(cm, passCfg, metroId) {
    const agencies = Array.isArray(cm.agencies) ? cm.agencies : [];
    const distKm = Number.isFinite(cm.distKm) ? cm.distKm : 10;
    if (metroId === 'gta' || metroId === 'hamilton') {
      if (agencies.includes('GO')) {
        return Math.min(passCfg.regionalCap, Math.round(passCfg.regionalBase + Math.max(0, distKm - 10) * passCfg.regionalPerKm));
      }
      return passCfg.local;
    }
    if (metroId === 'vancouver') {
      return distKm >= 18 ? passCfg.zone3 : distKm >= 8 ? passCfg.zone2 : passCfg.local;
    }
    if (metroId === 'montreal') {
      return agencies.includes('exo') ? passCfg.regional : passCfg.local;
    }
    return passCfg.local;
  }

  function singleCommuterMonthlyCost(cm, passCfg, metroId, officeDays, workdays, includeFixedVehicle) {
    if (!cm || cm.status === 'no_transit_route') {
      return { available: false, mode: 'transit', monthly: null };
    }
    if (cm.effectiveMode === 'drive') {
      const oneWayKm = cm.driveKm != null && Number.isFinite(cm.driveKm)
        ? cm.driveKm
        : (Number.isFinite(cm.distKm) ? cm.distKm : 10) * 1.24;
      const monthlyKm = Math.round(oneWayKm * 2 * workdays);
      const fuelMaint = Math.round(monthlyKm * DRIVE_ASSUMPTIONS.marginalPerKm);
      const parking = cm.isGtfsUnion
        ? Math.round(DRIVE_ASSUMPTIONS.downtownParkingMonthly * (officeDays / 5))
        : 0;
      const vehicleFixed = includeFixedVehicle ? DRIVE_ASSUMPTIONS.fixedVehicleMonthly : 0;
      return {
        available: true,
        mode: 'drive',
        monthly: fuelMaint + parking + vehicleFixed,
        oneWayKm: Math.round(oneWayKm * 10) / 10,
        monthlyKm,
        fuelMaint,
        parking,
        vehicleFixed
      };
    }
    const agencies = Array.isArray(cm.agencies) ? cm.agencies : [];
    if ((metroId === 'gta' || metroId === 'hamilton') && agencies.includes('GO') && Number.isFinite(cm.goCashFare) && cm.goCashFare > 0) {
      const trips = Math.round(2 * workdays);
      const go = computeGoPrestoMonthlyCost(cm.goCashFare, trips);
      return {
        available: true,
        mode: 'transit',
        monthly: go.monthly,
        fullPass: go.fullCapMonthly,
        payPerRide: go.monthly < go.fullCapMonthly,
        fareSource: 'gtfs_go_presto',
        goCashFare: cm.goCashFare,
        goPrestoSingle: go.prestoSingle
      };
    }
    const fullPass = singleTransitPassPrice(cm, passCfg, metroId);
    const payPerRide = Math.round((fullPass / 36) * 2 * workdays);
    const singleFare = officeDays >= 5 ? fullPass : Math.min(fullPass, payPerRide);
    return {
      available: true,
      mode: 'transit',
      monthly: singleFare,
      fullPass,
      payPerRide: singleFare < fullPass
    };
  }

  function computeCommuteMonthlyCost(commute, metroId = 'gta', commuters = 1, officeDays = 5, commute2 = null) {
    const rawComm = Number(commuters);
    if (rawComm === 0) {
      return {
        monthly: 0,
        available: true,
        mode: 'remote',
        label: 'Remote (0 commuters)',
        breakdown: { commuters: 0, officeDays: 0 }
      };
    }
    const rawDays = officeDays == null ? 5 : Number(officeDays);
    const days = Number.isFinite(rawDays) ? Math.max(0, Math.min(5, Math.round(rawDays))) : 5;
    if (days === 0) {
      return {
        monthly: 0,
        available: true,
        mode: 'remote',
        label: 'Remote (0 office days)',
        breakdown: { commuters: 0, officeDays: 0 }
      };
    }
    const nComm = rawComm === 2 ? 2 : 1;
    const cm = commute || {};
    const passCfg = TRANSIT_PASS_BY_METRO[metroId] || TRANSIT_PASS_BY_METRO.gta;
    const workdays = Math.round((days / 5) * DRIVE_ASSUMPTIONS.workdaysPerMonth);
    const usesTwo = Boolean(nComm === 2 && commute2);

    const c1 = singleCommuterMonthlyCost(cm, passCfg, metroId, days, workdays, true);
    if (!c1.available) {
      return {
        monthly: null,
        available: false,
        mode: 'transit',
        label: 'No AM-peak transit route',
        breakdown: { commuters: nComm, officeDays: days, reason: 'no_transit_route' }
      };
    }

    if (usesTwo) {
      const includeFixed2 = c1.mode !== 'drive';
      const c2 = singleCommuterMonthlyCost(commute2, passCfg, metroId, days, workdays, includeFixed2);
      if (!c2.available) {
        return {
          monthly: null,
          available: false,
          mode: 'transit',
          label: 'No AM-peak transit route',
          breakdown: { commuters: 2, officeDays: days, reason: 'no_transit_route' }
        };
      }
      const total = c1.monthly + c2.monthly;
      const modeLabel = c1.mode === 'drive' && c2.mode === 'drive' ? 'drive' : 'mixed';
      return {
        monthly: total,
        available: true,
        mode: modeLabel,
        label: `2 workplaces (${days}d/wk)`,
        breakdown: {
          commuters: 2,
          officeDays: days,
          usesTwoWorkplaces: true,
          commuter1: c1.monthly,
          commuter2: c2.monthly,
          payPerRide: Boolean(c1.payPerRide || c2.payPerRide)
        }
      };
    }

    if (c1.mode === 'drive') {
      const fuelMaint = c1.fuelMaint * nComm;
      const parking = c1.parking * nComm;
      const vehicleFixed = c1.vehicleFixed;
      const monthly = fuelMaint + parking + vehicleFixed;
      const daySuffix = days < 5 ? ` · ${days}d/wk` : '';
      return {
        monthly,
        available: true,
        mode: 'drive',
        label: (nComm === 2 ? 'Driving (2 commuters)' : 'Driving (1 car)') + daySuffix,
        breakdown: {
          oneWayKm: c1.oneWayKm,
          monthlyKm: c1.monthlyKm,
          fuelMaint,
          parking,
          vehicleFixed,
          commuters: nComm,
          officeDays: days,
          usesTwoWorkplaces: false
        }
      };
    }

    const singlePass = c1.monthly;
    const isGoPresto = c1.fareSource === 'gtfs_go_presto';
    const daySuffix = days < 5 ? (c1.payPerRide ? ` · ${days}d/wk pay/ride` : ` · ${days}d/wk`) : '';
    const baseLabel = isGoPresto
      ? (nComm === 2 ? `GO PRESTO ($${singlePass} × 2)` : `GO PRESTO ($${singlePass})`)
      : (nComm === 2 ? `Transit pass ($${singlePass} × 2)` : `Transit pass ($${singlePass})`);
    return {
      monthly: singlePass * nComm,
      available: true,
      mode: 'transit',
      label: baseLabel + daySuffix,
      breakdown: {
        singlePass,
        fullPass: c1.fullPass,
        fareSource: c1.fareSource || 'published_pass',
        goCashFare: c1.goCashFare || null,
        goPrestoSingle: c1.goPrestoSingle || null,
        commuters: nComm,
        officeDays: days,
        payPerRide: c1.payPerRide,
        usesTwoWorkplaces: false
      }
    };
  }

  function normalizeBudget(raw) {
    const r = raw && typeof raw === 'object' ? raw : {};
    const grossIncome = Number.isFinite(Number(r.grossIncome)) && Number(r.grossIncome) > 0
      ? Math.round(Number(r.grossIncome))
      : DEFAULT_BUDGET.grossIncome;
    const downPayment = Number.isFinite(Number(r.downPayment)) && Number(r.downPayment) >= 0
      ? Math.round(Number(r.downPayment))
      : DEFAULT_BUDGET.downPayment;
    const interestRate = Number.isFinite(Number(r.interestRate)) && Number(r.interestRate) >= 0
      ? Math.round(Number(r.interestRate) * 10) / 10
      : DEFAULT_BUDGET.interestRate;
    const earners = Number(r.earners) === 2 ? 2 : 1;
    const rawComm = r.commuters == null ? DEFAULT_BUDGET.commuters : Number(r.commuters);
    const commuters = [0, 1, 2].includes(rawComm) ? rawComm : DEFAULT_BUDGET.commuters;
    const rawDays = r.officeDays == null ? DEFAULT_BUDGET.officeDays : Number(r.officeDays);
    const officeDays = Number.isFinite(rawDays) ? Math.max(0, Math.min(5, Math.round(rawDays))) : DEFAULT_BUDGET.officeDays;
    const enforceCap = Boolean(r.enforceCap);
    const maxMonthlyCost = Number.isFinite(Number(r.maxMonthlyCost)) && Number(r.maxMonthlyCost) > 0
      ? Math.round(Number(r.maxMonthlyCost))
      : null;
    return { grossIncome, downPayment, interestRate, earners, commuters, officeDays, enforceCap, maxMonthlyCost };
  }

  function computeSensitivity(af, n, budget) {
    const b = normalizeBudget(budget);
    const grossMonthly = af && af.grossMonthly ? af.grossMonthly : Math.round(b.grossIncome / 12);
    let ratePlus1 = null;
    if (af && af.ownAvailable && af.own && af.own.principal != null && af.own.mortgageMonthly != null) {
      const newRate = Math.round((b.interestRate + 1.0) * 10) / 10;
      const newMortgage = Math.round(canadianMonthlyMortgage(af.own.principal, newRate, 25));
      const newStressRate = Math.round(Math.max(5.25, newRate + 2.0) * 10) / 10;
      const newStressPmt = Math.round(canadianMonthlyMortgage(af.own.principal, newStressRate, 25));
      const heatingForGds = af.own.isCondoOwn ? 85 : 175;
      const newStressGdsPct = grossMonthly > 0
        ? Math.round(((newStressPmt + af.own.propertyTaxMonthly + heatingForGds + 0.5 * af.own.condoFeeMonthly) / grossMonthly) * 1000) / 10
        : 0;
      ratePlus1 = {
        newRate,
        newMortgage,
        deltaMonthly: newMortgage - af.own.mortgageMonthly,
        newStressRate,
        newStressGdsPct
      };
    }

    let rentVsBuy = null;
    if (af && af.rentTotalMonthly != null && af.ownTotalMonthly != null && af.rent && af.own) {
      const ownMinusRent = af.ownTotalMonthly - af.rentTotalMonthly;
      const unrecoverableMinusRent = af.own.unrecoverableTotalMonthly != null
        ? af.own.unrecoverableTotalMonthly - af.rentTotalMonthly
        : null;
      const priceToAnnualRent = af.rent.monthlyRent > 0 && af.own.price > 0
        ? Math.round((af.own.price / (af.rent.monthlyRent * 12)) * 10) / 10
        : null;
      rentVsBuy = {
        ownMinusRent,
        unrecoverableMinusRent,
        priceToAnnualRent,
        propertyMismatch: !af.own.isCondoOwn
      };
    }

    return { ratePlus1, rentVsBuy };
  }

  function computeHouseholdCost(n, commute, options = {}) {
    const budget = normalizeBudget(options.budget);
    const housingMode = ['all', 'rent', 'condo', 'freehold'].includes(options.housingMode)
      ? options.housingMode
      : 'all';
    const rentBedrooms = Object.prototype.hasOwnProperty.call(RENT_KEY_BY_BEDROOM, options.rentBedrooms)
      ? options.rentBedrooms
      : '2br';
    const rentBasis = VALID_RENT_BASES.has(options.rentBasis) ? options.rentBasis : 'vacant';
    const metroId = PROVINCE_BY_METRO[options.metroId] ? options.metroId : 'gta';
    const province = PROVINCE_BY_METRO[metroId] || 'ON';

    const c = (n && n.census) || {};
    const h = (n && n.housing) || null;
    const grossMonthly = Math.round(budget.grossIncome / 12);
    const netMonthly = estimateMonthlyNetIncome(budget.grossIncome, province, budget.earners);
    const commuteCost = computeCommuteMonthlyCost(commute, metroId, budget.commuters, budget.officeDays, options.commute2 || null);

    // 1. Rent scenario (strict per-bedroom & rent-basis lookup — NEVER silently substitute 2BR or occupied-as-vacant)
    const bKey = RENT_KEY_BY_BEDROOM[rentBedrooms] || 'br2';
    const bedLabelMap = { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' };
    let monthlyRent = null;
    let rentStatus = 'unavailable';
    let actualRentBasis = rentBasis;
    if (h) {
      if (rentBasis === 'condo') {
        actualRentBasis = 'condo';
        if (h.condoRents && h.condoRents[bKey] != null) {
          monthlyRent = Math.round(h.condoRents[bKey]);
          rentStatus = h.condoRentScope === 'subarea' ? 'observed' : 'cma_fallback';
        }
      } else if (rentBasis === 'vacant' && h.vacantRents) {
        actualRentBasis = 'vacant';
        if (h.vacantRents[bKey] != null) {
          monthlyRent = Math.round(h.vacantRents[bKey]);
          rentStatus = (h.vacantRentStatus && h.vacantRentStatus[bKey]) || 'observed';
        }
      } else if (h.rents) {
        actualRentBasis = 'occupied';
        if (h.rents[bKey] != null) {
          monthlyRent = Math.round(h.rents[bKey]);
          rentStatus = (h.rentStatus && h.rentStatus[bKey]) || 'observed';
        }
      }
    } else if (rentBedrooms === '2br' && c.cmhcRent2Br2025 != null) {
      actualRentBasis = 'occupied';
      monthlyRent = Math.round(c.cmhcRent2Br2025);
      rentStatus = 'observed';
    }
    const rentAvailable = monthlyRent != null;
    const rentUtilities = 135;
    const rentHousingMonthly = rentAvailable ? Math.round(monthlyRent + rentUtilities) : null;
    const rentTotalMonthly = (rentAvailable && commuteCost.available !== false)
      ? rentHousingMonthly + commuteCost.monthly
      : null;

    // 2. Ownership scenario (NEVER fabricate a $750,000 purchase price when missing)
    let rawPrice = c.medianDwellingValue;
    if (housingMode === 'condo') {
      rawPrice = c.medianApartmentValue != null ? c.medianApartmentValue : c.medianDwellingValue;
    } else if (housingMode === 'freehold') {
      rawPrice = c.medianGroundOrientedValue != null ? c.medianGroundOrientedValue : c.medianDwellingValue;
    }
    const ownAvailable = Number.isFinite(Number(rawPrice)) && Number(rawPrice) > 0;
    const price = ownAvailable ? Math.round(Number(rawPrice)) : null;
    const isCondoOwn = housingMode === 'condo' || (housingMode === 'all' && (c.apartmentPct || 0) >= 60);
    const stressRate = Math.round(Math.max(5.25, budget.interestRate + 2.0) * 10) / 10;

    let minDown = null;
    let downShortfall = 0;
    let cmhcPremium = 0;
    let principal = null;
    let mortgageMonthly = null;
    let stressMortgageMonthly = null;
    let propertyTaxMonthly = null;
    let condoFeeMonthly = 0;
    let utilitiesMaintMonthly = isCondoOwn ? 165 : 530;
    let gdsPct = null;
    let interestMonthly = null;
    let principalMonthly = null;
    let unrecoverableHousingMonthly = null;
    let unrecoverableTotalMonthly = null;
    let minQualifyingIncome = null;
    let twentyPctDown = null;
    let ownHousingMonthly = null;
    let ownTotalMonthly = null;

    if (ownAvailable) {
      minDown = minimumCanadianDownPayment(price);
      twentyPctDown = Math.round(price * 0.20);
      downShortfall = Math.max(0, minDown - budget.downPayment);
      const effectiveDown = Math.min(price, budget.downPayment);
      cmhcPremium = downShortfall === 0 ? cmhcInsurancePremium(price, effectiveDown) : 0;
      principal = Math.max(0, price - effectiveDown + cmhcPremium);
      mortgageMonthly = Math.round(canadianMonthlyMortgage(principal, budget.interestRate, 25));
      const rMonth = budget.interestRate > 0 ? Math.pow(1 + (budget.interestRate / 100) / 2, 1 / 6) - 1 : 0;
      interestMonthly = Math.round(principal * rMonth);
      principalMonthly = Math.max(0, mortgageMonthly - interestMonthly);
      stressMortgageMonthly = Math.round(canadianMonthlyMortgage(principal, stressRate, 25));
      const taxRate = (n && Number.isFinite(n.taxRate2026)) ? n.taxRate2026 : 1.0;
      propertyTaxMonthly = Math.round((price * (taxRate / 100)) / 12);
      condoFeeMonthly = isCondoOwn ? (CONDO_FEE_BY_BEDROOM[rentBedrooms] || 720) : 0;
      const heatingForGds = isCondoOwn ? 85 : 175;
      const gdsNumerator = stressMortgageMonthly + propertyTaxMonthly + heatingForGds + 0.5 * condoFeeMonthly;
      gdsPct = grossMonthly > 0
        ? Math.round((gdsNumerator / grossMonthly) * 1000) / 10
        : 0;
      minQualifyingIncome = Math.ceil(((gdsNumerator / 0.39) * 12) / 5000) * 5000;
      ownHousingMonthly = mortgageMonthly + propertyTaxMonthly + condoFeeMonthly + utilitiesMaintMonthly;
      ownTotalMonthly = commuteCost.available !== false ? ownHousingMonthly + commuteCost.monthly : null;
      unrecoverableHousingMonthly = interestMonthly + propertyTaxMonthly + condoFeeMonthly + utilitiesMaintMonthly;
      unrecoverableTotalMonthly = commuteCost.available !== false ? unrecoverableHousingMonthly + commuteCost.monthly : null;
    }

    // 3. Active scenario selection
    const activeIsRent = housingMode === 'rent';
    const housingMonthly = activeIsRent ? rentHousingMonthly : ownHousingMonthly;
    const totalMonthly = activeIsRent ? rentTotalMonthly : ownTotalMonthly;
    const commuteUnavailable = commuteCost.available === false;
    const housingUnavailable = activeIsRent ? !rentAvailable : !ownAvailable;

    let status = 'comfortable';
    let unavailableReason = null;
    let leftoverMonthly = null;
    let grossSharePct = null;
    let netSharePct = null;

    if (commuteUnavailable || housingUnavailable) {
      status = 'insufficient_evidence';
      const reasons = [];
      if (activeIsRent && !rentAvailable) {
        reasons.push(`CMHC ${bedLabelMap[rentBedrooms] || 'requested'} rent unavailable/suppressed for this zone`);
      } else if (!activeIsRent && !ownAvailable) {
        reasons.push('Purchase price benchmark unavailable for this area');
      }
      if (commuteUnavailable) {
        reasons.push('No AM-peak GTFS transit route to selected workplace (switch to Driving or Fastest to estimate car costs)');
      }
      unavailableReason = reasons.join('; ');
    } else {
      leftoverMonthly = netMonthly - totalMonthly;
      grossSharePct = grossMonthly > 0 ? Math.round((totalMonthly / grossMonthly) * 1000) / 10 : 0;
      netSharePct = netMonthly > 0 ? Math.round((totalMonthly / netMonthly) * 1000) / 10 : 0;
      if (budget.enforceCap && budget.maxMonthlyCost > 0 && totalMonthly > budget.maxMonthlyCost) {
        status = 'over_budget';
      } else if (!activeIsRent && (downShortfall > 0 || gdsPct > 39.0 || grossSharePct > 42.0)) {
        status = 'over_budget';
      } else if (activeIsRent && grossSharePct > 40.0) {
        status = 'over_budget';
      } else if (grossSharePct > 32.0 || (!activeIsRent && gdsPct > 32.0)) {
        status = 'stretched';
      }
    }

    const result = {
      activeMode: housingMode,
      activeIsRent,
      province,
      grossMonthly,
      netMonthly,
      housingMonthly,
      commuteMonthly: commuteCost.monthly,
      totalMonthly,
      leftoverMonthly,
      grossSharePct,
      netSharePct,
      status,
      unavailableReason,
      rentStatus,
      rentBasis: actualRentBasis,
      rentAvailable,
      ownAvailable,
      rentTotalMonthly,
      ownTotalMonthly,
      rent: {
        monthlyRent,
        utilities: rentUtilities,
        totalHousing: rentHousingMonthly,
        status: rentStatus,
        basis: actualRentBasis
      },
      own: {
        price,
        status: ownAvailable ? 'observed' : 'insufficient_evidence',
        isCondoOwn,
        minDown,
        downShortfall,
        cmhcPremium,
        principal,
        mortgageMonthly,
        interestMonthly,
        principalMonthly,
        unrecoverableHousingMonthly,
        unrecoverableTotalMonthly,
        minQualifyingIncome,
        twentyPctDown,
        stressRate,
        stressMortgageMonthly,
        propertyTaxMonthly,
        condoFeeMonthly,
        utilitiesMaintMonthly,
        gdsPct,
        totalHousing: ownHousingMonthly
      },
      commute: commuteCost
    };
    result.sensitivity = computeSensitivity(result, n, budget);
    return result;
  }

  /**
   * Binary-search max purchase price satisfying Canadian min down payment and
   * OSFI B-20 stress-test GDS <= 39% (assuming $175/mo heat & avgTaxRate).
   */
  function estimateMaxAffordablePrice(budget, province = 'ON', avgTaxRate = 1.0) {
    const b = normalizeBudget(budget);
    const grossMonthly = b.grossIncome / 12;
    if (grossMonthly <= 0) return 0;
    const stressRate = Math.max(5.25, b.interestRate + 2.0);
    const taxRate = Number.isFinite(Number(avgTaxRate)) && Number(avgTaxRate) > 0 ? Number(avgTaxRate) : 1.0;

    function feasible(price) {
      const minDown = minimumCanadianDownPayment(price);
      if (minDown > b.downPayment) return false;
      const effDown = Math.min(price, b.downPayment);
      const cmhc = cmhcInsurancePremium(price, effDown);
      const principal = Math.max(0, price - effDown + cmhc);
      const stressPmt = canadianMonthlyMortgage(principal, stressRate, 25);
      const propTax = (price * (taxRate / 100)) / 12;
      const gds = (stressPmt + propTax + 175) / grossMonthly;
      return gds <= 0.39;
    }

    if (!feasible(100000)) return 0;
    let lo = 100000;
    let hi = 4000000;
    for (let i = 0; i < 24; i++) {
      const mid = (lo + hi) / 2;
      if (feasible(mid)) lo = mid;
      else hi = mid;
    }
    return Math.round(lo / 5000) * 5000;
  }

  global.CanliveAffordability = {
    DEFAULT_BUDGET,
    PROVINCE_BY_METRO,
    TRANSIT_PASS_BY_METRO,
    CONDO_FEE_BY_BEDROOM,
    DRIVE_ASSUMPTIONS,
    canadianMonthlyMortgage,
    minimumCanadianDownPayment,
    cmhcInsurancePremium,
    computeGoPrestoMonthlyCost,
    estimateMonthlyNetIncome,
    computeCommuteMonthlyCost,
    computeSensitivity,
    computeHouseholdCost,
    estimateMaxAffordablePrice
  };
})(window);
