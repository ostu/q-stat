// Section 3 — Turnout: distributions (each precinct equal vs weighted by registered voters), turnout by precinct size,
// by territory and between the voting days on matched precincts only; early and outside-premises voting.
import { h } from '../../../components/core.js';
import { card, chartBox, table, filters, dayIndex, filterRows, sums, turnout, hist, tikName, pct, srcProtocols, SIZE, C, kpi } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const di = dayIndex(ctx), day = model.days[di];
  const nc = day.candidates.length;
  const rows = filterRows(ctx, day.rows);
  const weighted = state.get('weight') !== 'uik';
  const t = sums(rows, nc);

  const hEl = chartBox('qs-chart--tall');
  const hv = hist(rows, (o) => (o.reg ? o.issued / o.reg : null), (o) => (weighted ? o.reg : 1));
  host.mount(hEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (ps) => `${ps[0].dataIndex}–${ps[0].dataIndex + 1}%: <b>${i18n.num(ps[0].value)}</b> ${weighted ? i18n.t('u_voters') : i18n.t('u_uik')}` },
    grid: { left: 8, right: 16, top: 24, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: hv.map((_, i) => i), name: i18n.t('ax_turnout_pct'), nameLocation: 'middle', nameGap: 26, axisLabel: { interval: 9 } },
    yAxis: { type: 'value', name: weighted ? i18n.t('u_voters') : i18n.t('u_uik'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', barCategoryGap: 0, itemStyle: { color: C.turnout }, data: hv,
      markLine: { silent: true, symbol: 'none', lineStyle: { color: C.accent, type: 'dashed' }, label: { formatter: i18n.t('aggregate_turnout') },
        data: [{ xAxis: Math.min(99, Math.floor((turnout(t) || 0) * 100)) }] } }],
  }), { aria: i18n.t('tu_hist_title') });

  // by size class: aggregate turnout (ratio of sums) + spread
  const sizeEl = chartBox();
  const classes = Object.keys(SIZE).filter((k) => k !== 'all');
  const bySize = classes.map((k) => { const [a, b] = SIZE[k]; const rs = rows.filter((o) => o.reg >= a && o.reg <= b); return { k, rs, t: sums(rs, nc) }; });
  host.mount(sizeEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => pct(i18n, v, 1) },
    legend: { top: 0 }, grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: bySize.map((x) => `${x.k} (${x.t.n})`) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [{ name: i18n.t('aggregate_turnout'), type: 'bar', itemStyle: { color: C.turnout }, data: bySize.map((x) => turnout(x.t)) },
      { name: i18n.t('median_uik'), type: 'bar', itemStyle: { color: C.accent }, data: bySize.map((x) => { const v = x.rs.map((o) => o.issued / o.reg).sort((a, b) => a - b); return v.length ? v[Math.floor(v.length / 2)] : null; }) }],
  }), { aria: i18n.t('tu_size_title') });

  // by ТИК: three days
  const tikEl = chartBox('qs-chart--xl');
  const tiks = model.tiks.map((tk, i) => ({ tk, i }));
  host.mount(tikEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => pct(i18n, v, 1) },
    legend: { top: 0 }, grid: { left: 8, right: 24, top: 30, bottom: 8, containLabel: true },
    yAxis: { type: 'category', data: tiks.map((x) => tikName(i18n, x.tk)), axisLabel: { fontSize: 10, width: 160, overflow: 'truncate' }, inverse: true },
    xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: model.days.map((dd, k) => ({ name: i18n.date(dd.date), type: 'scatter', symbolSize: 8, itemStyle: { color: ['#1f5fbf', '#d55e00', '#009e73'][k] },
      data: tiks.map((x) => turnout(sums(filterRows(ctx, dd.rows).filter((o) => o.tik === x.i), dd.candidates.length))) })),
  }), { aria: i18n.t('tu_tik_title') });

  // change between first round and runoff on matched precincts
  const chEl = chartBox();
  const first = model.byKey[0];
  const pairs = model.days[1].rows.filter((o) => o.match === 'matched').map((o) => [first.get(`${o.tik}|${o.uik}`), o]).filter(([a]) => a);
  const pf = filterRows(ctx, pairs.map((p) => p[1]));
  const pset = new Set(pf);
  const dv = pairs.filter(([, b]) => pset.has(b)).map(([a, b]) => b.issued / b.reg - a.issued / a.reg);
  const bins = Array(61).fill(0);
  dv.forEach((x) => { bins[Math.max(0, Math.min(60, Math.round(x * 100) + 30))] += 1; });
  host.mount(chEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: bins.map((_, i) => (i === 0 ? '≤−30' : i === 60 ? '≥+30' : String(i - 30))), name: i18n.t('ax_dturnout'), nameLocation: 'middle', nameGap: 26, axisLabel: { interval: 9 } },
    yAxis: { type: 'value', name: i18n.t('u_uik') },
    series: [{ type: 'bar', barCategoryGap: 0, itemStyle: { color: C.turnout }, data: bins }],
  }), { aria: i18n.t('tu_change_title') });
  const corr = model.meta.correspondence;

  const methodRows = model.days.map((dd) => { const s = sums(filterRows(ctx, dd.rows), dd.candidates.length);
    return [i18n.date(dd.date), pct(i18n, s.early / s.issued, 2), pct(i18n, s.outside / s.issued, 2), pct(i18n, 1 - (s.early + s.outside) / s.issued, 2)]; });

  main.append(h('div', { class: 'qs-grid' }, filters(ctx, { weight: true, size: true, special: true, group: true }),
    kpi(i18n.t('aggregate_turnout'), pct(i18n, turnout(t), 2), i18n.t('tu_kpi_meta', { n: i18n.num(t.n), reg: i18n.num(t.reg) }), 'kpi-turnout', 'qs-col-4'),
    kpi(i18n.t('special_uik'), i18n.num(rows.filter((o) => o.special).length), i18n.t('special_meta', { size: model.meta.params.special.max_size, t: model.meta.params.special.min_turnout * 100 }), 'kpi-special', 'qs-col-4'),
    kpi(i18n.t('unweighted_mean'), pct(i18n, rows.length ? rows.reduce((a, o) => a + o.issued / o.reg, 0) / rows.length : null, 2), i18n.t('unweighted_meta'), 'kpi-unweighted', 'qs-col-4'),
    card({ title: i18n.t('tu_hist_title'), sub: weighted ? i18n.t('w_voters') : i18n.t('w_uik'), source: srcProtocols(i18n), testid: 'tu-hist', body: hEl,
      note: i18n.t('tu_hist_note'), alt: i18n.t('alt_turnout_hist') }),
    card({ title: i18n.t('tu_size_title'), source: srcProtocols(i18n), cls: 'qs-col-6', testid: 'tu-size', body: sizeEl, note: i18n.t('tu_size_note'), alt: i18n.t('alt_size') }),
    card({ title: i18n.t('tu_methods_title'), source: srcProtocols(i18n), cls: 'qs-col-6', testid: 'tu-methods',
      body: table([i18n.t('col_day'), i18n.t('m_early'), i18n.t('m_outside'), i18n.t('m_inroom')], methodRows, 'methods-table'), note: i18n.t('tu_methods_note') }),
    card({ title: i18n.t('tu_tik_title'), source: srcProtocols(i18n), testid: 'tu-tik', body: tikEl, note: i18n.t('tu_tik_note') }),
    card({ title: i18n.t('tu_change_title'), sub: i18n.t('matched_n', { n: i18n.num(dv.length) }), source: srcProtocols(i18n), testid: 'tu-change', body: chEl,
      note: i18n.t('tu_change_note', { med: i18n.num(corr.list_change_matched.median), gt: i18n.num(corr.list_change_matched.abs_gt_50) }), alt: i18n.t('alt_change') })));
}
