export function changesFromPolicy(policy) {
  return policy.slice(1).map(([date, lo, hi], i) => {
    const [, oldLo, oldHi] = policy[i];
    const moves = [lo - oldLo, hi - oldHi].sort((a, b) => a - b);
    const sum = moves[0] + moves[1];
    return { date, lo, hi, oldLo, oldHi, moves, direction: sum > 0 ? 'hike' : sum < 0 ? 'cut' : 'range' };
  });
}

export function startForPeriod(through, years) {
  if (!years) return null;
  const day = new Date(through + 'T00:00:00Z');
  const month = day.getUTCMonth();
  day.setUTCFullYear(day.getUTCFullYear() - years);
  // On leap day, keep the end of February rather than rolling into March.
  if (day.getUTCMonth() !== month) day.setUTCDate(0);
  return day.toISOString().slice(0, 10);
}

export function clipPolicy(policy, start, through) {
  if (!policy.length) return [];
  const i = start ? policy.findIndex(([day]) => day >= start) : 0;
  const tail = i === -1 ? [] : policy.slice(i);
  if (i !== 0 && (!tail.length || tail[0][0] !== start)) {
    const [ , lo, hi ] = i < 0 ? policy.at(-1) : policy[i - 1];
    tail.unshift([start, lo, hi]);
  }
  if (tail.at(-1)[0] < through) tail.push([through, ...tail.at(-1).slice(1)]);
  return tail;
}

export const pct = bp => (bp / 100).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 4, useGrouping: false }) + '%';
export const rateLabel = (lo, hi) => lo === hi ? pct(lo) : pct(lo) + '–' + pct(hi);
export const bpsLabel = ([low, high]) => {
  const signed = n => n > 0 ? '+' + n : n < 0 ? '−' + Math.abs(n) : '0';
  return signed(low) + (low === high ? '' : ' 至 ' + signed(high)) + ' bp';
};
