// Section «Поколения контента» (Stage 10b): cohorts by UPLOAD YEAR (small years merged; cohorts with < 20 panoramas
// get no statistics). Accumulated views on one snapshot date; «views per day of availability» is a rough age
// normalisation, not a current viewing rate. Not a retention analysis (no per-panorama history exists).
import { h } from '../../../components/core.js';
import { card, chartBox, table } from './common.js';
import { CAT_COLORS, catSet, catSource, setFilter } from './catcommon.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const S = catSet(ctx);
  const G = S.generations, big = G.filter((g) => !g.small);

  const boxEl = chartBox();
  host.mount(boxEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => {
      const g = big[p.dataIndex];
      return `<b>${g.cohort}</b> (n = ${i18n.num(g.n)})<br>P10 ${i18n.num(g.quantiles.p10)} · P25 ${i18n.num(g.quantiles.p25)}<br>${i18n.t('pop_median')} <b>${i18n.num(g.quantiles.p50)}</b><br>P75 ${i18n.num(g.quantiles.p75)} · P90 ${i18n.num(g.quantiles.p90)}`;
    } },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: big.map((g) => g.cohort) },
    yAxis: { type: 'log', min: 1, name: i18n.t('gen_y'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'boxplot', itemStyle: { color: 'rgba(31,95,191,0.15)', borderColor: CAT_COLORS.all },
      data: big.map((g) => [g.quantiles.p10, g.quantiles.p25, g.quantiles.p50, g.quantiles.p75, g.quantiles.p90].map((v) => Math.max(1, v))) }],
  }), { aria: i18n.t('gen_box_title') });

  const vpdEl = chartBox();
  host.mount(vpdEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => i18n.num(v, 2) },
    legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: big.map((g) => g.cohort) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.num(v, 1) } },
    series: [{ name: i18n.t('gen_vpd_median'), type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: big.map((g) => g.views_per_day_median) },
      { name: i18n.t('gen_vpd_pooled'), type: 'bar', itemStyle: { color: CAT_COLORS.accent }, data: big.map((g) => g.views_per_day_pooled) }],
  }), { aria: i18n.t('gen_vpd_title') });

  const rows = G.map((g) => g.small
    ? [g.cohort, i18n.num(g.n), { t: i18n.t('gen_small', { min: model.catalog.meta.cohort_min }), l: true }, '', '', '', '', '', '', '', '']
    : [g.cohort, i18n.num(g.n), i18n.num(g.views), i18n.num(g.mean, 0), i18n.num(g.quantiles.p25), i18n.num(g.quantiles.p50), i18n.num(g.quantiles.p75),
      i18n.num(g.quantiles.p90), i18n.num(g.concentration.gini, 2), i18n.num(g.age_days_median / 365.25, 1), i18n.num(g.views_per_day_median, 2)]);

  main.append(h('div', { class: 'qs-grid' }, setFilter(ctx),
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'gen-intro', html: i18n.t('gen_intro', { date: i18n.date(model.catalog.meta.export_date) }) }),
    card({ title: i18n.t('gen_table_title'), source: catSource(ctx), testid: 'gen-table',
      body: table([i18n.t('col_cohort'), i18n.t('g_n'), i18n.t('g_views'), i18n.t('pop_mean'), 'P25', i18n.t('pop_median'), 'P75', 'P90', i18n.t('gini'),
        i18n.t('gen_age'), i18n.t('gen_vpd_median')], rows, 'cohorts-table'), note: i18n.t('gen_table_note') }),
    card({ title: i18n.t('gen_box_title'), source: catSource(ctx), testid: 'gen-box', cls: 'qs-col-6', body: boxEl, note: i18n.t('gen_box_note') }),
    card({ title: i18n.t('gen_vpd_title'), source: catSource(ctx), testid: 'gen-vpd', cls: 'qs-col-6', body: vpdEl, note: i18n.t('gen_vpd_note') }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'gen-limits', html: i18n.t('gen_limits') })));
}
