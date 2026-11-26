// House card (drawer): attributes, status with its evidence basis, chronology of known events with sources,
// match confidence and explicit notes on missing data. No third-party photos.
import { h } from '../../../components/core.js';
import { drawer } from '../../../components/widgets.js';
import { statusBadge, fmtInterval, esc } from './common.js';

let current = null;

export function eventRow(ctx, e, { basis = [] } = {}) {
  const { i18n } = ctx;
  const when = fmtInterval(i18n, e.event_from, e.event_to, e.date_precision);
  return h('li', { class: `ltc-ev ltc-ev--${e.source_kind}${basis.includes(e.ev_id) ? ' ltc-ev--basis' : ''}`, 'data-ev': e.ev_id },
    h('div', { class: 'ltc-ev__head' }, h('b', {}, when), ' · ', i18n.t('ev_' + e.event_type), ' ',
      h('span', { class: 'ltc-kind' }, i18n.t('kind_' + e.source_kind)), ' ', h('span', { class: 'ltc-conf ltc-conf--' + e.confidence }, i18n.t('conf_' + e.confidence)),
      basis.includes(e.ev_id) ? h('span', { class: 'ltc-basis' }, ' ★ ' + i18n.t('basis')) : null),
    h('div', { class: 'ltc-ev__fact' }, e.fact + (i18n.lang === 'en' ? ' ' + i18n.t('fact_ru') : '')),
    h('div', { class: 'ltc-ev__src', html: `${e.url ? `<a href="${esc(e.url)}" target="_blank" rel="noopener noreferrer">${esc(e.source_name)}</a>` : esc(e.source_name)}`
      + `${e.published_on ? ' · ' + i18n.t('published_on') + ' ' + i18n.date(e.published_on) : ''} · ${i18n.t('checked_on')} ${i18n.date(e.checked_on)}`
      + `${e.reachable === 'no' ? ' · ' + i18n.t('unreachable') : ''}` }),
    e.match_basis ? h('div', { class: 'ltc-ev__match' }, i18n.t('match_basis') + ': ' + e.match_basis) : null);
}

