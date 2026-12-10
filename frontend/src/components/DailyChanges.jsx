import { useEffect, useState } from 'react';
import { fetchVixHistory } from '../api/macroApi';
import { collectDailyChanges } from './dailyChangeSignals.js';
import '../styles/dailyChanges.css';

export default function DailyChanges({ confirmations, recentEvents, snapshotDate }) {
  const [vix, setVix] = useState(null);
  useEffect(() => {
    let active = true;
    fetchVixHistory(30)
      .then(({ data, source }) => { if (active) setVix({ data, source }); })
      .catch(() => { if (active) setVix({ data: [], source: '' }); });
    return () => { active = false; };
  }, [snapshotDate]);

  const changes = collectDailyChanges({
    confirmations, recentEvents, vixRows: vix?.data, vixSource: vix?.source,
  });
  return (
    <section id="sec-daily-changes" className="daily-changes" aria-labelledby="daily-change-heading">
      <header className="daily-changes-head">
        <h2 id="daily-change-heading">今天变了什么</h2>
        <p>只列最近可核对的方向反转、风险跨线和宏观意外，按各自数据日期标明对比。</p>
      </header>
      {changes.length ? (
        <ul className="daily-changes-list">
          {changes.map(change => (
            <li key={change.id}>
              <div className="daily-changes-label">{change.category}</div>
              <h3><a href={change.href}>{change.title}<span aria-hidden="true"> ↗</span></a></h3>
              <div>{change.detail}</div>
              <p className="daily-changes-basis">{change.basis}</p>
            </li>
          ))}
        </ul>
      ) : <p className="daily-changes-empty">暂无符合条件的可核实变化。缺数据、缺同口径基准或没有跨线的指标，不列为新信号。</p>}
    </section>
  );
}
