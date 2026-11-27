// Section 6 — Data and methodology: sources with hashes, chronology (facts vs claims), definitions and denominators,
// precinct correspondence rules, statistical assumptions, the 14 errors of the 2018 report and their fixes,
// limitations, legal status of the data (publication blocker) and security.
import { h } from '../../../components/core.js';
import { card, table } from './common.js';

const ERRORS = Array.from({ length: 14 }, (_, i) => `E${i + 1}`);

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.meta;
  const src = M.sources.map((s) => [{ t: s.path.replace('voting2018/', ''), l: true }, s.modified, i18n.num(s.bytes), { t: s.sha256.slice(0, 12) + '…', l: true }]);
  const lines = [['1', 'registered'], ['2', 'received'], ['3', 'early'], ['4', 'in_room'], ['5', 'outside'], ['6', 'cancelled'], ['7', 'portable'], ['8', 'stationary'],
    ['9', 'invalid'], ['10', 'valid'], ['11', 'lost'], ['12', 'unaccounted']].map(([n, k]) => [n, { t: i18n.t('line_' + k), l: true }]);
  const checks = M.days.map((d) => {
    const c = d.checks, ok = (k) => `${i18n.num(c[k + ':True'] || 0)} / ${i18n.num(d.total.uik)}`;
    return [i18n.date(d.date), ok('boxes_eq_valid_plus_invalid'), ok('candidates_eq_valid'), ok('issued_le_registered'), ok('received_balance'), i18n.num(d.missing_values)];
  });
  main.append(h('div', { class: 'qs-grid' },
    card({ title: i18n.t('me_chrono_title'), cls: 'qs-col-6', testid: 'me-chrono', body: h('ol', { class: 'v18-timeline' },
      ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7'].map((k) => h('li', { html: i18n.t('chrono_' + k) }))), note: i18n.t('me_chrono_note') }),
    card({ title: i18n.t('me_levels_title'), cls: 'qs-col-6', testid: 'me-levels', body: h('div', { class: 'qs-prose', html: i18n.t('me_levels_html') }) }),
    card({ title: i18n.t('me_sources_title'), testid: 'me-sources', body: h('div', { class: 'v18-scroll' },
      table([{ t: i18n.t('col_file'), l: true }, i18n.t('col_modified'), i18n.t('col_bytes'), { t: 'SHA-256', l: true }], src, 'sources-table')), note: i18n.t('me_sources_note') }),
    card({ title: i18n.t('me_lines_title'), cls: 'qs-col-6', testid: 'me-lines', body: table(['№', { t: i18n.t('col_line'), l: true }], lines, 'lines-table') }),
    card({ title: i18n.t('me_defs_title'), cls: 'qs-col-6', testid: 'me-defs', body: h('div', { class: 'qs-prose', html: i18n.t('me_defs_html') }) }),
    card({ title: i18n.t('me_checks_title'), testid: 'me-checks', body: table([i18n.t('col_day'), '7+8 = 9+10', i18n.t('ck_cands'), '3+4+5 ≤ 1', '2 = 3+4+5+6+11−12', i18n.t('ck_missing')], checks, 'checks-table'),
      note: i18n.t('me_checks_note', { sum1: M.sum_columns.ok.first, n1: M.sum_columns.n.first, sum2: M.sum_columns.ok.runoff, n2: M.sum_columns.n.runoff }) }),
    card({ title: i18n.t('me_match_title'), cls: 'qs-col-6', testid: 'me-match', body: h('div', { class: 'qs-prose', html: i18n.t('me_match_html', {
      rel: M.params.list_tolerance.relative * 100, abs: M.params.list_tolerance.absolute, blk: M.days[2].tik_source.block || 0, unk: M.days[2].tik_source.unknown || 0 }) }) }),
    card({ title: i18n.t('me_stats_title'), cls: 'qs-col-6', testid: 'me-stats', body: h('div', { class: 'qs-prose', html: i18n.t('me_stats_html', {
      seed: model.stats.seed, trials: model.stats.trials, size: M.params.special.max_size, t: M.params.special.min_turnout * 100, z: M.params.robust_z }) }) }),
    card({ title: i18n.t('me_err_title'), testid: 'me-errors', body: table(['№', { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
      ERRORS.map((e) => [`V-${e}`, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table'), note: i18n.t('me_err_note') }),
    card({ title: i18n.t('me_limits_title'), cls: 'qs-col-6', testid: 'me-limits', body: h('div', { class: 'qs-prose', html: i18n.t('me_limits_html') }) }),
    card({ title: i18n.t('me_geo_title'), cls: 'qs-col-6', testid: 'me-geo', body: h('div', { class: 'qs-prose', html: i18n.t('me_geo_html') }) }),
    card({ title: i18n.t('me_legal_title'), cls: 'qs-col-6', testid: 'me-legal', body: h('div', { class: 'qs-prose', html: i18n.t('me_legal_html') }) }),
    card({ title: i18n.t('me_security_title'), cls: 'qs-col-6', testid: 'me-security', body: h('div', { class: 'qs-prose', html: i18n.t('me_security_html') }) })));
}
