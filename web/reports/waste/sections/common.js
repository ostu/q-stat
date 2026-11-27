// Shared helpers for «Отходы Приморья: исторические данные и современная статистика».
// Every chart names its period, source, unit and waste category; ТКО and all waste are never mixed; t, m³ and ha
// never share an axis.
import { h } from '../../../components/core.js';

export const C = { hist: '#1f5fbf', modern: '#009e73', accent: '#e69f00', warn: '#d55e00', muted: '#8c8c8c', team: '#cc79a7',
  cls: ['#7f0000', '#d7301f', '#fc8d59', '#fdcc8a', '#9ecae1'] };

export function card({ title, sub, meta, body, note, alt, cls = 'qs-col-12', testid, tools }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    meta ? h('div', { class: 'qs-card__sub ws-meta', 'data-testid': 'chart-meta', html: meta }) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null,
    alt ? h('div', { class: 'qs-card__note ws-alt', html: alt }) : null);
}

/** «Период · Источник · Единица · Категория» line required on every visualisation */
export function metaLine(i18n, { period, source, unit, category }) {
  return [[i18n.t('lbl_period'), period], [i18n.t('lbl_source'), source], [i18n.t('lbl_unit'), unit], [i18n.t('lbl_category'), category]]
    .filter(([, v]) => v).map(([k, v]) => `<b>${k}:</b> ${v}`).join(' · ');
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col', style: { cursor: 'default' } }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: 'default' } }, r.map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null },
        c && c.html != null ? null : (c && c.t != null ? c.t : c))))))));
}

export function kpi(label, value, meta, testid, cls = 'qs-col-3') {
  return h('div', { class: `qs-card ${cls} qs-kpi`, 'data-testid': testid },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value' }, value), meta ? h('span', { class: 'qs-kpi__meta', html: meta }) : null);
}

export const mt = (i18n, t, d = 2) => (t == null ? '—' : i18n.num(t / 1e6, d));        // tonnes → million t
export const kt = (i18n, t, d = 1) => (t == null ? '—' : i18n.num(t / 1e3, d));        // tonnes → thousand t
export const pct = (i18n, v, d = 1) => (v == null ? '—' : i18n.pct(v, d));
export const schemeSrc = (i18n, tbl, pages) => i18n.t('src_scheme', { t: tbl, p: pages });
export const rpnSrc = (i18n) => i18n.t('src_rpn');
export function moName(s) { return String(s || '').replace('У сс у рий с кий', 'Уссурийский').replace(/\s+-\s+/g, '-').replace(/\s+/g, ' ').trim(); }
