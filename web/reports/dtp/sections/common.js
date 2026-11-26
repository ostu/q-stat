// Shared helpers for the DTP sections.
import { h } from '../../../components/core.js';

export function card({ title, sub, source, tools, body, note, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    source ? h('div', { class: 'qs-card__sub', 'data-testid': 'source-label', style: { marginTop: '-4px', marginBottom: '6px' } }, source) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });

/** Source + period label shown under every chart title. kind: mvd | cards | cards_region | grid */
export function src(ctx, kind, extra = '') {
  const { i18n } = ctx;
  return i18n.t('src_' + kind) + (extra ? ' · ' + extra : '');
}

export const CTYPES = ['collision', 'pedestrian', 'obstacle', 'overturn', 'parked_vehicle', 'passenger_fall', 'run_off_road', 'cyclist', 'animal', 'other'];
export const ROLES = ['driver', 'passenger', 'pedestrian', 'cyclist', 'other'];
export const LIGHTS = ['day', 'twilight', 'dark_lit', 'dark_unlit', 'dark_off', 'unknown'];
export const SURFACES = ['dry', 'wet', 'snow_ice', 'treated', 'other', 'unknown'];
export const WEATHERS = ['clear', 'overcast', 'rain', 'snow', 'fog', 'wind', 'extreme_temp', 'other', 'unknown'];
export const SETTLE = ['in', 'out', 'unknown'];
export const ROADS = ['federal', 'regional', 'local', 'private', 'other', 'not_specified'];
export const PALETTE = ['#1f5fbf', '#d55e00', '#009e73', '#cc79a7', '#e69f00', '#56b4e9', '#8c564b', '#7f7f7f', '#bcbd22', '#17becf'];

/** value from a protected table: null = suppressed (<10 or secondary), number otherwise */
export const pv = (table, key) => (table ? (table[String(key)] ?? null) : null);

export function sumKnown(arr) {
  let s = 0, hidden = false;
  for (const v of arr) { if (v == null) hidden = true; else s += v; }
  return { s, hidden };
}

export function yearOptions(ctx, withPeriod = true) {
  const { i18n, model } = ctx;
  const out = model.years.map((y) => [String(y), String(y)]);
  return withPeriod ? [['', i18n.t('whole_period_years')], ...out] : out;
}

export function fdOptions(ctx) {
  const { i18n, model } = ctx;
  const fds = [...new Set(model.units.filter((u) => u.federal_district).map((u) => u.federal_district))];
  return [['all', i18n.t('all_fd')], ...fds.map((f) => [f, i18n.lang === 'ru' ? f : (model.units.find((u) => u.federal_district === f)?.federal_district_en || f)])];
}

export function quantileBreaks(values, k = 6) {
  const v = values.filter((x) => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return [];
  const out = [];
  for (let i = 1; i < k; i++) out.push(v[Math.floor((v.length - 1) * i / k)]);
  return [...new Set(out)];
}

export function piecewise(breaks, colors, fmt) {
  const pieces = [];
  for (let i = 0; i <= breaks.length; i++) {
    const lo = i === 0 ? null : breaks[i - 1], hi = i === breaks.length ? null : breaks[i];
    pieces.push({ ...(lo != null ? { gte: lo } : {}), ...(hi != null ? { lt: hi } : {}), color: colors[Math.min(i, colors.length - 1)],
      label: lo == null ? `< ${fmt(hi)}` : hi == null ? `≥ ${fmt(lo)}` : `${fmt(lo)} – ${fmt(hi)}` });
  }
  return pieces;
}

/** unit-level protected profile (whole period) or null if the unit has no row */
export const regRow = (ctx, table, uid) => ctx.model.regional[table]?.[uid] || null;

/** crashes in a card year (comparable geography) from the protected month table; null if any month is hidden */
export function yearTotal(model, y) {
  const row = model.national.month[String(y)];
  if (!row) return null;
  let s = 0;
  for (let m = 1; m <= 12; m++) { const v = pv(row, m); if (v == null) return null; s += v; }
  return s;
}

/** sum of yearTotal over years; null if any year is unknown */
export function periodTotal(model, years) {
  let s = 0;
  for (const y of years) { const t = yearTotal(model, y); if (t == null) return null; s += t; }
  return s;
}

/** legend that wraps instead of paging (small panels) */
export const wrapLegend = (tk) => ({ top: 0, type: 'plain', itemGap: 8, itemWidth: 14, itemHeight: 9, textStyle: { fontSize: 11, color: tk.text2 } });
