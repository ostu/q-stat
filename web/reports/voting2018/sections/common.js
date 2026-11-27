// Shared helpers for «Выборы губернатора Приморья 2018: три дня голосования в цифрах».
// All aggregates are ratios of sums (never means of precinct percentages); every share names its denominator.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';

export const DENOMS = ['boxes', 'valid', 'registered'];          // ballots in boxes (official), valid ballots, registered voters
export const SIZE = { all: null, '<100': [0, 99], '100–499': [100, 499], '500–1499': [500, 1499], '≥1500': [1500, 1e9] };
export const GROUPS = ['all', 'vladivostok', 'city', 'district', 'unknown'];
export const C = { turnout: '#1f5fbf', muted: '#8c8c8c', accent: '#e69f00', special: '#cc79a7', base: '#009e73', excl: '#d55e00' };

/** precinct rows → objects grouped by day */
export function buildModel(meta, uik, stats) {
  const col = Object.fromEntries(uik.columns.map((c, i) => [c, i]));
  const days = meta.days.map((d) => ({ ...d, rows: [] }));
  for (const r of uik.rows) {
    const g = (k) => r[col[k]];
    const early = g('early'), inRoom = g('in_room'), outside = g('outside');
    const o = { day: g('day'), tik: g('tik'), uik: g('uik'), reg: g('registered'), rec: g('received'), early, inRoom, outside,
      issued: early + inRoom + outside, canc: g('cancelled'), boxes: g('boxes'), inv: g('invalid'), valid: g('valid'), votes: g('votes'),
      special: !!g('special'), match: g('match'), lat: g('lat'), lon: g('lon'), coord: g('coord'), zt: g('z_turnout'), zdt: g('z_dturnout'),
      tsrc: g('tik_source') };
    days[o.day].rows.push(o);
  }
  const tikIndex = meta.tiks;
  const byKey = days.map((d) => new Map(d.rows.map((o) => [`${o.tik}|${o.uik}`, o])));
  return { meta, stats, days, tiks: tikIndex, byKey, missing: uik.missing.rows };
}

export const tikOf = (model, o) => (o.tik >= 0 ? model.tiks[o.tik] : null);
export const groupOf = (model, o) => (o.tik >= 0 ? model.tiks[o.tik].group : 'unknown');
export const tikName = (i18n, t) => (t ? (i18n.lang === 'ru' ? t.ru : t.en) : i18n.t('tik_unknown'));
export const candName = (i18n, c) => (i18n.lang === 'ru' ? c.ru : c.en);

export function dayIndex(ctx) { const d = Number(ctx.state.get('day')); return [0, 1, 2].includes(d) ? d : 0; }
export function denom(ctx) { return DENOMS.includes(ctx.state.get('denom')) ? ctx.state.get('denom') : 'boxes'; }

/** precinct filter shared by turnout/candidate/statistics sections (size class, heuristic special precincts, territory group) */
export function filterRows(ctx, rows) {
  const { state, model } = ctx;
  const sz = SIZE[state.get('size')] || null;
  const sp = state.get('special') === 'excl';
  const gr = GROUPS.includes(state.get('group')) ? state.get('group') : 'all';
  return rows.filter((o) => (!sz || (o.reg >= sz[0] && o.reg <= sz[1])) && (!sp || !o.special) && (gr === 'all' || groupOf(model, o) === gr));
}

export function sums(rows, nc) {
  const t = { n: rows.length, reg: 0, rec: 0, issued: 0, boxes: 0, valid: 0, inv: 0, early: 0, outside: 0, votes: Array(nc).fill(0) };
  for (const o of rows) {
    t.reg += o.reg; t.rec += o.rec || 0; t.issued += o.issued; t.boxes += o.boxes; t.valid += o.valid; t.inv += o.inv;
    t.early += o.early; t.outside += o.outside;
    o.votes.forEach((v, i) => { t.votes[i] += v || 0; });
  }
  return t;
}
export const den = (t, d) => (d === 'boxes' ? t.boxes : d === 'valid' ? t.valid : t.reg);
export const share = (t, i, d) => (den(t, d) ? t.votes[i] / den(t, d) : null);
export const turnout = (t) => (t.reg ? t.issued / t.reg : null);

/** histogram of x ∈ [0,1] in `bins` equal bins; weight function per row */
export function hist(rows, xf, wf, bins = 100) {
  const out = Array(bins).fill(0);
  for (const o of rows) {
    const x = xf(o);
    if (x == null || Number.isNaN(x)) continue;
    out[Math.min(bins - 1, Math.max(0, Math.floor(x * bins)))] += wf(o);
  }
  return out;
}

export function card({ title, sub, source, tools, body, note, alt, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    source ? h('div', { class: 'qs-card__sub', 'data-testid': 'source-label', style: { marginTop: '-4px', marginBottom: '6px' } }, source) : null,
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null,
    alt ? h('div', { class: 'qs-card__note v18-alt', 'data-testid': 'alt-explanations', html: alt }) : null);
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

export function dayLabel(i18n, d) { return `${i18n.date(d.date)} · ${i18n.t('kind_' + d.kind)}`; }

/** filter bar; `opts` lists the controls to show */
export function filters(ctx, opts = {}) {
  const { i18n, state, model } = ctx;
  const items = [];
  if (opts.day !== false) items.push(select(model.days.map((d, i) => [String(i), dayLabel(i18n, d)]), String(dayIndex(ctx)), (v) => state.set({ day: v }), i18n.t('f_day'), { 'data-testid': 'f-day' }));
  if (opts.denom) items.push(select(DENOMS.map((d) => [d, i18n.t('denom_' + d)]), denom(ctx), (v) => state.set({ denom: v }), i18n.t('f_denom'), { 'data-testid': 'f-denom' }));
  if (opts.weight) items.push(h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_weight')),
    segmented([['uik', i18n.t('w_uik')], ['voters', i18n.t('w_voters')]], state.get('weight') === 'uik' ? 'uik' : 'voters', (v) => state.set({ weight: v }), i18n.t('f_weight'))));
  if (opts.size) items.push(select(Object.keys(SIZE).map((k) => [k, k === 'all' ? i18n.t('all') : k]), SIZE[state.get('size')] !== undefined ? state.get('size') : 'all',
    (v) => state.set({ size: v }), i18n.t('f_size'), { 'data-testid': 'f-size' }));
  if (opts.special) items.push(select([['incl', i18n.t('special_incl')], ['excl', i18n.t('special_excl')]], state.get('special') === 'excl' ? 'excl' : 'incl',
    (v) => state.set({ special: v }), i18n.t('f_special'), { 'data-testid': 'f-special' }));
  if (opts.group) items.push(select(GROUPS.map((g) => [g, i18n.t('grp_' + g)]), GROUPS.includes(state.get('group')) ? state.get('group') : 'all',
    (v) => state.set({ group: v }), i18n.t('f_group'), { 'data-testid': 'f-group' }));
  return h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } }, ...items);
}

export const srcProtocols = (i18n) => i18n.t('src_protocols');
export const pct = (i18n, v, d = 1) => (v == null ? '—' : i18n.pct(v, d));
