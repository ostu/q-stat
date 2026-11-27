// Methodology cards for the Stage 10b catalogue, appended after the Stage 10a methodology.
import { h } from '../../../components/core.js';
import { card, table } from './common.js';

export function renderCatalogMethodology(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.catalog.meta, Hc = model.catalog.history, A = model.catalog.sets.all;
  const d = i18n.date(M.export_date);
  const cmpRows = [
    [{ t: i18n.t('mc_cmp_n'), l: true }, `${i18n.num(Hc.counter.value)} (${i18n.date(Hc.counter.date)}, ±${i18n.num(Hc.counter.rounded_to / 2)})`,
      `${i18n.num(Hc.catalogue_n)} (${d})`, i18n.num(Hc.counter_minus_catalogue), { t: i18n.t('mc_cmp_n_note', { by: i18n.num(Hc.catalogue_uploaded_by_counter_date), after: i18n.num(Hc.catalogue_uploaded_after_counter_date) }), l: true }],
    [{ t: i18n.t('mc_cmp_v'), l: true }, `≈ ${i18n.num(Hc.counter_views.value)} (${i18n.date(Hc.counter_views.date)}, ±${i18n.num(Hc.counter_views.rounded_to / 2)})`,
      `${i18n.num(M.views)} (${d})`, '—', { t: i18n.t('mc_cmp_v_note'), l: true }],
    [{ t: i18n.t('mc_cmp_impact'), l: true }, '—', `${i18n.num(M.impact.all_time_media_views.value)} (${i18n.date(M.impact.all_time_media_views.date)})`, '—', { t: i18n.t('mc_cmp_impact_note'), l: true }],
  ];
  const G = A.geography;
  main.append(h('div', { class: 'qs-grid', 'data-testid': 'me-catalog' },
    h('h2', { class: 'qs-col-12 pan-section-title' }, i18n.t('mc_heading')),
    card({ title: i18n.t('mc_export_title'), cls: 'qs-col-6', testid: 'mc-export', body: h('div', { class: 'qs-prose', html: i18n.t('mc_export_html', {
      date: d, n: i18n.num(M.n), checks: Object.values(M.export_checks).every(Boolean) ? i18n.t('mc_checks_ok') : i18n.t('mc_checks_fail') }) }) }),
    card({ title: i18n.t('mc_fields_title'), cls: 'qs-col-6', testid: 'mc-fields', body: h('div', { class: 'qs-prose', html: i18n.t('mc_fields_html') }) }),
    card({ title: i18n.t('mc_cmp_title'), testid: 'mc-compare', note: i18n.t('mc_cmp_note'),
      body: table([{ t: i18n.t('col_metric'), l: true }, i18n.t('mc_col_hist'), i18n.t('mc_col_cat'), i18n.t('mc_col_diff'), { t: i18n.t('mc_col_comment'), l: true }], cmpRows, 'compare-table') }),
    card({ title: i18n.t('mc_geo_title'), cls: 'qs-col-6', testid: 'mc-geo', body: h('div', { class: 'qs-prose', html: i18n.t('mc_geo_html', {
      coast: i18n.num(G.coastal_total), coastp: i18n.pct(G.coastal_total / A.n, 0), un: i18n.num(G.unassigned),
      city: i18n.pct(G.city_assigned / A.n, 1), edge: i18n.pct(G.city_ambiguous / Math.max(1, G.city_assigned), 0) }) }) }),
    card({ title: i18n.t('mc_quality_title'), cls: 'qs-col-6', testid: 'mc-quality', body: h('div', { class: 'qs-prose', html: i18n.t('mc_quality_html') }) }),
    card({ title: i18n.t('mc_privacy_title'), cls: 'qs-col-6', testid: 'mc-privacy', body: h('div', { class: 'qs-prose', html: i18n.t('mc_privacy_html', { k: M.k }) }) }),
    card({ title: i18n.t('mc_rights_title'), cls: 'qs-col-6', testid: 'mc-rights', body: h('div', { class: 'qs-prose', html: i18n.t('mc_rights_html') }) }),
    card({ title: i18n.t('mc_licences_title'), testid: 'mc-licences', body: h('div', { class: 'qs-prose', html: i18n.t('mc_licences_html') }) })));
}