export function openCard(ctx, id) {
  const { i18n, model, state } = ctx;
  const o = model.byId[id];
  if (!o) { state.set({ card: '' }, { silent: true }); return; }
  if (current) { current.close(); current = null; }
  const evs = o.evidence.map((x) => model.evById[x]).filter(Boolean)
    .sort((a, b) => (a.event_from || '9999').localeCompare(b.event_from || '9999') || a.ev_id.localeCompare(b.ev_id));
  const missing = [];
  if (!o.deadline_new_2019) missing.push(i18n.t('miss_new2019'));
  if (o.status === 'unknown') missing.push(i18n.t('miss_status'));
  if (o.status === 'group_partial') missing.push(i18n.t('miss_group'));
  if (o.start.precision !== 'day') missing.push(i18n.t('miss_start_precision', { p: i18n.t('prec_' + o.start.precision) }));
  if (o.notes.includes('start_conflict')) missing.push(i18n.t('miss_start_conflict', { csv: o.start_csv, feb: o.feb_table?.start_raw }));
  if (o.notes.includes('deadline_conflict')) missing.push(i18n.t('miss_deadline_conflict', { oct: i18n.date(o.deadline_orig), feb: i18n.date(o.feb_table?.deadline) }));
  if (o.flags.includes('commissioning_date_conflict')) missing.push(i18n.t('miss_date_conflict'));
  const m = o.metrics;
  const rng = (a) => (a ? (a[0] === a[1] ? i18n.num(a[0], 1) : `${i18n.num(a[0], 1)}–${i18n.num(a[1], 1)}`) : null);
  const dl = h('dl', { class: 'qs-dl' },
    h('dt', {}, i18n.t('col_id')), h('dd', {}, o.id),
    h('dt', {}, i18n.t('name_2019')), h('dd', {}, o.name_2019 + (o.house && !o.name_2019.includes(o.house.replace(' ', '')) ? `, ${o.house}` : '')),
    h('dt', {}, i18n.t('col_address')), h('dd', {}, o.address + (o.address !== o.address_2019 ? ` (${i18n.t('as_in_2019')}: ${o.address_2019})` : '')),
    o.address_alt.length ? h('dt', {}, i18n.t('address_alt')) : null, o.address_alt.length ? h('dd', {}, o.address_alt.join('; ')) : null,
    h('dt', {}, i18n.t('col_developer')), h('dd', {}, `${o.developer} · ${i18n.t('dev_' + o.developer_type)}`),
    h('dt', {}, i18n.t('col_start')), h('dd', {}, fmtInterval(i18n, o.start.from, o.start.to, o.start.precision)),
    h('dt', {}, i18n.t('col_orig')), h('dd', {}, i18n.date(o.deadline_orig)),
    h('dt', {}, i18n.t('col_new2019')), h('dd', {}, o.deadline_new_2019 ? i18n.date(o.deadline_new_2019) : i18n.t('na')),
    h('dt', {}, i18n.t('status')), h('dd', { 'data-testid': 'card-status' }, statusBadge(i18n, o.status), ' ', i18n.t('as_of', { date: i18n.date(model.meta.snapshot) })),
    o.commissioned ? h('dt', {}, i18n.t('commissioned_on')) : null,
    o.commissioned ? h('dd', {}, fmtInterval(i18n, o.commissioned.from, o.commissioned.to, o.commissioned.from === o.commissioned.to ? 'day' : 'other')) : null,
    o.not_done_as_of ? h('dt', {}, i18n.t('not_done_as_of')) : null, o.not_done_as_of ? h('dd', {}, i18n.date(o.not_done_as_of)) : null,
    h('dt', {}, i18n.t('m1')), h('dd', {}, i18n.num(m.delay_at_publication_m, 1)),
    m.shift_2019_m != null ? h('dt', {}, i18n.t('m2')) : null, m.shift_2019_m != null ? h('dd', {}, i18n.num(m.shift_2019_m, 1)) : null,
    m.commission_delay_m ? h('dt', {}, i18n.t('m3')) : null, m.commission_delay_m ? h('dd', {}, rng(m.commission_delay_m)) : null,
    m.duration_y ? h('dt', {}, i18n.t('duration')) : null, m.duration_y ? h('dd', {}, i18n.t('duration_val', { r: rng(m.duration_y) })) : null,
    m.delay_at_last_confirmation_m != null ? h('dt', {}, i18n.t('m4')) : null,
    m.delay_at_last_confirmation_m != null ? h('dd', {}, i18n.t('m4_val', { v: i18n.num(m.delay_at_last_confirmation_m, 1), date: i18n.date(o.not_done_as_of), snap: i18n.num(m.delay_at_snapshot_m, 1) })) : null);
  const body = h('div', { 'data-testid': 'house-card' },
    dl,
    h('h3', { class: 'qs-card__title', style: { margin: '14px 0 4px' } }, i18n.t('status_basis')),
    h('p', { class: 'qs-card__sub', 'data-testid': 'card-basis' }, o.basis.length ? i18n.t('basis_list', { ids: o.basis.join(', ') }) : i18n.t('basis_none')),
    h('h3', { class: 'qs-card__title', style: { margin: '14px 0 4px' } }, i18n.t('chronology')),
    evs.length ? h('ol', { class: 'ltc-evlist', 'data-testid': 'card-events' }, evs.map((e) => eventRow(ctx, e, { basis: o.basis }))) : h('p', { class: 'qs-card__sub' }, i18n.t('no_events')),
    h('h3', { class: 'qs-card__title', style: { margin: '14px 0 4px' } }, i18n.t('missing_title')),
    missing.length ? h('ul', { 'data-testid': 'card-missing' }, missing.map((x) => h('li', {}, x))) : h('p', { class: 'qs-card__sub' }, i18n.t('none')),
    h('p', { class: 'qs-card__note', html: i18n.t('card_note') }));
  current = drawer({ title: `${o.id} · ${ctx.name(o)}`, body, i18n, onClose: () => { current = null; state.set({ card: '' }, { silent: true }); } });
  current.panel.setAttribute('data-testid', 'house-card-drawer');
}
