import evidence from '../data/dividendWeightEvidence.json';
import { formatWeight, weightComparison } from './dividendWeightModel.js';

const captions = {
  bank: '银行占整个指数的权重',
  large: '国有六大行占整个指数的权重',
  coal: '固定煤炭样本组占整个指数的权重',
};

function SourceLink({ url, children }) {
  return url && <a href={url} target="_blank" rel="noreferrer">{children}</a>;
}

export default function DividendWeightEvidence({ report }) {
  const names = new Map(report.indices.filter(x => x.effectiveOn === evidence.effectiveOn).map(x => [x.code, x.name]));
  const rows = evidence.rows.filter(x => names.has(x.code));
  if (!rows.length) return null;

  return (
    <section className="dividend-weights" aria-labelledby="dividend-weights-heading">
      <h4 id="dividend-weights-heading">调仓权重核对</h4>
      <p className="dividend-meta">
        12 月 14 日调仓。权重基准是 11 月 30 日官方月末表，并非生效前一日。
        「调出样本原权重」仅指被剔除股票在基准日合计占比，不是行业净减配。
      </p>
      <div className="dividend-weight-grid">
        {rows.map(row => {
          const result = weightComparison(row, evidence.effectiveOn);
          return (
            <article className="dividend-weight-card" key={`${row.code}-${row.kind}`}>
              <header><strong>{names.get(row.code)}</strong><code>{row.code}</code></header>
              <p className="dividend-meta">{captions[row.kind]}</p>
              <dl>
                <div><dt>调仓前权重</dt><dd>{formatWeight(result.before)}</dd></div>
                <div><dt>调仓后权重</dt><dd>{formatWeight(result.after)}</dd></div>
                <div><dt>调出样本原权重</dt><dd>{formatWeight(result.removedWeight)}</dd></div>
                <div><dt>权重变化</dt><dd>{result.change == null ? '暂不计算' : `${result.change > 0 ? '+' : ''}${result.change.toFixed(2)} 个百分点`}</dd></div>
              </dl>
              <p className="dividend-meta">
                {row.group}样本 {row.beforeCount} → {row.afterCount} 只（{row.addedCount} 入、{row.removedCount} 出）
                {row.remainingBanks?.length === 1 ? `，仅余${row.remainingBanks[0]}` : ''}
              </p>
              <p className="dividend-meta">
                前值 {row.beforeOn}{result.after != null && ` · 后值 ${row.afterOn}`}
                {row.verifiedMemberOn ? ` · 调仓后名单核对 ${row.verifiedMemberOn}` : ' · 后人数按官方调样名单计算'}
              </p>
              <p className="dividend-sources">
                <SourceLink url={row.sourceBefore}>官方基准权重表</SourceLink>
                <SourceLink url={row.sourceMembers}>官方样本表／调样名单</SourceLink>
                {result.after != null && <SourceLink url={row.sourceAfter}>官方调仓后权重</SourceLink>}
              </p>
            </article>
          );
        })}
      </div>
      <details className="dividend-weight-notes">
        <summary>分类和比较口径</summary>
        {Object.entries(evidence.groups).map(([k, note]) => <p className="dividend-meta" key={k}>{note}</p>)}
        <p className="dividend-meta">官网公开的基准表会滚动更新，本页保留已核算的带日期数据。两期收盘权重即使都齐全，也可能包含价格漂移，不等于实际资金流。</p>
      </details>
    </section>
  );
}
