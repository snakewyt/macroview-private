import { useState } from 'react';
import { EtfShares } from './FundsMonitoring';
import MetricHelp from './MetricHelp';
import MetricVerdict from './MetricVerdict';
import { LIQUIDITY_GUIDES, breadthReading, financingReading, growthReading } from './liquidityReadings';

const SIGNAL_NAMES = {
  breadth: '市场宽度',
  financing: '融资强度',
  credit: '社融结构',
};

function percent(value, signed = false) {
  if (value == null) return '—';
  return `${signed && value > 0 ? '+' : ''}${value.toFixed(2)}%`;
}

function Outcome({ outcome }) {
  if (!outcome?.count) return '—';
  return (
    <>
      <strong>{percent(outcome.return_pct, true)}</strong>
      {' / '}{percent(outcome.drawdown_pct)} · {outcome.count} 月
    </>
  );
}

export default function LiquidityConfirmations({ data = {}, comparison, mode }) {
  const [horizon, setHorizon] = useState('3');
  const { breadth, financing, credit } = data;
  const breadthVerdict = breadthReading(breadth?.pct);
  const financingVerdict = financingReading(financing);
  const creditReading = growthReading(credit, data.credit_history || [], 'ex_government_yoy', 'credit');
  const outcomes = comparison?.[mode] || {};
  return (
    <section className="liq-confirmations" aria-label="市场与资金确认">
      <h3>市场与资金确认 <span className="funds-source">参考区间</span></h3>
      <div className="liq-confirmation-grid">
        <article>
          <h4><span className="metric-with-help">市场宽度 <MetricHelp title="市场宽度" guide={LIQUIDITY_GUIDES.breadth} reading={breadthVerdict} /></span><small>{breadth?.date}</small></h4>
          {breadth ? (
            <>
              <strong>{percent(breadth.pct)}</strong>
              <MetricVerdict reading={breadthVerdict} />
              <p>{breadth.above} / {breadth.eligible} 只站上 60 日均线{breadth.source && breadth.source !== 'NewTruView' ? ` · ${breadth.source}` : ''}</p>
              <p>{breadth.view}{breadth.change_pp != null && (
                ` · 近四周 ${breadth.change_pp > 0 ? '+' : ''}${breadth.change_pp.toFixed(2)} 个百分点`
              )}</p>
            </>
          ) : <p>等待沪深 A 股行情，按周统计收盘价高于 60 日均线的比例。</p>}
        </article>
        <article>
          <h4><span className="metric-with-help">融资强度 <MetricHelp title="融资强度" guide={LIQUIDITY_GUIDES.financing} reading={financingVerdict} /></span><small>{financing?.date}</small></h4>
          {financing ? (
            <>
              <strong>{percent(financing.change_pct, true)}</strong>
              <MetricVerdict reading={financingVerdict} />
              <p>融资余额近 20 个交易日变化</p>
              {financing.prior_percentile != null && (
                <p>第 {financing.prior_percentile} 百分位 · 对照此前 {financing.prior_count} 个交易日的同口径变化</p>
              )}
            </>
          ) : <p>等待至少 21 个交易日的融资余额。</p>}
        </article>
        <article>
          <h4><span className="metric-with-help">社融结构 <MetricHelp title="社融结构" guide={LIQUIDITY_GUIDES.exCredit} reading={creditReading} /></span><small>{credit?.date}</small></h4>
          {credit ? (
            <>
              <MetricVerdict reading={creditReading} fallback="缺少可比月份" detailPrefix="较三个月前 " />
              <dl>
                <div><dt>社融存量同比</dt><dd>{percent(credit.total_yoy, true)}</dd></div>
                <div><dt>剔除政府债券同比</dt><dd>{percent(credit.ex_government_yoy, true)}</dd></div>
                <div><dt>实体人民币贷款余额同比</dt><dd>{percent(credit.rmb_loans_yoy, true)}</dd></div>
              </dl>
            </>
          ) : <p>等待人民银行社融存量分项。</p>}
        </article>
      </div>
      <p className="bull-footnote">判断区间用于日常观察，尚未经过策略回测校准。</p>
      <EtfShares funds={data.etf_shares} />
      {Object.keys(outcomes).length > 0 && (
        <details className="liq-confirmation-results">
          <summary>观察指标对照回测</summary>
          <label>
            后续区间
            <select value={horizon} onChange={(event) => setHorizon(event.target.value)}>
              {[1, 3, 6].map((months) => <option key={months} value={months}>{months} 个月</option>)}
            </select>
          </label>
          <p>选取{mode === 'bull' ? '牛市条件多于熊市条件' : '熊市条件多于牛市条件'}、且该指标有数据的月份。单元格为沪深300收益中位数 / 最大回撤中位数及样本月数。</p>
          <div className="liq-confirmation-table">
            <table>
              <thead><tr><th>指标</th><th>原条件</th><th>指标同向的子集</th></tr></thead>
              <tbody>
                {Object.entries(SIGNAL_NAMES).map(([key, title]) => (
                  <tr key={key}>
                    <th scope="row">{title}</th>
                    <td><Outcome outcome={outcomes[key]?.[horizon]?.baseline} /></td>
                    <td><Outcome outcome={outcomes[key]?.[horizon]?.confirmed} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>融资看 20 日变化，宽度看近四周变化，信用看剔除政府债券与实体贷款同比是否同步改善或走弱。样本窗口有重叠，结果供比较。</p>
        </details>
      )}
    </section>
  );
}
