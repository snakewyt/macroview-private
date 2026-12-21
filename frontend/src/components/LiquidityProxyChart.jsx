import { useTheme } from '../ThemeContext';
import { useEffect, useRef, useState } from 'react';
import * as echarts from 'echarts';
import { fetchLiquidityProxy } from '../api/macroApi';

const GLOBAL = '#00897B';
const CHINA = '#F57C00';
const PERIODS = [
  { id: 'day', label: '日线', initialBars: 252 },
  { id: 'week', label: '周线', initialBars: 104 },
  { id: 'month', label: '月线', initialBars: 96 },
];

function formatChange(value) {
  if (value == null || Number.isNaN(Number(value))) return '--';
  const number = Number(value);
  return `${number > 0 ? '+' : ''}${number.toFixed(1)}%`;
}

function changeColor(value) {
  if (value == null || Number.isNaN(Number(value))) return 'var(--text-dim)';
  return Number(value) >= 0 ? 'var(--green)' : 'var(--red)';
}

function ChangeRow({ name, change }) {
  if (!change) {
    return <div className="liq-proxy-extra-row"><span>{name}</span><span>存量这次没有取到</span></div>;
  }
  return (
    <div className="liq-proxy-extra-row">
      <span>{name} · {change.date}</span>
      <span className="liq-proxy-changes">
        <span>
          近3个月 <strong style={{ color: changeColor(change.m3) }}>{formatChange(change.m3)}</strong>
          {' / '}近6个月 <strong style={{ color: changeColor(change.m6) }}>{formatChange(change.m6)}</strong>
          {' / '}近12个月 <strong style={{ color: changeColor(change.m12) }}>{formatChange(change.m12)}</strong>
        </span>
        {change.note ? <em>{change.note}</em> : null}
      </span>
    </div>
  );
}

function chartOption(points, period, observationLabel, theme) {
  const light = theme === 'light';
  const muted = light ? '#4c6079' : '#9ba9be';
  const border = light ? '#d5deea' : '#1f2a38';
  const visible = PERIODS.find((item) => item.id === period).initialBars;
  const startValue = Math.max(0, points.length - visible);
  return {
    backgroundColor: 'transparent',
    animation: false,
    legend: {
      top: 0,
      textStyle: { color: muted, fontSize: 12 },
      data: ['全球', '中国', '中国减全球'],
    },
    tooltip: {
      trigger: 'axis',
      backgroundColor: (light ? '#ffffff' : '#121a26'),
      borderColor: border,
      textStyle: { color: light ? '#1b2a3e' : '#e8edf5', fontSize: 12 },
      formatter(params) {
        const row = points[params[0]?.dataIndex];
        if (!row) return '';
        return [
          `<strong>${observationLabel} ${row.obs}</strong>`,
          `图上位置 ${row.date}（向右平移后）`,
          `全球 ${row.global_z.toFixed(2)}`,
          `中国 ${row.china_z.toFixed(2)}`,
          `中国减全球 ${row.divergence.toFixed(2)}`,
        ].join('<br/>');
      },
    },
    grid: { left: 48, right: 16, top: 36, bottom: 64 },
    xAxis: {
      type: 'category',
      data: points.map((row) => row.date),
      axisLabel: { color: muted, fontSize: 11 },
      axisLine: { lineStyle: { color: border } },
    },
    yAxis: {
      type: 'value',
      scale: true,
      axisLabel: { color: muted, fontSize: 11 },
      splitLine: { lineStyle: { color: border } },
    },
    dataZoom: [
      { type: 'inside', startValue, endValue: points.length - 1 },
      { type: 'slider', startValue, endValue: points.length - 1, height: 18, bottom: 12, borderColor: border, fillerColor: 'rgba(122,169,255,0.15)', textStyle: { color: muted } },
    ],
    series: [
      {
        name: '中国减全球',
        type: 'bar',
        data: points.map((row) => row.divergence),
        barWidth: '55%',
        itemStyle: {
          color: (item) => (item.value >= 0 ? 'rgba(38,166,154,0.45)' : 'rgba(239,83,80,0.45)'),
        },
      },
      {
        name: '全球',
        type: 'line',
        showSymbol: false,
        data: points.map((row) => row.global_z),
        lineStyle: { width: 2, color: GLOBAL },
        itemStyle: { color: GLOBAL },
        markLine: {
          silent: true,
          symbol: 'none',
          lineStyle: { color: '#4b5563', type: 'dashed' },
          data: [{ yAxis: 0 }],
          label: { show: false },
        },
      },
      {
        name: '中国',
        type: 'line',
        showSymbol: false,
        data: points.map((row) => row.china_z),
        lineStyle: { width: 2, color: CHINA },
        itemStyle: { color: CHINA },
      },
    ],
  };
}

