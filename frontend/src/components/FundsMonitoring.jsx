import MetricHelp from './MetricHelp';
import MetricVerdict from './MetricVerdict';
import { LIQUIDITY_GUIDES, etfReading, flowReading, growthReading } from './liquidityReadings';

const ETF_PERIODS = [1, 5, 20];

function signed(value, digits = 2) {
  return `${value > 0 ? '+' : ''}${value.toFixed(digits)}`;
}

export function EtfShares({ funds = [] }) {
  return (
    <section className="liq-confirmations funds-monitoring" aria-label="宽基 ETF 份额变化">
      <h3>
        <span className="metric-with-help">宽基 ETF 份额变化 <MetricHelp title="ETF 份额变化" guide={LIQUIDITY_GUIDES.etf} /></span>
        <span className="funds-source">6 只样本</span>
      </h3>
      {funds.some((fund) => fund.date) ? (
        <>
          <div className="liq-confirmation-table fund-shares-table">
            <table>
              <thead>
                <tr>
                  <th scope="col">样本 ETF</th>
                  <th scope="col">数据日期</th>
                  <th scope="col">总份额（亿份）</th>
                  {ETF_PERIODS.map((period) => <th key={period} scope="col">近 {period} 日</th>)}
                  <th scope="col">近 5 日判断</th>
                </tr>
              </thead>
              <tbody>
                {funds.map((fund) => (
                  <tr key={fund.code}>
                    <th scope="row">{fund.label} <small>{fund.code.split('.')[0]}</small></th>
                    <td>{fund.date || '—'}</td>
                    <td>{fund.shares != null ? (fund.shares / 1e8).toFixed(2) : '—'}</td>
                    {ETF_PERIODS.map((period) => {
                      const change = fund.changes?.[period];
                      if (!change) return <td key={period}>—</td>;
                      return (
                        <td key={period} className={change.shares > 0 ? 'fund-shares-up' : change.shares < 0 ? 'fund-shares-down' : ''}>
                          {signed(change.shares / 1e8)} 亿份 <small>{signed(change.pct)}%</small>
                        </td>
                      );
                    })}
                    <td><MetricVerdict reading={etfReading(fund.changes?.[5]?.pct)} fallback="—" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="bull-footnote">按交易日比较总份额，用于观察净申赎方向。数值单位为份额，份额拆分或折算也会影响比较。横杠表示缺少对应交易日的数据。</p>
        </>
      ) : <p className="bull-footnote">等待 ETF 份额数据。</p>}
    </section>
  );
}

function StockCard({ title, value, yoy, date, source, children, digits = 2, guide, reading, detailPrefix }) {
  return (
    <article>
      <h4><span className="metric-with-help">{title}<MetricHelp title={title} guide={guide} reading={reading} /></span><small>{date}</small></h4>
      <strong>{value == null ? '—' : `${value.toFixed(digits)} 万亿元`}</strong>
      {yoy != null && <p>同比 {signed(yoy)}%</p>}
      <MetricVerdict reading={reading} fallback={value != null ? '缺少可比月份' : ''} detailPrefix={detailPrefix} />
      {source && source !== 'NewTruView' && <p>{source}</p>}
      {children}
    </article>
  );
}

export function MoneyAndCredit({ data = {} }) {
  const { money, social_financing: financing, money_history: moneyHistory = [], credit_history: creditHistory = [], newtruview_social_history: flowHistory = [] } = data;
  const stock = financing?.stock;
  const flow = financing?.flow;
  const adjusted = financing?.government_adjusted || stock;
  return (
    <section className="liq-confirmations funds-monitoring" aria-label="货币供应与社融">
      <h3>货币供应与社融</h3>
      <div className="liq-confirmation-grid">
        <StockCard
          title="M1 存量" value={money?.m1_trillion} yoy={money?.m1_yoy} date={money?.date} source={money?.source}
          guide={LIQUIDITY_GUIDES.m1} reading={growthReading(money, moneyHistory, 'm1_yoy', 'money')} detailPrefix="较三个月前 "
        />
        <StockCard
          title="M2 存量" value={money?.m2_trillion} yoy={money?.m2_yoy} date={money?.date} source={money?.source}
          guide={LIQUIDITY_GUIDES.m2} reading={growthReading(money, moneyHistory, 'm2_yoy', 'money')} detailPrefix="较三个月前 "
        />
        <StockCard
          title="社融存量" value={stock?.total_trillion} yoy={stock?.total_yoy} date={stock?.date} source={stock?.source}
          guide={LIQUIDITY_GUIDES.credit} reading={growthReading(stock, creditHistory, 'total_yoy', 'credit')} detailPrefix="较三个月前 "
        >
          {adjusted?.ex_government_yoy != null && (
            <>
              <p>剔除政府债券后同比 {signed(adjusted.ex_government_yoy)}%{adjusted.date !== stock?.date ? ` · ${adjusted.date}` : ''}</p>
              <MetricVerdict reading={growthReading(adjusted, creditHistory, 'ex_government_yoy', 'credit')} detailPrefix="较三个月前 " />
            </>
          )}
          {adjusted?.government_trillion != null && (
            <p>政府债券余额 {adjusted.government_trillion.toFixed(2)} 万亿元{adjusted.date !== stock?.date ? ` · ${adjusted.date}` : ''}</p>
          )}
        </StockCard>
        <StockCard
          title="当月社融增量" value={flow?.value_trillion} date={flow?.date} source={flow?.source} digits={4}
          guide={LIQUIDITY_GUIDES.flow} reading={flowReading(flow, flowHistory)} detailPrefix="较上年同月 "
        />
      </div>
      <p className="bull-footnote">剔除政府债券后的同比，按人民银行分项余额扣除政府债券后与上年同月比较。M1 自 2025 年起采用新统计口径。</p>
    </section>
  );
}
