'use strict';

/**
 * canlive — Canadian Livability & Neighbourhood Anchored Scoring Engine
 *
 * Gracefully handles both Neighbourhood-level and Municipality-level
 * open datasets using anchored Canadian benchmarks,
 * missing-metric exclusion without distortion, and hard non-compensatory vetoes.
 */
(function (global) {
  function clamp(val, min = 0, max = 100) {
    return Math.max(min, Math.min(max, val));
  }

  function anchor(x, low, high, invert = false) {
    if (x == null || Number.isNaN(x)) return null;
    const ratio = (x - low) / (high - low);
    const norm = invert ? 1 - ratio : ratio;
    return clamp(norm * 100, 0, 100);
  }

  function weightedAvg(pairs) {
    let s = 0;
    let w = 0;
    for (const [val, weight] of pairs) {
      if (val != null && !Number.isNaN(val)) {
        s += val * weight;
        w += weight;
      }
    }
    return w > 0 ? Math.round(s / w) : 50;
  }

  const COMMUTE_ANCHORS = [
    { id: 'union', label: 'Union Station (Downtown)', short: 'Union Stn', lat: 43.6452, lng: -79.3806, railHub: true },
    { id: 'pearson', label: 'Pearson Airport (YYZ)', short: 'Pearson YYZ', lat: 43.6777, lng: -79.6248, railHub: true },
    { id: 'mississauga-cc', label: 'Mississauga City Centre', short: 'Mississauga CC', lat: 43.5931, lng: -79.6425, railHub: true },
    { id: 'markham-tech', label: 'Markham / Hwy 7 Tech', short: 'Markham Hwy 7', lat: 43.8476, lng: -79.3818, railHub: false },
    { id: 'vaughan-vmc', label: 'Vaughan Metro Centre (VMC)', short: 'Vaughan VMC', lat: 43.7942, lng: -79.5275, railHub: true },
    { id: 'north-york', label: 'North York Centre', short: 'North York', lat: 43.7679, lng: -79.4131, railHub: true },
    { id: 'oakville', label: 'Oakville / QEW & Trafalgar', short: 'Oakville', lat: 43.4556, lng: -79.6877, railHub: true },
    { id: 'oshawa', label: 'Oshawa / Durham Centre', short: 'Oshawa', lat: 43.8971, lng: -78.8658, railHub: true }
  ];

  function haversineKm(lat1, lon1, lat2, lon2) {
    const R = 6371;
    const dLat = ((lat2 - lat1) * Math.PI) / 180;
    const dLon = ((lon2 - lon1) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((lat1 * Math.PI) / 180) *
        Math.cos((lat2 * Math.PI) / 180) *
        Math.sin(dLon / 2) ** 2;
    return 2 * R * Math.asin(Math.sqrt(Math.min(1, a)));
  }

  function computeCommuteEstimate(n, commuteAnchor, options = {}) {
    const commuteMode = ['transit', 'drive', 'best'].includes(options.commuteMode)
      ? options.commuteMode
      : 'transit';
    const routingMatrix = options.routingMatrix || null;
    const isDefault = !commuteAnchor || commuteAnchor.id === 'union';
    const ref = (commuteAnchor && Number.isFinite(commuteAnchor.lat) && Number.isFinite(commuteAnchor.lng))
      ? commuteAnchor
      : COMMUTE_ANCHORS[0];
    const isGtaUnion = isDefault && Math.abs(ref.lat - 43.6452) < 0.05 && Math.abs(ref.lng - (-79.3806)) < 0.05;

    const entry = (
      routingMatrix &&
      routingMatrix.routes &&
      routingMatrix.routes[n.id] &&
      routingMatrix.routes[n.id][ref.id]
    ) || null;

    if (entry) {
      const transitMins = entry.t != null ? entry.t : null;
      const driveMins = entry.d != null ? entry.d : null;
      const driveFreeFlowMins = entry.df != null ? entry.df : null;
      const driveKm = entry.km != null ? entry.km : null;

      let effectiveMode = 'transit';
      let mins = transitMins;
      let method = 'gtfs_timetable';

      if (commuteMode === 'drive' || (commuteMode === 'transit' && transitMins == null && driveMins != null)) {
        effectiveMode = 'drive';
        mins = driveMins;
        method = 'osm_road_network';
      } else if (commuteMode === 'best') {
        if (transitMins != null && (driveMins == null || transitMins <= driveMins)) {
          effectiveMode = 'transit';
          mins = transitMins;
          method = 'gtfs_timetable';
        } else {
          effectiveMode = 'drive';
          mins = driveMins;
          method = 'osm_road_network';
        }
      }

      return {
        mins: mins != null ? mins : n.transit.doorToUnionMins,
        distKm: driveKm != null ? driveKm : Math.round(haversineKm(n.lat, n.lng, ref.lat, ref.lng) * 10) / 10,
        isGtfsUnion: isDefault,
        isEstimated: false,
        method,
        effectiveMode,
        transitMins,
        driveMins,
        driveFreeFlowMins,
        driveKm,
        transfers: entry.tx != null ? entry.tx : null,
        agencies: Array.isArray(entry.ag) ? entry.ag : [],
        anchorShort: ref.short || (isDefault ? 'Downtown' : ref.label),
        anchorLabel: ref.label || 'Downtown Core'
      };
    }

    if (isDefault) {
      return {
        mins: n.transit.doorToUnionMins,
        distKm: Math.round(haversineKm(n.lat, n.lng, ref.lat, ref.lng) * 10) / 10,
        isGtfsUnion: true,
        isEstimated: !isGtaUnion,
        method: isGtaUnion ? 'gtfs_scheduled' : 'station_estimate',
        effectiveMode: commuteMode === 'drive' ? 'drive' : 'transit',
        transitMins: n.transit.doorToUnionMins,
        driveMins: null,
        driveFreeFlowMins: null,
        driveKm: null,
        transfers: null,
        agencies: [],
        anchorShort: ref.short || 'Downtown',
        anchorLabel: ref.label || 'Downtown Core'
      };
    }
    const d = haversineKm(n.lat, n.lng, commuteAnchor.lat, commuteAnchor.lng);
    const roadKm = d * 1.24;
    // Rush-hour speed blends smoothly from 24 km/h (inner urban) to 44 km/h (regional 400-series)
    const blend = clamp((d - 6) / 18, 0, 1);
    const speedKmh = 24 + blend * 20;
    let mins = Math.round(5 + (roadKm / speedKmh) * 60);
    if (commuteAnchor.railHub && n.transit.stationDistKm <= 2.0 && d >= 8) {
      mins = Math.max(8, mins - Math.min(6, Math.round(mins * 0.1)));
    }
    return {
      mins,
      distKm: Math.round(d * 10) / 10,
      isGtfsUnion: false,
      isEstimated: true,
      method: 'straight_line_heuristic',
      effectiveMode: commuteMode === 'drive' ? 'drive' : 'transit',
      transitMins: null,
      driveMins: null,
      driveFreeFlowMins: null,
      driveKm: null,
      transfers: null,
      agencies: [],
      anchorShort: commuteAnchor.short || commuteAnchor.label,
      anchorLabel: commuteAnchor.label
    };
  }

  const RENT_BEDROOM_ANCHORS = {
    studio: [950, 2100],
    '1br': [1050, 2350],
    '2br': [1300, 2850],
    '3br': [1550, 3400]
  };

  const RENT_KEY_BY_BEDROOM = {
    studio: 'studio',
    '1br': 'br1',
    '2br': 'br2',
    '3br': 'br3'
  };

  function resolveActiveRent(n, rentBedrooms) {
    const c = n.census || {};
    const h = n.housing || null;
    const key = RENT_KEY_BY_BEDROOM[rentBedrooms] || 'br2';
    if (h && h.rents && h.rents[key] != null) {
      return h.rents[key];
    }
    if (h && h.rents && h.rents.br2 != null) {
      return h.rents.br2;
    }
    return c.cmhcRent2Br2025 != null ? c.cmhcRent2Br2025 : null;
  }

  function computeDimensionScores(n, options = {}) {
    const c = n.census;
    const cr = n.crime;
    const sc = n.schools;
    const gr = n.green;
    const tr = n.transit;
    const cv = n.civic;
    const cl = n.climate;
    const h = n.housing || null;

    const housingMode = options.housingMode || 'all';
    const rentBedrooms = Object.prototype.hasOwnProperty.call(RENT_BEDROOM_ANCHORS, options.rentBedrooms)
      ? options.rentBedrooms
      : '2br';
    const commute = computeCommuteEstimate(n, options.commuteAnchor, options);

    // 1. Housing, Taxes & Shelter Stress — v1.2: separated Tenure, Condo status,
    // Structural type, owner-estimated values, and CMHC zone bedroom rents.
    const taxScore = anchor(n.taxRate2026, 0.72, 1.58, true);
    const ownerStress = anchor(c.ownerStressPct, 14, 38, true);
    const renterStress = anchor(c.renterStressPct, 28, 56, true);
    const valScore = anchor(c.medianDwellingValue, 480000, 1950000, true);
    const ptiScore = anchor(c.priceToIncome, 4.5, 16.0, true);
    const condoPtiScore = anchor(
      c.medianApartmentValue && c.medianIncome ? c.medianApartmentValue / c.medianIncome : c.priceToIncome,
      3.5,
      11.5,
      true
    );
    const freeholdPtiScore = anchor(
      c.medianGroundOrientedValue && c.medianIncome ? c.medianGroundOrientedValue / c.medianIncome : c.priceToIncome,
      4.5,
      17.0,
      true
    );
    const activeRent = resolveActiveRent(n, rentBedrooms);
    const [rentLow, rentHigh] = RENT_BEDROOM_ANCHORS[rentBedrooms];
    const rentScore = anchor(activeRent, rentLow, rentHigh, true);
    const renterStockScore = anchor(c.renterPct ?? c.apartmentPct, 12, 75, false);
    const vacancyScore = h && h.vacancyPct != null ? anchor(h.vacancyPct, 0.5, 4.5, false) : null;
    const condoAvailRaw = (h && h.condoScope === 'neighbourhood' && c.condoPct != null)
      ? c.condoPct
      : (c.ownerApartmentPct ?? c.condoPct ?? c.apartmentPct);
    const condoAvailScore = anchor(condoAvailRaw, 4, 60, false);
    const condoValScore = anchor(c.medianApartmentValue ?? c.medianDwellingValue, 320000, 1150000, true);
    const freeholdAvailScore = anchor(c.ownerGroundOrientedPct ?? c.groundOrientedPct ?? c.freeholdPct, 10, 82, false);
    const freeholdValScore = anchor(c.medianGroundOrientedValue ?? c.medianDwellingValue, 550000, 2100000, true);

    let housing;
    if (housingMode === 'rent') {
      housing = weightedAvg([
        [renterStress, 0.35],
        [rentScore, 0.35],
        [renterStockScore, 0.20],
        [vacancyScore, 0.10]
      ]);
    } else if (housingMode === 'condo') {
      housing = weightedAvg([
        [condoAvailScore, 0.22],
        [taxScore, 0.22],
        [ownerStress, 0.18],
        [condoValScore, 0.18],
        [condoPtiScore, 0.20]
      ]);
    } else if (housingMode === 'freehold') {
      housing = weightedAvg([
        [freeholdAvailScore, 0.26],
        [taxScore, 0.22],
        [ownerStress, 0.16],
        [freeholdValScore, 0.16],
        [freeholdPtiScore, 0.20]
      ]);
    } else {
      housing = weightedAvg([
        [taxScore, 0.25],
        [ownerStress, 0.20],
        [renterStress, 0.20],
        [valScore, 0.15],
        [rentScore, 0.12],
        [ptiScore, 0.08]
      ]);
    }

    // 2. Rapid Transit & Commute Anchor (v1.3: Multi-agency GTFS + OSM road network)
    const distScore = anchor(tr.stationDistKm, 0.3, 12.0, true);
    const insideBonus = tr.stationsInsideCount > 0 ? Math.min(100, 62 + tr.stationsInsideCount * 12) : 25;
    const modeScore = anchor(c.transitModePct, 12, 52, false);
    const commScore = commute.effectiveMode === 'drive'
      ? anchor(commute.mins, 8, 65, true)
      : anchor(commute.mins, 10, commute.isGtfsUnion ? 88 : 80, true);
    const transit = commute.effectiveMode === 'drive'
      ? weightedAvg([
          [commScore, 0.70],
          [distScore, 0.15],
          [insideBonus, 0.15]
        ])
      : weightedAvg([
          [commScore, 0.50],
          [distScore, 0.18],
          [insideBonus, 0.17],
          [modeScore, 0.15]
        ]);

    // 3. Safety (Unified 2025 Crime Severity Index)
    const csiLog = Math.log10(Math.max(18, cr.csi2025));
    const safety = Math.round(anchor(csiLog, 1.38, 2.22, true));

    // 4. Schools (ON EQAO + VA, BC FSA/Grad, AB PAT/Diploma; strictly neutral 50 in QC/NS)
    const hs = n.highSchools || null;
    const elemEqao = anchor(sc.eqaoAvgPct, 50, 92, false);
    const elemVa = sc.valueAddPts != null ? anchor(sc.valueAddPts, -14, 14, false) : null;
    const isBcHs = hs && (hs.metricSystem === 'BC' || hs.metricSystem === 'BC_GRAD');
    const hsEqao = hs && hs.eqaoAvgPct != null
      ? (isBcHs ? anchor(hs.eqaoAvgPct, 36, 84, false) : anchor(hs.eqaoAvgPct, 52, 95, false))
      : null;
    const hsVa = hs && hs.valueAddPts != null ? anchor(hs.valueAddPts, -16, 16, false) : null;
    const hasFr = Boolean(sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool));
    const schools = (elemEqao == null && hsEqao == null)
      ? 50
      : weightedAvg([
          [elemEqao, 0.32],
          [elemVa, 0.20],
          [hsEqao, 0.24],
          [hsVa, 0.16],
          [hasFr ? 90 : 50, 0.08]
        ]);

    // 5. Public Parks, Ravines & Protected Lands (neutral 50 if municipal GIS park feed not yet ingested)
    const am = n.amenities || null;
    const parkPctScore = gr.publicParkPct != null ? anchor(gr.publicParkPct, 1.0, 32.0, false) : null;
    const parkHaScore = gr.publicParkPct != null ? anchor(Math.log10(Math.max(1, gr.publicParkHa + 1)), 0.4, 3.0, false) : null;
    const parkPmdScore = gr.publicParkPct != null && am && am.parks != null ? am.parks : null;
    const green = gr.publicParkPct == null
      ? 50
      : weightedAvg([
          [parkPctScore, 0.50],
          [parkHaScore, 0.35],
          [parkPmdScore, 0.15]
        ]);

    // 6. Winter Climate & Walkability (Pan-Canadian ECCC Normals + Census Walk/Bike + StatCan PMD)
    const janTempScore = anchor(cl.janMeanC, -11.5, 4.5, false);
    const coldDaysScore = anchor(cl.janDaysBelowMinus10, 0.5, 24.0, true);
    const wbScore = anchor(c.walkBikeModePct, 1.5, 34.0, false);
    const walkAccess = am && am.walkAccessScore != null ? am.walkAccessScore : null;
    const winterClimate = weightedAvg([
      [janTempScore, 0.35],
      [coldDaysScore, 0.20],
      [wbScore, 0.20],
      [walkAccess, 0.25]
    ]);

    // 7. Hospitals, Local Amenities & Civic Access (Hospitals + Library + StatCan PMD daily amenities)
    const hospScore = anchor(cv.hospitalDistKm, 0.8, 16.0, true);
    const libScore = anchor(cv.libraryDistKm, 0.3, 3.0, true);
    const dailyAmenityVals = am
      ? [am.grocery, am.pharmacy, am.healthcare, am.childcare].filter((v) => v != null && !Number.isNaN(v))
      : [];
    const dailyAmenitiesScore = dailyAmenityVals.length > 0
      ? dailyAmenityVals.reduce((a, b) => a + b, 0) / dailyAmenityVals.length
      : null;
    const bilingScore = anchor(c.bilingualPct, 3.0, 15.0, false);
    const civic = weightedAvg([
      [hospScore, 0.35],
      [libScore, 0.15],
      [dailyAmenitiesScore, 0.40],
      [bilingScore, 0.10]
    ]);

    const dataPrecision = {
      housing: (h && h.incomeScope) || ((n.censusScale === 'Municipality' || c.popIsCityWide) ? 'municipality' : 'neighbourhood'),
      housingConfidence: (h && h.confidence) || ((n.censusScale === 'Municipality' || c.popIsCityWide) ? 'low' : 'high'),
      rentZone: (h && h.rentZone) || null,
      rentPeriod: (h && h.rentPeriod) || 'Oct 2025',
      activeRent,
      activeRentBedroom: rentBedrooms,
      commute: commute.method,
      commuteMode: commute.effectiveMode,
      commuteMethod: commute.method,
      parks: gr.publicParkPct != null ? 'polygon_gis' : 'pending',
      amenities: am ? (am.scope || 'statcan_pmd_db') : 'none'
    };

    const affordability = (
      global.CanliveAffordability &&
      typeof global.CanliveAffordability.computeHouseholdCost === 'function'
    )
      ? global.CanliveAffordability.computeHouseholdCost(n, commute, options)
      : null;

    return {
      dimScores: { housing, transit, safety, schools, green, winterClimate, civic },
      commute,
      dataPrecision,
      affordability
    };
  }

  function evaluateVetoes(n, vetoes, commute, affordability, budget) {
    const reasons = [];
    if (!vetoes) return reasons;
    const c = n.census;
    const cr = n.crime;
    const sc = n.schools;
    const hs = n.highSchools || null;
    const gr = n.green;
    const tr = n.transit;
    const cv = n.civic;
    const cl = n.climate;
    const effMins = commute ? commute.mins : tr.doorToUnionMins;
    const anchorShort = commute ? commute.anchorShort : 'Downtown';

    if (typeof vetoes.maxTaxRate === 'number' && n.taxRate2026 != null && n.taxRate2026 > vetoes.maxTaxRate) {
      reasons.push(`2026 tax rate ${n.taxRate2026.toFixed(3)}% exceeds ${vetoes.maxTaxRate.toFixed(2)}%`);
    }
    if (typeof vetoes.maxUnionMins === 'number' && effMins != null && effMins > vetoes.maxUnionMins) {
      reasons.push(`${effMins} min to ${anchorShort} exceeds ${vetoes.maxUnionMins} min cap`);
    }
    if (typeof vetoes.maxCsi2025 === 'number' && cr.csi2025 != null && cr.csi2025 > vetoes.maxCsi2025) {
      reasons.push(`2025 CSI ${cr.csi2025} exceeds ${vetoes.maxCsi2025} ceiling`);
    }
    if (typeof vetoes.minEqaoPct === 'number' && (sc.eqaoAvgPct == null || sc.eqaoAvgPct < vetoes.minEqaoPct)) {
      const eLbl = sc.metricLabel || 'Elementary EQAO';
      reasons.push(`${eLbl} ${sc.eqaoAvgPct != null ? sc.eqaoAvgPct + '%' : 'N/A'} below ${vetoes.minEqaoPct}%`);
    }
    if (typeof vetoes.minHsEqaoPct === 'number') {
      const hsAvg = hs ? hs.eqaoAvgPct : null;
      if (hsAvg == null || hsAvg < vetoes.minHsEqaoPct) {
        const hLbl = (hs && hs.metricLabel) || 'High School EQAO';
        reasons.push(`${hLbl} ${hsAvg != null ? hsAvg + '%' : 'N/A'} below ${vetoes.minHsEqaoPct}%`);
      }
    }
    const groundPct = c.groundOrientedPct ?? c.freeholdPct;
    if (typeof vetoes.minFreeholdPct === 'number' && groundPct != null && groundPct < vetoes.minFreeholdPct) {
      reasons.push(`Ground-oriented stock (detached/semi/row) ${groundPct}% below ${vetoes.minFreeholdPct}%`);
    }
    if (typeof vetoes.minParkPct === 'number' && gr.publicParkPct != null && gr.publicParkPct < vetoes.minParkPct) {
      reasons.push(`Public parkland ${gr.publicParkPct}% below ${vetoes.minParkPct}%`);
    }
    if (typeof vetoes.maxHospitalKm === 'number' && cv.hospitalDistKm != null && cv.hospitalDistKm > vetoes.maxHospitalKm) {
      reasons.push(`Nearest hospital ${cv.hospitalDistKm} km exceeds ${vetoes.maxHospitalKm} km`);
    }
    if (vetoes.requireStationInside && tr.stationsInsideCount != null && tr.stationsInsideCount < 1) {
      reasons.push('No rapid transit station inside area');
    }
    if (vetoes.noFlightPath && cl.flightPathFlag) {
      reasons.push(`Airport proximity zone: ${cl.flightPath}`);
    }
    if (vetoes.requireFrenchSchool && !sc.hasFrenchSchool && !(hs && hs.hasFrenchHighSchool)) {
      reasons.push('No local French-language school');
    }
    if (
      budget &&
      budget.enforceCap &&
      typeof budget.maxMonthlyCost === 'number' &&
      budget.maxMonthlyCost > 0 &&
      affordability &&
      affordability.totalMonthly > budget.maxMonthlyCost
    ) {
      reasons.push(`Est. monthly cost $${affordability.totalMonthly.toLocaleString()}/mo exceeds $${budget.maxMonthlyCost.toLocaleString()}/mo budget`);
    }
    return reasons;
  }

  function scoreAll(neighbourhoods, weights, vetoes, options = {}) {
    const dimIds = Object.keys(weights);
    const items = neighbourhoods.map((n) => {
      const { dimScores, commute, dataPrecision, affordability } = computeDimensionScores(n, options);
      let weightedSum = 0;
      let totalWeight = 0;
      for (const id of dimIds) {
        const w = Number(weights[id]) || 0;
        if (w > 0) {
          weightedSum += dimScores[id] * w;
          totalWeight += w;
        }
      }
      const fitScore = totalWeight > 0 ? Math.round(weightedSum / totalWeight) : 50;
      const vetoReasons = evaluateVetoes(n, vetoes, commute, affordability, options.budget);
      return {
        ...n,
        dimScores,
        commute,
        dataPrecision,
        affordability,
        fitScore,
        vetoReasons,
        isVetoed: vetoReasons.length > 0
      };
    });

    const count = items.length;
    const fitValues = items.map((i) => i.fitScore);
    const dimArrays = {};
    for (const id of dimIds) dimArrays[id] = items.map((i) => i.dimScores[id]);

    function pctRank(val, arr) {
      if (count <= 1) return 100;
      let below = 0;
      let equal = 0;
      for (let i = 0; i < arr.length; i++) {
        if (arr[i] < val) below++;
        else if (arr[i] === val) equal++;
      }
      return Math.round(((below + 0.5 * (equal - 1)) / (count - 1)) * 100);
    }

    for (const item of items) {
      item.gtaPercentile = pctRank(item.fitScore, fitValues);
      item.dimPercentiles = {};
      for (const id of dimIds) {
        item.dimPercentiles[id] = pctRank(item.dimScores[id], dimArrays[id]);
      }
    }

    items.sort((a, b) => {
      if (a.isVetoed !== b.isVetoed) return a.isVetoed ? 1 : -1;
      if (b.fitScore !== a.fitScore) return b.fitScore - a.fitScore;
      return a.name.localeCompare(b.name);
    });

    return items;
  }

  function scoreColor(score) {
    if (score >= 66) return '#0F5C6E';
    if (score >= 59) return '#247896';
    if (score >= 52) return '#6C7C8C';
    if (score >= 45) return '#D4842A';
    return '#C84B31';
  }

  function scoreBandLabel(score) {
    if (score >= 66) return 'Standout fit';
    if (score >= 59) return 'Strong fit';
    if (score >= 52) return 'Solid / balanced';
    if (score >= 45) return 'Mixed trade-offs';
    return 'Below benchmark';
  }

  global.CanliveScoring = {
    COMMUTE_ANCHORS,
    RENT_BEDROOM_ANCHORS,
    computeCommuteEstimate,
    computeDimensionScores,
    evaluateVetoes,
    scoreAll,
    scoreColor,
    scoreBandLabel
  };
})(window);
