// Section 1 — Overview: the two separate datasets (historical scheme 2019; modern 2-ТП 2019–2025) with their own
// periods and sources, and why they are not spliced into one series.
import { h } from '../../../components/core.js';
import { kpi, card, table, mt, kt } from './common.js';

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const H = model.hist, M = model.mod;
  const ok = M.years.filter((y) => y.status === 'ok');
  const last = ok[ok.length - 1];
  const lv = last.values;
  const st = (s) => i18n.t('cmp_' + s);
  const cmpRows = model.meta.comparability.map((c) => [{ t: i18n.t('ind_' + c.indicator), l: true }, st(c.status)]);
  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }),
    h('h2', { class: 'qs-col-12 ws-section-title' }, i18n.t('ov_hist_heading')),
    kpi(i18n.t('k_tko'), `${i18n.num(H.tko.sum_verified.tko_kt, 1)} ${i18n.t('u_kt_y')}`, i18n.t('k_tko_meta', { n: H.tko.sum_verified.n }), 'kpi-tko'),
    kpi(i18n.t('k_gen2017'), `${mt(i18n, H.hazard.total.generated, 1)} ${i18n.t('u_mt')}`, i18n.t('k_gen2017_meta'), 'kpi-gen2017'),
    kpi(i18n.t('k_stock2017'), `${i18n.num(H.hazard.total.stock_start / 1e9, 2)} ${i18n.t('u_bt')}`, i18n.t('k_stock2017_meta'), 'kpi-stock2017'),
    kpi(i18n.t('k_objects'), `${i18n.num(H.dumps.summary.n)} · ${i18n.num(H.dumps.summary.area_total, 1)} ${i18n.t('u_ha')}`, i18n.t('k_objects_meta', H.dumps.summary.by_kind
      ? { d: H.dumps.summary.by_kind['свалка ТКО'] || 0, a: H.dumps.summary.by_kind['золоотвал'] || 0, t: H.dumps.summary.by_kind['хвостохранилище'] || 0 } : {}), 'kpi-objects'),
    h('h2', { class: 'qs-col-12 ws-section-title' }, i18n.t('ov_mod_heading', { y: last.year })),
    kpi(i18n.t('k_mgen'), `${mt(i18n, lv.generated, 1)} ${i18n.t('u_mt')}`, i18n.t('k_m_meta', { y: last.year }), 'kpi-mgen'),
    kpi(i18n.t('k_mstock'), `${mt(i18n, lv.stock_end, 1)} ${i18n.t('u_mt')}`, i18n.t('k_mstock_meta', { y: last.year }), 'kpi-mstock'),
    kpi(i18n.t('k_mtko'), `${kt(i18n, lv.tko_to_regop, 1)} ${i18n.t('u_kt')}`, i18n.t('k_mtko_meta', { y: last.year }), 'kpi-mtko'),
    kpi(i18n.t('k_myears'), `${ok[0].year}–${last.year}`, i18n.t('k_myears_meta', { n: ok.length }), 'kpi-myears'),
    h('div', { class: 'qs-col-12 ws-callout', 'data-testid': 'ov-nosplice', html: i18n.t('ov_nosplice') }),
    card({ title: i18n.t('ov_cmp_title'), cls: 'qs-col-6', testid: 'ov-cmp', body: table([{ t: i18n.t('col_indicator'), l: true }, i18n.t('col_comparability')], cmpRows, 'ov-cmp-table'),
      note: i18n.t('ov_cmp_note') }),
    card({ title: i18n.t('ov_project_title'), cls: 'qs-col-6', testid: 'ov-project', body: h('div', { class: 'qs-prose ws-team', html: i18n.t('ov_project_html') }) })));
}
