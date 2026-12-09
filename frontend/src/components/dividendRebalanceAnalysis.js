export const DIVIDEND_MARKETS = [
  { id: 'a-share', label: '国内 A 股' },
  { id: 'hong-kong', label: '港股' },
  { id: 'cross-market', label: '跨市场' },
];

export function dividendMarket(region) {
  if (region === '境内') return 'a-share';
  if (region === '香港') return 'hong-kong';
  return 'cross-market';
}

const dividendStrategies = [
  { label: '综合红利 / 高股息', description: '含中证红利、上证红利及从宽基指数中选股的红利指数' },
  { label: '红利低波', description: '兼顾股息和股价波动', pattern: /低波|红利.*LV\b/i },
  { label: '红利质量', description: '兼顾分红和企业质量', pattern: /红利质量|质量红利/ },
  { label: '红利成长', description: '侧重分红的增长', pattern: /红利(?:增长|成长)/ },
  { label: '红利价值', description: '兼顾分红和估值', pattern: /(?:红利|上红)价值/ },
  { label: '央企 / 国企 / 民企红利', description: '按企业所有制划定选股范围', pattern: /央企|国企|民企|上[央国民]红利/ },
  { label: '行业红利', description: '在能源、金融等单一行业内选股', pattern: /^(?:沪)?(?:能源|材料|工业|可选|消费|医药|金融|信息|通信|公用|地产)红/ },
  { label: '其他红利策略', description: '含红利潜力、预期高股息、ESG 与组合策略', pattern: /潜力|红利回报|上红回报|预期高股息|高息策略|ESG|美股半导体/ },
];

export function groupDividendStrategies(indices) {
  const groups = dividendStrategies.map(({ label, description }) => ({ label, description, indices: [] }));
  for (const index of indices) {
    const name = index.name.normalize('NFKC');
    const match = dividendStrategies.findIndex(({ pattern }) => pattern?.test(name));
    groups[Math.max(match, 0)].indices.push(index);
  }
  return groups.filter((group) => group.indices.length > 0);
}

export function dividendStockCode(rawCode, region) {
  const code = rawCode.trim().toUpperCase();
  const hongKong = /^(\d+)\.HK$/.exec(code);
  if (hongKong || (region === '香港' && /^\d{1,5}$/.test(code))) {
    return `${(hongKong?.[1] || code).replace(/^0+(?=\d)/, '').padStart(4, '0')}.HK`;
  }
  return code.replace(/^(\d{6})\.(SH|SZ|BJ)$/, '$1');
}

export function dividendStockName(name) {
  return /\p{Script=Han}/u.test(name) ? name.replace(/\s+/g, '') : name.trim();
}

export function analyzeRebalances(indices) {
  const stocks = new Map();
  const totals = { added: 0, removed: 0 };
  const changes = [];
  for (const index of indices) {
    if (!index.members) continue;
    const { added, removed } = index.members;
    if (added.length || removed.length) {
      changes.push({ name: index.name, code: index.code, added: added.length, removed: removed.length });
    }
    for (const direction of ['added', 'removed']) {
      const members = index.members[direction];
      totals[direction] += members.length;
      for (const stock of members) {
        const code = dividendStockCode(stock.code, index.market);
        const entry = stocks.get(code) || { code, name: dividendStockName(stock.name), added: new Set(), removed: new Set() };
        entry[direction].add(index.code);
        stocks.set(code, entry);
      }
    }
  }

  const moves = Array.from(stocks.values(), ({ code, name, added, removed }) => ({
    code, name, added: added.size, removed: removed.size,
  }));
  const added = moves.filter((stock) => stock.added >= 2)
    .sort((a, b) => b.added - a.added || a.code.localeCompare(b.code));
  const removed = moves.filter((stock) => stock.removed >= 2)
    .sort((a, b) => b.removed - a.removed || a.code.localeCompare(b.code));
  const split = moves.filter((stock) => stock.added && stock.removed)
    .sort((a, b) => b.added + b.removed - a.added - a.removed || a.code.localeCompare(b.code));
  changes.sort((a, b) => b.added + b.removed - a.added - a.removed || a.code.localeCompare(b.code));

  return { totals, unique: moves.length, added, removed, split, changes };
}

export const DECEMBER_2026_READINGS = {
  'a-share': [
    {
      title: '中证红利新增较多的是纺织、机械和公用事业',
      text: '000922 拟调入纺织服饰 4 只、机械设备 3 只、公用事业 3 只。调出的 20 只中，煤炭 4 只、有色金属 3 只、房地产 2 只。这里按样本家数看行业变化。',
      label: '21 财经行业统计',
      url: 'https://m.21jingji.com/article/20261202/herald/fe1c28e0a79d7b9d3cf92f4dd684d963.html',
    },
    {
      title: '红利低波的银行股出现内部轮换',
      text: 'H30269 拟纳入兴业银行、光大银行、浙商银行、贵阳银行，调出建设银行、农业银行、中国银行、齐鲁银行。银行股四进四出，行业权重还要看新权重表。',
      label: '中证红利低波动指数详情',
      url: 'https://www.csindex.com.cn/#/indices/family/detail?indexCode=H30269',
    },
  ],
  'hong-kong': [
    {
      title: '央企红利两条指数同时纳入电力股',
      text: '港股通央企红利（931233）和国新港股通央企红利（931722）同时拟调入华能国际电力股份、华电国际电力股份，并同时调出中国建材。华电国际同期也被香港红利（H11140）调出，显示不同指数的选样结果有分歧。',
      label: '港股通央企红利指数详情',
      url: 'https://www.csindex.com.cn/#/indices/family/detail?indexCode=931233',
    },
    {
      title: '两条港股通红利低波的换股幅度不同',
      text: '中证 932596 拟调入、调出各 22 只，国证 987016 各 5 只。两条都调入国泰航空，都调出农业银行和中银香港。海螺水泥在中证名单中调入，在国证名单中调出。',
      label: '国证官方调样表',
      url: 'https://www.cnindex.com.cn/zh_information/data_resource/tymd/202611/P020261127670273216366.xlsx',
    },
  ],
  'cross-market': [
    {
      title: '同一指数可同时调换 A 股和港股',
      text: '恒生沪深港（特选企业）高股息率指数调入 1 只 A 股、9 只港股，调出 2 只 A 股、8 只港股。A 股调入五粮液，港股调入青岛啤酒股份等；名单保留交易所对应的证券代码。',
      label: '恒生官方检讨结果',
      url: 'https://www.hsi.com.hk/content/dam/wpb/hsil/zh_cn/notices/content/20261120T174510.xlsx',
    },
  ],
};
