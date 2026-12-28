'use strict';

/**
 * canlive — Pure HTML renderers for area lists, dossiers, and comparison tables.
 *
 * Keeps DOM templating separate from state management and MapLibre orchestration.
 * Labels housing structure vs. legal tenure, rent vintages, commute estimation
 * methods, and airport proximity screening proxies explicitly.
 */
(function (global) {
  function escapeHtml(str) {
    return String(str == null ? '' : str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function i18nHelper(ctx) {
    const I = global.CanliveI18n;
    const lang = I ? I.normLang(ctx && ctx.lang) : 'en';
    const isFr = lang === 'fr';
    const EN_FALLBACK = {
      noMatchCopy: 'No areas match your current search or filters. Try relaxing a deal-breaker or resetting region filters.',
      toPrefix: 'To ',
      noTransit: 'No transit',
      dataNA: 'Data N/A',
      tax2026: '2026 Tax',
      csi2025: '2025 CSI',
      vetoedTag: 'Excluded',
      inCompare: 'In Compare',
      addCompare: '+ Compare',
      addedToCompare: '✓ Added to Compare',
      compareThisArea: '+ Compare this area',
      setAsWorkplace: 'Set as workplace',
      zoomMapHere: 'Zoom map here',
      anchoredFitRange: 'Match Score (0–100)',
      percentileLabel: 'Percentile',
      vetoBannerTitle: 'Excluded by your active must-haves:',
      kpiTax: '2026 Property Tax',
      kpiIncome: '2021 Median Income',
      kpiCrime: '2025 Crime (CSI)',
      kpiAqhi: 'Live ECCC Air Quality',
      kpiLocalHs: 'Local High Schools',
      liveFeed: 'Live feed',
      residentialRate: 'residential rate',
      rentHere: 'Rent here',
      ownHere: 'Own here',
      grossShare: 'Gross share',
      affordDisclaimer: 'Planning estimate using 2026 federal/provincial tax brackets, Canadian semi-annual compounding, CMHC Oct 2026 rents, and published transit/driving baselines. Not mortgage or tax advice.',
      ignoredTag: 'Ignored',
      localNearbyHsTitle: 'Local & Nearby High Schools',
      airportProxyTitle: 'Airport Proximity (Radius Proxy)',
      airportProxyDisclaimer: 'Distance-radius screening proxy — not official NAV CANADA runway tracks or NEF noise contours.',
      ecccWinterTitle: 'ECCC Winter Normals',
      acuteHospitalTitle: 'Acute Hospital Access',
      metricHeader: 'Official Open-Data Metric',
      removeBtn: 'Remove',
      crossMetroTitle: 'Cross-Metro Comparison',
      compareEmpty: 'Select 2 or 3 areas to compare side by side.',
      cmpFitScore: 'Match Score',
      cmpMonthlyCost: 'Est. Monthly Cost (Housing + Commute)',
      cmpScalePop: 'Geographic Scale & Pop.',
      cmpTaxRate: '2026 Property Tax Rate',
      cmpIncomeStress: '2021 Median Income & Stress',
      cmpValuePi: 'Owner-Estimated / Assessed Value & P/I',
      cmpTenureConf: 'Tenure, Condo & Housing Confidence',
      cmpStructural: 'Ground-Oriented / Multi-Unit Apt (Structural)',
      cmpCommuteCross: 'Morning Commute (to Metro Anchor)',
      cmpCrime: '2025 Crime Severity (CSI)',
      cmpElemExam: 'Elementary School Exam',
      cmpHsExam: 'High School Exam',
      cmpParks: 'Public Parks & Reserves',
      cmpAmenities: 'Walkable Amenities (StatCan PMD)',
      cmpWinterHosp: 'Winter Jan Mean & Hospital',
      schoolsNA: 'Schools N/A',
      hsInside: 'HS inside',
      kmToHs: 'km to HS',
      inArea: 'In area',
      studentsLabel: 'students',
      directoryOnlyNote: 'Official directory pin (no open exam CSV)',
      noTransitRoute: 'No transit route',
      pendingGisNeutral: 'Pending GIS (neutral)',
      suppressedNA: 'Suppressed / N/A',
      unavailable: 'Unavailable',
      rentShort: 'Rent',
      ownShort: 'Own',
      leftShort: 'left',
      ownerWord: 'owner',
      renterWord: 'renter',
      driveWord: 'Drive',
      groceryWord: 'Grocery',
      pharmacyWord: 'Pharmacy',
      hospitalWord: 'Hospital',
      officeDays: 'Office days/wk',
      secondWorkplace: '2nd Workplace',
      sameWorkplace: 'Same workplace',
      compareBasisLabel: 'Comparison basis:',
      basisDowntown: 'Downtown equiv.',
      basisRemote: 'Remote ($0)',
      basisCustom: 'Active custom',
      explainTitle: 'Why this score & sensitivity',
      topStrengths: 'Top strengths',
      topTradeoffs: 'Main trade-offs',
      rateStressLabel: '+1.0% rate stress',
      rentVsBuyLabel: 'Rent vs. Buy spread',
      priceToRentLabel: 'Price / annual rent',
      buyingCostsMore: 'Buying costs more',
      buyingSaves: 'Buying saves',
      driveRangeWord: 'range',
      commuter2Label: 'Commuter 2',
      statusComfortable: 'Comfortable',
      statusStretched: 'Stretched',
      statusOverBudget: 'Over Budget',
      statusInsufficient: 'Insufficient data',
      legendVeto: 'Excluded by must-haves',
      monthlyCostTitle: 'Household Monthly Cost',
      breakdownTitle: '7-Dimension Open-Data Breakdown',
      contextTitle: 'Unscored Context & Screening Proxies',
      buyingCondo: 'Buying Condo',
      buyingBenchmark: 'Buying Benchmark',
      estNetTakeHome: 'Est. Net Take-Home',
      ofWord: 'of',
      dtabOverview: 'Overview',
      dtabScores: 'Scores (7)',
      dtabLocal: 'Schools & Local',
      adjustBudgetCta: 'Adjust my budget →',
      kpiMonthlyCost: 'Est. Monthly Cost',
      kpiSchools: 'Schools',
      passesTag: 'Matches',
      tipCsi: 'Crime Severity Index (Statistics Canada; Canada avg = 75.0, lower is safer)',
      tipOsfi: 'Office of the Superintendent of Financial Institutions B-20 stress test (GDS ≤ 39%)',
      tipEqao: 'Education Quality and Accountability Office provincial assessments (Ontario)',
      tipPmd: 'Statistics Canada Proximity Measures Database (walkable daily amenities)',
      tipAqhi: 'Environment and Climate Change Canada live Air Quality Health Index',
      safetyLabel: 'Safety',
      dtabSummary: 'Summary',
      dtabFullData: 'Full Data & Schools',
      closeDetails: 'Close details'
    };
    const L = (k) => (I ? I.t(k, lang) : (EN_FALLBACK[k] || k));
    const S_LBL = (scope) => (I && typeof I.localizeScope === 'function' ? I.localizeScope(scope, lang) : String(scope || '').replace(/_/g, ' '));
    return { I, lang, isFr, L, S_LBL };
  }

  function buildDimensionFacts(dimId, n, ctx) {
    const { isFr, S_LBL } = i18nHelper(ctx);
    const c = n.census;
    const cr = n.crime;
    const sc = n.schools;
    const gr = n.green;
    const tr = n.transit;
    const cv = n.civic;
    const cl = n.climate;
    const housingMode = (ctx && ctx.housingMode) || 'all';
    const sm = (ctx && ctx.schoolMetrics) || { province: 'ON', elemLabel: 'Elementary EQAO (Gr. 3/6)', hsLabel: 'High School EQAO (Gr. 9 Math & OSSLT)' };
    const aq = ctx && typeof ctx.nearestAqhi === 'function' ? ctx.nearestAqhi(n.lat, n.lng) : null;

    switch (dimId) {
      case 'housing': {
        const h = n.housing || null;
        const bed = (ctx && ctx.rentBedrooms) || (n.dataPrecision && n.dataPrecision.activeRentBedroom) || '2br';
        const rentBasis = (ctx && ctx.rentBasis) || (n.dataPrecision && n.dataPrecision.activeRentBasis) || 'vacant';
        const bedLabels = isFr
          ? { studio: 'Studio', '1br': '1 ch.', '2br': '2 ch.', '3br': '3 ch.+' }
          : { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' };
        const bedKeys = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' };
        const modeNotes = isFr
          ? {
              all: 'Équilibré (taxe 25 %, effort prop. 20 %, effort loc. 20 %, valeur 15 %, loyer SCHL 12 %, prix/revenu 8 %)',
              rent: `Locatif (effort loc. 35 %, loyer SCHL ${bedLabels[bed] || '2 ch.'} 35 %, part loc. 20 %, inoccupation 10 %)`,
              condo: 'Condo (part condo/app. prop. 22 %, taxe 22 %, prix/revenu condo 20 %, effort prop. 18 %, valeur app. 18 %)',
              freehold: 'Unifamilial (part prop. maison 26 %, taxe 22 %, prix/revenu maison 20 %, effort prop. 16 %, valeur maison 16 %)'
            }
          : {
              all: 'Balanced (tax 25%, owner stress 20%, renter stress 20%, value 15%, CMHC rent 12%, price/income 8%)',
              rent: `Renting (renter stress 35%, CMHC ${bedLabels[bed] || '2BR'} rent 35%, renter share 20%, vacancy 10%)`,
              condo: 'Condo (condo/owner-apt share 22%, tax 22%, condo price/income 20%, owner stress 18%, apt value 18%)',
              freehold: 'Freehold (owner ground-oriented share 26%, tax 22%, house price/income 20%, owner stress 16%, house value 16%)'
            };
        const refVal = c.medianDwellingValue || 750000;
        const refValLbl = c.medianDwellingValue
          ? (isFr ? `réf. ${Math.round(refVal / 1000).toLocaleString()} k$` : `$${Math.round(refVal / 1000).toLocaleString()}k benchmark`)
          : (isFr ? 'éval. 750 k$' : '$750k assessed');
        const lines = isFr
          ? [
              `Mode : <strong>${modeNotes[housingMode] || modeNotes.all}</strong>`,
              `Taux foncier résidentiel 2026 : <strong>${n.taxRate2026.toFixed(3)} %</strong> (~${Math.round((n.taxRate2026 / 100) * refVal).toLocaleString()} $/an sur ${refValLbl})`
            ]
          : [
              `Mode: <strong>${modeNotes[housingMode] || modeNotes.all}</strong>`,
              `2026 residential tax rate: <strong>${n.taxRate2026.toFixed(3)}%</strong> (~$${Math.round((n.taxRate2026 / 100) * refVal).toLocaleString()}/yr on ${refValLbl})`
            ];
        const incScope = h && h.incomeScope === 'census_tract'
          ? (isFr ? `moy. SR 2021, ${h.ctCount} secteur${h.ctCount === 1 ? '' : 's'}` : `2021 CT avg, ${h.ctCount} tract${h.ctCount === 1 ? '' : 's'}`)
          : (h && h.incomeScope === 'neighbourhood' ? (isFr ? 'quartier' : 'neighbourhood') : escapeHtml(n.municipality));
        const atTxt = c.afterTaxIncome
          ? (isFr ? ` · Après impôt : <strong>${c.afterTaxIncome.toLocaleString()} $</strong>` : ` · After-tax: <strong>$${c.afterTaxIncome.toLocaleString()}</strong>`)
          : '';
        lines.push(isFr
          ? `Revenu médian du ménage (${incScope}) : <strong>${c.medianIncome ? c.medianIncome.toLocaleString() + ' $' : 'N/D'}</strong>${atTxt}`
          : `Median household income (${incScope}): <strong>${c.medianIncome ? '$' + c.medianIncome.toLocaleString() : 'N/A'}</strong>${atTxt}`);
        lines.push(isFr
          ? `Effort logement (≥30 %) : <strong>${c.renterStressPct ?? '—'} %</strong> locataires, <strong>${c.ownerStressPct ?? '—'} %</strong> propriétaires`
          : `Shelter stress (≥30%): <strong>${c.renterStressPct ?? '—'}%</strong> renters, <strong>${c.ownerStressPct ?? '—'}%</strong> owners`);

        if (h && (h.vacantRents || h.rents)) {
          const Scoring = global.CanliveScoring;
          const bKey = bedKeys[bed] || 'br2';
          const info = Scoring && typeof Scoring.resolveActiveRentInfo === 'function'
            ? Scoring.resolveActiveRentInfo(n, bed, rentBasis)
            : { rent: h.rents ? h.rents[bKey] : null, status: (h.rentStatus && h.rentStatus[bKey]) || 'observed', basis: 'occupied' };
          const actRent = info.rent;
          const actSt = info.status;
          const basisTag = info.basis === 'vacant'
            ? (isFr ? 'nouveau bail / vacant' : 'new-lease asking')
            : info.basis === 'condo'
            ? (isFr ? 'parc condo' : 'condo stock')
            : (isFr ? 'locataires existants' : 'occupied avg');
          const qSrc = info.basis === 'vacant' ? h.vacantRentQuality : h.rentQuality;
          const actQ = qSrc && qSrc[bKey] ? (isFr ? ` (qualité ${qSrc[bKey]})` : ` (quality ${qSrc[bKey]})`) : '';
          const fbTag = actSt === 'subarea_fallback'
            ? (isFr ? ' <em>(repli secteur)</em>' : ' <em>(sub-area fallback)</em>')
            : actSt === 'cma_fallback'
            ? (isFr ? ' <em>(repli RMR)</em>' : ' <em>(CMA fallback)</em>')
            : '';
          const vacTxt = h.vacancyPct != null ? (isFr ? ` · Inoccupation <strong>${h.vacancyPct} %</strong>` : ` · Vacancy <strong>${h.vacancyPct}%</strong>`) : '';
          const zoneSummary = Array.isArray(h.rentZones) && h.rentZones.length > 1
            ? h.rentZones.map((z) => `${escapeHtml(z.zone)} (${Math.round(z.weight * 100)}%)`).join(' + ')
            : escapeHtml(h.rentZone);
          const rentDisp = actRent != null
            ? (isFr
                ? `<strong>${actRent.toLocaleString()} $/mois</strong>${actQ}${fbTag}`
                : `<strong>$${actRent.toLocaleString()}/mo</strong>${actQ}${fbTag}`)
            : (isFr ? '<strong>Indisponible (SCHL supprimé)</strong>' : '<strong>Unavailable (CMHC suppressed)</strong>');
          lines.push(`${isFr ? 'SCHL' : 'CMHC'} ${escapeHtml(h.rentPeriod || 'Oct 2026')} (${basisTag}) · <strong>${zoneSummary}</strong> : ${bedLabels[bed] || (isFr ? '2 ch.' : '2BR')} ${rentDisp}${vacTxt}`);
          const unitNames = isFr ? ['Studio', '1 ch.', '2 ch.', '3 ch.+'] : ['Studio', '1BR', '2BR', '3BR+'];
          const unitSrc = info.basis === 'vacant' && h.vacantRents ? h.vacantRents : (info.basis === 'condo' && h.condoRents ? h.condoRents : h.rents);
          if (unitSrc) {
            const parts = ['studio', 'br1', 'br2', 'br3']
              .map((k, idx) => unitSrc[k] != null
                ? (isFr ? `${unitNames[idx]} ${unitSrc[k].toLocaleString()} $` : `${unitNames[idx]} $${unitSrc[k].toLocaleString()}`)
                : `${unitNames[idx]} ${isFr ? 'N/D' : 'N/A'}`);
            lines.push(`${isFr ? 'Tous les loyers' : 'All unit rents'}: <strong>${parts.join(' · ')}</strong>`);
          }
          if (info.basis !== 'occupied' && h.rents && h.rents[bKey] != null) {
            lines.push(isFr
              ? `Locataires existants (moy. occupé ${bedLabels[bed] || '2 ch.'}) : <strong>${h.rents[bKey].toLocaleString()} $/mois</strong>`
              : `Existing tenants (occupied ${bedLabels[bed] || '2BR'} avg): <strong>$${h.rents[bKey].toLocaleString()}/mo</strong>`);
          } else if (info.basis === 'occupied' && h.vacantRents && h.vacantRents[bKey] != null) {
            lines.push(isFr
              ? `Nouveau bail demandé (vacant ${bedLabels[bed] || '2 ch.'}) : <strong>${h.vacantRents[bKey].toLocaleString()} $/mois</strong>`
              : `New-lease asking (vacant ${bedLabels[bed] || '2BR'}): <strong>$${h.vacantRents[bKey].toLocaleString()}/mo</strong>`);
          }
          if (info.basis !== 'condo' && h.condoRents && h.condoRents.br2) {
            const cScope = h.condoRentScope === 'subarea' ? (isFr ? 'secteur' : 'sub-area') : (isFr ? 'RMR' : 'CMA');
            lines.push(isFr
              ? `Condo locatif moy. (${escapeHtml(h.rentPeriod || 'Oct 2026')}, ${cScope}) : 2 ch. <strong>${h.condoRents.br2.toLocaleString()} $/mois</strong>${h.condoRents.br1 ? ` · 1 ch. ${h.condoRents.br1.toLocaleString()} $/mois` : ''}`
              : `Rental condo apt avg (${escapeHtml(h.rentPeriod || 'Oct 2026')}, ${cScope}): 2BR <strong>$${h.condoRents.br2.toLocaleString()}/mo</strong>${h.condoRents.br1 ? ` · 1BR $${h.condoRents.br1.toLocaleString()}/mo` : ''}`);
          }
        } else if (c.cmhcRent2Br2025) {
          lines.push(isFr
            ? `Loyer rég. SCHL 2 ch. : <strong>${c.cmhcRent2Br2025.toLocaleString()} $/mois</strong>`
            : `CMHC regional 2BR avg rent: <strong>$${c.cmhcRent2Br2025.toLocaleString()}/mo</strong>`);
        }

        if (c.medianDwellingValue) {
          const isAssess = h && h.dwellingValueScope === 'neighbourhood_assessment_2026';
          const isCt21 = h && h.dwellingValueScope === 'census_tract_2021';
          const vLabel = isAssess
            ? (isFr ? 'Médiane d’évaluation municipale 2026' : '2026 municipal assessment median')
            : isCt21
            ? (isFr ? 'Médiane SR Recensement 2021' : '2021 CT census median')
            : (isFr ? 'Valeur médiane déclarée' : 'Owner-estimated median value');
          const vScope = isAssess
            ? (h.priceSamples ? (isFr ? ` (${h.priceSamples.all.toLocaleString()} parcelles)` : ` (${h.priceSamples.all.toLocaleString()} parcels)`) : '')
            : isCt21
            ? (h.ctCountPrice ? (isFr ? ` (${h.ctCountPrice} SR)` : ` (${h.ctCountPrice} CT${h.ctCountPrice === 1 ? '' : 's'})`) : '')
            : (h && h.dwellingValueScope ? ` (${escapeHtml(S_LBL(h.dwellingValueScope))})` : '');
          const rangeTxt = (isAssess || isCt21) && h.priceRange && h.priceRange.p25 && h.priceRange.p75
            ? (isFr
                ? ` · Écart P25–P75 ${Math.round(h.priceRange.p25 / 1000).toLocaleString()}–${Math.round(h.priceRange.p75 / 1000).toLocaleString()} k$`
                : ` · IQR $${Math.round(h.priceRange.p25 / 1000).toLocaleString()}k–$${Math.round(h.priceRange.p75 / 1000).toLocaleString()}k`)
            : '';
          const ptiTxt = c.priceToIncome != null
            ? (isFr ? ` · Prix/Revenu <strong>${c.priceToIncome}×</strong>` : ` · Price/Income <strong>${c.priceToIncome}×</strong>`)
            : '';
          lines.push(isFr
            ? `${vLabel}${vScope} : <strong>${c.medianDwellingValue.toLocaleString()} $</strong>${rangeTxt}${ptiTxt}`
            : `${vLabel}${vScope}: <strong>$${c.medianDwellingValue.toLocaleString()}</strong>${rangeTxt}${ptiTxt}`);
          if (c.medianGroundOrientedValue || c.medianApartmentValue) {
            const sub = [];
            if (c.medianGroundOrientedValue) {
              const gn = isAssess && h.priceSamples && h.priceSamples.ground ? ` (n=${h.priceSamples.ground.toLocaleString()})` : '';
              sub.push(isFr ? `Maison ${c.medianGroundOrientedValue.toLocaleString()} $${gn}` : `House $${c.medianGroundOrientedValue.toLocaleString()}${gn}`);
            }
            if (c.medianApartmentValue) {
              const cn = isAssess && h.priceSamples && h.priceSamples.condo ? ` (n=${h.priceSamples.condo.toLocaleString()})` : '';
              sub.push(isFr ? `App./Condo ${c.medianApartmentValue.toLocaleString()} $${cn}` : `Apt/Condo $${c.medianApartmentValue.toLocaleString()}${cn}`);
            }
            lines.push(`${isFr ? 'Valeur par type' : 'Value by structure'}: <strong>${sub.join(' · ')}</strong>`);
          }
        }
        if (c.ownerPct != null && c.renterPct != null) {
          const tScope = h && h.tenureScope ? ` (${escapeHtml(S_LBL(h.tenureScope))})` : '';
          const cndTxt = c.condoPct != null ? ` · Condo : <strong>${c.condoPct}%</strong> (${escapeHtml(S_LBL((h && h.condoScope) || 'cma'))})` : '';
          lines.push(isFr
            ? `Occupation${tScope} : <strong>${c.ownerPct} %</strong> prop. / <strong>${c.renterPct} %</strong> loc.${cndTxt}`
            : `Tenure${tScope}: <strong>${c.ownerPct}%</strong> owner / <strong>${c.renterPct}%</strong> renter${cndTxt}`);
        }
        if (c.medianRent2021) {
          lines.push(isFr
            ? `Loyer médian Recensement 2021 (contexte historique, non pondéré) : <strong>${c.medianRent2021.toLocaleString()} $/mois</strong>`
            : `2021 Census median rent (historical context, not scored): <strong>$${c.medianRent2021.toLocaleString()}/mo</strong>`);
        }
        return lines;
      }
      case 'transit': {
        const cm = n.commute;
        const lines = [];
        if (cm && (cm.transitMins != null || cm.driveMins != null) && (cm.method === 'gtfs_timetable' || cm.method === 'osm_road_network')) {
          if (cm.transitMins != null) {
            const txTxt = cm.transfers === 0
              ? (isFr ? 'direct' : 'direct')
              : (isFr ? `${cm.transfers} corresp.` : `${cm.transfers} transfer${cm.transfers === 1 ? '' : 's'}`);
            const agTxt = cm.agencies && cm.agencies.length > 0 ? cm.agencies.join(' + ') : 'GTFS';
            lines.push(isFr
              ? `Transport collectif GTFS (pointe) vers <strong>${escapeHtml(cm.anchorLabel)}</strong> : <strong>${cm.transitMins} min</strong> (${txTxt} · ${escapeHtml(agTxt)})`
              : `Morning-peak GTFS transit to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.transitMins} min</strong> (${txTxt} · ${escapeHtml(agTxt)})`);
          } else {
            lines.push(isFr
              ? `Transport collectif GTFS (pointe) vers <strong>${escapeHtml(cm.anchorLabel)}</strong> : <strong>Aucun trajet prévu ≤ 150 min</strong>`
              : `Morning-peak GTFS transit to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>No scheduled route ≤ 150 min</strong>`);
          }
          if (cm.driveMins != null) {
            const rngTxt = Array.isArray(cm.driveRange) && cm.driveRange.length === 2
              ? (isFr ? ` · fourchette ${cm.driveRange[0]}–${cm.driveRange[1]}m` : ` · range ${cm.driveRange[0]}–${cm.driveRange[1]}m`)
              : '';
            lines.push(isFr
              ? `Conduite réseau OSM vers <strong>${escapeHtml(cm.anchorLabel)}</strong> : <strong>${cm.driveMins} min pointe</strong> (${cm.driveFreeFlowMins}m fluide · ${cm.driveKm} km route${rngTxt})`
              : `OSM road-network driving to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.driveMins} min peak</strong> (${cm.driveFreeFlowMins}m free-flow · ${cm.driveKm} km road${rngTxt})`);
          }
          if (n.commute2) {
            const c2 = n.commute2;
            const c2Txt = c2.status === 'no_transit_route'
              ? (isFr ? 'Aucun trajet TC ≤ 150 min' : 'No transit ≤ 150 min')
              : `${c2.mins != null ? c2.mins + ' min' : (isFr ? 'N/D' : 'N/A')}`;
            lines.push(isFr
              ? `Navetteur 2 vers <strong>${escapeHtml(c2.anchorLabel || c2.anchorShort)}</strong> : <strong>${c2Txt}</strong>`
              : `Commuter 2 to <strong>${escapeHtml(c2.anchorLabel || c2.anchorShort)}</strong>: <strong>${c2Txt}</strong>`);
          }
        } else if (cm && cm.method === 'straight_line_heuristic') {
          lines.push(isFr
            ? `<strong>Estimation heuristique (hors horaire)</strong> vers <strong>${escapeHtml(cm.anchorLabel)}</strong> : <strong>${cm.mins} min</strong> (~${cm.distKm} km direct)`
            : `<strong>Heuristic estimate (non-timetable)</strong> to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.mins} min</strong> (~${cm.distKm} km direct; blended road/rail speed approximation)`);
        } else if (cm && cm.method === 'station_estimate') {
          lines.push(isFr
            ? `Trajet estimé vers <strong>${escapeHtml(cm.anchorLabel)}</strong> : <strong>${cm.mins} min</strong> (~${cm.distKm} km direct; est. par station)`
            : `Estimated commute to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.mins} min</strong> (~${cm.distKm} km direct; station-based estimate)`);
        }
        lines.push(isFr
          ? `Transport rapide principal : <strong>${escapeHtml(tr.nearestStation)}</strong> (${escapeHtml(tr.nearestMode)} · ${tr.stationDistKm} km du centre)`
          : `Primary rapid transit: <strong>${escapeHtml(tr.nearestStation)}</strong> (${escapeHtml(tr.nearestMode)} · ${tr.stationDistKm} km from area centre)`);
        if (tr.stationsInside && tr.stationsInside.length > 0) {
          lines.push(isFr
            ? `Stations dans le secteur (${tr.stationsInsideCount}) : <strong>${escapeHtml(tr.stationsInside.slice(0, 4).join(', '))}</strong>`
            : `Stations inside area (${tr.stationsInsideCount}): <strong>${escapeHtml(tr.stationsInside.slice(0, 4).join(', '))}</strong>`);
        } else if (c.transitModePct != null) {
          lines.push(isFr
            ? `Navetteurs Recensement 2021 : <strong>${c.transitModePct} %</strong> transport collectif · <strong>${c.commuteUnder30Pct} %</strong> sous 30 min`
            : `2021 Census commute: <strong>${c.transitModePct}%</strong> transit · <strong>${c.commuteUnder30Pct}%</strong> under 30 min`);
        }
        return lines;
      }
      case 'safety': {
        if (cr.totalRate2025 != null) {
          return isFr
            ? [
                `IGC calibré 2025 : <strong>${cr.csi2025}</strong> · Total crimes majeurs : <strong>${Math.round(cr.totalRate2025)}/100k</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct} % sur 1 an)`,
                `Violents : <strong>${Math.round(cr.violentRate2025)}/100k</strong> (Voies de fait ${Math.round(cr.assaultRate2025)}, Vol qualifié ${Math.round(cr.robberyRate2025)})`,
                `Biens : <strong>${Math.round(cr.propertyRate2025)}/100k</strong> (Effraction ${Math.round(cr.breakEnterRate2025)}, Vol auto ${Math.round(cr.autoTheftRate2025)})`
              ]
            : [
                `2025 Calibrated CSI: <strong>${cr.csi2025}</strong> · Total major crime: <strong>${Math.round(cr.totalRate2025)}/100k</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% YoY)`,
                `Violent: <strong>${Math.round(cr.violentRate2025)}/100k</strong> (Assault ${Math.round(cr.assaultRate2025)}, Robbery ${Math.round(cr.robberyRate2025)})`,
                `Property: <strong>${Math.round(cr.propertyRate2025)}/100k</strong> (B&amp;E ${Math.round(cr.breakEnterRate2025)}, Auto theft ${Math.round(cr.autoTheftRate2025)})`
              ];
        }
        if (cr.yrpOccurrences2024 != null) {
          return isFr
            ? [
                `IGC municipal calibré 2025 : <strong>${cr.csi2025}</strong> — <strong>${escapeHtml(n.municipality)}</strong> (ancré à York StatCan 2025 : 50,3)`,
                `Événements police de York 2024 : <strong>${cr.yrpOccurrences2024.toLocaleString()}</strong> (<strong>${Math.round(cr.yrpRatePer100k).toLocaleString()}/100k</strong> hab.)`,
                `IGC violent 2025 : <strong>${cr.violentCsi2025}</strong> · Non violent : <strong>${cr.nonViolentCsi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct} % sur 1 an)`
              ]
            : [
                `2025 Calibrated Municipal CSI: <strong>${cr.csi2025}</strong> — <strong>${escapeHtml(n.municipality)}</strong> (anchored to York Region StatCan 2025 CSI 50.3)`,
                `2024 York Regional Police occurrences: <strong>${cr.yrpOccurrences2024.toLocaleString()}</strong> (<strong>${Math.round(cr.yrpRatePer100k).toLocaleString()}/100k</strong> residents)`,
                `York Region StatCan 2025 Violent CSI: <strong>${cr.violentCsi2025}</strong> · Non-Violent CSI: <strong>${cr.nonViolentCsi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% YoY)`
              ];
        }
        const csiBench = sm.province === 'ON' ? 'Ontario avg = 57.2, Canada = 75.0' : 'Canada avg = 75.0';
        const csiBenchFr = sm.province === 'ON' ? 'moy. Ontario = 57,2, Canada = 75,0' : 'moy. Canada = 75,0';
        return isFr
          ? [
              `IGC officiel 2025 : <strong>${cr.csi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct} % vs 2024) — <strong>${escapeHtml(cr.policeService)}</strong>`,
              `IGC violent : <strong>${cr.violentCsi2025}</strong> · Non violent : <strong>${cr.nonViolentCsi2025}</strong> (${csiBenchFr})`,
              `Échelle : moyenne du service de police régional couvrant ${escapeHtml(n.region)}.`
            ]
          : [
              `2025 Official CSI: <strong>${cr.csi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% vs 2024) — <strong>${escapeHtml(cr.policeService)}</strong>`,
              `Violent CSI: <strong>${cr.violentCsi2025}</strong> · Non-Violent CSI: <strong>${cr.nonViolentCsi2025}</strong> (${csiBench})`,
              `Scale note: Regional police service average covering ${escapeHtml(n.region)} municipalities.`
            ];
      }
      case 'schools': {
        const hs = n.highSchools || null;
        if (sc.unavailableNote) {
          const lines = [`<strong>${escapeHtml(isFr ? 'Aucun CSV d’examens provinciaux ouvert (indice neutre 50/100)' : sc.unavailableNote)}</strong>`];
          if (hs && hs.list && hs.list.length > 0) {
            const topHs = hs.list.slice(0, 2).map((h) => h.name).join(', ');
            lines.push(isFr
              ? `Écoles secondaires publiques : <strong>${hs.insideCount} dans le secteur</strong> (${hs.list.length} proches · min. ${hs.nearestDistKm} km) : ${escapeHtml(topHs)}`
              : `Public high schools: <strong>${hs.insideCount} inside</strong> (${hs.list.length} nearest listed · closest ${hs.nearestDistKm} km): ${escapeHtml(topHs)}`);
          }
          lines.push(
            sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool)
              ? (isFr ? 'Options francophones / d’immersion disponibles dans ce secteur' : 'French-language / immersion secondary options serve this area')
              : (isFr ? 'Vérifiez directement les bassins des commissions scolaires locales' : 'Check local provincial school board catchments directly')
          );
          return lines;
        }
        const elemLabel = sc.metricLabel || sm.elemLabel;
        const elemDetail = sc.valueAddPts != null
          ? (isFr ? `${sc.valueAddPts > 0 ? '+' : ''}${sc.valueAddPts} pts vs attendu` : `${sc.valueAddPts > 0 ? '+' : ''}${sc.valueAddPts} pts vs income-expected`)
          : (sc.fsaAvgScore != null ? (isFr ? `échelle moy. ${sc.fsaAvgScore}` : `avg scale ${sc.fsaAvgScore}`) : (sc.patExcPct != null ? `${sc.patExcPct}% excellence` : (isFr ? 'données officielles' : 'official exam release')));
        const lines = [
          `${escapeHtml(elemLabel)}: <strong>${sc.eqaoAvgPct != null ? sc.eqaoAvgPct + '%' : (isFr ? 'N/D' : 'N/A')}</strong> (${sc.usedNearbyFallback ? (isFr ? `${sc.nearbySchoolCount} proches` : `${sc.nearbySchoolCount} nearby`) : (isFr ? `${sc.schoolCount} écoles` : `${sc.schoolCount} schools`)} · ${elemDetail})`
        ];
        if (hs && hs.eqaoAvgPct != null) {
          const hsLabel = hs.metricLabel || sm.hsLabel;
          if (sm.province === 'BC') {
            const n10 = hs.grade9MathPct != null ? `${hs.grade9MathPct}% Num 10` : 'Num 10 —';
            const lit = hs.ossltPct != null ? `${hs.ossltPct}% Lit 10/12` : 'Lit —';
            lines.push(`${escapeHtml(hsLabel)}: <strong>${hs.eqaoAvgPct}%</strong> (${n10} · ${lit})`);
          } else if (sm.province === 'AB') {
            const avg = hs.grade9MathPct != null ? `${hs.grade9MathPct}% ${isFr ? 'moy.' : 'exam avg'}` : 'avg —';
            const exc = hs.ossltPct != null ? `${hs.ossltPct}% excellence` : 'exc —';
            lines.push(`${escapeHtml(hsLabel)}: <strong>${hs.eqaoAvgPct}%</strong> (${avg} · ${exc})`);
          } else {
            const hsVa = hs.valueAddPts != null
              ? `${hs.valueAddPts > 0 ? '+' : ''}${hs.valueAddPts} pts VA`
              : (isFr ? 'VA N/D' : 'VA N/A');
            const g9 = hs.grade9MathPct != null ? `${hs.grade9MathPct}% Math` : 'Math —';
            const os = hs.ossltPct != null ? `${hs.ossltPct}% OSSLT` : 'OSSLT —';
            lines.push(`${isFr ? 'Écoles secondaires (9e/10e)' : 'High Schools (Gr. 9/10)'}: <strong>${hs.eqaoAvgPct}%</strong> (${g9} · ${os} · ${hsVa})`);
          }
        } else if (hs && hs.list && hs.list.length > 0) {
          lines.push(isFr
            ? `Écoles secondaires : <strong>${hs.insideCount} dans le secteur</strong> (${hs.nearestDistKm} km la plus proche)`
            : `High Schools: <strong>${hs.insideCount} inside</strong> (${hs.nearestDistKm} km to nearest)`);
        }
        lines.push(isFr
          ? `Accès francophone : <strong>${sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool) ? 'Oui' : 'Non'}</strong> · Top prim. : <strong>${sc.topSchools && sc.topSchools.length > 0 ? escapeHtml(sc.topSchools.slice(0, 2).join(', ')) : 'Vérifier le bassin'}</strong>`
          : `French Elem/HS access: <strong>${sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool) ? 'Yes' : 'No'}</strong> · Top Elem: <strong>${sc.topSchools && sc.topSchools.length > 0 ? escapeHtml(sc.topSchools.slice(0, 2).join(', ')) : 'Verify catchment'}</strong>`);
        return lines;
      }
      case 'green': {
        const am = n.amenities || null;
        if (gr.publicParkPct == null) {
          const lines = [
            isFr
              ? '<strong>Flux SIG des parcs municipaux en attente</strong> (score neutre 50/100 ; critère parcs ignoré)'
              : '<strong>Municipal park polygon GIS feed pending</strong> (scored neutrally at 50/100; parkland deal-breaker skipped)',
            `${isFr ? 'Statut source' : 'Source status'}: <strong>${escapeHtml(gr.sourceLevel)}</strong>`
          ];
          if (am && am.parks != null) {
            lines.push(isFr
              ? `Proximité piétonne parcs (StatCan PMD) : <strong>${am.parks}/100</strong>`
              : `Walkable park proximity (StatCan PMD): <strong>${am.parks}/100</strong>`);
          }
          return lines;
        }
        const pmdParkTxt = am && am.parks != null
          ? (isFr ? ` · Accès piéton parcs (PMD) : <strong>${am.parks}/100</strong>` : ` · Walkable park access (StatCan PMD): <strong>${am.parks}/100</strong>`)
          : '';
        return isFr
          ? [
              `Parcs/réserves cartographiés : <strong>${gr.publicParkPct} %</strong> (<strong>${gr.publicParkHa.toLocaleString()} ha</strong> · ${gr.parkCount} espaces)${pmdParkTxt}`,
              `Source : <strong>${escapeHtml(gr.sourceLevel)}</strong>`,
              gr.majorParks && gr.majorParks.length > 0
                ? `Espaces notables : <strong>${escapeHtml(gr.majorParks.join(', '))}</strong>`
                : 'Exclut les golfs privés et cimetières'
            ]
          : [
              `Mapped public parkland/reserves: <strong>${gr.publicParkPct}%</strong> (<strong>${gr.publicParkHa.toLocaleString()} ha</strong> · ${gr.parkCount} areas)${pmdParkTxt}`,
              `Source: <strong>${escapeHtml(gr.sourceLevel)}</strong>`,
              gr.majorParks && gr.majorParks.length > 0
                ? `Notable spaces: <strong>${escapeHtml(gr.majorParks.join(', '))}</strong>`
                : 'Excludes private golf courses & cemeteries'
            ];
      }
      case 'winterClimate': {
        const lines = [
          isFr
            ? `Normales ECCC (${escapeHtml(cl.stationName.replace(' (ECCC)', ''))}) : moy. janv. <strong>${cl.janMeanC} °C</strong> · <strong>${cl.janDaysBelowMinus10}</strong> j &lt; −10 °C`
            : `ECCC Normals (${escapeHtml(cl.stationName.replace(' (ECCC)', ''))}): Jan mean <strong>${cl.janMeanC}°C</strong> · <strong>${cl.janDaysBelowMinus10}</strong> days &lt; −10°C`,
          aq
            ? (isFr ? `Qualité de l’air ECCC en direct (${escapeHtml(aq.name)}) : <strong>CAS ${aq.aqhi}</strong>` : `Live ECCC Air Quality (${escapeHtml(aq.name)}): <strong>AQHI ${aq.aqhi}</strong>`)
            : (isFr ? 'Qualité de l’air ECCC en direct : chargement…' : 'Live ECCC Air Quality: loading station feed…')
        ];
        if (n.amenities) {
          lines.push(isFr
            ? `Commodités à pied (StatCan PMD) : <strong>${n.amenities.walkAccessScore}/100</strong> (${n.amenities.amenityDensePct} % denses · ${n.amenities.dbCount} îlots)`
            : `Walkable daily amenities (StatCan PMD): <strong>${n.amenities.walkAccessScore}/100</strong> (${n.amenities.amenityDensePct}% in amenity-dense blocks · ${n.amenities.dbCount} blocks)`);
        }
        if (c.walkBikeModePct != null) {
          lines.push(isFr
            ? `Marche/vélo (Recensement 2021) : <strong>${c.walkBikeModePct} %</strong> · Densité : <strong>${c.densityPerKm2.toLocaleString()}/km²</strong>`
            : `2021 Census walk/bike commuters: <strong>${c.walkBikeModePct}%</strong> · Density: <strong>${c.densityPerKm2.toLocaleString()}/km²</strong>`);
        } else {
          lines.push(isFr
            ? `Densité 2021 : <strong>${c.densityPerKm2.toLocaleString()}/km²</strong> · Jours neige janv. : <strong>${cl.janSnowDays}</strong>`
            : `2021 Density: <strong>${c.densityPerKm2.toLocaleString()}/km²</strong> · Jan snow days: <strong>${cl.janSnowDays}</strong>`);
        }
        return lines;
      }
      case 'civic': {
        const lines = [
          isFr
            ? `Hôpital de soins aigus le plus proche : <strong>${escapeHtml(cv.nearestHospital)}</strong> (${cv.hospitalDistKm} km du centre)`
            : `Nearest acute hospital: <strong>${escapeHtml(cv.nearestHospital)}</strong> (${cv.hospitalDistKm} km from urban centre)`
        ];
        if (n.amenities) {
          const fmt = (v) => (v != null ? `<strong>${v}</strong>` : '—');
          lines.push(isFr
            ? `Accès local (StatCan PMD) : Épicerie ${fmt(n.amenities.grocery)} · Pharmacie ${fmt(n.amenities.pharmacy)} · Santé ${fmt(n.amenities.healthcare)} · Garderie ${fmt(n.amenities.childcare)} · Bibl. ${fmt(n.amenities.library)}`
            : `Local access (StatCan PMD): Grocery ${fmt(n.amenities.grocery)} · Pharmacy ${fmt(n.amenities.pharmacy)} · Healthcare ${fmt(n.amenities.healthcare)} · Childcare ${fmt(n.amenities.childcare)} · Library ${fmt(n.amenities.library)}`);
        }
        if (cv.libraryDistKm != null) {
          lines.push(isFr
            ? `Bibliothèque la plus proche : <strong>${escapeHtml(cv.nearestLibrary)}</strong> (${cv.libraryDistKm} km · ${cv.librariesWithin2km} à ≤2 km)`
            : `Nearest library: <strong>${escapeHtml(cv.nearestLibrary)}</strong> (${cv.libraryDistKm} km · ${cv.librariesWithin2km} within 2 km)`);
        } else {
          lines.push(isFr
            ? `Réseau de bibliothèques : <strong>${escapeHtml(cv.nearestLibrary)}</strong>`
            : `Public library system: <strong>${escapeHtml(cv.nearestLibrary)}</strong>`);
        }
        if (c.bilingualPct != null) {
          lines.push(isFr
            ? `Résidents bilingues français–anglais : <strong>${c.bilingualPct} %</strong>`
            : `English–French bilingual residents: <strong>${c.bilingualPct}%</strong>`);
        }
        return lines;
      }
      default:
        return [];
    }
  }

  function renderListHtml(visibleItems, ctx) {
    const { I, lang, isFr, L } = i18nHelper(ctx);
    const S = global.CanliveScoring;
    if (!visibleItems || visibleItems.length === 0) {
      return '';
    }

    const anc = ctx.activeCommuteAnchor || { id: 'union', short: 'Downtown' };
    const layer = ctx.mapLayer || 'fit';
    const hMode = ctx.housingMode || 'all';
    const compareIds = Array.isArray(ctx.compareIds) ? ctx.compareIds : [];
    const budgetCustomized = Boolean(ctx.budgetCustomized);

    return visibleItems
      .map((n) => {
        const selectedClass = n.id === ctx.selectedId ? ' selected' : '';
        const vetoClass = n.isVetoed ? ' vetoed' : '';
        const compared = compareIds.includes(n.id) || (ctx.metroId && compareIds.includes(`${ctx.metroId}:${n.id}`));
        const pillColor = n.isVetoed ? '#8A7E78' : S.scoreColor(n.fitScore);
        const badgeTxt = n.region === 'Toronto' ? `Toronto #${n.hoodId}` : `${n.region} · ${n.geoLevel}`;
        const commMins = n.commute ? n.commute.mins : n.transit.doorToUnionMins;
        const commAnchorShort = n.commute && n.commute.anchorShort ? n.commute.anchorShort : anc.short;
        const commChipTxt = n.commute && n.commute.status === 'no_transit_route'
          ? L('noTransit')
          : (commMins != null ? `${commMins} min` : (isFr ? 'N/D' : 'N/A'));
        const commChipTitle = n.commute && n.commute.status === 'no_transit_route'
          ? (isFr ? `Aucun trajet TC vers ${commAnchorShort}` : `No AM-peak transit route to ${commAnchorShort}`)
          : (isFr ? `Trajet vers ${commAnchorShort}` : `Commute to ${commAnchorShort}`);

        let secondChipHtml = '';
        if (layer === 'price') {
          const pv = hMode === 'condo'
            ? (n.census.medianApartmentValue ?? n.census.medianDwellingValue)
            : hMode === 'freehold'
            ? (n.census.medianGroundOrientedValue ?? n.census.medianDwellingValue)
            : n.census.medianDwellingValue;
          const pTxt = pv != null
            ? (pv >= 1000000
                ? (isFr ? `${(pv / 1000000).toFixed(2).replace('.', ',')} M$` : `$${(pv / 1000000).toFixed(2)}M`)
                : (isFr ? `${Math.round(pv / 1000).toLocaleString()} k$` : `$${Math.round(pv / 1000).toLocaleString()}k`))
            : (isFr ? 'Prix N/D' : 'Price N/A');
          secondChipHtml = `<span class="meta-chip">${escapeHtml(pTxt)}</span>`;
        } else if (layer === 'leftover') {
          const lf = n.affordability && n.affordability.leftoverMonthly;
          const lTxt = lf != null
            ? (isFr
                ? `${lf >= 0 ? '+' : '−'}${Math.abs(lf).toLocaleString()} $ ${L('leftShort')}`
                : `${lf >= 0 ? '+' : '−'}$${Math.abs(lf).toLocaleString()} ${L('leftShort')}`)
            : (isFr ? 'Reste N/D' : 'Left N/A');
          secondChipHtml = `<span class="meta-chip">${escapeHtml(lTxt)}</span>`;
        } else if (layer === 'evidence') {
          const conf = (n.housing && n.housing.confidence) || 'low';
          const confLbl = I ? I.localizeConfidence(conf, lang) : conf;
          secondChipHtml = `<span class="conf-badge conf-${escapeHtml(conf)}">${escapeHtml(confLbl)}</span>`;
        } else if (layer === 'guardrails') {
          secondChipHtml = n.isVetoed
            ? `<span class="veto-tag">${escapeHtml(L('vetoedTag'))}</span>`
            : `<span class="meta-chip pass-chip">${escapeHtml(L('passesTag'))}</span>`;
        } else {
          const safeWord = I && typeof I.localizeSafetyLabel === 'function'
            ? I.localizeSafetyLabel(n.crime.csi2025, lang)
            : `CSI ${n.crime.csi2025}`;
          const safeTip = `${isFr ? 'IGC 2025' : '2025 CSI'} ${n.crime.csi2025} · ${isFr ? 'Taxe' : 'Tax'} ${n.taxRate2026.toFixed(2)}%`;
          secondChipHtml = `<span class="meta-chip" title="${escapeHtml(safeTip)}">${escapeHtml(safeWord)}</span>`;
        }

        let costPillHtml = '';
        if (n.affordability) {
          if (n.affordability.totalMonthly != null) {
            const rawStatus = n.affordability.status;
            const pillCls = rawStatus === 'over_budget' && !budgetCustomized ? 'muted-cost' : rawStatus;
            const costStr = isFr
              ? `${n.affordability.totalMonthly.toLocaleString()} $/mois`
              : `$${n.affordability.totalMonthly.toLocaleString()}/mo`;
            const costTitle = isFr
              ? `Coût mensuel est. (${n.affordability.activeIsRent ? 'location' : 'achat'})`
              : `Est. monthly housing + commute (${n.affordability.activeIsRent ? 'renting' : 'buying'})`;
            costPillHtml = `<span class="budget-pill ${escapeHtml(pillCls)}" title="${escapeHtml(costTitle)}">${escapeHtml(costStr)}</span>`;
          } else {
            costPillHtml = `<span class="budget-pill insufficient_evidence" title="${escapeHtml(n.affordability.unavailableReason || L('statusInsufficient'))}">${escapeHtml(L('dataNA'))}</span>`;
          }
        }

        return `
          <div class="n-card${selectedClass}${vetoClass}" role="listitem" data-id="${escapeHtml(n.id)}">
            <div class="n-card-top">
              <div class="n-card-heading">
                <h3 class="n-card-title">${escapeHtml(n.name)}</h3>
                <div class="n-card-meta">${escapeHtml(badgeTxt)}</div>
              </div>
              <div class="score-pill" style="background:${pillColor}" title="${escapeHtml(L('anchoredFitRange'))}: ${n.fitScore}/100 (${escapeHtml(ctx.metroLabel || 'Metro')} P${n.gtaPercentile})">
                ${n.fitScore}
              </div>
            </div>
            <div class="n-card-bottom">
              <div class="n-card-chips">
                ${costPillHtml}
                <span class="meta-chip" title="${escapeHtml(commChipTitle)}">${escapeHtml(commChipTxt)}</span>
                ${n.isVetoed ? `<span class="veto-tag">${escapeHtml(L('vetoedTag'))} (${n.vetoReasons.length})</span>` : secondChipHtml}
              </div>
              <button type="button" class="compare-mini-btn${compared ? ' active' : ''}" data-compare="${escapeHtml(n.id)}">
                ${escapeHtml(compared ? L('inCompare') : L('addCompare'))}
              </button>
            </div>
          </div>
        `;
      })
      .join('');
  }

  function renderDossierHtml(n, ctx) {
    const { I, lang, isFr, L, S_LBL } = i18nHelper(ctx);
    const S = global.CanliveScoring;
    const c = n.census;
    const cr = n.crime;
    const sc = n.schools;
    const tr = n.transit;
    const cl = n.climate;
    const sm = ctx.schoolMetrics || { province: 'ON', hasValueAdd: true };
    const aq = typeof ctx.nearestAqhi === 'function' ? ctx.nearestAqhi(n.lat, n.lng) : null;
    const compared = Boolean(ctx.isCompared);
    const scoreBg = n.isVetoed ? '#8A7E78' : S.scoreColor(n.fitScore);
    const activeTab = ctx.dossierTab === 'scores' || ctx.dossierTab === 'local' ? 'scores' : 'overview';
    const budgetCustomized = Boolean(ctx.budgetCustomized);
    const popGrowth = c.population2021 > 0
      ? Math.round(((c.population2025 - c.population2021) / c.population2021) * 100)
      : 0;
    const h = n.housing || null;
    const stockNote = c.ownerPct != null && c.renterPct != null
      ? (isFr
          ? `Occupation (${S_LBL((h && h.tenureScope) || 'muni')}) : ${c.ownerPct} % prop. / ${c.renterPct} % loc.${c.condoPct != null ? ` · Condo ${c.condoPct} % (${S_LBL((h && h.condoScope) || 'cma')})` : ''}`
          : `Tenure (${S_LBL((h && h.tenureScope) || 'muni')}): ${c.ownerPct}% owner / ${c.renterPct}% renter${c.condoPct != null ? ` · Condo ${c.condoPct}% (${S_LBL((h && h.condoScope) || 'cma')})` : ''}`)
      : (c.apartmentPct >= 75
        ? (isFr ? `Multi-logements dominant (${c.highrisePct} % tours) ; type structural seulement.` : `Multi-unit dominant (${c.highrisePct}% high-rise); structural type only.`)
        : c.freeholdPct >= 70
        ? (isFr ? `Unifamilial/rangée dominant (${c.freeholdPct} %) ; type structural seulement.` : `Ground-oriented dominant (${c.freeholdPct}% detached/semi/row); structural type only.`)
        : (isFr ? `Parc mixte (${c.freeholdPct} % maison / ${c.apartmentPct} % immeuble).` : `Mixed structural stock (${c.freeholdPct}% ground-oriented / ${c.apartmentPct}% multi-unit apt).`));
    const bed = ctx.rentBedrooms || '2br';
    const rentBasis = ctx.rentBasis || (n.dataPrecision && n.dataPrecision.activeRentBasis) || 'vacant';
    const bedLblMap = isFr
      ? { studio: 'Studio', '1br': '1 ch.', '2br': '2 ch.', '3br': '3 ch.+' }
      : { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' };
    const bedKeyMap = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' };
    const activeRentInfo = S && typeof S.resolveActiveRentInfo === 'function'
      ? S.resolveActiveRentInfo(n, bed, rentBasis)
      : { rent: (h && h.rents ? h.rents[bedKeyMap[bed] || 'br2'] : null), status: 'observed', basis: 'occupied' };
    const activeRent = activeRentInfo.rent;

    const anc = ctx.activeCommuteAnchor || { id: 'union', short: 'Downtown' };
    const modeTag = n.commute && n.commute.method === 'osm_road_network'
      ? (isFr ? 'Auto' : 'Drive')
      : (n.commute && n.commute.method === 'gtfs_timetable' ? 'GTFS' : '');
    const commuteKpiLabel = isFr
      ? `${modeTag ? modeTag + ' vers ' : 'Vers '}${escapeHtml(n.commute ? n.commute.anchorShort : anc.short)}`
      : `${modeTag ? modeTag + ' to ' : 'To '}${escapeHtml(n.commute ? n.commute.anchorShort : anc.short)}`;
    const commuteKpiVal = n.commute && n.commute.status === 'no_transit_route'
      ? L('noTransit')
      : `${n.commute && n.commute.mins != null ? n.commute.mins : (tr.doorToUnionMins ?? '—')} min`;
    const driveRangeInline = (n.commute && Array.isArray(n.commute.driveRange) && n.commute.driveRange.length === 2)
      ? ` (${n.commute.driveRange[0]}–${n.commute.driveRange[1]}m)`
      : '';
    const commuteKpiSub = n.commute && n.commute.status === 'no_transit_route'
      ? (isFr
          ? `Aucun GTFS pointe ≤150m${n.commute.driveMins != null ? ` · Auto ${n.commute.driveMins}m${driveRangeInline}` : ''}`
          : `No AM-peak GTFS ≤150m${n.commute.driveMins != null ? ` · Drive ${n.commute.driveMins}m${driveRangeInline}` : ''}`)
      : n.commute && n.commute.method === 'osm_road_network'
      ? (isFr
          ? `${n.commute.driveKm} km route${driveRangeInline}${n.commute.transitMins != null ? ` · TC ${n.commute.transitMins}m` : ' · Aucun GTFS ≤150m'}`
          : `${n.commute.driveKm} km road${driveRangeInline}${n.commute.transitMins != null ? ` · Transit ${n.commute.transitMins}m` : ' · No GTFS ≤150m'}`)
      : n.commute && n.commute.method === 'gtfs_timetable'
      ? `${n.commute.agencies && n.commute.agencies.length ? escapeHtml(n.commute.agencies.join('+')) + ' · ' : ''}${n.commute.driveMins != null ? `${isFr ? 'Auto' : 'Drive'} ${n.commute.driveMins}m${driveRangeInline} (${n.commute.driveKm} km)` : `${escapeHtml(tr.nearestStation)}`}`
      : n.commute && n.commute.method === 'straight_line_heuristic'
      ? (isFr ? `~${n.commute.distKm} km (est. heuristique)` : `~${n.commute.distKm} km (heuristic est., non-timetable)`)
      : n.commute && n.commute.method === 'station_estimate'
      ? `${escapeHtml(tr.nearestStation)} (${tr.stationDistKm} km · ${isFr ? 'est. station' : 'station est.'})`
      : `${escapeHtml(tr.nearestStation)} (${tr.stationDistKm} km)`;

    const bandText = I ? I.localizeScoreBand(n.fitScore, lang) : S.scoreBandLabel(n.fitScore);
    const rankText = n.isVetoed
      ? (isFr ? 'Exclu du classement' : 'Excluded from ranking')
      : (Number.isInteger(ctx.eligibleRank) && Number.isInteger(ctx.eligibleCount)
          ? (isFr
              ? `Rang ${ctx.eligibleRank} sur ${ctx.eligibleCount} admissibles`
              : `Rank ${ctx.eligibleRank} of ${ctx.eligibleCount} eligible`)
          : '');

    const af = n.affordability || null;
    const costKpiVal = af && af.totalMonthly != null
      ? (isFr ? `${af.totalMonthly.toLocaleString()} $/m` : `$${af.totalMonthly.toLocaleString()}/mo`)
      : (isFr ? 'N/D' : 'N/A');
    const costKpiStatus = af
      ? (af.status === 'insufficient_evidence' || af.totalMonthly == null
          ? L('statusInsufficient')
          : af.status === 'comfortable'
          ? L('statusComfortable')
          : af.status === 'stretched'
          ? L('statusStretched')
          : L('statusOverBudget'))
      : (isFr ? 'N/D' : 'N/A');
    const costKpiBadgeCls = af && af.status === 'over_budget' && !budgetCustomized ? 'muted-cost' : (af ? af.status : 'insufficient_evidence');
    const schoolKpiVal = sc.eqaoAvgPct != null
      ? (n.highSchools && n.highSchools.eqaoAvgPct != null ? `${sc.eqaoAvgPct}% / ${n.highSchools.eqaoAvgPct}%` : `${sc.eqaoAvgPct}%`)
      : (n.highSchools && n.highSchools.list && n.highSchools.list.length > 0 ? `${n.highSchools.insideCount} ${isFr ? 'locales' : 'inside'}` : (isFr ? 'N/D' : 'N/A'));
    const schoolKpiSub = (() => {
      const hs = n.highSchools;
      if (hs && hs.hasEqao) {
        return `VA ${hs.valueAddPts != null ? (hs.valueAddPts > 0 ? '+' : '') + hs.valueAddPts + ' pts' : (isFr ? 'N/D' : 'N/A')} · ${hs.insideCount} ${isFr ? 'éc. sec.' : 'in area'}`;
      }
      if (hs && hs.hasScores) {
        return `${hs.insideCount} ${isFr ? 'éc. sec.' : 'HS inside'} · ${escapeHtml(sm.province)}`;
      }
      return hs && hs.list && hs.list.length > 0 ? `${hs.nearestDistKm} km · ${isFr ? 'Répertoire' : 'Directory'}` : 'Open Gov';
    })();

    const explainSectionHtml = (() => {
      const drv = S && typeof S.explainRankDrivers === 'function'
        ? S.explainRankDrivers(n, ctx.dimensions, ctx.weights)
        : { strengths: [], tradeoffs: [] };
      const sens = af && af.sensitivity;
      const hasSens = Boolean(sens && (sens.ratePlus1 || sens.rentVsBuy));
      const fmtDim = (item) => {
        const dimObj = (ctx.dimensions || []).find((d) => d.id === item.id) || item;
        return I ? I.localizeDimensionLabel(dimObj, lang) : item.label;
      };
      const sensLines = [];
      if (sens && sens.ratePlus1) {
        const rp = sens.ratePlus1;
        const deltaStr = isFr ? `+${rp.deltaMonthly.toLocaleString()} $/mois` : `+$${rp.deltaMonthly.toLocaleString()}/mo`;
        sensLines.push(
          `<div class="sens-row"><span>${escapeHtml(L('rateStressLabel'))} (${rp.newRate.toFixed(1)}%)</span><strong>${deltaStr} · GDS ${rp.newStressGdsPct}%</strong></div>`
        );
      }
      if (sens && sens.rentVsBuy) {
        const rvb = sens.rentVsBuy;
        const absDiff = Math.abs(rvb.ownMinusRent).toLocaleString();
        const rvbTxt = rvb.ownMinusRent >= 0
          ? (isFr ? `${L('buyingCostsMore')} +${absDiff} $/mois` : `${L('buyingCostsMore')} +$${absDiff}/mo`)
          : (isFr ? `${L('buyingSaves')} ${absDiff} $/mois` : `${L('buyingSaves')} $${absDiff}/mo`);
        sensLines.push(`<div class="sens-row"><span>${escapeHtml(L('rentVsBuyLabel'))}</span><strong>${escapeHtml(rvbTxt)}</strong></div>`);
        if (rvb.priceToAnnualRent != null) {
          sensLines.push(`<div class="sens-row"><span>${escapeHtml(L('priceToRentLabel'))}</span><strong>${rvb.priceToAnnualRent}×</strong></div>`);
        }
      }
      const rentZones = Array.isArray(h && h.rentZones) && h.rentZones.length
        ? h.rentZones.map((z) => `${z.zone} (${Math.round(z.weight * 100)}%)`).join(' + ')
        : (h && h.rentZone) || null;
      const rentPeriod = h && h.rentPeriod;
      const rentStatus = activeRentInfo.status;
      const basisWord = activeRentInfo.basis === 'vacant'
        ? (isFr ? 'nouveau bail / vacant' : 'vacant asking')
        : activeRentInfo.basis === 'condo'
        ? (isFr ? 'condo locatif' : 'condo stock')
        : (isFr ? 'occupé moy.' : 'occupied avg');
      const rentEvidence = [
        rentZones || (isFr ? 'Zone non précisée' : 'Zone unspecified'),
        rentPeriod || (isFr ? 'Période non précisée' : 'Period unspecified'),
        basisWord,
        ...(h && h.usedFallbackPeriod && h.fallbackPeriod && activeRentInfo.basis === 'occupied'
          ? [(isFr ? 'Certaines données peuvent dater de ' : 'Some inputs may be from ') + h.fallbackPeriod] : []),
        ...(rentStatus === 'subarea_fallback' ? [isFr ? 'Repli secteur' : 'Sub-area fallback'] : []),
        ...(rentStatus === 'cma_fallback' ? [isFr ? 'Repli RMR' : 'CMA fallback'] : [])
      ].join(' · ');
      const priceScope = h && h.dwellingValueScope;
      const priceEvidence = c.medianDwellingValue != null && priceScope
        ? S_LBL(priceScope)
        : (isFr ? 'Source ou géographie non précisée' : 'Source or geography unspecified');
      const spreadNote = hasSens && sens.rentVsBuy ? '' : (isFr
        ? 'Données insuffisantes pour comparer les coûts mensuels de location et d’achat.'
        : 'Insufficient evidence to compare monthly renting and buying costs.');
      const explainCardHtml = `
        <section class="explain-card" aria-label="${escapeHtml(L('explainTitle'))}">
          <div class="explain-head-row">
            <h2 class="explain-title">${escapeHtml(L('explainTitle'))}</h2>
            <button type="button" class="link-btn" id="guide-score">${isFr ? 'Voir le détail du score' : 'See score breakdown'}</button>
          </div>
          <p class="helper-copy explain-intro">${isFr
            ? 'Vos priorités fixent le poids de chaque catégorie sur 100 points. Les ex æquo partagent le même rang parmi les zones admissibles.'
            : 'Your priorities weight each category on a 100-point scale. Tied areas share a rank among eligible areas.'}</p>
          <div class="explain-grid">
            <div class="explain-col">
              <div class="explain-col-head">${escapeHtml(L('topStrengths'))}</div>
              <div class="explain-chip-row">
                ${drv.strengths.map((s) => `<div class="explain-chip strength"><span>${escapeHtml(fmtDim(s))} · ${isFr ? 'poids' : 'weight'} ${escapeHtml(s.weight)}</span><strong>${s.score}/100</strong></div>`).join('')}
              </div>
            </div>
            <div class="explain-col">
              <div class="explain-col-head">${escapeHtml(L('topTradeoffs'))}</div>
              <div class="explain-chip-row">
                ${drv.tradeoffs.map((t) => `<div class="explain-chip tradeoff"><span>${escapeHtml(fmtDim(t))} · ${isFr ? 'poids' : 'weight'} ${escapeHtml(t.weight)}</span><strong>${t.score}/100</strong></div>`).join('')}
              </div>
            </div>
            ${sens && sens.ratePlus1 ? `<div class="explain-col"><div class="explain-col-head">${isFr ? 'Sensibilité' : 'Sensitivity'}</div>${sensLines[0]}</div>` : ''}
          </div>
        </section>
      `;
      const spreadCardHtml = `
        <section class="explain-card spread-compact" id="guide-spread">
          <div class="explain-head-row">
            <h2 class="explain-title">${escapeHtml(L('rentVsBuyLabel'))}</h2>
            ${sens && sens.rentVsBuy && sens.rentVsBuy.priceToAnnualRent != null ? `<span class="meta-chip">${escapeHtml(L('priceToRentLabel'))}: ${sens.rentVsBuy.priceToAnnualRent}×</span>` : ''}
          </div>
          ${sens && sens.rentVsBuy
            ? `${sensLines[sens.ratePlus1 ? 1 : 0] || ''}${sens.rentVsBuy.unrecoverableMinusRent != null
                ? `<div class="sens-row"><span>${escapeHtml(L('netUnrecoverableLabel'))}</span><strong>${
                    sens.rentVsBuy.unrecoverableMinusRent >= 0
                      ? (isFr ? `${L('buyingCostsMore')} +${Math.abs(sens.rentVsBuy.unrecoverableMinusRent).toLocaleString()} $/mois` : `${L('buyingCostsMore')} +$${Math.abs(sens.rentVsBuy.unrecoverableMinusRent).toLocaleString()}/mo`)
                      : (isFr ? `${L('buyingSaves')} ${Math.abs(sens.rentVsBuy.unrecoverableMinusRent).toLocaleString()} $/mois` : `${L('buyingSaves')} $${Math.abs(sens.rentVsBuy.unrecoverableMinusRent).toLocaleString()}/mo`)
                  }</strong></div>`
                : ''}${af.rentTotalMonthly != null && af.ownTotalMonthly != null
                ? `<p class="helper-copy spread-note">${isFr
                    ? `Location ${af.rentTotalMonthly.toLocaleString()} $/mois · Achat ${af.ownTotalMonthly.toLocaleString()} $/mois (${L('cashOutlaySub').toLowerCase()}, logement et déplacements).`
                    : `Renting $${af.rentTotalMonthly.toLocaleString()}/mo · Buying $${af.ownTotalMonthly.toLocaleString()}/mo (${L('cashOutlaySub').toLowerCase()}, housing and travel).`}</p>`
                : ''}<p class="${sens.rentVsBuy.propertyMismatch ? 'spread-mismatch-note' : 'helper-copy spread-note'}">${escapeHtml(sens.rentVsBuy.propertyMismatch ? L('mismatchWarn') : L('sameTypeCaveat'))}</p><p class="helper-copy spread-note">${escapeHtml(L('equityCaveat'))}</p>`
            : `<p class="helper-copy spread-note">${spreadNote}</p>`}
        </section>
      `;
      const sourcesCardHtml = `
        <section class="explain-card sources-compact">
          <div class="explain-head-row">
            <h2 class="explain-title">${isFr ? 'Sources et limites' : 'Sources and limits'}</h2>
            <button type="button" class="link-btn" data-guide-action="method">${isFr ? 'Sources et méthode par métropole' : 'Metro sources and method'}</button>
          </div>
          <p class="helper-copy sources-line"><strong>${isFr ? 'Loyer SCHL' : 'CMHC rent'}</strong> · ${escapeHtml(rentEvidence)} · <strong>${isFr ? 'Valeur du logement' : 'Dwelling value'}</strong> · ${escapeHtml(priceEvidence)}</p>
          <p class="helper-copy sources-line">${isFr
            ? 'Les loyers de zone peuvent différer du quartier, les valeurs ne sont pas des annonces et les trajets sont des estimations (StatCan, SCHL, municipalités, écoles, transport).'
            : 'Zone rents may differ from neighbourhood rents, benchmarks are not listings, and commute times are estimates (StatCan, CMHC, municipalities, schools, transit).'}</p>
        </section>
      `;
      return { explainCardHtml, spreadCardHtml, sourcesCardHtml };
    })();

    const affordSectionHtml = af
      ? (() => {
          const isInsufficient = af.status === 'insufficient_evidence' || af.totalMonthly == null;
          const leftTxt = af.leftoverMonthly != null
            ? (af.leftoverMonthly >= 0
                ? (isFr ? `+${af.leftoverMonthly.toLocaleString()} $/mois rest.` : `+$${af.leftoverMonthly.toLocaleString()}/mo left`)
                : (isFr ? `−${Math.abs(af.leftoverMonthly).toLocaleString()} $/mois déficit` : `−$${Math.abs(af.leftoverMonthly).toLocaleString()}/mo shortfall`))
            : (isFr ? 'Total indisponible' : 'Total unavailable');
          const basisShort = af.rentBasis === 'vacant'
            ? L('basisVacant').toLowerCase()
            : af.rentBasis === 'condo'
            ? L('basisCondo').toLowerCase()
            : L('basisOccupied').toLowerCase();
          const modeTitle = af.activeIsRent
            ? (isFr ? `Location (${escapeHtml(bedLblMap[bed] || '2 ch.')} · ${escapeHtml(basisShort)})` : `Renting (${escapeHtml(bedLblMap[bed] || '2BR')} · ${escapeHtml(basisShort)})`)
            : (ctx.housingMode === 'condo' && c.medianApartmentValue != null
                ? L('buyingCondo')
                : ctx.housingMode === 'freehold' && c.medianGroundOrientedValue != null
                  ? (isFr ? 'Maison ou logement en rangée' : 'Ground-oriented home')
                  : (isFr ? 'Valeur médiane de tous les logements' : 'All-home purchase benchmark'));
          const rentCaveatKey = af.rentBasis === 'occupied'
            ? 'cmhcOccupiedCaveat'
            : af.rentBasis === 'condo'
            ? 'cmhcCondoCaveat'
            : 'cmhcAvgCaveat';
          const commLineLabel = I ? I.localizeCommuteLabel(af.commute, lang) : af.commute.label;
          const commLineVal = af.commuteMonthly != null
            ? (isFr ? `${af.commuteMonthly.toLocaleString()} $/mois` : `$${af.commuteMonthly.toLocaleString()}/mo`)
            : L('unavailable');
          const fmtMo = (v) => (isFr ? `${v.toLocaleString()} $/mois` : `$${v.toLocaleString()}/mo`);
          const fmtPrice = (v) => (isFr ? `${v.toLocaleString()} $` : `$${v.toLocaleString()}`);
          const lines = af.activeIsRent
            ? [
                [isFr ? `Loyer SCHL ${escapeHtml(bedLblMap[bed] || '2 ch.')}` : `CMHC ${escapeHtml(bedLblMap[bed] || '2BR')} rent`, af.rent.monthlyRent != null ? fmtMo(af.rent.monthlyRent) : L('suppressedNA')],
                [isFr ? 'Services et assurance loc.' : 'Utilities & tenant ins.', fmtMo(af.rent.utilities)],
                [escapeHtml(commLineLabel), commLineVal]
              ]
            : (af.ownAvailable
                ? [
                    [isFr ? 'Prix de référence' : 'Purchase benchmark', fmtPrice(af.own.price)],
                    [isFr ? `Hypothèque C+I (${af.own.cmhcPremium > 0 ? 'incl. SCHL' : '25 ans'})` : `Mortgage P&I (${af.own.cmhcPremium > 0 ? 'incl. CMHC' : '25yr'})`, fmtMo(af.own.mortgageMonthly)],
                    ...(af.own.principalMonthly != null ? [[escapeHtml(L('equityPaydownLabel')), `~${fmtMo(af.own.principalMonthly)}`]] : []),
                    ...(af.own.unrecoverableTotalMonthly != null ? [[escapeHtml(L('netUnrecoverableLabel')), `~${fmtMo(af.own.unrecoverableTotalMonthly)}`]] : []),
                    [isFr ? `Taxes foncières (${n.taxRate2026.toFixed(2)} %)` : `Property tax (${n.taxRate2026.toFixed(2)}%)`, fmtMo(af.own.propertyTaxMonthly)],
                    [af.own.isCondoOwn ? (isFr ? 'Frais de condo est.' : 'Est. condo fee') : (isFr ? 'Services et entretien' : 'Utilities & upkeep'), fmtMo(af.own.isCondoOwn ? af.own.condoFeeMonthly : af.own.utilitiesMaintMonthly)],
                    ...(af.own.isCondoOwn ? [[isFr ? 'Électricité et ass. condo' : 'Hydro & condo ins.', fmtMo(af.own.utilitiesMaintMonthly)]] : []),
                    [escapeHtml(commLineLabel), commLineVal],
                    [`<span title="${escapeHtml(L('tipOsfi'))}">${isFr ? `ABD BSIF (stress ${af.own.stressRate.toFixed(1)} %)` : `OSFI GDS (${af.own.stressRate.toFixed(1)}% stress)`}</span>`, `${af.own.gdsPct}%`]
                  ]
                : [
                    [isFr ? 'Prix de référence' : 'Purchase benchmark', L('unavailable')],
                    [escapeHtml(commLineLabel), commLineVal]
                  ]);
          const unavailMsg = I ? I.localizeUnavailableReason(af, lang) : (af.unavailableReason || 'Insufficient verified data to estimate full monthly cost.');
          const warnHtml = isInsufficient
            ? `<div class="afford-warn">${escapeHtml(unavailMsg)}</div>`
            : (!af.activeIsRent && af.own.downShortfall > 0
                ? `<div class="afford-warn">${isFr
                    ? `Mise de fonds insuffisante : minimum canadien requis de <strong>${af.own.minDown.toLocaleString()} $</strong> (${af.own.downShortfall.toLocaleString()} $ manquants).`
                    : `Down payment shortfall: requires at least <strong>$${af.own.minDown.toLocaleString()}</strong> minimum Canadian down payment ($${af.own.downShortfall.toLocaleString()} short).`}</div>`
                : (!af.activeIsRent && af.own.gdsPct > 39.0
                    ? `<div class="afford-warn">${(() => {
                        const minIncK = af.own.minQualifyingIncome ? Math.round(af.own.minQualifyingIncome / 1000).toLocaleString() : null;
                        const dp20K = af.own.twentyPctDown ? Math.round(af.own.twentyPctDown / 1000).toLocaleString() : null;
                        const extraEn = minIncK
                          ? ` Needs ~$${minIncK}k gross income at this down payment${dp20K ? ` (20% down = $${dp20K}k avoids CMHC)` : ''}.`
                          : '';
                        const extraFr = minIncK
                          ? ` Nécessite ~${minIncK} k$ de revenu brut avec cette mise de fonds${dp20K ? ` (20 % = ${dp20K} k$ évite la SCHL)` : ''}.`
                          : '';
                        return isFr
                          ? `Le ratio ABD BSIF B-20 (<strong>${af.own.gdsPct} %</strong>) dépasse la limite de 39 % au taux de résistance de ${af.own.stressRate.toFixed(1)} %.${extraFr}`
                          : `OSFI B-20 stress-test GDS (<strong>${af.own.gdsPct}%</strong>) exceeds the 39% guideline at ${af.own.stressRate.toFixed(1)}%.${extraEn}`;
                      })()}</div>`
                    : ''));
          const rentTotStr = af.rentTotalMonthly != null ? (isFr ? `~${af.rentTotalMonthly.toLocaleString()} $/mois` : `~$${af.rentTotalMonthly.toLocaleString()}/mo`) : (isFr ? 'N/D' : 'N/A');
          const ownTotStr = af.ownTotalMonthly != null ? (isFr ? `~${af.ownTotalMonthly.toLocaleString()} $/mois` : `~$${af.ownTotalMonthly.toLocaleString()}/mo`) : (isFr ? 'N/D' : 'N/A');
          const netStr = isFr ? `${af.netMonthly.toLocaleString()} $/mois` : `$${af.netMonthly.toLocaleString()}/mo`;
          return `
            <section class="afford-card" aria-label="${escapeHtml(L('monthlyCostTitle'))}">
              <div class="afford-head">
                <div>
                  <h2 class="afford-title">${escapeHtml(L('monthlyCostTitle'))} · ${modeTitle}</h2>
                  <div class="afford-sub">${af.netSharePct != null ? (isFr ? `${af.netSharePct} % du revenu net est. (${netStr} ${escapeHtml(af.province)}) · ` : `${af.netSharePct}% of est. net take-home (${netStr} ${escapeHtml(af.province)}) · `) : `${escapeHtml(L('estNetTakeHome'))} ${netStr} ${escapeHtml(af.province)} · `}<strong>${leftTxt}</strong></div>
                </div>
                <div class="afford-head-right">
                  <div class="afford-headline">${af.totalMonthly != null ? fmtMo(af.totalMonthly) : (isFr ? 'N/D' : 'N/A')}</div>
                  <span class="afford-badge ${escapeHtml(costKpiBadgeCls)}">${escapeHtml(costKpiStatus)}</span>
                </div>
              </div>
              <div class="afford-grid">
                ${lines.map(([lbl, val]) => `<div class="afford-line"><span>${lbl}</span><strong>${val}</strong></div>`).join('')}
              </div>
              ${warnHtml}
              <div class="afford-foot">
                <span>${escapeHtml(L('rentHere'))} : <strong>${rentTotStr}</strong> · ${escapeHtml(L('ownHere'))} : <strong>${ownTotStr}</strong> · ${escapeHtml(L('grossShare'))} : <strong>${af.grossSharePct != null ? af.grossSharePct + '%' : (isFr ? 'N/D' : 'N/A')}</strong></span>
                <button type="button" class="link-btn" id="dossier-budget-btn">${escapeHtml(L('adjustBudgetCta'))}</button>
              </div>
              <div class="afford-disclaimer">${escapeHtml(L(rentCaveatKey))} ${escapeHtml(L('affordDisclaimer'))}</div>
            </section>
          `;
        })()
      : '';

    const hsSectionHtml = n.highSchools && Array.isArray(n.highSchools.list) && n.highSchools.list.length > 0
      ? (() => {
          const hs = n.highSchools;
          const isScored = Boolean(hs.hasScores || hs.hasEqao);
          const subCopy = isFr
            ? (hs.hasEqao
                ? 'Ministère de l’Éducation de l’Ontario (OQRE 2024–25) — Maths 9e, TPCL 10e et valeur ajoutée socioéconomique OLS.'
                : sm.province === 'BC'
                ? 'Évaluations de diplomation de la CB (2024/25, Open Government Licence – BC) — Numératie 10e, Littératie 10e/12e.'
                : sm.province === 'AB'
                ? 'Examens de diplôme de l’Alberta (2024/25, Open Government Licence – Alberta) — moyenne, excellence et réussite.'
                : 'Répertoire officiel des écoles secondaires publiques (aucun CSV d’examens provinciaux ouvert).')
            : (hs.hasEqao
                ? 'Ontario Ministry of Education 2024–25 Final EQAO — Grade 9 Math, Grade 10 OSSLT first-attempt pass rate, and Secondary OLS socioeconomic value-add.'
                : sm.province === 'BC'
                ? 'BC Ministry of Education Graduation Assessments (2024/25, Open Government Licence – BC) — Grade 10 Numeracy, Grade 10/12 Literacy (% Proficient/Extending), and writers.'
                : sm.province === 'AB'
                ? 'Alberta Education Diploma Exams (2024/25, Open Government Licence – Alberta) — writer-weighted Exam Average %, Excellence %, Acceptable Pass %, and sittings.'
                : 'Official public secondary school directory. Open-data provincial exam CSVs are not published for this province.');
          return `
            <h2 class="section-heading">${escapeHtml(L('localNearbyHsTitle'))} (${hs.insideCount} ${isFr ? 'locales' : 'inside'} · ${hs.list.length} ${isFr ? 'affichées' : 'shown'})</h2>
            <p class="hs-section-sub">${subCopy}</p>
            <div class="hs-grid">
              ${hs.list
                .map((h) => {
                  const isFrSch = h.lang && h.lang.toLowerCase().includes('french');
                  const col4Val = sm.hasValueAdd
                    ? (h.valueAddPts != null ? `${h.valueAddPts > 0 ? '+' : ''}${h.valueAddPts}` : '—')
                    : (h.writers != null ? Number(h.writers).toLocaleString() : '—');
                  const col4Cls = sm.hasValueAdd && h.valueAddPts != null ? (h.valueAddPts >= 0 ? 'va-pos' : 'va-neg') : '';
                  return `
                    <div class="hs-card">
                      <div class="hs-card-head">
                        <h3 class="hs-name">${escapeHtml(h.name)}</h3>
                        <span class="hs-dist${h.inside ? ' inside' : ''}">${h.inside ? escapeHtml(L('inArea')) : `${h.distKm} km`}</span>
                      </div>
                      <div class="hs-badges">
                        <span class="hs-badge">${escapeHtml(h.board || 'Public')}</span>
                        ${isFrSch ? `<span class="hs-badge french">${escapeHtml(h.lang)}</span>` : ''}
                        ${h.enrolment ? `<span class="hs-badge">${Number(h.enrolment).toLocaleString()} ${escapeHtml(L('studentsLabel'))}</span>` : ''}
                      </div>
                      ${
                        isScored
                          ? `
                            <div class="hs-metrics">
                              <div class="hs-metric"><span>${escapeHtml(sm.hsCol1 || 'G9 Math')}</span><strong>${h.grade9MathPct != null ? h.grade9MathPct + '%' : '—'}</strong></div>
                              <div class="hs-metric"><span>${escapeHtml(sm.hsCol2 || 'OSSLT')}</span><strong>${h.ossltPct != null ? h.ossltPct + '%' : '—'}</strong></div>
                              <div class="hs-metric"><span>${escapeHtml(sm.hsCol3 || 'Avg')}</span><strong>${h.eqaoAvgPct != null ? h.eqaoAvgPct + '%' : '—'}</strong></div>
                              <div class="hs-metric"><span>${escapeHtml(sm.hsCol4 || 'VA pts')}</span><strong class="${col4Cls}">${col4Val}</strong></div>
                            </div>
                          `
                          : `<div class="hs-dir-note">${escapeHtml(L('directoryOnlyNote'))}</div>`
                      }
                    </div>
                  `;
                })
                .join('')}
            </div>
          `;
        })()
      : '';

    const safeWord = I && typeof I.localizeSafetyLabel === 'function'
      ? I.localizeSafetyLabel(cr.csi2025, lang)
      : `${isFr ? 'IGC' : 'CSI'} ${cr.csi2025}`;

    return `
      <div class="dossier-header">
        <div class="dossier-title-group">
          <div class="dossier-title-row">
            <h1>${escapeHtml(n.name)}</h1>
            <button type="button" class="icon-close dossier-close-btn" id="dossier-close-btn" aria-label="${escapeHtml(L('closeDetails'))}">&times;</button>
          </div>
          <div class="dossier-breadcrumbs">
            <span class="n-card-fsa">${escapeHtml(n.geoLevel)}</span>
            <span>${escapeHtml(n.subArea)}</span>
            <span>·</span>
            <span>${c.popIsCityWide ? `${escapeHtml(n.municipality)} Pop. 2025` : 'Pop. 2025'} <strong>${c.population2025.toLocaleString()}</strong> (${popGrowth >= 0 ? '+' : ''}${popGrowth}%)</span>
            <span>·</span>
            <span>${n.areaKm2.toLocaleString()} km²</span>
          </div>
          <div class="dossier-actions">
            <button type="button" class="btn ${compared ? 'btn-primary' : 'btn-subtle'}" id="dossier-compare-btn">
              ${escapeHtml(compared ? L('addedToCompare') : L('compareThisArea'))}
            </button>
            <button type="button" class="btn btn-subtle" id="dossier-workplace-btn">
              ${escapeHtml(L('setAsWorkplace'))}
            </button>
            <button type="button" class="btn btn-subtle" id="dossier-zoom-btn">
              ${escapeHtml(L('zoomMapHere'))}
            </button>
          </div>
        </div>

        <div class="dossier-score-box">
          <div class="big-score" style="background:${scoreBg}">${n.fitScore}</div>
          <div class="score-meta-col">
            <strong>${escapeHtml(bandText)} · ${n.fitScore}/100</strong>
            <span>${escapeHtml(rankText)}${rankText && ctx.metroLabel ? ` · ${escapeHtml(ctx.metroLabel)}` : ''}</span>
          </div>
        </div>
      </div>

      ${
        n.isVetoed
          ? `<div class="veto-banner" role="alert">
               <strong>${escapeHtml(L('vetoBannerTitle'))}</strong>
               ${n.vetoReasons.map((r) => `• ${escapeHtml(I ? I.localizeVetoReason(r, lang) : r)}`).join('<br />')}
             </div>`
          : ''
      }

      ${
        cr.visitorSkewFlag
          ? `<div class="visitor-banner">
               ${isFr
                 ? `<strong>Note d’achalandage diurne :</strong> ${escapeHtml(n.name)} est un pôle commercial ou central ; les taux policiers par habitant surestiment la criminalité par rapport aux quartiers résidentiels.`
                 : `<strong>Daytime Footfall Note:</strong> ${escapeHtml(n.name)} is a major commercial or downtown hub; per-resident police rates appear higher than in quiet residential neighbourhoods.`}
             </div>`
          : ''
      }

      <div class="kpi-strip kpi-strip-4">
        <div class="kpi-tile">
          <div class="kpi-label">${escapeHtml(L('kpiMonthlyCost'))}</div>
          <div class="kpi-value">${costKpiVal}</div>
          <div class="kpi-sub"><span class="budget-pill ${escapeHtml(costKpiBadgeCls)}">${escapeHtml(costKpiStatus)}</span></div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">${commuteKpiLabel}</div>
          <div class="kpi-value">${commuteKpiVal}</div>
          <div class="kpi-sub">${commuteKpiSub}</div>
        </div>
        <div class="kpi-tile" title="${escapeHtml(L('tipCsi'))}">
          <div class="kpi-label">${escapeHtml(L('safetyLabel'))}</div>
          <div class="kpi-value">${escapeHtml(safeWord)}</div>
          <div class="kpi-sub">${isFr ? 'IGC' : 'CSI'} ${cr.csi2025} · ${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% ${isFr ? '1 an' : 'YoY'}</div>
        </div>
        <div class="kpi-tile" title="${escapeHtml(L('tipEqao'))}">
          <div class="kpi-label">${escapeHtml(L('kpiSchools'))}</div>
          <div class="kpi-value">${schoolKpiVal}</div>
          <div class="kpi-sub">${schoolKpiSub}</div>
        </div>
      </div>

      <div class="dossier-tabs" role="tablist" aria-label="Area details sections">
        <button type="button" class="dtab-btn${activeTab === 'overview' ? ' active' : ''}" role="tab" aria-selected="${activeTab === 'overview'}" data-dtab="overview">${escapeHtml(L('dtabSummary'))}</button>
        <button type="button" class="dtab-btn${activeTab === 'scores' ? ' active' : ''}" role="tab" aria-selected="${activeTab === 'scores'}" data-dtab="scores">${escapeHtml(L('dtabFullData'))}</button>
      </div>

      <div class="dossier-tab-panel" data-dtab-panel="overview"${activeTab !== 'overview' ? ' hidden' : ''}>
        ${affordSectionHtml}
        ${explainSectionHtml.explainCardHtml}
        ${explainSectionHtml.spreadCardHtml}
        ${explainSectionHtml.sourcesCardHtml}
      </div>

      <div class="dossier-tab-panel" data-dtab-panel="scores"${activeTab !== 'scores' ? ' hidden' : ''}>
        <div class="mix-bar-wrap">
          <div class="mix-head">
            <span><strong>${isFr ? 'Parc résidentiel 2021 (type structural) :' : '2021 Structural Dwelling Mix:'}</strong> ${c.freeholdPct}% ${isFr ? 'Maison/rangée' : 'Ground-Oriented'} · ${c.apartmentPct}% ${isFr ? 'Immeubles' : 'Multi-Unit Apt'} (${c.highrisePct}% ${isFr ? 'tours' : 'High-Rise'})</span>
            <span style="color:var(--ink-secondary)">${escapeHtml(stockNote)}</span>
          </div>
          <div class="mix-track" aria-hidden="true">
            <div class="mix-freehold" style="width:${c.freeholdPct}%"></div>
            <div class="mix-condo" style="width:${c.apartmentPct}%"></div>
          </div>
        </div>

        <h2 class="section-heading">${escapeHtml(L('breakdownTitle'))}</h2>
        <div class="dimensions-grid">
          ${ctx.dimensions
            .map((d) => {
              const val = n.dimScores[d.id];
              const pct = n.dimPercentiles[d.id];
              const w = ctx.weights[d.id];
              const col = S.scoreColor(val);
              const facts = buildDimensionFacts(d.id, n, ctx);
              const ev = n.housing && n.housing.evidence;
              const rawConf = n.dataPrecision && n.dataPrecision.housingConfidence;
              const confLbl = I ? I.localizeConfidence(rawConf, lang) : rawConf;
              const confTitle = ev
                ? (isFr
                    ? `Revenu : ${S_LBL(ev.income)} · Loyer : ${S_LBL(ev.rent)} · Prix : ${S_LBL(ev.price)}`
                    : `Income: ${S_LBL(ev.income)} · Rent: ${S_LBL(ev.rent)} · Price: ${S_LBL(ev.price)}`)
                : `Housing data precision`;
              const dimLabel = I ? I.localizeDimensionLabel(d, lang) : d.label;
              const dimRes = I ? I.localizeDimensionResolution(d, lang) : d.resolution;
              return `
                <div class="dim-card">
                  <div class="dim-top">
                    <span class="dim-name">${escapeHtml(dimLabel)} ${w === 0 ? `<span style="color:var(--ink-muted);font-weight:500">(${escapeHtml(L('ignoredTag'))})</span>` : ''}${
                      d.id === 'housing' && rawConf
                        ? ` <span class="conf-badge conf-${escapeHtml(rawConf)}" title="${escapeHtml(confTitle)}">${escapeHtml(confLbl)}</span>`
                        : ''
                    }</span>
                    <span class="res-badge">${escapeHtml(dimRes)}</span>
                  </div>
                  <div class="dim-bar-row">
                    <div class="dim-bar-track">
                      <div class="dim-bar-fill" style="width:${val}%;background:${col}"></div>
                    </div>
                    <div class="dim-nums">
                      <strong>${val}</strong><span>/100 · P${pct}</span>
                    </div>
                  </div>
                  <ul class="dim-facts">
                    ${facts.map((f) => `<li>${f}</li>`).join('')}
                  </ul>
                </div>
              `;
            })
            .join('')}
        </div>

        ${hsSectionHtml}
        <h2 class="section-heading">${escapeHtml(L('contextTitle'))}</h2>
        <div class="reality-grid">
          <div class="reality-card" title="${escapeHtml(L('tipAqhi'))}">
            <strong>${escapeHtml(L('kpiAqhi'))}</strong>
            ${aq ? `${isFr ? 'CAS' : 'AQHI'} <strong>${aq.aqhi}</strong> · ${escapeHtml(aq.name)}` : `${escapeHtml(L('liveFeed'))} (api.weather.gc.ca)`}
          </div>
          <div class="reality-card${cl.flightPathFlag ? ' flagged' : ''}">
            <strong>${escapeHtml(L('airportProxyTitle'))}</strong>
            ${escapeHtml(cl.flightPath)}<br /><span style="font-size:11px;opacity:0.8">${escapeHtml(L('airportProxyDisclaimer'))}</span>
          </div>
          <div class="reality-card">
            <strong>${escapeHtml(L('ecccWinterTitle'))}</strong>
            ${isFr ? `Moy. janv. ${cl.janMeanC} °C · ${cl.janSnowDays} j neige/janv.` : `Jan mean ${cl.janMeanC}°C · ${cl.janSnowDays} snow days/Jan`} (${escapeHtml(cl.stationName)})
          </div>
          <div class="reality-card">
            <strong>${isFr ? `Loyer SCHL ${escapeHtml(bedLblMap[bed] || '2 ch.')} (${activeRentInfo.basis === 'vacant' ? 'demandé' : activeRentInfo.basis === 'condo' ? 'condo' : 'occupé'}, ${escapeHtml((h && h.rentPeriod) || 'Oct 2026')})` : `${escapeHtml((h && h.rentPeriod) || 'Oct 2026')} CMHC ${escapeHtml(bedLblMap[bed] || '2BR')} Rent (${activeRentInfo.basis === 'vacant' ? 'asking' : activeRentInfo.basis === 'condo' ? 'condo' : 'occupied'})`}</strong>
            ${activeRent ? (isFr ? `${activeRent.toLocaleString()} $/mois` : '$' + activeRent.toLocaleString() + '/mo') : (isFr ? 'N/D' : 'N/A')}${h && h.rentZone ? ` · ${escapeHtml(h.rentZone)}` : ''}
          </div>
          <div class="reality-card">
            <strong>${escapeHtml(L('acuteHospitalTitle'))}</strong>
            ${escapeHtml(n.civic.nearestHospital)} (~${n.civic.hospitalDistKm} km)
          </div>
          <div class="reality-card">
            <strong>${escapeHtml(L('kpiTax'))}</strong>
            ${n.taxRate2026.toFixed(3)}% (${escapeHtml(n.municipality)} ${escapeHtml(L('residentialRate'))})
          </div>
        </div>
      </div>
    `;
  }

  function renderCompareTableHtml(items, ctx) {
    const { I, lang, isFr, L, S_LBL } = i18nHelper(ctx);
    if (!items || items.length < 2) {
      return `<p class="helper-copy">${escapeHtml(L('compareEmpty'))}</p>`;
    }

    function winnerIdx(values, lowerIsBetter = false, minGap = 3) {
      if (values.some((v) => v == null)) return -1;
      const sorted = values
        .map((v, idx) => ({ v, idx }))
        .sort((a, b) => (lowerIsBetter ? a.v - b.v : b.v - a.v));
      if (Math.abs(sorted[0].v - sorted[1].v) < minGap) return -1;
      return sorted[0].idx;
    }

    const anc = ctx.activeCommuteAnchor || { id: 'union', short: 'Downtown' };
    const sm = ctx.schoolMetrics || { province: 'ON', elemLabel: 'Elementary EQAO (Gr. 3/6)', hsLabel: 'High School EQAO (Gr. 9 Math & OSSLT)' };
    const metroSet = new Set(items.map((n) => n._metroId || ctx.metroId || 'gta'));
    const isCrossMetro = metroSet.size > 1;
    const provSet = new Set(items.map((n) => (n._schoolMetrics && n._schoolMetrics.province) || n._province || sm.province || 'ON'));
    const isCrossProvince = provSet.size > 1;
    const commuteRowLabel = isCrossMetro
      ? L('cmpCommuteCross')
      : (isFr
          ? (anc.id === 'union' ? `Trajet vers ${anc.short}` : `Trajet vers ${anc.short} (est.)`)
          : (anc.id === 'union' ? `Commute to ${anc.short}` : `Commute to ${anc.short} (est.)`));
    const bedLbl = (isFr
      ? { studio: 'Studio', '1br': '1 ch.', '2br': '2 ch.', '3br': '3 ch.+' }
      : { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' })[ctx.rentBedrooms || '2br'] || (isFr ? '2 ch.' : '2BR');
    const rentPeriod = (items[0] && items[0].housing && items[0].housing.rentPeriod) || 'Oct 2026';

    const rows = [
      {
        label: L('cmpFitScore'),
        fmt: (n) => {
          const pctLabel = isCrossMetro && n._metroLabel ? `${escapeHtml(n._metroLabel)} P${n.gtaPercentile}` : `P${n.gtaPercentile}`;
          return `<strong>${n.fitScore}/100</strong> (${pctLabel})${n.isVetoed ? `<br><span style="color:var(--maple)">${escapeHtml(L('vetoedTag'))}</span>` : ''}`;
        },
        win: winnerIdx(items.map((n) => n.fitScore), false, 3)
      },
      {
        label: L('cmpMonthlyCost'),
        fmt: (n) => {
          const af = n.affordability;
          if (!af) return isFr ? 'N/D' : 'N/A';
          if (af.totalMonthly == null) {
            const rsn = I ? I.localizeUnavailableReason(af, lang) : (af.unavailableReason || 'Missing rent/price/route');
            return `<strong>${escapeHtml(L('statusInsufficient'))}</strong><br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml(rsn)}</span>`;
          }
          const rentStr = af.rentTotalMonthly != null ? (isFr ? `${af.rentTotalMonthly.toLocaleString()} $` : `$${af.rentTotalMonthly.toLocaleString()}`) : (isFr ? 'N/D' : 'N/A');
          const ownStr = af.ownTotalMonthly != null ? (isFr ? `${af.ownTotalMonthly.toLocaleString()} $` : `$${af.ownTotalMonthly.toLocaleString()}`) : (isFr ? 'N/D' : 'N/A');
          const netLine = isCrossMetro
            ? `<br><span style="color:var(--ink-muted);font-size:11.5px">Net ${isFr ? af.netMonthly.toLocaleString() + ' $/mois' : '$' + af.netMonthly.toLocaleString() + '/mo'} (${escapeHtml(af.province)}) · ${af.leftoverMonthly >= 0 ? '+' : '−'}${isFr ? Math.abs(af.leftoverMonthly).toLocaleString() + ' $' : '$' + Math.abs(af.leftoverMonthly).toLocaleString()} ${escapeHtml(L('leftShort'))}</span>`
            : '';
          return `<strong>${isFr ? af.totalMonthly.toLocaleString() + ' $/mois' : '$' + af.totalMonthly.toLocaleString() + '/mo'}</strong> (${af.netSharePct}% net)<br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml(L('rentShort'))} ${rentStr} · ${escapeHtml(L('ownShort'))} ${ownStr}</span>${netLine}`;
        },
        win: winnerIdx(items.map((n) => (n.affordability && n.affordability.totalMonthly != null ? n.affordability.totalMonthly : null)), true, 150)
      },
      {
        label: L('cmpScalePop'),
        fmt: (n) => `${escapeHtml(n.geoLevel)} · ${n.census.population2025.toLocaleString()} (${n.areaKm2} km²)`,
        win: -1
      },
      {
        label: L('cmpTaxRate'),
        fmt: (n) => `<strong>${n.taxRate2026.toFixed(3)}%</strong>`,
        win: winnerIdx(items.map((n) => n.taxRate2026), true, 0.05)
      },
      {
        label: L('cmpIncomeStress'),
        fmt: (n) => {
          const h = n.housing || null;
          const scope = h && h.incomeScope === 'census_tract'
            ? ` (${isFr ? 'SR' : 'CT'}, ${h.ctCount})`
            : (h && h.incomeScope === 'municipality' ? (isFr ? ' (ville)' : ' (citywide)') : '');
          const inc = n.census.medianIncome ? (isFr ? `${n.census.medianIncome.toLocaleString()} $` : `$${n.census.medianIncome.toLocaleString()}`) : (isFr ? 'N/D' : 'N/A');
          return `${inc}${scope}<br><span style="color:var(--ink-muted);font-size:11.5px">${n.census.renterStressPct ?? '—'}% ${escapeHtml(L('renterWord'))} · ${n.census.ownerStressPct ?? '—'}% ${escapeHtml(L('ownerWord'))} ≥30%</span>`;
        },
        win: winnerIdx(items.map((n) => n.census.renterStressPct), true, 3)
      },
      {
        label: (() => {
          const rb = ctx.rentBasis || 'vacant';
          const rbTag = rb === 'vacant'
            ? (isFr ? 'demandé' : 'asking')
            : rb === 'condo'
            ? 'condo'
            : (isFr ? 'occupé' : 'occupied');
          return isFr ? `Loyer SCHL ${rentPeriod} (${bedLbl} · ${rbTag})` : `CMHC ${rentPeriod} ${bedLbl} Rent (${rbTag})`;
        })(),
        fmt: (n) => {
          const h = n.housing || null;
          const Scoring = global.CanliveScoring;
          const rb = ctx.rentBasis || 'vacant';
          const info = Scoring && typeof Scoring.resolveActiveRentInfo === 'function'
            ? Scoring.resolveActiveRentInfo(n, ctx.rentBedrooms || '2br', rb)
            : { rent: (h && h.rents ? h.rents.br2 : n.census.cmhcRent2Br2025), status: 'observed' };
          const rent = info.rent;
          const vac = h && h.vacancyPct != null ? ` · ${h.vacancyPct}% ${isFr ? 'inocc.' : 'vac.'}` : '';
          return `<strong>${rent != null ? (isFr ? `${rent.toLocaleString()} $/mois` : `$${rent.toLocaleString()}/mo`) : escapeHtml(L('suppressedNA'))}</strong>${vac}<br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml((h && h.rentZone) || (isFr ? 'Régional' : 'Regional'))}</span>`;
        },
        win: winnerIdx(items.map((n) => {
          const Scoring = global.CanliveScoring;
          const rb = ctx.rentBasis || 'vacant';
          return Scoring && typeof Scoring.resolveActiveRent === 'function'
            ? Scoring.resolveActiveRent(n, ctx.rentBedrooms || '2br', rb)
            : null;
        }), true, 50)
      },
      {
        label: L('cmpValuePi'),
        fmt: (n) => {
          const scope = n.housing && n.housing.dwellingValueScope ? ` (${escapeHtml(S_LBL(n.housing.dwellingValueScope))})` : '';
          const val = n.census.medianDwellingValue ? (isFr ? `${n.census.medianDwellingValue.toLocaleString()} $` : `$${n.census.medianDwellingValue.toLocaleString()}`) : (isFr ? 'N/D' : 'N/A');
          return `<strong>${val}</strong>${scope}<br><span style="color:var(--ink-muted);font-size:11.5px">${isFr ? 'Prix/Revenu' : 'Price/Income'}: ${n.census.priceToIncome ?? '—'}×</span>`;
        },
        win: winnerIdx(items.map((n) => n.census.medianDwellingValue), true, 40000)
      },
      {
        label: L('cmpTenureConf'),
        fmt: (n) => {
          const c = n.census;
          const conf = (n.housing && n.housing.confidence) || 'low';
          const confLbl = I ? I.localizeConfidence(conf, lang) : conf;
          const tStr = c.ownerPct != null ? `${c.ownerPct}% ${L('ownerWord')} / ${c.renterPct}% ${L('renterWord')}` : (isFr ? 'N/D' : 'N/A');
          const cStr = c.condoPct != null ? `Condo ${c.condoPct}%` : `Condo ${isFr ? 'N/D' : 'N/A'}`;
          return `${tStr}<br><span style="color:var(--ink-muted);font-size:11.5px">${cStr} · <span class="conf-badge conf-${escapeHtml(conf)}">${escapeHtml(confLbl)}</span></span>`;
        },
        win: -1
      },
      {
        label: L('cmpStructural'),
        fmt: (n) => isFr
          ? `${n.census.freeholdPct} % maison/rangée / ${n.census.apartmentPct} % app. (${n.census.highrisePct} % tours)`
          : `${n.census.freeholdPct}% Ground-Oriented / ${n.census.apartmentPct}% Apt (${n.census.highrisePct}% high-rise)`,
        win: -1
      },
      {
        label: commuteRowLabel,
        fmt: (n) => {
          const cm = n.commute;
          if (cm && cm.status === 'no_transit_route') {
            return `<strong>${escapeHtml(L('noTransitRoute'))}</strong><br><span style="color:var(--ink-muted);font-size:11.5px">${isFr ? 'Aucun GTFS pointe ≤150m' : 'No AM-peak GTFS ≤150m'}${cm.driveMins != null ? ` · ${escapeHtml(L('driveWord'))} ${cm.driveMins}m` : ''}</span>`;
          }
          const mins = cm ? cm.mins : n.transit.doorToUnionMins;
          const destNote = isCrossMetro && cm && cm.anchorShort ? ` ${isFr ? 'vers' : 'to'} ${escapeHtml(cm.anchorShort)}` : '';
          const sub = cm && cm.method === 'osm_road_network'
            ? `OSM ${cm.driveKm} km${cm.transitMins != null ? ` · ${isFr ? 'TC' : 'Transit'} ${cm.transitMins}m` : ''}`
            : cm && cm.method === 'gtfs_timetable'
            ? `${cm.agencies && cm.agencies.length ? escapeHtml(cm.agencies.join('+')) + ' · ' : ''}${cm.driveMins != null ? `${escapeHtml(L('driveWord'))} ${cm.driveMins}m` : escapeHtml(n.transit.nearestStation)}`
            : cm && cm.method === 'straight_line_heuristic'
            ? `~${cm.distKm} km ${isFr ? 'est. heuristique' : 'heuristic est.'}`
            : `${escapeHtml(n.transit.nearestStation)} (${n.transit.stationDistKm} km)`;
          return `<strong>${mins != null ? mins + ' min' : (isFr ? 'N/D' : 'N/A')}</strong>${destNote}<br><span style="color:var(--ink-muted);font-size:11.5px">${sub}</span>`;
        },
        win: winnerIdx(items.map((n) => (n.commute ? (n.commute.status === 'no_transit_route' ? null : n.commute.mins) : n.transit.doorToUnionMins)), true, 4)
      },
      {
        label: L('cmpCrime'),
        fmt: (n) => `<strong>${n.crime.csi2025}</strong> (${n.crime.yoyChangePct > 0 ? '+' : ''}${n.crime.yoyChangePct}% ${isFr ? 'sur 1 an' : 'YoY'})<br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml(n.crime.sourceLevel)}</span>`,
        win: winnerIdx(items.map((n) => n.crime.csi2025), true, 4)
      },
      {
        label: isCrossProvince ? L('cmpElemExam') : sm.elemLabel,
        fmt: (n) => {
          const sc = n.schools;
          const itemSm = n._schoolMetrics || sm;
          const sysTag = isCrossProvince
            ? `<br><span style="color:var(--ink-muted);font-size:11px">${escapeHtml(itemSm.province === 'BC' ? 'BC FSA' : itemSm.province === 'AB' ? 'AB PAT' : itemSm.province === 'ON' ? 'ON EQAO' : (isFr ? 'Sans CSV ouvert' : 'No open CSV'))}</span>`
            : '';
          if (sc.eqaoAvgPct == null) return `${isFr ? 'N/D' : 'N/A'}${sysTag}`;
          if (sc.valueAddPts != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (${sc.valueAddPts > 0 ? '+' : ''}${sc.valueAddPts} VA)${sysTag}`;
          }
          if (sc.fsaAvgScore != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (${isFr ? 'éch.' : 'scale'} ${sc.fsaAvgScore})${sysTag}`;
          }
          if (sc.patExcPct != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (${sc.patExcPct}% exc.)${sysTag}`;
          }
          return `<strong>${sc.eqaoAvgPct}%</strong>${sysTag}`;
        },
        win: isCrossProvince ? -1 : winnerIdx(items.map((n) => n.schools.eqaoAvgPct), false, 3)
      },
      {
        label: isCrossProvince ? L('cmpHsExam') : sm.hsLabel,
        fmt: (n) => {
          const hs = n.highSchools;
          const itemSm = n._schoolMetrics || sm;
          if (!hs) return '—';
          if ((hs.hasEqao || hs.hasScores) && hs.eqaoAvgPct != null) {
            if (itemSm.province === 'BC') {
              const n10 = hs.grade9MathPct != null ? hs.grade9MathPct + '%' : '—';
              const lit = hs.ossltPct != null ? hs.ossltPct + '%' : '—';
              return `<strong>${hs.eqaoAvgPct}%</strong> Prof.+<br><span style="color:var(--ink-muted);font-size:11.5px">${isCrossProvince ? 'BC Grad · ' : ''}Num 10 ${n10} · Lit ${lit}</span>`;
            }
            if (itemSm.province === 'AB') {
              const avg = hs.grade9MathPct != null ? hs.grade9MathPct + '%' : '—';
              const exc = hs.ossltPct != null ? hs.ossltPct + '%' : '—';
              return `<strong>${hs.eqaoAvgPct}%</strong> Pass<br><span style="color:var(--ink-muted);font-size:11.5px">${isCrossProvince ? 'AB Diploma · ' : ''}${isFr ? 'Moy.' : 'Avg'} ${avg} · Exc ${exc}</span>`;
            }
            const va = hs.valueAddPts != null ? (hs.valueAddPts > 0 ? '+' : '') + hs.valueAddPts + ' VA' : '—';
            const g9 = hs.grade9MathPct != null ? hs.grade9MathPct + '%' : '—';
            const os = hs.ossltPct != null ? hs.ossltPct + '%' : '—';
            return `<strong>${hs.eqaoAvgPct}%</strong> (${va})<br><span style="color:var(--ink-muted);font-size:11.5px">${isCrossProvince ? 'ON EQAO · ' : ''}G9 Math ${g9} · OSSLT ${os}</span>`;
          }
          return `${hs.insideCount} ${isFr ? 'locales' : 'inside'} · min. ${hs.nearestDistKm} km<br><span style="color:var(--ink-muted);font-size:11.5px">${isFr ? 'Répertoire seulement' : 'Directory only'}</span>`;
        },
        win: isCrossProvince ? -1 : winnerIdx(items.map((n) => (n.highSchools && (n.highSchools.hasEqao || n.highSchools.hasScores) ? n.highSchools.eqaoAvgPct : null)), false, 3)
      },
      {
        label: L('cmpParks'),
        fmt: (n) => n.green.publicParkPct != null
          ? `<strong>${n.green.publicParkPct}%</strong> (${n.green.publicParkHa.toLocaleString()} ha)`
          : `<span style="color:var(--ink-muted)">${escapeHtml(L('pendingGisNeutral'))}</span>`,
        win: winnerIdx(items.map((n) => n.green.publicParkPct), false, 3)
      },
      {
        label: L('cmpAmenities'),
        fmt: (n) => {
          const am = n.amenities;
          if (!am) return `<span style="color:var(--ink-muted)">${isFr ? 'N/D' : 'N/A'}</span>`;
          const grTxt = am.grocery != null ? `${escapeHtml(L('groceryWord'))} ${am.grocery}` : `${escapeHtml(L('groceryWord'))} —`;
          const phTxt = am.pharmacy != null ? `${escapeHtml(L('pharmacyWord'))} ${am.pharmacy}` : `${escapeHtml(L('pharmacyWord'))} —`;
          return `<strong>${am.walkAccessScore}/100</strong><br><span style="color:var(--ink-muted);font-size:11.5px">${grTxt} · ${phTxt} · ${am.amenityDensePct}% ${isFr ? 'denses' : 'amenity-dense'}</span>`;
        },
        win: winnerIdx(items.map((n) => (n.amenities ? n.amenities.walkAccessScore : null)), false, 4)
      },
      {
        label: L('cmpWinterHosp'),
        fmt: (n) => `${n.climate.janMeanC}°C ${isFr ? 'janv.' : 'Jan'} · ${escapeHtml(L('hospitalWord'))} ${n.civic.hospitalDistKm} km`,
        win: winnerIdx(items.map((n) => n.civic.hospitalDistKm), true, 1.5)
      }
    ];

    const compareBasis = ctx.compareBasis || 'downtown';
    const basisControlsHtml = isCrossMetro
      ? `<div class="compare-basis-bar">
           <span class="compare-basis-label">${escapeHtml(L('compareBasisLabel'))}</span>
           <div class="segmented-ctrl" role="group" aria-label="Cross-metro comparison basis">
             <button type="button" class="seg-btn${compareBasis === 'downtown' ? ' active' : ''}" data-compare-basis="downtown">${escapeHtml(L('basisDowntown'))}</button>
             <button type="button" class="seg-btn${compareBasis === 'remote' ? ' active' : ''}" data-compare-basis="remote">${escapeHtml(L('basisRemote'))}</button>
             <button type="button" class="seg-btn${compareBasis === 'custom' ? ' active' : ''}" data-compare-basis="custom">${escapeHtml(L('basisCustom'))}</button>
           </div>
         </div>`
      : '';

    const crossNotice = isCrossMetro
      ? `<div class="visitor-banner" style="margin-bottom:12px">
           ${isFr
             ? `<strong>${escapeHtml(L('crossMetroTitle'))} :</strong> Les indices ancrés (0–100) et coûts mensuels utilisent les tranches fiscales 2026, les loyers SCHL oct. 2026 et les itinéraires propres à chaque métropole.${
                 isCrossProvince
                   ? ' Comme les examens provinciaux (OQRE ON, FSA/Grad CB, PAT/Diploma AB) mesurent des normes distinctes, la mise en évidence du meilleur résultat est désactivée.'
                   : ''
               }`
             : `<strong>${escapeHtml(L('crossMetroTitle'))}:</strong> Match Scores (0–100) and monthly costs use each area's own provincial 2026 tax brackets, CMHC Oct 2026 zone rents, and metro routing bundle.${
                 isCrossProvince
                   ? ' Because provincial school exams (ON EQAO, BC FSA/Grad, AB PAT/Diploma) measure different standards, winner highlights are disabled on exam rows.'
                   : ''
               }`}
           ${basisControlsHtml}
         </div>`
      : '';

    return `
      ${crossNotice}
      <div style="overflow-x:auto">
        <table class="compare-table">
          <thead>
            <tr>
              <th>${escapeHtml(L('metricHeader'))}</th>
              ${items
                .map(
                  (n) => `
                  <th>
                    ${isCrossMetro && n._metroLabel ? `<span class="compare-metro-pill">${escapeHtml(n._metroLabel)} · ${escapeHtml(n._province || '')}</span><br />` : ''}
                    <strong>${escapeHtml(n.name)}</strong><br />
                    <span style="font-size:12px;color:var(--ink-muted)">${escapeHtml(n.region)} · ${escapeHtml(n.geoLevel)}</span><br />
                    <button type="button" class="compare-remove" data-remove-compare="${escapeHtml(n._compareKey || n.id)}">${escapeHtml(L('removeBtn'))}</button>
                  </th>
                `
                )
                .join('')}
            </tr>
          </thead>
          <tbody>
            ${rows
              .map(
                (r) => `
                <tr>
                  <th>${escapeHtml(r.label)}</th>
                  ${items
                    .map((n, idx) => `<td class="${r.win === idx ? 'compare-win' : ''}">${r.fmt(n)}</td>`)
                    .join('')}
                </tr>
              `
              )
              .join('')}
          </tbody>
        </table>
      </div>
    `;
  }

  global.CanliveRenderers = {
    escapeHtml,
    buildDimensionFacts,
    renderListHtml,
    renderDossierHtml,
    renderCompareTableHtml
  };
})(window);
