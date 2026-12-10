import { useTheme } from '../ThemeContext';
import { useEffect, useMemo, useRef, useState } from 'react';
import * as echarts from 'echarts';

const PERIODS = [
  { id: 'day', label: '日', windows: { half: 120, year: 250 } },
  { id: 'week', label: '周', windows: { half: 26, year: 52 } },
  { id: 'month', label: '月', windows: { half: 6, year: 12 } },
];
const RANGES = [
  { id: 'half', label: '近半年' },
  { id: 'year', label: '近一年' },
  { id: 'all', label: '全部' },
];

function formatYiYuan(value) {
  return `${(Number(value) / 1e8).toFixed(0)} 亿`;
}

function groupCandles(points, period) {
  const daily = points.map((point, index) => {
    const close = Number(point.value);
    const open = index === 0 ? close : Number(points[index - 1].value);
    return { date: point.date, open, close, low: Math.min(open, close), high: Math.max(open, close) };
  });
  if (period === 'day') return daily.map((candle) => ({ ...candle, label: candle.date }));

  const groups = new Map();
  for (const candle of daily) {
    let label;
    if (period === 'month') {
      label = candle.date.slice(0, 7);
    } else {
      const monday = new Date(`${candle.date}T00:00:00Z`);
      monday.setUTCDate(monday.getUTCDate() - ((monday.getUTCDay() + 6) % 7));
      label = monday.toISOString().slice(0, 10);
    }
    const existing = groups.get(label);
    if (!existing) {
      groups.set(label, { ...candle, label });
    } else {
      existing.close = candle.close;
      existing.low = Math.min(existing.low, candle.low);
      existing.high = Math.max(existing.high, candle.high);
    }
  }
  return [...groups.values()];
}

export default function MarginBalanceTrend({ history = [] }) {
  const { theme } = useTheme();
  const host = useRef(null);
  const [period, setPeriod] = useState('day');
  const [range, setRange] = useState('half');
  const points = useMemo(
    () => history
      .filter((item) => item.date && Number.isFinite(Number(item.value)))
      .slice()
      .sort((a, b) => a.date.localeCompare(b.date)),
    [history],
  );
  const candles = useMemo(() => groupCandles(points, period), [points, period]);

  useEffect(() => {
    if (!host.current || candles.length < 2) return undefined;
    const selectedPeriod = PERIODS.find((item) => item.id === period);
    const visible = range === 'all'
      ? candles.length
      : Math.min(selectedPeriod?.windows?.[range] || candles.length, candles.length);
    const start = Math.max(0, 100 - (visible / candles.length) * 100);
    const candleData = candles.map(({ open, close, low, high }) => [open, close, low, high]);
    const light = theme === 'light';
    const muted = light ? '#4c6079' : '#9ba9be';
    const chart = echarts.init(host.current);
    chart.setOption({
      animation: false,
      grid: { left: 72, right: 20, top: 20, bottom: 34 },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'cross' },
        formatter: (items) => {
          const candle = items?.[0]?.data;
          if (!candle) return '';
          const [open, close, low, high] = candle;
          return [
            items[0].axisValue,
            `开盘（前收余额）: ${formatYiYuan(open)}`,
            `收盘（当期余额）: ${formatYiYuan(close)}`,
            `区间低位: ${formatYiYuan(low)}`,
            `区间高位: ${formatYiYuan(high)}`,
          ].join('<br/>');
        },
      },
      xAxis: {
        type: 'category',
        data: candles.map((candle) => candle.label),
        boundaryGap: true,
        axisLine: { lineStyle: { color: light ? '#bcc9d9' : 'rgba(255,255,255,.16)' } },
        axisLabel: { color: muted, hideOverlap: true },
      },
      yAxis: {
        scale: true,
        splitNumber: 4,
        axisLabel: { color: muted, formatter: (value) => `${(value / 1e12).toFixed(2)} 万亿` },
        splitLine: { lineStyle: { color: light ? '#d5deea' : 'rgba(255,255,255,.07)' } },
      },
      dataZoom: [
        { type: 'inside', start, end: 100 },
        { type: 'slider', start, end: 100, height: 16, bottom: 2, borderColor: 'transparent', fillerColor: 'rgba(240,185,11,.16)', textStyle: { color: muted } },
      ],
      series: [{
        name: '两融余额',
        type: 'candlestick',
        data: candleData,
        itemStyle: {
          color: '#f6465d',
          color0: '#00d26a',
          borderColor: '#f6465d',
          borderColor0: '#00d26a',
        },
      }],
    });

    const resize = () => chart.resize();
    window.addEventListener('resize', resize);
    return () => {
      window.removeEventListener('resize', resize);
      chart.dispose();
    };
  }, [candles, period, range, theme]);

  if (points.length < 2) {
    return <p className="margin-trend-empty">两融历史趋势将在抓取到至少两个交易日数据后显示。</p>;
  }

  const change = candles[candles.length - 1].close - candles[0].open;
  return (
    <section className="margin-trend" aria-label="两融余额K线图">
      <div className="margin-trend-head">
        <div>
          <h3>两融余额 K 线</h3>
          <p>最近 {points.length} 个交易日 · {period === 'day' ? '日余额' : period === 'week' ? '按周聚合' : '按月聚合'}</p>
        </div>
        <strong className={change >= 0 ? 'positive' : 'negative'}>
          区间 {change >= 0 ? '+' : ''}{formatYiYuan(change)}
        </strong>
      </div>
      <div className="margin-trend-toolbar" role="group" aria-label="K线周期">
        {PERIODS.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={period === item.id}
            className={period === item.id ? 'active' : ''}
            onClick={() => {
              setPeriod(item.id);
              setRange(item.id === 'month' ? 'all' : 'half');
            }}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className="margin-trend-toolbar margin-trend-range" role="group" aria-label="查看历史范围">
        {RANGES.map((item) => (
          <button
            key={item.id}
            type="button"
            aria-pressed={range === item.id}
            className={range === item.id ? 'active' : ''}
            onClick={() => setRange(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div ref={host} className="margin-trend-chart" role="img" aria-label={`两融余额从 ${points[0].date} 到 ${points[points.length - 1].date} 的${period === 'day' ? '日' : period === 'week' ? '周' : '月'}K线`} />
      <p className="margin-trend-foot">开盘取前一日余额；收盘取当日余额。周/月线的高低为周期内每日余额极值，不含盘中价格。</p>
    </section>
  );
}
