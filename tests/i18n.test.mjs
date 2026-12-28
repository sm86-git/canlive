import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';

const ROOT = path.resolve(import.meta.dirname, '..');

function loadAppGlobals() {
  const ctx = { window: {}, console, Math, Number, String, Array, Object, Set, Map, RegExp, JSON };
  ctx.global = ctx.window;
  vm.createContext(ctx);
  for (const rel of [
    'public/i18n.js',
    'public/affordability.js',
    'public/scoring.js',
    'public/renderers.js'
  ]) {
    const code = fs.readFileSync(path.join(ROOT, rel), 'utf8');
    vm.runInContext(code, ctx, { filename: rel });
  }
  return ctx.window;
}

const W = loadAppGlobals();
const I = W.CanliveI18n;
const S = W.CanliveScoring;
const R = W.CanliveRenderers;
const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/config.json'), 'utf8'));
const gta = JSON.parse(fs.readFileSync(path.join(ROOT, 'data/gta-real.json'), 'utf8'));

test('EN/FR string tables maintain 100% key parity with non-empty values', () => {
  const enKeys = Object.keys(I.STRINGS.en).sort();
  const frKeys = Object.keys(I.STRINGS.fr).sort();
  assert.deepEqual(frKeys, enKeys);
  for (const k of enKeys) {
    assert.ok(typeof I.STRINGS.en[k] === 'string' && I.STRINGS.en[k].length > 0, `Empty EN string: ${k}`);
    assert.ok(typeof I.STRINGS.fr[k] === 'string' && I.STRINGS.fr[k].length > 0, `Empty FR string: ${k}`);
  }
});

test('all config personas, dimensions, deal-breakers, and map layers have FR translations', () => {
  for (const p of config.personas) {
    assert.notEqual(I.localizePersonaName(p, 'fr'), p.name, `Missing FR name for persona ${p.id}`);
    assert.notEqual(I.localizePersonaTagline(p, 'fr'), p.tagline, `Missing FR tagline for persona ${p.id}`);
  }
  for (const d of config.dimensions) {
    assert.notEqual(I.localizeDimensionLabel(d, 'fr'), d.label, `Missing FR label for dim ${d.id}`);
  }
  for (const db of config.dealBreakers) {
    assert.notEqual(I.localizeDealBreakerLabel(db, 'fr'), db.label, `Missing FR label for veto ${db.id}`);
  }
  for (const layerId of S.VALID_MAP_LAYERS) {
    const base = S.MAP_LAYER_LEGENDS[layerId];
    const fr = I.localizeMapLegend(layerId, base, 'fr');
    assert.notEqual(fr.title, base.title, `Missing FR title for map layer ${layerId}`);
    assert.ok(Array.isArray(fr.labels) && fr.labels.length === base.labels.length);
  }
});

