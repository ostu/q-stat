// Section 7 — Project history and methodology: the 2019 team prototype (hackathon) vs the 2026 Q-Stat rework, what was
// real and what was simulated, provenance of every dataset, comparability of periods, the population check, the 14
// errors of the original report, rights and the publication blocker.
import { h } from '../../../components/core.js';
import { card, table } from './common.js';

const ERRORS = Array.from({ length: 14 }, (_, i) => `E${i + 1}`);

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.meta, H = model.hist;
  const prov = [['3.2', 'tko'], ['4.5', 'forecast'], ['8.1', 'balance'], ['4.1', 'hazard'], ['6.3', 'dumps'], ['7.3', 'licensees']].map(([t, k]) => {
    const p = H[k].provenance;
    return [`${i18n.t('table')} ${t}`, { t: i18n.t('ds_' + k), l: true }, Array.isArray(p.pages) ? p.pages.join('–') : '', i18n.t('pv_' + k + '_period'), i18n.t('pv_' + k + '_units')];
  });
  prov.push(['ФККО', { t: i18n.t('ds_fkko'), l: true }, '—', '2019', '—'], ['2-ТП', { t: i18n.t('ds_rpn'), l: true }, '—', '2019–2025', i18n.t('u_t')]);
  const cmp = M.comparability.map((c) => { const x = c[i18n.lang] || c.ru; return [{ t: i18n.t('ind_' + c.indicator), l: true }, { t: x.hist, l: true }, { t: x.modern, l: true }, i18n.t('cmp_' + c.status), { t: x.reason, l: true }]; });
  const files = M.files.map((f) => [{ t: f.file.replace('waste/', ''), l: true }, { t: i18n.t(f.role.startsWith('official') ? 'role_official' : 'role_team'), l: true }, { t: f.sha256.slice(0, 12) + '…', l: true }]);
  main.append(h('div', { class: 'qs-grid' },
    card({ title: i18n.t('me_history_title'), cls: 'qs-col-6', testid: 'me-history', body: h('ol', { class: 'ws-timeline' }, ['h1', 'h2', 'h3', 'h4', 'h5', 'h6'].map((k) => h('li', { html: i18n.t('hist_' + k) }))) }),
    card({ title: i18n.t('me_real_title'), cls: 'qs-col-6', testid: 'me-real', body: h('div', { class: 'qs-prose', html: i18n.t('me_real_html', { never: M.never_read.join(', ') }) }) }),
    card({ title: i18n.t('me_prov_title'), testid: 'me-prov', body: table([i18n.t('col_table'), { t: i18n.t('col_dataset'), l: true }, i18n.t('col_pages'), i18n.t('col_period'), i18n.t('col_units')], prov, 'provenance-table'),
      note: i18n.t('me_prov_note', { act: M.scheme.act, date: i18n.date(M.scheme.approved) }) }),
    card({ title: i18n.t('me_cmp_title'), testid: 'me-cmp', body: h('div', { class: 'qs-table-wrap' }, table([{ t: i18n.t('col_indicator'), l: true }, { t: i18n.t('col_hist'), l: true },
      { t: i18n.t('col_modern'), l: true }, i18n.t('col_comparability'), { t: i18n.t('col_reason'), l: true }], cmp, 'comparability-table')), note: i18n.t('me_cmp_note') }),
    card({ title: i18n.t('me_pop_title'), cls: 'qs-col-6', testid: 'me-pop', body: h('div', { class: 'qs-prose', html: i18n.t('me_pop_html', {
      tbl: i18n.num(H.tko.table_total.pop_2015_01_01), sum: i18n.num(H.tko.sum_verified.pop_2015), census: i18n.num(H.tko.census_2010_total),
      eq: H.tko.rows.filter((r) => r.equals_census_2010).length, big: H.tko.rows.filter((r) => r.diff_vs_census_pct != null && Math.abs(r.diff_vs_census_pct) > 10).length }) }) }),
    card({ title: i18n.t('me_terms_title'), cls: 'qs-col-6', testid: 'me-terms', body: h('div', { class: 'qs-prose', html: i18n.t('me_terms_html') }) }),
    card({ title: i18n.t('me_err_title'), testid: 'me-errors', body: table(['№', { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
      ERRORS.map((e) => [`W-${e}`, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table') }),
    card({ title: i18n.t('me_rights_title'), cls: 'qs-col-6', testid: 'me-rights', body: h('div', { class: 'qs-prose', html: i18n.t('me_rights_html') }) }),
    card({ title: i18n.t('me_limits_title'), cls: 'qs-col-6', testid: 'me-limits', body: h('div', { class: 'qs-prose', html: i18n.t('me_limits_html') }) }),
    card({ title: i18n.t('me_files_title'), testid: 'me-files', body: table([{ t: i18n.t('col_file'), l: true }, { t: i18n.t('col_role'), l: true }, { t: 'SHA-256', l: true }], files, 'source-files'),
      note: i18n.t('me_files_note') })));
}
