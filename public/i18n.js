'use strict';

/**
 * canlive — Bilingual EN/FR UI Localization Helper (v2.2)
 *
 * Lightweight zero-dependency string table covering topbar controls,
 * sidebar selectors, tabs, dimensions, starter profiles, deal-breakers,
 * budget summary, map layers/legends/overlays, list cards, area dossiers,
 * comparison modal, method modal, and common status/veto phrases.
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
      bedStudio: 'Studio',
      bed1br: '1BR',
      bed2br: '2BR',
      bed3br: '3BR+',
      cmodeTransit: 'Transit',
      cmodeDrive: 'Driving',
      cmodeBest: 'Fastest',
      allMetroPrefix: 'All ',
      fitPrefix: 'Fit ',
      customProfile: 'Custom',
      tabRanked: 'Ranked',
      tabPriorities: 'Priorities',
      tabGuardrails: 'Guardrails',
      tabBudget: 'Budget',
      profileLabel: 'Profile:',
      showVetoed: 'Show excluded',
      starterProfiles: 'Starter Profiles',
      starterProfilesHelp: 'Scores stay anchored to real Canadian public benchmarks rather than triple-ranked percentiles.',
      reset: 'Reset',
      dimWeights: 'Dimension Weights',
      dimWeightsNote: '0 = Ignore · 5 = Crucial',
      hardGuardrails: 'Must-Haves',
      hardGuardrailsHelp: 'Exclude areas that miss your non-negotiable requirements. Excluded areas are dimmed and marked <strong>Excluded</strong>.',
      clearAll: 'Clear all',
      maxCommuteToPrefix: 'Max Commute to ',
      parksPendingSuffix: ' (pending GIS — inactive here)',
      householdBudget: 'Household Budget',
      householdBudgetHelp: 'Estimates monthly housing + commute outlays using Canadian semi-annual mortgage compounding, 2026 federal/provincial tax brackets, and OSFI B-20 stress testing.',
      grossIncome: 'Gross Household Income',
      downPayment: 'Down Payment',
      mortgageRate: 'Mortgage Rate (5-yr)',
      commuters: 'Commuters',
      earners: 'Earners',
      monthlyCap: 'Hard Monthly Cost Cap',
      quickAfford: 'Where can I afford?',
      yrSuffix: '/yr',
      moSuffix: '/mo',
      estNetTakeHome: 'Est. Net Take-Home',
      osfiMaxPurchase: 'OSFI Max Purchase',
      downPmtLimited: 'Down-pmt limited',
      buyingCondo: 'Buying Condo',
      buyingHouse: 'Buying House',
      buyingBenchmark: 'Buying Benchmark',
      comfortableLower: 'comfortable',
      stretchedLower: 'stretched',
      ofWord: 'of',
      legendTitle: 'Match Score',
      legendTitleTip: '0–100 score anchored to real Canadian benchmarks (crime avg, commute times, tax, schools, parks) weighted by your priorities. Real areas typically range from 40 to 75.',
      legendVeto: 'Excluded by must-haves',
      matchingWord: 'matching',
      vetoedWord: 'excluded',
      officialAreasWord: 'official',
      areasWord: 'areas',
      zoomToronto: 'Zoom Toronto',
      ovTransit: 'Rapid Transit',
      ovRisk: 'Airport & Valleys',
      ovSchools: 'Elementary Schools',
      ovHighSchools: 'High Schools',
      compareTitle: 'Side-by-Side Area Comparison',
      compareSubtitle: 'Open-data figures alongside anchored fit scores. Geographic scale (Neighbourhood, Quartier, Ward, Community, Municipality) is labelled explicitly.',
      compareEmpty: 'Select 2 or 3 areas to compare side by side.',
      compareLoading: 'Loading comparison data for selected metros…',
      compareLoadErr: 'Could not load one of the selected metros for comparison.',
      methodTitle: 'Open Data Sources & Scoring Methodology',
      methodSubtitle: '1,463 official areas across 10 Canadian metros (GTA, Vancouver, Montréal, Calgary, Ottawa, Halifax, Edmonton, Hamilton, Québec City, and Winnipeg) built from federal, provincial, and municipal open data.',
      methodSec1: '1. Official Public Data Feeds',
      methodSec2: '2. Sub-City 905 Granularity & Scale Transparency',
      methodSec3: '3. Methodological Safeguards',
      methodSec4: '4. Open Source & Companion Project',
      tableCategory: 'Category',
      tableOfficialSource: 'Official Source',
      tablePeriod: 'Period',
      emptyHeadline: '1,463 official areas across 10 Canadian metros, built on open government data.',
      emptyCopy: 'Compare neighbourhoods, boroughs, quartiers, wards, communities, and municipalities across GTA, Metro Vancouver, Greater Montréal, Calgary, Ottawa, Halifax, Edmonton, Hamilton, Québec City, and Winnipeg.',
      statusComfortable: 'Comfortable',
      statusStretched: 'Stretched',
      statusOverBudget: 'Over Budget',
      statusInsufficient: 'Insufficient data',
      layerFit: 'Layer: Match Score',
      layerMonthlyCost: 'Layer: Monthly Cost',
      layerLeftover: 'Layer: Monthly Leftover',
      layerPrice: 'Layer: Purchase Price',
      layerCommute: 'Layer: Commute Time',
      layerEvidence: 'Layer: Housing Evidence',
      layerGuardrails: 'Layer: Meets Must-Haves',
      ignore: 'Ignore',
      off: 'Off',
      active: 'Active',
      monthlyCostTitle: 'Household Monthly Cost',
      breakdownTitle: '7-Dimension Open-Data Breakdown',
      contextTitle: 'Unscored Context & Screening Proxies',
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
      payPerRide: 'pay/ride',
      twoWorkplaces: '2 workplaces',
      remoteOfficeDays: 'Remote (0 office days)',
      metroPickerLabel: 'Switch Canadian metro',
      shareBtnShort: 'Share',
      sourcesBtnShort: 'Method',
      filtersBtn: 'Filters',
      tabExplore: 'Explore',
      tabPrefs: 'Preferences',
      quickStartLabel: 'Start with:',
      qsRent: 'Renting · 2BR',
      qsUnderCap: 'Under $4.5k/mo',
      qsFamily: 'Family & Schools',
      qsTransit: 'Fast Transit',
      dismissQuickStart: 'Dismiss quick start',
      overlaysBtn: 'Overlays',
      expandMap: 'Expand map',
      splitView: 'Show details',
      resetView: 'Reset view',
      dtabOverview: 'Overview',
      dtabScores: 'Scores (7)',
      dtabLocal: 'Schools & Local',
      adjustBudgetCta: 'Adjust my budget →',
      kpiMonthlyCost: 'Est. Monthly Cost',
      kpiSchools: 'Schools',
      mobList: 'List',
      mobMap: 'Map',
      mobDetails: 'Details',
      passesTag: 'Matches',
      tipCsi: 'Crime Severity Index (Statistics Canada; Canada avg = 75.0, lower is safer)',
      tipOsfi: 'Office of the Superintendent of Financial Institutions B-20 stress test (GDS ≤ 39%)',
      tipEqao: 'Education Quality and Accountability Office provincial assessments (Ontario)',
      tipPmd: 'Statistics Canada Proximity Measures Database (walkable daily amenities)',
      tipAqhi: 'Environment and Climate Change Canada live Air Quality Health Index'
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
      bedStudio: 'Studio',
      bed1br: '1 ch.',
      bed2br: '2 ch.',
      bed3br: '3 ch.+',
      cmodeTransit: 'Transport',
      cmodeDrive: 'Auto',
      cmodeBest: 'Plus rapide',
      allMetroPrefix: 'Tout ',
      fitPrefix: 'Vue ',
      customProfile: 'Personnalisé',
      tabRanked: 'Classés',
      tabPriorities: 'Priorités',
      tabGuardrails: 'Critères',
      tabBudget: 'Budget',
      profileLabel: 'Profil :',
      showVetoed: 'Voir exclus',
      starterProfiles: 'Profils de départ',
      starterProfilesHelp: 'Les indices restent ancrés à de vraies références publiques canadiennes plutôt qu’à des centiles triples.',
      reset: 'Réinitialiser',
      dimWeights: 'Pondération des dimensions',
      dimWeightsNote: '0 = Ignorer · 5 = Crucial',
      hardGuardrails: 'Critères obligatoires',
      hardGuardrailsHelp: 'Évitez qu’une moyenne élevée ne masque un défaut inacceptable. Tout secteur enfreignant un critère actif est atténué et marqué <strong>Exclu</strong>.',
      clearAll: 'Tout effacer',
      maxCommuteToPrefix: 'Trajet max. vers ',
      parksPendingSuffix: ' (SIG en attente — inactif ici)',
      householdBudget: 'Budget du ménage',
      householdBudgetHelp: 'Estime les coûts mensuels logement + trajet avec la capitalisation hypothécaire semi-annuelle canadienne, les tranches fiscales 2026 et le test de résistance BSIF B-20.',
      grossIncome: 'Revenu brut du ménage',
      downPayment: 'Mise de fonds',
      mortgageRate: 'Taux hypothécaire (5 ans)',
      commuters: 'Navetteurs',
      earners: 'Salariés',
      monthlyCap: 'Plafond mensuel strict',
      quickAfford: 'Où puis-je acheter/louer?',
      yrSuffix: '/an',
      moSuffix: '/mois',
      estNetTakeHome: 'Revenu net est.',
      osfiMaxPurchase: 'Achat max. BSIF',
      downPmtLimited: 'Limité par mise de fonds',
      buyingCondo: 'Achat condo',
      buyingHouse: 'Achat maison',
      buyingBenchmark: 'Achat référence',
      comfortableLower: 'confortables',
      stretchedLower: 'serrés',
      ofWord: 'sur',
      legendTitle: 'Score de correspondance',
      legendTitleTip: 'Score de 0 à 100 ancré sur des références canadiennes réelles (criminalité, trajet, taxes, écoles, parcs) pondéré selon vos priorités. Les secteurs se situent généralement entre 40 et 75.',
      legendVeto: 'Exclu par vos critères',
      matchingWord: 'admissibles',
      vetoedWord: 'exclus',
      officialAreasWord: 'secteurs officiels',
      areasWord: 'secteurs',
      zoomToronto: 'Zoom Toronto',
      ovTransit: 'Transport rapide',
      ovRisk: 'Aéroport et vallées',
      ovSchools: 'Écoles primaires',
      ovHighSchools: 'Écoles secondaires',
      compareTitle: 'Comparaison côte à côte',
      compareSubtitle: 'Données ouvertes accompagnées des indices d’adéquation ancrés. L’échelle géographique (quartier, arrondissement, district, communauté, municipalité) est indiquée explicitement.',
      compareEmpty: 'Sélectionnez 2 ou 3 secteurs pour les comparer côte à côte.',
      compareLoading: 'Chargement des données de comparaison…',
      compareLoadErr: 'Impossible de charger l’une des régions métropolitaines sélectionnées.',
      methodTitle: 'Sources ouvertes et méthodologie',
      methodSubtitle: '1 463 secteurs officiels dans 10 régions métropolitaines canadiennes (RGT, Vancouver, Montréal, Calgary, Ottawa, Halifax, Edmonton, Hamilton, Québec et Winnipeg) issus de données publiques ouvertes.',
      methodSec1: '1. Flux de données publiques officielles',
      methodSec2: '2. Granularité infra-municipale et transparence d’échelle',
      methodSec3: '3. Garde-fous méthodologiques',
      methodSec4: '4. Code source ouvert et projet complémentaire',
      tableCategory: 'Catégorie',
      tableOfficialSource: 'Source officielle',
      tablePeriod: 'Période',
      emptyHeadline: '1 463 secteurs officiels dans 10 métropoles canadiennes, fondés sur des données ouvertes.',
      emptyCopy: 'Comparez quartiers, arrondissements, districts, communautés et municipalités dans la RGT, Vancouver, Montréal, Calgary, Ottawa, Halifax, Edmonton, Hamilton, Québec et Winnipeg.',
      statusComfortable: 'Confortable',
      statusStretched: 'Serré',
      statusOverBudget: 'Hors budget',
      statusInsufficient: 'Données insuff.',
      layerFit: 'Couche : Correspondance',
      layerMonthlyCost: 'Couche : Coût mensuel',
      layerLeftover: 'Couche : Reste à vivre',
      layerPrice: 'Couche : Prix d’achat',
      layerCommute: 'Couche : Trajet',
      layerEvidence: 'Couche : Fiabilité logement',
      layerGuardrails: 'Couche : Critères respectés',
      ignore: 'Ignorer',
      off: 'Inactif',
      active: 'Actif',
      monthlyCostTitle: 'Coût mensuel du ménage',
      breakdownTitle: 'Ventilation sur 7 dimensions',
      contextTitle: 'Contexte non pondéré et indicateurs',
      noMatchCopy: 'Aucun secteur ne correspond à votre recherche ou vos filtres. Essayez d’assouplir un critère ou de réinitialiser la région.',
      toPrefix: 'Vers ',
      noTransit: 'Sans transp.',
      dataNA: 'Données N/D',
      tax2026: 'Taxe 2026',
      csi2025: 'IGC 2025',
      vetoedTag: 'Exclu',
      inCompare: 'Comparé',
      addCompare: '+ Comparer',
      addedToCompare: '✓ Ajouté',
      compareThisArea: '+ Comparer ce secteur',
      setAsWorkplace: 'Lieu de travail',
      zoomMapHere: 'Zoomer ici',
      anchoredFitRange: 'Indice ancré (0–100)',
      percentileLabel: 'Centile',
      vetoBannerTitle: 'Exclu par vos critères éliminatoires actifs :',
      kpiTax: 'Taxe foncière 2026',
      kpiIncome: 'Revenu médian 2021',
      kpiCrime: 'Criminalité 2025 (IGC)',
      kpiAqhi: 'Qualité de l’air ECCC',
      kpiLocalHs: 'Écoles secondaires',
      liveFeed: 'Flux direct',
      residentialRate: 'taux résidentiel',
      rentHere: 'Location ici',
      ownHere: 'Achat ici',
      grossShare: 'Part du brut',
      affordDisclaimer: 'Estimation de planification fondée sur les tranches fiscales fédérales/provinciales 2026, la capitalisation semi-annuelle canadienne, les loyers SCHL oct. 2026 et les références de transport. Ne constitue ni un conseil fiscal ni une préapprobation hypothécaire.',
      ignoredTag: 'Ignoré',
      localNearbyHsTitle: 'Écoles secondaires locales et proches',
      airportProxyTitle: 'Proximité aéroport (rayon)',
      airportProxyDisclaimer: 'Indicateur de dépistage par rayon — ne correspond pas aux trajectoires NAV CANADA ni aux courbes NEF officielles.',
      ecccWinterTitle: 'Normales hivernales ECCC',
      acuteHospitalTitle: 'Accès aux hôpitaux',
      metricHeader: 'Indicateur de données ouvertes',
      removeBtn: 'Retirer',
      crossMetroTitle: 'Comparaison inter-métros',
      cmpFitScore: 'Indice d’adéquation ancré',
      cmpMonthlyCost: 'Coût mensuel est. (logement + trajet)',
      cmpScalePop: 'Échelle géographique et pop.',
      cmpTaxRate: 'Taux foncier 2026',
      cmpIncomeStress: 'Revenu médian 2021 et effort',
      cmpValuePi: 'Valeur estimée / évaluée et ratio P/R',
      cmpTenureConf: 'Mode d’occupation, condo et fiabilité',
      cmpStructural: 'Maison / immeuble (type structural)',
      cmpCommuteCross: 'Trajet matinal (ancrage métro)',
      cmpCrime: 'Indice de gravité criminelle 2025 (IGC)',
      cmpElemExam: 'Examen école primaire',
      cmpHsExam: 'Examen école secondaire',
      cmpParks: 'Parcs publics et réserves',
      cmpAmenities: 'Commodités accessibles à pied (StatCan PMD)',
      cmpWinterHosp: 'Moy. janvier et hôpital',
      schoolsNA: 'Écoles N/D',
      hsInside: 'Éc. sec. dans le secteur',
      kmToHs: 'km éc. sec.',
      inArea: 'Dans le secteur',
      studentsLabel: 'élèves',
      directoryOnlyNote: 'Répertoire officiel (sans CSV d’examens ouvert)',
      noTransitRoute: 'Aucun trajet TC',
      pendingGisNeutral: 'SIG en attente (neutre)',
      suppressedNA: 'Supprimé / N/D',
      unavailable: 'Indisponible',
      rentShort: 'Loc.',
      ownShort: 'Achat',
      leftShort: 'restant',
      ownerWord: 'prop.',
      renterWord: 'loc.',
      driveWord: 'Auto',
      groceryWord: 'Épicerie',
      pharmacyWord: 'Pharmacie',
      hospitalWord: 'Hôpital',
      officeDays: 'Jours bureau/sem.',
      secondWorkplace: '2e lieu de travail',
      sameWorkplace: 'Même lieu de travail',
      compareBasisLabel: 'Base de comparaison :',
      basisDowntown: 'Centre-ville équiv.',
      basisRemote: 'Télétravail (0 $)',
      basisCustom: 'Personnalisée',
      explainTitle: 'Facteurs du score et sensibilité',
      topStrengths: 'Points forts',
      topTradeoffs: 'Compromis principaux',
      rateStressLabel: 'Test taux +1,0 %',
      rentVsBuyLabel: 'Écart achat vs location',
      priceToRentLabel: 'Prix / loyer annuel',
      buyingCostsMore: 'L’achat coûte plus',
      buyingSaves: 'L’achat économise',
      driveRangeWord: 'fourchette',
      commuter2Label: 'Navetteur 2',
      payPerRide: 'à la carte',
      twoWorkplaces: '2 lieux de travail',
      remoteOfficeDays: 'Télétravail (0 jour bureau)',
      metroPickerLabel: 'Changer de métropole',
      shareBtnShort: 'Partager',
      sourcesBtnShort: 'Méthode',
      filtersBtn: 'Filtres',
      tabExplore: 'Explorer',
      tabPrefs: 'Préférences',
      quickStartLabel: 'Commencer :',
      qsRent: 'Location · 2 ch.',
      qsUnderCap: 'Moins de 4 500 $/mois',
      qsFamily: 'Famille et écoles',
      qsTransit: 'Transport rapide',
      dismissQuickStart: 'Masquer',
      overlaysBtn: 'Couches',
      expandMap: 'Agrandir la carte',
      splitView: 'Afficher la fiche',
      resetView: 'Recentrer',
      dtabOverview: 'Aperçu',
      dtabScores: 'Scores (7)',
      dtabLocal: 'Écoles et local',
      adjustBudgetCta: 'Ajuster mon budget →',
      kpiMonthlyCost: 'Coût mensuel est.',
      kpiSchools: 'Écoles',
      mobList: 'Liste',
      mobMap: 'Carte',
      mobDetails: 'Fiche',
      passesTag: 'Admissible',
      tipCsi: 'Indice de gravité criminelle (Statistique Canada; moy. Canada = 75,0, plus bas = plus sûr)',
      tipOsfi: 'Test de résistance hypothécaire BSIF B-20 (ratio ABD ≤ 39 %)',
      tipEqao: 'Office de la qualité et de la responsabilité en éducation (Ontario)',
      tipPmd: 'Base de données sur les mesures de proximité de Statistique Canada',
      tipAqhi: 'Cote air santé en direct d’Environnement et Changement climatique Canada'
    }
  };

  Object.assign(STRINGS.en, {
    "guideOpen": "How it works",
    "guideMethod": "About the data",
    "guideEyebrow": "CanLive guide",
    "guideClose": "Close guide",
    "welcomeEyebrow": "Canadian neighbourhood explorer",
    "welcomeTitle": "Find your place in Canada.",
    "welcomeDescription": "See what it costs to live there, how long it takes to get to work and how well the neighbourhood fits your life.",
    "welcomeCoverage": "1,463 areas · 10 metros · Free access · Open data · No account needed",
    "welcomeMove": "I want to move",
    "welcomeMatch": "Find my match",
    "welcomeAfford": "What can I afford?",
    "welcomeBudget": "My budget",
    "welcomeExplore": "I’m exploring",
    "welcomeMap": "Explore the map",
    "welcomeQuestion": "Try a question",
    "welcomeDismiss": "Dismiss introduction",
    "guideStep1": "Set your priorities",
    "guideStep1Copy": "Choose a metro. Use Filters for housing, workplace and travel mode. Set income and office days in Budget, then adjust weights and must-haves in Preferences.",
    "guideStep2": "Explore the list and map",
    "guideStep2Copy": "Select an area for costs, travel times, score components and local indicators. Change the map colour layer to explore a different measure. Must-haves exclude areas. Affordability warnings flag estimates that may stretch your budget.",
    "guideStep3": "Compare and share",
    "guideStep3Copy": "Add two or three areas to Compare. Switch metros to compare across cities. A shared link can include your financial inputs. Check the sources and methods behind the estimates.",
    "guideEvidence": "Estimates draw on Statistics Canada, CMHC, local government, school and transit data. Zone rents and price benchmarks describe broader areas. Commute estimates can vary.",
    "guideExamples": "Try a question",
    "guideExamplesCopy": "These examples change relevant settings and may clear conflicting filters. Your shortlist and other household settings stay in place.",
    "exampleRent": "What fits a two-bedroom budget of $2,500?",
    "exampleRentCopy": "Metro-wide rentals · housing plus travel",
    "exampleBuy": "Can I buy on $150,000?",
    "exampleBuyCopy": "Condo scenario · gross income in Budget",
    "exampleCommute": "What is within 30 minutes by transit?",
    "exampleCommuteCopy": "Current metro · first workplace · 30-minute limit",
    "exampleSchools": "Which places suit schools and parks?",
    "exampleSchoolsCopy": "Current metro · prioritize schools and green space",
    "exampleCompare": "How do Toronto and Ottawa compare?",
    "exampleCompareCopy": "High Park–Swansea and Glebe–Dow’s Lake · two-bedroom rentals",
    "exampleHybrid": "What if I work from home three days?",
    "exampleHybridCopy": "Two office days · recalculate in Budget",
    "exampleSpread": "How do renting and buying compare here?",
    "exampleSpreadCopy": "Selected or first eligible area · monthly cost spread",
    "guidePrivacy": "Remember this device",
    "guidePrivacyCopy": "Optionally save your setup and shortlist in this browser on this device. The saved setup includes financial values. Search text is never saved.",
    "guideRemember": "Remember my setup and shortlist",
    "guideForget": "Forget saved setup",
    "noMatchTitle": "No matching areas",
    "relaxFiltersBtn": "Reset filters",
    "headerTagline": "Compare monthly cost, commute, safety & schools across 1,463 Canadian neighbourhoods · Free open data",
    "quickMatchBtn": "Quick match",
    "pillHousing": "Housing",
    "pillBudget": "Budget",
    "pillCommute": "Commute",
    "pillFilters": "Filters",
    "activeFiltersLabel": "Active:",
    "clearAllFilters": "Clear all",
    "showMatchesPrefix": "Show ",
    "matchingAreasSuffix": " matching areas",
    "doneBtn": "Done",
    "matcherEyebrow": "1,463 areas · 10 Canadian metros · Free open data",
    "matcherTitle": "Find where in Canada fits your life.",
    "matcherStep1": "1. City & housing",
    "matcherStep2": "2. Monthly budget",
    "matcherStep3": "3. Top priorities (pick up to 3)",
    "matcherAnyBudget": "Any",
    "matcherSkip": "Skip to map →",
    "matcherShowBtn": "Show matching areas →",
    "prioCommute": "Short commute",
    "prioSafety": "Very safe",
    "prioSchools": "Top schools",
    "prioParks": "Parks & green",
    "prioWalk": "Walkable",
    "prioValue": "Lower cost",
    "safetyVerySafe": "Very safe",
    "safetySafe": "Safe",
    "safetyModerate": "Moderate",
    "safetyElevated": "Elevated",
    "safetyLabel": "Safety",
    "dtabSummary": "Summary",
    "dtabFullData": "Full Data & Schools",
    "closeDetails": "Close details",
    "maxCommuteAny": "Any",
    "maxCommuteLabel": "Max commute time",
    "ofTotalMatching": "matching",
    "regionLabel": "Region / Area",
    "moreFiltersBtn": "More filters",
    "advancedBtn": "Advanced",
    "customWeightsChip": "Custom priorities",
    "equityPaydownLabel": "Equity built (mo 1)",
    "netUnrecoverableLabel": "Excl. equity paydown",
    "rentBasisLabel": "Rent Type",
    "basisVacant": "New lease",
    "basisOccupied": "Existing",
    "basisCondo": "Condo",
    "cmhcAvgCaveat": "CMHC Oct 2026 vacant asking rent for purpose-built apartments (new leases; investor-owned condo leases may price higher).",
    "cmhcOccupiedCaveat": "CMHC average across occupied apartments (existing tenants; new-lease asking rents are typically higher).",
    "cmhcCondoCaveat": "CMHC condo apartment rental stock average (all occupied and newly leased units in sub-area/CMA).",
    "mismatchWarn": "Different home types: compares CMHC apartment rent against a house/all-home benchmark.",
    "sameTypeCaveat": "Apartment/condo comparison based on CMHC rental survey.",
    "equityCaveat": "Cash outlay includes equity paydown (~principal repaid); excludes down-payment opportunity cost and closing costs.",
    "cashOutlaySub": "Monthly cash outlay"
});
  Object.assign(STRINGS.fr, {
    "guideOpen": "Comment ça marche",
    "guideMethod": "À propos des données",
    "guideEyebrow": "Guide CanLive",
    "guideClose": "Fermer le guide",
    "welcomeEyebrow": "Explorateur de quartiers canadiens",
    "welcomeTitle": "Trouvez votre place au Canada.",
    "welcomeDescription": "Découvrez le coût du logement, la durée du trajet au travail et les quartiers qui correspondent à votre mode de vie.",
    "welcomeCoverage": "1 463 secteurs · 10 métropoles · Accès gratuit · Données ouvertes · Sans compte",
    "welcomeMove": "Je veux déménager",
    "welcomeMatch": "Trouver mon secteur",
    "welcomeAfford": "Quel est mon budget?",
    "welcomeBudget": "Mon budget",
    "welcomeExplore": "J’explore",
    "welcomeMap": "Explorer la carte",
    "welcomeQuestion": "Essayer une question",
    "welcomeDismiss": "Fermer l’introduction",
    "guideStep1": "Définissez vos priorités",
    "guideStep1Copy": "Choisissez une métropole. Dans les filtres, définissez le logement, le lieu de travail et le mode de transport. Indiquez le revenu et les jours au bureau dans Budget, puis ajustez les poids et les critères obligatoires dans Préférences.",
    "guideStep2": "Explorez la liste et la carte",
    "guideStep2Copy": "Sélectionnez un secteur pour voir les coûts, les trajets, les composantes du score et les indicateurs locaux. Changez la couche de couleur pour voir une autre mesure. Les critères obligatoires excluent des secteurs. Les avertissements signalent les coûts qui pourraient dépasser votre budget.",
    "guideStep3": "Comparez et partagez",
    "guideStep3Copy": "Ajoutez deux ou trois secteurs à la comparaison. Changez de métropole pour comparer des villes. Un lien partagé peut inclure vos données financières. Consultez les sources et la méthode des estimations.",
    "guideEvidence": "Les estimations proviennent de Statistique Canada, de la SCHL et de données municipales, scolaires et de transport. Les loyers par zone et les prix de référence couvrent des territoires plus larges. Les temps de trajet peuvent varier.",
    "guideExamples": "Essayez une question",
    "guideExamplesCopy": "Ces exemples modifient les réglages pertinents et peuvent retirer les filtres incompatibles. Votre sélection et les autres paramètres du ménage sont conservés.",
    "exampleRent": "Que peut-on trouver avec 2 500 $ pour deux chambres?",
    "exampleRentCopy": "Locations métropolitaines · logement et trajet",
    "exampleBuy": "Puis-je acheter avec un revenu de 150 000 $?",
    "exampleBuyCopy": "Scénario de condo · revenu brut dans Budget",
    "exampleCommute": "Où peut-on aller en 30 minutes en transport collectif?",
    "exampleCommuteCopy": "Métropole actuelle · premier lieu de travail · limite de 30 minutes",
    "exampleSchools": "Quels secteurs conviennent aux écoles et aux parcs?",
    "exampleSchoolsCopy": "Métropole actuelle · priorité aux écoles et aux espaces verts",
    "exampleCompare": "Comment Toronto et Ottawa se comparent-elles?",
    "exampleCompareCopy": "High Park–Swansea et Glebe–Dow’s Lake · locations de deux chambres",
    "exampleHybrid": "Et si je travaille de la maison trois jours?",
    "exampleHybridCopy": "Deux jours au bureau · recalcul dans Budget",
    "exampleSpread": "Comment comparer la location et l’achat ici?",
    "exampleSpreadCopy": "Secteur sélectionné ou premier admissible · écart mensuel",
    "guidePrivacy": "Mémoriser sur cet appareil",
    "guidePrivacyCopy": "Vous pouvez enregistrer vos réglages et votre sélection dans ce navigateur sur cet appareil. Les réglages enregistrés comprennent des valeurs financières. Le texte des recherches n’est jamais enregistré.",
    "guideRemember": "Mémoriser mes réglages et ma sélection",
    "guideForget": "Oublier les réglages enregistrés",
    "noMatchTitle": "Aucun secteur correspondant",
    "relaxFiltersBtn": "Réinitialiser les filtres",
    "headerTagline": "Comparez coûts mensuels, trajets, sécurité et écoles dans 1 463 secteurs canadiens · Données ouvertes",
    "quickMatchBtn": "Assistant",
    "pillHousing": "Logement",
    "pillBudget": "Budget",
    "pillCommute": "Trajet",
    "pillFilters": "Filtres",
    "activeFiltersLabel": "Actifs :",
    "clearAllFilters": "Tout effacer",
    "showMatchesPrefix": "Voir ",
    "matchingAreasSuffix": " secteurs",
    "doneBtn": "Terminer",
    "matcherEyebrow": "1 463 secteurs · 10 métropoles · Données ouvertes",
    "matcherTitle": "Trouvez où au Canada vous sentir chez vous.",
    "matcherStep1": "1. Ville et logement",
    "matcherStep2": "2. Budget mensuel",
    "matcherStep3": "3. Priorités principales (jusqu’à 3)",
    "matcherAnyBudget": "Aucun",
    "matcherSkip": "Passer à la carte →",
    "matcherShowBtn": "Voir les secteurs →",
    "prioCommute": "Trajet court",
    "prioSafety": "Sécurité",
    "prioSchools": "Bonnes écoles",
    "prioParks": "Parcs et verdure",
    "prioWalk": "Accès à pied",
    "prioValue": "Meilleure valeur",
    "safetyVerySafe": "Très sûr",
    "safetySafe": "Sûr",
    "safetyModerate": "Modéré",
    "safetyElevated": "Élevé",
    "safetyLabel": "Sécurité",
    "dtabSummary": "Résumé",
    "dtabFullData": "Données et écoles",
    "closeDetails": "Fermer la fiche",
    "maxCommuteAny": "Aucune",
    "maxCommuteLabel": "Trajet maximal",
    "ofTotalMatching": "admissibles",
    "regionLabel": "Région / secteur",
    "moreFiltersBtn": "Plus de filtres",
    "advancedBtn": "Avancé",
    "customWeightsChip": "Priorités personnalisées",
    "equityPaydownLabel": "Capital remboursé (1er mois)",
    "netUnrecoverableLabel": "Hors remboursement capital",
    "rentBasisLabel": "Type de loyer",
    "basisVacant": "Nouveau bail",
    "basisOccupied": "Existant",
    "basisCondo": "Condo",
    "cmhcAvgCaveat": "Loyer demandé SCHL oct. 2026 pour logements vacants (nouveaux baux; les condos locatifs peuvent être plus élevés).",
    "cmhcOccupiedCaveat": "Moyenne SCHL des logements occupés (locataires existants; les loyers demandés sont généralement plus élevés).",
    "cmhcCondoCaveat": "Moyenne SCHL du parc de condos locatifs (tous logements occupés et nouveaux baux, secteur/RMR).",
    "mismatchWarn": "Types différents : compare le loyer SCHL d’un appartement à une maison ou référence globale.",
    "sameTypeCaveat": "Comparaison appartement/condo selon l’enquête locative SCHL.",
    "equityCaveat": "Le déboursé inclut le capital remboursé; exclut le coût d’opportunité de la mise de fonds et les frais de clôture.",
    "cashOutlaySub": "Déboursé mensuel"
});

  const DIM_LABELS_FR = {
    housing: 'Logement, taxes et effort',
    transit: 'Transport rapide et trajet',
    safety: 'Sécurité (IGC 2025)',
    schools: 'Écoles (primaire et secondaire)',
    green: 'Parcs publics et espaces verts',
    winterClimate: 'Climat hivernal et marche',
    civic: 'Hôpitaux et accès civique'
  };

  const DIM_RES_FR = {
    'CT + CMHC 2026': 'SR + SCHL 2026',
    'GTFS + OSM Road': 'GTFS + Route OSM',
    'Police / StatCan': 'Police / StatCan',
    'ON · BC · AB': 'ON · CB · AB',
    'Park GIS + PMD': 'SIG parcs + PMD',
    'ECCC + PMD': 'ECCC + PMD',
    'Civic + PMD': 'Civique + PMD'
  };

  const PERSONA_NAMES_FR = {
    balanced: 'Équilibré',
    commuter: 'Navetteur train/métro',
    family: 'Famille en croissance',
    value: 'Valeur taxes et logement',
    quietgreen: 'Parcs, sécurité et calme'
  };

  const PERSONA_TAGLINES_FR = {
    balanced: 'Poids égal sur les 7 dimensions de données ouvertes, sans critère éliminatoire.',
    commuter: 'Accès rapide au centre-ville en transport collectif, confort hivernal et commodités à pied.',
    family: 'Bonnes écoles publiques, faible IGC 2025, logements unifamiliaux/rangée, parcs et hôpitaux.',
    value: 'Effort financier réduit, taux foncier 2026 plus bas et bon rapport trajet/logement.',
    quietgreen: 'Parcs et ravins protégés, faible criminalité, air pur et hors zones de proximité aéroport.'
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

  const MAP_LAYER_LEGENDS_FR = {
    fit: {
      title: 'Score de correspondance',
      labels: ['<45', '55', '66+']
    },
    monthly_cost: {
      title: 'Coût mensuel est.',
      labels: ['6 k$+', '4,5 k$', '≤2,2 k$'],
      note: 'Gris = données insuffisantes'
    },
    leftover: {
      title: 'Reste à vivre mensuel',
      labels: ['<0 $', '800 $', '3,5 k$+'],
      note: 'Gris = données insuffisantes'
    },
    price: {
      title: 'Prix de référence',
      labels: ['1,3 M$+', '750 k$', '≤400 k$'],
      note: 'S’adapte au mode Logement'
    },
    commute: {
      title: 'Trajet matinal',
      labels: ['75m+', '45m', '≤25m'],
      note: 'Gris = aucun trajet TC'
    },
    evidence: {
      title: 'Fiabilité logement',
      labels: ['Faible', 'Moyenne', 'Élevée'],
      note: 'Élevée = prix local + zone SCHL'
    },
    guardrails: {
      title: 'Critères respectés',
      labels: ['Exclu', '', 'Admissible'],
      note: 'Tous les critères actifs'
    }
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

  function localizeDimensionResolution(d, lang = 'en') {
    const raw = d && d.resolution ? d.resolution : '';
    if (normLang(lang) === 'fr' && DIM_RES_FR[raw]) return DIM_RES_FR[raw];
    return raw;
  }

  function localizePersonaName(p, lang = 'en') {
    if (normLang(lang) === 'fr' && p && PERSONA_NAMES_FR[p.id]) return PERSONA_NAMES_FR[p.id];
    return p ? p.name : '';
  }

  function localizePersonaTagline(p, lang = 'en') {
    if (normLang(lang) === 'fr' && p && PERSONA_TAGLINES_FR[p.id]) return PERSONA_TAGLINES_FR[p.id];
    return p ? p.tagline : '';
  }

  function localizeDealBreakerLabel(db, lang = 'en') {
    if (normLang(lang) === 'fr' && db && DB_LABELS_FR[db.id]) return DB_LABELS_FR[db.id];
    return db ? db.label : '';
  }

  function localizeMapLegend(layerId, fallbackSpec, lang = 'en') {
    if (normLang(lang) !== 'fr' || !MAP_LAYER_LEGENDS_FR[layerId]) return fallbackSpec;
    const fr = MAP_LAYER_LEGENDS_FR[layerId];
    return {
      ...fallbackSpec,
      title: fr.title || fallbackSpec.title,
      labels: fr.labels || fallbackSpec.labels,
      note: fr.note !== undefined ? fr.note : fallbackSpec.note
    };
  }

  function localizeScoreBand(score, lang = 'en') {
    if (normLang(lang) === 'fr') {
      if (score >= 66) return 'Excellent choix';
      if (score >= 59) return 'Très bon choix';
      if (score >= 52) return 'Solide / équilibré';
      if (score >= 45) return 'Compromis mitigés';
      return 'Sous la référence';
    }
    if (score >= 66) return 'Standout fit';
    if (score >= 59) return 'Strong fit';
    if (score >= 52) return 'Solid / balanced';
    if (score >= 45) return 'Mixed trade-offs';
    return 'Below benchmark';
  }

  const SCOPE_LABELS = {
    en: {
      neighbourhood_assessment_2026: '2026 Municipal Roll',
      neighbourhood_census_2021: '2021 Census',
      census_tract_2021: '2021 Census Tract',
      municipality_census_2021: '2021 Municipal Census',
      cma_census_2021: '2021 Metro Census',
      neighbourhood: 'Neighbourhood',
      census_tract: 'Census Tract',
      municipality: 'Citywide',
      muni: 'Citywide',
      cma: 'Metro-wide',
      metro: 'Metro-wide',
      regional: 'Regional'
    },
    fr: {
      neighbourhood_assessment_2026: 'Rôle municipal 2026',
      neighbourhood_census_2021: 'Recensement 2021',
      census_tract_2021: 'Secteur de recensement 2021',
      municipality_census_2021: 'Recensement municipal 2021',
      cma_census_2021: 'Recensement métro 2021',
      neighbourhood: 'Quartier',
      census_tract: 'Secteur de recensement',
      municipality: 'Ville',
      muni: 'Ville',
      cma: 'Métropole',
      metro: 'Métropole',
      regional: 'Régional'
    }
  };

  function localizeScope(scope, lang = 'en') {
    if (!scope) return '';
    const l = normLang(lang);
    const key = String(scope).trim().toLowerCase();
    if (SCOPE_LABELS[l] && SCOPE_LABELS[l][key]) return SCOPE_LABELS[l][key];
    return String(scope).replace(/_/g, ' ');
  }

  function localizeConfidence(conf, lang = 'en') {
    if (normLang(lang) === 'fr') {
      if (conf === 'high') return 'élevée';
      if (conf === 'medium') return 'moyenne';
      if (conf === 'low') return 'faible';
    }
    return conf || '';
  }

  function localizeCommuteLabel(commuteCost, lang = 'en') {
    if (!commuteCost) return '';
    if (normLang(lang) !== 'fr') return commuteCost.label || '';
    const bd = commuteCost.breakdown || {};
    if (commuteCost.mode === 'remote') {
      return bd.officeDays === 0 && /office days/i.test(commuteCost.label || '')
        ? 'Télétravail (0 jour bureau)'
        : 'Télétravail (0 navetteur)';
    }
    if (bd.usesTwoWorkplaces) {
      return `2 lieux de travail (${bd.officeDays || 5} j/sem.)`;
    }
    if (commuteCost.mode === 'transit' && commuteCost.available === false) return 'Aucun trajet TC (heure de pointe)';
    const daySuffix = bd.officeDays && bd.officeDays < 5
      ? (bd.payPerRide ? ` · ${bd.officeDays} j/sem. à la carte` : ` · ${bd.officeDays} j/sem.`)
      : '';
    if (commuteCost.mode === 'drive') {
      return (bd.commuters === 2 || /2 commuters/i.test(commuteCost.label || '')
        ? 'Auto (2 navetteurs)'
        : 'Auto (1 voiture)') + daySuffix;
    }
    if (commuteCost.mode === 'transit') {
      const p = bd.singlePass != null ? bd.singlePass : null;
      const isGo = bd.fareSource === 'gtfs_go_presto';
      if (p != null) {
        const prefix = isGo ? 'GO PRESTO' : 'Abonnement TC';
        return (bd.commuters === 2 ? `${prefix} (${p} $ × 2)` : `${prefix} (${p} $)`) + daySuffix;
      }
      return (isGo ? 'GO PRESTO' : 'Abonnement TC') + daySuffix;
    }
    return commuteCost.label || '';
  }

  function localizeUnavailableReason(af, lang = 'en') {
    if (!af) return '';
    if (normLang(lang) !== 'fr') return af.unavailableReason || 'Insufficient verified data to estimate full monthly cost.';
    const raw = af.unavailableReason || '';
    if (!raw) return 'Données vérifiées insuffisantes pour estimer le coût mensuel complet.';
    return raw
      .replace(/CMHC (Studio|1BR|2BR|3BR\+|requested) rent unavailable\/suppressed for this zone/g, (_m, u) => {
        const uFr = { Studio: 'studio', '1BR': '1 ch.', '2BR': '2 ch.', '3BR+': '3 ch.+', requested: 'demandé' }[u] || u;
        return `Loyer SCHL ${uFr} indisponible ou supprimé pour cette zone`;
      })
      .replace(/Purchase price benchmark unavailable for this area/g, 'Prix d’achat de référence indisponible pour ce secteur')
      .replace(/No AM-peak GTFS transit route to selected workplace \(switch to Driving or Fastest to estimate car costs\)/g, 'Aucun trajet GTFS en heure de pointe vers ce lieu de travail (passez à Auto ou Plus rapide)');
  }

  function localizeVetoReason(reason, lang = 'en') {
    const raw = String(reason || '');
    if (normLang(lang) !== 'fr') return raw;
    let m;
    if ((m = raw.match(/^2026 tax rate ([\d.]+%) exceeds ([\d.]+%)$/))) {
      return `Taux foncier 2026 (${m[1]}) supérieur à ${m[2]}`;
    }
    if ((m = raw.match(/^No AM-peak GTFS route to (.+) \(exceeds (\d+) min cap\)$/))) {
      return `Aucun trajet GTFS en heure de pointe vers ${m[1]} (dépasse ${m[2]} min)`;
    }
    if ((m = raw.match(/^(\d+) min to (.+) exceeds (\d+) min cap$/))) {
      return `${m[1]} min vers ${m[2]} dépasse la limite de ${m[3]} min`;
    }
    if ((m = raw.match(/^2025 CSI ([\d.]+) exceeds ([\d.]+) ceiling$/))) {
      return `IGC 2025 (${m[1]}) supérieur au plafond de ${m[2]}`;
    }
    if ((m = raw.match(/^(.+) ([\d.]+%|N\/A) below ([\d.]+%)$/))) {
      if (m[1].includes('Ground-oriented')) return `Part unifam./jumelé/rangée (${m[2]}) sous ${m[3]}`;
      if (m[1].includes('Public parkland')) return `Part parcs publics (${m[2]}) sous ${m[3]}`;
      return `${m[1]} (${m[2]}) sous ${m[3]}`;
    }
    if ((m = raw.match(/^Nearest hospital ([\d.]+) km exceeds ([\d.]+) km$/))) {
      return `Hôpital le plus proche (${m[1]} km) au-delà de ${m[2]} km`;
    }
    if (raw === 'No rapid transit station inside area') {
      return 'Aucune station de transport rapide dans le secteur';
    }
    if ((m = raw.match(/^Airport proximity zone: (.+)$/))) {
      return `Zone de proximité aéroport : ${m[1]}`;
    }
    if (raw === 'No local French-language school') {
      return 'Aucune école francophone locale';
    }
    if ((m = raw.match(/^Est\. monthly cost \$([\d,]+)\/mo exceeds \$([\d,]+)\/mo budget$/))) {
      return `Coût mensuel est. (${m[1]} $/mois) dépasse le budget de ${m[2]} $/mois`;
    }
    if ((m = raw.match(/^Cannot verify \$([\d,]+)\/mo cap \((.+)\)$/))) {
      return `Impossible de vérifier le plafond de ${m[1]} $/mois (${m[2]})`;
    }
    return raw;
  }

  function localizeSafetyLabel(csi, lang = 'en') {
    const val = Number(csi);
    if (!Number.isFinite(val)) return normLang(lang) === 'fr' ? 'N/D' : 'N/A';
    if (val <= 45) return t('safetyVerySafe', lang);
    if (val <= 65) return t('safetySafe', lang);
    if (val <= 90) return t('safetyModerate', lang);
    return t('safetyElevated', lang);
  }

  global.CanliveI18n = {
    VALID_LANGS,
    STRINGS,
    normLang,
    t,
    localizeDimensionLabel,
    localizeDimensionResolution,
    localizePersonaName,
    localizePersonaTagline,
    localizeDealBreakerLabel,
    localizeMapLegend,
    localizeScoreBand,
    localizeSafetyLabel,
    localizeScope,
    localizeConfidence,
    localizeCommuteLabel,
    localizeUnavailableReason,
    localizeVetoReason
  };
})(window);
