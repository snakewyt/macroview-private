import test from 'node:test';
import assert from 'node:assert/strict';
import {collectDailyChanges} from './dailyChangeSignals.js';

const current = '2026-12-10';
const prior = '2026-12-09';
const base = '2026-12-08';
const now = new Date('2026-12-11T00:10:00+08:00');
const etf = (currentShares, dates = [base, prior, current]) => ({
  etf_sessions: [current,base,prior,current],
  etf_shares: [{code:'x',label:'样本ETF',date:current}],
  etf_share_history: {x: dates.map((date, i) => ({date,shares:[25,24, currentShares][i] * 1e8}))},
});
const vixRows = [{date:current,value:25},{date:prior,value:24}];
const macro = {
  id: 'test', title: '测试宏观指标', date: current, time: '21:30', actual: '实际值 0.3%', status:'released',
  surprise: {status:'above', actual: 0.3, expectation:0.2, unit:'%', metric:'环比', as_of:'2026-12-10T20:00:00+08:00'},
};

test('ETF sign reversal needs documented sessions, both non-zero changes, and current data', () => {
  const [card] = collectDailyChanges({confirmations:etf(26),now});
  assert.match(card.title,/由减转增/);
  assert.match(card.detail,/-1.00 亿份 → \+2.00 亿份/);
  assert.match(card.basis,/2026-12-10 vs 2026-12-09/);
  for (const data of [etf(23),etf(24),etf(26,[base,current]),etf(60)]) {
    assert.deepEqual(collectDailyChanges({confirmations:data,now}),[]);
  }
  assert.deepEqual(collectDailyChanges({confirmations:etf(26),now:new Date('2026-12-12T00:10:00+08:00')}),[]);
});

test('risk only flags a same-source threshold transition with a dated baseline', () => {
  assert.match(collectDailyChanges({vixRows,vixSource:'CBOE',now})[0].title,/VIX 升越 25/);
  assert.deepEqual(collectDailyChanges({vixRows:vixRows.slice(0,1),vixSource:'CBOE',now}), []);
  assert.deepEqual(collectDailyChanges({vixRows,now}), []);
  assert.deepEqual(collectDailyChanges({vixRows:[{date:current,value:24.5},vixRows[1]],vixSource:'CBOE',now}), []);
});

test('macro ignores unreleased, inline, ambiguous or post-release forecasts', () => {
  assert.match(collectDailyChanges({recentEvents:[macro],now})[0].title,/高于预期/);
  for (const surprise of [undefined, {...macro.surprise, status:'inline'}, {...macro.surprise, as_of:current}, {...macro.surprise, as_of:'2026-12-10T21:50:00+08:00'}]) {
    assert.deepEqual(collectDailyChanges({recentEvents:[{...macro,surprise}],now}), []);
  }
  assert.deepEqual(collectDailyChanges({recentEvents:[macro],now:new Date('2026-12-10T21:00:00+08:00')}),[]);
});
