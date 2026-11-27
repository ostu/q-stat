// Section 3 — Publications and upload series: the panorama counter (observations), upload series detected from its
// jumps (bracketed by observations: dating uncertainty), panorama-view growth before/after each series where the
// observation density allows (association, not causation), and negative corrections of the counters.
import { h } from '../../../components/core.js';
import { card, chartBox, t, filters, inPeriod, overlaps, table, timeAxis, COLORS } from './common.js';
import { renderCatalog } from './pubcatalog.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const Hs = model.history, R = model.meta.series_rule;
  const obs = Hs.obs.Panoramas.filter((o) => inPeriod(ctx, o[0]));
  const series = Hs.series.filter((s) => overlaps(ctx, s.from, s.to));
  const corr = Hs.corrections.filter((c) => overlaps(ctx, c.from, c.to));

  const cntEl = chartBox('qs-chart--tall');
  if (obs.length) host.mount(cntEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => (p.seriesType === 'scatter' ? `${i18n.date(new Date(p.value[0]).toISOString().slice(0, 10))}<br><b>${i18n.num(p.value[1])}</b>` : '') },
    grid: { top: 24 }, xAxis: timeAxis(i18n), yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [
      { type: 'line', step: 'end', showSymbol: false, silent: true, lineStyle: { width: 1, type: 'dashed', color: tk.axis }, data: obs.map((o) => [t(o[0]), o[1]]), tooltip: { show: false },
        markArea: { silent: true, itemStyle: { color: COLORS.series, opacity: 0.16 }, label: { color: tk.text2, fontSize: 10, position: 'insideTop' },
          data: series.map((s) => [{ xAxis: t(s.from), name: s.id }, { xAxis: t(s.to) }]) } },
      { type: 'scatter', symbolSize: 4, data: obs.map((o) => ({ value: [t(o[0]), o[1]], itemStyle: o[2] > 1 ? { color: 'transparent', borderColor: COLORS.rounded, borderWidth: 1.4 } : { color: COLORS.series } })) },
      { type: 'scatter', symbol: 'triangle', symbolRotate: 180, symbolSize: 11, itemStyle: { color: COLORS.negative }, name: i18n.t('corrections'),
        data: corr.filter((c) => c.metric === 'Panoramas').map((c) => ({ value: [t(c.to), c.v1] })) },
    ],
  }), { aria: i18n.t('up1_title') });

  // before / after: average growth of panorama views per day (only comparable cases)
  const cmp = series.filter((s) => s.views.comparable);
  const baEl = chartBox();
  if (cmp.length) host.mount(baEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? '—' : i18n.num(v, 0)) },
    legend: { top: 0 }, grid: { top: 36 },
    xAxis: { type: 'category', data: cmp.map((s) => s.id) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ name: i18n.t('before'), type: 'bar', itemStyle: { color: tk.axis }, data: cmp.map((s) => s.views.before.per_day) },
      { name: i18n.t('after'), type: 'bar', itemStyle: { color: COLORS.obs }, data: cmp.map((s) => s.views.after.per_day) }],
  }), { aria: i18n.t('up3_title') });

  const why = (s) => {
    const v = s.views;
    if (v.comparable) return i18n.t('cmp_ok');
    if (!v.before || !v.after) return i18n.t('cmp_no_obs', { w: R.window_days, tol: R.tolerance_days });
    return i18n.t('cmp_rounded');
  };
  const rows = series.map((s) => [s.id, `${i18n.date(s.from)} – ${i18n.date(s.to)}`, i18n.t('n_days', { n: s.bracket_days }), `+${i18n.num(s.added)}`,
    s.rel == null ? '—' : i18n.pct(s.rel, 0), s.steps,
    s.views.before ? i18n.num(s.views.before.per_day, 0) : '—', s.views.after ? i18n.num(s.views.after.per_day, 0) : '—',
    s.views.ratio == null ? '—' : '×' + i18n.num(s.views.ratio, 2), { t: why(s), l: true }]);
  const crows = corr.map((c) => [i18n.t('m_' + c.metric), `${i18n.date(c.from)} – ${i18n.date(c.to)}`, i18n.num(c.v0), i18n.num(c.v1), i18n.num(c.delta), i18n.t('n_days', { n: c.days })]);

  main.append(h('div', { class: 'qs-grid' }, filters(ctx, { counter: false }),
    card({ title: i18n.t('up1_title'), source: i18n.t('src_profile'), testid: 'up-1',
      body: obs.length ? cntEl : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')), note: i18n.t('up1_note') }),
    card({ title: i18n.t('up2_title'), sub: `${series.length}`, source: i18n.t('src_profile'), testid: 'up-2',
      note: i18n.t('up2_note', { abs: R.min_abs, rel: i18n.pct(R.min_rel, 0), merge: R.merge_days, w: R.window_days, tol: R.tolerance_days }),
      body: series.length ? table([i18n.t('col_series'), i18n.t('col_bracket'), i18n.t('col_dating'), i18n.t('col_added'), i18n.t('col_rel'), i18n.t('col_steps'),
        i18n.t('col_before'), i18n.t('col_after'), i18n.t('col_ratio'), { t: i18n.t('col_cmp'), l: true }], rows, 'series-table')
        : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')) }),
    card({ title: i18n.t('up3_title'), sub: i18n.t('avg_per_day'), source: i18n.t('src_profile'), cls: 'qs-col-6', testid: 'up-3',
      body: cmp.length ? baEl : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('no_comparable')), note: i18n.t('up3_note') }),
    card({ title: i18n.t('up4_title'), sub: `${corr.length}`, cls: 'qs-col-6', testid: 'up-4', note: i18n.t('up4_note'),
      body: corr.length ? table([i18n.t('col_metric'), i18n.t('col_bracket'), i18n.t('col_v0'), i18n.t('col_v1'), i18n.t('col_change'), i18n.t('col_days')], crows, 'corrections-table')
        : h('p', { class: 'qs-card__sub' }, i18n.t('none')) }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'up-limits', html: i18n.t('up_limits') })));
  if (model.catalog) renderCatalog(main, ctx);                // Stage 10b: actual upload dates of the catalogue
}
