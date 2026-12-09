export default function MetricVerdict({ reading, fallback, detailPrefix = '' }) {
  if (!reading) return fallback ? <p className="metric-verdict-neutral">{fallback}</p> : null;
  return (
    <p className={`metric-verdict metric-verdict-${reading.tone}`}>
      {reading.text}{reading.detail && ` · ${detailPrefix}${reading.detail}`}
    </p>
  );
}
