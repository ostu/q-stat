// Catalogue cards of the «Публикации» section (Stage 10b), appended after the Stage 10a cards: actual upload dates of
// the panoramas that still exist in the API (survivor bias), cumulative uploads next to the historical counter,
// historical series vs catalogue uploads, capture→upload delay. Time aggregates only — no places.
import { h } from '../../../components/core.js';
import { segmented } from '../../../components/widgets.js';
import { card, chartBox, table, t, timeAxis, COLORS } from './common.js';
import { CAT_COLORS, catSet, catSource, setFilter, kpiBox } from './catcommon.js';

export function renderCatalog(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const S = catSet(ctx), Pb = S.publications, Hc = model.catalog.history;
  const gran = state.get('ugran') === 'month' ? 'month' : 'year';

  const upEl = chartBox();
  host.mount(upEl, (tk) => (gran === 'year'
    ? { tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => i18n.num(v) }, grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: { type: 'category', data: Object.keys(Pb.by_year) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
      series: [{ type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: Object.values(Pb.by_year) }] }
    : { tooltip: { trigger: 'axis', formatter: (ps) => `${i18n.monthYear(ps[0].data[2])}: <b>${i18n.num(ps[0].data[1])}</b>` }, grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: timeAxis(i18n), yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
      series: [{ type: 'bar', barMaxWidth: 10, itemStyle: { color: CAT_COLORS.all }, data: Pb.by_month.map(([m, n]) => [t(m + '-15'), n, m + '-01']) }] }),
  { aria: i18n.t('pc_up_title') });

  const cumEl = chartBox('qs-chart--tall');
  const counter = model.history.obs.Panoramas;
  host.mount(cumEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => `${p.seriesName}<br>${i18n.date(new Date(p.value[0]).toISOString().slice(0, 10))}: <b>${i18n.num(p.value[1])}</b>` },
    legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: timeAxis(i18n), yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [
      { name: i18n.t('pc_cum_catalog'), type: 'line', step: 'end', showSymbol: false, lineStyle: { width: 2, color: CAT_COLORS.all },
        data: Pb.cumulative.map(([m, n]) => [t(m + '-01'), n]).concat([[t(model.catalog.meta.export_date), Pb.cumulative.at(-1)[1]]]) },
      { name: i18n.t('pc_cum_counter'), type: 'scatter', symbolSize: 4, itemStyle: { color: COLORS.series }, data: counter.map((o) => [t(o[0]), o[1]]) },
    ],
  }), { aria: i18n.t('pc_cum_title') });

  const lagEl = chartBox();
  host.mount(lagEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => i18n.num(v) },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', name: i18n.t('pc_lag_x'), nameLocation: 'middle', nameGap: 26, data: Pb.lag.buckets.map((b) => b.label) },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: Pb.lag.buckets.map((b) => b.n) }],
  }), { aria: i18n.t('pc_lag_title') });

  const L = Pb.lag.quantiles;
  const srows = Hc.series.map((s) => [s.id, `${i18n.date(s.from)} – ${i18n.date(s.to)}`, `+${i18n.num(s.counter_added)}`, i18n.num(s.catalogue_in_bracket), i18n.num(s.catalogue_within_3d)]);
  const lagYear = Object.entries(Pb.lag_by_year).map(([y, v]) => [y, i18n.num(v.n), i18n.num(v.median)]);

  main.append(h('div', { class: 'qs-grid', 'data-testid': 'pub-catalog' },
    h('h2', { class: 'qs-col-12 pan-section-title', 'data-testid': 'pc-heading' }, i18n.t('pc_heading')),
    setFilter(ctx),
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'pc-survivor', html: i18n.t('pc_survivor', { date: i18n.date(model.catalog.meta.export_date) }) }),
    card({ title: i18n.t('pc_up_title'), source: catSource(ctx), testid: 'pc-up', cls: 'qs-col-6',
      tools: segmented([['year', i18n.t('gran_year')], ['month', i18n.t('gran_month')]], gran, (v) => state.set({ ugran: v }), i18n.t('gran')),
      body: upEl, note: i18n.t('pc_up_note') }),
    card({ title: i18n.t('pc_cum_title'), source: catSource(ctx) + ' · ' + i18n.t('src_profile'), testid: 'pc-cum', cls: 'qs-col-6', body: cumEl, note: i18n.t('pc_cum_note') }),
    card({ title: i18n.t('pc_series_title'), source: catSource(ctx) + ' · ' + i18n.t('src_profile'), testid: 'pc-series',
      body: table([i18n.t('col_series'), i18n.t('col_bracket'), i18n.t('pc_counter_added'), i18n.t('pc_in_bracket'), i18n.t('pc_within_3d')], srows, 'series-catalogue-table'),
      note: i18n.t('pc_series_note') }),
    kpiBox(i18n.t('pc_lag_median'), i18n.t('n_days', { n: L.p50 }), i18n.t('pc_lag_meta', { p25: L.p25, p75: L.p75, p90: L.p90, p99: L.p99 }), 'kpi-lag', 'qs-col-4'),
    kpiBox(i18n.t('pc_lag_neg'), i18n.num(Pb.lag.negative), i18n.t('pc_lag_neg_meta', { max: i18n.num(L.max) }), 'kpi-lag-neg', 'qs-col-4'),
    kpiBox(i18n.t('pc_lag_mean'), i18n.num(Pb.lag.mean, 1), i18n.t('pc_lag_mean_meta'), 'kpi-lag-mean', 'qs-col-4'),
    card({ title: i18n.t('pc_lag_title'), source: catSource(ctx), testid: 'pc-lag', cls: 'qs-col-7', body: lagEl, note: i18n.t('pc_lag_note') }),
    card({ title: i18n.t('pc_lag_year_title'), source: catSource(ctx), testid: 'pc-lag-year', cls: 'qs-col-5',
      body: table([i18n.t('col_year'), i18n.t('g_n'), i18n.t('pc_lag_median')], lagYear, 'lag-year-table') })));
}
