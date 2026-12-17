import { useEffect, useMemo, useRef, useState } from 'react';
import { init, use } from 'echarts/core';
import { LineChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent, MarkLineComponent, MarkPointComponent } from 'echarts/components';
import { CanvasRenderer } from 'echarts/renderers';
import { useTheme } from '../ThemeContext';
import history from '../data/fedPolicyHistory.json';
import { eventMarkers, fedPolicyEvents } from '../data/fedPolicyEvents.js';
import { bpsLabel, changesFromPolicy, clipPolicy, pct, rateLabel, startForPeriod } from './fedPolicyModel.js';
import '../styles/fedPolicyHistory.css';

use([LineChart, GridComponent, LegendComponent, TooltipComponent, MarkLineComponent, MarkPointComponent, CanvasRenderer]);

const seriesByKind = { hike: '加息', cut: '降息', range: '区间调整' };
const periods = [[3, '近 3 年'], [10, '近 10 年'], [0, '全部']];
const changes = changesFromPolicy(history.policy);
const latest = changes.at(-1);
const effective = history.effective_monthly.at(-1);

function FedRateChart({ start, events, activeId, onSelect }) {
  const ref = useRef(null);
  const chartRef = useRef(null);
  const { theme } = useTheme();
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const style = getComputedStyle(el);
    const color = style.getPropertyValue('--text-secondary').trim() || (theme === 'light' ? '#334155' : '#cbd5e1');
    const policyColor = theme === 'light' ? '#1d4ed8' : '#93c5fd';
    const actualColor = theme === 'light' ? '#9a3412' : '#fdba74';
    const chart = init(el, theme === 'dark' ? 'dark' : undefined);
    chartRef.current = chart;
    chart.on('click', params => { if (params.componentType === 'markPoint') onSelect(params.name); });
    const points = clipPolicy(history.policy, start, history.policy_through);
    const common = { type: 'line', showSymbol: false, animation: false, connectNulls: false };
    const step = { ...common, step: 'end', itemStyle: { color: policyColor } };
    chart.setOption({
      backgroundColor: 'transparent',
      textStyle: { color },
      grid: { top: 62, bottom: 35, left: 54, right: 18 },
      legend: { top: 3, textStyle: { color } },
      tooltip: {
        trigger: 'axis', confine: true,
        axisPointer: { type: 'line' },
        valueFormatter: value => pct(Math.round(Number(value) * 10000) / 100),
      },
      xAxis: { type: 'time', axisLabel: { color, hideOverlap: true } },
      yAxis: { type: 'value', min: 0, axisLabel: { color, formatter: '{value}%' } },
      series: [
        { ...step, id: 'fed-policy-target', name: '目标利率 / 区间下限', lineStyle: { width: 2 },
          data: points.map(([d, lo]) => [d, lo / 100]) },
        { ...step, name: '区间上限', lineStyle: { type: 'dashed', width: 1.5 },
          data: points.filter(([d]) => d >= '2008-12-16').map(([d, , hi]) => [d, hi / 100]) },
        { ...common, name: '实际利率（月均）', itemStyle: { color: actualColor },
          lineStyle: { width: 1.4 }, data: history.effective_monthly
            .filter(([d]) => !start || d >= start).map(([d, bp]) => [d, bp / 100]) },
      ],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(el);
    return () => { observer.disconnect(); chart.dispose(); chartRef.current = null; };
  }, [start, theme, onSelect]);
  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    const palette = theme === 'light'
      ? { market: '#854d0e', bank: '#6d28d9', health: '#0e7490', inflation: '#9f1239' }
      : { market: '#a16207', bank: '#7c3aed', health: '#04748a', inflation: '#be123c' };
    const active = events.find(event => event.id === activeId);
    chart.setOption({ series: [{
      id: 'fed-policy-target',
      markLine: {
        silent: true, symbol: 'none', label: { show: false },
        lineStyle: { color: active ? palette[active.kind] : undefined, type: 'dotted', width: 1.5 },
        data: active ? [{ xAxis: active.date }] : [],
      },
      markPoint: {
        symbol: 'circle', animation: false,
        tooltip: { trigger: 'item', formatter: ({ name }) => {
          const event = events.find(item => item.id === name);
          return event ? event.date + ' · ' + event.title : '';
        } },
        label: { show: true, color: '#fff', fontSize: 11, fontWeight: 700,
          formatter: ({ data }) => String(data.value) },
        data: events.map(event => ({
          name: event.id, value: event.number, coord: [event.date, event.rate],
          symbolSize: event.id === activeId ? 25 : 20,
          itemStyle: { color: palette[event.kind],
            borderColor: theme === 'light' ? '#fff' : '#e2e8f0', borderWidth: event.id === activeId ? 2 : 1 },
        })),
      },
    }] });
  }, [events, activeId, start, theme]);

  return <div ref={ref} className="fed-policy-chart" role="img" aria-label="联邦基金目标利率和实际月均利率走势图" />;
}

