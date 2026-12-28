'use strict';

/**
 * canlive — Bilingual EN/FR UI Localization Helper (v2.0)
 *
 * Lightweight zero-dependency string table covering topbar controls,
 * tabs, dimensions, starter profiles, deal-breakers, overlays, budget
 * labels, affordability statuses, and comparison modal headings.
 */
(function (global) {
  const VALID_LANGS = new Set(['en', 'fr']);

  const STRINGS = {
    en: {
      searchPlaceholder: 'Search neighbourhood, city, school, station or park…',
      sourcesBtn: 'Sources & method',
      shareBtn: 'Copy share link',
      compareBtn: 'Compare',
      housing: 'Housing',
      rentUnit: 'Rent Unit',
      commute: 'Commute',
      travel: 'Travel',
      modeAll: 'Balanced',
      modeRent: 'Renting',
      modeCondo: 'Condo',
      modeFreehold: 'Freehold',
      cmodeTransit: 'Transit',
      cmodeDrive: 'Driving',
      cmodeBest: 'Fastest',
      tabRanked: 'Ranked',
      tabPriorities: 'Priorities',
      tabGuardrails: 'Guardrails',
      tabBudget: 'Budget',
      profileLabel: 'Profile:',
      showVetoed: 'Show vetoed',
      starterProfiles: 'Starter Profiles',
      reset: 'Reset',
      dimWeights: 'Dimension Weights',
      hardGuardrails: 'Hard Deal-Breaker Guardrails',
      clearAll: 'Clear all',
      householdBudget: 'Household Budget',
      grossIncome: 'Gross Household Income',
      downPayment: 'Down Payment',
      mortgageRate: 'Mortgage Rate (5-yr)',
      commuters: 'Commuters',
      earners: 'Earners',
      monthlyCap: 'Hard Monthly Cost Cap',
      quickAfford: 'Where can I afford?',
      legendTitle: 'Anchored Fit Score',
      legendVeto: 'Vetoed by guardrail',
      zoomToronto: 'Zoom Toronto',
      ovTransit: 'Rapid Transit',
      ovRisk: 'Airport & Valleys',
      ovSchools: 'Elementary Schools',
      ovHighSchools: 'High Schools',
      compareTitle: 'Side-by-Side Area Comparison',
      methodTitle: 'Open Data Sources & Scoring Methodology',
      statusComfortable: 'Comfortable',
      statusStretched: 'Stretched',
      statusOverBudget: 'Over Budget',
      statusInsufficient: 'Insufficient data',
      ignore: 'Ignore',
      off: 'Off',
      active: 'Active',
      monthlyCostTitle: 'Household Monthly Cost',
      breakdownTitle: '7-Dimension Open-Data Breakdown',
      contextTitle: 'Unscored Context & Screening Proxies'
    },
    fr: {
      searchPlaceholder: 'Rechercher quartier, ville, école, station ou parc…',
      sourcesBtn: 'Sources et méthode',
      shareBtn: 'Copier le lien',
      compareBtn: 'Comparer',
      housing: 'Logement',
      rentUnit: 'Logements',
      commute: 'Trajet',
      travel: 'Mode',
      modeAll: 'Équilibré',
      modeRent: 'Locatif',
      modeCondo: 'Condo',
      modeFreehold: 'Unifamil.',
      cmodeTransit: 'Transport',
      cmodeDrive: 'Auto',
      cmodeBest: 'Plus rapide',
      tabRanked: 'Classés',
      tabPriorities: 'Priorités',
      tabGuardrails: 'Critères',
      tabBudget: 'Budget',
      profileLabel: 'Profil :',
      showVetoed: 'Voir exclus',
      starterProfiles: 'Profils de départ',
      reset: 'Réinitialiser',
      dimWeights: 'Pondération des dimensions',
      hardGuardrails: 'Critères éliminatoires stricts',
      clearAll: 'Tout effacer',
      householdBudget: 'Budget du ménage',
      grossIncome: 'Revenu brut du ménage',
      downPayment: 'Mise de fonds',
      mortgageRate: 'Taux hypothécaire (5 ans)',
      commuters: 'Navetteurs',
      earners: 'Salariés',
      monthlyCap: 'Plafond mensuel strict',
      quickAfford: 'Où puis-je acheter/louer?',
      legendTitle: 'Indice d’adéquation',
      legendVeto: 'Exclu par critère',
      zoomToronto: 'Zoom Toronto',
      ovTransit: 'Transport rapide',
      ovRisk: 'Aéroport et vallées',
      ovSchools: 'Écoles primaires',
      ovHighSchools: 'Écoles secondaires',
      compareTitle: 'Comparaison côte à côte',
      methodTitle: 'Sources ouvertes et méthodologie',
      statusComfortable: 'Confortable',
      statusStretched: 'Serré',
      statusOverBudget: 'Hors budget',
      statusInsufficient: 'Données insuff.',
      ignore: 'Ignorer',
      off: 'Inactif',
      active: 'Actif',
      monthlyCostTitle: 'Coût mensuel du ménage',
      breakdownTitle: 'Ventilation sur 7 dimensions',
      contextTitle: 'Contexte non pondéré et indicateurs'
    }
  };

  const DIM_LABELS_FR = {
    housing: 'Logement, taxes et effort',
    transit: 'Transport rapide et trajet',
    safety: 'Sécurité (IGC 2025)',
    schools: 'Écoles (primaire et secondaire)',
    green: 'Parcs publics et espaces verts',
    winterClimate: 'Climat hivernal et marche',
    civic: 'Hôpitaux et accès civique'
  };

  const PERSONA_NAMES_FR = {
    balanced: 'Équilibré',
    commuter: 'Navetteur train/métro',
    family: 'Famille en croissance',
    value: 'Valeur taxes et logement',
    quietgreen: 'Parcs, sécurité et calme'
  };

  const DB_LABELS_FR = {
    maxTaxRate: 'Taux foncier 2026 max.',
    maxUnionMins: 'Temps de trajet max.',
    maxCsi2025: 'IGC 2025 max. (criminalité)',
    minEqaoPct: 'Score primaire min.',
    minHsEqaoPct: 'Score secondaire min.',
    minFreeholdPct: 'Part unifam./jumelé/rangée min.',
    minParkPct: 'Part parcs publics min.',
    maxHospitalKm: 'Distance max. à un hôpital',
    requireStationInside: 'Station rapide dans le secteur',
    noFlightPath: 'Exclure la zone de proximité aéroport',
    requireFrenchSchool: 'École francophone locale'
  };

  function normLang(lang) {
    return VALID_LANGS.has(lang) ? lang : 'en';
  }

  function t(key, lang = 'en') {
    const l = normLang(lang);
    return (STRINGS[l] && STRINGS[l][key]) || STRINGS.en[key] || key;
  }

  function localizeDimensionLabel(d, lang = 'en') {
    if (normLang(lang) === 'fr' && d && DIM_LABELS_FR[d.id]) return DIM_LABELS_FR[d.id];
    return d ? d.label : '';
  }

  function localizePersonaName(p, lang = 'en') {
    if (normLang(lang) === 'fr' && p && PERSONA_NAMES_FR[p.id]) return PERSONA_NAMES_FR[p.id];
    return p ? p.name : '';
  }

  function localizeDealBreakerLabel(db, lang = 'en') {
    if (normLang(lang) === 'fr' && db && DB_LABELS_FR[db.id]) return DB_LABELS_FR[db.id];
    return db ? db.label : '';
  }

  global.CanliveI18n = {
    VALID_LANGS,
    STRINGS,
    normLang,
    t,
    localizeDimensionLabel,
    localizePersonaName,
    localizeDealBreakerLabel
  };
})(window);
