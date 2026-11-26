// Section 2 — Regions: official МВД rates by unit (choropleth, ranking, table, scatter, trends).
import { h, downloadCsv } from '../../../components/core.js';
import { select, segmented, checkbox, unitPicker, sortableTable } from '../../../components/widgets.js';
import { card, chartBox, src, fdOptions, quantileBreaks, piecewise, PALETTE } from './common.js';

export const METRICS = ['killed_per_100k', 'killed_per_10k_vehicles', 'severity', 'crashes_per_100k', 'killed', 'crashes'];
const DIGITS = { killed_per_100k: 2, killed_per_10k_vehicles: 2, severity: 2, crashes_per_100k: 1, killed: 0, crashes: 0, veh_per_1000: 0 };

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const mode = state.get('mode') === 'full' ? 'full' : 'comp';
  const metric = METRICS.includes(state.get('metric')) ? state.get('metric') : 'killed_per_100k';
  const year = Math.min(2025, Math.max(2015, Number(state.get('year')) || 2025));
  const avg3 = state.get('avg3') === '1' && year >= 2017;
  const fd = state.get('fd');
  const fmt = (v, m = metric) => (v == null ? i18n.t('na') : i18n.num(v, DIGITS[m] ?? 2));
  const list = model.unitsFor(mode).filter((u) => (fd === 'all' || u.federal_district === fd) && u.unit_id in (mode === 'comp' ? model.official.comparable : model.official.units));
  const vals = list.map((u) => ({ u, v: model.off(u.unit_id, year, metric, mode, avg3) }));
  const mLabel = (m) => i18n.t('m_' + (m === 'severity' ? 'severity' : m));

  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select(METRICS.map((m) => [m, mLabel(m)]), metric, (v) => state.set({ metric: v }), i18n.t('metric'), { 'data-testid': 'metric-select' }),
    select(model.years.map((y) => [String(y), String(y)]), String(year), (v) => state.set({ year: v }), i18n.t('year'), { 'data-testid': 'year-select' }),
    select(fdOptions(ctx), fd, (v) => state.set({ fd: v }), i18n.t('fd'), { 'data-testid': 'fd-select' }),
    segmented([['comp', i18n.t('mode_comp')], ['full', i18n.t('mode_full')]], mode, (v) => state.set({ mode: v }), i18n.t('mode')),
    checkbox(avg3, (c) => state.set({ avg3: c ? '1' : '0' }), i18n.t('avg3'), { 'data-testid': 'avg3-toggle', disabled: year < 2017 }));

  // map
  const mapEl = chartBox('qs-chart--tall');
  const mapOpt = (tk) => {
    const byUnit = Object.fromEntries(vals.map((x) => [x.u.unit_id, x.v]));
    const data = model.geo.features.map((f) => {
      const uid = f.properties.unit;
      const shown = mode === 'comp' ? uid : uid;
      return { name: f.properties.name, value: byUnit[shown] ?? null, unit: uid };
    });
    const br = quantileBreaks(vals.map((x) => x.v), 6);
    return {
      tooltip: { trigger: 'item', formatter: (p) => {
        const u = model.unitById[p.data?.unit];
        return u ? `<b>${ctx.name(u)}</b><br>${mLabel(metric)}: <b>${fmt(p.data.value)}</b><br><span style="color:${tk.muted}">${year}${avg3 ? ' · ' + i18n.t('avg3_short') : ''}</span>` : '';
      } },
      visualMap: { type: 'piecewise', pieces: piecewise(br, tk.seq.slice(1), (v) => fmt(v)), orient: 'horizontal', left: 'center', bottom: 0, itemWidth: 14, itemHeight: 10, itemGap: 8, textStyle: { color: tk.text2, fontSize: 11 }, outOfRange: { color: tk.nodata } },
      series: [{ type: 'map', map: 'qs-ru', projection: model.laea.echartsProjection, roam: true, showLegendSymbol: false, left: 4, right: 4, top: 4, bottom: 34,
        itemStyle: { areaColor: tk.nodata, borderColor: tk.surface, borderWidth: 0.4 }, emphasis: { label: { show: false }, itemStyle: { areaColor: tk.accent } }, select: { disabled: true }, data }],
    };
  };
  // ranking
  const n = Number(state.get('topn')) || 10;
  const topEl = chartBox('qs-chart--tall');
  const topOpt = (tk) => {
    const rows = vals.filter((x) => x.v != null).sort((a, b) => b.v - a.v).slice(0, n);
    return {
      grid: { top: 8, right: 56, left: 150, containLabel: false }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${fmt(p.value)}</b>` },
      xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: rows.map((r) => ctx.name(r.u)), axisLabel: { width: 140, overflow: 'truncate' } },
      series: [{ type: 'bar', data: rows.map((r) => ({ value: r.v, id: r.u.unit_id })), itemStyle: { color: tk.accent }, label: { show: true, position: 'right', color: tk.text2, formatter: (p) => fmt(p.value) } }],
    };
  };
  // scatter: killed per 100k vs vehicles per 1000 population
  const scEl = chartBox('qs-chart--tall');
  const scOpt = (tk) => ({
    grid: { top: 30, right: 20, bottom: 36 }, tooltip: { trigger: 'item', formatter: (p) => `<b>${p.data.name}</b><br>${i18n.t('m_veh_per_1000')}: ${fmt(p.value[0], 'veh_per_1000')}<br>${i18n.t('m_killed_per_100k')}: ${fmt(p.value[1], 'killed_per_100k')}` },
    xAxis: { type: 'value', name: i18n.t('m_veh_per_1000'), nameLocation: 'middle', nameGap: 26, scale: true }, yAxis: { type: 'value', name: i18n.t('m_killed_per_100k'), scale: true },
    series: [{ type: 'scatter', symbolSize: 8, itemStyle: { color: tk.accent, opacity: 0.8 },
      data: list.map((u) => ({ name: ctx.name(u), id: u.unit_id, value: [model.off(u.unit_id, year, 'veh_per_1000', mode), model.off(u.unit_id, year, 'killed_per_100k', mode, avg3)] })).filter((d) => d.value[0] != null && d.value[1] != null) }],
  });
  // trends of selected units
  const sel = (state.get('sel') || '').split(',').filter((id) => model.unitById[id]);
  const trEl = chartBox('qs-chart--tall');
  const trOpt = (tk) => ({
    legend: { top: 0, type: 'scroll' }, grid: { top: 36 }, tooltip: { trigger: 'axis', valueFormatter: (v) => fmt(v) },
    xAxis: { type: 'category', data: model.mvdYears.map(String) }, yAxis: { type: 'value', scale: true },
    series: sel.map((id, i) => ({ name: ctx.name(model.unitById[id]), type: 'line', itemStyle: { color: PALETTE[i % PALETTE.length] },
      data: model.mvdYears.map((y) => model.off(id, y, metric, mode, avg3 && y >= 2017)) })),
  });
  const picker = unitPicker({ units: list, selected: sel, i18n, max: 8, nameOf: ctx.name, onChange: (s) => state.set({ sel: s.join(',') }) });

  // table
  const rows = list.map((u) => ({ ...u, _name: ctx.name(u), _fd: ctx.fdName(u),
    _crashes: model.off(u.unit_id, year, 'crashes', mode), _killed: model.off(u.unit_id, year, 'killed', mode),
    _injured: model.off(u.unit_id, year, 'injured', mode), _r: model.off(u.unit_id, year, 'killed_per_100k', mode, avg3),
    _t: model.off(u.unit_id, year, 'killed_per_10k_vehicles', mode, avg3), _s: model.off(u.unit_id, year, 'severity', mode, avg3) }));
  const cols = [
    { key: '_name', label: i18n.t('col_unit'), cls: 'l' }, { key: '_fd', label: i18n.t('fd'), cls: 'l' },
    { key: '_crashes', label: i18n.t('m_crashes'), fmt: (r) => fmt(r._crashes, 'crashes') }, { key: '_killed', label: i18n.t('m_killed'), fmt: (r) => fmt(r._killed, 'killed') },
    { key: '_injured', label: i18n.t('m_injured'), fmt: (r) => fmt(r._injured, 'killed') }, { key: '_r', label: i18n.t('m_killed_per_100k'), fmt: (r) => fmt(r._r, 'killed_per_100k') },
    { key: '_t', label: i18n.t('m_killed_per_10k_vehicles'), fmt: (r) => fmt(r._t, 'killed_per_10k_vehicles') }, { key: '_s', label: i18n.t('m_severity'), fmt: (r) => fmt(r._s, 'severity') },
  ];
  const csv = h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'csv-download', onclick: () => downloadCsv(`qstat-dtp-regions-${year}-${mode}.csv`,
    ['unit_id', 'name', 'year', 'crashes', 'killed', 'injured', 'killed_per_100k', 'killed_per_10k_vehicles', 'severity'],
    rows.map((r) => [r.unit_id, r._name, year, r._crashes, r._killed, r._injured, r._r?.toFixed(3), r._t?.toFixed(3), r._s?.toFixed(3)])) }, i18n.t('download_csv'));

  main.append(h('div', { class: 'qs-grid' }, controls,
    card({ title: i18n.t('rg1_title'), sub: mLabel(metric), source: src(ctx, 'mvd', `${year}${avg3 ? ' · ' + i18n.t('avg3_short') : ''} · ${i18n.t(mode === 'comp' ? 'mode_comp' : 'mode_full')}`), body: mapEl, note: i18n.t('map_principles_short'), cls: 'qs-col-8', testid: 'rg-1' }),
    card({ title: i18n.t('rg2_title'), sub: mLabel(metric), source: src(ctx, 'mvd', String(year)), body: topEl, cls: 'qs-col-4', testid: 'rg-2',
      tools: select([['5', '5'], ['10', '10'], ['20', '20']], String(n), (v) => state.set({ topn: v }), 'Top-N'), note: i18n.t('small_units_note') }),
    card({ title: i18n.t('rg3_title'), source: src(ctx, 'mvd', String(year)), body: scEl, note: i18n.t('rg3_note'), cls: 'qs-col-6', testid: 'rg-3' }),
    card({ title: i18n.t('rg4_title'), sub: mLabel(metric), source: src(ctx, 'mvd', '2014–2025'), body: h('div', {}, picker, trEl), cls: 'qs-col-6', testid: 'rg-4' }),
    card({ title: i18n.t('rg5_title'), source: src(ctx, 'mvd', String(year)), testid: 'rg-5', body: h('div', {}, h('div', { class: 'qs-controls' }, csv),
      sortableTable({ columns: cols, rows, i18n, initialSort: { key: '_r', dir: -1 }, onRowClick: (r) => ctx.openCard(r.unit_id), testid: 'region-table' })) })));
  const mi = host.mount(mapEl, mapOpt, { aria: i18n.t('rg1_title') });
  mi.chart.on('click', (p) => { if (p.data?.unit) ctx.openCard(p.data.unit); });
  const ti = host.mount(topEl, topOpt, { aria: i18n.t('rg2_title') });
  ti.chart.on('click', (p) => { if (p.data?.id) ctx.openCard(p.data.id); });
  const si = host.mount(scEl, scOpt, { aria: i18n.t('rg3_title') });
  si.chart.on('click', (p) => { if (p.data?.id) ctx.openCard(p.data.id); });
  host.mount(trEl, trOpt, { aria: i18n.t('rg4_title') });
}
