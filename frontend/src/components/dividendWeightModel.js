const pct = (value) => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 100;
const isoDay = (day) => /^\d{4}-\d{2}-\d{2}$/.test(day ?? '');

export const formatWeight = (value) => pct(value) ? `${value.toFixed(2)}%` : '待核对';

export function weightComparison(row, effectiveOn) {
  const baseline = pct(row.before) && isoDay(row.beforeOn) && row.beforeOn < effectiveOn && row.sourceBefore;
  const comparable = Boolean(baseline && row.sourceAfter && pct(row.after) &&
    isoDay(row.afterOn) && row.afterOn >= effectiveOn);
  return {
    before: baseline ? row.before : null,
    after: comparable ? row.after : null,
    removedWeight: baseline && pct(row.removedWeight) && row.removedWeight <= row.before ? row.removedWeight : null,
    change: comparable ? Math.round((row.after - row.before) * 1000) / 1000 : null,
  };
}
