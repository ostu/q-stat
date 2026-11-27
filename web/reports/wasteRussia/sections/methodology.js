// Section 9 — Data and methodology: sources with checksums, form versions, metric definitions, reconciliation checks,
// the 15 errors of the 2019 prototype and their handling, rights and publication blockers, limitations.
import { h } from '../../../components/core.js';
import { card, table, pct } from './common.js';

const ERRORS = Array.from({ length: 15 }, (_, i) => `E${i + 1}`);

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.meta;
  const L = i18n.lang;
  const srcRows = M.sources.map((s) => [s.key.split(':')[1], { t: i18n.t('ds_' + s.dataset), l: true }, i18n.num(s.bytes), { t: s.sha256.slice(0, 12) + '…', l: true },
    (s.retrieved || '').slice(0, 10), { t: s.url, l: true }]);
  const O = model.osm;
  if (O.status === 'ok') srcRows.push([(O.lock.osm_base_timestamp || '').slice(0, 10), { t: i18n.t('ds_osm'), l: true }, i18n.num(O.lock.bytes),
    { t: O.lock.sha256.slice(0, 12) + '…', l: true }, (O.lock.retrieved || '').slice(0, 10), { t: O.lock.endpoint, l: true }]);
  const metRows = Object.entries(M.metrics).map(([k, v]) => [{ t: v[L] || v.ru, l: true }, i18n.t('kind_' + v.kind), v.from ? `${v.from}–` : i18n.t('all_years'), i18n.t('s_1')])
    .concat(Object.entries(M.s2_metrics).map(([k, v]) => [{ t: v[L] || v.ru, l: true }, i18n.t('kind_' + v.kind), v.from ? `${v.from}–` : i18n.t('all_years'), i18n.t('s_2')]));
  const verRows = M.years.map((y) => { const v = M.methodology[y]; return [String(y), { t: v.form_s1, l: true }, { t: v.form_s2, l: true }, { t: v.order, l: true }, { t: v['notes_' + L] || '', l: true }]; });
  const ys = M.years.map(String);
  const chkRows = ys.map((y) => {
    const s1 = model.s1.check_total_vs_sum[y], f = model.fkko.check_total_vs_sum[y], c = M.coverage[y];
    const max1 = Math.max(...Object.values(s1).filter((x) => x != null).map(Math.abs));
    const closes = model.s1.residual[y].filter((x) => x != null && Math.abs(x) <= 1).length;
    return [y, max1 < 1e-9 ? '✓' : i18n.pct(max1, 4), y === '2019' ? `${closes}/85 (${i18n.t('chk_2019')})` : `${closes}/85`,
      pct(i18n, model.s2.rel_sum_vs_total[y].generated, 1), Math.max(...Object.values(f).map(Math.abs)) < 1e-9 ? '✓' : '✗',
      `${c.section1}/${c.section2}`, c.equals_reference_85 ? '✓' : '✗'];
  });
  main.append(h('div', { class: 'qs-grid' },
    card({ title: i18n.t('me_sources_title'), testid: 'me-sources', body: h('div', { class: 'wr-scroll' }, table([i18n.t('col_year'), { t: i18n.t('col_dataset'), l: true }, i18n.t('col_bytes'),
      { t: 'SHA-256', l: true }, i18n.t('col_retrieved'), { t: 'URL', l: true }], srcRows, 'sources-table')), note: i18n.t('me_sources_note', { terms: M.terms }) }),
    card({ title: i18n.t('me_checks_title'), testid: 'me-checks', body: table([i18n.t('col_year'), i18n.t('chk_s1_total'), i18n.t('chk_s1_identity'), i18n.t('chk_s2_total'),
      i18n.t('chk_fkko_total'), i18n.t('chk_coverage'), i18n.t('chk_ref85')], chkRows, 'checks-table'), note: i18n.t('me_checks_note') }),
    card({ title: i18n.t('me_versions_title'), cls: 'qs-col-12', testid: 'me-versions', body: table([i18n.t('col_year'), { t: i18n.t('col_form_s1'), l: true },
      { t: i18n.t('col_form_s2'), l: true }, { t: i18n.t('col_order'), l: true }, { t: i18n.t('col_notes'), l: true }], verRows, 'versions-table') }),
    card({ title: i18n.t('me_metrics_title'), cls: 'qs-col-6', testid: 'me-metrics', body: h('div', { class: 'wr-scroll' }, table([{ t: i18n.t('col_metric'), l: true }, i18n.t('col_kind'),
      i18n.t('col_years'), i18n.t('col_section')], metRows, 'metrics-table')), note: i18n.t('me_metrics_note') }),
    card({ title: i18n.t('me_rules_title'), cls: 'qs-col-6', testid: 'me-rules', body: h('div', { class: 'qs-prose', html: i18n.t('me_rules_html') }) }),
    card({ title: i18n.t('me_pop_title'), cls: 'qs-col-6', testid: 'me-pop', body: h('div', { class: 'qs-prose', html: model.percapita.enabled ? i18n.t('me_pop_on', { b: model.percapita.basis }) : i18n.t('me_pop_off') }) }),
    card({ title: i18n.t('me_osm_title'), cls: 'qs-col-6', testid: 'me-osm', body: h('div', { class: 'qs-prose', html: i18n.t('me_osm_html') }) }),
    card({ title: i18n.t('me_err_title'), testid: 'me-errors', body: table(['№', { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
      ERRORS.map((e) => [`WR-${e}`, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table') }),
    card({ title: i18n.t('me_rights_title'), cls: 'qs-col-6', testid: 'me-rights', body: h('div', { class: 'qs-prose', html: i18n.t('me_rights_html') }) }),
    card({ title: i18n.t('me_limits_title'), cls: 'qs-col-6', testid: 'me-limits', body: h('div', { class: 'qs-prose', html: i18n.t('me_limits_html') }) })));
}
