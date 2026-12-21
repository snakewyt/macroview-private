import DividendWeightEvidence from './DividendWeightEvidence';
import archive from '../data/dividendRebalanceHistory.json';

const december2026 = {
  batch: '2026 年 12 月定期调仓',
  checkedOn: '2026-12-09',
  effectiveOn: '2026-12-14',
  takeaway: '这轮我最重视银行这条线：A 股红利低波换掉了部分大行，但仍在补银行股；港股低波有一条指数却在成批撤掉银行样本。用“大行跌、红利就弱”来盯两边，会越来越容易看错。',
  findings: [
    {
      title: '传统红利：煤炭股调出更集中',
      fact: '中证红利和上证红利共同调出 5 只，其中兰花科创、恒源煤电、开滦股份、潞安环能都是煤炭股；两者同时调入了浙能电力、百川能源和景津装备。',
      interpretation: '同样调出这四只，在上证红利原来占 5.09%，在中证红利只占 2.95%。这说明两条指数撤掉的原敞口不一样；剩余煤炭股若提权，净变化仍可能比这个数字小。',
      sources: [['000922', '拟生效样本表', '中证红利名单'], ['000015', '拟生效样本表', '上证红利名单']],
    },
    {
      title: '银行：几只大行集中调出，不等于减配整个板块',
      fact: '农业银行、中国银行同时被上证红利、红利低波动和红利低波动100调出；但红利低波动（H30269）又纳入兴业、光大、浙商、贵阳银行，本轮银行股四进四出。',
      interpretation: '四家调出的银行原来合计占指数 7.99%，其中国有大行占 6.06%。银行样本仍是 25 只，可确认换了哪类银行；至于银行整体有没有减配，还要看调仓后总权重。',
      sources: [['000015', '拟生效样本表', '上证红利名单'], ['H30269', '拟生效样本表', '红利低波动名单'], ['930955', '拟生效样本表', '低波动100名单'], ['H30269', '中证新版编制方案', '低波动新规']],
    },
    {
      title: '质量与低波分歧：茅台、安图生物方向相反',
      fact: '贵州茅台和安图生物，同期被中证红利质量（931468）纳入，却被中证红利低波动100（930955）调出。央企红利也有自己的方向，纳入的是华能国际、华电国际和国投电力等。',
      interpretation: '这两个反向案例的用处，是提醒我别拿一只红利指数的涨跌代表全部红利。若医药和高盈利消费走强、部分银行走弱，先把红利质量和红利低波100的相对涨跌拆开看，再回头看权重是否真押在这些行业。茅台一只股票的进出不是交易信号。',
      sources: [['931468', '拟生效样本表', '红利质量名单'], ['930955', '拟生效样本表', '低波动100名单'], ['000825', '拟生效样本表', '央企红利名单']],
    },
    {
      title: '港股：同名低波策略，换股幅度差得很大',
      fact: '中证港股通红利低波（932596）拟进出各 22 只，其中银行股调出 10 只、调入 0 只；国证版（987016）各进出 5 只，调出农业银行和中银香港。两版共同纳入国泰航空，海螺水泥方向相反。',
      interpretation: '中证版调掉的 10 家银行，基准日合计占 41.26%，生效后名单只剩招商银行。国证版调掉的两家原权重合计 6.28%。这是两条同类策略在原敞口上的明显区别，不把它当作调仓后权重降幅。',
      sources: [['932596', '拟生效样本表', '中证本轮名单'], ['987016', '国证官方调整名单', '国证本轮名单']],
      history: { code: '987016', effectiveOn: '2025-12-15', label: '国证 2025 年 12 月调样表' },
    },
  ],
};

export default function DividendRebalanceBrief({ report }) {
  const brief = december2026;
  // A new or updated batch needs a fresh editorial review.
  if (report.batch !== brief.batch || report.checkedOn !== brief.checkedOn) return null;
  const byCode = new Map(report.indices.map(index => [index.code, index]));

  return (
    <section className="dividend-brief" aria-labelledby="dividend-brief-heading">
      <header>
        <h3 id="dividend-brief-heading">重点红利调仓解读</h3>
        <p className="dividend-meta">2026 年 12 月批次 · 生效日 <time dateTime={brief.effectiveOn}>{brief.effectiveOn}</time> · 名单核对于 <time dateTime={brief.checkedOn}>{brief.checkedOn}</time></p>
        <p className="dividend-brief-lead"><strong>一句话：</strong>{brief.takeaway}</p>
      </header>
      <DividendWeightEvidence report={report} />
      <div className="dividend-brief-grid">
        {brief.findings.map(({ title, fact, interpretation, sources, history }) => {
          const links = sources.flatMap(([code, sourceLabel, label]) => {
            const source = byCode.get(code)?.sources.find(item => item.label === sourceLabel);
            return source ? [{ label, url: source.url }] : [];
          });
          if (history) {
            const event = archive.find(item => item.code === history.code && item.effectiveOn === history.effectiveOn && item.kind === 'rebalance');
            if (event?.sources[0]) links.push({ label: history.label, url: event.sources[0].url });
          }
          return (
            <article key={title}>
              <h4>{title}</h4>
              <p>{fact}</p>
              <p><strong>观点：</strong>{interpretation}</p>
              {!!links.length && <details>
                <summary>核对名单与规则</summary>
                <div className="dividend-sources">
                  {links.map(({ label, url }) => <a key={url} href={url} target="_blank" rel="noreferrer">{label}</a>)}
                </div>
              </details>}
            </article>
          );
        })}
      </div>
      <p className="dividend-meta dividend-brief-note">名单含拟生效记录，重点指数另列已核对的官方权重。样本与权重变化不等于跟踪资金流入流出，也不是涨跌判断。</p>
    </section>
  );
}
