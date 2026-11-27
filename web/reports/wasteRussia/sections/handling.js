// Section 5 — Waste handling methods (2-ТП section I, all waste). Final methods (utilised, neutralised, placed: storage,
// placed: burial) are shown in tonnes and as a structure of their own sum; processing and transfers are intermediate and
// shown apart (transfers within Russia would be counted twice). Stocks on a separate chart; identity check per subject.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, mt, pct, C, yearItems, yearsLabel , LEG, GRID_L } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const s1 = model.s1;
  const ys = model.years.map(String);
  const Y = ys.includes(state.get('hyear')) ? state.get('hyear') : ys[ys.length - 1];
  const F = s1.final;
  const mT = metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: i18n.t('u_mt'), category: i18n.t('cat_all'), limit: i18n.t('lim_final') });

  const absEl = chartBox();
  host.mount(absEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1e6, 0)} ${i18n.t('u_mt')}` }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', name: i18n.t('u_mt'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: F.map((k) => ({ type: 'bar', stack: 'f', name: i18n.t('f_' + k), itemStyle: { color: C.methods[k] }, data: ys.map((y) => s1.final_methods[y].rf[k]) })),
  }), { aria: i18n.t('hd_abs_title') });
  const shEl = chartBox();
  host.mount(shEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => i18n.pct(v, 1) }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: F.map((k) => ({ type: 'bar', stack: 's', name: i18n.t('f_' + k), itemStyle: { color: C.methods[k] },
      data: ys.map((y) => { const r = s1.final_methods[y].rf; const t = F.reduce((a, x) => a + r[x], 0); return r[k] / t; }) })),
  }), { aria: i18n.t('hd_share_title') });
  const inEl = chartBox();
  host.mount(inEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}` }, legend: LEG,
    grid: GRID_L(),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'log', name: i18n.t('u_mt_log'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: [['processed', '#56b4e9'], ['transfers', '#cc79a7'], ['received_total', '#999933']].map(([k, c]) => ({ type: 'line', name: i18n.t('f_' + k), itemStyle: { color: c },
      data: ys.map((y) => s1.total_source[y][k]) })),
  }), { aria: i18n.t('hd_inter_title') });

  const by = s1.final_methods[Y].by_subject;
  const rows = model.ids.map((u, i) => {
    const t = F.reduce((a, k) => a + by[k][i], 0);
    return { u, t, sh: F.map((k) => (t ? by[k][i] / t : null)), res: s1.residual[Y][i] };
  }).sort((a, b) => b.t - a.t);
  const tRows = rows.map((r) => [{ t: ctx.name(r.u), l: true }, mt(i18n, r.t, 2), ...r.sh.map((x) => pct(i18n, x, 1)),
    r.res == null ? '—' : i18n.num(Math.abs(r.res) < 0.5 ? 0 : r.res, 0)]);
  const closes = s1.residual[Y].filter((x) => x != null && Math.abs(x) <= 1).length;

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'hd-intro', html: i18n.t('hd_intro') }),
    card({ title: i18n.t('hd_abs_title'), meta: mT, cls: 'qs-col-6', testid: 'hd-abs', body: absEl, note: i18n.t('hd_abs_note') }),
    card({ title: i18n.t('hd_share_title'), cls: 'qs-col-6', testid: 'hd-share', body: shEl,
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: '%', category: i18n.t('cat_all'), limit: i18n.t('lim_final') }), note: i18n.t('hd_share_note') }),
    card({ title: i18n.t('hd_inter_title'), cls: 'qs-col-12', testid: 'hd-inter', body: inEl,
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s1'), unit: i18n.t('u_mt_log'), category: i18n.t('cat_all'), limit: i18n.t('lim_transfer') }), note: i18n.t('hd_inter_note') }),
    card({ title: i18n.t('hd_table_title', { y: Y }), testid: 'hd-table-card',
      tools: select(yearItems(model), Y, (v) => state.set({ hyear: v }), i18n.t('f_year'), { 'data-testid': 'f-hyear' }),
      meta: metaLine(i18n, { period: Y, source: i18n.t('src_s1'), unit: `${i18n.t('u_mt')}; %`, category: i18n.t('cat_all'), limit: i18n.t('lim_final') }),
      body: h('div', { class: 'wr-scroll' }, table([{ t: i18n.t('col_subject'), l: true }, i18n.t('col_final_sum'), ...F.map((k) => i18n.t('f_' + k)), i18n.t('col_residual_t')], tRows, 'handling-table')),
      note: Y === '2019' ? i18n.t('hd_identity_2019', { c: closes }) : i18n.t('hd_identity', { c: closes }) })));
}
