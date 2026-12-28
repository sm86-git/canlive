import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

function loadModule(relPath, exportName) {
  const code = fs.readFileSync(path.join(ROOT, relPath), 'utf8');
  const sandbox = { window: {}, URLSearchParams, Math, Number, Object, Array, Set, JSON, RegExp, Infinity };
  vm.createContext(sandbox);
  vm.runInContext(code, sandbox, { filename: relPath });
  return sandbox.window[exportName];
}

const U = loadModule('public/url-state.js', 'CanliveUrlState');
const S = loadModule('public/scoring.js', 'CanliveScoring');
const config = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'config.json'), 'utf8'));
const gtaData = JSON.parse(fs.readFileSync(path.join(ROOT, 'data', 'gta-real.json'), 'utf8'));

function gtaContext() {
  return {
    metroId: 'gta',
    personas: config.personas,
    dimensions: config.dimensions,
    dealBreakers: config.dealBreakers,
    regions: gtaData.meta.regions || ['Toronto', 'Peel', 'York', 'Halton', 'Durham'],
    commuteAnchors: S.COMMUTE_ANCHORS,
    neighbourhoods: gtaData.neighbourhoods
  };
}

const clonePlain = (v) => JSON.parse(JSON.stringify(v));

test('cleared deal-breakers round-trip cleanly without restoring commuter persona vetoes', () => {
  const ctx = gtaContext();
  const commuter = config.personas.find((p) => p.id === 'commuter');

  // Case A: User selected commuter, cleared vetoes, and activePersona stayed 'commuter'
  const urlA = U.serializeUrlState(
    {
      metroId: 'gta',
      activePersona: 'commuter',
      weights: { ...commuter.weights },
      vetoes: {},
      region: 'ALL',
      housingMode: 'all',
      commuteAnchorId: 'union',
      customAnchor: null,
      selectedId: null,
      compareIds: []
    },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(urlA.includes('v=%7B%7D'), `expected explicit empty v={} in share URL, got: ${urlA}`);

  const parsedA = U.parseUrlState(new URL(urlA).search, ctx);
  assert.deepEqual(clonePlain(parsedA.vetoes), {});
  const rankedA = S.scoreAll(gtaData.neighbourhoods, parsedA.weights, parsedA.vetoes);
  assert.equal(rankedA.filter((n) => n.isVetoed).length, 0, 'cleared commuter vetoes must veto 0 GTA areas');

  // Case B: User cleared vetoes via UI button (activePersona -> 'custom')
  const urlB = U.serializeUrlState(
    {
      metroId: 'gta',
      activePersona: 'custom',
      weights: { ...commuter.weights },
      vetoes: {},
      region: 'ALL',
      housingMode: 'all',
      commuteAnchorId: 'union',
      customAnchor: null,
      selectedId: null,
      compareIds: []
    },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  const parsedB = U.parseUrlState(new URL(urlB).search, ctx);
  assert.deepEqual(clonePlain(parsedB.vetoes), {});
  assert.equal(S.scoreAll(gtaData.neighbourhoods, parsedB.weights, parsedB.vetoes).filter((n) => n.isVetoed).length, 0);
});

test('parseUrlState strictly rejects malformed, hostile, and out-of-range parameters', () => {
  const ctx = gtaContext();

  const badInputs = [
    '?v=not-json',
    '?v=[1,2,3]',
    '?v="hello"',
    '?v={"__proto__":{"polluted":true}}',
    '?v={"bogus":10,"maxTaxRate":"abc","minParkPct":99,"requireStationInside":1}',
    '?v={"maxTaxRate":0.1,"maxCsi2025":500}',
    '?w=1,2,99,3,3,3,3',
    '?w=1,2,abc,3,3,3,3',
    '?w=1,2,3',
    '?r=Atlantis&h=villa&n=does-not-exist&c=bad1,bad2'
  ];

  for (const qs of badInputs) {
    const parsed = U.parseUrlState(qs, ctx);
    assert.deepEqual(clonePlain(parsed.vetoes), {}, `expected empty sanitized vetoes for ${qs}`);
    assert.equal(({}).polluted, undefined, 'prototype must never be polluted');
    assert.equal(parsed.region, 'ALL');
    assert.equal(parsed.housingMode, 'all');
    assert.equal(parsed.selectedId, null);
    assert.deepEqual(clonePlain(parsed.compareIds), []);
  }
});

test('parseUrlState deduplicates compareIds, caps at 3, and supports valid custom area anchor and bedroom size', () => {
  const ctx = gtaContext();
  const ids = gtaData.neighbourhoods.slice(0, 4).map((n) => n.id);
  const qs = `?r=Toronto&h=rent&b=1br&a=area:${encodeURIComponent(ids[0])}&n=${encodeURIComponent(ids[1])}&c=${encodeURIComponent([ids[0], ids[0], ids[1], ids[2], ids[3]].join(','))}`;
  const parsed = U.parseUrlState(qs, ctx);

  assert.equal(parsed.region, 'Toronto');
  assert.equal(parsed.housingMode, 'rent');
  assert.equal(parsed.rentBedrooms, '1br');
  assert.equal(parsed.commuteAnchorId, 'custom');
  assert.equal(parsed.customAnchor.id, `area:${ids[0]}`);
  assert.equal(parsed.selectedId, ids[1]);
  assert.deepEqual(clonePlain(parsed.compareIds), [ids[0], ids[1], ids[2]]);

  const badBeds = U.parseUrlState('?b=penthouse', ctx);
  assert.equal(badBeds.rentBedrooms, '2br');

  const ser = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: parsed.weights, vetoes: {}, rentBedrooms: '3br', commuteMode: 'best', compareIds: [] },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(ser.includes('b=3br'), `expected b=3br in ${ser}`);
  assert.ok(ser.includes('cm=best'), `expected cm=best in ${ser}`);

  assert.equal(U.parseUrlState('?cm=drive', ctx).commuteMode, 'drive');
  assert.equal(U.parseUrlState('?cm=helicopter', ctx).commuteMode, 'transit');
});

test('v1.5 budget URL parameters round-trip cleanly, omit defaults, and reject invalid values', () => {
  const ctx = gtaContext();
  const baseWeights = config.personas[0].weights;

  // Defaults are omitted from serialized URL
  const defUrl = U.serializeUrlState(
    {
      metroId: 'gta',
      activePersona: 'balanced',
      weights: baseWeights,
      vetoes: {},
      budget: { grossIncome: 120000, downPayment: 100000, interestRate: 4.5, commuters: 1, enforceCap: false, maxMonthlyCost: null }
    },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  for (const k of ['inc=', 'dp=', 'ir=', 'nc=', 'mb=']) {
    assert.ok(!defUrl.includes(k), `default URL should omit ${k}: ${defUrl}`);
  }

  // Non-defaults round-trip cleanly (including decoupled earners=2, commuters=0 remote)
  const customBudget = { grossIncome: 185000, downPayment: 220000, interestRate: 5.2, earners: 2, commuters: 0, officeDays: 5, enforceCap: true, maxMonthlyCost: 5400 };
  const customUrl = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, budget: customBudget },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(customUrl.includes('ne=2') && customUrl.includes('nc=0'), `expected ne=2&nc=0 in ${customUrl}`);
  const parsed = U.parseUrlState(new URL(customUrl).search, ctx);
  assert.deepEqual(clonePlain(parsed.budget), customBudget);

  // Out-of-range / hostile values rejected
  const bad = U.parseUrlState('?inc=5000&dp=-10&ir=25.0&ne=5&nc=9&mb=99999', ctx);
  assert.deepEqual(clonePlain(bad.budget), {
    grossIncome: 120000,
    downPayment: 100000,
    interestRate: 4.5,
    earners: 1,
    commuters: 1,
    officeDays: 5,
    enforceCap: false,
    maxMonthlyCost: null
  });
});

test('v2.0 cross-metro compare URL tokens round-trip, deduplicate, cap at 3, and reject unsafe tokens', () => {
  const ctx = gtaContext();
  const parsed = U.parseUrlState(
    '?c=to-087,gta:to-087,atlantis:foo,calgary:../bad,calgary:yyc-beltline,vancouver:van-kitsilano,ottawa:ott-1',
    ctx
  );
  assert.deepEqual(clonePlain(parsed.compareIds), ['to-087', 'calgary:yyc-beltline', 'vancouver:van-kitsilano']);

  const ser = U.serializeUrlState(
    {
      metroId: 'gta',
      activePersona: 'balanced',
      weights: config.personas[0].weights,
      vetoes: {},
      compareIds: ['gta:to-087', 'calgary:yyc-beltline', 'vancouver:van-kitsilano']
    },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(ser.includes('c=to-087%2Ccalgary%3Ayyc-beltline%2Cvancouver%3Avan-kitsilano'), `unexpected cross-metro c=: ${ser}`);
});

test('v2.0 bilingual lang parameter and new metro cross-metro tokens round-trip cleanly', () => {
  const ctx = gtaContext();
  const baseWeights = config.personas[0].weights;

  const enUrl = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, lang: 'en' },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(!enUrl.includes('lang='), `default en lang should be omitted: ${enUrl}`);

  const frUrl = U.serializeUrlState(
    { metroId: 'quebec', activePersona: 'balanced', weights: baseWeights, vetoes: {}, lang: 'fr' },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(frUrl.includes('lang=fr'), `expected lang=fr in ${frUrl}`);
  assert.equal(U.parseUrlState(new URL(frUrl).search, ctx).lang, 'fr');
  assert.equal(U.parseUrlState('?lang=de', ctx).lang, 'en');

  const multi = U.parseUrlState(
    '?c=edmonton:yeg-oliver,hamilton:yhm-durand,quebec:yqb-saint-roch,winnipeg:ywg-osborne-village',
    ctx
  );
  assert.deepEqual(clonePlain(multi.compareIds), ['edmonton:yeg-oliver', 'hamilton:yhm-durand', 'quebec:yqb-saint-roch']);
});

test('v2.2 mapLayer l= parameter round-trips cleanly, omits default fit, and rejects invalid values', () => {
  const ctx = gtaContext();
  const baseWeights = config.personas[0].weights;

  const defUrl = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, mapLayer: 'fit' },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(!defUrl.includes('l='), `default fit mapLayer should be omitted: ${defUrl}`);

  const pUrl = U.serializeUrlState(
    { metroId: 'calgary', activePersona: 'balanced', weights: baseWeights, vetoes: {}, mapLayer: 'price' },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(pUrl.includes('l=price'), `expected l=price in ${pUrl}`);
  assert.equal(U.parseUrlState(new URL(pUrl).search, ctx).mapLayer, 'price');
  assert.equal(U.parseUrlState('?l=evidence', ctx).mapLayer, 'evidence');
  assert.equal(U.parseUrlState('?l=bogus', ctx).mapLayer, 'fit');
});

test('v2.3 od=, a2=, and cb= parameters round-trip cleanly, omit defaults, and reject invalid values', () => {
  const ctx = gtaContext();
  const baseWeights = config.personas[0].weights;

  const defUrl = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, commuteAnchorId: 'union', commuteAnchor2Id: null, compareBasis: 'downtown', budget: { officeDays: 5 } },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(!defUrl.includes('od=') && !defUrl.includes('a2=') && !defUrl.includes('cb='), `defaults should be omitted: ${defUrl}`);

  const ser = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, commuteAnchorId: 'union', commuteAnchor2Id: 'pearson', compareBasis: 'remote', budget: { officeDays: 3, commuters: 2 } },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(ser.includes('od=3') && ser.includes('a2=pearson') && ser.includes('cb=remote'), `expected od/a2/cb in ${ser}`);

  const parsed = U.parseUrlState(new URL(ser).search, ctx);
  assert.equal(parsed.budget.officeDays, 3);
  assert.equal(parsed.commuteAnchor2Id, 'pearson');
  assert.equal(parsed.compareBasis, 'remote');

  const bad = U.parseUrlState('?od=9&a2=nonexistent&cb=mars&rb=bogus', ctx);
  assert.equal(bad.budget.officeDays, 5);
  assert.equal(bad.commuteAnchor2Id, null);
  assert.equal(bad.compareBasis, 'downtown');
  assert.equal(bad.rentBasis, 'vacant');

  const occUrl = U.serializeUrlState(
    { metroId: 'gta', activePersona: 'balanced', weights: baseWeights, vetoes: {}, rentBasis: 'occupied' },
    { origin: 'https://sm86-git.github.io', pathname: '/canlive/', personas: config.personas, dimensions: config.dimensions }
  );
  assert.ok(occUrl.includes('rb=occupied'), `expected rb=occupied in ${occUrl}`);
  assert.equal(U.parseUrlState(new URL(occUrl).search, ctx).rentBasis, 'occupied');
  assert.equal(U.parseUrlState('?rb=condo', ctx).rentBasis, 'condo');
});
