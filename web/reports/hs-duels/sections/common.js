// Shared helpers for the hs-duels sections: cards, sample-size rules (H7), forest plots, entity names.
import { h } from '../../../components/core.js';

export function card({ title, sub, source, tools, body, note, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    source ? h('div', { class: 'qs-card__sub', 'data-testid': 'source-label', style: { marginTop: '-4px', marginBottom: '6px' } }, source) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

export const chartBox = (cls = '', attrs = {}) => h('div', { class: `qs-chart ${cls}`, ...attrs });

/** "Source · subset · patch" line under every chart title. */
export function src(ctx, subsetKey, { wholePeriod = false } = {}) {
  const { i18n } = ctx;
  const patch = wholePeriod ? i18n.t('whole_period_all_patches') : ctx.patchLabel();
  return [i18n.t('src_s2'), i18n.t('subset_' + subsetKey), patch].join(' · ');
}

/** Sample-size class of a cell: hidden (< min_show), small (< min_solid) or solid. */
export function sizeClass(ctx, n) {
  const { min_show: a, min_solid: b } = ctx.model.meta.thresholds;
  return n < a ? 'hidden' : n < b ? 'small' : 'solid';
}

/** Win-rate text for a Wilson cell [k, n, p, lo, hi] following H7. */
export function wrText(ctx, c, { ci = true } = {}) {
  const { i18n } = ctx;
  if (!c) return h('span', { class: 'qs-na' }, i18n.t('na'));
  const sc = sizeClass(ctx, c[1]);
  if (sc === 'hidden') return h('span', { class: 'qs-na', title: i18n.t('hidden_tip') }, i18n.t('n_only', { n: i18n.num(c[1]) }));
  const txt = i18n.pct(c[2], 1) + (ci ? ` [${i18n.pct(c[3], 1)}; ${i18n.pct(c[4], 1)}]` : '');
  return sc === 'small' ? h('span', {}, txt, ' ', h('span', { class: 'qs-flag', title: i18n.t('small_tip') }, i18n.t('small_sample'))) : txt;
}

/** Entity (class / special hero) name. */
export function ent(ctx, id) {
  const e = ctx.model.meta.entities[id];
  return e ? e[ctx.i18n.lang] : id;
}
export function dname(ctx, kind, id) {
  const d = ctx.model.meta.dict[kind]?.[id];
  return d ? d[ctx.i18n.lang] : id;
}
export const isSpecial = (ctx, id) => ctx.model.meta.entities[id]?.kind === 'special';

export const PALETTE = { class: '#1f5fbf', special: '#d55e00', theory: '#7f7f7f', theory2: '#009e73', warn: '#e69f00' };

/**
 * Forest plot: point estimate + interval per category, categories with n < min_show are left out
 * and listed in the returned note. items: [{id, label, value, lo, hi, n, special}]
 */
export function forest(ctx, el, items, { xMin = 0, xMax = 1, ref, refLabel, fmt, aria, unit = 'fights' }) {
  const { i18n, host } = ctx;
  const shown = items.filter((it) => sizeClass(ctx, it.n) !== 'hidden' && it.value != null)
    .sort((a, b) => a.n - b.n);
  const hidden = items.filter((it) => !shown.includes(it));
  el.style.height = Math.max(160, 40 + shown.length * 26) + 'px';
  el.setAttribute('data-shown', String(shown.length));
  host.mount(el, (tk) => ({
    grid: { left: 8, right: 8, top: 16, bottom: 8, containLabel: true },
    tooltip: { trigger: 'item', formatter: (p) => {
      const it = shown[p.dataIndex];
      return `<b>${it.label}</b><br>${fmt(it.value)} [${fmt(it.lo)}; ${fmt(it.hi)}]<br>${i18n.t('n_' + unit, { n: i18n.num(it.n) })}` +
        (sizeClass(ctx, it.n) === 'small' ? `<br>${i18n.t('small_sample')}` : '');
    } },
    xAxis: { type: 'value', min: xMin, max: xMax, axisLabel: { formatter: fmt } },
    // sample sizes on a right-hand category axis, so they never overlap points or intervals
    yAxis: [{ type: 'category', data: shown.map((it) => it.label), axisLabel: { width: 170, overflow: 'truncate' } },
      { type: 'category', position: 'right', data: shown.map((it) => 'n=' + i18n.num(it.n)), axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: tk.muted, fontSize: 10 } }],
    series: [
      { type: 'custom', renderItem: (params, api) => {
        const y = api.coord([0, api.value(0)])[1];
        const x1 = api.coord([api.value(1), 0])[0], x2 = api.coord([api.value(2), 0])[0];
        return { type: 'line', shape: { x1, y1: y, x2, y2: y }, style: { stroke: tk.text2, lineWidth: 1.5 } };
      }, data: shown.map((it, i) => [i, it.lo, it.hi]), encode: { x: [1, 2], y: 0 }, silent: true, z: 1 },
      { type: 'scatter', symbolSize: 9, z: 2,
        data: shown.map((it) => ({ value: [it.value, it.label],
          itemStyle: { color: it.special ? PALETTE.special : tk.accent, opacity: sizeClass(ctx, it.n) === 'small' ? 0.45 : 1 } })),
        markLine: ref == null ? undefined : { symbol: 'none', silent: true, lineStyle: { color: tk.muted, type: 'dashed' },
          label: { formatter: refLabel || '', color: tk.muted, fontSize: 10 }, data: [{ xAxis: ref }] } },
    ],
  }), { aria });
  return hidden.length ? i18n.t('hidden_categories', { k: i18n.num(hidden.length), min: ctx.model.meta.thresholds.min_show }) : '';
}

export function wilsonItems(ctx, cells, labelOf, specialOf = () => false) {
  return Object.entries(cells || {}).map(([id, c]) => ({ id, label: labelOf(id), value: c[2], lo: c[3], hi: c[4], n: c[1], special: specialOf(id) }));
}
