// Section «Популярность» (Stage 10b): distribution of accumulated views per panorama on the snapshot date
// (logarithmic bins), quantiles, concentration (Pareto / Lorenz, top shares, Gini) for the whole set and inside large
// upload-year cohorts. Accumulated views are a snapshot: they are not the history of views of any panorama.
import { h } from '../../../components/core.js';
import { card, chartBox, table } from './common.js';
import { CAT_COLORS, catSet, catSource, setFilter, kpiBox, binLabel } from './catcommon.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const S = catSet(ctx), P = S.popularity, Q = P.quantiles, Cn = P.concentration;
  const asOf = i18n.t('as_of', { date: i18n.date(model.catalog.meta.export_date) });

  const histEl = chartBox();
  host.mount(histEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => i18n.num(v) },
    grid: { left: 8, right: 16, top: 24, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: P.hist.map((b) => binLabel(i18n, b)), name: i18n.t('pop_x'), nameLocation: 'middle', nameGap: 28, axisLabel: { fontSize: 10, rotate: 45 } },
    yAxis: { type: 'value', name: i18n.t('pop_y'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: P.hist.map((b) => b.n) }],
  }), { aria: i18n.t('pop_hist_title') });

  const lorEl = chartBox();
  const marks = [['50%', 0.5], ['80%', 0.8], ['90%', 0.9]];
  host.mount(lorEl, (tk) => ({
    tooltip: { trigger: 'axis', formatter: (ps) => { const p = ps[0]; return `${i18n.t('lor_x')}: ${i18n.pct(p.value[0], 1)}<br>${i18n.t('lor_y')}: <b>${i18n.pct(p.value[1], 1)}</b>`; } },
    grid: { left: 8, right: 24, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'value', min: 0, max: 1, name: i18n.t('lor_x'), nameLocation: 'middle', nameGap: 26, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    yAxis: { type: 'value', min: 0, max: 1, name: i18n.t('lor_y'), axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [
      { type: 'line', showSymbol: false, data: P.lorenz, lineStyle: { width: 2, color: CAT_COLORS.all }, areaStyle: { opacity: 0.08 },
        markPoint: { symbol: 'circle', symbolSize: 8, itemStyle: { color: CAT_COLORS.accent }, label: { show: true, position: 'right', fontSize: 11, color: tk.text,
          formatter: (p) => `${p.data.name}: ${i18n.pct(p.data.coord[0], 1)}` },
          data: marks.map(([k, y]) => ({ name: k, coord: [Cn.pareto[k], y] })) } },
      { type: 'line', showSymbol: false, silent: true, data: [[0, 0], [1, 1]], lineStyle: { type: 'dashed', width: 1, color: tk.axis }, tooltip: { show: false } },
    ],
  }), { aria: i18n.t('pop_lorenz_title') });

  const gens = S.generations.filter((g) => !g.small);
  const cohEl = chartBox();
  host.mount(cohEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? '—' : i18n.num(v, 2)) },
    legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: gens.map((g) => g.cohort) }, yAxis: { type: 'value', min: 0, max: 1 },
    series: [{ name: i18n.t('gini'), type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: gens.map((g) => g.concentration?.gini) },
      { name: i18n.t('top10_share'), type: 'bar', itemStyle: { color: CAT_COLORS.accent }, data: gens.map((g) => g.concentration?.top10) }],
  }), { aria: i18n.t('pop_cohort_title') });

  const both = ['all', 'published'].map((k) => model.catalog.sets[k].popularity.concentration);
  const crow = (label, f) => [{ t: label, l: true }, ...both.map(f)];
  const ctab = table([{ t: i18n.t('col_metric'), l: true }, i18n.t('cset_all'), i18n.t('cset_published')], [
    crow(i18n.t('top_share', { p: 1 }), (c) => i18n.pct(c.top1, 1)), crow(i18n.t('top_share', { p: 5 }), (c) => i18n.pct(c.top5, 1)),
    crow(i18n.t('top_share', { p: 10 }), (c) => i18n.pct(c.top10, 1)),
    ...marks.map(([k]) => crow(i18n.t('pareto_row', { p: k }), (c) => `${i18n.pct(c.pareto[k], 1)} (${i18n.num(c.pareto_n[k])})`)),
    crow(i18n.t('gini'), (c) => i18n.num(c.gini, 3))], 'concentration-table');

  const qkeys = ['p10', 'p25', 'p50', 'p75', 'p90', 'p95', 'p99', 'max'];
  const qtab = table(qkeys.map((k) => i18n.t('q_' + k)), [qkeys.map((k) => i18n.num(Q[k]))], 'quantiles-table');

  main.append(h('div', { class: 'qs-grid' }, setFilter(ctx),
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'pop-intro', html: i18n.t('pop_intro', { date: i18n.date(model.catalog.meta.export_date) }) }),
    kpiBox(i18n.t('pop_mean'), i18n.num(P.mean, 0), asOf, 'kpi-mean'), kpiBox(i18n.t('pop_median'), i18n.num(Q.p50), asOf, 'kpi-median'),
    kpiBox(i18n.t('pop_max'), i18n.num(Q.max), i18n.t('pop_max_meta'), 'kpi-max'),
    kpiBox(i18n.t('pop_zero'), i18n.pct(P.zero / P.n, 1), i18n.t('pop_zero_meta', { n: i18n.num(P.zero) }), 'kpi-zero'),
    card({ title: i18n.t('pop_hist_title'), source: catSource(ctx), testid: 'pop-hist', cls: 'qs-col-7', body: histEl, note: i18n.t('pop_hist_note') }),
    card({ title: i18n.t('pop_q_title'), source: catSource(ctx), testid: 'pop-q', cls: 'qs-col-5', body: qtab, note: i18n.t('pop_q_note') }),
    card({ title: i18n.t('pop_lorenz_title'), source: catSource(ctx), testid: 'pop-lorenz', cls: 'qs-col-6', body: lorEl, note: i18n.t('pop_lorenz_note') }),
    card({ title: i18n.t('pop_conc_title'), source: catSource(ctx), testid: 'pop-conc', cls: 'qs-col-6', body: ctab, note: i18n.t('pop_conc_note') }),
    card({ title: i18n.t('pop_cohort_title'), source: catSource(ctx), testid: 'pop-cohort', body: cohEl, note: i18n.t('pop_cohort_note', { min: model.catalog.meta.cohort_min }) }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'pop-links', html: i18n.t('pop_links_note') })));
}
