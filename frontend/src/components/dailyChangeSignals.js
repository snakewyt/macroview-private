const DAY_MS = 86_400_000;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
function day(value) {
  return typeof value === 'string' && DATE.test(value)
    ? Date.parse(value + 'T00:00:00Z') : NaN;
}
function validDate(value) { return Number.isFinite(day(value)); }
function age(date, today) { return (day(today) - day(date)) / DAY_MS; }
function fresh(date, today, maxDays = 1) {
  const elapsed = age(date, today);
  return elapsed >= 0 && elapsed <= maxDays;
}
function finite(number) { return typeof number === 'number' && Number.isFinite(number); }
function signed(value, digits = 2) { return (value > 0 ? '+' : '') + value.toFixed(digits); }

export function beijingDay(now = new Date()) {
  const parts = Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(now).map(part => [part.type, part.value]));
  return [parts.year, parts.month, parts.day].join('-');
}

function etfChanges(data, today) {
  if (!Array.isArray(data?.etf_sessions) || !Array.isArray(data?.etf_shares)) return [];
  const sessions = [...new Set(data.etf_sessions.filter(validDate))].sort();
  return data.etf_shares.flatMap(({ code, label, date }) => {
    const index = sessions.lastIndexOf(date);
    const series = data.etf_share_history?.[code];
    if (!code || !label || index < 2 || !fresh(date, today) || !Array.isArray(series)) return [];
    const [baseDate, priorDate] = sessions.slice(index - 2, index);
    const needed = new Set([date, priorDate, baseDate]);
    const quotes = new Map();
    for (const p of series) {
      if (!needed.has(p?.date) || !finite(p.shares) || p.shares <= 0) continue;
      if (quotes.has(p.date) && quotes.get(p.date) !== p.shares) return [];
      quotes.set(p.date, p.shares);
    }
    if (quotes.size < 3) return [];
    const base = quotes.get(baseDate);
    const previous = quotes.get(priorDate);
    const current = quotes.get(date);
    const prevDelta = previous - base;
    const currDelta = current - previous;
    if (prevDelta === 0 || currDelta === 0 || Math.sign(prevDelta) === Math.sign(currDelta)) return [];
    // A step change can be a split or conversion; don't turn it into a flow headline.
    if (Math.abs(prevDelta / base) >= 0.20 || Math.abs(currDelta / previous) >= 0.20) return [];
    const up = currDelta > 0;
    return [{
      id: 'etf-' + code, date, priority: 1, magnitude: Math.abs(currDelta / previous),
      category: 'ETF 份额', title: label + (up ? '由减转增' : '由增转减'),
      detail: '单日份额 ' + signed(prevDelta / 1e8) + ' 亿份 → ' + signed(currDelta / 1e8) + ' 亿份',
      basis: date + ' vs ' + priorDate + '（两日各比前一交易日）',
      href: '#sec-liquidity',
    }];
  }).sort((a, b) => b.date.localeCompare(a.date) || b.magnitude - a.magnitude).slice(0, 3);
}

function vixChange(points, source, today) {
  if (!Array.isArray(points) || !source) return [];
  const dated = new Map();
  for (const p of points) {
    if (!validDate(p?.date) || !finite(p.value) || p.value < 0 || p.date > today) continue;
    if (dated.has(p.date) && dated.get(p.date) !== p.value) return [];
    dated.set(p.date, p.value);
  }
  const pair = [...dated].sort(([a],[b]) => a.localeCompare(b)).slice(-2);
  if (pair.length < 2) return [];
  const [[priorDate, previous], [date, current]] = pair;
  // US close can be dated two calendar days behind local time before the next close.
  if (!fresh(date, today, 2) || age(priorDate, date) > 4) return [];
  const state = n => n >= 25 ? 2 : n < 15 ? 0 : 1;
  if (state(previous) === state(current)) return [];
  const limits = [];
  if ((previous < 15) !== (current < 15)) limits.push(15);
  if ((previous < 25) !== (current < 25)) limits.push(25);
  const action = current > previous ? '升越' : '跌破';
  return [{
    id: 'vix-threshold', date, priority: 3, magnitude: 1,
    category: '波动风险', title: 'VIX ' + action + ' ' + limits.join(' / '),
    detail: previous.toFixed(2) + ' → ' + current.toFixed(2) + '（同口径收盘值）',
    basis: '美东 ' + date + ' vs ' + priorDate + ' · ' + source,
    href: '#sec-risk',
  }];
}

function macroChanges(events, today, now) {
  if (!Array.isArray(events)) return [];
  return events.flatMap(event => {
    const s = event?.surprise;
    const release = fresh(event?.date, today) && /^\d\d:\d\d(:\d\d)?$/.test(event?.time ?? '')
      ? Date.parse(event.date + 'T' + event.time + '+08:00') : NaN;
    const preRelease = typeof s?.as_of === 'string' && /T.*(?:Z|[+-]\d\d:\d\d)$/.test(s.as_of) ? Date.parse(s.as_of) : NaN;
    if (event?.status !== 'released' || !event.actual || !s || !['above','below'].includes(s.status) ||
        !finite(s.actual) || !finite(s.expectation) || !Number.isFinite(release) ||
        !Number.isFinite(preRelease) || preRelease >= release || release > now.getTime()) return [];
    const sense = s.actual > s.expectation ? 'above' : s.actual < s.expectation ? 'below' : 'inline';
    if (sense !== s.status) return [];
    const unit = typeof s.unit === 'string' ? s.unit : '';
    return [{
      id: 'macro-' + event.id + '-' + event.date, date: event.date, priority: 4, magnitude: 1,
      category: '宏观公布', title: event.title + ' · ' + (s.status === 'above' ? '高于预期' : '低于预期'),
      detail: (s.metric ? s.metric + '：' : '') + s.actual + unit + '，会前预期 ' + s.expectation + unit,
      basis: '北京时间 ' + event.date + ' ' + event.time + ' · 会前共识：' + (s.as_of_label || s.as_of),
      href: '#sec-events',
    }];
  });
}

export function collectDailyChanges({ confirmations, recentEvents, vixRows, vixSource, now = new Date() } = {}) {
  const today = beijingDay(now);
  return [
    ...etfChanges(confirmations, today),
    ...vixChange(vixRows, vixSource, today),
    ...macroChanges(recentEvents, today, now),
  ].sort((a, b) => b.priority - a.priority || b.date.localeCompare(a.date) || b.magnitude - a.magnitude).slice(0, 5);
}
