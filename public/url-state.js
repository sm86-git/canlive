'use strict';

/**
 * canlive — Pure, validated URL state parser & serializer.
 *
 * Keeps shareable URLs deterministic and safe against malformed JSON,
 * prototype pollution, out-of-range numeric parameters, and cleared
 * persona deal-breakers being silently restored on reload.
 */
(function (global) {
  const VALID_METROS = new Set(['gta', 'vancouver', 'montreal', 'calgary', 'ottawa', 'halifax', 'edmonton', 'hamilton', 'quebec', 'winnipeg']);
  const VALID_LANGS = new Set(['en', 'fr']);
  const VALID_MAP_LAYERS = new Set(['fit', 'monthly_cost', 'leftover', 'price', 'commute', 'evidence', 'guardrails']);
  const VALID_COMPARE_BASES = new Set(['downtown', 'remote', 'custom']);
  const SAFE_AREA_ID_RE = /^[a-z0-9][a-z0-9_-]{1,80}$/i;

  function vetoesEqual(a, b) {
    const objA = a && typeof a === 'object' ? a : {};
    const objB = b && typeof b === 'object' ? b : {};
    const keysA = Object.keys(objA).sort();
    const keysB = Object.keys(objB).sort();
    if (keysA.length !== keysB.length) return false;
    for (let i = 0; i < keysA.length; i++) {
      if (keysA[i] !== keysB[i]) return false;
      if (objA[keysA[i]] !== objB[keysB[i]]) return false;
    }
    return true;
  }

  function weightsEqual(a, b, dimensions) {
    const objA = a && typeof a === 'object' ? a : {};
    const objB = b && typeof b === 'object' ? b : {};
    const dims = Array.isArray(dimensions) ? dimensions : [];
    for (const d of dims) {
      if (objA[d.id] !== objB[d.id]) return false;
    }
    return true;
  }

  function sanitizeVetoes(raw, dealBreakers) {
    if (raw == null || typeof raw !== 'object' || Array.isArray(raw)) return null;
    const out = {};
    const list = Array.isArray(dealBreakers) ? dealBreakers : [];
    for (const db of list) {
      if (!Object.prototype.hasOwnProperty.call(raw, db.id)) continue;
      const val = raw[db.id];
      if (db.type === 'toggle') {
        if (val === true) out[db.id] = true;
      } else if (db.type === 'range') {
        if (typeof val === 'number' && Number.isFinite(val) && val >= db.min && val <= db.max) {
          out[db.id] = val;
        }
      }
    }
    return out;
  }

  function parseUrlState(search, context) {
    const ctx = context || {};
    const personas = Array.isArray(ctx.personas) ? ctx.personas : [];
    const dimensions = Array.isArray(ctx.dimensions) ? ctx.dimensions : [];
    const dealBreakers = Array.isArray(ctx.dealBreakers) ? ctx.dealBreakers : [];
    const regions = Array.isArray(ctx.regions) ? ctx.regions : [];
    const commuteAnchors = Array.isArray(ctx.commuteAnchors) ? ctx.commuteAnchors : [];
    const neighbourhoods = Array.isArray(ctx.neighbourhoods) ? ctx.neighbourhoods : [];

    const balanced = personas.find((p) => p.id === 'balanced') || personas[0];
    const baseWeights = balanced && balanced.weights ? { ...balanced.weights } : {};
    const defaultAnchorId = commuteAnchors.length > 0 ? commuteAnchors[0].id : 'union';

    const result = {
      activePersona: balanced ? balanced.id : 'balanced',
      weights: { ...baseWeights },
      vetoes: {},
      region: 'ALL',
      housingMode: 'all',
      rentBedrooms: '2br',
      rentBasis: 'vacant',
      commuteMode: 'transit',
      commuteAnchorId: defaultAnchorId,
      commuteAnchor2Id: null,
      compareBasis: 'downtown',
      customAnchor: null,
      selectedId: null,
      compareIds: [],
      mapLayer: 'fit',
      lang: 'en',
      budget: {
        grossIncome: 120000,
        downPayment: 100000,
        interestRate: 4.5,
        earners: 1,
        commuters: 1,
        officeDays: 5,
        enforceCap: false,
        maxMonthlyCost: null
      }
    };

    const params = new URLSearchParams(search || '');

    let appliedPersona = balanced || null;
    const pParam = params.get('p');
    if (pParam) {
      const foundPersona = personas.find((x) => x.id === pParam);
      if (foundPersona) {
        appliedPersona = foundPersona;
        result.activePersona = foundPersona.id;
        result.weights = { ...foundPersona.weights };
        result.vetoes = sanitizeVetoes(foundPersona.vetoes, dealBreakers) || {};
      }
    }

    const wParam = params.get('w');
    if (wParam != null) {
      const parts = wParam.split(',');
      if (parts.length === dimensions.length && parts.every((s) => /^\d+$/.test(s))) {
        const parsedNums = parts.map((s) => Number(s));
        if (parsedNums.every((v) => Number.isInteger(v) && v >= 0 && v <= 5)) {
          dimensions.forEach((d, idx) => {
            result.weights[d.id] = parsedNums[idx];
          });
          if (!appliedPersona || !weightsEqual(result.weights, appliedPersona.weights, dimensions)) {
            result.activePersona = 'custom';
          }
        }
      }
    }

    if (params.has('v')) {
      const vParam = params.get('v');
      try {
        const parsed = JSON.parse(vParam);
        const clean = sanitizeVetoes(parsed, dealBreakers);
        if (clean !== null) {
          result.vetoes = clean;
          const baseVetoes = appliedPersona ? appliedPersona.vetoes : {};
          if (!vetoesEqual(result.vetoes, baseVetoes)) {
            result.activePersona = 'custom';
          }
        }
      } catch (_e) {
        // Ignore malformed JSON in v parameter
      }
    }

    const reg = params.get('r');
    if (reg && (reg === 'ALL' || regions.includes(reg))) {
      result.region = reg;
    }

    const hmode = params.get('h');
    if (hmode && ['all', 'rent', 'condo', 'freehold'].includes(hmode)) {
      result.housingMode = hmode;
    }

    const beds = params.get('b');
    if (beds && ['studio', '1br', '2br', '3br'].includes(beds)) {
      result.rentBedrooms = beds;
    }

    const rbasis = params.get('rb');
    if (rbasis && ['vacant', 'occupied', 'condo'].includes(rbasis)) {
      result.rentBasis = rbasis;
    }

    const cmode = params.get('cm');
    if (cmode && ['transit', 'drive', 'best'].includes(cmode)) {
      result.commuteMode = cmode;
    }

    const anc = params.get('a');
    if (anc) {
      if (anc.startsWith('area:')) {
        const areaId = anc.slice(5);
        const found = neighbourhoods.find((x) => x.id === areaId);
        if (found) {
          result.commuteAnchorId = 'custom';
          result.customAnchor = {
            id: `area:${found.id}`,
            label: `${found.name} (Workplace)`,
            short: found.name.length > 18 ? found.name.slice(0, 17) + '…' : found.name,
            lat: found.lat,
            lng: found.lng,
            railHub: found.transit && found.transit.stationsInsideCount > 0
          };
        }
      } else if (commuteAnchors.some((x) => x.id === anc)) {
        result.commuteAnchorId = anc;
      }
    }

    const validIds = new Set(neighbourhoods.map((x) => x.id));
    const sel = params.get('n');
    if (sel && validIds.has(sel)) {
      result.selectedId = sel;
    }

    const cmp = params.get('c');
    if (cmp) {
      const activeMetro = VALID_METROS.has(ctx.metroId) ? ctx.metroId : 'gta';
      const seen = new Set();
      const ids = [];
      for (const rawTok of cmp.split(',')) {
        const tok = rawTok.trim();
        if (!tok) continue;
        let mId = activeMetro;
        let aId = tok;
        if (tok.includes(':')) {
          const parts = tok.split(':');
          if (parts.length !== 2) continue;
          mId = parts[0].toLowerCase();
          aId = parts[1];
          if (!VALID_METROS.has(mId) || !SAFE_AREA_ID_RE.test(aId)) continue;
          if (mId === activeMetro && !validIds.has(aId)) continue;
        } else {
          if (!validIds.has(aId)) continue;
        }
        const dedupKey = `${mId}:${aId}`;
        if (seen.has(dedupKey)) continue;
        seen.add(dedupKey);
        ids.push(mId === activeMetro ? aId : `${mId}:${aId}`);
        if (ids.length >= 3) break;
      }
      result.compareIds = ids;
    }

    const incRaw = params.get('inc');
    if (incRaw != null && /^\d+$/.test(incRaw)) {
      const inc = Number(incRaw);
      if (Number.isInteger(inc) && inc >= 30000 && inc <= 600000) {
        result.budget.grossIncome = inc;
      }
    }

    const dpRaw = params.get('dp');
    if (dpRaw != null && /^\d+$/.test(dpRaw)) {
      const dp = Number(dpRaw);
      if (Number.isInteger(dp) && dp >= 0 && dp <= 2000000) {
        result.budget.downPayment = dp;
      }
    }

    const irRaw = params.get('ir');
    if (irRaw != null && /^\d+(?:\.\d+)?$/.test(irRaw)) {
      const ir = Number(irRaw);
      if (Number.isFinite(ir) && ir >= 2.0 && ir <= 9.0) {
        result.budget.interestRate = Math.round(ir * 10) / 10;
      }
    }

    const neRaw = params.get('ne');
    if (neRaw === '1' || neRaw === '2') {
      result.budget.earners = Number(neRaw);
    }

    const ncRaw = params.get('nc');
    if (ncRaw === '0' || ncRaw === '1' || ncRaw === '2') {
      result.budget.commuters = Number(ncRaw);
    }

    const odRaw = params.get('od');
    if (odRaw != null && /^[0-5]$/.test(odRaw)) {
      result.budget.officeDays = Number(odRaw);
    }

    const a2Raw = params.get('a2');
    if (a2Raw && commuteAnchors.some((x) => x.id === a2Raw) && a2Raw !== result.commuteAnchorId) {
      result.commuteAnchor2Id = a2Raw;
    }

    const cbRaw = params.get('cb');
    if (cbRaw && VALID_COMPARE_BASES.has(cbRaw.toLowerCase())) {
      result.compareBasis = cbRaw.toLowerCase();
    }

    const layerParam = params.get('l');
    if (layerParam && VALID_MAP_LAYERS.has(layerParam)) {
      result.mapLayer = layerParam;
    }

    const langParam = params.get('lang');
    if (langParam && VALID_LANGS.has(langParam.toLowerCase())) {
      result.lang = langParam.toLowerCase();
    }

    const mbRaw = params.get('mb');
    if (mbRaw != null && /^\d+$/.test(mbRaw)) {
      const mb = Number(mbRaw);
      if (Number.isInteger(mb) && mb >= 1000 && mb <= 15000) {
        result.budget.enforceCap = true;
        result.budget.maxMonthlyCost = mb;
      }
    }

    return result;
  }

  function serializeUrlState(state, context) {
    const ctx = context || {};
    const personas = Array.isArray(ctx.personas) ? ctx.personas : [];
    const dimensions = Array.isArray(ctx.dimensions) ? ctx.dimensions : [];
    const params = new URLSearchParams();

    if (state.metroId && state.metroId !== 'gta') params.set('m', state.metroId);
    if (state.mapLayer && state.mapLayer !== 'fit' && VALID_MAP_LAYERS.has(state.mapLayer)) params.set('l', state.mapLayer);
    if (state.lang && state.lang === 'fr') params.set('lang', 'fr');
    if (state.activePersona && state.activePersona !== 'balanced') params.set('p', state.activePersona);
    params.set('w', dimensions.map((d) => state.weights[d.id]).join(','));

    const personaObj = personas.find((p) => p.id === state.activePersona);
    const personaDefaultVetoes = personaObj && personaObj.vetoes ? personaObj.vetoes : {};
    const activeVetoes = state.vetoes && typeof state.vetoes === 'object' ? state.vetoes : {};
    if (Object.keys(activeVetoes).length > 0 || !vetoesEqual(activeVetoes, personaDefaultVetoes)) {
      params.set('v', JSON.stringify(activeVetoes));
    }

    if (state.region && state.region !== 'ALL') params.set('r', state.region);
    if (state.housingMode && state.housingMode !== 'all') params.set('h', state.housingMode);
    if (state.rentBedrooms && state.rentBedrooms !== '2br') params.set('b', state.rentBedrooms);
    if (state.rentBasis && state.rentBasis !== 'vacant' && ['occupied', 'condo'].includes(state.rentBasis)) {
      params.set('rb', state.rentBasis);
    }
    if (state.commuteMode && state.commuteMode !== 'transit') params.set('cm', state.commuteMode);
    if (state.commuteAnchorId === 'custom' && state.customAnchor) {
      params.set('a', state.customAnchor.id);
    } else if (state.commuteAnchorId && state.commuteAnchorId !== 'union') {
      params.set('a', state.commuteAnchorId);
    }
    if (state.commuteAnchor2Id && state.commuteAnchor2Id !== state.commuteAnchorId) {
      params.set('a2', state.commuteAnchor2Id);
    }
    if (state.compareBasis && state.compareBasis !== 'downtown' && VALID_COMPARE_BASES.has(state.compareBasis)) {
      params.set('cb', state.compareBasis);
    }
    if (state.selectedId) params.set('n', state.selectedId);
    if (Array.isArray(state.compareIds) && state.compareIds.length > 0) {
      const activeMetro = state.metroId || 'gta';
      const compactIds = state.compareIds.map((tok) => {
        const prefix = `${activeMetro}:`;
        return typeof tok === 'string' && tok.startsWith(prefix) ? tok.slice(prefix.length) : tok;
      });
      params.set('c', compactIds.join(','));
    }

    const b = state.budget && typeof state.budget === 'object' ? state.budget : null;
    if (b) {
      if (Number.isInteger(b.grossIncome) && b.grossIncome !== 120000 && b.grossIncome >= 30000 && b.grossIncome <= 600000) {
        params.set('inc', String(b.grossIncome));
      }
      if (Number.isInteger(b.downPayment) && b.downPayment !== 100000 && b.downPayment >= 0 && b.downPayment <= 2000000) {
        params.set('dp', String(b.downPayment));
      }
      if (typeof b.interestRate === 'number' && Number.isFinite(b.interestRate) && Math.abs(b.interestRate - 4.5) >= 0.05 && b.interestRate >= 2.0 && b.interestRate <= 9.0) {
        params.set('ir', b.interestRate.toFixed(1));
      }
      if (b.earners === 2) {
        params.set('ne', '2');
      }
      if (b.commuters === 0 || b.commuters === 2) {
        params.set('nc', String(b.commuters));
      }
      if (Number.isInteger(b.officeDays) && b.officeDays >= 0 && b.officeDays <= 4) {
        params.set('od', String(b.officeDays));
      }
      if (b.enforceCap && Number.isInteger(b.maxMonthlyCost) && b.maxMonthlyCost >= 1000 && b.maxMonthlyCost <= 15000) {
        params.set('mb', String(b.maxMonthlyCost));
      }
    }

    const qs = params.toString();
    const origin = ctx.origin || '';
    const pathname = ctx.pathname || '/';
    return `${origin}${pathname}${qs ? '?' + qs : ''}`;
  }

  global.CanliveUrlState = {
    sanitizeVetoes,
    vetoesEqual,
    weightsEqual,
    parseUrlState,
    serializeUrlState
  };
})(window);
