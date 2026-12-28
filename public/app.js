'use strict';

(function () {
  const S = window.CanliveScoring;
  const U = window.CanliveUrlState;
  const R = window.CanliveRenderers;
  const A = window.CanliveAffordability;
  const I = window.CanliveI18n;
  const G = window.CanliveGuide;
  const preferences = G.storage(window);
  const shared = Boolean(window.location.search);
  const initialQuery = window.location.search || preferences.saved();
  let remember = !shared && Boolean(initialQuery);
  const DATA_V = '20261228f';

  const state = {
    metroId: 'gta',
    config: null,
    metros: [],
    metroCache: {},
    meta: null,
    dimensions: [],
    personas: [],
    dealBreakers: [],
    rawNeighbourhoods: [],
    scored: [],
    aqhiCache: {},
    aqhiStations: [],
    aqhiFetchedAt: null,
    boundariesGeo: null,
    region: 'ALL',
    search: '',
    activePersona: 'balanced',
    weights: {},
    vetoes: {},
    showVetoed: true,
    selectedId: null,
    compareIds: [],
    housingMode: 'all',
    rentBedrooms: '2br',
    rentBasis: 'vacant',
    commuteMode: 'transit',
    routingMatrix: null,
    commuteAnchorId: 'union',
    commuteAnchor2Id: null,
    compareBasis: 'downtown',
    customAnchor: null,
    mapLayer: 'fit',
    lang: 'en',
    dossierTab: 'overview',
    openPopover: null,
    overlaysOpen: false,
    quickStartDismissed: false,
    budgetCustomized: false,
    showingSampleCompare: false,
    mobileView: 'map',
    budget: A ? { ...A.DEFAULT_BUDGET } : { grossIncome: 120000, downPayment: 100000, interestRate: 4.5, earners: 1, commuters: 1, officeDays: 5, enforceCap: false, maxMonthlyCost: null },
    overlays: { transit: false, risk: false, schools: false, highSchools: false },
    overlayData: {}
  };

  let map = null;
  let mapLoaded = false;
  let hoverPopup = null;
  let anchorMarker = null;
  let activePointHover = false;
  let metroRequestSeq = 0;
  let metroAbortController = null;

  const GTA_CENTER = [-79.36, 43.76];
  const GTA_ZOOM = 8.35;
  const TORONTO_CENTER = [-79.3832, 43.702];
  const TORONTO_ZOOM = 10.35;

  const REGION_VIEWS = {
    ALL: { center: GTA_CENTER, zoom: GTA_ZOOM },
    Toronto: { center: TORONTO_CENTER, zoom: TORONTO_ZOOM },
    Peel: { center: [-79.74, 43.74], zoom: 9.7 },
    York: { center: [-79.42, 44.02], zoom: 9.4 },
    Halton: { center: [-79.82, 43.49], zoom: 9.8 },
    Durham: { center: [-78.90, 44.04], zoom: 9.2 }
  };

  const $ = (id) => document.getElementById(id);

  function showToast(msg) {
    const el = $('toast');
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => {
      el.hidden = true;
    }, 2600);
  }

  const escapeHtml = R.escapeHtml;

  function getMetroAnchors() {
    return (state.meta && Array.isArray(state.meta.commuteAnchors) && state.meta.commuteAnchors.length > 0)
      ? state.meta.commuteAnchors
      : S.COMMUTE_ANCHORS;
  }

  function getSchoolMetrics() {
    if (state.meta && state.meta.schoolMetrics) return state.meta.schoolMetrics;
    return {
      hasScores: true,
      province: 'ON',
      elemLabel: 'Elementary EQAO (Gr. 3/6)',
      hsLabel: 'High School EQAO (Gr. 9 Math & OSSLT)',
      hsCol1: 'G9 Math',
      hsCol2: 'OSSLT',
      hsCol3: 'Avg',
      hsCol4: 'VA pts',
      hasValueAdd: true
    };
  }

  function getActiveCommuteAnchor2() {
    if (!state.commuteAnchor2Id || !state.budget || state.budget.commuters !== 2) return null;
    if (state.commuteAnchor2Id === state.commuteAnchorId) return null;
    return getMetroAnchors().find((a) => a.id === state.commuteAnchor2Id) || null;
  }

  function getActiveCommuteAnchor() {
    if (state.commuteAnchorId === 'custom' && state.customAnchor) {
      return state.customAnchor;
    }
    const anchors = getMetroAnchors();
    return anchors.find((a) => a.id === state.commuteAnchorId) || anchors[0];
  }

  function getMetroView() {
    if (state.meta && Array.isArray(state.meta.center)) {
      return { center: state.meta.center, zoom: state.meta.zoom || 10.0 };
    }
    return { center: GTA_CENTER, zoom: GTA_ZOOM };
  }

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

  function nearestAqhi(lat, lng) {
    if (!state.aqhiStations || state.aqhiStations.length === 0) return null;
    let best = null;
    let bestD = Infinity;
    for (const st of state.aqhiStations) {
      const d = haversineKm(lat, lng, st.lat, st.lng);
      if (d < bestD) {
        bestD = d;
        best = st;
      }
    }
    return best;
  }

  function readUrlState() {
    const regions = (state.meta && Array.isArray(state.meta.regions) && state.meta.regions.length > 0)
      ? state.meta.regions
      : ['Toronto', 'Peel', 'York', 'Halton', 'Durham'];
    const parsed = U.parseUrlState(initialQuery, {
      metroId: state.metroId,
      personas: state.personas,
      dimensions: state.dimensions,
      dealBreakers: state.dealBreakers,
      regions,
      commuteAnchors: getMetroAnchors(),
      neighbourhoods: state.rawNeighbourhoods
    });
    state.activePersona = parsed.activePersona;
    state.weights = parsed.weights;
    state.vetoes = parsed.vetoes;
    state.region = parsed.region;
    state.housingMode = parsed.housingMode;
    state.rentBedrooms = parsed.rentBedrooms || '2br';
    state.rentBasis = parsed.rentBasis || 'vacant';
    state.commuteMode = parsed.commuteMode || 'transit';
    state.commuteAnchorId = parsed.commuteAnchorId;
    state.commuteAnchor2Id = parsed.commuteAnchor2Id || null;
    state.compareBasis = parsed.compareBasis || 'downtown';
    state.customAnchor = parsed.customAnchor;
    state.selectedId = parsed.selectedId;
    state.compareIds = Array.isArray(parsed.compareIds)
      ? parsed.compareIds.map((tok) => (tok.includes(':') ? tok : `${state.metroId}:${tok}`))
      : [];
    if (parsed.budget) state.budget = { ...parsed.budget };
    state.budgetCustomized = /[?&](inc|dp|ir|ne|nc|od|mb)=/.test(initialQuery);
    if (parsed.mapLayer) state.mapLayer = parsed.mapLayer;
    if (parsed.lang) state.lang = parsed.lang;
  }

  function tr(key) {
    return I ? I.t(key, state.lang) : key;
  }

  function applyLanguage() {
    if (!I) return;
    const isFr = state.lang === 'fr';
    document.documentElement.lang = isFr ? 'fr-CA' : 'en-CA';
    const langBtn = $('btn-lang');
    if (langBtn) langBtn.textContent = isFr ? 'EN' : 'FR';
    const sIn = $('search-input');
    if (sIn) sIn.placeholder = tr('searchPlaceholder');
    if ($('btn-share')) {
      $('btn-share').textContent = tr('shareBtnShort');
      $('btn-share').title = tr('shareBtn');
    }
    const cmpBtn = $('btn-compare');
    if (cmpBtn) cmpBtn.innerHTML = `${escapeHtml(tr('compareBtn'))} (<span id="compare-count">${state.compareIds.length}</span>/3)`;
    if ($('btn-quick-afford')) $('btn-quick-afford').textContent = tr('quickAfford');
    if ($('budget-cap-label')) $('budget-cap-label').textContent = tr('monthlyCap');
    if ($('btn-reset-budget')) $('btn-reset-budget').textContent = tr('reset');
    if ($('btn-reset-weights')) $('btn-reset-weights').textContent = tr('reset');
    if ($('btn-clear-vetoes')) $('btn-clear-vetoes').textContent = tr('clearAll');
    if ($('compare-modal-title')) $('compare-modal-title').textContent = tr('compareTitle');
    if ($('method-modal-title')) $('method-modal-title').textContent = tr('methodTitle');
    document.querySelectorAll('[data-i18n]').forEach((el) => {
      el.textContent = tr(el.dataset.i18n);
    });
    document.querySelectorAll('[data-i18n-html]').forEach((el) => {
      el.innerHTML = tr(el.dataset.i18nHtml);
    });
    document.querySelectorAll('[data-lang-only]').forEach((el) => {
      el.hidden = el.dataset.langOnly !== state.lang;
    });
    const fitBtn = $('btn-fit-gta');
    if (fitBtn) fitBtn.textContent = tr('resetView');
    const lt = document.querySelector('.legend-title');
    if (lt) lt.textContent = tr('legendTitle');
    const lv = document.querySelector('.legend-veto-row span:last-child');
    if (lv) lv.textContent = tr('legendVeto');
    updateFilterSummary();
    updateOverlaysCount();
    renderMethodSources();
  }

  function updateOverlaysCount() {
    const cnt = Object.values(state.overlays).filter(Boolean).length;
    const badge = $('overlays-count');
    if (badge) {
      badge.textContent = String(cnt);
      badge.hidden = cnt === 0;
    }
  }

  function closeAllPopovers() {
    state.openPopover = null;
    document.querySelectorAll('.filter-popover').forEach((p) => { p.hidden = true; });
    document.querySelectorAll('[data-pop-trigger]').forEach((b) => {
      b.setAttribute('aria-expanded', 'false');
      b.classList.remove('is-open');
    });
  }

  function openPopover(name) {
    if (!name || state.openPopover === name) {
      closeAllPopovers();
      return;
    }
    setOverlaysOpen(false);
    closeAllPopovers();
    const pop = $('pop-' + name);
    const btn = $('btn-pop-' + name);
    if (!pop || !btn) return;
    state.openPopover = name;
    pop.hidden = false;
    btn.setAttribute('aria-expanded', 'true');
    btn.classList.add('is-open');
  }

  function setOverlaysOpen(open) {
    state.overlaysOpen = Boolean(open);
    if (state.overlaysOpen) closeAllPopovers();
    const pop = $('map-overlays-bar');
    if (pop) pop.hidden = !state.overlaysOpen;
    const btn = $('btn-overlays-toggle');
    if (btn) {
      btn.setAttribute('aria-expanded', String(state.overlaysOpen));
      btn.classList.toggle('active', state.overlaysOpen);
    }
  }

  function setMobileView(view) {
    const valid = view === 'list' ? 'list' : 'map';
    state.mobileView = valid;
    const ws = $('main-workspace');
    if (ws) ws.dataset.mobileView = valid;
    document.querySelectorAll('#mobile-view-bar .mob-view-btn').forEach((b) => {
      b.classList.toggle('active', b.dataset.mobileView === valid);
    });
    if (valid === 'map' && map) {
      setTimeout(() => map.resize(), 80);
    }
  }

  function buildActiveFilterChips() {
    const chips = [];
    const isFr = state.lang === 'fr';
    const bedLabels = { studio: tr('bedStudio'), '1br': tr('bed1br'), '2br': tr('bed2br'), '3br': tr('bed3br') };
    const modeLabels = { rent: tr('modeRent'), condo: tr('modeCondo'), freehold: tr('modeFreehold') };
    if (state.housingMode !== 'all') {
      const basisShort = state.rentBasis === 'occupied' ? ` · ${tr('basisOccupied')}` : (state.rentBasis === 'condo' ? ` · ${tr('basisCondo')}` : '');
      const lbl = state.housingMode === 'rent'
        ? `${modeLabels.rent} · ${bedLabels[state.rentBedrooms] || '2BR'}${basisShort}`
        : (modeLabels[state.housingMode] || state.housingMode);
      chips.push({ key: 'housing', label: lbl });
    }
    if (state.budget && state.budget.enforceCap && state.budget.maxMonthlyCost) {
      const cap = state.budget.maxMonthlyCost.toLocaleString(state.lang + '-CA');
      chips.push({ key: 'cap', label: isFr ? `≤ ${cap} $/mois` : `≤ $${cap}/mo` });
    }
    if (state.budget) {
      if (state.budget.grossIncome !== 120000) {
        chips.push({ key: 'income', label: isFr ? `Revenu ${Math.round(state.budget.grossIncome / 1000)} k$` : `Income $${Math.round(state.budget.grossIncome / 1000)}k` });
      }
      if (state.budget.commuters === 0) {
        chips.push({ key: 'remote', label: isFr ? 'Télétravail' : 'Remote ($0)' });
      } else if (state.budget.officeDays < 5) {
        chips.push({ key: 'odays', label: isFr ? `${state.budget.officeDays} j bureau/sem.` : `${state.budget.officeDays} office days/wk` });
      }
    }
    if (state.region !== 'ALL') {
      chips.push({ key: 'region', label: state.region });
    }
    const primaryAnchor = getMetroAnchors()[0];
    if (state.commuteAnchorId && primaryAnchor && state.commuteAnchorId !== primaryAnchor.id) {
      const anc = getActiveCommuteAnchor();
      chips.push({ key: 'anchor', label: `${tr('toPrefix')}${anc.short || anc.label}` });
    }
    if (state.commuteMode !== 'transit') {
      chips.push({ key: 'cmode', label: state.commuteMode === 'drive' ? tr('cmodeDrive') : tr('cmodeBest') });
    }
    if (state.activePersona && state.activePersona !== 'balanced') {
      const pObj = state.personas.find((p) => p.id === state.activePersona);
      chips.push({
        key: 'persona',
        label: pObj ? (I ? I.localizePersonaName(pObj, state.lang) : pObj.name) : tr('customWeightsChip')
      });
    }
    for (const dbId of Object.keys(state.vetoes)) {
      const db = state.dealBreakers.find((x) => x.id === dbId);
      const val = state.vetoes[dbId];
      let lbl = db ? (I ? I.localizeDealBreakerLabel(db, state.lang) : db.label) : dbId;
      if (dbId === 'maxUnionMins' && Number.isFinite(val)) {
        lbl = isFr ? `≤ ${val} min trajet` : `≤ ${val} min commute`;
      } else if (db && db.type === 'range' && Number.isFinite(val)) {
        lbl = `${lbl}: ${val}${db.unit === '%' ? '%' : ' ' + db.unit}`;
      }
      chips.push({ key: `veto:${dbId}`, label: lbl });
    }
    return chips;
  }

  function renderActiveFilterChips() {
    const bar = $('active-filters-bar');
    const wrap = $('active-filter-chips');
    if (!bar || !wrap) return;
    const chips = buildActiveFilterChips();
    bar.hidden = chips.length === 0;
    wrap.innerHTML = chips
      .map((c) => `<button type="button" class="af-chip" data-clear-chip="${escapeHtml(c.key)}" title="${escapeHtml(c.label)}"><span>${escapeHtml(c.label)}</span><span class="af-x" aria-hidden="true">×</span></button>`)
      .join('');
  }

  function updateFilterSummary() {
    const isFr = state.lang === 'fr';
    const rentRow = $('rent-unit-row');
    if (rentRow) rentRow.hidden = state.housingMode !== 'rent';
    const basisRow = $('rent-basis-row');
    if (basisRow) basisRow.hidden = state.housingMode !== 'rent';

    // Pill 1: Housing
    const bedLabels = { studio: tr('bedStudio'), '1br': tr('bed1br'), '2br': tr('bed2br'), '3br': tr('bed3br') };
    const modeLabels = { all: tr('modeAll'), rent: tr('modeRent'), condo: tr('modeCondo'), freehold: tr('modeFreehold') };
    const hBtn = $('btn-pop-housing');
    const hLbl = $('fp-housing-label');
    if (hLbl) {
      const basisShort = state.rentBasis === 'occupied' ? ` · ${tr('basisOccupied')}` : (state.rentBasis === 'condo' ? ` · ${tr('basisCondo')}` : '');
      hLbl.textContent = state.housingMode === 'rent'
        ? `${modeLabels.rent} · ${bedLabels[state.rentBedrooms] || '2BR'}${basisShort}`
        : (modeLabels[state.housingMode] || tr('modeAll'));
    }
    if (hBtn) hBtn.classList.toggle('is-active', state.housingMode !== 'all');

    // Pill 2: Budget
    const bBtn = $('btn-pop-budget');
    const bLbl = $('fp-budget-label');
    const budgetActive = Boolean(
      (state.budget && state.budget.enforceCap && state.budget.maxMonthlyCost) ||
      (state.budget && (state.budget.grossIncome !== 120000 || state.budget.commuters === 0 || state.budget.officeDays < 5 || state.budget.downPayment !== 100000 || Math.abs(state.budget.interestRate - 4.5) >= 0.05 || state.budget.earners === 2))
    );
    if (bLbl) {
      if (state.budget && state.budget.enforceCap && state.budget.maxMonthlyCost) {
        const cap = state.budget.maxMonthlyCost.toLocaleString(state.lang + '-CA');
        bLbl.textContent = isFr ? `≤ ${cap} $/m` : `≤ $${cap}/mo`;
      } else if (state.budget && state.budget.grossIncome !== 120000) {
        bLbl.textContent = isFr ? `${Math.round(state.budget.grossIncome / 1000)} k$/an` : `$${Math.round(state.budget.grossIncome / 1000)}k/yr`;
      } else {
        bLbl.textContent = tr('pillBudget');
      }
    }
    if (bBtn) bBtn.classList.toggle('is-active', budgetActive);

    // Pill 3: Commute
    const primaryAnchor = getMetroAnchors()[0];
    const cBtn = $('btn-pop-commute');
    const cLbl = $('fp-commute-label');
    const maxMins = Number.isFinite(state.vetoes.maxUnionMins) ? state.vetoes.maxUnionMins : null;
    const cActive = Boolean(
      state.commuteMode !== 'transit' ||
      (primaryAnchor && state.commuteAnchorId !== primaryAnchor.id) ||
      state.commuteAnchor2Id ||
      maxMins != null
    );
    if (cLbl) {
      if (cActive) {
        const parts = [];
        if (maxMins != null) parts.push(`≤${maxMins}m`);
        if (state.commuteMode !== 'transit') parts.push(state.commuteMode === 'drive' ? tr('cmodeDrive') : tr('cmodeBest'));
        if (primaryAnchor && state.commuteAnchorId !== primaryAnchor.id) parts.push(getActiveCommuteAnchor().short);
        cLbl.textContent = parts.length ? parts.join(' · ') : tr('pillCommute');
      } else {
        cLbl.textContent = tr('pillCommute');
      }
    }
    if (cBtn) cBtn.classList.toggle('is-active', cActive);

    // Sync quick max-commute control inside Commute popover
    const cmEn = $('commute-max-enable');
    const cmRng = $('commute-max-range');
    const cmOut = $('commute-max-readout');
    const cmCard = $('commute-max-card');
    if (cmEn) cmEn.checked = maxMins != null;
    if (cmRng) {
      cmRng.disabled = maxMins == null;
      if (maxMins != null) cmRng.value = String(maxMins);
    }
    if (cmOut) cmOut.textContent = maxMins != null ? `${maxMins} min` : tr('maxCommuteAny');
    if (cmCard) cmCard.classList.toggle('enabled', maxMins != null);

    // Pill 4: Filters (Region, Persona, Must-Haves)
    const nonCommuteVetoes = Object.keys(state.vetoes).filter((k) => k !== 'maxUnionMins').length;
    const fCount = (state.region !== 'ALL' ? 1 : 0) + (state.activePersona !== 'balanced' ? 1 : 0) + nonCommuteVetoes;
    const fBtn = $('btn-pop-filters');
    const fBadge = $('filters-badge');
    if (fBadge) {
      fBadge.textContent = String(fCount);
      fBadge.hidden = fCount === 0;
    }
    if (fBtn) fBtn.classList.toggle('is-active', fCount > 0);

    renderActiveFilterChips();
  }

  function parseCompareKey(key, fallbackMetro = state.metroId) {
    if (typeof key === 'string' && key.includes(':')) {
      const [mId, aId] = key.split(':');
      return { metroId: mId, areaId: aId };
    }
    return { metroId: fallbackMetro, areaId: key };
  }

  function makeCompareKey(metroId, areaId) {
    return `${metroId}:${areaId}`;
  }

  function buildShareUrl() {
    return U.serializeUrlState(state, {
      origin: window.location.origin,
      pathname: window.location.pathname,
      personas: state.personas,
      dimensions: state.dimensions
    });
  }

  function applyPersona(personaId, triggerRender = true) {
    const p = state.personas.find((x) => x.id === personaId);
    if (!p) return;
    state.activePersona = p.id;
    state.weights = { ...p.weights };
    state.vetoes = { ...p.vetoes };
    if (triggerRender) {
      renderControls();
      recomputeAndRender();
    }
  }

  function getFilteredScored() {
    const q = state.search.trim().toLowerCase();
    return state.scored.filter((n) => {
      if (state.region !== 'ALL' && n.region !== state.region) return false;
      if (!state.showVetoed && n.isVetoed) return false;
      if (!q) return true;
      const hay = [
        n.name,
        n.region,
        n.municipality,
        n.subArea,
        n.geoLevel,
        n.transit.nearestStation,
        n.transit.nearestLine,
        ...(n.transit.stationsInside || []),
        ...(n.green.majorParks || []),
        ...(n.schools.topSchools || []),
        ...(n.highSchools && Array.isArray(n.highSchools.list) ? n.highSchools.list.map((h) => h.name) : [])
      ]
        .join(' ')
        .toLowerCase();
      return hay.includes(q);
    });
  }

  // MapLibre GL JS + OpenFreeMap Positron (100% free vector tiles, ZERO API key)
  function initMap() {
    map = new maplibregl.Map({
      container: 'gta-map',
      style: 'https://tiles.openfreemap.org/styles/positron',
      center: GTA_CENTER,
      zoom: GTA_ZOOM,
      minZoom: 7.8,
      maxZoom: 15.5,
      attributionControl: true
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-left');

    hoverPopup = new maplibregl.Popup({
      closeButton: false,
      closeOnClick: false,
      offset: 10,
      className: 'nl-map-popup'
    });

    map.on('load', () => {
      mapLoaded = true;
      if (state.boundariesGeo && state.scored.length > 0) {
        setupMapLayers();
        updateMapData(getFilteredScored());
      }
    });
  }

  function setupMapLayers() {
    if (!mapLoaded || !state.boundariesGeo || map.getSource('gta-areas')) return;

    const firstSymbol = (map.getStyle().layers || []).find((l) => l.type === 'symbol');
    const beforeId = firstSymbol ? firstSymbol.id : undefined;

    map.addSource('gta-areas', {
      type: 'geojson',
      data: state.boundariesGeo,
      promoteId: 'featureId'
    });

    map.addLayer(
      {
        id: 'areas-fill',
        type: 'fill',
        source: 'gta-areas',
        paint: {
          'fill-color': ['coalesce', ['get', 'fillColor'], '#CBD5E1'],
          'fill-opacity': [
            'case',
            ['==', ['get', 'hidden'], true], 0.04,
            ['==', ['get', 'isSelected'], true], 0.82,
            ['==', ['get', 'isVetoed'], true], 0.22,
            ['==', ['get', 'geoLevel'], 'Municipality'], 0.56,
            0.70
          ]
        }
      },
      beforeId
    );

    map.addLayer(
      {
        id: 'areas-outline',
        type: 'line',
        source: 'gta-areas',
        paint: {
          'line-color': [
            'case',
            ['==', ['get', 'isSelected'], true], '#141B22',
            ['==', ['get', 'isVetoed'], true], '#B8422B',
            ['==', ['get', 'geoLevel'], 'Municipality'], '#334155',
            '#FFFFFF'
          ],
          'line-width': [
            'case',
            ['==', ['get', 'isSelected'], true], 2.8,
            ['==', ['get', 'geoLevel'], 'Municipality'], 1.35,
            0.75
          ],
          'line-opacity': [
            'case',
            ['==', ['get', 'hidden'], true], 0.12,
            0.95
          ]
        }
      },
      beforeId
    );

    map.addLayer({
      id: 'areas-hover',
      type: 'line',
      source: 'gta-areas',
      paint: {
        'line-color': '#141B22',
        'line-width': 2.3
      },
      filter: ['==', ['get', 'featureId'], -1]
    });

    map.on('mousemove', 'areas-fill', (e) => {
      if (activePointHover || !e.features || !e.features.length) return;
      const ft = e.features[0];
      const fid = ft.properties.featureId;
      map.getCanvas().style.cursor = 'pointer';
      map.setFilter('areas-hover', ['==', ['get', 'featureId'], fid]);

      const n = state.scored.find((x) => x.featureId === fid);
      if (!n) return;
      const isFr = state.lang === 'fr';
      const cMins = n.commute ? n.commute.mins : n.transit.doorToUnionMins;
      const cLbl = n.commute ? n.commute.anchorShort : 'Union';
      const cTxt = n.commute && n.commute.status === 'no_transit_route'
        ? (isFr ? `Sans TC vers ${escapeHtml(cLbl)}` : `No transit to ${escapeHtml(cLbl)}`)
        : `${cMins != null ? cMins + 'm' : (isFr ? 'N/D' : 'N/A')} ${escapeHtml(cLbl)}`;
      let layerLine = '';
      if (state.mapLayer === 'monthly_cost') {
        layerLine = n.affordability && n.affordability.totalMonthly != null
          ? (isFr ? `Est. ${n.affordability.totalMonthly.toLocaleString()} $/mois` : `Est. $${n.affordability.totalMonthly.toLocaleString()}/mo`)
          : (isFr ? 'Coût N/D (données insuff.)' : 'Cost N/A (insufficient data)');
      } else if (state.mapLayer === 'leftover') {
        layerLine = n.affordability && n.affordability.leftoverMonthly != null
          ? (isFr
              ? `${n.affordability.leftoverMonthly >= 0 ? '+' : '−'}${Math.abs(n.affordability.leftoverMonthly).toLocaleString()} $/mois rest.`
              : `${n.affordability.leftoverMonthly >= 0 ? '+' : '−'}$${Math.abs(n.affordability.leftoverMonthly).toLocaleString()}/mo left`)
          : (isFr ? 'Reste N/D' : 'Leftover N/A');
      } else if (state.mapLayer === 'price') {
        const pv = state.housingMode === 'condo'
          ? (n.census.medianApartmentValue ?? n.census.medianDwellingValue)
          : state.housingMode === 'freehold'
          ? (n.census.medianGroundOrientedValue ?? n.census.medianDwellingValue)
          : n.census.medianDwellingValue;
        layerLine = pv
          ? (isFr ? `Prix ${Math.round(pv / 1000).toLocaleString()} k$` : `Price $${Math.round(pv / 1000).toLocaleString()}k`)
          : (isFr ? 'Prix N/D' : 'Price N/A');
      } else if (state.mapLayer === 'evidence') {
        const ev = n.housing && n.housing.evidence;
        const conf = (n.housing && n.housing.confidence) || 'low';
        const priceLbl = ev ? (I && typeof I.localizeScope === 'function' ? I.localizeScope(ev.price, state.lang) : ev.price) : '';
        layerLine = isFr
          ? `Fiabilité : ${I ? I.localizeConfidence(conf, 'fr') : conf}${priceLbl ? ` (${priceLbl})` : ''}`
          : `Evidence: ${conf}${priceLbl ? ` (${priceLbl})` : ''}`;
      }
      const vReason = I ? I.localizeVetoReason(n.vetoReasons[0], state.lang) : n.vetoReasons[0];
      const status = n.isVetoed && state.mapLayer === 'fit'
        ? `<div style="color:#FFB4A2;margin-top:2px">${escapeHtml(tr('vetoedTag'))}: ${escapeHtml(vReason)}</div>`
        : `<div style="opacity:0.88;margin-top:2px">${layerLine ? escapeHtml(layerLine) + ' · ' : ''}${escapeHtml(n.region)} · ${cTxt} · ${isFr ? 'IGC' : 'CSI'} ${n.crime.csi2025} · ${isFr ? 'Taxe' : 'Tax'} ${n.taxRate2026.toFixed(2)}%</div>`;

      hoverPopup
        .setLngLat(e.lngLat)
        .setHTML(`<strong>${escapeHtml(n.name)}</strong> (${escapeHtml(n.geoLevel)}) · <strong>${n.fitScore}/100</strong>${status}`)
        .addTo(map);
    });

    map.on('mouseleave', 'areas-fill', () => {
      map.getCanvas().style.cursor = '';
      map.setFilter('areas-hover', ['==', ['get', 'featureId'], -1]);
      if (!activePointHover) hoverPopup.remove();
    });

    map.on('click', 'areas-fill', (e) => {
      if (!e.features || !e.features.length) return;
      const id = e.features[0].properties.id;
      if (id) {
        closeAllPopovers();
        selectNeighbourhood(id, false);
      }
    });
  }

  async function loadConfig() {
    if (state.config) return state.config;
    const resp = await fetch(`./data/config.json?v=${DATA_V}`);
    if (!resp.ok) throw new Error(`Config HTTP ${resp.status}`);
    const cfg = await resp.json();
    state.config = cfg;
    return cfg;
  }

  async function fetchLiveAqhiDirect(metroId) {
    const now = Date.now();
    const prev = state.aqhiCache[metroId];
    if (prev && now - prev.fetchedAtMs < 30 * 60 * 1000 && prev.stations.length > 0) {
      return prev;
    }
    const metroEntry = state.config && Array.isArray(state.config.metros)
      ? state.config.metros.find((m) => m.id === metroId)
      : null;
    const bbox = (metroEntry && metroEntry.aqhiBbox) || (state.meta && state.meta.aqhiBbox);
    if (!bbox) return prev || { fetchedAtMs: 0, fetchedAt: null, stations: [] };

    try {
      // Plain GET with no custom headers so browser avoids CORS preflight (ECCC returns ACAO: *)
      const url = `https://api.weather.gc.ca/collections/aqhi-observations-realtime/items?f=json&bbox=${encodeURIComponent(bbox)}&limit=250`;
      const resp = await fetch(url);
      if (!resp.ok) throw new Error(`AQHI HTTP ${resp.status}`);
      const json = await resp.json();
      const latestByName = new Map();
      for (const ft of json.features || []) {
        const p = ft.properties || {};
        const coords = ft.geometry && ft.geometry.coordinates;
        if (!coords || p.aqhi == null) continue;
        const name = p.location_name_en || p.location_id;
        const dt = p.observation_datetime || '';
        const existing = latestByName.get(name);
        if (!existing || dt > existing.observedAt) {
          latestByName.set(name, {
            name,
            aqhi: Number(Number(p.aqhi).toFixed(1)),
            observedAt: dt,
            lng: coords[0],
            lat: coords[1]
          });
        }
      }
      const stations = Array.from(latestByName.values());
      if (stations.length > 0) {
        const entry = {
          metroId,
          fetchedAtMs: now,
          fetchedAt: new Date(now).toISOString(),
          stations
        };
        state.aqhiCache[metroId] = entry;
        return entry;
      }
    } catch (_err) {
      // Degrade cleanly when offline or ECCC endpoint is temporarily unreachable
    }
    return prev || { metroId, fetchedAtMs: 0, fetchedAt: null, stations: [] };
  }

  async function fetchOverlay(name) {
    if (state.overlayData[name]) return state.overlayData[name];
    const resp = await fetch(`./data/overlays/${name}.geojson?v=${DATA_V}`);
    if (!resp.ok) throw new Error(`Overlay ${name} HTTP ${resp.status}`);
    const geo = await resp.json();
    state.overlayData[name] = geo;
    return geo;
  }

  function setLayerVis(ids, visible) {
    if (!map || !mapLoaded) return;
    const vis = visible ? 'visible' : 'none';
    ids.forEach((id) => {
      if (map.getLayer(id)) map.setLayoutProperty(id, 'visibility', vis);
    });
  }

  async function ensureTransitOverlay() {
    if (!map || !mapLoaded) return;
    const reqMetro = state.metroId;
    const linesName = reqMetro === 'gta' ? 'transit-lines' : `transit-lines-${reqMetro}`;
    const stationsName = reqMetro === 'gta' ? 'transit-stations' : `transit-stations-${reqMetro}`;
    const [lines, stations] = await Promise.all([
      fetchOverlay(linesName),
      fetchOverlay(stationsName)
    ]);
    if (state.metroId !== reqMetro) return;
    if (!map.getSource('ov-transit-lines')) {
      map.addSource('ov-transit-lines', { type: 'geojson', data: lines });
      map.addSource('ov-transit-stations', { type: 'geojson', data: stations });

      map.addLayer({
        id: 'ov-streetcar-line',
        type: 'line',
        source: 'ov-transit-lines',
        filter: ['in', ['get', 'mode'], ['literal', ['TTC Streetcar', 'Corridor Bus', 'Métrobus']]],
        paint: {
          'line-color': '#C84B31',
          'line-width': ['interpolate', ['linear'], ['zoom'], 9, 0.9, 13, 2.0],
          'line-opacity': 0.72,
          'line-dasharray': [2, 1.5]
        }
      });

      map.addLayer({
        id: 'ov-go-line',
        type: 'line',
        source: 'ov-transit-lines',
        filter: ['in', ['get', 'mode'], ['literal', ['GO Rail', 'Commuter Rail', 'exo Rail', 'Ferry', 'SeaBus']]],
        paint: {
          'line-color': ['coalesce', ['get', 'color'], '#15803D'],
          'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.0, 13, 3.6],
          'line-opacity': 0.9
        }
      });

      map.addLayer({
        id: 'ov-subway-line',
        type: 'line',
        source: 'ov-transit-lines',
        filter: ['in', ['get', 'mode'], ['literal', ['TTC Subway', 'SkyTrain', 'STM Métro', 'CTrain', 'O-Train', 'LRT', 'Rapid Transit']]],
        paint: {
          'line-color': ['coalesce', ['get', 'color'], '#D4A106'],
          'line-width': ['interpolate', ['linear'], ['zoom'], 8, 2.4, 13, 4.4],
          'line-opacity': 0.95
        }
      });

      map.addLayer({
        id: 'ov-station-dots',
        type: 'circle',
        source: 'ov-transit-stations',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 8, 3.2, 12, 5.8],
          'circle-color': '#FFFFFF',
          'circle-stroke-width': 2.2,
          'circle-stroke-color': ['coalesce', ['get', 'color'], '#15803D']
        }
      });

      map.on('mouseenter', 'ov-station-dots', (e) => {
        if (!e.features || !e.features.length) return;
        activePointHover = true;
        map.getCanvas().style.cursor = 'pointer';
        const p = e.features[0].properties;
        const isFr = state.lang === 'fr';
        const unionLine = p.unionMins != null
          ? `<br/>${isFr ? 'Prévu vers Union' : 'Scheduled to Union'}: <strong>${p.unionMins} min</strong>`
          : '';
        hoverPopup
          .setLngLat(e.features[0].geometry.coordinates)
          .setHTML(`<strong>${escapeHtml(p.name)}</strong><div style="opacity:0.9;margin-top:2px">${escapeHtml(p.mode)} · ${escapeHtml(p.line)}${unionLine}</div>`)
          .addTo(map);
      });
      map.on('mouseleave', 'ov-station-dots', () => {
        activePointHover = false;
        map.getCanvas().style.cursor = '';
        hoverPopup.remove();
      });
    } else {
      map.getSource('ov-transit-lines').setData(lines);
      map.getSource('ov-transit-stations').setData(stations);
    }
    setLayerVis(['ov-streetcar-line', 'ov-go-line', 'ov-subway-line', 'ov-station-dots'], state.metroId === reqMetro && state.overlays.transit);
  }

  async function ensureRiskOverlay() {
    if (!map || !mapLoaded) return;
    if (state.metroId !== 'gta') {
      setLayerVis(['ov-valley-fill', 'ov-valley-line', 'ov-flight-zone', 'ov-flight-zone-line', 'ov-flight-runway'], false);
      return;
    }
    if (!map.getSource('ov-risk')) {
      const geo = await fetchOverlay('risk-corridors');
      if (!map.getSource('ov-risk')) {
      map.addSource('ov-risk', { type: 'geojson', data: geo });

      map.addLayer({
        id: 'ov-valley-fill',
        type: 'fill',
        source: 'ov-risk',
        filter: ['==', ['get', 'kind'], 'valley'],
        paint: {
          'fill-color': '#15803D',
          'fill-opacity': 0.22
        }
      });
      map.addLayer({
        id: 'ov-valley-line',
        type: 'line',
        source: 'ov-risk',
        filter: ['==', ['get', 'kind'], 'valley'],
        paint: {
          'line-color': '#166534',
          'line-width': 1.1,
          'line-opacity': 0.65
        }
      });
      map.addLayer({
        id: 'ov-flight-zone',
        type: 'fill',
        source: 'ov-risk',
        filter: ['==', ['get', 'kind'], 'flight-zone'],
        paint: {
          'fill-color': '#C84B31',
          'fill-opacity': 0.12
        }
      });
      map.addLayer({
        id: 'ov-flight-zone-line',
        type: 'line',
        source: 'ov-risk',
        filter: ['==', ['get', 'kind'], 'flight-zone'],
        paint: {
          'line-color': '#C84B31',
          'line-width': 1.6,
          'line-dasharray': [4, 3],
          'line-opacity': 0.85
        }
      });
      map.addLayer({
        id: 'ov-flight-runway',
        type: 'fill',
        source: 'ov-risk',
        filter: ['==', ['get', 'kind'], 'flight-runway'],
        paint: {
          'fill-color': '#B91C1C',
          'fill-opacity': 0.16
        }
      });
      }
    }
    setLayerVis(['ov-valley-fill', 'ov-valley-line', 'ov-flight-zone', 'ov-flight-zone-line', 'ov-flight-runway'], state.metroId === 'gta' && state.overlays.risk);
  }

  async function ensureSchoolsOverlay() {
    if (!map || !mapLoaded) return null;
    if (!['gta', 'ottawa', 'vancouver', 'calgary', 'hamilton'].includes(state.metroId)) {
      setLayerVis(['ov-schools-dots'], false);
      return null;
    }
    const reqMetro = state.metroId;
    const name = `schools-${reqMetro}`;
    const geo = await fetchOverlay(name);
    if (state.metroId !== reqMetro) return null;
    if (!map.getSource('ov-schools')) {
      map.addSource('ov-schools', { type: 'geojson', data: geo });

      map.addLayer({
        id: 'ov-schools-dots',
        type: 'circle',
        source: 'ov-schools',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 8, 2.2, 11, 4.2, 14, 6.2],
          'circle-color': [
            'case',
            ['!=', ['typeof', ['get', 'e']], 'number'], '#6C7C8C',
            ['==', ['get', 'sys'], 'BC'],
            ['step', ['to-number', ['get', 'e'], 0], '#C84B31', 58, '#D4842A', 68, '#247896', 78, '#0F5C6E'],
            ['step', ['to-number', ['get', 'e'], 0], '#C84B31', 65, '#D4842A', 75, '#247896', 83, '#0F5C6E']
          ],
          'circle-stroke-color': '#FFFFFF',
          'circle-stroke-width': 1.1,
          'circle-opacity': 0.92
        }
      });

      map.on('mouseenter', 'ov-schools-dots', (e) => {
        if (!e.features || !e.features.length) return;
        activePointHover = true;
        map.getCanvas().style.cursor = 'pointer';
        const p = e.features[0].properties;
        const isFr = state.lang === 'fr';
        const frBadge = p.f ? ` <span style="color:#93C5FD">(${isFr ? 'Français' : 'French'})</span>` : '';
        let detail = '';
        if (p.sys === 'BC') {
          const scoreTxt = typeof p.e === 'number' ? `<strong>${p.e}%</strong> ${isFr ? 'En voie+' : 'On-Track+'}` : (isFr ? 'Masqué / N/D' : 'Masked / N/A');
          const scTxt = typeof p.sc === 'number' ? ` · ${isFr ? 'Échelle moy.' : 'Avg Scale'}: <strong>${p.sc}</strong>` : '';
          detail = `${isFr ? 'Primaire' : 'Elementary'} · ${escapeHtml(p.m)}<br/>BC FSA (4e/7e) : ${scoreTxt}${scTxt}`;
        } else if (p.sys === 'AB') {
          const scoreTxt = typeof p.e === 'number' ? `<strong>${p.e}%</strong> ${isFr ? 'Acceptable' : 'Acceptable'}` : (isFr ? 'N/D' : 'N/A');
          const exTxt = typeof p.ex === 'number' ? ` · Excellence : <strong>${p.ex}%</strong>` : '';
          detail = `${isFr ? 'Primaire/sec. 1' : 'Elementary/JH'} · Calgary<br/>Alberta PAT (6e/9e) : ${scoreTxt}${exTxt}`;
        } else {
          const vaTxt = typeof p.v === 'number' ? `${p.v > 0 ? '+' : ''}${p.v} ${isFr ? 'pts VA' : 'pts value-add'}` : (isFr ? 'N/D' : 'N/A');
          detail = `${isFr ? 'Primaire' : 'Elementary'} · ${escapeHtml(p.m)} · ${isFr ? 'OQRE' : 'EQAO'} : <strong>${typeof p.e === 'number' ? p.e + '%' : (isFr ? 'N/D' : 'N/A')}</strong><br/>${isFr ? 'Valeur ajoutée OLS' : 'OLS Value-Add'} : <strong>${vaTxt}</strong>`;
        }
        hoverPopup
          .setLngLat(e.features[0].geometry.coordinates)
          .setHTML(`<strong>${escapeHtml(p.n)}</strong>${frBadge}<div style="opacity:0.9;margin-top:2px">${detail}</div>`)
          .addTo(map);
      });
      map.on('mouseleave', 'ov-schools-dots', () => {
        activePointHover = false;
        map.getCanvas().style.cursor = '';
        hoverPopup.remove();
      });
    } else {
      map.getSource('ov-schools').setData(geo);
    }
    setLayerVis(['ov-schools-dots'], state.metroId === reqMetro && state.overlays.schools);
    return geo;
  }

  async function ensureHighSchoolsOverlay() {
    if (!map || !mapLoaded) return null;
    const reqMetro = state.metroId;
    const name = `high-schools-${reqMetro}`;
    const geo = await fetchOverlay(name);
    if (state.metroId !== reqMetro) return null;
    if (!map.getSource('ov-high-schools')) {
      map.addSource('ov-high-schools', { type: 'geojson', data: geo });

      map.addLayer({
        id: 'ov-high-schools-dots',
        type: 'circle',
        source: 'ov-high-schools',
        paint: {
          'circle-radius': ['interpolate', ['linear'], ['zoom'], 8, 4.5, 11, 6, 14, 8],
          'circle-color': [
            'case',
            ['!=', ['typeof', ['get', 'e']], 'number'], '#7C3AED',
            ['==', ['get', 'sys'], 'BC'],
            ['step', ['to-number', ['get', 'e'], 0], '#C84B31', 50, '#D4842A', 62, '#247896', 74, '#0F5C6E'],
            ['step', ['to-number', ['get', 'e'], 0], '#C84B31', 65, '#D4842A', 75, '#247896', 83, '#0F5C6E']
          ],
          'circle-stroke-color': '#6D28D9',
          'circle-stroke-width': 2,
          'circle-opacity': 0.95
        }
      });

      map.on('mouseenter', 'ov-high-schools-dots', (e) => {
        if (!e.features || !e.features.length) return;
        activePointHover = true;
        map.getCanvas().style.cursor = 'pointer';
        const p = e.features[0].properties;
        const isFr = state.lang === 'fr';
        const frBadge = p.f ? ` <span style="color:#C4B5FD">(${isFr ? 'Français' : 'French'})</span>` : '';
        const enrTxt = p.enr ? ` · ${Number(p.enr).toLocaleString()} ${isFr ? 'élèves' : 'students'}` : '';
        let detail = `<div style="opacity:0.9;margin-top:2px">${escapeHtml(p.b || (isFr ? 'Public' : 'Public'))} · ${escapeHtml(p.m || '')}${enrTxt}`;
        if (p.sys === 'BC' && typeof p.e === 'number') {
          const n10 = typeof p.c1 === 'number' ? `${p.c1}%` : '—';
          const lit = typeof p.c2 === 'number' ? `${p.c2}%` : '—';
          const wTxt = p.w ? ` · ${Number(p.w).toLocaleString()} ${isFr ? 'candidats' : 'writers'}` : '';
          detail += `<br/>${isFr ? 'Numératie 10' : 'Numeracy 10'} : <strong>${n10}</strong> · ${isFr ? 'Littératie 10/12' : 'Literacy 10/12'} : <strong>${lit}</strong><br/>BC Grad Prof.+ : <strong>${p.e}%</strong>${wTxt}`;
        } else if (p.sys === 'AB' && typeof p.e === 'number') {
          const avgTxt = typeof p.c1 === 'number' ? `${p.c1}%` : '—';
          const excTxt = typeof p.c2 === 'number' ? `${p.c2}%` : '—';
          const wTxt = p.w ? ` · ${Number(p.w).toLocaleString()} ${isFr ? 'candidats' : 'writers'}` : '';
          detail += `<br/>${isFr ? 'Moy. examen' : 'Exam Avg'} : <strong>${avgTxt}</strong> · Excellence : <strong>${excTxt}</strong><br/>${isFr ? 'Réussite diplôme' : 'Diploma Pass'} : <strong>${p.e}%</strong>${wTxt}`;
        } else if (typeof p.e === 'number') {
          const g9Txt = typeof p.g9 === 'number' ? `${p.g9}%` : '—';
          const osTxt = typeof p.os === 'number' ? `${p.os}%` : '—';
          const vaTxt = typeof p.v === 'number' ? `${p.v > 0 ? '+' : ''}${p.v} pts` : (isFr ? 'N/D' : 'N/A');
          detail += `<br/>${isFr ? 'Maths 9e' : 'Gr. 9 Math'} : <strong>${g9Txt}</strong> · ${isFr ? 'TPCL 10e' : 'Gr. 10 OSSLT'} : <strong>${osTxt}</strong><br/>${isFr ? 'Moy.' : 'Avg'} : <strong>${p.e}%</strong> · ${isFr ? 'VA secondaire' : 'Secondary VA'} : <strong>${vaTxt}</strong>`;
        } else {
          detail += `<br/>${isFr ? 'Répertoire public secondaire (sans CSV d’examens ouvert)' : 'Public secondary directory (no open provincial exam CSV)'}`;
        }
        detail += '</div>';
        hoverPopup
          .setLngLat(e.features[0].geometry.coordinates)
          .setHTML(`<strong>${escapeHtml(p.n)}</strong>${frBadge}${detail}`)
          .addTo(map);
      });
      map.on('mouseleave', 'ov-high-schools-dots', () => {
        activePointHover = false;
        map.getCanvas().style.cursor = '';
        hoverPopup.remove();
      });
    } else {
      map.getSource('ov-high-schools').setData(geo);
    }
    setLayerVis(['ov-high-schools-dots'], state.metroId === reqMetro && state.overlays.highSchools);
    return geo;
  }

  async function toggleOverlay(key) {
    state.overlays[key] = !state.overlays[key];
    document.querySelectorAll('#map-overlays-bar .overlay-pill').forEach((btn) => {
      const on = !!state.overlays[btn.dataset.overlay];
      btn.classList.toggle('active', on);
      btn.setAttribute('aria-pressed', String(on));
    });
    updateOverlaysCount();
    try {
      const sm = getSchoolMetrics();
      const isFr = state.lang === 'fr';
      let label = '';
      if (key === 'transit') {
        await ensureTransitOverlay();
        label = state.metroId === 'gta'
          ? (isFr ? 'GO Rail, métro et tramway TTC' : 'GO Rail, TTC Subway & Streetcar')
          : (isFr ? 'lignes et stations de transport rapide' : 'Rapid Transit lines & stations');
      } else if (key === 'risk') {
        await ensureRiskOverlay();
        label = isFr ? 'zones aéroport et vallées' : 'Airport Proximity Zones & Valleys';
      } else if (key === 'schools') {
        const geo = await ensureSchoolsOverlay();
        const cnt = geo?.features?.length;
        const sysName = sm.province === 'BC' ? 'BC FSA' : sm.province === 'AB' ? 'Alberta PAT' : (isFr ? 'OQRE' : 'EQAO');
        label = cnt
          ? (isFr ? `${cnt.toLocaleString()} écoles primaires (${sysName})` : `${cnt.toLocaleString()} Elementary ${sysName} Schools`)
          : (isFr ? `écoles primaires (${sysName})` : `Elementary ${sysName} Schools`);
      } else if (key === 'highSchools') {
        const geo = await ensureHighSchoolsOverlay();
        const cnt = geo?.features?.length;
        label = cnt
          ? (isFr ? `${cnt.toLocaleString()} écoles secondaires` : `${cnt.toLocaleString()} High Schools`)
          : (isFr ? 'écoles secondaires' : 'High Schools');
      }
      showToast(isFr
        ? `${state.overlays[key] ? 'Affichage' : 'Masquage'} : ${label}`
        : `${state.overlays[key] ? 'Showing' : 'Hid'} ${label}`);
    } catch (err) {
      console.warn('Overlay toggle error:', err);
      showToast(state.lang === 'fr' ? 'Impossible de charger la couche' : 'Could not load map overlay');
    }
  }

  function updateAnchorMarker() {
    if (!map || !mapLoaded) return;
    const anc = getActiveCommuteAnchor();
    if (!anc || anc.id === 'union') {
      if (anchorMarker) {
        anchorMarker.remove();
        anchorMarker = null;
      }
      return;
    }
    if (!anchorMarker) {
      const el = document.createElement('div');
      el.style.cssText = 'width:16px;height:16px;border-radius:50%;background:#141B22;border:3px solid #FFFFFF;box-shadow:0 2px 8px rgba(0,0,0,0.35);cursor:pointer;';
      el.title = `Workplace Anchor: ${anc.label}`;
      anchorMarker = new maplibregl.Marker({ element: el }).setLngLat([anc.lng, anc.lat]).addTo(map);
    } else {
      anchorMarker.setLngLat([anc.lng, anc.lat]);
      anchorMarker.getElement().title = `Workplace Anchor: ${anc.label}`;
    }
  }

  function renderMapLegend() {
    const legEl = $('map-legend');
    if (!legEl || !S || !S.MAP_LAYER_LEGENDS) return;
    const baseSpec = S.MAP_LAYER_LEGENDS[state.mapLayer] || S.MAP_LAYER_LEGENDS.fit;
    const spec = I ? I.localizeMapLegend(state.mapLayer, baseSpec, state.lang) : baseSpec;
    const swatches = spec.colors.map((c) => `<span class="swatch" style="background:${c}"></span>`).join('');
    const labels = spec.labels.map((l) => `<span>${escapeHtml(l)}</span>`).join('');
    const foot = spec.showVeto
      ? `<div class="legend-veto-row"><span class="swatch-veto"></span><span>${escapeHtml(tr('legendVeto'))}</span></div>`
      : (spec.note ? `<div class="legend-veto-row" style="font-size:10.5px;opacity:0.85"><span>${escapeHtml(spec.note)}</span></div>` : '');
    const titleTip = state.mapLayer === 'fit' ? ` title="${escapeHtml(tr('legendTitleTip'))}" style="cursor:help;text-decoration:underline dotted var(--border-strong)"` : '';
    legEl.innerHTML = `
      <div class="legend-title"${titleTip}>${escapeHtml(spec.title)}</div>
      <div class="legend-scale">${swatches}</div>
      <div class="legend-labels">${labels}</div>
      ${foot}
    `;
  }

  function updateMapData(visibleItems) {
    const activeCount = visibleItems.filter((n) => !n.isVetoed).length;
    const vetoedCount = visibleItems.filter((n) => n.isVetoed).length;
    const mLbl = (state.metros.find((m) => m.id === state.metroId) || { label: 'GTA' }).label;
    $('map-summary-stat').textContent =
      vetoedCount > 0
        ? `${activeCount} ${tr('matchingWord')} · ${vetoedCount} ${tr('vetoedWord')}`
        : (state.lang === 'fr'
            ? `${visibleItems.length} ${tr('officialAreasWord')} (${mLbl})`
            : `${visibleItems.length} ${tr('officialAreasWord')} ${mLbl} ${tr('areasWord')}`);

    const sel = $('map-layer-select');
    if (sel) sel.value = state.mapLayer || 'fit';
    renderMapLegend();

    if (!mapLoaded || !state.boundariesGeo) return;
    if (!map.getSource('gta-areas')) setupMapLayers();

    const visibleIds = new Set(visibleItems.map((n) => n.id));
    const byId = new Map(state.scored.map((n) => [n.id, n]));

    const enriched = {
      type: 'FeatureCollection',
      features: state.boundariesGeo.features.map((ft) => {
        const id = ft.properties.id;
        const n = byId.get(id);
        const hidden = !visibleIds.has(id);
        const isSelected = id === state.selectedId;
        const isVetoed = n ? n.isVetoed : false;
        const fillColor = !n ? '#CBD5E1' : S.mapLayerColor(n, state.mapLayer, state.housingMode);
        return {
          ...ft,
          properties: {
            ...ft.properties,
            fillColor,
            isSelected,
            isVetoed,
            hidden
          }
        };
      })
    };

    map.getSource('gta-areas').setData(enriched);
    updateAnchorMarker();
  }

  function renderList(visibleItems) {
    const listEl = $('neighbourhood-list');
    const noMatchEl = $('list-no-match');
    const matchCount = visibleItems.filter((n) => !n.isVetoed).length;
    document.querySelectorAll('[data-pop-done]').forEach((btn) => {
      btn.textContent = `${tr('showMatchesPrefix')}${matchCount}${tr('matchingAreasSuffix')}`;
    });
    if (noMatchEl) noMatchEl.hidden = visibleItems.length > 0;

    const metroObj = state.metros.find((m) => m.id === state.metroId);
    listEl.innerHTML = R.renderListHtml(visibleItems, {
      metroId: state.metroId,
      lang: state.lang,
      metroLabel: metroObj ? metroObj.label : 'Metro',
      activeCommuteAnchor: getActiveCommuteAnchor(),
      schoolMetrics: getSchoolMetrics(),
      compareIds: state.compareIds,
      selectedId: state.selectedId,
      rentBedrooms: state.rentBedrooms,
      rentBasis: state.rentBasis,
      housingMode: state.housingMode,
      mapLayer: state.mapLayer,
      budgetCustomized: state.budgetCustomized
    });
  }

  function closeDossier() {
    state.selectedId = null;
    const panel = $('dossier-panel');
    if (panel) panel.hidden = true;
    const visible = getFilteredScored();
    renderList(visible);
    updateMapData(visible);
    saveSetup();
  }

  function renderDossier() {
    const panelEl = $('dossier-panel');
    const contentEl = $('dossier-content');
    if (!panelEl || !contentEl) return;

    if (!state.selectedId) {
      panelEl.hidden = true;
      return;
    }

    const n = state.scored.find((x) => x.id === state.selectedId);
    if (!n) {
      panelEl.hidden = true;
      return;
    }

    panelEl.hidden = false;

    const metroObj = state.metros.find((m) => m.id === state.metroId);
    contentEl.innerHTML = R.renderDossierHtml(n, {
      metroId: state.metroId,
      lang: state.lang,
      metroLabel: metroObj ? metroObj.label : 'Metro',
      totalAreas: state.scored.length,
      ...G.rank(state.scored, n),
      housingMode: state.housingMode,
      rentBedrooms: state.rentBedrooms,
      rentBasis: state.rentBasis,
      activeCommuteAnchor: getActiveCommuteAnchor(),
      schoolMetrics: getSchoolMetrics(),
      dimensions: state.dimensions,
      weights: state.weights,
      nearestAqhi,
      dossierTab: state.dossierTab,
      budgetCustomized: state.budgetCustomized,
      isCompared: state.compareIds.includes(makeCompareKey(state.metroId, n.id))
    });

    const closeBtn = $('dossier-close-btn');
    if (closeBtn) closeBtn.addEventListener('click', closeDossier);

    contentEl.querySelectorAll('.dossier-tabs [data-dtab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const nextTab = btn.dataset.dtab;
        state.dossierTab = nextTab;
        contentEl.querySelectorAll('.dossier-tabs [data-dtab]').forEach((t) => {
          const on = t.dataset.dtab === nextTab;
          t.classList.toggle('active', on);
          t.setAttribute('aria-selected', String(on));
        });
        contentEl.querySelectorAll('.dossier-tab-panel').forEach((p) => {
          p.hidden = p.dataset.dtabPanel !== nextTab;
        });
      });
    });

    const dBudgetBtn = $('dossier-budget-btn');
    if (dBudgetBtn) {
      dBudgetBtn.addEventListener('click', () => {
        openPopover('budget');
      });
    }

    $('dossier-compare-btn').addEventListener('click', () => toggleCompare(n.id));
    $('dossier-workplace-btn').addEventListener('click', () => {
      state.commuteAnchorId = 'custom';
      state.customAnchor = {
        id: `area:${n.id}`,
        label: `${n.name} (Workplace)`,
        short: n.name.length > 18 ? n.name.slice(0, 17) + '…' : n.name,
        lat: n.lat,
        lng: n.lng,
        railHub: n.transit.stationsInsideCount > 0
      };
      renderControls();
      recomputeAndRender();
      showToast(state.lang === 'fr' ? `Ancrage défini sur ${n.name}` : `Commute anchor set to ${n.name}`);
    });
    $('dossier-zoom-btn').addEventListener('click', () => {
      if (map) {
        if (window.innerWidth <= 768) setMobileView('map');
        map.flyTo({ center: [n.lng, n.lat], zoom: n.geoLevel === 'Municipality' ? 10.6 : 13.0, duration: 700 });
      }
    });
  }

  function renderControls() {
    $('persona-grid').innerHTML = state.personas
      .map(
        (p) => `
        <button type="button" class="persona-btn${state.activePersona === p.id ? ' active' : ''}" data-persona="${escapeHtml(p.id)}">
          <strong>${escapeHtml(I ? I.localizePersonaName(p, state.lang) : p.name)}</strong>
          <span>${escapeHtml(I ? I.localizePersonaTagline(p, state.lang) : p.tagline)}</span>
        </button>
      `
      )
      .join('');

    $('weights-stack').innerHTML = state.dimensions
      .map((d) => {
        const v = state.weights[d.id] ?? 3;
        return `
          <div class="slider-row">
            <div class="slider-head">
              <label for="w-${d.id}">${escapeHtml(I ? I.localizeDimensionLabel(d, state.lang) : d.label)}</label>
              <span class="slider-val" id="wval-${d.id}">${v === 0 ? tr('ignore') : `${v} / 5`}</span>
            </div>
            <input type="range" id="w-${d.id}" data-weight="${d.id}" min="0" max="5" step="1" value="${v}" />
          </div>
        `;
      })
      .join('');

    const activeAnc = getActiveCommuteAnchor();
    const parksPendingAll = state.rawNeighbourhoods.length > 0 && state.rawNeighbourhoods.every((n) => n.green && n.green.publicParkPct == null);
    $('veto-stack').innerHTML = state.dealBreakers
      .map((db) => {
        const isEnabled = Object.prototype.hasOwnProperty.call(state.vetoes, db.id);
        let dbLabel = I ? I.localizeDealBreakerLabel(db, state.lang) : db.label;
        if (db.id === 'maxUnionMins' && !(state.metroId === 'gta' && activeAnc.id === 'union')) {
          dbLabel = `${tr('maxCommuteToPrefix')}${activeAnc.short}`;
        } else if (db.id === 'minParkPct' && parksPendingAll) {
          dbLabel = `${dbLabel}${tr('parksPendingSuffix')}`;
        }
        if (db.type === 'toggle') {
          return `
            <div class="veto-card${isEnabled ? ' enabled' : ''}">
              <div class="veto-header">
                <label class="veto-check">
                  <input type="checkbox" data-veto-toggle="${db.id}" ${isEnabled ? 'checked' : ''} />
                  <span>${escapeHtml(dbLabel)}</span>
                </label>
                <span class="veto-readout">${isEnabled ? tr('active') : tr('off')}</span>
              </div>
            </div>
          `;
        }
        const defaultMid = Number((Math.round(((db.min + db.max) / 2) / db.step) * db.step).toFixed(2));
        const currentVal = isEnabled ? state.vetoes[db.id] : defaultMid;
        const fmtVal = db.unit === '%' ? `${currentVal}%` : `${currentVal} ${db.unit}`;
        return `
          <div class="veto-card${isEnabled ? ' enabled' : ''}">
            <div class="veto-header">
              <label class="veto-check">
                <input type="checkbox" data-veto-range-enable="${db.id}" data-default="${currentVal}" ${isEnabled ? 'checked' : ''} />
                <span>${escapeHtml(dbLabel)}</span>
              </label>
              <span class="veto-readout" id="vread-${db.id}">${isEnabled ? fmtVal : tr('off')}</span>
            </div>
            <div class="veto-slider-wrap">
              <input
                type="range"
                data-veto-range="${db.id}"
                min="${db.min}"
                max="${db.max}"
                step="${db.step}"
                value="${currentVal}"
                ${isEnabled ? '' : 'disabled'}
              />
            </div>
          </div>
        `;
      })
      .join('');

    const regBar = $('region-filters');
    if (regBar) {
      const regions = (state.meta && Array.isArray(state.meta.regions) && state.meta.regions.length > 0)
        ? state.meta.regions
        : ['Toronto', 'Peel', 'York', 'Halton', 'Durham'];
      const metroObj = state.metros.find((m) => m.id === state.metroId);
      const allLabel = metroObj ? `${tr('allMetroPrefix')}${metroObj.label}` : `${tr('allMetroPrefix')}GTA`;
      regBar.innerHTML = [
        `<button type="button" class="chip${state.region === 'ALL' ? ' active' : ''}" data-region="ALL">${escapeHtml(allLabel)}</button>`,
        ...regions.map(
          (r) => `<button type="button" class="chip${state.region === r ? ' active' : ''}" data-region="${escapeHtml(r)}">${escapeHtml(r)}</button>`
        )
      ].join('');
    }

    document.querySelectorAll('#housing-mode-bar .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.hmode === state.housingMode);
    });
    document.querySelectorAll('#rent-bedrooms-bar .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.bedrooms === state.rentBedrooms);
    });
    document.querySelectorAll('#rent-basis-bar .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.rbasis === state.rentBasis);
    });
    document.querySelectorAll('#commute-mode-bar .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.cmode === state.commuteMode);
    });

    const ancSelect = $('commute-anchor-select');
    if (ancSelect) {
      const opts = getMetroAnchors().map(
        (a) => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.label)}</option>`
      );
      if (state.customAnchor) {
        opts.push(`<option value="custom">${escapeHtml(state.customAnchor.label)}</option>`);
      }
      ancSelect.innerHTML = opts.join('');
      ancSelect.value = state.commuteAnchorId;
    }

    const anc2Select = $('commute-anchor2-select');
    if (anc2Select) {
      const opts2 = [
        `<option value="">${escapeHtml(tr('sameWorkplace'))}</option>`,
        ...getMetroAnchors().map(
          (a) => `<option value="${escapeHtml(a.id)}">${escapeHtml(a.label)}</option>`
        )
      ];
      anc2Select.innerHTML = opts2.join('');
      anc2Select.value = state.commuteAnchor2Id || '';
    }

    renderBudgetControls();
    updateFilterSummary();
  }

  function renderBudgetControls() {
    const b = state.budget;
    if (!b) return;
    const isFr = state.lang === 'fr';
    const incEl = $('budget-income');
    if (incEl) incEl.value = String(b.grossIncome);
    const incVal = $('budget-income-val');
    if (incVal) incVal.textContent = isFr ? `${b.grossIncome.toLocaleString()} $${tr('yrSuffix')}` : `$${b.grossIncome.toLocaleString()}${tr('yrSuffix')}`;
    document.querySelectorAll('.budget-preset-btn').forEach((btn) => {
      btn.classList.toggle('active', Number(btn.dataset.inc) === b.grossIncome);
    });
    const dpEl = $('budget-down');
    if (dpEl) dpEl.value = String(b.downPayment);
    const dpVal = $('budget-down-val');
    if (dpVal) dpVal.textContent = isFr ? `${b.downPayment.toLocaleString()} $` : `$${b.downPayment.toLocaleString()}`;
    const rateEl = $('budget-rate');
    if (rateEl) rateEl.value = String(b.interestRate);
    const rateVal = $('budget-rate-val');
    if (rateVal) rateVal.textContent = `${b.interestRate.toFixed(1)}%`;
    document.querySelectorAll('#budget-earners .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', Number(btn.dataset.earners) === b.earners);
    });
    document.querySelectorAll('#budget-commuters .seg-btn').forEach((btn) => {
      btn.classList.toggle('active', Number(btn.dataset.commuters) === b.commuters);
    });
    const odBar = $('budget-office-days');
    if (odBar) {
      odBar.classList.toggle('seg-ctrl-dim', b.commuters === 0);
      odBar.querySelectorAll('.seg-btn').forEach((btn) => {
        btn.classList.toggle('active', b.commuters > 0 && Number(btn.dataset.odays) === b.officeDays);
      });
    }
    const anc2Row = $('commute-anchor2-row');
    if (anc2Row) anc2Row.hidden = b.commuters !== 2;
    const capEn = $('budget-cap-enable');
    const capRng = $('budget-cap-range');
    const capOut = $('budget-cap-readout');
    const capCard = $('budget-cap-card');
    if (capEn) capEn.checked = Boolean(b.enforceCap);
    if (capRng) {
      capRng.disabled = !b.enforceCap;
      if (b.maxMonthlyCost) capRng.value = String(b.maxMonthlyCost);
    }
    if (capOut) {
      capOut.textContent = b.enforceCap && b.maxMonthlyCost
        ? (isFr ? `${b.maxMonthlyCost.toLocaleString()} $${tr('moSuffix')}` : `$${b.maxMonthlyCost.toLocaleString()}${tr('moSuffix')}`)
        : tr('off');
    }
    if (capCard) capCard.classList.toggle('enabled', Boolean(b.enforceCap));
  }

  function renderBudgetSummary() {
    const el = $('budget-summary-card');
    if (!el || !A) return;
    const isFr = state.lang === 'fr';
    const prov = A.PROVINCE_BY_METRO[state.metroId] || 'ON';
    const netMo = A.estimateMonthlyNetIncome(state.budget.grossIncome, prov, state.budget.earners);
    const avgTax = state.rawNeighbourhoods.length > 0
      ? state.rawNeighbourhoods.reduce((s, n) => s + (n.taxRate2026 || 1.0), 0) / state.rawNeighbourhoods.length
      : 1.0;
    const maxPrice = A.estimateMaxAffordablePrice(state.budget, prov, avgTax);
    const comfy = state.scored.filter((n) => n.affordability && n.affordability.status === 'comfortable').length;
    const stretched = state.scored.filter((n) => n.affordability && n.affordability.status === 'stretched').length;
    const modeLabel = state.housingMode === 'rent' ? tr('modeRent') : state.housingMode === 'condo' ? tr('buyingCondo') : state.housingMode === 'freehold' ? tr('buyingHouse') : tr('buyingBenchmark');
    const maxPriceStr = maxPrice > 0
      ? (isFr ? `${Math.round(maxPrice / 1000).toLocaleString()} k$` : `$${Math.round(maxPrice / 1000).toLocaleString()}k`)
      : tr('downPmtLimited');
    el.innerHTML = `
      <div class="budget-summary-item">
        <span>${escapeHtml(tr('estNetTakeHome'))} (${escapeHtml(prov)})</span>
        <strong>${isFr ? `${netMo.toLocaleString()} $${tr('moSuffix')}` : `$${netMo.toLocaleString()}${tr('moSuffix')}`}</strong>
      </div>
      <div class="budget-summary-item">
        <span>${escapeHtml(tr('osfiMaxPurchase'))}</span>
        <strong>${escapeHtml(maxPriceStr)}</strong>
      </div>
      <div class="budget-summary-wide">
        ${escapeHtml(modeLabel)}: <strong>${comfy}</strong> ${escapeHtml(tr('comfortableLower'))} · <strong>${stretched}</strong> ${escapeHtml(tr('stretchedLower'))} (${escapeHtml(tr('ofWord'))} ${state.scored.length})
      </div>
    `;
  }

  function renderCompareButton() {
    $('compare-count').textContent = String(state.compareIds.length);
    $('btn-compare').disabled = state.compareIds.length < 2;
  }

  async function ensureMetroDataCached(metroId) {
    if (state.metroCache[metroId] && state.metroCache[metroId].data) {
      return state.metroCache[metroId];
    }
    const config = await loadConfig();
    const dataUrl = metroId === 'gta'
      ? `./data/gta-real.json?v=${DATA_V}`
      : `./data/metros/${encodeURIComponent(metroId)}-real.json?v=${DATA_V}`;
    const routingUrl = `./data/routing/${encodeURIComponent(metroId)}-routing.json?v=${DATA_V}`;
    const [dataResp, routingResp] = await Promise.all([
      fetch(dataUrl),
      fetch(routingUrl).catch(() => null)
    ]);
    if (!dataResp.ok) throw new Error(`Data HTTP ${dataResp.status} for ${metroId}`);
    const [raw, routing] = await Promise.all([
      dataResp.json(),
      routingResp && routingResp.ok ? routingResp.json().catch(() => null) : Promise.resolve(null)
    ]);
    const data = {
      metroId,
      metros: config.metros.map(({ id, label, full, province }) => ({ id, label, full, province })),
      meta: raw.meta,
      dimensions: config.dimensions,
      personas: config.personas,
      dealBreakers: config.dealBreakers,
      neighbourhoods: raw.neighbourhoods
    };
    const existingGeo = state.metroCache[metroId] ? state.metroCache[metroId].geo : null;
    const entry = { data, geo: existingGeo, routing };
    state.metroCache[metroId] = entry;
    return entry;
  }

  async function renderCompareModal() {
    const bodyEl = $('compare-modal-body');
    const keys = state.compareIds.slice();
    const neededMetros = Array.from(
      new Set(keys.map((k) => parseCompareKey(k).metroId).filter((mId) => mId !== state.metroId && !state.metroCache[mId]))
    );
    if (neededMetros.length > 0) {
      bodyEl.innerHTML = `<p class="helper-copy">${escapeHtml(tr('compareLoading'))}</p>`;
      await Promise.all(neededMetros.map((mId) => ensureMetroDataCached(mId)));
    }
    const metroMetaMap = new Map(state.metros.map((m) => [m.id, m]));
    const isCrossMetro = new Set(keys.map((k) => parseCompareKey(k).metroId)).size > 1;
    const basis = isCrossMetro ? (state.compareBasis || 'downtown') : 'custom';
    const basisBudget = basis === 'remote'
      ? { ...state.budget, commuters: 0, officeDays: 0 }
      : state.budget;
    const scoredByMetro = new Map();
    const items = [];

    for (const key of keys) {
      const { metroId, areaId } = parseCompareKey(key);
      const mInfo = metroMetaMap.get(metroId) || { id: metroId, label: metroId.toUpperCase(), province: 'ON' };
      if (metroId === state.metroId) {
        let found = null;
        if (basis === 'custom') {
          found = state.scored.find((x) => x.id === areaId);
        } else {
          const mAnchors = getMetroAnchors();
          const useAnchor = basis === 'downtown' ? mAnchors[0] : getActiveCommuteAnchor();
          const res = S.scoreAll(state.rawNeighbourhoods, state.weights, state.vetoes, {
            metroId,
            housingMode: state.housingMode,
            rentBedrooms: state.rentBedrooms,
            rentBasis: state.rentBasis,
            commuteMode: state.commuteMode,
            routingMatrix: state.routingMatrix,
            commuteAnchor: useAnchor,
            commuteAnchor2: basis === 'downtown' ? null : getActiveCommuteAnchor2(),
            budget: basisBudget
          });
          found = res.find((x) => x.id === areaId);
        }
        if (found) {
          items.push({
            ...found,
            _metroId: metroId,
            _metroLabel: mInfo.label,
            _province: mInfo.province,
            _compareKey: key,
            _schoolMetrics: getSchoolMetrics()
          });
        }
      } else {
        const cached = state.metroCache[metroId];
        if (!cached || !cached.data) continue;
        if (!scoredByMetro.has(metroId)) {
          const mAnchors = (cached.data.meta && Array.isArray(cached.data.meta.commuteAnchors) && cached.data.meta.commuteAnchors.length > 0)
            ? cached.data.meta.commuteAnchors
            : S.COMMUTE_ANCHORS;
          scoredByMetro.set(
            metroId,
            S.scoreAll(cached.data.neighbourhoods, state.weights, state.vetoes, {
              metroId,
              housingMode: state.housingMode,
              rentBedrooms: state.rentBedrooms,
              rentBasis: state.rentBasis,
              commuteMode: state.commuteMode,
              routingMatrix: cached.routing || null,
              commuteAnchor: mAnchors[0],
              budget: basisBudget
            })
          );
        }
        const found = scoredByMetro.get(metroId).find((x) => x.id === areaId);
        if (found) {
          const smOther = (cached.data.meta && cached.data.meta.schoolMetrics) || { province: mInfo.province };
          items.push({
            ...found,
            _metroId: metroId,
            _metroLabel: mInfo.label,
            _province: mInfo.province,
            _compareKey: key,
            _schoolMetrics: smOther
          });
        }
      }
    }

    bodyEl.innerHTML = R.renderCompareTableHtml(items, {
      metroId: state.metroId,
      lang: state.lang,
      compareBasis: state.compareBasis || 'downtown',
      activeCommuteAnchor: getActiveCommuteAnchor(),
      schoolMetrics: getSchoolMetrics(),
      rentBedrooms: state.rentBedrooms,
      rentBasis: state.rentBasis
    });
  }

  function renderMethodSources() {
    if (!state.meta) return;
    const sm = getSchoolMetrics();
    const elemEl = $('method-ols-eq');
    if (elemEl) {
      if (state.meta.schoolOlsModel) {
        const m = state.meta.schoolOlsModel;
        elemEl.textContent = `expected = ${m.olsIntercept}% ${m.olsSlope >= 0 ? '+' : '−'} ${Math.abs(m.olsSlope)} × low-income %, n = ${m.sampleSchools.toLocaleString()} schools`;
      } else if (sm.province === 'BC') {
        elemEl.textContent = 'BC FSA Gr. 4/7 (Open Government Licence – BC)';
      } else if (sm.province === 'AB') {
        elemEl.textContent = 'Alberta PAT Gr. 6/9 (Open Government Licence – AB)';
      } else {
        elemEl.textContent = 'open provincial exam CSV not published';
      }
    }
    const hsEl = $('method-hs-ols-eq');
    if (hsEl) {
      if (state.meta.highSchoolOlsModel) {
        const hm = state.meta.highSchoolOlsModel;
        hsEl.textContent = `expected = ${hm.olsIntercept}% ${hm.olsSlope >= 0 ? '+' : '−'} ${Math.abs(hm.olsSlope)} × low-income %, n = ${hm.sampleSchools.toLocaleString()} high schools`;
      } else if (sm.province === 'BC') {
        hsEl.textContent = 'BC Grad Assessments Gr. 10/12 (Open Government Licence – BC)';
      } else if (sm.province === 'AB') {
        hsEl.textContent = 'Alberta Diploma Exams (Open Government Licence – AB)';
      } else {
        hsEl.textContent = 'directory only (no open provincial exam CSV)';
      }
    }
    if (state.meta.sources) {
      $('method-sources-table').innerHTML = `
        <table class="compare-table" style="margin-bottom:16px">
          <thead><tr><th>${escapeHtml(tr('tableCategory'))}</th><th>${escapeHtml(tr('tableOfficialSource'))}</th><th>${escapeHtml(tr('tablePeriod'))}</th></tr></thead>
          <tbody>
            ${state.meta.sources
              .map(
                (s) => `
                <tr>
                  <th>${escapeHtml(s.category)}</th>
                  <td><a href="${escapeHtml(s.url)}" target="_blank" rel="noopener noreferrer">${escapeHtml(s.name)}</a></td>
                  <td style="font-family:var(--font-mono);font-size:12px">${escapeHtml(s.period)}</td>
                </tr>
              `
              )
              .join('')}
          </tbody>
        </table>
      `;
    }
  }

  function selectNeighbourhood(id, panMap = true) {
    state.selectedId = id;
    saveSetup();
    const visible = getFilteredScored();
    renderList(visible);
    updateMapData(visible);
    renderDossier();
    if (panMap) {
      const n = state.scored.find((x) => x.id === id);
      if (n && map) {
        map.easeTo({
          center: [n.lng, n.lat],
          zoom: n.geoLevel === 'Municipality' ? Math.max(map.getZoom(), 9.8) : Math.max(map.getZoom(), 11.8),
          duration: 550
        });
      }
    }
    if (window.innerWidth <= 768 && panMap) {
      setMobileView('map');
    }
  }

  function toggleCompare(idOrKey) {
    const { metroId, areaId } = parseCompareKey(idOrKey, state.metroId);
    const key = makeCompareKey(metroId, areaId);
    const idx = state.compareIds.indexOf(key);
    const mInfo = state.metros.find((m) => m.id === metroId);
    const mLabel = mInfo ? mInfo.label : metroId.toUpperCase();
    if (idx >= 0) {
      state.compareIds.splice(idx, 1);
      showToast(state.lang === 'fr' ? 'Retiré de la comparaison' : 'Removed from comparison');
    } else {
      if (state.compareIds.length >= 3) {
        showToast(state.lang === 'fr' ? 'Maximum de 3 secteurs — retirez-en un d’abord' : 'Comparison holds up to 3 areas — remove one first');
        return;
      }
      state.compareIds.push(key);
      const areaObj = metroId === state.metroId ? state.scored.find((x) => x.id === areaId) : null;
      showToast(state.lang === 'fr'
        ? (areaObj ? `${areaObj.name} (${mLabel}) ajouté à la comparaison` : `Ajouté à la comparaison (${mLabel})`)
        : (areaObj ? `Added ${areaObj.name} (${mLabel}) to compare` : `Added to comparison (${mLabel})`));
    }
    renderCompareButton();
    saveSetup();
    renderList(getFilteredScored());
    renderDossier();
  }

  function refreshResults(keepSelection = false) {
    const visible = getFilteredScored();
    if (state.selectedId && !keepSelection) {
      const selected = visible.find((n) => n.id === state.selectedId);
      if (!selected || selected.isVetoed) {
        state.selectedId = visible.find((n) => !n.isVetoed)?.id || null;
      }
    }
    renderList(visible);
    updateMapData(visible);
    renderDossier();
    saveSetup();
  }

  function recomputeAndRender(keepSelection = false) {
    state.scored = S.scoreAll(state.rawNeighbourhoods, state.weights, state.vetoes, {
      metroId: state.metroId,
      housingMode: state.housingMode,
      rentBedrooms: state.rentBedrooms,
      rentBasis: state.rentBasis,
      commuteMode: state.commuteMode,
      routingMatrix: state.routingMatrix,
      commuteAnchor: getActiveCommuteAnchor(),
      commuteAnchor2: getActiveCommuteAnchor2(),
      budget: state.budget
    });
    updateFilterSummary();
    refreshResults(keepSelection);
    renderCompareButton();
    renderBudgetSummary();
  }

  function local(en, fr) {
    return state.lang === 'fr' ? fr : en;
  }

  function saveSetup() {
    if (!remember || !state.meta) return;
    if (!preferences.save(new URL(buildShareUrl()).search)) {
      remember = false;
      $('guide-remember').checked = false;
      $('guide-status').textContent = local('This browser could not save your setup.', 'Ce navigateur ne peut pas enregistrer vos choix.');
    }
  }

  const matcherDraft = {
    housingMode: 'all',
    maxCap: null,
    priorities: new Set()
  };

  function syncMatcherUI() {
    const mSel = $('matcher-metro');
    if (mSel) mSel.value = state.metroId;
    document.querySelectorAll('#matcher-housing [data-mhmode]').forEach((b) => {
      b.classList.toggle('active', b.dataset.mhmode === matcherDraft.housingMode);
    });
    document.querySelectorAll('#matcher-budget [data-mcap]').forEach((b) => {
      const val = b.dataset.mcap ? Number(b.dataset.mcap) : null;
      b.classList.toggle('active', val === matcherDraft.maxCap);
    });
    document.querySelectorAll('#matcher-priorities [data-mprio]').forEach((b) => {
      b.classList.toggle('active', matcherDraft.priorities.has(b.dataset.mprio));
    });
    updateMatcherPreview();
  }

  function updateMatcherPreview() {
    const btn = $('btn-matcher-apply');
    if (!btn || !state.rawNeighbourhoods.length) return;
    const base = state.personas.find((p) => p.id === 'balanced');
    const weights = base ? { ...base.weights } : { ...state.weights };
    matcherDraft.priorities.forEach((pId) => { weights[pId] = 5; });
    const draftBudget = {
      ...state.budget,
      enforceCap: matcherDraft.maxCap != null,
      maxMonthlyCost: matcherDraft.maxCap
    };
    const preview = S.scoreAll(state.rawNeighbourhoods, weights, {}, {
      metroId: state.metroId,
      housingMode: matcherDraft.housingMode,
      rentBedrooms: state.rentBedrooms,
      rentBasis: state.rentBasis,
      commuteMode: state.commuteMode,
      routingMatrix: state.routingMatrix,
      commuteAnchor: getActiveCommuteAnchor(),
      budget: draftBudget
    });
    const count = preview.filter((n) => !n.isVetoed).length;
    btn.textContent = `${tr('showMatchesPrefix')}${count}${tr('matchingAreasSuffix')} →`;
  }

  function openMatcher() {
    matcherDraft.housingMode = state.housingMode;
    matcherDraft.maxCap = state.budget && state.budget.enforceCap ? state.budget.maxMonthlyCost : null;
    matcherDraft.priorities = new Set();
    closeAllPopovers();
    setOverlaysOpen(false);
    const wel = $('welcome');
    if (wel) wel.hidden = false;
    syncMatcherUI();
  }

  function dismissWelcome() {
    if ($('welcome').hidden) return;
    $('welcome').hidden = true;
    preferences.dismiss();
    if (map && $('gta-map').clientWidth) map.resize();
  }

  function openGuide(examples) {
    const dialog = $('guide-dialog');
    $('guide-remember').checked = remember;
    $('guide-forget').disabled = !preferences.saved();
    $('guide-status').textContent = !remember && preferences.saved()
      ? local('This link is separate from your saved setup. Enabling saving will replace it.',
        'Ce lien est indépendant de vos choix enregistrés. Activer la sauvegarde les remplacera.') : '';
    const destination = getMetroAnchors()[0].short;
    dialog.querySelector('[data-i18n="exampleCommuteCopy"]').textContent =
      local('Transit to ', 'Transport vers ') + destination + ' · 30 min max';
    dialog.showModal();
    dialog.scrollTop = 0;
    if (examples) {
      $('guide-examples').focus();
      $('guide-examples').scrollIntoView({ block: 'start' });
    }
  }

  function navigateGuide(action) {
    const dialog = $('guide-dialog');
    if (dialog.open) dialog.close();
    if (action === 'close') return;
    if (action === 'method') {
      $('btn-method').click();
      $('method-modal').querySelector('.icon-close').focus();
      return;
    }
    dismissWelcome();
    if (action === 'dismiss') {
      $('btn-guide').focus();
      return;
    }
    if (action === 'map') {
      closeAllPopovers();
      setMobileView('map');
      const target = $('gta-map').querySelector('canvas') || $('map-layer-select');
      target.focus({ preventScroll: true });
      return;
    }
    if (action === 'list') {
      closeAllPopovers();
      setMobileView('list');
      return;
    }
    if (action === 'prefs') {
      openPopover('filters');
      return;
    }
    if (action === 'budget') {
      openPopover('budget');
      return;
    }
  }

  // A read-only comparison keeps a user's shortlist, metro and budget untouched.
  async function showSampleComparison(refreshingLang = false) {
    const status = $('guide-status');
    if (!refreshingLang && status) status.textContent = tr('compareLoading');
    const choices = [['gta', 'to-087'], ['ottawa', 'ott-glebe-dows-lake']];
    const entries = await Promise.all(choices.map(([m]) => ensureMetroDataCached(m)));
    if (!refreshingLang && !$('guide-dialog').open) return;
    if (refreshingLang && $('compare-modal').hidden) return;
    const items = choices.map(([metroId, id], index) => {
      const { data, routing } = entries[index];
      const area = data.neighbourhoods.find((n) => n.id === id);
      if (!area) throw new Error('Example area unavailable');
      const metro = data.metros.find((m) => m.id === metroId);
      const [item] = S.scoreAll([area], data.personas.find((p) => p.id === 'balanced').weights, {}, {
        metroId, housingMode: 'rent', rentBedrooms: '2br', commuteMode: 'transit',
        commuteAnchor: data.meta.commuteAnchors[0], routingMatrix: routing, budget: A.DEFAULT_BUDGET
      });
      return { ...item, _metroLabel: metro.label };
    });
    const [a, b] = items;
    const cost = (n) => n.affordability.totalMonthly;
    const currency = new Intl.NumberFormat(state.lang + '-CA', {
      style: 'currency', currency: 'CAD', maximumFractionDigits: 0
    });
    const lines = items.map((n) => {
      const price = cost(n) == null ? local('Cost unavailable', 'Coût indisponible') : currency.format(cost(n)) + local('/mo', '/mois');
      const mins = n.commute.mins;
      return '<article class="control-section"><h3>' + escapeHtml(n.name) + '</h3><p>' +
        escapeHtml(n._metroLabel) + ' · <strong>' + price + '</strong> · ' +
        (mins == null ? local('Trip unavailable', 'Trajet indisponible') : mins + ' min') +
        '</p><p>' + escapeHtml(n.housing?.rentZone || '') + '</p></article>';
    });
    const gap = cost(a) == null || cost(b) == null ? '' :
      '<p><strong>' + local('Monthly difference', 'Écart mensuel') + ' · ' +
      currency.format(Math.abs(cost(a) - cost(b))) + '</strong></p>';
    status.textContent = '';
    if (!refreshingLang && $('guide-dialog').open) $('guide-dialog').close();
    state.showingSampleCompare = true;
    $('compare-modal-body').innerHTML =
      '<p>' + local('Example only · Two bedrooms, utilities and one downtown transit commuter, five office days a week. Your shortlist is unchanged.',
        'Exemple · Deux chambres, services publics et un trajet en transport collectif vers le centre-ville, cinq jours par semaine. Votre sélection reste intacte.') +
      '</p>' + lines.join('') + gap;
    $('compare-modal').hidden = false;
    if (!refreshingLang) $('compare-modal').querySelector('.icon-close').focus();
  }

  function runExample(kind) {
    if (kind === 'compare') {
      showSampleComparison().catch(() => {
        $('guide-status').textContent = tr('compareLoadErr');
        $('guide-status').scrollIntoView({ block: 'nearest' });
      });
      return;
    }
    if (kind === 'spread') {
      const area = state.scored.find((n) => n.id === state.selectedId) ||
        getFilteredScored().find((n) => !n.isVetoed);
      if (!area) {
        $('guide-status').textContent = tr('noMatchCopy');
        $('guide-status').scrollIntoView({ block: 'nearest' });
        return;
      }
      $('guide-dialog').close();
      dismissWelcome();
      closeAllPopovers();
      state.dossierTab = 'overview';
      selectNeighbourhood(area.id, false);
      const target = $('guide-spread') || $('dossier-content');
      target.tabIndex = -1;
      target.focus();
      target.scrollIntoView({ block: 'start' });
      return;
    }
    const panel = G.applyExample(kind, state, getMetroAnchors()[0]);
    if (!panel) return;
    $('search-input').value = state.search;
    $('toggle-show-vetoed').checked = state.showVetoed;
    renderControls();
    recomputeAndRender();
    navigateGuide(panel);
    if (panel === 'list') {
      const scrollEl = $('panel-list');
      if (scrollEl) scrollEl.scrollTop = 0;
      if (map) map.flyTo({ ...getMetroView(), duration: 300 });
    }
    if (kind === 'schools' && !getSchoolMetrics().hasScores) {
      showToast(local('Local exam results are unavailable here. Check school locations in area details.',
        'Résultats scolaires locaux indisponibles. Consultez les écoles dans la fiche du secteur.'));
    }
  }

  function bindGuide() {
    // Revoking storage in a second tab also stops this tab writing the setup back.
    window.addEventListener('storage', (event) => {
      if (event.key === null || (event.key === 'canlive.setup.v1' && event.newValue === null)) {
        remember = false;
        $('guide-remember').checked = false;
      }
    });
    $('guide-remember').addEventListener('change', (e) => {
      if (!e.target.checked) {
        $('guide-forget').click();
        return;
      }
      remember = true;
      saveSetup();
      $('guide-forget').disabled = !preferences.saved();
      if (remember) {
        dismissWelcome();
        $('guide-status').textContent = local('Saved on this device.', 'Enregistré sur cet appareil.');
      }
    });
    $('guide-forget').addEventListener('click', () => {
      remember = false;
      $('guide-remember').checked = false;
      const removed = preferences.forget();
      $('guide-forget').disabled = removed;
      $('guide-status').textContent = removed
        ? local('Saved setup removed. Your current view stays open.', 'Choix effacés. La vue actuelle reste ouverte.')
        : local('This browser could not remove the saved setup.', 'Impossible d’effacer les choix dans ce navigateur.');
    });
    document.addEventListener('click', (e) => {
      const button = e.target.closest('#btn-guide, [data-guide-action], [data-example], #guide-score');
      if (!button) return;
      if (button.id === 'guide-score') {
        const tab = document.querySelector('[data-dtab="scores"]');
        tab.click();
        tab.focus();
        return;
      }
      if (button.dataset.example) return runExample(button.dataset.example);
      const action = button.dataset.guideAction;
      if (button.id === 'btn-guide' || action === 'guide') return openGuide(button.id !== 'btn-guide');
      navigateGuide(action);
    });
  }

  function bindEvents() {
    $('search-input').addEventListener('input', (e) => {
      state.search = e.target.value;
      refreshResults();
    });

    $('region-filters').addEventListener('click', (e) => {
      const btn = e.target.closest('.chip');
      if (!btn) return;
      state.region = btn.dataset.region;
      document.querySelectorAll('#region-filters .chip').forEach((c) => c.classList.toggle('active', c === btn));
      refreshResults();
      updateFilterSummary();
      if (map && REGION_VIEWS[state.region]) {
        map.flyTo({ ...REGION_VIEWS[state.region], duration: 650 });
      }
    });

    // Popover triggers & done buttons
    document.querySelectorAll('[data-pop-trigger]').forEach((btn) => {
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        openPopover(btn.dataset.popTrigger);
      });
    });
    document.querySelectorAll('[data-close-pop]').forEach((btn) => {
      btn.addEventListener('click', closeAllPopovers);
    });
    document.addEventListener('click', (e) => {
      if (state.openPopover && !e.target.closest('.filter-menu-wrap')) {
        closeAllPopovers();
      }
    });

    // Quick max-commute control inside Commute popover
    const cmEn = $('commute-max-enable');
    if (cmEn) {
      cmEn.addEventListener('change', (e) => {
        if (e.target.checked) {
          state.vetoes.maxUnionMins = Number(($('commute-max-range') && $('commute-max-range').value) || 45);
        } else {
          delete state.vetoes.maxUnionMins;
        }
        state.activePersona = 'custom';
        renderControls();
        recomputeAndRender();
      });
    }
    const cmRng = $('commute-max-range');
    if (cmRng) {
      cmRng.addEventListener('input', (e) => {
        state.vetoes.maxUnionMins = Number(e.target.value);
        state.activePersona = 'custom';
        renderControls();
        recomputeAndRender();
      });
    }

    // Active filter chips removal + Clear all
    const afWrap = $('active-filter-chips');
    if (afWrap) {
      afWrap.addEventListener('click', (e) => {
        const chip = e.target.closest('[data-clear-chip]');
        if (!chip) return;
        const key = chip.dataset.clearChip;
        if (key === 'housing') {
          state.housingMode = 'all';
        } else if (key === 'cap') {
          state.budget.enforceCap = false;
          state.budget.maxMonthlyCost = null;
        } else if (key === 'income') {
          state.budget.grossIncome = 120000;
        } else if (key === 'remote') {
          state.budget.commuters = 1;
        } else if (key === 'odays') {
          state.budget.officeDays = 5;
        } else if (key === 'region') {
          state.region = 'ALL';
        } else if (key === 'anchor') {
          state.commuteAnchorId = getMetroAnchors()[0].id;
          state.customAnchor = null;
        } else if (key === 'cmode') {
          state.commuteMode = 'transit';
        } else if (key === 'persona') {
          const bal = state.personas.find((p) => p.id === 'balanced');
          if (bal) state.weights = { ...bal.weights };
          state.activePersona = 'balanced';
        } else if (key.startsWith('veto:')) {
          delete state.vetoes[key.slice(5)];
          if (state.activePersona !== 'balanced') {
            const pObj = state.personas.find((p) => p.id === state.activePersona);
            if (pObj && pObj.vetoes && Object.keys(pObj.vetoes).length > 0) state.activePersona = 'custom';
          }
        }
        renderControls();
        recomputeAndRender();
      });
    }

    const clearAllBtn = $('btn-clear-all-filters');
    if (clearAllBtn) {
      clearAllBtn.addEventListener('click', () => {
        state.housingMode = 'all';
        state.rentBedrooms = '2br';
        state.rentBasis = 'vacant';
        state.region = 'ALL';
        state.search = '';
        state.commuteMode = 'transit';
        state.commuteAnchorId = getMetroAnchors()[0].id;
        state.commuteAnchor2Id = null;
        state.customAnchor = null;
        state.showVetoed = true;
        state.budget = A ? { ...A.DEFAULT_BUDGET } : { ...state.budget, grossIncome: 120000, downPayment: 100000, interestRate: 4.5, earners: 1, commuters: 1, officeDays: 5, enforceCap: false, maxMonthlyCost: null };
        state.budgetCustomized = false;
        $('search-input').value = '';
        $('toggle-show-vetoed').checked = true;
        applyPersona('balanced', true);
        showToast(state.lang === 'fr' ? 'Tous les filtres réinitialisés' : 'Cleared all filters');
      });
    }

    // 3-Step Quick Matcher bindings
    const mOpen = $('btn-matcher');
    if (mOpen) mOpen.addEventListener('click', openMatcher);

    const mMetro = $('matcher-metro');
    if (mMetro) {
      mMetro.addEventListener('change', (e) => {
        const nextMetro = e.target.value;
        if (!nextMetro || nextMetro === state.metroId) return;
        loadMetro(nextMetro, false).then(() => {
          updateMatcherPreview();
        }).catch((err) => console.error('Matcher metro error:', err));
      });
    }
    const mHousing = $('matcher-housing');
    if (mHousing) {
      mHousing.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-mhmode]');
        if (!btn) return;
        matcherDraft.housingMode = btn.dataset.mhmode;
        syncMatcherUI();
      });
    }
    const mBudget = $('matcher-budget');
    if (mBudget) {
      mBudget.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-mcap]');
        if (!btn) return;
        matcherDraft.maxCap = btn.dataset.mcap ? Number(btn.dataset.mcap) : null;
        syncMatcherUI();
      });
    }
    const mPrio = $('matcher-priorities');
    if (mPrio) {
      mPrio.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-mprio]');
        if (!btn) return;
        const id = btn.dataset.mprio;
        if (matcherDraft.priorities.has(id)) {
          matcherDraft.priorities.delete(id);
        } else if (matcherDraft.priorities.size < 3) {
          matcherDraft.priorities.add(id);
        } else {
          showToast(state.lang === 'fr' ? 'Choisissez jusqu’à 3 priorités' : 'Pick up to 3 priorities');
          return;
        }
        syncMatcherUI();
      });
    }
    const mApply = $('btn-matcher-apply');
    if (mApply) {
      mApply.addEventListener('click', () => {
        state.housingMode = matcherDraft.housingMode;
        if (matcherDraft.maxCap != null) {
          state.budget.enforceCap = true;
          state.budget.maxMonthlyCost = matcherDraft.maxCap;
          state.budgetCustomized = true;
        } else {
          state.budget.enforceCap = false;
          state.budget.maxMonthlyCost = null;
        }
        const bal = state.personas.find((p) => p.id === 'balanced');
        const nextWeights = bal ? { ...bal.weights } : { ...state.weights };
        if (matcherDraft.priorities.size > 0) {
          matcherDraft.priorities.forEach((pId) => { nextWeights[pId] = 5; });
          state.weights = nextWeights;
          state.activePersona = 'custom';
        } else {
          state.weights = nextWeights;
          state.activePersona = 'balanced';
        }
        state.vetoes = {};
        dismissWelcome();
        renderControls();
        recomputeAndRender();
      });
    }

    const hBar = $('housing-mode-bar');
    if (hBar) {
      hBar.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-hmode]');
        if (!btn) return;
        state.housingMode = btn.dataset.hmode;
        renderControls();
        recomputeAndRender();
        const names = { all: tr('modeAll'), rent: tr('modeRent'), condo: tr('modeCondo'), freehold: tr('modeFreehold') };
        showToast(state.lang === 'fr' ? `Mode logement : ${names[state.housingMode]}` : `Housing mode: ${names[state.housingMode]}`);
      });
    }

    const bBar = $('rent-bedrooms-bar');
    if (bBar) {
      bBar.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-bedrooms]');
        if (!btn) return;
        state.rentBedrooms = btn.dataset.bedrooms;
        renderControls();
        recomputeAndRender();
        const labels = { studio: tr('bedStudio'), '1br': tr('bed1br'), '2br': tr('bed2br'), '3br': tr('bed3br') };
        showToast(state.lang === 'fr' ? `Logement SCHL : ${labels[state.rentBedrooms] || state.rentBedrooms}` : `CMHC rent unit: ${labels[state.rentBedrooms] || state.rentBedrooms}`);
      });
    }

    const rbBar = $('rent-basis-bar');
    if (rbBar) {
      rbBar.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-rbasis]');
        if (!btn) return;
        state.rentBasis = btn.dataset.rbasis;
        renderControls();
        recomputeAndRender();
        const labels = { vacant: tr('basisVacant'), occupied: tr('basisOccupied'), condo: tr('basisCondo') };
        showToast(state.lang === 'fr' ? `Type de loyer : ${labels[state.rentBasis] || state.rentBasis}` : `Rent type: ${labels[state.rentBasis] || state.rentBasis}`);
      });
    }

    const ancSel = $('commute-anchor-select');
    if (ancSel) {
      ancSel.addEventListener('change', (e) => {
        state.commuteAnchorId = e.target.value;
        renderControls();
        recomputeAndRender();
        const anc = getActiveCommuteAnchor();
        showToast(state.lang === 'fr' ? `Ancrage trajet : ${anc.label}` : `Commute anchor: ${anc.label}`);
      });
    }

    const cmBar = $('commute-mode-bar');
    if (cmBar) {
      cmBar.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-cmode]');
        if (!btn) return;
        state.commuteMode = btn.dataset.cmode;
        renderControls();
        recomputeAndRender();
        const labels = { transit: tr('cmodeTransit'), drive: tr('cmodeDrive'), best: tr('cmodeBest') };
        showToast(state.lang === 'fr' ? `Mode de déplacement : ${labels[state.commuteMode] || state.commuteMode}` : `Commute travel mode: ${labels[state.commuteMode] || state.commuteMode}`);
      });
    }

    $('toggle-show-vetoed').addEventListener('change', (e) => {
      state.showVetoed = e.target.checked;
      refreshResults();
    });

    $('neighbourhood-list').addEventListener('click', (e) => {
      const cmpBtn = e.target.closest('[data-compare]');
      if (cmpBtn) {
        e.stopPropagation();
        toggleCompare(cmpBtn.dataset.compare);
        return;
      }
      const card = e.target.closest('.n-card');
      if (card) selectNeighbourhood(card.dataset.id, true);
    });

    $('persona-grid').addEventListener('click', (e) => {
      const btn = e.target.closest('[data-persona]');
      if (!btn) return;
      applyPersona(btn.dataset.persona, true);
      showToast(state.lang === 'fr'
        ? `Profil « ${btn.querySelector('strong').textContent} » appliqué`
        : `Applied "${btn.querySelector('strong').textContent}" profile`);
    });

    $('weights-stack').addEventListener('input', (e) => {
      const input = e.target.closest('[data-weight]');
      if (!input) return;
      const id = input.dataset.weight;
      const val = Number(input.value);
      state.weights[id] = val;
      state.activePersona = 'custom';
      const readout = $(`wval-${id}`);
      if (readout) readout.textContent = val === 0 ? tr('ignore') : `${val} / 5`;
      document.querySelectorAll('.persona-btn').forEach((b) => b.classList.remove('active'));
      recomputeAndRender();
    });

    $('btn-reset-weights').addEventListener('click', () => {
      applyPersona('balanced', true);
      showToast(state.lang === 'fr' ? 'Pondérations et critères réinitialisés' : 'Reset weights & must-haves to Balanced');
    });

    $('veto-stack').addEventListener('change', (e) => {
      const tog = e.target.closest('[data-veto-toggle]');
      if (tog) {
        const id = tog.dataset.vetoToggle;
        if (tog.checked) state.vetoes[id] = true;
        else delete state.vetoes[id];
        state.activePersona = 'custom';
        renderControls();
        recomputeAndRender();
        return;
      }
      const en = e.target.closest('[data-veto-range-enable]');
      if (en) {
        const id = en.dataset.vetoRangeEnable;
        if (en.checked) state.vetoes[id] = Number(en.dataset.default);
        else delete state.vetoes[id];
        state.activePersona = 'custom';
        renderControls();
        recomputeAndRender();
      }
    });

    $('veto-stack').addEventListener('input', (e) => {
      const rng = e.target.closest('[data-veto-range]');
      if (!rng) return;
      const id = rng.dataset.vetoRange;
      const val = Number(rng.value);
      state.vetoes[id] = val;
      state.activePersona = 'custom';
      const db = state.dealBreakers.find((x) => x.id === id);
      const readout = $(`vread-${id}`);
      if (readout && db) {
        readout.textContent = db.unit === '%' ? `${val}%` : `${val} ${db.unit}`;
      }
      recomputeAndRender();
    });

    $('btn-clear-vetoes').addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      const personaObj = state.personas.find((p) => p.id === state.activePersona);
      const hadPersonaVetoes = personaObj && personaObj.vetoes && Object.keys(personaObj.vetoes).length > 0;
      if (Object.keys(state.vetoes).length > 0 || hadPersonaVetoes) {
        state.activePersona = 'custom';
      }
      state.vetoes = {};
      renderControls();
      recomputeAndRender();
      showToast(state.lang === 'fr' ? 'Tous les critères obligatoires ont été effacés' : 'Cleared all must-haves');
    });

    const bInc = $('budget-income');
    if (bInc) {
      bInc.addEventListener('input', (e) => {
        state.budget.grossIncome = Number(e.target.value);
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    document.querySelectorAll('.budget-preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.budget.grossIncome = Number(btn.dataset.inc);
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    });
    const bDown = $('budget-down');
    if (bDown) {
      bDown.addEventListener('input', (e) => {
        state.budget.downPayment = Number(e.target.value);
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bRate = $('budget-rate');
    if (bRate) {
      bRate.addEventListener('input', (e) => {
        state.budget.interestRate = Number(e.target.value);
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bEarn = $('budget-earners');
    if (bEarn) {
      bEarn.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-earners]');
        if (!btn) return;
        state.budget.earners = Number(btn.dataset.earners) === 2 ? 2 : 1;
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bComm = $('budget-commuters');
    if (bComm) {
      bComm.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-commuters]');
        if (!btn) return;
        const val = Number(btn.dataset.commuters);
        state.budget.commuters = [0, 1, 2].includes(val) ? val : 1;
        if (state.budget.commuters !== 2) state.commuteAnchor2Id = null;
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bODays = $('budget-office-days');
    if (bODays) {
      bODays.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-odays]');
        if (!btn) return;
        const days = Number(btn.dataset.odays);
        if (Number.isInteger(days) && days >= 1 && days <= 5) {
          state.budget.officeDays = days;
          if (state.budget.commuters === 0) state.budget.commuters = 1;
          state.budgetCustomized = true;
          renderBudgetControls();
          recomputeAndRender();
        }
      });
    }
    const anc2Sel = $('commute-anchor2-select');
    if (anc2Sel) {
      anc2Sel.addEventListener('change', (e) => {
        state.commuteAnchor2Id = e.target.value || null;
        state.budgetCustomized = true;
        recomputeAndRender();
      });
    }
    const bCapEn = $('budget-cap-enable');
    if (bCapEn) {
      bCapEn.addEventListener('change', (e) => {
        state.budget.enforceCap = e.target.checked;
        if (state.budget.enforceCap && !state.budget.maxMonthlyCost) {
          state.budget.maxMonthlyCost = Number(($('budget-cap-range') && $('budget-cap-range').value) || 4500);
        }
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bCapRng = $('budget-cap-range');
    if (bCapRng) {
      bCapRng.addEventListener('input', (e) => {
        state.budget.maxMonthlyCost = Number(e.target.value);
        state.budgetCustomized = true;
        renderBudgetControls();
        recomputeAndRender();
      });
    }
    const bReset = $('btn-reset-budget');
    if (bReset) {
      bReset.addEventListener('click', () => {
        state.budget = A
          ? { ...A.DEFAULT_BUDGET }
          : { grossIncome: 120000, downPayment: 100000, interestRate: 4.5, earners: 1, commuters: 1, officeDays: 5, enforceCap: false, maxMonthlyCost: null };
        state.commuteAnchor2Id = null;
        state.budgetCustomized = false;
        renderControls();
        recomputeAndRender();
        showToast(state.lang === 'fr' ? 'Budget réinitialisé' : 'Reset household budget to defaults');
      });
    }

    const layerSel = $('map-layer-select');
    if (layerSel) {
      layerSel.addEventListener('change', (e) => {
        state.mapLayer = e.target.value;
        saveSetup();
        updateMapData(getFilteredScored());
        const baseSpec = S && S.MAP_LAYER_LEGENDS && S.MAP_LAYER_LEGENDS[state.mapLayer];
        const spec = baseSpec && I ? I.localizeMapLegend(state.mapLayer, baseSpec, state.lang) : baseSpec;
        if (spec) showToast(state.lang === 'fr' ? `Couche : ${spec.title}` : `Map layer: ${spec.title}`);
      });
    }

    $('btn-fit-gta').addEventListener('click', () => {
      if (map) map.flyTo({ ...getMetroView(), duration: 600 });
    });

    $('btn-zoom-toronto').addEventListener('click', () => {
      if (map) map.flyTo({ center: TORONTO_CENTER, zoom: TORONTO_ZOOM, duration: 600 });
    });

    const metroSel = $('metro-select');
    if (metroSel) {
      metroSel.addEventListener('change', (e) => {
        const nextMetro = e.target.value;
        if (!nextMetro || nextMetro === state.metroId) return;
        loadMetro(nextMetro, false).catch((err) => {
          console.error('Metro switch error:', err);
          showToast('Could not load metro dataset');
        });
      });
    }

    const mobBar = $('mobile-view-bar');
    if (mobBar) {
      mobBar.addEventListener('click', (e) => {
        const btn = e.target.closest('[data-mobile-view]');
        if (btn) setMobileView(btn.dataset.mobileView);
      });
    }

    const ovToggle = $('btn-overlays-toggle');
    if (ovToggle) {
      ovToggle.addEventListener('click', (e) => {
        e.stopPropagation();
        setOverlaysOpen(!state.overlaysOpen);
      });
    }

    const expBtn = $('btn-map-expand');
    if (expBtn) {
      expBtn.addEventListener('click', () => setMapExpanded(!state.mapExpanded));
    }

    document.addEventListener('click', (e) => {
      if (state.overlaysOpen && !e.target.closest('.overlays-menu-wrap')) {
        setOverlaysOpen(false);
      }
    });

    const ovBar = $('map-overlays-bar');
    if (ovBar) {
      ovBar.addEventListener('click', (e) => {
        const pill = e.target.closest('[data-overlay]');
        if (pill) toggleOverlay(pill.dataset.overlay);
      });
    }

    $('btn-method').addEventListener('click', () => {
      $('method-modal').hidden = false;
    });

    const relaxBtn = $('btn-relax-filters');
    if (relaxBtn) {
      relaxBtn.addEventListener('click', () => {
        state.search = '';
        state.region = 'ALL';
        state.vetoes = {};
        state.showVetoed = true;
        if (state.budget) {
          state.budget.enforceCap = false;
          state.budget.maxMonthlyCost = null;
        }
        $('search-input').value = '';
        $('toggle-show-vetoed').checked = true;
        renderControls();
        recomputeAndRender();
      });
    }

    const langBtn = $('btn-lang');
    if (langBtn) {
      langBtn.addEventListener('click', () => {
        state.lang = state.lang === 'fr' ? 'en' : 'fr';
        applyLanguage();
        renderControls();
        recomputeAndRender();
        if (!$('compare-modal').hidden) {
          const refresh = state.showingSampleCompare ? showSampleComparison(true) : renderCompareModal();
          refresh.catch((err) => console.error('Compare refresh error:', err));
        }
      });
    }

    const qAfford = $('btn-quick-afford');
    if (qAfford) {
      qAfford.addEventListener('click', () => {
        if (A) {
          const prov = A.PROVINCE_BY_METRO[state.metroId] || 'ON';
          const netMo = A.estimateMonthlyNetIncome(state.budget.grossIncome, prov, state.budget.earners);
          state.budget.enforceCap = true;
          state.budget.maxMonthlyCost = Math.max(1500, Math.min(12000, Math.round((netMo * 0.35) / 100) * 100));
          state.budgetCustomized = true;
          renderBudgetControls();
          recomputeAndRender();
          closeAllPopovers();
          showToast(state.lang === 'fr'
            ? `Plafond fixé à ${state.budget.maxMonthlyCost.toLocaleString()} $/mois (35 % net)`
            : `Budget cap set to $${state.budget.maxMonthlyCost.toLocaleString()}/mo (35% of net)`);
        }
      });
    }

    $('btn-compare').addEventListener('click', () => {
      state.showingSampleCompare = false;
      $('compare-modal').hidden = false;
      renderCompareModal().catch((err) => {
        console.error('Compare modal error:', err);
        $('compare-modal-body').innerHTML = `<p class="helper-copy">${escapeHtml(tr('compareLoadErr'))}</p>`;
      });
    });

    $('compare-modal-body').addEventListener('click', (e) => {
      const basisBtn = e.target.closest('[data-compare-basis]');
      if (basisBtn) {
        const nextBasis = basisBtn.dataset.compareBasis;
        if (['downtown', 'remote', 'custom'].includes(nextBasis)) {
          state.compareBasis = nextBasis;
          saveSetup();
          renderCompareModal().catch((err) => console.error('Compare basis refresh error:', err));
        }
        return;
      }
      const rm = e.target.closest('[data-remove-compare]');
      if (!rm) return;
      toggleCompare(rm.dataset.removeCompare);
      if (state.compareIds.length < 2) $('compare-modal').hidden = true;
      else renderCompareModal().catch((err) => console.error('Compare refresh error:', err));
    });

    $('btn-share').addEventListener('click', async () => {
      const url = buildShareUrl();
      try {
        await navigator.clipboard.writeText(url);
        showToast(state.lang === 'fr'
          ? 'Lien de partage copié (métropole, poids et critères inclus)'
          : 'Shareable link copied (includes metro, weights & must-haves)');
      } catch (_err) {
        window.history.replaceState(null, '', url);
        showToast(state.lang === 'fr'
          ? 'Barre d’adresse mise à jour avec le lien de partage'
          : 'Updated address bar with shareable link');
      }
    });

    document.querySelectorAll('[data-close]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const id = btn.dataset.close;
        $(id).hidden = true;
        if (id === 'compare-modal') state.showingSampleCompare = false;
      });
    });

    document.querySelectorAll('.modal-backdrop').forEach((bg) => {
      bg.addEventListener('click', (e) => {
        if (e.target === bg) {
          bg.hidden = true;
          if (bg.id === 'compare-modal') state.showingSampleCompare = false;
        }
      });
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        const gDialog = $('guide-dialog');
        if (e.defaultPrevented || (gDialog && gDialog.open)) return;
        const hadOverlay = !$('compare-modal').hidden || !$('method-modal').hidden || state.openPopover || state.overlaysOpen;
        $('compare-modal').hidden = true;
        $('method-modal').hidden = true;
        state.showingSampleCompare = false;
        if (state.overlaysOpen) setOverlaysOpen(false);
        if (state.openPopover) closeAllPopovers();
        if (!hadOverlay && $('welcome') && !$('welcome').hidden) {
          dismissWelcome();
        } else if (!hadOverlay && state.selectedId) {
          closeDossier();
        }
      }
    });
  }

  async function loadMetro(metroId, isBoot = false) {
    const reqSeq = ++metroRequestSeq;
    if (metroAbortController) {
      metroAbortController.abort();
    }
    metroAbortController = new AbortController();
    const { signal } = metroAbortController;

    const metroSelEl = $('metro-select');
    if (metroSelEl) metroSelEl.value = metroId;

    let cached = state.metroCache[metroId];
    if (!cached || !cached.geo) {
      $('map-summary-stat').textContent = `Loading ${metroId.toUpperCase()} open data…`;
      try {
        const config = await loadConfig();
        if (reqSeq !== metroRequestSeq) return;
        const geoUrl = metroId === 'gta'
          ? `./data/gta-boundaries.geojson?v=${DATA_V}`
          : `./data/metros/${encodeURIComponent(metroId)}-boundaries.geojson?v=${DATA_V}`;
        if (cached && cached.data) {
          const geoResp = await fetch(geoUrl, { signal });
          if (!geoResp.ok) throw new Error(`Boundaries HTTP ${geoResp.status} for ${metroId}`);
          const geo = await geoResp.json();
          if (reqSeq !== metroRequestSeq) return;
          cached = { ...cached, geo };
          state.metroCache[metroId] = cached;
        } else {
          const dataUrl = metroId === 'gta'
            ? `./data/gta-real.json?v=${DATA_V}`
            : `./data/metros/${encodeURIComponent(metroId)}-real.json?v=${DATA_V}`;
          const routingUrl = `./data/routing/${encodeURIComponent(metroId)}-routing.json?v=${DATA_V}`;
          const [dataResp, geoResp, routingResp] = await Promise.all([
            fetch(dataUrl, { signal }),
            fetch(geoUrl, { signal }),
            fetch(routingUrl, { signal }).catch(() => null)
          ]);
          if (!dataResp.ok) throw new Error(`Data HTTP ${dataResp.status} for ${metroId}`);
          if (!geoResp.ok) throw new Error(`Boundaries HTTP ${geoResp.status} for ${metroId}`);
          const [raw, geo, routing] = await Promise.all([
            dataResp.json(),
            geoResp.json(),
            routingResp && routingResp.ok ? routingResp.json().catch(() => null) : Promise.resolve(null)
          ]);
          if (reqSeq !== metroRequestSeq) return;
          const data = {
            metroId,
            metros: config.metros.map(({ id, label, full, province }) => ({ id, label, full, province })),
            meta: raw.meta,
            dimensions: config.dimensions,
            personas: config.personas,
            dealBreakers: config.dealBreakers,
            neighbourhoods: raw.neighbourhoods
          };
          cached = { data, geo, routing };
          state.metroCache[metroId] = cached;
        }
      } catch (err) {
        if (err && err.name === 'AbortError') return;
        throw err;
      }
    }

    if (reqSeq !== metroRequestSeq) return;

    const { data, geo, routing } = cached;
    state.metroId = metroId;
    state.routingMatrix = routing || null;
    state.metros = data.metros || state.metros;
    state.meta = data.meta;
    state.dimensions = data.dimensions;
    state.personas = data.personas;
    state.dealBreakers = data.dealBreakers;
    state.rawNeighbourhoods = data.neighbourhoods;
    state.boundariesGeo = geo;
    state.aqhiStations = [];

    const isScoredMetro = ['gta', 'ottawa', 'vancouver', 'calgary', 'hamilton'].includes(metroId);
    if (!isBoot) {
      state.region = 'ALL';
      state.search = '';
      $('search-input').value = '';
      state.selectedId = null;
      state.commuteAnchorId = getMetroAnchors()[0].id;
      state.commuteAnchor2Id = null;
      state.customAnchor = null;
      // Hide GTA-only risk overlay when leaving GTA; refresh rapid transit across all 10 metros
      if (metroId !== 'gta') {
        state.overlays.risk = false;
        setLayerVis(['ov-valley-fill', 'ov-valley-line', 'ov-flight-zone', 'ov-flight-zone-line', 'ov-flight-runway'], false);
        document.querySelectorAll('#map-overlays-bar .overlay-pill[data-gta-only="true"]').forEach((b) => {
          b.classList.remove('active');
          b.setAttribute('aria-pressed', 'false');
        });
      }
      if (state.overlays.transit) {
        ensureTransitOverlay().catch((err) => console.warn('Transit overlay refresh error:', err));
      }
      // Refresh or hide Elementary overlay depending on whether metro has open provincial exam scores
      if (!isScoredMetro) {
        state.overlays.schools = false;
        setLayerVis(['ov-schools-dots'], false);
        document.querySelectorAll('#map-overlays-bar .overlay-pill[data-scored-only="true"]').forEach((b) => {
          b.classList.remove('active');
          b.setAttribute('aria-pressed', 'false');
        });
      } else if (state.overlays.schools) {
        ensureSchoolsOverlay().catch((err) => console.warn('Elem overlay refresh error:', err));
      }
      if (state.overlays.highSchools) {
        ensureHighSchoolsOverlay().catch((err) => console.warn('HS overlay refresh error:', err));
      }
    }

    const metroObj = state.metros.find((m) => m.id === metroId);
    const label = metroObj ? metroObj.label : 'GTA';
    const metroSelSync = $('metro-select');
    if (metroSelSync) metroSelSync.value = metroId;

    const fitBtn = $('btn-fit-gta');
    if (fitBtn) fitBtn.textContent = tr('resetView');
    const toBtn = $('btn-zoom-toronto');
    if (toBtn) toBtn.hidden = metroId !== 'gta';
    document.querySelectorAll('#map-overlays-bar .overlay-pill[data-gta-only="true"]').forEach((btn) => {
      btn.hidden = metroId !== 'gta';
    });
    document.querySelectorAll('#map-overlays-bar .overlay-pill[data-scored-only="true"]').forEach((btn) => {
      btn.hidden = !isScoredMetro;
    });
    updateOverlaysCount();

    if (isBoot) {
      applyPersona('balanced', false);
      readUrlState();
      applyLanguage();
    }

    renderControls();
    renderMethodSources();
    recomputeAndRender(isBoot && Boolean(state.selectedId));

    if (map) {
      const view = getMetroView();
      map.flyTo({ center: view.center, zoom: view.zoom, duration: isBoot ? 0 : 850 });
    }

    if (!isBoot) {
      showToast(state.lang === 'fr'
        ? `Métropole : ${metroObj ? metroObj.full : label} (${state.rawNeighbourhoods.length} secteurs)`
        : `Switched to ${metroObj ? metroObj.full : label} (${state.rawNeighbourhoods.length} areas)`);
    }

    fetchLiveAqhiDirect(metroId)
      .then((aq) => {
        if (reqSeq === metroRequestSeq && aq && aq.metroId === state.metroId && Array.isArray(aq.stations) && aq.stations.length > 0) {
          state.aqhiStations = aq.stations;
          state.aqhiFetchedAt = aq.fetchedAt;
          renderDossier();
        }
      })
      .catch(() => {});
  }

  async function boot() {
    try {
      initMap();
    } catch (mapErr) {
      console.warn('Map initialization warning:', mapErr);
    }
    bindEvents();

    const params = new URLSearchParams(initialQuery);
    const initMetro = (params.get('m') || 'gta').toLowerCase();
    const validMetros = new Set(['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg']);
    await loadMetro(validMetros.has(initMetro) ? initMetro : 'gta', true);
    bindGuide();
    $('welcome').hidden = shared || remember || preferences.dismissed();
    if (!$('welcome').hidden) syncMatcherUI();
    if (map) {
      map.resize();
      new ResizeObserver(() => {
        if ($('gta-map').clientWidth) map.resize();
      }).observe($('gta-map'));
    }
  }

  boot().catch((err) => {
    console.error('canlive boot error:', err);
    $('map-summary-stat').textContent = 'Could not load Canadian metro dataset';
  });
})();
