import { useState } from 'react';
import report from '../data/dividendRebalances.json';
import {
  analyzeRebalances, DECEMBER_2026_READINGS, DIVIDEND_MARKETS,
  dividendMarket, dividendStockCode, dividendStockName, groupDividendStrategies,
} from './dividendRebalanceAnalysis';
import '../styles/dividendRebalances.css';

const marketReports = DIVIDEND_MARKETS.map((market) => {
  const indices = report.indices.filter((index) => dividendMarket(index.market) === market.id);
  const unavailable = (report.unavailableIndices || []).filter((index) => dividendMarket(index.market) === market.id);
  const readings = report.batch === '2026 年 12 月定期调仓' ? DECEMBER_2026_READINGS[market.id] : [];
  return { ...market, indices, unavailable, readings, analysis: analyzeRebalances(indices) };
});

function matchesQuery(index, query) {
  const fields = [index.code, index.name, ...(index.aliases || [])];
  for (const stock of [...(index.members?.added || []), ...(index.members?.removed || [])]) {
    fields.push(stock.code, dividendStockCode(stock.code, index.market), dividendStockName(stock.name));
  }
  const searchable = fields.join(' ').toLowerCase();
  return query.split(/\s+/).every((term) => searchable.includes(term));
}

function MemberList({ title, stocks, direction, market }) {
  return (
    <div>
      <h4 className={`dividend-${direction}`}>{title} {stocks.length} 只</h4>
      {stocks.length ? (
        <ul className="dividend-stock-list">
          {stocks.map(({ code, name }) => (
            <li key={code}><span>{dividendStockName(name)}</span><code>{dividendStockCode(code, market)}</code></li>
          ))}
        </ul>
      ) : <p>本次无{title}样本。</p>}
    </div>
  );
}

function IndexRebalance({ index }) {
  const { members, rule } = index;
  return (
    <details className="dividend-index">
      <summary>
        <span className="dividend-index-name">
          <strong>{index.name}</strong><code>{index.code}</code><span className="dividend-market">{index.market}</span>
        </span>
        <span className="dividend-index-date">生效 <time dateTime={index.effectiveOn}>{index.effectiveOn}</time></span>
        <span className="dividend-index-counts">
          {members && <><span className="dividend-added">调入 {members.added.length}</span><span className="dividend-removed">调出 {members.removed.length}</span></>}
          {rule && <span className="dividend-rule-label">规则修订</span>}
        </span>
      </summary>
      <div className="dividend-index-body">
        {members && <>
          <p className="dividend-meta">
            {members.status}
            {members.announcedOn && <> · 本批公告 <time dateTime={members.announcedOn}>{members.announcedOn}</time></>}
            {members.baseOn && <> · 调仓前名单日期 <time dateTime={members.baseOn}>{members.baseOn}</time></>}
          </p>
          <div className="dividend-member-columns">
            <MemberList title="调入" stocks={members.added} direction="added" market={index.market} />
            <MemberList title="调出" stocks={members.removed} direction="removed" market={index.market} />
          </div>
        </>}
        {rule && <div className="dividend-rule">
          <h4>编制规则修订</h4>
          <p className="dividend-meta">公告 <time dateTime={rule.announcedOn}>{rule.announcedOn}</time></p>
          <p>{rule.summary}</p>
        </div>}
        {index.note && <p className="dividend-meta">{index.note}</p>}
        <div className="dividend-sources" aria-label="数据来源">
          {index.sources.map(({ label, url }) => (
            <a key={url} href={url} target="_blank" rel="noreferrer">{label}</a>
          ))}
        </div>
      </div>
    </details>
  );
}

function StockRanks({ title, stocks, direction, onSelect }) {
  return (
    <div className="dividend-rank">
      <h4 className={`dividend-${direction}`}>{title} <span>{stocks.length} 只</span></h4>
      {stocks.length ? (
        <ul>
          {stocks.slice(0, 5).map((stock) => (
            <li key={stock.code}>
              <button type="button" onClick={() => onSelect(stock.code)} title={`查看 ${stock.name} 涉及的指数`}>
                <span>{stock.name} <code>{stock.code}</code></span>
                <strong>{direction === 'split' ? `${stock.added} 入 · ${stock.removed} 出` : `${stock[direction]} 条指数`}</strong>
              </button>
            </li>
          ))}
        </ul>
      ) : <p className="dividend-meta">本组没有符合此条件的股票。</p>}
    </div>
  );
}

