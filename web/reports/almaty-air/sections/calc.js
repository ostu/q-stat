// Calculation rules of the study — the browser twin of src/almaty_air/metrics.py (same rules, same numbers; tests
// compare both). Days are integer indices from the first day of the network's data window (local civil days).
export const SEASONS = { winter: [12, 1, 2], spring: [3, 4, 5], summer: [6, 7, 8], autumn: [9, 10, 11],
  heating: [11, 12, 1, 2, 3], nonheating: [5, 6, 7, 8, 9] };
export const DAILY_T = [15, 25, 37.5, 50, 75];

const MS = 86400000;
export const parseDay = (iso) => { const [y, m, d] = iso.split('-').map(Number); return Date.UTC(y, m - 1, d); };
export const isoOf = (ms) => new Date(ms).toISOString().slice(0, 10);

/** Calendar of a network: day index -> {iso, y, m}. */
export function calendar(first, last) {
  const a = parseDay(first), n = Math.round((parseDay(last) - a) / MS) + 1;
  const iso = new Array(n), y = new Int16Array(n), m = new Int8Array(n);
  for (let i = 0; i < n; i++) { const d = new Date(a + i * MS); iso[i] = d.toISOString().slice(0, 10); y[i] = d.getUTCFullYear(); m[i] = d.getUTCMonth() + 1; }
  return { first, last, n, iso, y, m, index: (s) => Math.round((parseDay(s) - a) / MS) };
}

/** Day indices of a selection (seasons crossing the new year belong to the year of their January). */
export function selection(cal, { year = 'all', season = 'all', m1 = 1, m2 = 12 } = {}) {
  const months = new Set(season !== 'all' ? SEASONS[season] : Array.from({ length: m2 - m1 + 1 }, (_, i) => m1 + i));
  const cross = season === 'winter' || season === 'heating';
  const out = [];
  for (let i = 0; i < cal.n; i++) {
    const mo = cal.m[i];
    if (!months.has(mo)) continue;
    const label = cal.y[i] + (cross && mo >= 11 ? 1 : 0);
    if (year === 'all' || Number(year) === label) out.push(i);
  }
  return out;
}

/** value of station `k` on day i (null when not a valid day) */
export function getter(daily) {
  const st = daily.stations;
  return (k, i) => { const e = st[k]; if (!e) return null; const j = i - e[0]; return j >= 0 && j < e[1].length ? e[1][j] : null; };
}

export function percentile(vals, p) {
  if (!vals.length) return null;
  const s = Float64Array.from(vals).sort();
  if (s.length === 1) return s[0];
  const k = (s.length - 1) * p / 100, lo = Math.floor(k), hi = Math.min(lo + 1, s.length - 1);
  return s[lo] + (s[hi] - s[lo]) * (k - lo);
}
export const mean = (v) => (v.length ? v.reduce((a, b) => a + b, 0) / v.length : null);

export function summary(vals) {
  const n = vals.length;
  const o = { n_days: n, mean: mean(vals), median: percentile(vals, 50), p90: percentile(vals, 90), p95: percentile(vals, 95),
    max: n ? Math.max(...vals) : null };
  for (const t of DAILY_T) { const c = vals.filter((v) => v > t).length; o['above_' + t] = c; o['share_' + t] = n ? c / n : null; }
  return o;
}

/** comparable: >= 75 % of the selection and >= 50 % of every calendar month in it */
export function comparable(has, sel, cal, rules) {
  if (!sel.length) return [false, 0];
  let n = 0; const byM = new Map();
  for (const i of sel) {
    const k = cal.y[i] * 100 + cal.m[i]; const c = byM.get(k) || [0, 0]; c[1]++;
    if (has(i)) { c[0]++; n++; }
    byM.set(k, c);
  }
  const cov = n / sel.length;
  let ok = cov >= rules.sel_share;
  for (const [a, b] of byM.values()) if (a / b < rules.month_share) ok = false;
  return [ok, cov];
}

