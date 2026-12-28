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

  function buildDimensionFacts(dimId, n, ctx) {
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
        const bedLabels = { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' };
        const bedKeys = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' };
        const modeNotes = {
          all: 'Balanced (tax 25%, owner stress 20%, renter stress 20%, value 15%, CMHC rent 12%, price/income 8%)',
          rent: `Renting (renter stress 35%, CMHC ${bedLabels[bed] || '2BR'} rent 35%, renter share 20%, vacancy 10%)`,
          condo: 'Condo (condo/owner-apt share 22%, tax 22%, condo price/income 20%, owner stress 18%, apt value 18%)',
          freehold: 'Freehold (owner ground-oriented share 26%, tax 22%, house price/income 20%, owner stress 16%, house value 16%)'
        };
        const refVal = c.medianDwellingValue || 750000;
        const refValLbl = c.medianDwellingValue ? `$${Math.round(refVal / 1000).toLocaleString()}k benchmark` : '$750k assessed';
        const lines = [
          `Mode: <strong>${modeNotes[housingMode] || modeNotes.all}</strong>`,
          `2026 residential tax rate: <strong>${n.taxRate2026.toFixed(3)}%</strong> (~$${Math.round((n.taxRate2026 / 100) * refVal).toLocaleString()}/yr on ${refValLbl})`
        ];
        const incScope = h && h.incomeScope === 'census_tract'
          ? `2021 CT avg, ${h.ctCount} tract${h.ctCount === 1 ? '' : 's'}`
          : (h && h.incomeScope === 'neighbourhood' ? 'neighbourhood' : escapeHtml(n.municipality));
        const atTxt = c.afterTaxIncome ? ` · After-tax: <strong>$${c.afterTaxIncome.toLocaleString()}</strong>` : '';
        lines.push(`Median household income (${incScope}): <strong>${c.medianIncome ? '$' + c.medianIncome.toLocaleString() : 'N/A'}</strong>${atTxt}`);
        lines.push(`Shelter stress (≥30%): <strong>${c.renterStressPct ?? '—'}%</strong> renters, <strong>${c.ownerStressPct ?? '—'}%</strong> owners`);

        if (h && h.rents) {
          const bKey = bedKeys[bed] || 'br2';
          const actRent = h.rents[bKey] != null ? h.rents[bKey] : null;
          const actSt = (h.rentStatus && h.rentStatus[bKey]) || (actRent != null ? 'observed' : 'unavailable');
          const actQ = h.rentQuality && h.rentQuality[bKey] ? ` (quality ${h.rentQuality[bKey]})` : '';
          const vacTxt = h.vacancyPct != null ? ` · Vacancy <strong>${h.vacancyPct}%</strong>` : '';
          const zoneSummary = Array.isArray(h.rentZones) && h.rentZones.length > 1
            ? h.rentZones.map((z) => `${escapeHtml(z.zone)} (${Math.round(z.weight * 100)}%)`).join(' + ')
            : escapeHtml(h.rentZone);
          const rentDisp = actRent != null
            ? `<strong>$${actRent.toLocaleString()}/mo</strong>${actQ}${actSt === 'cma_fallback' ? ' <em>(CMA fallback)</em>' : ''}`
            : '<strong>Unavailable (CMHC suppressed)</strong>';
          lines.push(`CMHC ${escapeHtml(h.rentPeriod || 'Oct 2026')} <strong>${zoneSummary}</strong>: ${bedLabels[bed] || '2BR'} ${rentDisp}${vacTxt}`);
          const parts = ['studio', 'br1', 'br2', 'br3']
            .map((k, idx) => h.rents[k] != null ? `${['Studio', '1BR', '2BR', '3BR+'][idx]} $${h.rents[k].toLocaleString()}` : `${['Studio', '1BR', '2BR', '3BR+'][idx]} N/A`);
          lines.push(`All unit rents: <strong>${parts.join(' · ')}</strong>`);
          if (h.condoRents && h.condoRents.br2) {
            lines.push(`Rental condo apt avg (${escapeHtml(h.rentPeriod || 'Oct 2026')} sub-area): 2BR <strong>$${h.condoRents.br2.toLocaleString()}/mo</strong>${h.condoRents.br1 ? ` · 1BR $${h.condoRents.br1.toLocaleString()}/mo` : ''}`);
          }
        } else if (c.cmhcRent2Br2025) {
          lines.push(`CMHC regional 2BR avg rent: <strong>$${c.cmhcRent2Br2025.toLocaleString()}/mo</strong>`);
        }

        if (c.medianDwellingValue) {
          const vScope = h && h.dwellingValueScope ? ` (${escapeHtml(h.dwellingValueScope)})` : '';
          const ptiTxt = c.priceToIncome != null ? ` · Price/Income <strong>${c.priceToIncome}×</strong>` : '';
          lines.push(`Owner-estimated median value${vScope}: <strong>$${c.medianDwellingValue.toLocaleString()}</strong>${ptiTxt}`);
          if (c.medianGroundOrientedValue || c.medianApartmentValue) {
            const sub = [];
            if (c.medianGroundOrientedValue) sub.push(`House $${c.medianGroundOrientedValue.toLocaleString()}`);
            if (c.medianApartmentValue) sub.push(`Apt/Condo $${c.medianApartmentValue.toLocaleString()}`);
            lines.push(`Value by structure: <strong>${sub.join(' · ')}</strong>`);
          }
        }
        if (c.ownerPct != null && c.renterPct != null) {
          const tScope = h && h.tenureScope ? ` (${escapeHtml(h.tenureScope)})` : '';
          const cndTxt = c.condoPct != null ? ` · Condo: <strong>${c.condoPct}%</strong> (${escapeHtml((h && h.condoScope) || 'cma')})` : '';
          lines.push(`Tenure${tScope}: <strong>${c.ownerPct}%</strong> owner / <strong>${c.renterPct}%</strong> renter${cndTxt}`);
        }
        if (c.medianRent2021) {
          lines.push(`2021 Census median rent (historical context, not scored): <strong>$${c.medianRent2021.toLocaleString()}/mo</strong>`);
        }
        return lines;
      }
      case 'transit': {
        const cm = n.commute;
        const lines = [];
        if (cm && (cm.transitMins != null || cm.driveMins != null) && (cm.method === 'gtfs_timetable' || cm.method === 'osm_road_network')) {
          if (cm.transitMins != null) {
            const txTxt = cm.transfers === 0 ? 'direct' : `${cm.transfers} transfer${cm.transfers === 1 ? '' : 's'}`;
            const agTxt = cm.agencies && cm.agencies.length > 0 ? cm.agencies.join(' + ') : 'GTFS';
            lines.push(`Morning-peak GTFS transit to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.transitMins} min</strong> (${txTxt} · ${escapeHtml(agTxt)})`);
          } else {
            lines.push(`Morning-peak GTFS transit to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>No scheduled route ≤ 150 min</strong>`);
          }
          if (cm.driveMins != null) {
            lines.push(`OSM road-network driving to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.driveMins} min peak</strong> (${cm.driveFreeFlowMins}m free-flow · ${cm.driveKm} km road)`);
          }
        } else if (cm && cm.method === 'straight_line_heuristic') {
          lines.push(`<strong>Heuristic estimate (non-timetable)</strong> to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.mins} min</strong> (~${cm.distKm} km direct; blended road/rail speed approximation)`);
        } else if (cm && cm.method === 'station_estimate') {
          lines.push(`Estimated commute to <strong>${escapeHtml(cm.anchorLabel)}</strong>: <strong>${cm.mins} min</strong> (~${cm.distKm} km direct; station-based estimate)`);
        }
        lines.push(`Primary rapid transit: <strong>${escapeHtml(tr.nearestStation)}</strong> (${escapeHtml(tr.nearestMode)} · ${tr.stationDistKm} km from area centre)`);
        if (tr.stationsInside && tr.stationsInside.length > 0) {
          lines.push(`Stations inside area (${tr.stationsInsideCount}): <strong>${escapeHtml(tr.stationsInside.slice(0, 4).join(', '))}</strong>`);
        } else if (c.transitModePct != null) {
          lines.push(`2021 Census commute: <strong>${c.transitModePct}%</strong> transit · <strong>${c.commuteUnder30Pct}%</strong> under 30 min`);
        }
        return lines;
      }
      case 'safety': {
        if (cr.totalRate2025 != null) {
          return [
            `2025 Calibrated CSI: <strong>${cr.csi2025}</strong> · Total major crime: <strong>${Math.round(cr.totalRate2025)}/100k</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% YoY)`,
            `Violent: <strong>${Math.round(cr.violentRate2025)}/100k</strong> (Assault ${Math.round(cr.assaultRate2025)}, Robbery ${Math.round(cr.robberyRate2025)})`,
            `Property: <strong>${Math.round(cr.propertyRate2025)}/100k</strong> (B&amp;E ${Math.round(cr.breakEnterRate2025)}, Auto theft ${Math.round(cr.autoTheftRate2025)})`
          ];
        }
        if (cr.yrpOccurrences2024 != null) {
          return [
            `2025 Calibrated Municipal CSI: <strong>${cr.csi2025}</strong> — <strong>${escapeHtml(n.municipality)}</strong> (anchored to York Region StatCan 2025 CSI 50.3)`,
            `2024 York Regional Police occurrences: <strong>${cr.yrpOccurrences2024.toLocaleString()}</strong> (<strong>${Math.round(cr.yrpRatePer100k).toLocaleString()}/100k</strong> residents)`,
            `York Region StatCan 2025 Violent CSI: <strong>${cr.violentCsi2025}</strong> · Non-Violent CSI: <strong>${cr.nonViolentCsi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% YoY)`
          ];
        }
        const csiBench = sm.province === 'ON' ? 'Ontario avg = 57.2, Canada = 75.0' : 'Canada avg = 75.0';
        return [
          `2025 Official CSI: <strong>${cr.csi2025}</strong> (${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% vs 2024) — <strong>${escapeHtml(cr.policeService)}</strong>`,
          `Violent CSI: <strong>${cr.violentCsi2025}</strong> · Non-Violent CSI: <strong>${cr.nonViolentCsi2025}</strong> (${csiBench})`,
          `Scale note: Regional police service average covering ${escapeHtml(n.region)} municipalities.`
        ];
      }
      case 'schools': {
        const hs = n.highSchools || null;
        if (sc.unavailableNote) {
          const lines = [`<strong>${escapeHtml(sc.unavailableNote)}</strong>`];
          if (hs && hs.list && hs.list.length > 0) {
            const topHs = hs.list.slice(0, 2).map((h) => h.name).join(', ');
            lines.push(`Public high schools: <strong>${hs.insideCount} inside</strong> (${hs.list.length} nearest listed · closest ${hs.nearestDistKm} km): ${escapeHtml(topHs)}`);
          }
          lines.push(
            sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool)
              ? 'French-language / immersion secondary options serve this area'
              : 'Check local provincial school board catchments directly'
          );
          return lines;
        }
        const elemLabel = sc.metricLabel || sm.elemLabel;
        const elemDetail = sc.valueAddPts != null
          ? `${sc.valueAddPts > 0 ? '+' : ''}${sc.valueAddPts} pts vs income-expected`
          : (sc.fsaAvgScore != null ? `avg scale ${sc.fsaAvgScore}` : (sc.patExcPct != null ? `${sc.patExcPct}% excellence` : 'official exam release'));
        const lines = [
          `${escapeHtml(elemLabel)}: <strong>${sc.eqaoAvgPct != null ? sc.eqaoAvgPct + '%' : 'N/A'}</strong> (${sc.usedNearbyFallback ? `${sc.nearbySchoolCount} nearby` : `${sc.schoolCount} schools`} · ${elemDetail})`
        ];
        if (hs && hs.eqaoAvgPct != null) {
          const hsLabel = hs.metricLabel || sm.hsLabel;
          if (sm.province === 'BC') {
            const n10 = hs.grade9MathPct != null ? `${hs.grade9MathPct}% Num 10` : 'Num 10 —';
            const lit = hs.ossltPct != null ? `${hs.ossltPct}% Lit 10/12` : 'Lit —';
            lines.push(`${escapeHtml(hsLabel)}: <strong>${hs.eqaoAvgPct}%</strong> (${n10} · ${lit})`);
          } else if (sm.province === 'AB') {
            const avg = hs.grade9MathPct != null ? `${hs.grade9MathPct}% exam avg` : 'avg —';
            const exc = hs.ossltPct != null ? `${hs.ossltPct}% excellence` : 'exc —';
            lines.push(`${escapeHtml(hsLabel)}: <strong>${hs.eqaoAvgPct}%</strong> (${avg} · ${exc})`);
          } else {
            const hsVa = hs.valueAddPts != null
              ? `${hs.valueAddPts > 0 ? '+' : ''}${hs.valueAddPts} pts VA`
              : 'VA N/A';
            const g9 = hs.grade9MathPct != null ? `${hs.grade9MathPct}% Math` : 'Math —';
            const os = hs.ossltPct != null ? `${hs.ossltPct}% OSSLT` : 'OSSLT —';
            lines.push(`High Schools (Gr. 9/10): <strong>${hs.eqaoAvgPct}%</strong> (${g9} · ${os} · ${hsVa})`);
          }
        } else if (hs && hs.list && hs.list.length > 0) {
          lines.push(`High Schools: <strong>${hs.insideCount} inside</strong> (${hs.nearestDistKm} km to nearest)`);
        }
        lines.push(`French Elem/HS access: <strong>${sc.hasFrenchSchool || (hs && hs.hasFrenchHighSchool) ? 'Yes' : 'No'}</strong> · Top Elem: <strong>${sc.topSchools && sc.topSchools.length > 0 ? escapeHtml(sc.topSchools.slice(0, 2).join(', ')) : 'Verify catchment'}</strong>`);
        return lines;
      }
      case 'green': {
        const am = n.amenities || null;
        if (gr.publicParkPct == null) {
          const lines = [
            '<strong>Municipal park polygon GIS feed pending</strong> (scored neutrally at 50/100; parkland deal-breaker skipped)',
            `Source status: <strong>${escapeHtml(gr.sourceLevel)}</strong>`
          ];
          if (am && am.parks != null) {
            lines.push(`Walkable park proximity (StatCan PMD): <strong>${am.parks}/100</strong>`);
          }
          return lines;
        }
        const pmdParkTxt = am && am.parks != null
          ? ` · Walkable park access (StatCan PMD): <strong>${am.parks}/100</strong>`
          : '';
        return [
          `Mapped public parkland/reserves: <strong>${gr.publicParkPct}%</strong> (<strong>${gr.publicParkHa.toLocaleString()} ha</strong> · ${gr.parkCount} areas)${pmdParkTxt}`,
          `Source: <strong>${escapeHtml(gr.sourceLevel)}</strong>`,
          gr.majorParks && gr.majorParks.length > 0
            ? `Notable spaces: <strong>${escapeHtml(gr.majorParks.join(', '))}</strong>`
            : 'Excludes private golf courses & cemeteries'
        ];
      }
      case 'winterClimate': {
        const lines = [
          `ECCC Normals (${escapeHtml(cl.stationName.replace(' (ECCC)', ''))}): Jan mean <strong>${cl.janMeanC}°C</strong> · <strong>${cl.janDaysBelowMinus10}</strong> days &lt; −10°C`,
          aq
            ? `Live ECCC Air Quality (${escapeHtml(aq.name)}): <strong>AQHI ${aq.aqhi}</strong>`
            : 'Live ECCC Air Quality: loading station feed…'
        ];
        if (n.amenities) {
          lines.push(`Walkable daily amenities (StatCan PMD): <strong>${n.amenities.walkAccessScore}/100</strong> (${n.amenities.amenityDensePct}% in amenity-dense blocks · ${n.amenities.dbCount} blocks)`);
        }
        if (c.walkBikeModePct != null) {
          lines.push(`2021 Census walk/bike commuters: <strong>${c.walkBikeModePct}%</strong> · Density: <strong>${c.densityPerKm2.toLocaleString()}/km²</strong>`);
        } else {
          lines.push(`2021 Density: <strong>${c.densityPerKm2.toLocaleString()}/km²</strong> · Jan snow days: <strong>${cl.janSnowDays}</strong>`);
        }
        return lines;
      }
      case 'civic': {
        const lines = [
          `Nearest acute hospital: <strong>${escapeHtml(cv.nearestHospital)}</strong> (${cv.hospitalDistKm} km from urban centre)`
        ];
        if (n.amenities) {
          const fmt = (v) => (v != null ? `<strong>${v}</strong>` : '—');
          lines.push(`Local access (StatCan PMD): Grocery ${fmt(n.amenities.grocery)} · Pharmacy ${fmt(n.amenities.pharmacy)} · Healthcare ${fmt(n.amenities.healthcare)} · Childcare ${fmt(n.amenities.childcare)} · Library ${fmt(n.amenities.library)}`);
        }
        if (cv.libraryDistKm != null) {
          lines.push(`Nearest library: <strong>${escapeHtml(cv.nearestLibrary)}</strong> (${cv.libraryDistKm} km · ${cv.librariesWithin2km} within 2 km)`);
        } else {
          lines.push(`Public library system: <strong>${escapeHtml(cv.nearestLibrary)}</strong>`);
        }
        if (c.bilingualPct != null) {
          lines.push(`English–French bilingual residents: <strong>${c.bilingualPct}%</strong>`);
        }
        return lines;
      }
      default:
        return [];
    }
  }

  function renderListHtml(visibleItems, ctx) {
    const S = global.CanliveScoring;
    if (!visibleItems || visibleItems.length === 0) {
      return `<p class="helper-copy" style="padding:12px 4px">No ${escapeHtml(ctx.metroLabel || 'metro')} areas match your current search or filters. Try relaxing a deal-breaker or resetting region filters.</p>`;
    }

    const anc = ctx.activeCommuteAnchor || { id: 'union', short: 'Downtown' };
    const commColLabel = anc.id === 'union' ? (anc.short || 'Downtown') : `To ${anc.short}`;
    const sm = ctx.schoolMetrics || { province: 'ON' };
    const compareIds = Array.isArray(ctx.compareIds) ? ctx.compareIds : [];

    return visibleItems
      .map((n) => {
        const selectedClass = n.id === ctx.selectedId ? ' selected' : '';
        const vetoClass = n.isVetoed ? ' vetoed' : '';
        const compared = compareIds.includes(n.id) || (ctx.metroId && compareIds.includes(`${ctx.metroId}:${n.id}`));
        const pillColor = n.isVetoed ? '#8A7E78' : S.scoreColor(n.fitScore);
        const badgeTxt = n.region === 'Toronto' ? `Toronto #${n.hoodId}` : `${n.region} · ${n.geoLevel}`;
        const popLabel = n.census.popIsCityWide
          ? `${n.municipality} Pop. ${n.census.population2025.toLocaleString()}`
          : `Pop. ${n.census.population2025.toLocaleString()}`;
        const commMins = n.commute ? n.commute.mins : n.transit.doorToUnionMins;
        const commDisplay = n.commute && n.commute.status === 'no_transit_route'
          ? 'No transit'
          : (commMins != null ? `${commMins} min` : 'N/A');
        const budgetPillHtml = n.affordability
          ? (n.affordability.totalMonthly != null
              ? ` · <span class="budget-pill ${escapeHtml(n.affordability.status)}" title="Est. monthly housing + commute (${escapeHtml(n.affordability.activeIsRent ? 'renting' : 'buying')})">$${n.affordability.totalMonthly.toLocaleString()}/mo</span>`
              : ` · <span class="budget-pill insufficient_evidence" title="${escapeHtml(n.affordability.unavailableReason || 'Insufficient data')}">Data N/A</span>`)
          : '';
        return `
          <div class="n-card${selectedClass}${vetoClass}" role="listitem" data-id="${escapeHtml(n.id)}">
            <div class="n-card-top">
              <div>
                <h3 class="n-card-title">${escapeHtml(n.name)}</h3>
                <div class="n-card-meta">
                  <span class="n-card-fsa">${escapeHtml(badgeTxt)}</span>
                  ${escapeHtml(popLabel)}${budgetPillHtml}
                </div>
              </div>
              <div class="score-pill" style="background:${pillColor}" title="Anchored Fit Score: ${n.fitScore}/100 (${escapeHtml(ctx.metroLabel || 'Metro')} P${n.gtaPercentile})">
                ${n.fitScore}
              </div>
            </div>
            <div class="n-card-stats">
              <div class="mini-stat"><span>2026 Tax</span><strong>${n.taxRate2026.toFixed(2)}%</strong></div>
              <div class="mini-stat"><span>${escapeHtml(commColLabel)}</span><strong>${commDisplay}</strong></div>
              <div class="mini-stat"><span>2025 CSI</span><strong>${n.crime.csi2025}</strong></div>
            </div>
            <div class="n-card-footer">
              ${
                n.isVetoed
                  ? `<span class="veto-tag">Vetoed (${n.vetoReasons.length})</span>`
                  : `<span class="vibe-tag">${escapeHtml(n.transit.nearestStation)} · ${
                      n.schools.eqaoAvgPct != null
                        ? (() => {
                            const eTag = sm.province === 'BC' ? 'FSA' : sm.province === 'AB' ? 'PAT' : 'Elem';
                            const hTag = sm.province === 'BC' ? 'Grad' : sm.province === 'AB' ? 'Dip' : 'HS';
                            return n.highSchools && n.highSchools.eqaoAvgPct != null
                              ? `${eTag} ${n.schools.eqaoAvgPct}% · ${hTag} ${n.highSchools.eqaoAvgPct}%`
                              : `${eTag} ${n.schools.eqaoAvgPct}%`;
                          })()
                        : (n.highSchools && n.highSchools.list && n.highSchools.list.length > 0
                            ? `${n.highSchools.insideCount > 0 ? n.highSchools.insideCount + ' HS inside' : n.highSchools.nearestDistKm + ' km to HS'}`
                            : 'Schools N/A')
                    }</span>`
              }
              <button type="button" class="compare-mini-btn${compared ? ' active' : ''}" data-compare="${escapeHtml(n.id)}">
                ${compared ? 'In Compare' : '+ Compare'}
              </button>
            </div>
          </div>
        `;
      })
      .join('');
  }

  function renderDossierHtml(n, ctx) {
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
    const popGrowth = c.population2021 > 0
      ? Math.round(((c.population2025 - c.population2021) / c.population2021) * 100)
      : 0;
    const h = n.housing || null;
    const stockNote = c.ownerPct != null && c.renterPct != null
      ? `Tenure (${(h && h.tenureScope) || 'muni'}): ${c.ownerPct}% owner / ${c.renterPct}% renter${c.condoPct != null ? ` · Condo ${c.condoPct}% (${(h && h.condoScope) || 'cma'})` : ''}`
      : (c.apartmentPct >= 75
        ? `Multi-unit dominant (${c.highrisePct}% high-rise); structural type only.`
        : c.freeholdPct >= 70
        ? `Ground-oriented dominant (${c.freeholdPct}% detached/semi/row); structural type only.`
        : `Mixed structural stock (${c.freeholdPct}% ground-oriented / ${c.apartmentPct}% multi-unit apt).`);
    const bed = ctx.rentBedrooms || '2br';
    const bedLblMap = { studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' };
    const bedKeyMap = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' };
    const activeRent = h && h.rents ? (h.rents[bedKeyMap[bed] || 'br2'] != null ? h.rents[bedKeyMap[bed] || 'br2'] : null) : (bed === '2br' ? c.cmhcRent2Br2025 : null);

    const anc = ctx.activeCommuteAnchor || { id: 'union', short: 'Downtown' };
    const modeTag = n.commute && n.commute.method === 'osm_road_network'
      ? 'Drive'
      : (n.commute && n.commute.method === 'gtfs_timetable' ? 'GTFS' : '');
    const commuteKpiLabel = `${modeTag ? modeTag + ' to ' : 'To '}${escapeHtml(n.commute ? n.commute.anchorShort : anc.short)}`;
    const commuteKpiVal = n.commute && n.commute.status === 'no_transit_route'
      ? 'No transit'
      : `${n.commute && n.commute.mins != null ? n.commute.mins : (tr.doorToUnionMins ?? '—')} min`;
    const commuteKpiSub = n.commute && n.commute.status === 'no_transit_route'
      ? `No AM-peak GTFS ≤150m${n.commute.driveMins != null ? ` · Drive ${n.commute.driveMins}m` : ''}`
      : n.commute && n.commute.method === 'osm_road_network'
      ? `${n.commute.driveKm} km road${n.commute.transitMins != null ? ` · Transit ${n.commute.transitMins}m` : ' · No GTFS ≤150m'}`
      : n.commute && n.commute.method === 'gtfs_timetable'
      ? `${n.commute.agencies && n.commute.agencies.length ? escapeHtml(n.commute.agencies.join('+')) + ' · ' : ''}${n.commute.driveMins != null ? `Drive ${n.commute.driveMins}m (${n.commute.driveKm} km)` : `${escapeHtml(tr.nearestStation)}`}`
      : n.commute && n.commute.method === 'straight_line_heuristic'
      ? `~${n.commute.distKm} km (heuristic est., non-timetable)`
      : n.commute && n.commute.method === 'station_estimate'
      ? `${escapeHtml(tr.nearestStation)} (${tr.stationDistKm} km · station est.)`
      : `${escapeHtml(tr.nearestStation)} (${tr.stationDistKm} km)`;

    return `
      <div class="dossier-header">
        <div class="dossier-title-group">
          <h1>${escapeHtml(n.name)}</h1>
          <div class="dossier-breadcrumbs">
            <span class="n-card-fsa">${escapeHtml(n.geoLevel)}</span>
            <span>${escapeHtml(n.subArea)}</span>
            <span>·</span>
            <span>${c.popIsCityWide ? `${escapeHtml(n.municipality)} 2025 Pop.` : '2025 Pop.'} <strong>${c.population2025.toLocaleString()}</strong> (${popGrowth >= 0 ? '+' : ''}${popGrowth}% since 2021)</span>
            <span>·</span>
            <span>${n.areaKm2.toLocaleString()} km²</span>
          </div>
          <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn ${compared ? 'btn-primary' : 'btn-subtle'}" id="dossier-compare-btn">
              ${compared ? '✓ Added to Compare' : '+ Compare this area'}
            </button>
            <button type="button" class="btn btn-subtle" id="dossier-workplace-btn">
              Set as workplace
            </button>
            <button type="button" class="btn btn-subtle" id="dossier-zoom-btn">
              Zoom map here
            </button>
          </div>
        </div>

        <div class="dossier-score-box">
          <div class="big-score" style="background:${scoreBg}">${n.fitScore}</div>
          <div class="score-meta-col">
            <strong>${n.isVetoed ? 'Vetoed by guardrail' : S.scoreBandLabel(n.fitScore)}</strong>
            <span>Anchored Fit (0–100)</span><br />
            <span>${escapeHtml(ctx.metroLabel || 'GTA')} Percentile: <strong>P${n.gtaPercentile}</strong> of ${ctx.totalAreas}</span>
          </div>
        </div>
      </div>

      ${
        n.isVetoed
          ? `<div class="veto-banner" role="alert">
               <strong>Vetoed by your active Deal-Breaker guardrails:</strong>
               ${n.vetoReasons.map((r) => `• ${escapeHtml(r)}`).join('<br />')}
             </div>`
          : ''
      }

      ${
        cr.visitorSkewFlag
          ? `<div class="visitor-banner">
               <strong>Daytime Visitor Footfall Note:</strong> ${escapeHtml(n.name)} is a major downtown, campus, or commercial hub. Official Toronto Police per-100,000 rates divide incidents by <em>resident</em> population only, which elevates apparent crime relative to quiet residential blocks.
             </div>`
          : n.censusScale === 'Municipality' && n.geoLevel !== 'Municipality'
          ? `<div class="visitor-banner">
               ${ctx.metroId === 'gta' ? `<strong>Sub-City Scale Note:</strong> Schools (2024–25 EQAO), GO/TTC transit, public parks, hospitals, and airport proximity zones are spatially computed for <strong>${escapeHtml(n.name)}</strong> specifically; 2021 Census income, housing mix, and shelter stress reflect ${escapeHtml(n.municipality)} citywide totals.` : `<strong>Sub-City Scale Note:</strong> Official provincial schools, transit proximity, and parks are spatially computed for <strong>${escapeHtml(n.name)}</strong> specifically; 2021 Census income, housing mix, and shelter stress reflect ${escapeHtml(n.municipality)} citywide totals.`}
             </div>`
          : n.geoLevel === 'Municipality'
          ? `<div class="visitor-banner">
               <strong>Municipal Scale Note:</strong> ${escapeHtml(n.name)} is mapped at official lower-tier municipality level (${n.areaKm2} km²). Distances to transit, hospitals, and weather stations are measured from its school-weighted urban centre rather than its rural geometric centroid.
             </div>`
          : ''
      }

      <div class="kpi-strip">
        <div class="kpi-tile">
          <div class="kpi-label">2026 Property Tax</div>
          <div class="kpi-value">${n.taxRate2026.toFixed(3)}%</div>
          <div class="kpi-sub">${escapeHtml(n.municipality)} residential rate</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">2021 Median Income</div>
          <div class="kpi-value">${c.medianIncome ? '$' + Math.round(c.medianIncome / 1000).toLocaleString() + 'k' : 'N/A'}</div>
          <div class="kpi-sub">${c.ownerStressPct ?? '—'}% owners · ${c.renterStressPct ?? '—'}% renters ≥30%</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">${commuteKpiLabel}</div>
          <div class="kpi-value">${commuteKpiVal}</div>
          <div class="kpi-sub">${commuteKpiSub}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">2025 Crime (CSI)</div>
          <div class="kpi-value">CSI ${cr.csi2025}</div>
          <div class="kpi-sub">${escapeHtml(cr.sourceLevel)} · ${cr.yoyChangePct > 0 ? '+' : ''}${cr.yoyChangePct}% YoY</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">${(() => {
            if (n.highSchools && (n.highSchools.hasScores || n.highSchools.hasEqao)) {
              return sm.province === 'BC' ? 'BC FSA / Grad Prof.+' : sm.province === 'AB' ? 'PAT / Diploma Pass' : 'Elem / High School EQAO';
            }
            return 'Local High Schools';
          })()}</div>
          <div class="kpi-value">${
            sc.eqaoAvgPct != null
              ? (n.highSchools && n.highSchools.eqaoAvgPct != null ? `${sc.eqaoAvgPct}% / ${n.highSchools.eqaoAvgPct}%` : `${sc.eqaoAvgPct}%`)
              : (n.highSchools && n.highSchools.list && n.highSchools.list.length > 0 ? `${n.highSchools.insideCount} inside` : 'N/A')
          }</div>
          <div class="kpi-sub">${(() => {
            const hs = n.highSchools;
            if (hs && hs.hasEqao) {
              return `HS VA ${hs.valueAddPts != null ? (hs.valueAddPts > 0 ? '+' : '') + hs.valueAddPts + ' pts' : 'N/A'} · ${hs.insideCount} in area`;
            }
            if (hs && hs.hasScores) {
              return `${hs.insideCount} HS inside · Open Gov ${sm.province}`;
            }
            return hs && hs.list && hs.list.length > 0 ? `${hs.nearestDistKm} km nearest · Public directory` : 'Open Gov data';
          })()}</div>
        </div>
        <div class="kpi-tile">
          <div class="kpi-label">Live ECCC Air Quality</div>
          <div class="kpi-value">${aq ? 'AQHI ' + aq.aqhi : 'Live feed'}</div>
          <div class="kpi-sub">${aq ? escapeHtml(aq.name) : 'api.weather.gc.ca'}</div>
        </div>
      </div>

      ${
        n.affordability
          ? (() => {
              const af = n.affordability;
              const isInsufficient = af.status === 'insufficient_evidence' || af.totalMonthly == null;
              const statusLbl = (global.CanliveI18n && ctx.lang === 'fr')
                ? (isInsufficient ? 'Données insuff.' : af.status === 'comfortable' ? 'Confortable' : af.status === 'stretched' ? 'Serré' : 'Hors budget')
                : (isInsufficient ? 'Insufficient data' : af.status === 'comfortable' ? 'Comfortable' : af.status === 'stretched' ? 'Stretched' : 'Over Budget');
              const leftTxt = af.leftoverMonthly != null
                ? (af.leftoverMonthly >= 0
                    ? `+$${af.leftoverMonthly.toLocaleString()}/mo left`
                    : `−$${Math.abs(af.leftoverMonthly).toLocaleString()}/mo shortfall`)
                : 'Total unavailable';
              const modeTitle = af.activeIsRent
                ? `Renting (${escapeHtml(bedLblMap[bed] || '2BR')} CMHC)`
                : (af.own.isCondoOwn ? 'Buying Condo Benchmark' : 'Buying House / Benchmark');
              const commLineVal = af.commuteMonthly != null ? `$${af.commuteMonthly.toLocaleString()}/mo` : 'Unavailable';
              const lines = af.activeIsRent
                ? [
                    [`CMHC ${escapeHtml(bedLblMap[bed] || '2BR')} rent`, af.rent.monthlyRent != null ? `$${af.rent.monthlyRent.toLocaleString()}/mo` : 'Suppressed / N/A'],
                    ['Utilities & tenant ins.', `$${af.rent.utilities.toLocaleString()}/mo`],
                    [escapeHtml(af.commute.label), commLineVal]
                  ]
                : (af.ownAvailable
                    ? [
                        ['Purchase benchmark', `$${af.own.price.toLocaleString()}`],
                        [`Mortgage P&I (${af.own.cmhcPremium > 0 ? 'incl. CMHC' : '25yr'})`, `$${af.own.mortgageMonthly.toLocaleString()}/mo`],
                        [`Property tax (${n.taxRate2026.toFixed(2)}%)`, `$${af.own.propertyTaxMonthly.toLocaleString()}/mo`],
                        [af.own.isCondoOwn ? 'Est. condo fee' : 'Utilities & upkeep', `$${(af.own.isCondoOwn ? af.own.condoFeeMonthly : af.own.utilitiesMaintMonthly).toLocaleString()}/mo`],
                        ...(af.own.isCondoOwn ? [['Hydro & condo ins.', `$${af.own.utilitiesMaintMonthly.toLocaleString()}/mo`]] : []),
                        [escapeHtml(af.commute.label), commLineVal],
                        [`OSFI GDS (${af.own.stressRate.toFixed(1)}% stress)`, `${af.own.gdsPct}%`]
                      ]
                    : [
                        ['Purchase benchmark', 'Unavailable'],
                        [escapeHtml(af.commute.label), commLineVal]
                      ]);
              const warnHtml = isInsufficient
                ? `<div class="afford-warn">${escapeHtml(af.unavailableReason || 'Insufficient verified data to estimate full monthly cost.')}</div>`
                : (!af.activeIsRent && af.own.downShortfall > 0
                    ? `<div class="afford-warn">Down payment shortfall: requires at least <strong>$${af.own.minDown.toLocaleString()}</strong> minimum Canadian down payment ($${af.own.downShortfall.toLocaleString()} short).</div>`
                    : (!af.activeIsRent && af.own.gdsPct > 39.0
                        ? `<div class="afford-warn">OSFI B-20 stress-test GDS (<strong>${af.own.gdsPct}%</strong>) exceeds the 39% insured-mortgage guideline at ${af.own.stressRate.toFixed(1)}%.</div>`
                        : ''));
              const rentTotStr = af.rentTotalMonthly != null ? `~$${af.rentTotalMonthly.toLocaleString()}/mo` : 'N/A';
              const ownTotStr = af.ownTotalMonthly != null ? `~$${af.ownTotalMonthly.toLocaleString()}/mo` : 'N/A';
              return `
                <section class="afford-card" aria-label="Household monthly cost and affordability">
                  <div class="afford-head">
                    <div>
                      <h2 class="afford-title">Household Monthly Cost · ${modeTitle}</h2>
                      <div class="afford-sub">${af.netSharePct != null ? `${af.netSharePct}% of est. net take-home ($${af.netMonthly.toLocaleString()}/mo ${escapeHtml(af.province)}) · ` : `Est. net take-home $${af.netMonthly.toLocaleString()}/mo ${escapeHtml(af.province)} · `}<strong>${leftTxt}</strong></div>
                    </div>
                    <div style="text-align:right">
                      <div class="afford-headline">${af.totalMonthly != null ? `$${af.totalMonthly.toLocaleString()}/mo` : 'N/A'}</div>
                      <span class="afford-badge ${escapeHtml(af.status)}">${statusLbl}</span>
                    </div>
                  </div>
                  <div class="afford-grid">
                    ${lines.map(([lbl, val]) => `<div class="afford-line"><span>${lbl}</span><strong>${val}</strong></div>`).join('')}
                  </div>
                  ${warnHtml}
                  <div class="afford-foot">
                    <span>Rent here: <strong>${rentTotStr}</strong> · Own here: <strong>${ownTotStr}</strong></span>
                    <span>Gross share: <strong>${af.grossSharePct != null ? af.grossSharePct + '%' : 'N/A'}</strong></span>
                  </div>
                  <div class="afford-disclaimer">Planning estimate using 2026 federal/provincial tax brackets, Canadian semi-annual compounding, CMHC Oct 2026 rents, and published transit/driving baselines. Not mortgage or tax advice.</div>
                </section>
              `;
            })()
          : ''
      }

      <div class="mix-bar-wrap">
        <div class="mix-head">
          <span><strong>2021 Structural Dwelling Mix:</strong> ${c.freeholdPct}% Ground-Oriented (Detached/Semi/Row) · ${c.apartmentPct}% Multi-Unit Apartments (${c.highrisePct}% High-Rise)</span>
          <span style="color:var(--ink-secondary)">${escapeHtml(stockNote)}</span>
        </div>
        <div class="mix-track" aria-hidden="true">
          <div class="mix-freehold" style="width:${c.freeholdPct}%"></div>
          <div class="mix-condo" style="width:${c.apartmentPct}%"></div>
        </div>
      </div>

      <h2 class="section-heading">7-Dimension Open-Data Breakdown</h2>
      <div class="dimensions-grid">
        ${ctx.dimensions
          .map((d) => {
            const val = n.dimScores[d.id];
            const pct = n.dimPercentiles[d.id];
            const w = ctx.weights[d.id];
            const col = S.scoreColor(val);
            const facts = buildDimensionFacts(d.id, n, ctx);
            const ev = n.housing && n.housing.evidence;
            const confTitle = ev
              ? `Income: ${ev.income} · Rent: ${ev.rent} · Price: ${ev.price}`
              : `Housing data precision (${n.dataPrecision.housing})`;
            return `
              <div class="dim-card">
                <div class="dim-top">
                  <span class="dim-name">${escapeHtml(d.label)} ${w === 0 ? '<span style="color:var(--ink-muted);font-weight:500">(Ignored)</span>' : ''}${
                    d.id === 'housing' && n.dataPrecision && n.dataPrecision.housingConfidence
                      ? ` <span class="conf-badge conf-${escapeHtml(n.dataPrecision.housingConfidence)}" title="${escapeHtml(confTitle)}">${escapeHtml(n.dataPrecision.housingConfidence)}</span>`
                      : ''
                  }</span>
                  <span class="res-badge">${escapeHtml(d.resolution)}</span>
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

      ${
        n.highSchools && Array.isArray(n.highSchools.list) && n.highSchools.list.length > 0
          ? (() => {
              const hs = n.highSchools;
              const isScored = Boolean(hs.hasScores || hs.hasEqao);
              const subCopy = hs.hasEqao
                ? 'Ontario Ministry of Education 2024–25 Final EQAO — Grade 9 Math, Grade 10 OSSLT first-attempt pass rate, and Secondary OLS socioeconomic value-add.'
                : sm.province === 'BC'
                ? 'BC Ministry of Education Graduation Assessments (2024/25, Open Government Licence – BC) — Grade 10 Numeracy, Grade 10/12 Literacy (% Proficient/Extending), and writers.'
                : sm.province === 'AB'
                ? 'Alberta Education Diploma Exams (2024/25, Open Government Licence – Alberta) — writer-weighted Exam Average %, Excellence %, Acceptable Pass %, and sittings.'
                : 'Official public secondary school directory. Open-data provincial exam CSVs are not published for this province.';
              return `
                <h2 class="section-heading">Local &amp; Nearby High Schools (${hs.insideCount} inside · ${hs.list.length} shown)</h2>
                <p class="hs-section-sub">${subCopy}</p>
                <div class="hs-grid">
                  ${hs.list
                    .map((h) => {
                      const isFr = h.lang && h.lang.toLowerCase().includes('french');
                      const col4Val = sm.hasValueAdd
                        ? (h.valueAddPts != null ? `${h.valueAddPts > 0 ? '+' : ''}${h.valueAddPts}` : '—')
                        : (h.writers != null ? Number(h.writers).toLocaleString() : '—');
                      const col4Cls = sm.hasValueAdd && h.valueAddPts != null ? (h.valueAddPts >= 0 ? 'va-pos' : 'va-neg') : '';
                      return `
                        <div class="hs-card">
                          <div class="hs-card-head">
                            <h3 class="hs-name">${escapeHtml(h.name)}</h3>
                            <span class="hs-dist${h.inside ? ' inside' : ''}">${h.inside ? 'In area' : `${h.distKm} km`}</span>
                          </div>
                          <div class="hs-badges">
                            <span class="hs-badge">${escapeHtml(h.board || 'Public')}</span>
                            ${isFr ? `<span class="hs-badge french">${escapeHtml(h.lang)}</span>` : ''}
                            ${h.enrolment ? `<span class="hs-badge">${Number(h.enrolment).toLocaleString()} students</span>` : ''}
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
                              : '<div class="hs-dir-note">Official directory pin (no open exam CSV)</div>'
                          }
                        </div>
                      `;
                    })
                    .join('')}
                </div>
              `;
            })()
          : ''
      }

      <h2 class="section-heading">Unscored Context &amp; Screening Proxies</h2>
      <div class="reality-grid">
        <div class="reality-card${cl.flightPathFlag ? ' flagged' : ''}">
          <strong>Airport Proximity (Radius Proxy)</strong>
          ${escapeHtml(cl.flightPath)}<br /><span style="font-size:11px;opacity:0.8">Distance-radius screening proxy — not official NAV CANADA runway tracks or NEF noise contours.</span>
        </div>
        <div class="reality-card">
          <strong>ECCC Winter Normals</strong>
          Jan mean ${cl.janMeanC}°C · ${cl.janSnowDays} snow days/Jan (${escapeHtml(cl.stationName)})
        </div>
        <div class="reality-card">
          <strong>${escapeHtml((h && h.rentPeriod) || 'Oct 2026')} CMHC ${escapeHtml(bedLblMap[bed] || '2BR')} Rent</strong>
          ${activeRent ? '$' + activeRent.toLocaleString() + '/mo' : 'N/A'}${h && h.rentZone ? ` · ${escapeHtml(h.rentZone)}` : ''}
        </div>
        <div class="reality-card">
          <strong>Acute Hospital Access</strong>
          ${escapeHtml(n.civic.nearestHospital)} (~${n.civic.hospitalDistKm} km)
        </div>
      </div>
    `;
  }

  function renderCompareTableHtml(items, ctx) {
    if (!items || items.length < 2) {
      return '<p class="helper-copy">Select 2 or 3 areas to compare side by side.</p>';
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
      ? 'Morning Commute (to Metro Anchor)'
      : (anc.id === 'union' ? `Commute to ${anc.short}` : `Commute to ${anc.short} (est.)`);

    const rows = [
      {
        label: 'Anchored Fit Score',
        fmt: (n) => {
          const pctLabel = isCrossMetro && n._metroLabel ? `${escapeHtml(n._metroLabel)} P${n.gtaPercentile}` : `P${n.gtaPercentile}`;
          return `<strong>${n.fitScore}/100</strong> (${pctLabel})${n.isVetoed ? '<br><span style="color:var(--maple)">Vetoed</span>' : ''}`;
        },
        win: winnerIdx(items.map((n) => n.fitScore), false, 3)
      },
      {
        label: 'Est. Monthly Cost (Housing + Commute)',
        fmt: (n) => {
          const af = n.affordability;
          if (!af) return 'N/A';
          if (af.totalMonthly == null) {
            return `<strong>Insufficient data</strong><br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml(af.unavailableReason || 'Missing rent/price/route')}</span>`;
          }
          const rentStr = af.rentTotalMonthly != null ? `$${af.rentTotalMonthly.toLocaleString()}` : 'N/A';
          const ownStr = af.ownTotalMonthly != null ? `$${af.ownTotalMonthly.toLocaleString()}` : 'N/A';
          const netLine = isCrossMetro
            ? `<br><span style="color:var(--ink-muted);font-size:11.5px">Net $${af.netMonthly.toLocaleString()}/mo (${escapeHtml(af.province)}) · ${af.leftoverMonthly >= 0 ? '+' : '−'}$${Math.abs(af.leftoverMonthly).toLocaleString()} left</span>`
            : '';
          return `<strong>$${af.totalMonthly.toLocaleString()}/mo</strong> (${af.netSharePct}% net)<br><span style="color:var(--ink-muted);font-size:11.5px">Rent ${rentStr} · Own ${ownStr}</span>${netLine}`;
        },
        win: winnerIdx(items.map((n) => (n.affordability && n.affordability.totalMonthly != null ? n.affordability.totalMonthly : null)), true, 150)
      },
      {
        label: 'Geographic Scale & Pop.',
        fmt: (n) => `${escapeHtml(n.geoLevel)} · ${n.census.population2025.toLocaleString()} (${n.areaKm2} km²)`,
        win: -1
      },
      {
        label: '2026 Property Tax Rate',
        fmt: (n) => `<strong>${n.taxRate2026.toFixed(3)}%</strong>`,
        win: winnerIdx(items.map((n) => n.taxRate2026), true, 0.05)
      },
      {
        label: '2021 Median Income & Stress',
        fmt: (n) => {
          const h = n.housing || null;
          const scope = h && h.incomeScope === 'census_tract'
            ? ` (CT, ${h.ctCount})`
            : (h && h.incomeScope === 'municipality' ? ' (citywide)' : '');
          return `${n.census.medianIncome ? '$' + n.census.medianIncome.toLocaleString() : 'N/A'}${scope}<br><span style="color:var(--ink-muted);font-size:11.5px">${n.census.renterStressPct ?? '—'}% renters · ${n.census.ownerStressPct ?? '—'}% owners ≥30%</span>`;
        },
        win: winnerIdx(items.map((n) => n.census.renterStressPct), true, 3)
      },
      {
        label: `CMHC ${(items[0] && items[0].housing && items[0].housing.rentPeriod) || 'Oct 2026'} ${{ studio: 'Studio', '1br': '1BR', '2br': '2BR', '3br': '3BR+' }[ctx.rentBedrooms || '2br'] || '2BR'} Rent`,
        fmt: (n) => {
          const h = n.housing || null;
          const bedKey = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' }[ctx.rentBedrooms || '2br'] || 'br2';
          const rent = h && h.rents ? (h.rents[bedKey] != null ? h.rents[bedKey] : null) : (bedKey === 'br2' ? n.census.cmhcRent2Br2025 : null);
          const vac = h && h.vacancyPct != null ? ` · ${h.vacancyPct}% vac.` : '';
          return `<strong>${rent != null ? '$' + rent.toLocaleString() + '/mo' : 'Suppressed / N/A'}</strong>${vac}<br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml((h && h.rentZone) || 'Regional')}</span>`;
        },
        win: winnerIdx(items.map((n) => {
          const h = n.housing || null;
          const bedKey = { studio: 'studio', '1br': 'br1', '2br': 'br2', '3br': 'br3' }[ctx.rentBedrooms || '2br'] || 'br2';
          return h && h.rents ? (h.rents[bedKey] != null ? h.rents[bedKey] : null) : (bedKey === 'br2' ? n.census.cmhcRent2Br2025 : null);
        }), true, 50)
      },
      {
        label: 'Owner-Estimated Value & P/I',
        fmt: (n) => {
          const scope = n.housing && n.housing.dwellingValueScope ? ` (${escapeHtml(n.housing.dwellingValueScope)})` : '';
          return `<strong>${n.census.medianDwellingValue ? '$' + n.census.medianDwellingValue.toLocaleString() : 'N/A'}</strong>${scope}<br><span style="color:var(--ink-muted);font-size:11.5px">Price/Income: ${n.census.priceToIncome ?? '—'}×</span>`;
        },
        win: winnerIdx(items.map((n) => n.census.medianDwellingValue), true, 40000)
      },
      {
        label: 'Tenure, Condo & Housing Confidence',
        fmt: (n) => {
          const c = n.census;
          const conf = (n.housing && n.housing.confidence) || 'low';
          const tStr = c.ownerPct != null ? `${c.ownerPct}% owner / ${c.renterPct}% renter` : 'N/A';
          const cStr = c.condoPct != null ? `Condo ${c.condoPct}%` : 'Condo N/A';
          return `${tStr}<br><span style="color:var(--ink-muted);font-size:11.5px">${cStr} · <span class="conf-badge conf-${escapeHtml(conf)}">${escapeHtml(conf)}</span></span>`;
        },
        win: -1
      },
      {
        label: 'Ground-Oriented / Multi-Unit Apt (Structural)',
        fmt: (n) => `${n.census.freeholdPct}% Ground-Oriented / ${n.census.apartmentPct}% Apt (${n.census.highrisePct}% high-rise)`,
        win: -1
      },
      {
        label: commuteRowLabel,
        fmt: (n) => {
          const cm = n.commute;
          if (cm && cm.status === 'no_transit_route') {
            return `<strong>No transit route</strong><br><span style="color:var(--ink-muted);font-size:11.5px">No AM-peak GTFS ≤150m${cm.driveMins != null ? ` · Drive ${cm.driveMins}m` : ''}</span>`;
          }
          const mins = cm ? cm.mins : n.transit.doorToUnionMins;
          const destNote = isCrossMetro && cm && cm.anchorShort ? ` to ${escapeHtml(cm.anchorShort)}` : '';
          const sub = cm && cm.method === 'osm_road_network'
            ? `OSM ${cm.driveKm} km${cm.transitMins != null ? ` · Transit ${cm.transitMins}m` : ''}`
            : cm && cm.method === 'gtfs_timetable'
            ? `${cm.agencies && cm.agencies.length ? escapeHtml(cm.agencies.join('+')) + ' · ' : ''}${cm.driveMins != null ? `Drive ${cm.driveMins}m` : escapeHtml(n.transit.nearestStation)}`
            : cm && cm.method === 'straight_line_heuristic'
            ? `~${cm.distKm} km heuristic est.`
            : `${escapeHtml(n.transit.nearestStation)} (${n.transit.stationDistKm} km)`;
          return `<strong>${mins != null ? mins + ' min' : 'N/A'}</strong>${destNote}<br><span style="color:var(--ink-muted);font-size:11.5px">${sub}</span>`;
        },
        win: winnerIdx(items.map((n) => (n.commute ? (n.commute.status === 'no_transit_route' ? null : n.commute.mins) : n.transit.doorToUnionMins)), true, 4)
      },
      {
        label: '2025 Crime Severity (CSI)',
        fmt: (n) => `<strong>${n.crime.csi2025}</strong> (${n.crime.yoyChangePct > 0 ? '+' : ''}${n.crime.yoyChangePct}% YoY)<br><span style="color:var(--ink-muted);font-size:11.5px">${escapeHtml(n.crime.sourceLevel)}</span>`,
        win: winnerIdx(items.map((n) => n.crime.csi2025), true, 4)
      },
      {
        label: isCrossProvince ? 'Elementary School Exam' : sm.elemLabel,
        fmt: (n) => {
          const sc = n.schools;
          const itemSm = n._schoolMetrics || sm;
          const sysTag = isCrossProvince
            ? `<br><span style="color:var(--ink-muted);font-size:11px">${escapeHtml(itemSm.province === 'BC' ? 'BC FSA' : itemSm.province === 'AB' ? 'AB PAT' : itemSm.province === 'ON' ? 'ON EQAO' : 'No open CSV')}</span>`
            : '';
          if (sc.eqaoAvgPct == null) return `N/A${sysTag}`;
          if (sc.valueAddPts != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (${sc.valueAddPts > 0 ? '+' : ''}${sc.valueAddPts} VA)${sysTag}`;
          }
          if (sc.fsaAvgScore != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (scale ${sc.fsaAvgScore})${sysTag}`;
          }
          if (sc.patExcPct != null) {
            return `<strong>${sc.eqaoAvgPct}%</strong> (${sc.patExcPct}% exc.)${sysTag}`;
          }
          return `<strong>${sc.eqaoAvgPct}%</strong>${sysTag}`;
        },
        win: isCrossProvince ? -1 : winnerIdx(items.map((n) => n.schools.eqaoAvgPct), false, 3)
      },
      {
        label: isCrossProvince ? 'High School Exam' : sm.hsLabel,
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
              return `<strong>${hs.eqaoAvgPct}%</strong> Pass<br><span style="color:var(--ink-muted);font-size:11.5px">${isCrossProvince ? 'AB Diploma · ' : ''}Avg ${avg} · Exc ${exc}</span>`;
            }
            const va = hs.valueAddPts != null ? (hs.valueAddPts > 0 ? '+' : '') + hs.valueAddPts + ' VA' : '—';
            const g9 = hs.grade9MathPct != null ? hs.grade9MathPct + '%' : '—';
            const os = hs.ossltPct != null ? hs.ossltPct + '%' : '—';
            return `<strong>${hs.eqaoAvgPct}%</strong> (${va})<br><span style="color:var(--ink-muted);font-size:11.5px">${isCrossProvince ? 'ON EQAO · ' : ''}G9 Math ${g9} · OSSLT ${os}</span>`;
          }
          return `${hs.insideCount} inside · closest ${hs.nearestDistKm} km<br><span style="color:var(--ink-muted);font-size:11.5px">Directory only</span>`;
        },
        win: isCrossProvince ? -1 : winnerIdx(items.map((n) => (n.highSchools && (n.highSchools.hasEqao || n.highSchools.hasScores) ? n.highSchools.eqaoAvgPct : null)), false, 3)
      },
      {
        label: 'Public Parks & Reserves',
        fmt: (n) => n.green.publicParkPct != null
          ? `<strong>${n.green.publicParkPct}%</strong> (${n.green.publicParkHa.toLocaleString()} ha)`
          : '<span style="color:var(--ink-muted)">Pending GIS (neutral)</span>',
        win: winnerIdx(items.map((n) => n.green.publicParkPct), false, 3)
      },
      {
        label: 'Walkable Amenities (StatCan PMD)',
        fmt: (n) => {
          const am = n.amenities;
          if (!am) return '<span style="color:var(--ink-muted)">N/A</span>';
          const grTxt = am.grocery != null ? `Grocery ${am.grocery}` : 'Grocery —';
          const phTxt = am.pharmacy != null ? `Pharmacy ${am.pharmacy}` : 'Pharmacy —';
          return `<strong>${am.walkAccessScore}/100</strong><br><span style="color:var(--ink-muted);font-size:11.5px">${grTxt} · ${phTxt} · ${am.amenityDensePct}% amenity-dense</span>`;
        },
        win: winnerIdx(items.map((n) => (n.amenities ? n.amenities.walkAccessScore : null)), false, 4)
      },
      {
        label: 'Winter Jan Mean & Hospital',
        fmt: (n) => `${n.climate.janMeanC}°C Jan · Hospital ${n.civic.hospitalDistKm} km`,
        win: winnerIdx(items.map((n) => n.civic.hospitalDistKm), true, 1.5)
      }
    ];

    const crossNotice = isCrossMetro
      ? `<div class="visitor-banner" style="margin-bottom:12px">
           <strong>Cross-Metro Comparison:</strong> Anchored Fit Scores (0–100) and monthly costs use each area's own provincial 2026 tax brackets, CMHC Oct 2026 zone rents, and metro routing bundle.${
             isCrossProvince
               ? ' Because provincial school exams (ON EQAO, BC FSA/Grad, AB PAT/Diploma) measure different standards, winner highlights are disabled on exam rows.'
               : ''
           }
         </div>`
      : '';

    return `
      ${crossNotice}
      <div style="overflow-x:auto">
        <table class="compare-table">
          <thead>
            <tr>
              <th>Official Open-Data Metric</th>
              ${items
                .map(
                  (n) => `
                  <th>
                    ${isCrossMetro && n._metroLabel ? `<span class="compare-metro-pill">${escapeHtml(n._metroLabel)} · ${escapeHtml(n._province || '')}</span><br />` : ''}
                    <strong>${escapeHtml(n.name)}</strong><br />
                    <span style="font-size:12px;color:var(--ink-muted)">${escapeHtml(n.region)} · ${escapeHtml(n.geoLevel)}</span><br />
                    <button type="button" class="compare-remove" data-remove-compare="${escapeHtml(n._compareKey || n.id)}">Remove</button>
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
