// Shared helpers of «Качество воздуха в Алматы»: cards with the «Период · Источник · Единица» line, KPI tiles,
// the PM2.5 colour scale (WHO 2021 levels), the filter bar and small formatters.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { selKey, geoDescriptive } from './calc.js';

// Sequential scale (light → dark, colour-blind safe YlOrRd + purple). Period means use the annual WHO levels,
// daily values the 24-hour levels. Colour is never the only carrier: values are printed in tooltips and tables.
export const PERIOD_BINS = [5, 10, 15, 25, 35, 50];
export const DAILY_BINS = [15, 25, 37.5, 50, 75];
export const PALETTE = ['#fff7bc', '#fee391', '#fec44f', '#fe9929', '#ec7014', '#cc4c02', '#8c2d04'];
export const DAILY_PALETTE = ['#fee391', '#fec44f', '#fe9929', '#ec7014', '#cc4c02', '#7a0177'];
export const NOT_COMPARABLE = '#9aa4b2';
export const SERIES = ['#1f5fbf', '#d55e00', '#009e73', '#cc79a7', '#e69f00', '#56b4e9', '#7a5195', '#8c564b'];
export const PROVIDER_COLOR = { airgradient: '#009e73', clarity: '#1f5fbf', airkaz: '#e69f00', kazhydromet: '#cc79a7', us_embassy: '#7a5195' };

export function binColor(v, bins = PERIOD_BINS, pal = PALETTE) {
  if (v == null) return NOT_COMPARABLE;
  let i = 0; while (i < bins.length && v > bins[i]) i++;
  return pal[i];
}
export function binLabel(i18n, i, bins = PERIOD_BINS) {
  const f = (x) => i18n.num(x, x % 1 ? 1 : 0);
  if (i === 0) return `≤ ${f(bins[0])}`;
  if (i === bins.length) return `> ${f(bins[bins.length - 1])}`;
  return `${f(bins[i - 1])}–${f(bins[i])}`;
}
export function scaleLegend(i18n, bins = PERIOD_BINS, pal = PALETTE, title = '') {
  return h('div', { class: 'aq-scale', 'data-testid': 'scale-legend' }, title ? h('span', { class: 'aq-scale__title' }, title) : null,
    pal.map((c, i) => h('span', { class: 'aq-scale__item' }, h('i', { style: { background: c } }), binLabel(i18n, i, bins))),
    h('span', { class: 'aq-scale__item' }, h('i', { class: 'aq-hollow' }), i18n.t('not_comparable_short')));
}

export function card({ title, sub, meta, body, note, cls = 'qs-col-12', testid, tools }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    meta ? h('div', { class: 'qs-card__sub aq-meta', 'data-testid': 'chart-meta', html: meta }) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

/** «Период · Источник · Единица» line on every visualisation */
export function metaLine(ctx, extra = {}) {
  const { i18n } = ctx;
  const m = ctx.m;
  const parts = [[i18n.t('lbl_period'), extra.period ?? periodText(ctx)], [i18n.t('lbl_area'), extra.area],
    [i18n.t('lbl_source'), extra.source ?? i18n.t('src_' + m.net)], [i18n.t('lbl_unit'), extra.unit ?? i18n.t('unit_daily_mean')]];
  if (extra.note) parts.push([i18n.t('lbl_note'), extra.note]);
  return parts.filter(([, v]) => v).map(([k, v]) => `<b>${k}:</b> ${v}`).join(' · ');
}

export function periodText(ctx) {
  const { i18n } = ctx; const m = ctx.m;
  const y = m.year === 'all' ? i18n.t('all_years') : m.year;
  let s = m.season !== 'all' ? `${i18n.t('season_' + m.season)} ${m.year === 'all' ? '' : seasonYears(m.season, m.year)}`.trim()
    : (m.m1 === 1 && m.m2 === 12 ? y : `${monthName(i18n, m.m1)}–${monthName(i18n, m.m2)} ${m.year === 'all' ? i18n.t('all_years_short') : m.year}`);
  if (m.sel.length) s += ` (${i18n.date(m.cal.iso[m.sel[0]])} – ${i18n.date(m.cal.iso[m.sel[m.sel.length - 1]])})`;
  if (m.partial) s += ' · ' + i18n.t('partial_year');
  return s;
}
export function seasonYears(season, year) {
  return season === 'winter' || season === 'heating' ? `${Number(year) - 1}/${String(year).slice(2)}` : String(year);
}
export function monthName(i18n, m, style = 'short') {
  return new Intl.DateTimeFormat(i18n.locale, { month: style, timeZone: 'UTC' }).format(new Date(Date.UTC(2021, m - 1, 1)));
}

export function kpi(label, value, meta, testid, cls = 'qs-col-2') {
  return h('div', { class: `qs-card ${cls} qs-kpi aq-kpi`, 'data-testid': testid },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value', 'data-testid': testid + '-value' }, value),
    meta ? h('span', { class: 'qs-kpi__meta', html: meta }) : null);
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });
export const ug = (i18n, v, d = 1) => (v == null ? '—' : i18n.num(v, d));
export const pct = (i18n, v, d = 0) => (v == null ? '—' : i18n.pct(v, d));

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col', style: { cursor: 'default' } }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: r.onclick ? 'pointer' : 'default' }, onclick: r.onclick || null, 'data-key': r.key || null },
        (r.cells || r).map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null },
          c && c.html != null ? null : (c && c.node) ? c.node : (c && c.t != null ? c.t : c))))))));
}

