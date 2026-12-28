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
      let status = 'routed';

      if (commuteMode === 'drive') {
        effectiveMode = 'drive';
        mins = driveMins;
        method = 'osm_road_network';
        status = driveMins != null ? 'routed' : 'unavailable';
      } else if (commuteMode === 'best') {
        if (transitMins != null && (driveMins == null || transitMins <= driveMins)) {
          effectiveMode = 'transit';
          mins = transitMins;
          method = 'gtfs_timetable';
          status = 'routed';
        } else {
          effectiveMode = 'drive';
          mins = driveMins;
          method = 'osm_road_network';
          status = driveMins != null ? 'routed' : 'unavailable';
        }
      } else {
        // Strict Transit mode: NEVER silently substitute driving when GTFS has no AM-peak route
        effectiveMode = 'transit';
        method = 'gtfs_timetable';
        if (transitMins != null) {
          mins = transitMins;
          status = 'routed';
        } else {
          mins = null;
          status = 'no_transit_route';
        }
      }

      const driveRange = (driveFreeFlowMins != null && driveMins != null)
        ? [
            Math.max(driveFreeFlowMins, Math.round(driveFreeFlowMins * 1.08)),
            Math.max(driveMins + 2, Math.round(driveFreeFlowMins * ((driveKm || 0) >= 15 ? 1.38 : 1.32)))
          ]
        : null;

      return {
        mins,
        distKm: driveKm != null ? driveKm : Math.round(haversineKm(n.lat, n.lng, ref.lat, ref.lng) * 10) / 10,
        isGtfsUnion: isDefault,
        isEstimated: false,
        isHeuristic: false,
        status,
        method,
        effectiveMode,
        transitMins,
        driveMins,
        driveFreeFlowMins,
        driveRange,
        driveKm,
        transfers: entry.tx != null ? entry.tx : null,
        agencies: Array.isArray(entry.ag) ? entry.ag : [],
        goCashFare: entry.gf != null ? entry.gf : null,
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
        isHeuristic: false,
        status: n.transit.doorToUnionMins != null ? 'routed' : 'unavailable',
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
    // Straight-line blended road-speed approximation for uncached custom workplace anchors (non-timetable)
    const blend = clamp((d - 6) / 18, 0, 1);
    const speedKmh = 24 + blend * 20;
    const mins = Math.round(5 + (roadKm / speedKmh) * 60);
    return {
      mins,
      distKm: Math.round(d * 10) / 10,
      isGtfsUnion: false,
      isEstimated: true,
      isHeuristic: true,
      status: 'heuristic',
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

  const VALID_RENT_BASES = new Set(['vacant', 'occupied', 'condo']);

  function resolveActiveRentInfo(n, rentBedrooms, rentBasis = 'vacant') {
    const c = (n && n.census) || {};
    const h = (n && n.housing) || null;
    const bed = Object.prototype.hasOwnProperty.call(RENT_KEY_BY_BEDROOM, rentBedrooms) ? rentBedrooms : '2br';
    const basis = VALID_RENT_BASES.has(rentBasis) ? rentBasis : 'vacant';
    const key = RENT_KEY_BY_BEDROOM[bed];
    if (h) {
      if (basis === 'condo') {
        if (h.condoRents && h.condoRents[key] != null) {
          return {
            rent: h.condoRents[key],
            status: h.condoRentScope === 'subarea' ? 'observed' : 'cma_fallback',
            bedroom: bed,
            basis: 'condo'
          };
        }
        return { rent: null, status: 'unavailable', bedroom: bed, basis: 'condo' };
      }
      if (basis === 'vacant' && h.vacantRents) {
        if (h.vacantRents[key] != null) {
          return {
            rent: h.vacantRents[key],
            status: (h.vacantRentStatus && h.vacantRentStatus[key]) || 'observed',
            bedroom: bed,
            basis: 'vacant'
          };
        }
        return { rent: null, status: 'unavailable', bedroom: bed, basis: 'vacant' };
      }
      if (h.rents) {
        if (h.rents[key] != null) {
          return {
            rent: h.rents[key],
            status: (h.rentStatus && h.rentStatus[key]) || 'observed',
            bedroom: bed,
            basis: 'occupied'
          };
        }
        // Strict per-bedroom semantics: NEVER silently substitute br2 for suppressed studio/br3
        return { rent: null, status: 'unavailable', bedroom: bed, basis: 'occupied' };
      }
    }
    // Legacy synthetic/unit-test objects without n.housing (2BR only)
    if (bed === '2br' && c.cmhcRent2Br2025 != null) {
      return { rent: c.cmhcRent2Br2025, status: 'observed', bedroom: bed, basis: 'occupied' };
    }
    return { rent: null, status: 'unavailable', bedroom: bed, basis };
  }

  function resolveActiveRent(n, rentBedrooms, rentBasis = 'vacant') {
    return resolveActiveRentInfo(n, rentBedrooms, rentBasis).rent;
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
    const rentBasis = VALID_RENT_BASES.has(options.rentBasis) ? options.rentBasis : 'vacant';
    const commute = computeCommuteEstimate(n, options.commuteAnchor, options);
    const hasDistinctAnchor2 = Boolean(
      options.budget &&
      options.budget.commuters === 2 &&
      options.commuteAnchor2 &&
      options.commuteAnchor2.id &&
      options.commuteAnchor2.id !== (options.commuteAnchor && options.commuteAnchor.id)
    );
    const commute2 = hasDistinctAnchor2
      ? computeCommuteEstimate(n, options.commuteAnchor2, options)
      : null;

    // 1. Housing, Taxes & Shelter Stress: separated Tenure, Condo status,
    // Structural type, owner-estimated values, and official CMHC zone bedroom rents.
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
    const activeRentInfo = resolveActiveRentInfo(n, rentBedrooms, rentBasis);
    const activeRent = activeRentInfo.rent;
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

    // 2. Rapid Transit & Commute Anchor (multi-agency GTFS + OSM road network)
    const distScore = anchor(tr.stationDistKm, 0.3, 12.0, true);
    const insideBonus = tr.stationsInsideCount > 0 ? Math.min(100, 62 + tr.stationsInsideCount * 12) : 25;
    const modeScore = anchor(c.transitModePct, 12, 52, false);
    const commScore1 = commute.status === 'no_transit_route'
      ? 0
      : (commute.effectiveMode === 'drive'
          ? anchor(commute.mins, 8, 65, true)
          : anchor(commute.mins, 10, commute.isGtfsUnion ? 88 : 80, true));
    const commScore2 = commute2
      ? (commute2.status === 'no_transit_route'
          ? 0
          : (commute2.effectiveMode === 'drive'
              ? anchor(commute2.mins, 8, 65, true)
              : anchor(commute2.mins, 10, commute2.isGtfsUnion ? 88 : 80, true)))
      : null;
    const commScore = (commScore1 != null && commScore2 != null)
      ? Math.round((commScore1 + commScore2) / 2)
      : commScore1;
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
      activeRentStatus: activeRentInfo.status,
      activeRentBedroom: rentBedrooms,
      activeRentBasis: activeRentInfo.basis,
      rentGeoMethod: (h && h.rentGeoMethod) || null,
      commute: commute.method,
      commuteMode: commute.effectiveMode,
      commuteMethod: commute.method,
      commuteStatus: commute.status,
      parks: gr.publicParkPct != null ? 'polygon_gis' : 'pending',
      amenities: am ? (am.scope || 'statcan_pmd_db') : 'none'
    };

    const affordability = (
      global.CanliveAffordability &&
      typeof global.CanliveAffordability.computeHouseholdCost === 'function'
    )
      ? global.CanliveAffordability.computeHouseholdCost(n, commute, { ...options, commute2 })
      : null;

    return {
      dimScores: { housing, transit, safety, schools, green, winterClimate, civic },
      commute,
      commute2,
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
    if (typeof vetoes.maxUnionMins === 'number') {
      if (commute && commute.status === 'no_transit_route') {
        reasons.push(`No AM-peak GTFS route to ${anchorShort} (exceeds ${vetoes.maxUnionMins} min cap)`);
      } else if (effMins != null && effMins > vetoes.maxUnionMins) {
        reasons.push(`${effMins} min to ${anchorShort} exceeds ${vetoes.maxUnionMins} min cap`);
      }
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
      affordability
    ) {
      if (affordability.totalMonthly != null && affordability.totalMonthly > budget.maxMonthlyCost) {
        reasons.push(`Est. monthly cost $${affordability.totalMonthly.toLocaleString()}/mo exceeds $${budget.maxMonthlyCost.toLocaleString()}/mo budget`);
      } else if (affordability.totalMonthly == null) {
        reasons.push(`Cannot verify $${budget.maxMonthlyCost.toLocaleString()}/mo cap (${affordability.unavailableReason || 'insufficient data'})`);
      }
    }
    return reasons;
  }

  function scoreAll(neighbourhoods, weights, vetoes, options = {}) {
    const dimIds = Object.keys(weights);
    const items = neighbourhoods.map((n) => {
      const { dimScores, commute, commute2, dataPrecision, affordability } = computeDimensionScores(n, options);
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
        commute2,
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

  const VALID_MAP_LAYERS = ['fit', 'monthly_cost', 'leftover', 'price', 'commute', 'evidence', 'guardrails'];

  const MAP_LAYER_LEGENDS = {
    fit: {
      title: 'Match Score',
      labels: ['<45', '55', '66+'],
      colors: ['#C84B31', '#D4842A', '#6C7C8C', '#247896', '#0F5C6E'],
      showVeto: true
    },
    monthly_cost: {
      title: 'Est. Monthly Cost',
      labels: ['$6k+', '$4.5k', '≤$2.2k'],
      colors: ['#C84B31', '#D4842A', '#6C7C8C', '#247896', '#0F5C6E'],
      note: 'Gray = insufficient data'
    },
    leftover: {
      title: 'Monthly Leftover',
      labels: ['<$0', '$800', '$3.5k+'],
      colors: ['#C84B31', '#D4842A', '#6C7C8C', '#247896', '#0F5C6E'],
      note: 'Gray = insufficient data'
    },
    price: {
      title: 'Purchase Benchmark',
      labels: ['$1.3M+', '$750k', '≤$400k'],
      colors: ['#C84B31', '#D4842A', '#6C7C8C', '#247896', '#0F5C6E'],
      note: 'Adapts to Housing mode'
    },
    commute: {
      title: 'Morning Commute',
      labels: ['75m+', '45m', '≤25m'],
      colors: ['#C84B31', '#D4842A', '#6C7C8C', '#247896', '#0F5C6E'],
      note: 'Gray = no transit route'
    },
    evidence: {
      title: 'Housing Evidence',
      labels: ['Low', 'Medium', 'High'],
      colors: ['#C84B31', '#D4842A', '#0F5C6E'],
      note: 'High = local price + zone rent'
    },
    guardrails: {
      title: 'Meets Must-Haves',
      labels: ['Excluded', '', 'Matches'],
      colors: ['#C84B31', '#0F5C6E'],
      note: 'All active must-haves'
    }
  };

  function mapLayerColor(n, layerId = 'fit', housingMode = 'all') {
    if (!n) return '#CBD5E1';
    if (layerId === 'monthly_cost') {
      const m = n.affordability && n.affordability.totalMonthly;
      if (m == null) return '#94A3B8';
      if (m <= 2200) return '#0F5C6E';
      if (m <= 3200) return '#247896';
      if (m <= 4500) return '#6C7C8C';
      if (m <= 6000) return '#D4842A';
      return '#C84B31';
    }
    if (layerId === 'leftover') {
      const lv = n.affordability && n.affordability.leftoverMonthly;
      if (lv == null) return '#94A3B8';
      if (lv >= 3500) return '#0F5C6E';
      if (lv >= 2000) return '#247896';
      if (lv >= 800) return '#6C7C8C';
      if (lv >= 0) return '#D4842A';
      return '#C84B31';
    }
    if (layerId === 'price') {
      const c = n.census || {};
      const p = housingMode === 'condo'
        ? (c.medianApartmentValue ?? c.medianDwellingValue)
        : housingMode === 'freehold'
        ? (c.medianGroundOrientedValue ?? c.medianDwellingValue)
        : c.medianDwellingValue;
      if (p == null || !Number.isFinite(p)) return '#94A3B8';
      if (p <= 400000) return '#0F5C6E';
      if (p <= 600000) return '#247896';
      if (p <= 900000) return '#6C7C8C';
      if (p <= 1300000) return '#D4842A';
      return '#C84B31';
    }
    if (layerId === 'commute') {
      const cm = n.commute;
      if (cm && cm.status === 'no_transit_route') return '#94A3B8';
      const mins = cm ? cm.mins : (n.transit && n.transit.doorToUnionMins);
      if (mins == null || !Number.isFinite(mins)) return '#94A3B8';
      if (mins <= 25) return '#0F5C6E';
      if (mins <= 40) return '#247896';
      if (mins <= 55) return '#6C7C8C';
      if (mins <= 75) return '#D4842A';
      return '#C84B31';
    }
    if (layerId === 'evidence') {
      const conf = (n.housing && n.housing.confidence) || (n.dataPrecision && n.dataPrecision.housingConfidence) || 'low';
      if (conf === 'high') return '#0F5C6E';
      if (conf === 'medium') return '#D4842A';
      return '#C84B31';
    }
    if (layerId === 'guardrails') {
      return n.isVetoed ? '#C84B31' : '#0F5C6E';
    }
    return n.isVetoed ? '#B8422B' : scoreColor(n.fitScore);
  }

  function explainRankDrivers(n, dimensions, weights) {
    if (!n || !n.dimScores) return { strengths: [], tradeoffs: [] };
    const dims = Array.isArray(dimensions) ? dimensions : [];
    const active = dims
      .map((d) => ({
        id: d.id,
        label: d.label,
        score: n.dimScores[d.id],
        weight: weights ? (Number(weights[d.id]) || 0) : 3
      }))
      .filter((x) => x.weight > 0 && typeof x.score === 'number' && !Number.isNaN(x.score));
    if (active.length === 0) return { strengths: [], tradeoffs: [] };
    const desc = active.slice().sort((a, b) => (b.score - a.score) || (b.weight - a.weight));
    const asc = active.slice().sort((a, b) => (a.score - b.score) || (b.weight - a.weight));
    const strengths = desc.slice(0, 2);
    const used = new Set(strengths.map((x) => x.id));
    const tradeoffs = asc.filter((x) => !used.has(x.id)).slice(0, 2);
    return { strengths, tradeoffs };
  }

  global.CanliveScoring = {
    COMMUTE_ANCHORS,
    RENT_BEDROOM_ANCHORS,
    VALID_MAP_LAYERS,
    MAP_LAYER_LEGENDS,
    resolveActiveRentInfo,
    resolveActiveRent,
    computeCommuteEstimate,
    computeDimensionScores,
    evaluateVetoes,
    scoreAll,
    explainRankDrivers,
    scoreColor,
    mapLayerColor,
    scoreBandLabel
  };
})(window);