/** Full evaluation of a selection for one network (mirrors metrics.evaluate). descriptive: the view of a selection
 *  without a strict city value — every station with a valid day and every area with a value take part (no coverage
 *  requirement); never used for rankings, comparisons of years or the WHO annual guideline. */
export function evaluate({ daily, cal, stations, rules }, sel, { descriptive = false } = {}) {
  const get = getter(daily);
  const st = {};
  for (const s of stations) {
    let [ok, cov] = comparable((i) => get(s.key, i) != null, sel, cal, rules);
    if (descriptive) ok = sel.some((i) => get(s.key, i) != null);
    const vals = []; for (const i of sel) { const v = get(s.key, i); if (v != null) vals.push(v); }
    st[s.key] = { comparable: ok, coverage: cov, ...summary(vals) };
  }
  const byD = new Map();
  for (const s of stations) if (st[s.key].comparable) { if (!byD.has(s.district)) byD.set(s.district, []); byD.get(s.district).push(s.key); }
  const dseries = {}; const districts = {};
  for (const d of [...byD.keys()].sort()) {
    const ks = byD.get(d); const ser = new Map();
    for (const i of sel) { let sum = 0, c = 0; for (const k of ks) { const v = get(k, i); if (v != null) { sum += v; c++; } } if (c) ser.set(i, [sum / c, c]); }
    dseries[d] = ser;
    let [ok, cov] = comparable((i) => ser.has(i), sel, cal, rules);
    ok = ok || (descriptive && ser.size > 0);
    districts[d] = { comparable: ok, coverage: cov, stations: ks.length, ...summary(sel.filter((i) => ser.has(i)).map((i) => ser.get(i)[0])) };
  }
  const need = Object.keys(dseries).length ? Math.ceil(Object.keys(dseries).length / 2) : 1;
  const cs = new Map();
  for (const i of sel) {
    let sum = 0, c = 0; for (const d in dseries) { const v = dseries[d].get(i); if (v) { sum += v[0]; c++; } }
    if (c >= need) cs.set(i, [sum / c, c]);
  }
  let [cok, ccov] = comparable((i) => cs.has(i), sel, cal, rules);
  cok = cok || (descriptive && cs.size > 0);
  const comp = Object.values(st).filter((x) => x.comparable).length;
  const city = { comparable: cok, coverage: ccov, stations: comp, districts: Object.keys(dseries).length,
    ...summary(sel.filter((i) => cs.has(i)).map((i) => cs.get(i)[0])) };
  return { stations: st, districts, city, dseries, cseries: cs };
}

/** runs of consecutive days above a threshold; a missing day ends a run */
export function episodes(series, sel, thr, minDays = 3) {
  const runs = []; let cur = [];
  for (const i of sel) {
    const v = series.get(i); const val = v == null ? null : (Array.isArray(v) ? v[0] : v);
    if (val != null && val > thr) { if (cur.length && i - cur[cur.length - 1] !== 1) { runs.push(cur); cur = []; } cur.push(i); }
    else { if (cur.length) runs.push(cur); cur = []; }
  }
  if (cur.length) runs.push(cur);
  return runs.filter((r) => r.length >= minDays).map((r) => [r[0], r[r.length - 1], r.length]);
}

/** monthly means of a daily series (Map day -> [v, n] or number) over the selection: [{ym, mean, n}];
 *  a month has a value only with valid days on >= 75 % of its days in the selection (MONTH_VALID) */
export const MONTH_VALID = 0.75;
export const MONTH_MIN_DAYS = 7;      // an incomplete month (< 75 %) is shown, as descriptive, from >= 7 valid days
export function monthly(series, sel, cal) {
  const acc = new Map();
  for (const i of sel) {
    const ym = cal.iso[i].slice(0, 7); if (!acc.has(ym)) acc.set(ym, [0, 0, 0]);
    const a = acc.get(ym); a[2]++;
    const v = series.get(i); if (v != null) { a[0] += Array.isArray(v) ? v[0] : v; a[1]++; }
  }
  return [...acc.entries()].map(([ym, [s, n, tot]]) => ({ ym, mean: n && (n / tot >= MONTH_VALID || n >= MONTH_MIN_DAYS) ? s / n : null, n, tot }));
}