export default function FedPolicyHistory() {
  const [years, setYears] = useState(10);
  const [eventId, setEventId] = useState('covid');
  const [filter, setFilter] = useState('all');
  const [expanded, setExpanded] = useState(false);
  const start = startForPeriod(history.policy_through, years);
  const events = useMemo(() => eventMarkers(fedPolicyEvents, history.policy, start, history.policy_through), [start]);
  const activeEvent = events.find(event => event.id === eventId) || events.at(-1);
  const relatedChanges = changes.filter(row => activeEvent?.changes.includes(row.date));
  const relatedDays = new Set(relatedChanges.map(row => row.date));
  const selected = useMemo(() => changes.filter(row =>
    (!start || row.date >= start) && (filter === 'all' || row.direction === filter)
  ).reverse(), [start, filter]);
  const rows = expanded ? selected : selected.slice(0, 8);

  return (
    <section id="sec-fed-policy" className="fed-policy-card" aria-labelledby="fed-policy-title">
      <header className="fed-policy-head">
        <div>
          <h3 id="fed-policy-title">美联储加息与降息历史</h3>
          <p>上方看利率走到了哪，下方查每次调了多少。</p>
        </div>
        <div className="fed-controls" role="group" aria-label="查看时段">
          {periods.map(([value, label]) =>
            <button type="button" key={value} aria-pressed={years === value}
              onClick={() => { setYears(value); setExpanded(false); }}>{label}</button>
          )}
        </div>
      </header>
      <div className="fed-metrics">
        <div><small>当前政策目标</small><strong>{rateLabel(latest.lo, latest.hi)}</strong>
          <span>政策数据截至 {history.policy_through}</span></div>
        <div><small>最近一次调整</small><strong>{seriesByKind[latest.direction]} {bpsLabel(latest.moves)}</strong>
          <span>{latest.date} 生效</span></div>
        <div><small>实际联邦基金利率 · 月均</small><strong>{pct(effective[1])}</strong>
          <span>{effective[0].slice(0, 7)} 数据</span></div>
      </div>

      <FedRateChart start={start} events={events} activeId={activeEvent?.id} onSelect={setEventId} />
      <section className="fed-events" aria-labelledby="fed-event-title">
        <div className="fed-event-head">
          <h4 id="fed-event-title">重大历史事件</h4>
          <span className="fed-event-help">编号对应图上的事件日期。下方另列调息生效日，不把先后当因果。</span>
        </div>
        {events.length ? (
          <>
            <div className="fed-event-grid" role="group" aria-label="选择重大历史事件">
              {events.map(event => (
                <button key={event.id} type="button" className="fed-event-button"
                  aria-pressed={event.id === activeEvent?.id} onClick={() => setEventId(event.id)}>
                  <span className={'fed-event-pill ' + event.kind} aria-hidden="true">{event.number}</span>
                  <span><strong>{event.title}</strong><small>{event.date} · {event.label}</small></span>
                </button>
              ))}
            </div>
            {activeEvent && <div className="fed-event-detail" aria-live="polite">
              <strong>{activeEvent.title}</strong>
              <p>{activeEvent.note}</p>
              <ul aria-label="同期调息生效日">
                {relatedChanges.map(row => <li key={row.date}>
                  {row.date} 生效 · {seriesByKind[row.direction]} {bpsLabel(row.moves)} · {rateLabel(row.lo, row.hi)}
                </li>)}
              </ul>
              <div className="fed-event-sources">来源：{activeEvent.sources.map(([label, url], i) =>
                <span key={url}>{i > 0 && ' / '}<a href={url} target="_blank" rel="noreferrer">{label}</a></span>)}
              </div>
            </div>}
          </>
        ) : <p className="fed-event-help">这个时段没有选入的重大事件。切到「近 10 年」看疫情，或切到「全部」看更早的事件。</p>}
      </section>
      <div className="fed-policy-head fed-history-head">
        <div><h4>调息记录</h4><p>当前筛选共 {selected.length} 次；未调息的会议不列入。</p></div>
        <label>方向 <select value={filter} onChange={e => { setFilter(e.target.value); setExpanded(false); }}>
          <option value="all">全部调整</option>
          <option value="hike">只看加息</option>
          <option value="cut">只看降息</option>
        </select></label>
      </div>
      <div className="fed-table-scroll">
        <table>
          <thead><tr><th scope="col">生效日（美国日期）</th><th scope="col">调整</th>
            <th scope="col">幅度</th><th scope="col">调整前</th><th scope="col">调整后</th></tr></thead>
          <tbody>{rows.length ? rows.map(row => <tr key={row.date} className={relatedDays.has(row.date) ? 'event-related' : undefined}>
            <td>{row.date}{relatedDays.has(row.date) && <span className="fed-related">同期</span>}</td><td><span className={'fed-badge ' + row.direction}>{seriesByKind[row.direction]}</span></td>
            <td>{bpsLabel(row.moves)}</td><td>{rateLabel(row.oldLo, row.oldHi)}</td><td>{rateLabel(row.lo, row.hi)}</td>
          </tr>) : <tr><td colSpan={5}>所选时段内没有这类调整。</td></tr>}</tbody>
        </table>
      </div>
      {selected.length > 8 && <button className="fed-more" type="button" aria-expanded={expanded}
        onClick={() => setExpanded(!expanded)}>{expanded ? '收起历史记录' : '查看全部 ' + selected.length + ' 次调整'}</button>}
      <p className="fed-note">目标利率自 1982 年 9 月起，1994 年前为历史重建；2008 年 12 月 16 日起改用目标区间。
        实际利率是市场成交利率的月均值，自 1954 年 7 月起，不是政策区间的中点。上下限变幅不同时同时列出范围。
        来源：<a href="https://fred.stlouisfed.org/series/DFEDTAR" target="_blank" rel="noreferrer">历史目标</a>
        {' / '}<a href="https://www.federalreserve.gov/monetarypolicy/openmarket.htm" target="_blank" rel="noreferrer">联储调息记录</a>
        {' / '}<a href="https://fred.stlouisfed.org/series/FEDFUNDS" target="_blank" rel="noreferrer">实际利率</a>。
      </p>
    </section>
  );
}
