import assert from 'node:assert/strict';
import fs from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

const read = (file) => fs.readFileSync(new URL('../' + file, import.meta.url), 'utf8');
const world = { window: {}, URLSearchParams };
vm.createContext(world);
for (const file of ['guide', 'affordability', 'scoring', 'url-state']) {
  vm.runInContext(read('public/' + file + '.js'), world);
}
const { CanliveGuide: guide, CanliveScoring: scoring, CanliveAffordability: affordability } = world.window;
const config = JSON.parse(read('data/config.json'));
const setup = () => ({
  ...config, weights: { ...config.personas[0].weights }, vetoes: { maxCsi2025: 1 },
  selectedId: 'to-087', compareIds: ['gta:to-087'], search: 'previous',
  budget: { ...affordability.DEFAULT_BUDGET, enforceCap: true, maxMonthlyCost: 1111 }
});

test('competition rank counts only higher scoring eligible areas', () => {
  const items = [80, 79, 79, 70, 66].map((fitScore, i) => ({ fitScore, isVetoed: i === 0 }));
  assert.deepEqual(items.map((n) => guide.rank(items, n).eligibleRank), [null, 1, 1, 3, 4]);
  assert.equal(guide.rank(items, items[2]).eligibleCount, 4);
});

test('metro-wide examples clear stale filters and preserve the shortlist in all ten metros', () => {
  for (const { id } of config.metros) {
    const data = JSON.parse(read('data/' + (id === 'gta' ? '' : 'metros/') + id + '-real.json'));
    const routingMatrix = JSON.parse(read('data/routing/' + id + '-routing.json'));
    const anchor = data.meta.commuteAnchors[0];
    for (const kind of ['rent', 'commute', 'schools']) {
      const state = setup();
      assert.equal(guide.applyExample(kind, state, anchor), 'list');
      assert.deepEqual(state.compareIds, ['gta:to-087']);
      assert.equal(state.search, '');
      assert.equal(state.selectedId, null);
      const areas = scoring.scoreAll(data.neighbourhoods, state.weights, state.vetoes, {
        ...state, metroId: id, routingMatrix, commuteAnchor: anchor
      }).filter((n) => !n.isVetoed);
      if (kind === 'schools') {
        assert.equal(areas.length, data.neighbourhoods.length);
        assert.equal(state.weights.green, 5);
        assert.equal(state.weights.schools, 5);
      } else if (kind === 'commute') {
        assert.equal(state.commuteAnchorId, anchor.id);
        assert.ok(areas.every((n) => n.commute.mins != null && n.commute.mins <= 30));
      } else {
        assert.equal(state.rentBedrooms, '2br');
        assert.ok(areas.every((n) => n.affordability.activeIsRent &&
          n.affordability.totalMonthly != null && n.affordability.totalMonthly <= 2500));
      }
      if (id === 'gta') assert.ok(areas.length > 0);
    }
  }
});

test('income, hybrid, and commute examples manage caps and commuters safely', () => {
  const buyState = setup();
  buyState.budget.enforceCap = true;
  buyState.budget.maxMonthlyCost = 2500;
  assert.equal(guide.applyExample('buy', buyState), 'budget');
  assert.equal(buyState.budget.grossIncome, 150000);
  assert.equal(buyState.housingMode, 'condo');
  assert.equal(buyState.budget.enforceCap, false);
  assert.equal(buyState.budget.maxMonthlyCost, null);
  assert.equal(buyState.selectedId, 'to-087');
  assert.equal(buyState.search, 'previous');

  const hybState = setup();
  hybState.budget.commuters = 0;
  assert.equal(guide.applyExample('hybrid', hybState), 'budget');
  assert.equal(hybState.budget.commuters, 1);
  assert.equal(hybState.budget.officeDays, 2);
  assert.equal(hybState.budget.maxMonthlyCost, 1111);
  assert.equal(hybState.selectedId, 'to-087');
  assert.equal(hybState.search, 'previous');

  const commState = setup();
  commState.budget.commuters = 0;
  assert.equal(guide.applyExample('commute', commState, { id: 'union' }), 'list');
  assert.equal(commState.budget.commuters, 1);
  assert.equal(commState.vetoes.maxUnionMins, 30);
});

test('browser settings are optional, independently forgettable and robust to corrupt storage', () => {
  const values = new Map();
  const prefs = guide.storage({ localStorage: {
    getItem: (k) => values.get(k), setItem: (k, v) => values.set(k, v), removeItem: (k) => values.delete(k)
  } });
  assert.equal(prefs.saved(), '');
  prefs.dismiss();
  prefs.save('not a query');
  assert.equal(prefs.saved(), '');
  const query = '?m=ottawa&w=3,3,3,3,3,3,3&inc=150000';
  prefs.save(query);
  assert.equal(prefs.saved(), query);
  prefs.forget();
  assert.equal(prefs.saved(), '');
  assert.ok(prefs.dismissed());
  const denied = guide.storage({ get localStorage() { throw Error('blocked'); } });
  assert.equal(denied.save(query), false);
  assert.equal(denied.saved(), '');
  assert.equal(denied.dismissed(), false);
});
