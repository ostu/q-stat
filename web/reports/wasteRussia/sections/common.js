// Shared helpers for «Отходы России». Every chart names its period, source, unit, waste category and a limitation;
// section I (all waste) and section II (ТКО) are never added together; source totals and sums of subjects are labelled apart.
import { h } from '../../../components/core.js';

export const C = { all: '#1f5fbf', tko: '#009e73', accent: '#e69f00', warn: '#d55e00', muted: '#8c8c8c', osm: '#7e57c2',
  cls: ['#7f0000', '#d7301f', '#fc8d59', '#fdcc8a', '#9ecae1', '#bdbdbd'],
  methods: { utilised: '#009e73', neutralised: '#56b4e9', placed_storage: '#e69f00', placed_burial: '#8c564b' },
  cat: { container: '#1f5fbf', centre: '#d55e00', other: '#7e57c2', unspecified: '#8c8c8c' } };

export function card({ title, sub, meta, body, note, cls = 'qs-col-12', testid, tools }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    meta ? h('div', { class: 'qs-card__sub wr-meta', 'data-testid': 'chart-meta', html: meta }) : null,
    body, note ? h('div', { class: 'qs-card__note', 'data-testid': 'chart-note', html: note }) : null);
}

/** «Период · Источник · Единица · Категория · Ограничение» — required on every visualisation */
export function metaLine(i18n, { period, source, unit, category, limit }) {
  return [[i18n.t('lbl_period'), period], [i18n.t('lbl_source'), source], [i18n.t('lbl_unit'), unit], [i18n.t('lbl_category'), category],
    [i18n.t('lbl_limit'), limit]].filter(([, v]) => v).map(([k, v]) => `<b>${k}:</b> ${v}`).join(' · ');
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col' }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', {}, r.map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null },
        c && c.html != null ? null : (c && c.t != null ? c.t : c))))))));
}

export function kpi(label, value, meta, testid, cls = 'qs-col-3') {
  return h('div', { class: `qs-card ${cls} qs-kpi`, 'data-testid': testid },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value' }, value), meta ? h('span', { class: 'qs-kpi__meta', html: meta }) : null);
}

export const mt = (i18n, t, d = 1) => (t == null ? '—' : i18n.num(t / 1e6, d));        // tonnes → million t
export const bt = (i18n, t, d = 2) => (t == null ? '—' : i18n.num(t / 1e9, d));        // tonnes → billion t
export const kt = (i18n, t, d = 1) => (t == null ? '—' : i18n.num(t / 1e3, d));        // tonnes → thousand t
export const pct = (i18n, v, d = 1) => (v == null ? '—' : i18n.pct(v, d));
export const src1 = (i18n) => i18n.t('src_s1');
export const src2 = (i18n) => i18n.t('src_s2');
export const srcF = (i18n) => i18n.t('src_fkko');
export const srcO = (i18n) => i18n.t('src_osm');
export const yearsLabel = (m) => `${m.years[0]}–${m.years[m.years.length - 1]}`;

/** quantile breaks over positive values (log-friendly), n classes */
export function quantiles(vals, n = 6) {
  const v = vals.filter((x) => x != null && x > 0).sort((a, b) => a - b);
  if (!v.length) return [];
  const out = [];
  for (let i = 1; i < n; i++) out.push(v[Math.min(v.length - 1, Math.floor((i * v.length) / n))]);
  return [...new Set(out)];
}

export function pieces(breaks, colors, fmt) {
  const edges = [0, ...breaks];
  return edges.map((lo, i) => {
    const hi = edges[i + 1];
    return hi == null ? { gte: lo, label: `≥ ${fmt(lo)}`, color: colors[Math.min(i, colors.length - 1)] }
      : { gte: lo, lt: hi, label: `${fmt(lo)} – ${fmt(hi)}`, color: colors[Math.min(i, colors.length - 1)] };
  });
}

/** choropleth of the 85 subjects; values: {unit_id: number|null}; missing territories stay «no data», never 0 */
export function choropleth(ctx, tk, values, fmt, label, legendFmt = fmt) {
  const { model, i18n } = ctx;
  const br = quantiles(Object.values(values), 6);
  const data = model.geo.features.map((f) => ({ name: f.properties.name, unit: f.properties.unit, value: values[f.properties.unit] ?? null }));
  return {
    tooltip: { trigger: 'item', formatter: (p) => (p.data ? `<b>${ctx.name(p.data.unit)}</b><br>${label}: <b>${p.data.value == null ? i18n.t('na') : fmt(p.data.value)}</b>` : '') },
    visualMap: { type: 'piecewise', pieces: pieces(br, tk.seq.slice(1), legendFmt), orient: 'horizontal', left: 'center', bottom: 0, itemWidth: 14, itemHeight: 10,
      itemGap: 6, textStyle: { color: tk.text2, fontSize: 11 }, outOfRange: { color: tk.nodata } },
    series: [{ type: 'map', map: 'wr-ru', projection: model.laea.echartsProjection, roam: true, showLegendSymbol: false, left: 4, right: 4, top: 4, bottom: 44,
      itemStyle: { areaColor: tk.nodata, borderColor: tk.surface, borderWidth: 0.4 }, emphasis: { label: { show: false }, itemStyle: { areaColor: tk.accent } },
      select: { disabled: true }, data }],
  };
}

export const LEG = { bottom: 0, type: 'plain' };
export const GRID_L = (bottom = 56) => ({ left: 8, right: 16, top: 30, bottom, containLabel: true });
export const yearItems = (m, from = null) => m.years.filter((y) => from == null || y >= from).map((y) => [String(y), String(y)]);
