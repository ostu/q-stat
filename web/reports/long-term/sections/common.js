// Shared helpers for the long-term constructions sections.
import { h } from '../../../components/core.js';

// Okabe–Ito based, colour-blind safe; the same colour always means the same status
export const STATUS_COLOR = {
  commissioned: '#009e73', conflicting: '#cc79a7', group_partial: '#56b4e9', compensation: '#e69f00',
  not_commissioned: '#d55e00', unknown: '#8c8c8c',
};
export const STATUSES = ['commissioned', 'group_partial', 'compensation', 'not_commissioned', 'conflicting', 'unknown'];

export function card({ title, sub, source, tools, body, note, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    source ? h('div', { class: 'qs-card__sub', 'data-testid': 'source-label', style: { marginTop: '-4px', marginBottom: '6px' } }, source) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

export const chartBox = (cls = '') => h('div', { class: `qs-chart ${cls}` });

export function statusBadge(i18n, status) {
  return h('span', { class: 'ltc-badge', style: { background: STATUS_COLOR[status] }, 'data-status': status }, i18n.t('st_' + status));
}

/** n of N with share — the denominator is always written out */
export function nOf(i18n, n, of) {
  return i18n.t('n_of', { n: i18n.num(n), of: i18n.num(of), pct: i18n.pct(of ? n / of : 0, 0) });
}

/** date with its precision: a day, a month, a quarter or a year is never shown as a fake exact day */
export function fmtInterval(i18n, from, to, precision) {
  if (!from) return i18n.t('date_unknown');
  const a = new Date(from + 'T00:00:00Z'), b = new Date((to || from) + 'T00:00:00Z');
  const y = a.getUTCFullYear(), m = a.getUTCMonth();
  const mon = (d) => new Intl.DateTimeFormat(i18n.locale, { month: 'long', year: 'numeric', timeZone: 'UTC' }).format(d);
  switch (precision) {
    case 'day': return from === (to || from) ? i18n.date(from) : `${i18n.date(from)} – ${i18n.date(to)}`;
    case 'month': return (to && (b.getUTCMonth() !== m || b.getUTCFullYear() !== y)) ? `${mon(a)} – ${mon(b)}` : mon(a);
    case 'quarter': return i18n.t('quarter_fmt', { q: Math.floor(m / 3) + 1, y });
    case 'year': return String(y);
    default: return `${i18n.date(from)}${to && to !== from ? ' – ' + i18n.date(to) : ''}`;
  }
}

export function filterObjects(ctx) {
  const { state, model } = ctx;
  const st = state.get('status'), dev = state.get('dev'), yr = state.get('year'), grp = state.get('group');
  return model.objects.filter((o) => (st === 'all' || o.status === st)
    && (dev === 'all' || o.developer_type === dev)
    && (yr === 'all' || yearBucket(o.deadline_orig) === yr)
    && (grp === 'all' || (grp === 'single' ? !o.group : o.group === grp)));
}

export function yearBucket(iso) {
  const y = Number(iso.slice(0, 4));
  if (y <= 2009) return '≤2009';
  if (y <= 2016) return '2015–2016';
  return String(y);
}
export const YEAR_BUCKETS = ['≤2009', '2015–2016', '2017', '2018'];
export const DEV_TYPES = ['commercial', 'regional_state', 'cooperative'];

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col', style: { cursor: 'default' } }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: r.onclick ? 'pointer' : 'default' }, onclick: r.onclick || null, 'data-id': r.id || null },
        (r.cells || r).map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null },
          c && c.html != null ? null : (c && c.node) ? c.node : (c && c.t != null ? c.t : c))))))));
}

export const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
