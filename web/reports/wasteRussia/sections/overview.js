// Section 1 — Overview: scale of all waste (section I) and of ТКО (section II) shown apart, concentration, infrastructure
// in OpenStreetMap, and the reading rules (mass ≠ harm; sections not added; 85 subjects of the source).
import { h } from '../../../components/core.js';
import { card, chartBox, kpi, metaLine, bt, mt, pct, src1, src2, srcO, C, yearsLabel , LEG, GRID_L } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const Y = String(model.years[model.years.length - 1]);
  const s1 = model.s1, s2 = model.s2, osm = model.osm;
  const gen = s1.total_source[Y].generated;
  const con = s1.concentration[Y];
  const t2 = s2.total_source[Y], sum2 = s2.sum_subjects[Y];
  const topNames = con.order.slice(0, 3).map((u) => ctx.name(u)).join(', ');

  const g1 = chartBox();
  host.mount(g1, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1e9, 2)} ${i18n.t('u_bt')}` }, grid: { left: 8, right: 16, top: 30, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: model.years.map(String) }, yAxis: { type: 'value', name: i18n.t('u_bt'), axisLabel: { formatter: (v) => i18n.num(v / 1e9, 1) } },
    series: [{ type: 'bar', name: i18n.t('f_generated'), itemStyle: { color: C.all }, data: model.years.map((y) => s1.total_source[y].generated) }],
  }), { aria: i18n.t('ov_all_title') });
  const g2 = chartBox();
  host.mount(g2, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}`) }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: model.years.map(String) }, yAxis: { type: 'value', name: i18n.t('u_mt'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: [{ type: 'line', name: i18n.t('s2_total_source'), itemStyle: { color: C.tko }, data: model.years.map((y) => s2.total_source[y].generated) },
      { type: 'line', name: i18n.t('s2_sum_subjects'), lineStyle: { type: 'dashed' }, itemStyle: { color: C.muted }, data: model.years.map((y) => s2.sum_subjects[y].generated) }],
  }), { aria: i18n.t('ov_tko_title') });

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }),
    h('h3', { class: 'qs-col-12 wr-section-title' }, i18n.t('ov_all_heading', { y: Y })),
    kpi(i18n.t('k_gen'), `${bt(i18n, gen)} ${i18n.t('u_bt')}`, i18n.t('k_gen_meta', { y: Y }), 'kpi-gen'),
    kpi(i18n.t('k_top5'), pct(i18n, con.top5, 1), i18n.t('k_top5_meta', { names: topNames }), 'kpi-top5'),
    kpi(i18n.t('k_half'), i18n.num(con.n_for_half), i18n.t('k_half_meta', { n90: con.n_for_90 }), 'kpi-half'),
    kpi(i18n.t('k_stock'), `${bt(i18n, s1.total_source[Y].stock_end, 1)} ${i18n.t('u_bt')}`, i18n.t('k_stock_meta', { y: Y }), 'kpi-stock'),
    h('h3', { class: 'qs-col-12 wr-section-title' }, i18n.t('ov_tko_heading', { y: Y })),
    kpi(i18n.t('k_tko'), `${mt(i18n, t2.generated, 1)} ${i18n.t('u_mt')}`, i18n.t('k_tko_meta', { s: mt(i18n, sum2.generated, 1) }), 'kpi-tko'),
    kpi(i18n.t('k_burial'), pct(i18n, t2.burial / t2.generated, 1), i18n.t('k_burial_meta'), 'kpi-burial'),
    kpi(i18n.t('k_proc'), pct(i18n, t2.processing / t2.generated, 1), i18n.t('k_proc_meta'), 'kpi-proc'),
    kpi(i18n.t('k_osm'), osm.status === 'ok' ? i18n.num(osm.objects_in_85) : '—', i18n.t('k_osm_meta', { d: (osm.lock?.osm_base_timestamp || '').slice(0, 10) }), 'kpi-osm'),
    h('div', { class: 'qs-col-12 wr-callout', 'data-testid': 'ov-rules', html: i18n.t('ov_rules') }),
    card({ title: i18n.t('ov_all_title'), cls: 'qs-col-6', testid: 'ov-all', body: g1,
      meta: metaLine(i18n, { period: yearsLabel(model), source: src1(i18n), unit: i18n.t('u_bt'), category: i18n.t('cat_all'), limit: i18n.t('lim_mass') }),
      note: i18n.t('ov_all_note') }),
    card({ title: i18n.t('ov_tko_title'), cls: 'qs-col-6', testid: 'ov-tko', body: g2,
      meta: metaLine(i18n, { period: yearsLabel(model), source: src2(i18n), unit: i18n.t('u_mt'), category: i18n.t('cat_tko'), limit: i18n.t('lim_s2_total') }),
      note: i18n.t('ov_tko_note') }),
    card({ title: i18n.t('ov_osm_title'), cls: 'qs-col-12', testid: 'ov-osm', body: h('div', { class: 'qs-prose', html: i18n.t('ov_osm_html', {
      n: osm.status === 'ok' ? i18n.num(osm.objects_in_85) : '—', c: i18n.num(osm.categories?.container || 0), r: i18n.num(osm.categories?.centre || 0),
      u: i18n.num(osm.categories?.unspecified || 0) }) }),
    meta: metaLine(i18n, { period: (osm.lock?.osm_base_timestamp || '').slice(0, 10), source: srcO(i18n), unit: i18n.t('u_objects'), category: i18n.t('cat_osm'), limit: i18n.t('lim_osm') }) })));
}
