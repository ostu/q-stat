// Section 5 — Statistical distributions: turnout × candidate share (2-D, weighted by voters), integer percentages
// against reproducible baselines, robust outliers within ТИК, precinct correspondence between days and the
// sensitivity of aggregate shares to precinct-selection criteria (incl. the 2018 historical rule). Observed facts,
// statistical results and hypotheses are kept apart; anomalies are never presented as evidence of violations.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, table, filters, dayIndex, filterRows, sums, tikName, candName, pct, srcProtocols, C, kpi } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const S = model.stats, M = model.meta;
  const di = dayIndex(ctx), day = model.days[di];
  const nc = day.candidates.length;
  const ci = Math.min(nc - 1, Math.max(0, Number(state.get('cand')) || 0));
  const cand = day.candidates[ci];
  const rows = filterRows(ctx, day.rows).filter((o) => o.reg > 0 && o.boxes > 0);

  // 1. 2-D turnout × share (2 pp bins), weight = registered voters
  const B = 50;
  const grid = new Map();
  for (const o of rows) {
    const x = Math.min(B - 1, Math.floor((o.issued / o.reg) * B)), y = Math.min(B - 1, Math.floor((o.votes[ci] / o.boxes) * B));
    grid.set(`${x}|${y}`, (grid.get(`${x}|${y}`) || 0) + o.reg);
  }
  const hm = [...grid].map(([k, v]) => [...k.split('|').map(Number), v]);
  const vmax = Math.max(1, ...hm.map((d) => d[2]));
  const hmEl = chartBox('qs-chart--xl');
  host.mount(hmEl, (tk) => ({
    tooltip: { formatter: (p) => `${i18n.t('m_turnout')}: ${p.data[0] * 2}–${p.data[0] * 2 + 2}%<br>${candName(i18n, cand)}: ${p.data[1] * 2}–${p.data[1] * 2 + 2}%<br>${i18n.t('u_voters')}: <b>${i18n.num(p.data[2])}</b>` },
    grid: { left: 8, right: 16, top: 16, bottom: 56, containLabel: true },
    xAxis: { type: 'category', data: Array.from({ length: B }, (_, i) => i * 2), name: i18n.t('ax_turnout_pct'), nameLocation: 'middle', nameGap: 24, axisLabel: { interval: 4 } },
    yAxis: { type: 'category', data: Array.from({ length: B }, (_, i) => i * 2), name: i18n.t('ax_share_pct'), axisLabel: { interval: 4 } },
    visualMap: { min: 0, max: vmax, calculable: false, orient: 'horizontal', left: 'center', bottom: 0, itemWidth: 10, itemHeight: 120, textStyle: { color: tk.text2, fontSize: 10 },
      inRange: { color: document.documentElement.getAttribute('data-theme') === 'dark' ? ['#1b2a3d', '#3f7fb8', '#cfe6ff'] : ['#f7fbff', '#6baed6', '#08306b'] },
      formatter: (v) => i18n.compact(v) },
    series: [{ type: 'heatmap', data: hm, progressive: 0 }],
  }), { aria: i18n.t('st_2d_title') });

  // 2. integer percentages
  const model_ = ['own', 'smoothed', 'tik'].includes(state.get('imodel')) ? state.get('imodel') : 'own';
  const ip = S.integer_percent.filter((r) => r.min_size === 100 && r.model === model_);
  const ipEl = chartBox();
  const cats = ip.map((r) => `${i18n.date(r.day)}\n${i18n.t('ip_' + r.measure)}`);
  host.mount(ipEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } }, legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: cats, axisLabel: { fontSize: 10, interval: 0 } }, yAxis: { type: 'value', name: i18n.t('u_uik') },
    series: [{ name: i18n.t('ip_observed'), type: 'bar', itemStyle: { color: C.turnout }, data: ip.map((r) => r.observed) },
      { name: i18n.t('ip_expected'), type: 'bar', itemStyle: { color: C.muted }, data: ip.map((r) => r.expected_mean) },
      { name: '±2σ', type: 'custom', renderItem: (params, api) => {
        const x = api.value(0), lo = api.coord([x, api.value(1)]), hi = api.coord([x, api.value(2)]);
        return { type: 'line', shape: { x1: lo[0] + 10, y1: lo[1], x2: hi[0] + 10, y2: hi[1] }, style: { stroke: tk.text, lineWidth: 1.5 } };
      }, data: ip.map((r, i) => [i, r.expected_mean - 2 * r.expected_sd, r.expected_mean + 2 * r.expected_sd]), z: 5 }],
  }), { aria: i18n.t('st_ip_title') });
  const ipRows = S.integer_percent.filter((r) => r.model === model_ || r.min_size !== 100).filter((r) => r.model === model_ || r.model === 'own')
    .filter((r) => (r.min_size === 100 ? r.model === model_ : r.model === 'own'))
    .map((r) => [i18n.date(r.day), i18n.t('ip_' + r.measure), `≥ ${r.min_size}`, i18n.t('im_' + r.model), i18n.num(r.n_precincts), i18n.num(r.observed),
      `${i18n.num(r.expected_mean, 1)} ± ${i18n.num(r.expected_sd, 1)}`, r.z == null ? '—' : i18n.num(r.z, 2), i18n.num(r.p_upper, 3)]);

  // 3. outliers within ТИК (robust z)
  const zKey = state.get('zday') === '0' ? 'zt' : 'zdt';
  const zRows = (zKey === 'zt' ? day.rows : model.days[1].rows).filter((o) => o[zKey] != null && Math.abs(o[zKey]) > S.outliers.threshold)
    .sort((a, b) => Math.abs(b[zKey]) - Math.abs(a[zKey]));
  const outTable = zRows.slice(0, 200).map((o) => [i18n.num(o.uik), tikName(i18n, model.tiks[o.tik]), i18n.num(o.reg), pct(i18n, o.issued / o.reg, 1),
    i18n.num(o[zKey], 1), o.special ? i18n.t('yes') : '']);

  // 4. correspondence
  const corr = M.correspondence;
  const corrRows = [
    [i18n.t('corr_runoff'), i18n.num(corr.runoff_vs_first.runoff.matched || 0), i18n.num(corr.runoff_vs_first.runoff.uncertain || 0), i18n.num(corr.runoff_vs_first.runoff.new || 0),
      i18n.num(corr.runoff_vs_first.first_only.absent || 0), i18n.num(corr.runoff_vs_first.first_only.annulled || 0)],
    [i18n.t('corr_repeat'), i18n.num(corr.repeat_vs_first.repeat.matched || 0), i18n.num(corr.repeat_vs_first.repeat.uncertain || 0), i18n.num(corr.repeat_vs_first.repeat.new || 0),
      i18n.num(corr.repeat_vs_first.first_only.absent || 0), '—'],
  ];

  // 5. sensitivity analysis (runoff)
  const run = model.days[1];
  const base = S.sensitivity.find((s) => s.id === 'baseline');
  const scen = S.sensitivity.find((s) => s.id === state.get('scen')) || S.sensitivity.find((s) => s.id === 'hist2018');
  const sRows = S.sensitivity.map((s) => [{ t: i18n.t('sc_' + s.id), l: true }, i18n.num(s.excluded_uik), i18n.num(s.excluded_new_or_uncertain), i18n.num(s.excluded_registered),
    ...run.candidates.map((c) => i18n.num(s.excluded_votes[c.id])), ...run.candidates.map((c) => pct(i18n, s.remaining.candidates[c.id].of_boxes, 2)),
    ...run.candidates.map((c) => (s.id === 'baseline' ? '—' : `${s.delta_pp_of_boxes[c.id] >= 0 ? '+' : ''}${i18n.num(s.delta_pp_of_boxes[c.id], 2)}`))]);
  const exEl = chartBox();
  const exT = Object.entries(scen.excluded_by_tik);
  host.mount(exEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } }, grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    yAxis: { type: 'category', inverse: true, data: exT.map(([k]) => tikName(i18n, model.tiks.find((t) => t.id === k))), axisLabel: { fontSize: 10, width: 150, overflow: 'truncate' } },
    xAxis: { type: 'value', name: i18n.t('u_uik'), minInterval: 1 }, series: [{ type: 'bar', itemStyle: { color: C.excl }, data: exT.map(([, v]) => v) }],
  }), { aria: i18n.t('sc_tik_title') });
  const official = h('div', { class: 'v18-official', 'data-testid': 'sc-official', html: i18n.t('sc_official', {
    a: candName(i18n, run.candidates[0]), av: pct(i18n, base.remaining.candidates[run.candidates[0].id].of_boxes, 2),
    b: candName(i18n, run.candidates[1]), bv: pct(i18n, base.remaining.candidates[run.candidates[1].id].of_boxes, 2) }) });
  const hist2018 = S.sensitivity.find((s) => s.id === 'hist2018');

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'st-intro', html: i18n.t('st_intro') }),
    filters(ctx, { size: true, special: true, group: true }),
    h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
      select(day.candidates.map((c, i) => [String(i), candName(i18n, c)]), String(ci), (v) => state.set({ cand: v }), i18n.t('f_cand'), { 'data-testid': 'f-cand' })),
    card({ title: i18n.t('st_2d_title'), sub: `${i18n.date(day.date)} · ${candName(i18n, cand)} · ${i18n.t('denom_boxes')} · ${i18n.t('w_voters')}`, source: srcProtocols(i18n),
      testid: 'st-2d', body: hmEl, note: i18n.t('st_2d_note'), alt: i18n.t('alt_2d') }),
    card({ title: i18n.t('st_ip_title'), source: srcProtocols(i18n) + ' · ' + i18n.t('ip_seed', { seed: S.seed, trials: S.trials }), testid: 'st-ip',
      tools: select(['own', 'smoothed', 'tik'].map((m) => [m, i18n.t('im_' + m)]), model_, (v) => state.set({ imodel: v }), i18n.t('f_model'), { 'data-testid': 'f-imodel' }),
      body: h('div', {}, ipEl, table([i18n.t('col_day'), i18n.t('col_measure'), i18n.t('col_minsize'), i18n.t('col_model'), i18n.t('m_uik'), i18n.t('ip_observed'),
        i18n.t('ip_expected'), 'z', 'p'], ipRows, 'ip-table')), note: i18n.t('st_ip_note'), alt: i18n.t('alt_ip') }),
    card({ title: i18n.t('st_out_title'), sub: i18n.t('out_n', { n: i18n.num(zRows.length) }), source: srcProtocols(i18n), testid: 'st-out',
      tools: select([['0', i18n.t('z_turnout_day')], ['1', i18n.t('z_dturnout')]], state.get('zday') === '0' ? '0' : '1', (v) => state.set({ zday: v }), i18n.t('f_zmetric'), { 'data-testid': 'f-zday' }),
      body: h('div', { class: 'v18-scroll' }, table([i18n.t('col_uik'), i18n.t('col_tik'), i18n.t('m_registered'), i18n.t('m_turnout'), 'z', i18n.t('col_special')], outTable, 'outlier-table')),
      note: i18n.t('st_out_note', { z: S.outliers.threshold, min: S.outliers.min_tik }), alt: i18n.t('alt_outliers') }),
    card({ title: i18n.t('st_corr_title'), source: srcProtocols(i18n), testid: 'st-corr',
      body: table([{ t: i18n.t('col_pair'), l: true }, i18n.t('cat_matched'), i18n.t('cat_uncertain'), i18n.t('cat_new'), i18n.t('cat_absent'), i18n.t('cat_annulled')], corrRows, 'corr-table'),
      note: i18n.t('st_corr_note', { rel: corr.tolerance.relative * 100, abs: corr.tolerance.absolute, med: i18n.num(corr.list_change_matched.median), gt: i18n.num(corr.list_change_matched.abs_gt_50) }) }),
    h('h2', { class: 'qs-col-12 v18-section-title', 'data-testid': 'sc-heading' }, i18n.t('sc_heading')),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'sc-intro', html: i18n.t('sc_intro') }),
    h('div', { class: 'qs-col-12' }, official),
    card({ title: i18n.t('sc_table_title'), source: srcProtocols(i18n), testid: 'sc-table',
      body: table([{ t: i18n.t('col_scenario'), l: true }, i18n.t('sc_excl_uik'), i18n.t('sc_excl_new'), i18n.t('sc_excl_reg'),
        ...run.candidates.map((c) => i18n.t('sc_excl_votes', { c: candName(i18n, c) })), ...run.candidates.map((c) => i18n.t('sc_share', { c: candName(i18n, c) })),
        ...run.candidates.map((c) => i18n.t('sc_delta', { c: candName(i18n, c) }))], sRows, 'sensitivity-table'), note: i18n.t('sc_table_note') }),
    card({ title: i18n.t('sc_tik_title'), sub: i18n.t('sc_' + scen.id), source: srcProtocols(i18n), cls: 'qs-col-6', testid: 'sc-tik',
      tools: select(S.sensitivity.filter((s) => s.id !== 'baseline').map((s) => [s.id, i18n.t('sc_' + s.id)]), scen.id, (v) => state.set({ scen: v }), i18n.t('f_scenario'), { 'data-testid': 'f-scen' }),
      body: exEl, note: i18n.t('sc_tik_note') }),
    card({ title: i18n.t('sc_2018_title'), cls: 'qs-col-6', testid: 'sc-2018', body: h('div', { class: 'qs-prose', html: i18n.t('sc_2018_html', {
      a: candName(i18n, run.candidates[0]), b: candName(i18n, run.candidates[1]),
      a18: pct(i18n, hist2018.display_2018_inconsistent[run.candidates[0].id], 2), b18: pct(i18n, hist2018.display_2018_inconsistent[run.candidates[1].id], 2),
      ac: pct(i18n, hist2018.remaining.candidates[run.candidates[0].id].of_boxes, 2), bc: pct(i18n, hist2018.remaining.candidates[run.candidates[1].id].of_boxes, 2),
      n: hist2018.excluded_uik, nn: hist2018.excluded_new_or_uncertain }) }), alt: i18n.t('alt_rule') })));
}
