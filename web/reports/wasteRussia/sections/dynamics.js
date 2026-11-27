// Section 3 — Dynamics 2019–2025: Russia (sum of subjects = source total for section I) and selected subjects; flows
// and stocks on separate charts; year-to-year stock gaps shown, never smoothed; sharp changes are not interpreted.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, mt, src1, C, yearsLabel , LEG, GRID_L } from './common.js';

const FLOWS = ['generated', 'utilised', 'neutralised', 'placed_storage', 'placed_burial'];
const PAL = ['#1f5fbf', '#009e73', '#56b4e9', '#e69f00', '#8c564b', '#d55e00', '#cc79a7', '#7e57c2', '#999933', '#44aa99'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const ys = model.years.map(String);
  const subject = model.idx[state.get('subject')] != null ? state.get('subject') : 'RU-KEM';
  const si = model.idx[subject];
  const s1 = model.s1;
  const last = ys[ys.length - 1];
  const top = model.s1.concentration[last].order.slice(0, 10);
  const metric = ['generated', 'utilised', 'placed_burial', 'stock_end'].includes(state.get('dmetric')) ? state.get('dmetric') : 'generated';
  const mFlow = metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: i18n.t('u_mt'), category: i18n.t('cat_all'), limit: i18n.t('lim_form2019') });

  const rfEl = chartBox();
  host.mount(rfEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}` }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'log', name: i18n.t('u_mt_log'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: FLOWS.map((k, i) => ({ type: 'line', name: i18n.t('f_' + k), itemStyle: { color: PAL[i] }, data: ys.map((y) => s1.total_source[y][k]) })),
  }), { aria: i18n.t('dy_rf_title') });
  const stEl = chartBox();
  host.mount(stEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1e9, 2)} ${i18n.t('u_bt')}` }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', name: i18n.t('u_bt'), axisLabel: { formatter: (v) => i18n.num(v / 1e9, 0) } },
    series: [{ type: 'bar', name: i18n.t('f_stock_start'), itemStyle: { color: C.muted }, data: ys.map((y) => s1.total_source[y].stock_start) },
      { type: 'bar', name: i18n.t('f_stock_end'), itemStyle: { color: C.all }, data: ys.map((y) => s1.total_source[y].stock_end) }],
  }), { aria: i18n.t('dy_stock_title') });

  const topEl = chartBox('qs-chart--tall');
  host.mount(topEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}`) }, legend: LEG,
    grid: GRID_L(96),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'log', name: i18n.t('u_mt_log'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: top.map((u, i) => ({ type: 'line', name: ctx.name(u), itemStyle: { color: PAL[i] }, data: ys.map((y) => s1.metrics[metric][y][model.idx[u]] || null) })),
  }), { aria: i18n.t('dy_top_title') });

  const sEl = chartBox();
  host.mount(sEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v / 1e6, 3)} ${i18n.t('u_mt')}`) }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', name: i18n.t('u_mt'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 1) } },
    series: FLOWS.map((k, i) => ({ type: 'line', name: i18n.t('f_' + k), itemStyle: { color: PAL[i] }, data: ys.map((y) => s1.metrics[k][y][si]) })),
  }), { aria: i18n.t('dy_subject_title') });
  const cont = ys.slice(0, -1).map((y, i) => [`${y} → ${ys[i + 1]}`, mt(i18n, s1.metrics.stock_end[y][si], 2), mt(i18n, s1.metrics.stock_start[ys[i + 1]][si], 2),
    mt(i18n, s1.continuity[y][si], 2)]);
  const subjOpts = model.ids.map((u) => [u, ctx.name(u)]).sort((a, b) => a[1].localeCompare(b[1], i18n.locale));

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'dy-intro', html: i18n.t('dy_intro') }),
    card({ title: i18n.t('dy_rf_title'), meta: mFlow, cls: 'qs-col-6', testid: 'dy-rf', body: rfEl, note: i18n.t('dy_rf_note') }),
    card({ title: i18n.t('dy_stock_title'), cls: 'qs-col-6', testid: 'dy-stock', body: stEl,
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: i18n.t('u_bt'), category: i18n.t('cat_all'), limit: i18n.t('lim_stock') }),
      note: i18n.t('dy_stock_note') }),
    card({ title: i18n.t('dy_top_title'), meta: mFlow, cls: 'qs-col-12', testid: 'dy-top', body: topEl, note: i18n.t('dy_top_note'),
      tools: select(['generated', 'utilised', 'placed_burial', 'stock_end'].map((k) => [k, i18n.t('f_' + k)]), metric, (v) => state.set({ dmetric: v }), i18n.t('f_metric'), { 'data-testid': 'f-dmetric' }) }),
    card({ title: i18n.t('dy_subject_title', { s: ctx.name(subject) }), meta: mFlow, cls: 'qs-col-7', testid: 'dy-subject', body: sEl,
      tools: select(subjOpts, subject, (v) => state.set({ subject: v }), i18n.t('f_subject'), { 'data-testid': 'f-subject' }), note: i18n.t('dy_subject_note') }),
    card({ title: i18n.t('dy_cont_title'), cls: 'qs-col-5', testid: 'dy-cont', body: table([i18n.t('col_years'), i18n.t('f_stock_end'), i18n.t('col_next_start'), i18n.t('col_gap')], cont, 'continuity-table'),
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: i18n.t('u_mt'), category: i18n.t('cat_all') }), note: i18n.t('dy_cont_note') })));
}
