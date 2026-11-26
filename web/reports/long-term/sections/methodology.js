// Section 5 — Data and methodology: origin and criteria of the 2019 sample, dates, search and matching method, unknown
// and ambiguous statuses, the 13 errors of the original report, the three extra houses, sources and their limits.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, table, statusBadge, esc } from './common.js';
import { eventRow } from './card.js';

const ERRORS = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6', 'L7', 'L8', 'L9', 'L10', 'L11', 'L12', 'L13'];
const KINDS = ['official', 'fund', 'media', 'archive_snapshot', 'indirect', 'absence'];

export function render(main, ctx) {
  const { i18n, model, state } = ctx;
  const M = model.meta;
  const grid = h('div', { class: 'qs-grid' });
  main.append(grid);
  grid.append(
    card({ title: i18n.t('me_origin_title'), cls: 'qs-col-6', testid: 'me-1', body: h('div', { class: 'qs-prose', html: i18n.t('me_origin_html', {
      published: i18n.date(M.published_2019), feb: i18n.date(M.feb_table_date), n: M.cohort_n, snapshot: i18n.date(M.snapshot) }) }) }),
    card({ title: i18n.t('me_method_title'), cls: 'qs-col-6', testid: 'me-2', body: h('div', { class: 'qs-prose', html: i18n.t('me_method_html') }) }),
    card({ title: i18n.t('me_status_title'), testid: 'me-3', body: table([i18n.t('status'), { t: i18n.t('me_rule'), l: true }, i18n.t('buildings')],
      M.statuses.map((s) => [{ node: statusBadge(i18n, s) }, { t: i18n.t('rule_' + s), l: true }, `${M.status_counts[s]} / ${M.cohort_n}`]), 'status-rules') }));

  // unknown and ambiguous: list with what is missing and where the owner could check manually
  const open = model.objects.filter((o) => ['unknown', 'group_partial', 'conflicting'].includes(o.status));
  const mc = M.manual_checks || [];
  grid.append(card({ title: i18n.t('me_open_title'), sub: `${open.length} / ${M.cohort_n}`, testid: 'me-4', note: i18n.t('me_open_note'),
    body: table([i18n.t('col_id'), i18n.t('col_object'), i18n.t('status'), { t: i18n.t('me_last_known'), l: true }, { t: i18n.t('me_manual'), l: true }],
      open.map((o) => {
        const hint = o.last_hint ? model.evById[o.last_hint] : null;
        const links = mc.filter((x) => x.ids.includes(o.id) || (o.group && x.ids.includes(o.group)));
        return { id: o.id, onclick: () => ctx.openCard(o.id), cells: [o.id, { t: ctx.name(o), l: true }, { node: statusBadge(i18n, o.status) },
          { t: hint ? `${hint.event_from || ''} ${i18n.t('ev_' + hint.event_type)} (${hint.source_name})` : i18n.t('none'), l: true },
          { html: links.map((x) => `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.what)}</a>`).join('<br>') || '—', l: true }] };
      }), 'open-table') }));

  // the 13 errors of the 2019 report
  grid.append(card({ title: i18n.t('me_err_title'), testid: 'me-5', note: i18n.t('me_err_note'),
    body: table([i18n.t('col_id'), { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
      ERRORS.map((e) => [e, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table') }));

  // the three extra houses of the February-2019 table (not in the main cohort, not in any metric)
  grid.append(card({ title: i18n.t('me_extra_title'), testid: 'me-6', note: i18n.t('me_extra_note'),
    body: h('div', {}, model.extras.map((x) => h('div', { class: 'ltc-extra', 'data-xid': x.xid },
      h('h3', { class: 'qs-card__title', style: { margin: '10px 0 4px' } }, `${x.xid} · ${x.name}`),
      h('p', { class: 'qs-card__sub' }, i18n.t('extra_line', { start: x.start_raw, deadline: i18n.date(x.deadline), delay: i18n.num(x.delay_feb2019_months, 1) })),
      x.evidence.length ? h('ol', { class: 'ltc-evlist' }, x.evidence.map((id) => eventRow(ctx, model.evById[id]))) : h('p', { class: 'qs-card__sub' }, i18n.t('no_events'))))) }));

  // sources and their limits
  grid.append(card({ title: i18n.t('me_sources_title'), testid: 'me-7', note: i18n.t('me_sources_note'),
    body: table([{ t: i18n.t('col_source'), l: true }, { t: i18n.t('me_access'), l: true }, { t: i18n.t('me_terms'), l: true }, { t: i18n.t('me_used'), l: true }],
      (M.sources || []).map((s) => [{ html: s.url ? `<a href="${esc(s.url)}" target="_blank" rel="noopener noreferrer">${esc(s.name)}</a>` : esc(s.name), l: true },
        { t: s.access[i18n.lang] || s.access.ru, l: true }, { t: s.terms[i18n.lang] || s.terms.ru, l: true }, { t: s.used[i18n.lang] || s.used.ru, l: true }]), 'sources-table') }));

  // the full evidence journal (filterable by kind of source)
  const kind = state.get('evkind');
  const evs = model.evidence.filter((e) => kind === 'all' || e.source_kind === kind)
    .sort((a, b) => a.ids[0].localeCompare(b.ids[0]) || (a.event_from || '').localeCompare(b.event_from || ''));
  grid.append(card({ title: i18n.t('me_journal_title'), sub: `${evs.length} / ${model.evidence.length}`, testid: 'me-8',
    tools: select([['all', i18n.t('all')], ...KINDS.map((k) => [k, i18n.t('kind_' + k)])], kind, (v) => state.set({ evkind: v }), i18n.t('source_kind'), { 'data-testid': 'f-evkind' }),
    note: i18n.t('me_journal_note'),
    body: h('div', { class: 'qs-table-wrap', style: { maxHeight: '640px' } }, h('ol', { class: 'ltc-evlist', 'data-testid': 'journal' },
      evs.map((e) => h('li', { class: 'ltc-journal-item' }, h('div', { class: 'ltc-ids' }, e.ids.join(', ')), eventRow(ctx, e))))) }),
    card({ title: i18n.t('me_limits_title'), testid: 'me-9', body: h('div', { class: 'qs-prose', html: i18n.t('me_limits_html', { snapshot: i18n.date(M.snapshot) }) }) }));
}