function MarketAnalysis({ market, onSelect }) {
  const { totals, unique, changes, added, removed, split } = market.analysis;
  return (
    <section className="dividend-analysis" aria-labelledby={`dividend-analysis-${market.id}`}>
      <h3 id={`dividend-analysis-${market.id}`}>{market.label}调仓分析</h3>
      <dl className="dividend-stat-grid">
        <div><dt>有名单变动的指数</dt><dd>{changes.length}<small> / {market.indices.length} 条</small></dd></div>
        <div><dt>涉及股票（去重）</dt><dd>{unique}<small> 只</small></dd></div>
        <div><dt>合计调样次数</dt><dd><span className="dividend-added">{totals.added} 入</span><small> / </small><span className="dividend-removed">{totals.removed} 出</span></dd></div>
      </dl>
      {market.readings.length > 0 && (
        <ul className="dividend-readings">
          {market.readings.map(({ title, text, label, url }) => (
            <li key={title}><h4>{title}</h4><p>{text}</p><a href={url} target="_blank" rel="noreferrer">{label}</a></li>
          ))}
        </ul>
      )}
      <div className="dividend-rank-grid">
        <StockRanks title="共同调入" stocks={added} direction="added" onSelect={onSelect} />
        <StockRanks title="共同调出" stocks={removed} direction="removed" onSelect={onSelect} />
        <StockRanks title="调仓方向分歧" stocks={split} direction="split" onSelect={onSelect} />
      </div>
      <p className="dividend-meta">共同调入、调出按至少两条指数计算，每列展示前五。每条指数调整一只股票计一次，指数之间可能共用样本。估算资金规模还需新旧权重和跟踪规模。</p>
    </section>
  );
}

export default function DividendRebalances() {
  const [search, setSearch] = useState('');
  const [marketId, setMarketId] = useState('a-share');
  const query = search.normalize('NFKC').trim().toLowerCase();
  const markets = marketReports.map((market) => ({
    ...market,
    matches: query ? market.indices.filter((index) => matchesQuery(index, query)) : market.indices,
  }));
  const market = markets.find((item) => item.id === marketId);
  const matchCount = markets.reduce((count, item) => count + item.matches.length, 0);
  const strategies = groupDividendStrategies(market.matches);

  return (
    <section id="sec-dividend-rebalances" aria-labelledby="dividend-heading">
      <h2 id="dividend-heading" className="section-title">红利指数调仓</h2>
      <div className="dividend-panel">
        <div className="dividend-toolbar">
          <div>
            <strong>{report.batch}</strong>
            <p className="dividend-meta">核对日期 <time dateTime={report.checkedOn}>{report.checkedOn}</time> · {report.indices.length} 条指数</p>
          </div>
          <input type="search" aria-label="筛选调仓指数或股票" placeholder="搜索指数、股票名称或代码" value={search} onChange={(event) => setSearch(event.target.value)} />
        </div>
        <p className="dividend-meta dividend-scope">{report.scope}</p>
        <div className="dividend-market-controls" role="group" aria-label="选择红利指数市场">
          {markets.map((item) => (
            <button key={item.id} type="button" aria-pressed={item.id === marketId} onClick={() => setMarketId(item.id)}>
              {item.label} <span>{item.matches.length}</span>
            </button>
          ))}
        </div>
        {!query && <MarketAnalysis market={market} onSelect={setSearch} />}
        {query && (
          <p className="dividend-meta dividend-search-feedback" role="status">
            {matchCount ? `全部市场匹配 ${matchCount} 条，${market.label}匹配 ${market.matches.length} 条。` : '没有符合条件的指数或股票。'}
          </p>
        )}
        {strategies.length > 0 && (
          <section className="dividend-strategies" aria-labelledby="dividend-strategies-heading">
            <div className="dividend-strategies-heading">
              <h3 id="dividend-strategies-heading">按红利策略查看调仓</h3>
              <p className="dividend-meta">按指数名称归类，每条指数只列一次。兼有多种特征时，优先归入低波、质量、成长或价值。</p>
            </div>
            <div key={`${marketId}-${query}`}>
              {strategies.map(({ label, description, indices }) => (
                <details key={label} className="dividend-strategy" open={Boolean(query)}>
                  <summary>
                    <strong>{label}</strong>
                    <span className="dividend-strategy-description">{description}</span>
                    <span className="dividend-strategy-count">{indices.length} 条</span>
                  </summary>
                  {indices.map((index) => <IndexRebalance key={index.code} index={index} />)}
                </details>
              ))}
            </div>
          </section>
        )}
        {!query && market.unavailable.length > 0 && (
          <details className="dividend-unavailable">
            <summary>本组待核对的目录记录（{market.unavailable.length} 条）</summary>
            <ul>
              {market.unavailable.map((index) => <li key={index.code}><a href={index.url} target="_blank" rel="noreferrer">{index.name} {index.code}</a></li>)}
            </ul>
          </details>
        )}
      </div>
    </section>
  );
}