test('renderers output native French labels with zero undefined/NaN', () => {
  const weights = config.personas[0].weights;
  const scored = S.scoreAll(gta.neighbourhoods.slice(0, 8), weights, {}, {
    metroId: 'gta',
    housingMode: 'all',
    rentBedrooms: '2br',
    commuteMode: 'transit',
    commuteAnchor: gta.meta.commuteAnchors[0]
  });
  const ctx = {
    metroId: 'gta',
    lang: 'fr',
    metroLabel: 'GTA',
    totalAreas: scored.length,
    housingMode: 'all',
    rentBedrooms: '2br',
    activeCommuteAnchor: gta.meta.commuteAnchors[0],
    schoolMetrics: gta.meta.schoolMetrics,
    dimensions: config.dimensions,
    weights,
    compareIds: [],
    selectedId: scored[0].id
  };

  const listHtml = R.renderListHtml(scored, ctx);
  assert.match(listHtml, /Très sûr|Sûr|Modéré|Élevé/);
  assert.match(listHtml, /\+ Comparer/);
  assert.doesNotMatch(listHtml, /\bundefined\b|\bNaN\b/);

  const dossierHtml = R.renderDossierHtml(scored[0], ctx);
  assert.match(dossierHtml, /Coût mensuel du ménage/);
  assert.match(dossierHtml, /Facteurs du score et sensibilité/);
  assert.match(dossierHtml, /Ventilation sur 7 dimensions/);
  assert.match(dossierHtml, /Lieu de travail/);
  assert.match(dossierHtml, /Contexte non pondéré/);
  assert.match(dossierHtml, /Résumé/);
  assert.match(dossierHtml, /Données et écoles/);
  assert.doesNotMatch(dossierHtml, /neighbourhood_census_2021|census_tract_2021|neighbourhood_assessment_2026/);
  assert.doesNotMatch(dossierHtml, /\bundefined\b|\bNaN\b/);

  const cmpHtml = R.renderCompareTableHtml(scored.slice(0, 2), ctx);
  assert.match(cmpHtml, /Indicateur de données ouvertes/);
  assert.match(cmpHtml, /Retirer/);
  assert.match(cmpHtml, /Taux foncier 2026/);
  assert.doesNotMatch(cmpHtml, /neighbourhood_census_2021|census_tract_2021|neighbourhood_assessment_2026/);
  assert.doesNotMatch(cmpHtml, /\bundefined\b|\bNaN\b/);
});

test('localizeSafetyLabel maps CSI values to plain EN/FR labels', () => {
  assert.equal(I.localizeSafetyLabel(38, 'en'), 'Very safe');
  assert.equal(I.localizeSafetyLabel(38, 'fr'), 'Très sûr');
  assert.equal(I.localizeSafetyLabel(55, 'en'), 'Safe');
  assert.equal(I.localizeSafetyLabel(75, 'en'), 'Moderate');
  assert.equal(I.localizeSafetyLabel(110, 'fr'), 'Élevé');
});

test('localizeScope maps internal scope tokens to plain EN/FR labels', () => {
  assert.equal(I.localizeScope('neighbourhood_census_2021', 'en'), '2021 Census');
  assert.equal(I.localizeScope('neighbourhood_census_2021', 'fr'), 'Recensement 2021');
  assert.equal(I.localizeScope('neighbourhood_assessment_2026', 'en'), '2026 Municipal Roll');
  assert.equal(I.localizeScope('neighbourhood_assessment_2026', 'fr'), 'Rôle municipal 2026');
  assert.equal(I.localizeScope('census_tract_2021', 'en'), '2021 Census Tract');
  assert.equal(I.localizeScope('census_tract_2021', 'fr'), 'Secteur de recensement 2021');
});

test('status, commute, and veto helper localizers return French phrases', () => {
  assert.equal(I.localizeScoreBand(70, 'fr'), 'Excellent choix');
  assert.equal(I.localizeScoreBand(40, 'fr'), 'Sous la référence');
  assert.equal(I.localizeConfidence('high', 'fr'), 'élevée');
  assert.equal(I.localizeCommuteLabel({ mode: 'remote', label: 'Remote (0 commuters)' }, 'fr'), 'Télétravail (0 navetteur)');
  assert.equal(I.localizeCommuteLabel({ mode: 'transit', available: true, breakdown: { singlePass: 156, commuters: 2 }, label: 'Transit pass ($156 × 2)' }, 'fr'), 'Abonnement TC (156 $ × 2)');
  assert.equal(I.localizeCommuteLabel({ mode: 'drive', breakdown: { commuters: 1 }, label: 'Driving (1 car)' }, 'fr'), 'Auto (1 voiture)');
  assert.match(I.localizeVetoReason('2026 tax rate 1.250% exceeds 1.15%', 'fr'), /Taux foncier 2026/);
  assert.match(I.localizeVetoReason('No rapid transit station inside area', 'fr'), /Aucune station de transport rapide/);
  assert.match(I.localizeVetoReason('No AM-peak GTFS route to Ottawa (exceeds 40 min cap)', 'fr'), /Aucun trajet GTFS en heure de pointe vers Ottawa/);
});
