'use strict';

(function (global) {
  const WELCOME = 'canlive.welcome.v1';
  const SETUP = 'canlive.setup.v1';

  // Browsers can reject even reading localStorage. No storage is needed to explore.
  function storage(host) {
    function read(key) {
      try { return host.localStorage.getItem(key); } catch { return null; }
    }
    function write(key, value) {
      try {
        if (value === null) host.localStorage.removeItem(key);
        else host.localStorage.setItem(key, value);
        return true;
      } catch { return false; }
    }
    return {
      dismissed: () => read(WELCOME) === '1',
      dismiss: () => write(WELCOME, '1'),
      saved: () => {
        const query = read(SETUP);
        // Share URLs always contain the seven dimension weights. Validate all other
        // values through the regular URL parser after loading the saved metro.
        return query && query.length < 4096 && query.startsWith('?') &&
          /^[0-5](,[0-5]){6}$/.test(new URLSearchParams(query).get('w')) ? query : '';
      },
      save: (query) => write(SETUP, query),
      forget: () => write(SETUP, null)
    };
  }

  function rank(items, selected) {
    const eligible = items.filter((n) => !n.isVetoed);
    return {
      eligibleCount: eligible.length,
      eligibleRank: selected.isVetoed ? null :
        1 + eligible.filter((n) => n.fitScore > selected.fitScore).length
    };
  }

  // Isolate the three metro-wide searches from the two budget adjustments.
  // The comparison and the rent/buy explanation never edit the household.
  function applyExample(kind, state, primaryAnchor) {
    const budget = state.budget;
    if (kind === 'buy') {
      state.housingMode = 'condo';
      budget.grossIncome = 150000;
      budget.enforceCap = false;
      budget.maxMonthlyCost = null;
      state.budgetCustomized = true;
      return 'budget';
    }
    if (kind === 'hybrid') {
      budget.commuters = Math.max(1, budget.commuters);
      budget.officeDays = 2;
      state.budgetCustomized = true;
      return 'budget';
    }
    if (!['rent', 'commute', 'schools'].includes(kind)) return null;

    Object.assign(state, {
      search: '', region: 'ALL', showVetoed: false, selectedId: null,
      dossierTab: 'overview', vetoes: {}, activePersona: 'custom', mapLayer: 'fit'
    });
    budget.enforceCap = false;
    budget.maxMonthlyCost = null;
    if (kind === 'rent') {
      state.housingMode = 'rent';
      state.rentBedrooms = '2br';
      state.budgetCustomized = true;
      budget.enforceCap = true;
      budget.maxMonthlyCost = 2500;
      state.mapLayer = 'monthly_cost';
    } else if (kind === 'commute') {
      state.commuteAnchorId = primaryAnchor.id;
      if (state.commuteAnchor2Id === primaryAnchor.id) state.commuteAnchor2Id = null;
      state.commuteMode = 'transit';
      budget.commuters = Math.max(1, budget.commuters);
      state.vetoes.maxUnionMins = 30;
      state.mapLayer = 'commute';
    } else {
      const baseline = state.personas.find((p) => p.id === 'balanced');
      state.weights = { ...baseline.weights, schools: 5, green: 5 };
    }
    return 'list';
  }

  global.CanliveGuide = { storage, rank, applyExample };
})(window);