/** The filter bar shared by the analytical sections (network, year, season / months, district, reset). */
export function filters(ctx, { district = true, months = true, station = false } = {}) {
  const { i18n, state, meta } = ctx; const m = ctx.m;
  const n = meta.networks[m.net];
  const years = [['all', i18n.t('all_years')], ...n.years.slice().reverse().map((y) => [String(y), n.full_years.includes(y) ? String(y) : `${y} (${i18n.t('partial_short')})`])];
  const seasons = ['all', 'winter', 'spring', 'summer', 'autumn', 'heating', 'nonheating'].map((s) => [s, s === 'all' ? i18n.t('season_all') : i18n.t('season_' + s)]);
  const mon = Array.from({ length: 12 }, (_, i) => [String(i + 1), monthName(i18n, i + 1, 'long')]);
  // analytical build: only the starts / ends of the precomputed month ranges
  const m1s = m.pre ? new Set(m.daily.ranges.map(([a]) => String(a))) : null, m2s = m.pre ? new Set(m.daily.ranges.map(([, b]) => String(b))) : null;
  const items = [
    select([['lowcost', i18n.t('net_lowcost')], ['reference', i18n.t('net_reference')]], m.net, (v) => state.set({ net: v, station: '', cmp: '' }), i18n.t('f_net'), { 'data-testid': 'f-net' }),
    select(years, m.year, (v) => state.set({ year: v }), i18n.t('f_year'), { 'data-testid': 'f-year' }),
    select(seasons, m.season, (v) => state.set({ season: v }), i18n.t('f_season'), { 'data-testid': 'f-season' }),
  ];
  if (months) {
    const dis = m.season !== 'all';
    items.push(select(m1s ? mon.filter(([v]) => m1s.has(v)) : mon, String(m.m1), (v) => state.set({ m1: v }), i18n.t('f_from'), { 'data-testid': 'f-m1', disabled: dis }),
      select(m2s ? mon.filter(([v]) => m2s.has(v)) : mon, String(m.m2), (v) => state.set({ m2: v }), i18n.t('f_to'), { 'data-testid': 'f-m2', disabled: dis }));
  }
  if (district) {
    items.push(select([['all', i18n.t('all_districts')], ...meta.districts.map((d) => [d.id, d[i18n.lang]])], state.get('district'),
      (v) => state.set({ district: v, station: '' }), i18n.t('f_district'), { 'data-testid': 'f-district' }));
  }
  if (station) {
    const list = ctx.stations(m.net).filter((s) => state.get('district') === 'all' || s.district === state.get('district'))
      .sort((a, b) => a.name.localeCompare(b.name, i18n.locale));
    items.push(select([['', i18n.t('all_stations')], ...list.map((s) => [s.key, `${s.name} · ${ctx.distName(s.district)}`])], state.get('station'),
      (v) => state.set({ station: v }), i18n.t('f_station'), { 'data-testid': 'f-station' }));
  }
  items.push(h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'f-reset', onclick: () => ctx.reset() }, i18n.t('reset')));
  return h('div', { class: 'qs-card qs-col-12 qs-controls aq-filters', 'data-testid': 'filters', style: { marginBottom: 0 } }, items);
}

/** Notice when the selection cannot support a comparison (few stations / incomplete year). */
export function selectionNotes(ctx) {
  const { i18n } = ctx; const m = ctx.m; const out = [];
  if (m.partial) {
    const n = ctx.meta.networks[m.net]; const y = m.year;
    const from = `${y}-01-01` > n.first ? `${y}-01-01` : n.first; const to = `${y}-12-31` < n.last ? `${y}-12-31` : n.last;
    out.push(i18n.t('note_partial', { from: i18n.date(from), to: i18n.date(to) }));
  }
  if (m.ev.descriptive) out.push(descNote(ctx));
  if (m.snapped) out.push(i18n.t('pre_months_note', { ranges: m.daily.ranges.map(([a, b]) => `${monthName(i18n, a)}–${monthName(i18n, b)}`).join(', ') }));
  // a value withheld by the disclosure rules (not merely a station without enough coverage)
  if (m.pre && ([m.ev.city, ...Object.values(m.ev.districts)].some((e) => e && e.hidden)
    || Object.values(m.ev.stations).some((e) => e && e.hidden && e.hidden_comparable))) out.push(i18n.t('pre_hidden_note'));
  if (m.net === 'reference') out.push(i18n.t('note_reference'));
  if (m.ev.city.districts < 6) out.push(i18n.t('note_few_districts', { n: m.ev.city.districts }));
  if (!m.ev.city.stations && !m.ev.descriptive) out.push(i18n.t('note_no_comparable'));
  return out.length ? h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'selection-note', html: out.join('<br>') }) : null;
}

