import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { formatWeight, weightComparison } from './dividendWeightModel.js';

const data = JSON.parse(readFileSync(new URL('../data/dividendWeightEvidence.json', import.meta.url)));
const row = data.rows.find(x => x.code === 'H30269' && x.kind === 'bank');

test('same-day sample count does not stand in for a missing post-rebalance weight', () => {
  assert.deepEqual(weightComparison(row, data.effectiveOn), { before: 54.522, after: null, removedWeight: 7.994, change: null });
  assert.equal(formatWeight(null), '待核对');
  assert.equal(row.afterCount, 25);
});
test('rejects an earlier observation or an uncited post weight, accepts a sourced zero', () => {
  const read = (patch) => weightComparison({...row,...patch}, data.effectiveOn);
  assert.equal(read({after: 0, afterOn: '2026-12-13', sourceAfter: 'official'}).after, null);
  assert.equal(read({after: 0, afterOn: '2026-12-14'}).after, null);
  assert.equal(read({after: 0, afterOn: '2026-12-14', sourceAfter: 'official'}).change, -54.522);
});
test('official CSI and CNI evidence has matching counts, percentages and sources', () => {
  assert.equal(data.rows.length, 7);
  for (const x of data.rows) {
    assert.equal(x.beforeCount + x.addedCount - x.removedCount, x.afterCount);
    assert.ok(x.removedWeight <= x.before);
    assert.ok(/^https:\/\//.test(x.sourceBefore) && /^https:\/\//.test(x.sourceMembers));
  }
  assert.equal(data.rows.find(x => x.code === '932596').removedWeight, 41.26);
  assert.equal(data.rows.find(x => x.code === '000015' && x.kind === 'coal').removedWeight, 5.094);
});