export default function LiquidityProxyChart() {
  const { theme } = useTheme();
  const host = useRef(null);
  const [period, setPeriod] = useState('month');
  const [reports, setReports] = useState({});
  const [errors, setErrors] = useState({});
  const [retries, setRetries] = useState({});
  const retryCount = retries[period] || 0;
  const report = reports[period];
  const error = errors[period];
  const selection = PERIODS.find((item) => item.id === period);
  const points = report?.points || [];
  const observationLabel = period === 'month' ? '实际观察月' : '实际观察日';

  useEffect(() => {
    if (report || error) return undefined;
    const controller = new AbortController();
    fetchLiquidityProxy(period, controller.signal, retryCount > 0)
      .then((data) => {
        if (controller.signal.aborted) return;
        if (period !== 'month' && data?.period !== period) {
          setErrors((current) => ({ ...current, [period]: '当前后端还没提供这个周期的数据。' }));
          return;
        }
        setReports((current) => ({ ...current, [period]: data }));
      })
      .catch(() => {
        if (!controller.signal.aborted) {
          setErrors((current) => ({ ...current, [period]: '这个周期的数据暂时加载失败。' }));
        }
      });
    return () => controller.abort();
  }, [period, report, error, retryCount]);

  useEffect(() => {
    if (!host.current || !report?.points?.length) return undefined;
    const chart = echarts.init(host.current);
    chart.setOption(chartOption(report.points, period, observationLabel, theme));
    const onResize = () => chart.resize();
    window.addEventListener('resize', onResize);
    return () => {
      window.removeEventListener('resize', onResize);
      chart.dispose();
    };
  }, [report, period, observationLabel, theme]);

  const retry = () => {
    setReports(current => ({ ...current, [period]: undefined }));
    setErrors(current => ({ ...current, [period]: undefined }));
    setRetries(current => ({ ...current, [period]: (current[period] || 0) + 1 }));
  };
  const last = points[points.length - 1];
  const note = last && report.regime ? `${report.regime}。零线表示滚动历史平均。` : report?.narrative;

  return (
    <div className="liq-proxy-card">
      <div className="liq-proxy-head">
        <div>
          <div className="liq-proxy-title">
            全球 vs 中国流动性
            {report && <span className="vix-chart-source">公开数据{selection.label} · {report.transform}</span>}
          </div>
          <div className="margin-trend-toolbar" role="group" aria-label="流动性图周期">
            {PERIODS.map((item) => (
              <button key={item.id} type="button" aria-pressed={item.id === period} onClick={() => setPeriod(item.id)}>
                {item.label}
              </button>
            ))}
          </div>
          <p className="liq-proxy-note" aria-live="polite">
            {error || note || `正在计算流动性${selection.label}…`}
          </p>
          {(error || (report && !last)) && (
            <button className="action-btn" type="button" onClick={retry}>
              重试
            </button>
          )}
        </div>
        {last && <div className="liq-proxy-readout">
          <strong style={{ color: GLOBAL }}>全球 {last.global_z.toFixed(2)}</strong>
          <strong style={{ color: CHINA }}>中国 {last.china_z.toFixed(2)}</strong>
        </div>}
      </div>
      {last && (
        <>
          <p className="liq-proxy-date-hint" id="liquidity-proxy-date-hint">
            <strong>{observationLabel} <time dateTime={last.obs}>{last.obs}</time></strong>
            <span>图上位置 <time dateTime={last.date}>{last.date}</time>。向右平移只改变横轴日期，点值来自已公布的数据。看最新读数，以{observationLabel}为准。</span>
          </p>
          <div ref={host} className="liq-proxy-echart" role="img" aria-label={`全球与中国流动性标准分${selection.label}`} aria-describedby="liquidity-proxy-date-hint" />
        </>
      )}
      {report && (
      <div className="liq-proxy-extra">
        <ChangeRow name="全球央行资产存量" change={report.changes?.global} />
        <ChangeRow name="中国 M2 存量" change={report.changes?.china} />
        <div className="liq-proxy-extra-row">
          <span>增长与通胀{report.grid?.pmi_date ? ` · PMI ${report.grid.pmi_date}` : ''}{report.grid?.cpi_date ? ` · CPI ${report.grid.cpi_date}` : ''}</span>
          <strong>{report.grid?.label || '缺数据'}</strong>
        </div>
        {report.grid?.detail && <p className="liq-proxy-foot">{report.grid.detail} PMI 低于 50 算收缩，CPI 高于 3% 算通胀偏高。这格不改五因子仓位。</p>}
      </div>
      )}
      <p className="liq-proxy-foot">
        绿线是美、日、中、欧央行资产换成美元后相加，再用美元、信用利差和中国 10 年国债修正。
        橙线是中国 M2 存量，再用人民币汇率、Shibor 1 周和中国 10 年国债修正。
        这里用广义美元指数、穆迪 Baa 减 10 年美债和 Shibor 1 周作为替代数据。
        {period !== 'month' && '汇率和利率按所选周期取值。央行资产和 M2 沿用最近可用的存量；没有发布日期的月度数据按次月末计入。前移后超出历史的横轴日期为估算。'}
      </p>
    </div>
  );
}
