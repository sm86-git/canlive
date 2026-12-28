import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const sandbox = { window: {} };
vm.createContext(sandbox);
for (const file of ['i18n.js', 'scoring.js', 'renderers.js']) {
  vm.runInContext(fs.readFileSync(new URL('../public/' + file, import.meta.url), 'utf8'), sandbox);
}
const { CanliveScoring: scoring, CanliveRenderers: render } = sandbox.window;
const config = JSON.parse(fs.readFileSync(new URL('../data/config.json', import.meta.url)));
const gta = JSON.parse(fs.readFileSync(new URL('../data/gta-real.json', import.meta.url)));
const weights = config.personas[0].weights;
const area = scoring.scoreAll(gta.neighbourhoods.slice(0, 3), weights, {}, {
  metroId: 'gta', housingMode: 'all', rentBedrooms: '2br',
  commuteMode: 'transit', commuteAnchor: gta.meta.commuteAnchors[0]
})[0];
const ctx = {
  metroId: 'gta', metroLabel: 'GTA', totalAreas: 3, eligibleRank: 2, eligibleCount: 3,
  housingMode: 'all', rentBedrooms: '2br', activeCommuteAnchor: gta.meta.commuteAnchors[0],
  schoolMetrics: gta.meta.schoolMetrics, dimensions: config.dimensions, weights
};

test('overview exposes eligible rank, score, score action and evidence action in both languages', () => {
  const en = render.renderDossierHtml(area, { ...ctx, lang: 'en' });
  const fr = render.renderDossierHtml(area, { ...ctx, lang: 'fr' });
  assert.match(en, /Rank 2 of 3 eligible/);
  assert.match(fr, /Rang 2 sur 3 admissibles/);
  assert.match(en, new RegExp(area.fitScore + '/100'));
  assert.match(en, /id="guide-score"/);
  assert.match(fr, /Voir le détail du score/);
  assert.match(en, /data-guide-action="method"/);
  assert.match(en, /id="guide-spread"/);
  assert.match(en, /Sources and limits/);
});

test('excluded areas have no eligible rank and missing spread is explained', () => {
  const html = render.renderDossierHtml({
    ...area, isVetoed: true, vetoReasons: [],
    affordability: null,
    housing: { ...area.housing, rentZone: '<unsafe>', rentZones: null, rentPeriod: 'Oct 2024' }
  }, { ...ctx, eligibleRank: null, lang: 'en' });
  assert.match(html, /Excluded from ranking/);
  assert.doesNotMatch(html, /Rank 2 of 3 eligible/);
  assert.match(html, /Insufficient evidence to compare monthly renting and buying costs/);
  assert.match(html, /&lt;unsafe&gt; · Oct 2024/);
});
