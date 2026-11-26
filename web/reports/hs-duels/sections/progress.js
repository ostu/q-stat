// Section 4 — Course of the run: win rate by fight number with survival, the theoretical run calculator, duration.
import { h } from '../../../components/core.js';
import { sortableTable } from '../../../components/widgets.js';
import { card, chartBox, src, ent, sizeClass, PALETTE } from './common.js';
import { runModel } from './model.js';

export function render(main, ctx) {
  const { i18n, host, state, model } = ctx;
  const s = ctx.stats();
  const pct = (v, d = 1) => i18n.pct(v, d);
  const grid = h('div', { class: 'qs-grid' });
  main.append(grid);

  // 1. win rate by fight number + how many runs reached each fight (complete logs only)
  const ks = Array.from({ length: 14 }, (_, i) => String(i + 1));
  const bf = s.by_fight;
  const c1 = chartBox('qs-chart--tall', { 'data-testid': 'by-fight-chart' });
  host.mount(c1, (tk) => ({
    legend: { top: 0 }, grid: [{ top: 40, height: '50%', left: 8, right: 36, containLabel: true }, { top: '72%', bottom: 30, left: 8, right: 36, containLabel: true }],
    tooltip: { trigger: 'axis', formatter: (ps) => {
      const i = ps[0].dataIndex, c = bf[i];
      return `${i18n.t('fight_n', { n: i + 1 })}<br>` + (c ? (sizeClass(ctx, c[1]) === 'hidden' ? i18n.t('hidden_cell', { n: c[1], min: model.meta.thresholds.min_show })
        : `${pct(c[2])} [${pct(c[3])}; ${pct(c[4])}] · ${i18n.t('n_fights', { n: c[1] })}`) : i18n.t('na')) + `<br>${i18n.t('runs_reached', { n: s.reach[i] })}`;
    } },
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: [{ type: 'category', data: ks, gridIndex: 0 }, { type: 'category', data: ks, gridIndex: 1, name: i18n.t('fight_number'), nameLocation: 'middle', nameGap: 24 }],
    yAxis: [{ type: 'value', gridIndex: 0, min: 0.3, max: 1, axisLabel: { formatter: (v) => pct(v, 0) } }, { type: 'value', gridIndex: 1, minInterval: 1 }],
    series: [
      { name: i18n.t('ci95'), type: 'custom', xAxisIndex: 0, yAxisIndex: 0, silent: true, renderItem: (p, api) => {
        const x = api.coord([api.value(0), 0])[0], y1 = api.coord([0, api.value(1)])[1], y2 = api.coord([0, api.value(2)])[1];
        return { type: 'line', shape: { x1: x, y1, x2: x, y2 }, style: { stroke: tk.text2, lineWidth: 1.5 } };
      }, data: bf.map((c, i) => (c && sizeClass(ctx, c[1]) !== 'hidden' ? [i, c[3], c[4]] : [i, null, null])), encode: { x: 0, y: [1, 2] } },
      { name: i18n.t('winrate'), type: 'line', xAxisIndex: 0, yAxisIndex: 0, connectNulls: false, symbolSize: 7, itemStyle: { color: tk.accent },
        data: bf.map((c) => (c && sizeClass(ctx, c[1]) !== 'hidden' ? { value: c[2], itemStyle: { opacity: sizeClass(ctx, c[1]) === 'small' ? 0.45 : 1 } } : null)),
        markLine: { symbol: 'none', silent: true, lineStyle: { color: tk.muted, type: 'dashed' }, label: { formatter: '50%', color: tk.muted }, data: [{ yAxis: 0.5 }] } },
      { name: i18n.t('runs_reached_label'), type: 'bar', xAxisIndex: 1, yAxisIndex: 1, data: s.reach, itemStyle: { color: tk.nodata } },
    ],
  }), { aria: i18n.t('pr_fight_title') });
  grid.append(card({ title: i18n.t('pr_fight_title'), source: src(ctx, 'sequence'), body: c1, note: i18n.t('pr_fight_note'), testid: 'pr-fight' }));

  // 2. theoretical calculator
  const obs = s.kpi.winrate ? s.kpi.winrate[2] : null;
  const pNow = () => Math.min(0.8, Math.max(0.3, Number(state.get('p')) / 100 || 0.5));
  const range = h('input', { type: 'range', min: 30, max: 80, step: 0.1, value: pNow() * 100, 'aria-label': i18n.t('model_p'), 'data-testid': 'model-range' });
  const pLabel = h('strong', { 'data-testid': 'model-p-label' });
  const obsBtn = obs == null ? null : h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'model-observed',
    onclick: () => state.set({ p: (obs * 100).toFixed(1) }) }, i18n.t('use_observed', { p: pct(obs) }));
  const b50 = h('button', { type: 'button', class: 'qs-btn', onclick: () => state.set({ p: '50' }) }, '50%');
  range.addEventListener('input', () => state.set({ p: range.value }));
  const out = { ew: h('span', { class: 'qs-kpi__value', 'data-testid': 'model-ew' }), p12: h('span', { class: 'qs-kpi__value', 'data-testid': 'model-p12' }),
    ef: h('span', { class: 'qs-kpi__value', 'data-testid': 'model-ef' }), el: h('span', { class: 'qs-kpi__value', 'data-testid': 'model-el' }) };
  const kbox = (key, label) => h('div', { class: 'qs-kpi qs-col-3' }, h('span', { class: 'qs-kpi__label' }, label), out[key]);
  const reachTable = h('tbody');
  const dist = s.wins_dist, nFinal = dist.reduce((a, b) => a + b, 0);
  const m1 = chartBox('', { 'data-testid': 'model-dist-chart' }), m2 = chartBox('', { 'data-testid': 'model-reach-chart' });
  const it1 = host.mount(m1, (tk) => ({
    legend: { top: 0 }, grid: { top: 40, bottom: 30 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : pct(v)) },
    xAxis: { type: 'category', data: dist.map((_, i) => String(i)), name: i18n.t('final_wins'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => pct(v, 0) } },
    series: [{ name: i18n.t('observed_runs', { n: i18n.num(nFinal) }), type: 'bar', data: dist.map((v) => (nFinal ? v / nFinal : null)), itemStyle: { color: tk.nodata } },
      { name: i18n.t('theory_at', { p: pct(pNow()) }), type: 'line', data: runModel(pNow()).dist, symbolSize: 6, itemStyle: { color: tk.accent } }],
  }), { aria: i18n.t('model_dist_title') });
  const it2 = host.mount(m2, (tk) => {
    const m = runModel(pNow());
    const total = s.reach[0] || 0;
    return {
      legend: { top: 0 }, grid: { top: 40, bottom: 30 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : pct(v)) },
      xAxis: { type: 'category', data: ks, name: i18n.t('fight_number'), nameLocation: 'middle', nameGap: 26 },
      yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => pct(v, 0) } },
      series: [{ name: i18n.t('observed_reach'), type: 'bar', data: s.reach.map((v) => (total ? v / total : null)), itemStyle: { color: tk.nodata } },
        { name: i18n.t('theory_reach', { p: pct(pNow()) }), type: 'line', data: m.reachFight, symbolSize: 6, itemStyle: { color: PALETTE.theory2 } }],
    };
  }, { aria: i18n.t('model_reach_title') });
  const update = () => {
    const p = pNow(), m = runModel(p);
    range.value = p * 100;
    pLabel.textContent = pct(p);
    out.ew.textContent = i18n.num(m.expectedWins, 2);
    out.p12.textContent = pct(m.p12, 2);
    out.ef.textContent = i18n.num(m.expectedFights, 2);
    out.el.textContent = i18n.num(m.expectedLosses, 2);
    reachTable.replaceChildren(...m.reachWins.slice(1).map((v, i) => h('tr', {}, h('td', { class: 'l' }, i18n.t('at_least_wins', { k: i + 1 })), h('td', {}, pct(v, 2)))));
    host.render(it1, { update: true });
    host.render(it2, { update: true });
  };
  ctx.onUpdate(update);
  const calc = h('div', { class: 'qs-grid', 'data-testid': 'model-calculator' },
    h('div', { class: 'qs-col-12 qs-controls' }, h('label', { class: 'qs-field', style: { flex: '1 1 320px' } }, i18n.t('model_p'), range, pLabel), b50, obsBtn),
    kbox('ew', i18n.t('model_ew')), kbox('p12', i18n.t('model_p12')), kbox('ef', i18n.t('model_ef')), kbox('el', i18n.t('model_el')),
    h('div', { class: 'qs-col-8' }, h('h3', { class: 'qs-card__title' }, i18n.t('model_dist_title')), m1),
    h('div', { class: 'qs-col-4' }, h('h3', { class: 'qs-card__title' }, i18n.t('model_reachwins_title')),
      h('div', { class: 'qs-table-wrap', style: { maxHeight: 'none' } }, h('table', { class: 'qs-table', 'data-testid': 'model-reach-table' }, reachTable))),
    h('div', { class: 'qs-col-12' }, h('h3', { class: 'qs-card__title' }, i18n.t('model_reach_title')), m2));
  grid.append(card({ title: i18n.t('model_title'), source: i18n.t('model_source') + ' · ' + src(ctx, 'final'), body: calc,
    note: i18n.t('model_assumptions', { e50: i18n.num(runModel(0.5).expectedWins, 2) }), testid: 'pr-model' }));
  update();

  // 3. duration (turns) — fights with a valid code
  const tw = s.turns.win, tl = s.turns.loss;
  const maxT = Math.max(0, ...Object.keys(tw).map(Number), ...Object.keys(tl).map(Number));
  const tks = Array.from({ length: maxT + 1 }, (_, i) => i);
  const nw = Object.values(tw).reduce((a, b) => a + b, 0), nl = Object.values(tl).reduce((a, b) => a + b, 0);
  const t1 = chartBox('', { 'data-testid': 'turns-chart' });
  host.mount(t1, (tk) => ({
    legend: { top: 0 }, grid: { top: 40, bottom: 30 }, tooltip: { trigger: 'axis', valueFormatter: (v) => pct(v) },
    xAxis: { type: 'category', data: tks.map(String), name: i18n.t('turns'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => pct(v, 0) } },
    series: [{ name: i18n.t('wins_n', { n: i18n.num(nw) }), type: 'bar', data: tks.map((t) => (nw ? (tw[t] || 0) / nw : 0)), itemStyle: { color: tk.accent } },
      { name: i18n.t('losses_n', { n: i18n.num(nl) }), type: 'bar', data: tks.map((t) => (nl ? (tl[t] || 0) / nl : 0)), itemStyle: { color: tk.danger } }],
  }), { aria: i18n.t('pr_turns_title') });
  grid.append(card({ title: i18n.t('pr_turns_title'), source: src(ctx, 'opponents'), body: t1, note: i18n.t('pr_turns_note'), cls: 'qs-col-6', testid: 'pr-turns' }));
  const q = (x) => (x ? `${i18n.num(x[2], 0)} (${i18n.num(x[1], 0)}–${i18n.num(x[3], 0)})` : null);
  const trows = Object.entries(s.turns_by_class).map(([id, v]) => ({ id, name: ent(ctx, id), nw: v.win?.[0] || 0, mw: v.win, ml: v.loss, nl: v.loss?.[0] || 0 }))
    .filter((r) => r.nw >= model.meta.thresholds.min_show);
  const tt = sortableTable({ i18n, testid: 'turns-table', initialSort: { key: 'nw', dir: -1 }, rows: trows, columns: [
    { key: 'name', label: i18n.t('recorder_class') }, { key: 'nw', label: i18n.t('col_wins_n'), fmt: (r) => i18n.num(r.nw) },
    { key: 'mw', label: i18n.t('col_turns_win'), fmt: (r) => q(r.mw), sortValue: (r) => r.mw?.[2] },
    { key: 'ml', label: i18n.t('col_turns_loss'), fmt: (r) => (r.nl >= model.meta.thresholds.min_show ? q(r.ml) : i18n.t('n_only', { n: r.nl })), sortValue: (r) => r.ml?.[2] }] });
  grid.append(card({ title: i18n.t('pr_turns_class_title'), source: src(ctx, 'opponents'), body: tt, note: i18n.t('pr_turns_class_note', { min: model.meta.thresholds.min_show }), cls: 'qs-col-6', testid: 'pr-turns-class' }));
}
