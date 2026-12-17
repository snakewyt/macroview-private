import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { changesFromPolicy, bpsLabel, clipPolicy, rateLabel, startForPeriod } from './fedPolicyModel.js';

const history = JSON.parse(readFileSync(new URL('../data/fedPolicyHistory.json', import.meta.url), 'utf8'));
const changes = changesFromPolicy(history.policy);

test('official change examples: crisis regime transition, hike, cut', () => {
  assert.deepEqual(changes.find(x => x.date === '2008-12-16').moves, [-100, -75]);
  assert.deepEqual(changes.find(x => x.date === '2022-06-16').moves, [75, 75]);
  assert.deepEqual(changes.find(x => x.date === '2024-09-19').moves, [-50, -50]);
  assert.equal(bpsLabel([-100, -75]), '−100 至 −75 bp');
  assert.equal(rateLabel(400, 425), '4.00%–4.25%');
});

test('snapshot is sorted, starts at documented dates, and never joins policy to actual', () => {
  assert.equal(history.policy[0][0], '1982-09-27');
  assert.equal(history.effective_monthly[0][0], '1954-07-01');
  assert.ok(history.policy.every(([day, lo, hi], i, arr) => lo <= hi && (!i || arr[i - 1][0] < day)));
  assert.ok(history.policy_through >= history.policy.at(-1)[0]);
});

test('visible range carries the previous target in without fabricating a change', () => {
  const sample = [['2022-01-01', 0, 25], ['2022-03-17', 25, 50], ['2022-05-05', 75, 100]];
  assert.deepEqual(clipPolicy(sample, '2022-04-01', '2022-06-01'),
    [['2022-04-01', 25, 50], ['2022-05-05', 75, 100], ['2022-06-01', 75, 100]]);
  assert.deepEqual(clipPolicy(sample, '2022-05-10', '2022-06-01'),
    [['2022-05-10', 75, 100], ['2022-06-01', 75, 100]]);
  assert.equal(startForPeriod('2024-02-29', 3), '2021-02-28');
});

import { fedPolicyEvents, eventMarkers } from '../data/fedPolicyEvents.js';

test('event markers use the rate on the event date and link only to real policy changes', () => {
  const visible = eventMarkers(fedPolicyEvents, history.policy, '2016-12-16', '2026-12-16');
  assert.deepEqual(visible.map(x => x.id), ['covid', 'inflation-2022', 'svb']);
  const covid = visible[0];
  assert.equal(covid.date, '2020-03-11');
  assert.equal(covid.rate, 1);
  assert.deepEqual(covid.changes, ['2020-03-04', '2020-03-16']);
  for (const event of fedPolicyEvents) {
    assert.ok(event.sources.every(([, url]) => url.startsWith('https://')));
    assert.ok(event.changes.every(day => changes.some(row => row.date === day)));
  }
  assert.equal(eventMarkers(fedPolicyEvents, history.policy, '2023-12-16', '2026-12-16').length, 0);
});
