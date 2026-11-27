// Section 4 — Candidate results within each voting day: absolute votes and shares with three explicit denominators,
// territorial comparison, precinct distributions, and the first round → runoff comparison on matched precincts
// (aggregate shares of the same precincts — not individual vote transfers). December is a separate event.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, table, filters, dayIndex, denom, filterRows, sums, share, den, hist, tikName, candName, pct, srcProtocols, DENOMS } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const di = dayIndex(ctx), day = model.days[di], d = denom(ctx);
  const nc = day.candidates.length;
  const ci = Math.min(nc - 1, Math.max(0, Number(state.get('cand')) || 0));
  const cand = day.candidates[ci];
  const rows = filterRows(ctx, day.rows);
  const t = sums(day.rows, nc);
  const weighted = state.get('weight') !== 'uik';

  const absRows = day.candidates.map((c, i) => [{ t: candName(i18n, c), l: true }, i18n.num(t.votes[i]), ...DENOMS.map((dd) => pct(i18n, share(t, i, dd), 2))]);
  absRows.push([{ t: i18n.t('m_invalid'), l: true }, i18n.num(t.inv), pct(i18n, t.inv / t.boxes, 2), '—', pct(i18n, t.inv / t.reg, 2)]);
  absRows.push([{ t: i18n.t('not_voted'), l: true }, i18n.num(t.reg - t.issued), '—', '—', pct(i18n, (t.reg - t.issued) / t.reg, 2)]);

  const tikEl = chartBox('qs-chart--xl');
  const tiks = model.tiks.map((tk, i) => ({ tk, i, s: sums(day.rows.filter((o) => o.tik === i), nc) })).filter((x) => x.s.n);
  host.mount(tikEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => pct(i18n, v, 1) },
    legend: { top: 0, type: 'scroll' }, grid: { left: 8, right: 24, top: 30, bottom: 8, containLabel: true },
    yAxis: { type: 'category', data: tiks.map((x) => tikName(i18n, x.tk)), inverse: true, axisLabel: { fontSize: 10, width: 160, overflow: 'truncate' } },
    xAxis: { type: 'value', max: d === 'registered' ? null : 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: day.candidates.map((c, i) => ({ name: candName(i18n, c), type: 'bar', stack: d === 'registered' ? null : 'all', itemStyle: { color: c.color },
      data: tiks.map((x) => share(x.s, i, d)) })),
  }), { aria: i18n.t('ca_tik_title') });

  const dEl = chartBox('qs-chart--tall');
  const hv = hist(rows.filter((o) => den(o.__t || (o.__t = sums([o], nc)), d) > 0), (o) => share(o.__t, ci, d), (o) => (weighted ? den(o.__t, d) : 1));
  host.mount(dEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (ps) => `${ps[0].dataIndex}–${ps[0].dataIndex + 1}%: <b>${i18n.num(ps[0].value)}</b>` },
    grid: { left: 8, right: 16, top: 24, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: hv.map((_, i) => i), name: i18n.t('ax_share_pct'), nameLocation: 'middle', nameGap: 26, axisLabel: { interval: 9 } },
    yAxis: { type: 'value', name: weighted ? i18n.t('u_' + d) : i18n.t('u_uik'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', barCategoryGap: 0, itemStyle: { color: cand.color }, data: hv }],
  }), { aria: i18n.t('ca_dist_title') });

  // first round → runoff on matched precincts (only for the runoff day)
  let scatter = null;
  if (day.kind === 'runoff') {
    const first = model.byKey[0], fday = model.days[0];
    const fi = fday.candidates.findIndex((c) => c.id === cand.id);
    const pts = rows.filter((o) => o.match === 'matched').map((o) => [first.get(`${o.tik}|${o.uik}`), o]).filter(([a, b]) => a && a.boxes && b.boxes)
      .map(([a, b]) => ({ value: [a.votes[fi] / a.boxes, b.votes[ci] / b.boxes], r: b.reg, u: b.uik }));
    const sEl = chartBox('qs-chart--tall');
    host.mount(sEl, (tk) => ({
      tooltip: { trigger: 'item', formatter: (p) => `${i18n.t('uik_n', { n: p.data.u })}<br>09.09: ${pct(i18n, p.data.value[0], 1)} → 16.09: ${pct(i18n, p.data.value[1], 1)}` },
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: { type: 'value', min: 0, max: 1, name: i18n.t('ax_first_share', { c: candName(i18n, cand) }), nameLocation: 'middle', nameGap: 26, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      yAxis: { type: 'value', min: 0, max: 1, name: i18n.t('ax_runoff_share'), axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: [{ type: 'scatter', large: true, symbolSize: (v, p) => 2 + 6 * Math.sqrt(p.data.r / 3000), itemStyle: { color: cand.color, opacity: 0.45 }, data: pts },
        { type: 'line', silent: true, showSymbol: false, data: [[0, 0], [1, 1]], lineStyle: { type: 'dashed', color: tk.axis, width: 1 }, tooltip: { show: false } }],
    }), { aria: i18n.t('ca_scatter_title') });
    scatter = card({ title: i18n.t('ca_scatter_title'), sub: i18n.t('matched_n', { n: i18n.num(pts.length) }), source: srcProtocols(i18n), testid: 'ca-scatter', body: sEl,
      note: i18n.t('ca_scatter_note'), alt: i18n.t('alt_scatter') });
  }

  main.append(h('div', { class: 'qs-grid' }, filters(ctx, { denom: true, weight: true, size: true, special: true, group: true }),
    h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
      select(day.candidates.map((c, i) => [String(i), candName(i18n, c)]), String(ci), (v) => state.set({ cand: v }), i18n.t('f_cand'), { 'data-testid': 'f-cand' })),
    day.kind === 'repeat' ? h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ca-repeat-note', html: i18n.t('ca_repeat_note') }) : null,
    day.kind === 'runoff' ? h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ca-runoff-note', html: i18n.t('ca_runoff_note') }) : null,
    card({ title: i18n.t('ca_abs_title'), sub: i18n.date(day.date), source: srcProtocols(i18n), testid: 'ca-abs',
      body: table([{ t: i18n.t('col_cand'), l: true }, i18n.t('col_votes'), ...DENOMS.map((dd) => i18n.t('denom_' + dd))], absRows, 'abs-table'), note: i18n.t('ca_abs_note') }),
    card({ title: i18n.t('ca_tik_title'), sub: i18n.t('denom_' + d), source: srcProtocols(i18n), testid: 'ca-tik', body: tikEl, note: i18n.t('ca_tik_note') }),
    card({ title: i18n.t('ca_dist_title'), sub: `${candName(i18n, cand)} · ${i18n.t('denom_' + d)} · ${weighted ? i18n.t('w_voters') : i18n.t('w_uik')}`, source: srcProtocols(i18n),
      testid: 'ca-dist', body: dEl, note: i18n.t('ca_dist_note'), alt: i18n.t('alt_share_hist') }),
    scatter));
}
