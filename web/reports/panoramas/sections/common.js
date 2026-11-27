// Shared helpers for the panoramas sections.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';

export const COLORS = { obs: '#1f5fbf', rounded: '#e69f00', gap: '#8c8c8c', negative: '#d55e00', series: '#009e73', photo: '#56b4e9' };
export const PERIODS = { all: null, '2013-2016': ['2013-01-01', '2016-12-31'], '2017-2019': ['2017-01-01', '2019-12-31'], '2020-2023': ['2020-01-01', '2023-12-31'] };

export function card({ title, sub, source, tools, body, note, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    source ? h('div', { class: 'qs-card__sub', 'data-testid': 'source-label', style: { marginTop: '-4px', marginBottom: '6px' } }, source) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });
export const t = (iso) => Date.parse(iso + 'T00:00:00Z');

export function inPeriod(ctx, iso) {
  const p = PERIODS[ctx.state.get('period')];
  return !p || (iso >= p[0] && iso <= p[1]);
}
/** an interval is shown when it overlaps the selected period */
export function overlaps(ctx, from, to) {
  const p = PERIODS[ctx.state.get('period')];
  return !p || (to >= p[0] && from <= p[1]);
}

export function filters(ctx, { counter = true } = {}) {
  const { i18n, state } = ctx;
  return h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    counter ? select([['Panoramas_views', i18n.t('m_Panoramas_views')], ['Photos_views', i18n.t('m_Photos_views')]], state.get('counter'),
      (v) => state.set({ counter: v }), i18n.t('counter'), { 'data-testid': 'f-counter' }) : null,
    select(Object.keys(PERIODS).map((k) => [k, k === 'all' ? i18n.t('all_years') : k.replace('-', '–')]), state.get('period'),
      (v) => state.set({ period: v }), i18n.t('period'), { 'data-testid': 'f-period' }));
}

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col', style: { cursor: 'default' } }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: 'default' } }, r.map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null },
        c && c.html != null ? null : (c && c.t != null ? c.t : c))))))));
}

/** value with its precision («≈ 67,8 млн (округлено до 100 тыс.)») */
export function fmtValue(i18n, v, rounded) {
  if (v == null) return i18n.t('na');
  return rounded > 1 ? `≈ ${i18n.num(v)}` : i18n.num(v);
}
export function roundNote(i18n, rounded) {
  return rounded > 1 ? i18n.t('rounded_to', { u: i18n.num(rounded) }) : '';
}

/** time axis covering the observations (never beyond the last observation of the shown data) */
export function timeAxis(i18n, extra = {}) {
  // ticks on year boundaries so that a label «2019» stands at 1 January 2019
  return { type: 'time', minInterval: 365 * 24 * 3600 * 1000, maxInterval: 366 * 24 * 3600 * 1000, axisLabel: { formatter: '{yyyy}', hideOverlap: true }, ...extra };
}