/** The area a card shows ('all' = city and every district; otherwise the district filter or the city). */
export function scope(ctx, kind = 'filtered') {
  const { i18n, state } = ctx; const d = state.get('district');
  if (kind === 'all') return i18n.t('scope_all');
  if (kind === 'city') return i18n.t('scope_city');
  return d === 'all' ? i18n.t('scope_city') : ctx.distName(d);
}

/** Sparse selection (reference network): comparable stations in fewer than 3 districts — no district ranking and no
 *  statement about the city; the stations are named instead. Returns the list of [key, evaluation] or null. */
export function sparseStations(ctx, ev) {
  const st = Object.entries(ev.stations).filter(([, v]) => v.comparable);
  return st.length && ev.city.districts < 3 ? st : null;
}
export function stationList(ctx, st) {
  return st.map(([k, v]) => `${ctx.stationName(k)} (${ctx.distName(ctx.byKey[k].district)}${v && v.mean != null ? ', ' + ug(ctx.i18n, v.mean) : ''})`).join('; ');
}

/** Empty state: the selected area has no data — nothing of another area is drawn in its place. */
export function noData(ctx, area, testid = 'no-area-data') {
  return h('p', { class: 'aq-empty', 'data-testid': testid }, ctx.i18n.t('no_area_data', { area }));
}

/** Stations with data in the selection and their valid hourly readings (published coverage counts). */
export function selectionData(ctx) {
  const m = ctx.m; const months = new Set(m.sel.map((i) => m.cal.iso[i].slice(0, 7)));
  const st = Object.entries(m.ev.stations).filter(([, v]) => v && v.n_days);
  const obs = st.reduce((a, [k]) => a + Object.entries(ctx.byKey[k]?.months || {}).filter(([ym]) => months.has(ym)).reduce((s, [, [, nr]]) => s + nr, 0), 0);
  return { stations: st.length, obs };
}

/** The descriptive view: actual period, stations, observations, completeness and the warning. */
export function descNote(ctx) {
  const { i18n } = ctx; const m = ctx.m;
  const days = m.sel.filter((i) => m.ev.cseries.has(i));
  // dates of the city's daily values; without a published daily series, the first / last month with values
  const mon = (m.ev.areas?.city?.monthly || []).filter((x) => x[2] > 0);
  const first = days.length ? m.cal.iso[days[0]] : mon.length ? mon[0][0] + '-01' : null;
  const last = days.length ? m.cal.iso[days[days.length - 1]] : mon.length ? mon[mon.length - 1][0] + '-01' : null;
  const fmt = (iso, end) => (days.length ? i18n.date(iso) : i18n.monthYear(iso));
  const d = selectionData(ctx);
  return i18n.t('desc_note', { from: first ? fmt(first) : '—', to: last ? fmt(last) : '—', days: i18n.num(m.ev.city.n_days || 0),
    of: i18n.num(m.sel.length), cov: pct(i18n, m.ev.city.coverage), stations: i18n.num(d.stations), obs: i18n.compact(d.obs) });
}

/** Station values of the Geography map (version 1.5). Mode "desc" (default, «available observations»): a station's
 *  mean over its valid days in the selection when it has >= 30 valid days on >= 50 % of the selected days within its
 *  operating period (results.geo_values / calc.geoDescriptive). Mode "strict": the comparable stations of the strict
 *  evaluation (>= 75 % of the selection and >= 50 % of every month). Returns Map key -> {mean, n, cov, covSel, first,
 *  last, seasons, mode}. */
export function mapValues(ctx) {
  const m = ctx.m; const out = new Map();
  if (ctx.state.get('gmode') === 'strict') {
    const ev = ctx.evalSel({ year: m.year, season: m.season, m1: m.m1, m2: m.m2 });
    for (const [k, e] of Object.entries(ev.stations)) {
      if (e && e.comparable && e.mean != null) out.set(k, { mean: e.mean, n: e.n_days, cov: e.coverage, mode: 'strict' });
    }
    return out;
  }
  const geo = m.pre ? (m.daily.selections[selKey({ year: m.year, season: m.season, m1: m.m1, m2: m.m2 })]?.geo || {})
    : geoDescriptive(m.daily, ctx.stations(m.net), m.sel, m.cal, m.season);
  for (const [k, g] of Object.entries(geo)) {
    out.set(k, { mean: g[0], n: g[1], cov: g[2], covSel: g[3], first: m.cal.iso[g[4]], last: m.cal.iso[g[5]], seasons: g[6], mode: 'desc' });
  }
  return out;
}

/** sorted districts of an evaluation: comparable first by mean, then the rest */
export function rankedDistricts(ctx, ev, key = 'mean') {
  return ctx.meta.districts.map((d) => ({ id: d.id, ...(ev.districts[d.id] || { comparable: false, stations: 0 }) }))
    .sort((a, b) => (b.comparable - a.comparable) || ((a[key] ?? 1e9) - (b[key] ?? 1e9)));
}

export const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
