// Section 6 — Data and methodology: history, sources, selection of observations, data quality, E1–E18, model, privacy.
import { h } from '../../../components/core.js';
import { card } from './common.js';

// textCols: indexes of left-aligned (text) columns; other columns are numeric and right-aligned
const tbl = (testid, head, rows, textCols = [0]) => h('div', { class: 'qs-table-wrap', style: { maxHeight: 'none' } },
  h('table', { class: 'qs-table', 'data-testid': testid },
    h('thead', {}, h('tr', {}, head.map((x, i) => h('th', { class: textCols.includes(i) ? 'l' : '' }, x)))),
    h('tbody', {}, rows.map((r) => h('tr', {}, r.map((x, i) => h('td', { class: textCols.includes(i) ? 'l' : '', style: { whiteSpace: 'normal' } }, x)))))));

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const q = model.quality, m = model.meta, t = (k, v) => i18n.t(k, v);
  const n = (v) => i18n.num(v);
  const sec = (id, title, ...body) => h('section', { class: 'qs-card qs-col-12 qs-prose', 'data-testid': 'm-' + id }, h('h3', {}, title), ...body);
  const p = (key, vars) => h('p', { html: t(key, vars) });
  const st = q.status, sets = q.sets;

  const funnel = tbl('m-funnel', [t('col_step'), t('col_runs'), t('col_reason')],
    m.funnel.map((f) => [t('funnel_' + f.step), n(f.runs), t('reason_' + f.step)]), [0, 2]);
  const statuses = ['complete', 'partial_log', 'incomplete_consistent', 'contradictory'].filter((s) => st[s]);
  const statusTbl = tbl('m-status', [t('col_status'), t('col_runs'), t('col_used_for')],
    statuses.map((s) => [t('status_' + s), n(st[s]), t('used_' + s)]), [0, 2]);
  const setsTbl = tbl('m-sets', [t('col_set'), t('col_runs'), t('col_metrics')],
    ['final', 'fights', 'sequence', 'economy'].map((s) => [t('set_' + s), n(sets[s]), t('set_' + s + '_metrics')]), [0, 2]);
  const codes = Object.entries(q.fight_codes).filter(([k]) => k !== 'total' && k !== 'ok');
  const codesTbl = tbl('m-codes', [t('col_code_issue'), t('col_fights_all'), t('col_fights_used')],
    codes.map(([k, v]) => [t('code_' + k.replace('malformed:', '')), n(v), n(q.fight_codes_in_fight_set[k] || 0)]));
  const pas = Object.entries(q.passives_by_final_wins).map(([w, c]) => [w, n(c['1'] || 0), n(c['2'] || 0)]);
  const errors = Array.from({ length: 18 }, (_, i) => `E${i + 1}`).map((e) => [e, t('err_' + e), t('fix_' + e)]);
  const sync = q.s1_s2_sync, repro = q.s1_reproduction;
  const shaRows = Object.entries(m.sources).map(([f, v]) => [f, v.sha256.slice(0, 16) + '…', n(v.bytes)]);

  main.append(h('div', { class: 'qs-grid' },
    sec('history', t('m_history_title'), p('m_history_1'), p('m_history_2')),
    sec('sources', t('m_sources_title'), p('m_sources_1'),
      p('m_sources_sync', { exact: n(sync.exact_matches), total: n(sync.s1_runs), after: n(sync.s2_runs_after), from: i18n.monthYear(sync.s2_after_months[0] + '-01'), to: i18n.monthYear(sync.s2_after_months[sync.s2_after_months.length - 1] + '-01') }),
      p('m_sources_repro', { both: i18n.pct(repro.winrate_both_perspectives, 2), own: i18n.pct(repro.winrate_player_perspective, 1), avg: i18n.num(repro.avg_wins_per_run, 2) }),
      tbl('m-sha', [t('col_file'), 'SHA-256', t('col_bytes')], shaRows, [0, 1])),
    sec('selection', t('m_selection_title'), p('m_selection_1'), funnel,
      p('m_privacy_toggle', { others: n(m.recorders.other_main), runs: n(m.recorders.other_main_runs) }),
      p('m_status_1', { mismatch: n((q.declared_vs_recorded_mismatch.contradictory || 0) + (q.declared_vs_recorded_mismatch.partial_log || 0)), incomplete: n(q.log_incomplete_total) }),
      statusTbl, p('m_sets_1'), setsTbl),
    sec('codes', t('m_codes_title'), p('m_codes_1', { total: n(q.fight_codes.total), ok: n(q.fight_codes.ok) }), codesTbl,
      p('m_unknown', { n: n(Object.values(q.unknown_ids).reduce((a, b) => a + b, 0)) })),
    sec('e17', t('m_e17_title'), p('m_e17_1'), tbl('m-passives', [t('final_wins'), t('col_one_passive'), t('col_two_passives')], pas), p('m_e17_2', { st: n(q.runs_with_super_treasure) })),
    sec('e18', t('m_e18_title'), p('m_e18_1')),
    sec('stats', t('m_stats_title'), p('m_stats_1', { a: m.thresholds.min_show, b: m.thresholds.min_solid - 1 })),
    sec('model', t('m_model_title'), p('m_model_1')),
    sec('economy', t('m_economy_title'), p('m_economy_1', { entry: m.entry_gold })),
    sec('bias', t('m_bias_title'), p('m_bias_1')),
    sec('errors', t('m_errors_title'), p('m_errors_1'), tbl('m-errors', [t('col_code'), t('col_error'), t('col_fix')], errors, [0, 1, 2])),
    sec('privacy', t('m_privacy_title'), p('m_privacy_1'), p('m_legal'))));
}
