// Section 4 — ТКО and regional operators (2-ТП section II). Source totals «*» (without inter-regional movement) and sums of
// subjects are shown apart; shares «sent to burial / processing» use generated ТКО as the denominator (Rosprirodnadzor
// methodologies, orders № 1733 and № 1734); 2019 has 3 indicators only; missing reports are «no data», never 0.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, kpi, choropleth, mt, kt, pct, C, yearItems, yearsLabel , LEG, GRID_L } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const s2 = model.s2;
  const ys = model.years.map(String);
  const Y = ys.includes(state.get('tyear')) ? state.get('tyear') : ys[ys.length - 1];
  const hasBurial = s2.columns[Y].includes('burial');
  const view = hasBurial && state.get('tview') === 'burial' ? 'burial' : 'processing';
  const M = s2.metrics[Y], T = s2.total_source[Y], S = s2.sum_subjects[Y];
  const share = view === 'burial' ? s2.share_burial[Y] : s2.share_processing[Y];
  const byId = Object.fromEntries(model.ids.map((u, i) => [u, share[i]]));
  const m = (unit, lim) => metaLine(i18n, { period: Y, source: i18n.t('src_s2'), unit, category: i18n.t('cat_tko'), limit: lim });

  const mapEl = chartBox('qs-chart--xl');
  host.mount(mapEl, (tk) => choropleth(ctx, tk, byId, (v) => i18n.pct(v, 0), i18n.t(view === 'burial' ? 'sh_burial' : 'sh_processing')), { aria: i18n.t('tk_map_title') });

  const tsEl = chartBox('qs-chart--tall');
  host.mount(tsEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}`) }, legend: LEG,
    grid: GRID_L(110),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', name: i18n.t('u_mt'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) } },
    series: [['generated', C.tko], ['processing', '#56b4e9'], ['burial', '#8c564b'], ['utilisation', C.accent]].flatMap(([k, c]) => [
      { type: 'line', name: i18n.t('s2_' + k) + ' — ' + i18n.t('s2_total_source_short'), itemStyle: { color: c }, data: ys.map((y) => (s2.total_source[y] || {})[k] ?? null) },
      { type: 'line', name: i18n.t('s2_' + k) + ' — ' + i18n.t('s2_sum_short'), lineStyle: { type: 'dashed' }, itemStyle: { color: c }, data: ys.map((y) => (s2.sum_subjects[y] || {})[k] ?? null) }]),
  }), { aria: i18n.t('tk_ts_title') });

  const pts = model.ids.map((u, i) => ({ u, x: s2.share_processing[Y][i], y: hasBurial ? s2.share_burial[Y][i] : null, g: M.generated[i] }))
    .filter((p) => p.x != null && p.y != null);
  const scEl = chartBox('qs-chart--tall');
  if (hasBurial) {
    host.mount(scEl, (tk) => ({
      tooltip: { trigger: 'item', formatter: (p) => `<b>${ctx.name(p.data.u)}</b><br>${i18n.t('sh_processing')}: ${i18n.pct(p.data.value[0], 1)}<br>${i18n.t('sh_burial')}: ${i18n.pct(p.data.value[1], 1)}<br>${i18n.t('s2_generated')}: ${kt(i18n, p.data.g, 0)} ${i18n.t('u_kt')}` },
      grid: { left: 8, right: 20, top: 24, bottom: 30, containLabel: true },
      xAxis: { type: 'value', name: i18n.t('sh_processing'), nameLocation: 'middle', nameGap: 26, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      yAxis: { type: 'value', name: i18n.t('sh_burial'), axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: [{ type: 'scatter', itemStyle: { color: C.tko, opacity: 0.75 }, symbolSize: (v, p) => 5 + 18 * Math.sqrt((p.data.g || 0) / 5e6),
        data: pts.map((p) => ({ value: [p.x, p.y], u: p.u, g: p.g })) }],
    }), { aria: i18n.t('tk_sc_title') });
  }
  const stockRows = hasBurial ? model.ids.map((u, i) => ({ u, v: M.stock_end[i] })).filter((x) => x.v != null).sort((a, b) => b.v - a.v).slice(0, 15) : [];
  const stEl = chartBox('qs-chart--tall');
  if (hasBurial) {
    host.mount(stEl, (tk) => ({
      grid: { top: 8, right: 60, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${kt(i18n, p.value, 1)} ${i18n.t('u_kt')}</b>` },
      xAxis: { type: 'value', name: i18n.t('u_kt'), axisLabel: { formatter: (v) => i18n.num(v / 1e3, 0) } },
      yAxis: { type: 'category', inverse: true, data: stockRows.map((r) => ctx.name(r.u)), axisLabel: { width: 150, overflow: 'truncate' } },
      series: [{ type: 'bar', itemStyle: { color: '#8c564b' }, data: stockRows.map((r) => r.v), label: { show: true, position: 'right', color: tk.text2, formatter: (p) => kt(i18n, p.value, 0) } }],
    }), { aria: i18n.t('tk_stock_title') });
  }
  const cols = s2.columns[Y];
  const tRows = model.ids.map((u, i) => ({ u, i })).sort((a, b) => (M.generated[b.i] || 0) - (M.generated[a.i] || 0)).map(({ u, i }) => [
    { t: ctx.name(u) + (s2.missing[Y][u] ? ' *' : ''), l: true }, ...cols.map((k) => kt(i18n, M[k][i], 1)),
    pct(i18n, s2.share_processing[Y][i], 1), hasBurial ? pct(i18n, s2.share_burial[Y][i], 1) : '—']);
  const r1 = model.s1.metrics.tko_to_regop[Y];
  const regopTotal = model.s1.total_source[Y].tko_to_regop;
  const rel = s2.rel_sum_vs_total[Y].generated;

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'tk-intro', html: i18n.t('tk_intro') }),
    h('div', { class: 'qs-card qs-col-12 qs-controls' },
      select(yearItems(model), Y, (v) => state.set({ tyear: v }), i18n.t('f_year'), { 'data-testid': 'f-tyear' }),
      h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_share')), segmented(hasBurial ? [['burial', i18n.t('sh_burial')], ['processing', i18n.t('sh_processing')]] : [['processing', i18n.t('sh_processing')]],
        view, (v) => state.set({ tview: v }), i18n.t('f_share')))),
    kpi(i18n.t('s2_total_source'), `${mt(i18n, T.generated, 1)} ${i18n.t('u_mt')}`, i18n.t('k_tk_total_meta', { raw: s2.total_source_raw[Y]?.generated || '' }), 'kpi-tk-total'),
    kpi(i18n.t('s2_sum_subjects'), `${mt(i18n, S.generated, 1)} ${i18n.t('u_mt')}`, i18n.t('k_tk_sum_meta', { d: rel == null ? '—' : i18n.pct(rel, 1) }), 'kpi-tk-sum'),
    kpi(i18n.t('sh_burial'), hasBurial ? pct(i18n, T.burial / T.generated, 1) : '—', hasBurial ? i18n.t('k_tk_share_meta') : i18n.t('k_tk_2019'), 'kpi-tk-burial'),
    kpi(i18n.t('sh_processing'), pct(i18n, T.processing / T.generated, 1), i18n.t('k_tk_share_meta'), 'kpi-tk-proc'),
    Y === '2019' ? h('div', { class: 'qs-col-12 wr-callout', 'data-testid': 'tk-2019', html: i18n.t('tk_2019') }) : null,
    Object.keys(s2.missing[Y]).length ? h('div', { class: 'qs-col-12 wr-callout', 'data-testid': 'tk-missing', html: i18n.t('tk_missing', { list: Object.keys(s2.missing[Y]).map((u) => ctx.name(u)).join(', ') }) }) : null,
    card({ title: i18n.t('tk_map_title'), meta: m('%', i18n.t('lim_share')), cls: 'qs-col-7', testid: 'tk-map', body: mapEl, note: i18n.t('tk_map_note') }),
    card({ title: i18n.t('tk_ts_title'), cls: 'qs-col-5', testid: 'tk-ts', body: tsEl,
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_s2'), unit: i18n.t('u_mt'), category: i18n.t('cat_tko'), limit: i18n.t('lim_s2_total') }), note: i18n.t('tk_ts_note') }),
    hasBurial ? card({ title: i18n.t('tk_sc_title'), meta: m('%', i18n.t('lim_overlap')), cls: 'qs-col-7', testid: 'tk-scatter', body: scEl, note: i18n.t('tk_sc_note') }) : null,
    hasBurial ? card({ title: i18n.t('tk_stock_title'), meta: m(i18n.t('u_kt'), i18n.t('lim_s2_balance')), cls: 'qs-col-5', testid: 'tk-stock', body: stEl,
      note: i18n.t('tk_stock_note', { closes: s2.identity_closes[Y].within_1t, n: s2.identity_closes[Y].tested }) }) : null,
    card({ title: i18n.t('tk_table_title'), meta: m(i18n.t('u_kt'), i18n.t('lim_overlap')), testid: 'tk-table-card', body: h('div', { class: 'wr-scroll' },
      table([{ t: i18n.t('col_subject'), l: true }, ...cols.map((k) => i18n.t('s2_' + k)), i18n.t('sh_processing'), i18n.t('sh_burial')], tRows, 'tko-table')),
      note: i18n.t('tk_table_note') }),
    card({ title: i18n.t('tk_regop_title'), testid: 'tk-regop', cls: 'qs-col-12',
      meta: metaLine(i18n, { period: Y, source: i18n.t('src_s1'), unit: i18n.t('u_mt'), category: i18n.t('cat_regop'), limit: i18n.t('lim_regop') }),
      body: h('div', { class: 'qs-prose', html: i18n.t('tk_regop_html', { v: mt(i18n, regopTotal, 1), n: r1.filter((x) => x).length }) }) })));
}
