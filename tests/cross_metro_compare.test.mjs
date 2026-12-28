import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import test from 'node:test';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');

function loadModules() {
  const sandbox = { window: {}, Math, Number, Object, Array, Set, Map, Infinity };
  vm.createContext(sandbox);
  for (const rel of ['public/affordability.js', 'public/scoring.js', 'public/renderers.js']) {
    vm.runInContext(fs.readFileSync(path.join(ROOT, rel), 'utf8'), sandbox, { filename: rel });
  }
  return {
    A: sandbox.window.CanliveAffordability,
    S: sandbox.window.CanliveScoring,
    R: sandbox.window.CanliveRenderers
  };
}

const { A, S, R } = loadModules();

test('v2.0 cross-metro compare renders metro pills, notice banner, provincial net take-home, and disables cross-province school winner highlights', () => {
  const weights = { housing: 3, transit: 3, safety: 3, schools: 3, green: 3, winterClimate: 3, civic: 3 };
  const specs = [
    { id: 'gta', label: 'GTA', province: 'ON', areaId: 'to-087', path: 'data/gta-real.json' },
    { id: 'calgary', label: 'Calgary', province: 'AB', areaId: 'yyc-beltline', path: 'data/metros/calgary-real.json' },
    { id: 'montreal', label: 'Montréal', province: 'QC', areaId: 'mtl-le-plateau-mont-royal', path: 'data/metros/montreal-real.json' }
  ];

  const items = specs.map((sp) => {
    const data = JSON.parse(fs.readFileSync(path.join(ROOT, sp.path), 'utf8'));
    const routing = JSON.parse(fs.readFileSync(path.join(ROOT, `data/routing/${sp.id}-routing.json`), 'utf8'));
    const scored = S.scoreAll(data.neighbourhoods, weights, {}, {
      metroId: sp.id,
      housingMode: 'all',
      rentBedrooms: '2br',
      commuteMode: 'transit',
      routingMatrix: routing,
      commuteAnchor: routing.anchors[0],
      budget: A.DEFAULT_BUDGET
    });
    const found = scored.find((n) => n.id === sp.areaId);
    assert.ok(found, `Missing ${sp.id}:${sp.areaId}`);
    return {
      ...found,
      _metroId: sp.id,
      _metroLabel: sp.label,
      _province: sp.province,
      _compareKey: `${sp.id}:${sp.areaId}`,
      _schoolMetrics: (data.meta && data.meta.schoolMetrics) || { province: sp.province }
    };
  });

  const html = R.renderCompareTableHtml(items, { metroId: 'gta', rentBedrooms: '2br' });

  assert.ok(html.includes('Cross-Metro Comparison:'), 'missing cross-metro notice banner');
  assert.ok(html.includes('GTA · ON'), 'missing GTA pill');
  assert.ok(html.includes('Calgary · AB'), 'missing Calgary pill');
  assert.ok(html.includes('Montréal · QC'), 'missing Montréal pill');

  // Canonical remove keys
  assert.ok(html.includes('data-remove-compare="gta:to-087"'));
  assert.ok(html.includes('data-remove-compare="calgary:yyc-beltline"'));
  assert.ok(html.includes('data-remove-compare="montreal:mtl-le-plateau-mont-royal"'));

  // Distinct provincial net take-home figures rendered inside monthly cost row
  const onNet = A.estimateMonthlyNetIncome(120000, 'ON', 1).toLocaleString();
  const abNet = A.estimateMonthlyNetIncome(120000, 'AB', 1).toLocaleString();
  const qcNet = A.estimateMonthlyNetIncome(120000, 'QC', 1).toLocaleString();
  assert.ok(html.includes(`$${onNet}/mo (ON)`));
  assert.ok(html.includes(`$${abNet}/mo (AB)`));
  assert.ok(html.includes(`$${qcNet}/mo (QC)`));

  // Cross-province school exam rows must NOT highlight a winner
  const elemRow = html.match(/<th>Elementary School Exam<\/th>[\s\S]*?<\/tr>/);
  const hsRow = html.match(/<th>High School Exam<\/th>[\s\S]*?<\/tr>/);
  assert.ok(elemRow && !elemRow[0].includes('compare-win'), 'Elementary School Exam must not highlight cross-province winner');
  assert.ok(hsRow && !hsRow[0].includes('compare-win'), 'High School Exam must not highlight cross-province winner');

  // Comparable numeric rows (monthly cost) should still render normally with winner highlighting when spread >= $150
  const costRow = html.match(/<th>Est\. Monthly Cost \(Housing \+ Commute\)<\/th>[\s\S]*?<\/tr>/);
  assert.ok(costRow && costRow[0].includes('compare-win'), 'Monthly Cost row should highlight lowest-cost area');
});