/** Station series as a Map day -> value over the selection */
export function stationSeries(daily, key, sel) {
  const get = getter(daily); const m = new Map();
  for (const i of sel) { const v = get(key, i); if (v != null) m.set(i, v); }
  return m;
}

// ---------------------------------------------------------------------------------------------- analytical build
// The public (analytical) build publishes no station x day series: results-<net>.json holds the result of a fixed grid
// of selections computed at build time with the same rules (src/almaty_air/results.py). lookup() returns it in the shape
// of evaluate(); district series are presence markers only (their daily values are not published).
export const selKey = ({ year = 'all', season = 'all', m1 = 1, m2 = 12 }) => (season !== 'all' ? `${year}|${season}|1-12` : `${year}|all|${m1}-${m2}`);
const EMPTY_CITY = { comparable: false, coverage: 0, stations: 0, districts: 0, n_days: 0, mean: null, median: null };
export function lookup(results, p, { descriptive = false } = {}) {
  const r0 = results.selections[selKey(p)];
  // no strict city value: the descriptive view (marked; never ranked or compared with full periods)
  const r = r0 && descriptive && !r0.city.comparable && r0.desc ? { ...r0.desc, descriptive: true, strictCity: r0.city } : r0;
  if (!r) return { stations: {}, districts: {}, city: { ...EMPTY_CITY }, cseries: new Map(), dseries: {}, areas: {}, pre: true, cityDaily: false };
  const dseries = {}; for (const d of Object.keys(r.districts)) dseries[d] = new Map();
  return { stations: r.stations, districts: r.districts, city: r.city, cseries: new Map((r.cseries || []).map(([i, v, n]) => [i, [v, n]])),
    dseries, areas: r.areas, pre: true, cityDaily: !!r.cseries, descriptive: !!r.descriptive };
}
/** monthly means of a precomputed area in the shape of monthly() */
export const preMonthly = (area) => (area && area.monthly ? area.monthly.map(([ym, mean, n, tot]) => ({ ym, mean, n, tot })) : []);

// ---------------------------------------------------------------------------------------------- map: descriptive values
// The twin of results.geo_values: a station's mean over its valid days in the selection, shown when it has >=
// GEO_MIN_DAYS valid days on >= GEO_MIN_OPERATING of the selection's days inside its operating period.
export const GEO_MIN_DAYS = 30;
export const GEO_MIN_OPERATING = 0.5;
const seasonLabel = (cal, i, season) => cal.y[i] + ((season === 'winter' || season === 'heating') && cal.m[i] >= 11 ? 1 : 0);
export function geoDescriptive(daily, stations, sel, cal, season = 'all') {
  const st = daily.stations; const out = {};
  for (const s of stations) {
    const e = st[s.key]; if (!e) continue;
    const vals = e[1]; let a = -1, b = -1;
    for (let j = 0; j < vals.length; j++) if (vals[j] != null) { if (a < 0) a = j; b = j; }
    if (a < 0) continue;
    const lo = e[0] + a, hi = e[0] + b;
    const op = sel.filter((i) => i >= lo && i <= hi);
    const days = op.filter((i) => vals[i - e[0]] != null);
    if (days.length < GEO_MIN_DAYS || days.length / op.length < GEO_MIN_OPERATING) continue;
    const sum = days.reduce((x, i) => x + vals[i - e[0]], 0);
    out[s.key] = [sum / days.length, days.length, days.length / op.length, days.length / sel.length, days[0], days[days.length - 1],
      new Set(days.map((i) => seasonLabel(cal, i, season))).size];
  }
  return out;
}
