const BREADTH_LOW = 30;
const BREADTH_MID = 50;
const BREADTH_HIGH = 70;
const FINANCING_LOW = 20;
const FINANCING_HIGH = 80;
const ETF_FLAT = 1;
const ETF_LARGE = 3;
const MONEY_CHANGE = 0.5;
const CREDIT_CHANGE = 0.3;
const FLOW_CHANGE = 0.2;

function trendGuide(description, threshold, unit, up, down, flat) {
  return {
    description: `${description}。`,
    bands: [
      { range: `增加 ≥ ${threshold} ${unit}`, conclusion: up },
      { range: `减少 ≥ ${threshold} ${unit}`, conclusion: down },
      { range: '其余变化', conclusion: flat },
    ],
  };
}

export const LIQUIDITY_GUIDES = {
  breadth: {
    description: '看有多少沪深 A 股站在各自的 60 日均线上。',
    bands: [
      { range: `低于 ${BREADTH_LOW}%`, conclusion: '参与狭窄' },
      { range: `${BREADTH_LOW}% 至不足 ${BREADTH_MID}%`, conclusion: '参与偏窄' },
      { range: `${BREADTH_MID}% 至不足 ${BREADTH_HIGH}%`, conclusion: '参与较广' },
      { range: `${BREADTH_HIGH}% 及以上`, conclusion: '广泛参与' },
    ],
  },
  financing: {
    description: '看融资余额近 20 个交易日的变化，再与此前最多 252 个同口径观测比较。',
    bands: [
      { range: `低于第 ${FINANCING_LOW} 百分位`, conclusion: '历史偏低' },
      { range: `第 ${FINANCING_LOW} 至不足第 ${FINANCING_HIGH} 百分位`, conclusion: '常见区间' },
      { range: `第 ${FINANCING_HIGH} 百分位及以上`, conclusion: '历史偏高' },
    ],
  },
  etf: {
    description: '按单只 ETF 近 5 个交易日的份额变动率判断净申赎方向。份额折算也可能造成变化。',
    bands: [
      { range: `绝对变化低于 ${ETF_FLAT}%`, conclusion: '份额平稳' },
      { range: `${ETF_FLAT}% 至不足 ${ETF_LARGE}%`, conclusion: '份额增加或减少' },
      { range: `${ETF_LARGE}% 及以上`, conclusion: '明显增加或减少' },
    ],
  },
  m1: trendGuide('看 M1 同比增速与三个月前相比的变化，反映活期资金增速', MONEY_CHANGE, '个百分点', '增速回升', '增速回落', '增速大致持平'),
  m2: trendGuide('看 M2 同比增速与三个月前相比的变化，反映广义货币增速', MONEY_CHANGE, '个百分点', '增速回升', '增速回落', '增速大致持平'),
  credit: trendGuide('看社融存量同比与三个月前相比的变化。剔除政府债券后也按相同规则单独比较', CREDIT_CHANGE, '个百分点', '增速回升', '增速回落', '增速大致持平'),
  exCredit: trendGuide('从央行社融存量中扣除政府债券后算同比，再与三个月前的同比相比', CREDIT_CHANGE, '个百分点', '增速回升', '增速回落', '增速大致持平'),
  flow: trendGuide('将当月社融增量与上年同月比较。1、2 月的单月值容易受春节错位影响，判断时宜合看两个月', FLOW_CHANGE, '万亿元', '同比多增', '同比少增', '同比接近'),
};

export function breadthReading(value) {
  if (!Number.isFinite(value)) return null;
  if (value < BREADTH_LOW) return { text: '参与狭窄', tone: 'down' };
  if (value < BREADTH_MID) return { text: '参与偏窄', tone: 'down' };
  if (value < BREADTH_HIGH) return { text: '参与较广', tone: 'up' };
  return { text: '广泛参与', tone: 'up' };
}

export function financingReading(financing) {
  const change = financing?.change_pct;
  if (!Number.isFinite(change)) return null;
  const direction = change > 0 ? '融资扩张' : change < 0 ? '融资收缩' : '融资持平';
  const percentile = financing.prior_percentile;
  const position = !Number.isFinite(percentile) ? '分位样本不足'
    : percentile < FINANCING_LOW ? '历史偏低'
      : percentile < FINANCING_HIGH ? '常见区间' : '历史偏高';
  return { text: `${direction} · ${position}`, band: position, tone: change > 0 ? 'up' : change < 0 ? 'down' : 'neutral' };
}

export function etfReading(value) {
  if (!Number.isFinite(value)) return null;
  if (Math.abs(value) < ETF_FLAT) return { text: '份额平稳', tone: 'neutral' };
  const prefix = Math.abs(value) >= ETF_LARGE ? '明显' : '';
  return { text: `${prefix}${value > 0 ? '增加' : '减少'}`, tone: value > 0 ? 'up' : 'down' };
}

function fromEarlierMonths(history, date, months) {
  if (!/^\d{4}-\d{2}$/.test(date || '')) return undefined;
  const [year, month] = date.split('-').map(Number);
  const slot = year * 12 + month - 1 - months;
  const prior = `${Math.floor(slot / 12)}-${String(slot % 12 + 1).padStart(2, '0')}`;
  return history.find((row) => row.date === prior);
}

function deltaReading(now, before, threshold, unit, labels) {
  if (!Number.isFinite(now) || !Number.isFinite(before)) return null;
  const delta = Number((now - before).toFixed(6));
  const tone = delta >= threshold ? 'up' : delta <= -threshold ? 'down' : 'neutral';
  return {
    text: labels[tone],
    detail: `${delta > 0 ? '+' : ''}${delta.toFixed(2)} ${unit}`,
    tone,
  };
}

export function growthReading(current, history, field, type) {
  const previous = fromEarlierMonths(history, current?.date, 3);
  return deltaReading(current?.[field], previous?.[field], type === 'money' ? MONEY_CHANGE : CREDIT_CHANGE, '个百分点', {
    up: '增速回升', down: '增速回落', neutral: '增速大致持平',
  });
}

export function flowReading(current, providerHistory) {
  if (/-0[12]$/.test(current?.date || '')) return { text: '宜合看 1–2 月', tone: 'neutral' };
  const previous = fromEarlierMonths(providerHistory, current?.date, 12);
  return deltaReading(current?.value_trillion, previous?.flow_trillion, FLOW_CHANGE, '万亿元', {
    up: '同比多增', down: '同比少增', neutral: '同比接近',
  });
}
