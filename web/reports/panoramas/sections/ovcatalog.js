// Overview block for the Stage 10b snapshot: three independent sources side by side, never summed —
// the Street View API catalogue (27.11.2026), Google Maps Impact (owner's screenshot, 27.11.2026) and the
// historical profile counters (2013–2023, Stage 10a, shown below this block).
import { h } from '../../../components/core.js';
import { table } from './common.js';
import { kpiBox } from './catcommon.js';

export function renderCatalogOverview(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.catalog.meta, imp = M.impact;
  const d = i18n.date(M.export_date);
  const srcCat = i18n.t('src_catalog', { date: d });
  const mv = imp.all_time_media_views;
  const L = model.meta.last;
  const rows = [
    [{ t: i18n.t('s_catalog'), l: true }, i18n.t('s_catalog_what'), d, { t: i18n.t('s_catalog_origin'), l: true }],
    [{ t: i18n.t('s_impact'), l: true }, i18n.t('s_impact_what'), i18n.date(mv.date), { t: i18n.t('s_impact_origin'), l: true }],
    [{ t: i18n.t('s_history'), l: true }, i18n.t('s_history_what'), `${i18n.date(model.meta.first_obs)} – ${i18n.date(model.meta.last_obs)}`, { t: i18n.t('s_history_origin'), l: true }],
  ];
  main.append(h('div', { class: 'qs-grid', 'data-testid': 'ov-catalog' },
    h('h2', { class: 'qs-col-12 pan-section-title' }, i18n.t('ovc_heading', { date: d })),
    kpiBox(i18n.t('ovc_n'), i18n.num(M.n), srcCat, 'kpi-cat-n', 'qs-col-4'),
    kpiBox(i18n.t('ovc_views'), i18n.num(M.views), srcCat + ' · ' + i18n.t('ovc_views_meta'), 'kpi-cat-views', 'qs-col-4'),
    kpiBox(i18n.t('ovc_impact'), i18n.num(mv.value), i18n.t('ovc_impact_meta', { date: i18n.date(mv.date) }), 'kpi-impact', 'qs-col-4'),
    kpiBox(i18n.t('ovc_countries'), i18n.num(M.n_countries), srcCat + ' · Natural Earth', 'kpi-cat-countries', 'qs-col-4'),
    kpiBox(i18n.t('ovc_admin1'), i18n.num(M.n_admin1), srcCat + ' · Natural Earth', 'kpi-cat-admin1', 'qs-col-4'),
    kpiBox(i18n.t('ovc_date'), d, i18n.t('ovc_date_meta', { pub: i18n.num(M.n_published) }), 'kpi-cat-date', 'qs-col-4'),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ov-nosum', html: i18n.t('ovc_nosum', {
      hist_n: i18n.num(L.Panoramas.value), hist_date: i18n.date(L.Panoramas.date), hist_v: i18n.num(L.Panoramas_views.value) }) }),
    h('section', { class: 'qs-card qs-col-12', 'data-testid': 'ov-sources' },
      h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, i18n.t('ovc_sources_title'))),
      table([{ t: i18n.t('col_source'), l: true }, i18n.t('col_what'), i18n.t('col_asof'), { t: i18n.t('col_origin'), l: true }], rows, 'sources-table')),
    h('h2', { class: 'qs-col-12 pan-section-title' }, i18n.t('ovc_history_heading'))));
}
