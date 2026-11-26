// Section 1 — Overview: who recorded what, headline results with uncertainty, final wins vs the 50 % benchmark.
import { h } from '../../../components/core.js';
import { card, chartBox, src, PALETTE } from './common.js';
import { runModel } from './model.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const s = ctx.stats();
  const k = s.kpi;
  const ci = (c, fmt) => (c ? `[${fmt(c[0])}; ${fmt(c[1])}]` : '');
  const kpi = (id, label, value, meta) => h('div', { class: 'qs-card qs-col-3 qs-kpi', 'data-testid': `kpi-${id}` },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value' }, value), h('span', { class: 'qs-kpi__meta' }, meta));
  const pct = (v) => i18n.pct(v, 1);
  const wr = k.winrate, mw = k.mean_wins, p12 = k.p12;
  const author = model.meta.funnel.find((f) => f.step === 'analytic_runs').runs;

  // final wins: observed (confirmed results) vs theory at 50 % and at the observed fight win rate
  const dist = s.wins_dist, nFinal = dist.reduce((a, b) => a + b, 0);
  const th50 = runModel(0.5).dist, thObs = wr ? runModel(wr[2]).dist : null;
  const c1 = chartBox('qs-chart--tall', { 'data-testid': 'ov-dist-chart' });
  host.mount(c1, (tk) => ({
    legend: { top: 0 }, grid: { top: 40, bottom: 30 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : pct(v)) },
    xAxis: { type: 'category', name: i18n.t('final_wins'), nameLocation: 'middle', nameGap: 26, data: dist.map((_, i) => String(i)) },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [
      { name: i18n.t('observed_runs', { n: i18n.num(nFinal) }), type: 'bar', data: dist.map((v) => (nFinal ? v / nFinal : null)), itemStyle: { color: tk.accent } },
      { name: i18n.t('theory_at', { p: '50%' }), type: 'line', data: th50, symbol: 'circle', symbolSize: 5, itemStyle: { color: PALETTE.theory }, lineStyle: { type: 'dashed' } },
      thObs ? { name: i18n.t('theory_at', { p: pct(wr[2]) }), type: 'line', data: thObs, symbol: 'circle', symbolSize: 5, itemStyle: { color: PALETTE.theory2 } } : null,
    ].filter(Boolean),
  }), { aria: i18n.t('ov_dist_title') });

  // history of the self-collected data: runs per month (whole period; author's analytical runs)
  const months = Object.entries(model.meta.runs_by_month);
  const c2 = chartBox('', { 'data-testid': 'ov-months-chart' });
  host.mount(c2, (tk) => ({
    tooltip: { trigger: 'axis' }, grid: { top: 16 },
    xAxis: { type: 'category', data: months.map(([m]) => i18n.monthYear(m + '-01')) },
    yAxis: { type: 'value', minInterval: 1 },
    series: [{ name: i18n.t('runs'), type: 'bar', data: months.map(([, v]) => v), itemStyle: { color: tk.accent } }],
  }), { aria: i18n.t('ov_months_title') });

  const f = model.meta.funnel;
  const rows = f.map((x) => h('tr', {}, h('td', { class: 'l' }, i18n.t('funnel_' + x.step)), h('td', {}, i18n.num(x.runs))));

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-how-to-read', html: i18n.t('ov_how_to_read', { runs: i18n.num(author), others: i18n.num(model.meta.recorders.other_main_runs) }) }),
    kpi('runs', i18n.t('kpi_runs'), i18n.num(s.n.runs), i18n.t('kpi_runs_meta', { final: i18n.num(s.n.final), fights: i18n.num(s.n.fights) })),
    kpi('winrate', i18n.t('kpi_winrate'), wr ? pct(wr[2]) : i18n.t('na'),
      wr ? i18n.t('kpi_winrate_meta', { ci: ci([wr[3], wr[4]], pct), cci: ci(k.winrate_cluster_ci, pct) }) : ''),
    kpi('mean-wins', i18n.t('kpi_mean_wins'), mw ? i18n.num(mw[1], 2) : i18n.t('na'),
      mw ? i18n.t('kpi_mean_wins_meta', { ci: ci([mw[2], mw[3]], (v) => i18n.num(v, 2)), base: i18n.num(runModel(0.5).expectedWins, 2) }) : ''),
    kpi('p12', i18n.t('kpi_p12'), p12 ? pct(p12[2]) : i18n.t('na'),
      p12 ? i18n.t('kpi_p12_meta', { k: i18n.num(p12[0]), n: i18n.num(p12[1]), ci: ci([p12[3], p12[4]], pct), base: pct(runModel(0.5).p12) }) : ''),
    card({ title: i18n.t('ov_dist_title'), source: src(ctx, 'final'), body: c1, note: i18n.t('ov_dist_note'), cls: 'qs-col-8', testid: 'ov-dist' }),
    card({ title: i18n.t('ov_funnel_title'), source: i18n.t('src_s2') + ' · ' + i18n.t('whole_period_all_patches'),
      body: h('div', { class: 'qs-table-wrap' }, h('table', { class: 'qs-table', 'data-testid': 'funnel-table' }, h('tbody', {}, rows))),
      note: i18n.t('ov_funnel_note'), cls: 'qs-col-4', testid: 'ov-funnel' }),
    card({ title: i18n.t('ov_months_title'), source: i18n.t('src_s2') + ' · ' + i18n.t('subset_runs') + ' · ' + i18n.t('whole_period_all_patches'),
      body: c2, note: i18n.t('ov_months_note'), testid: 'ov-months' }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ov-bias-note', html: i18n.t('ov_bias_note') })));
}
