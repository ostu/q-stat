// Section 2 — Country Comparison (CC-1 map, CC-3 Top-N, CC-4 lines, CC-2 table).
import { h, downloadCsv } from '../../../components/core.js';
import { select, checkbox, segmented, weekSlider, unitPicker, sortableTable } from '../../../components/widgets.js';
import { card, chartBox, weekAxis, filteredUnits, regionControl, popControl, flagList, quantileBreaks } from './common.js';

export const METRICS = {
  deaths_pm: { cum: true, kind: 'deaths', digits: 0 },
  cases_pk: { cum: true, kind: 'cases', digits: 0 },
  deaths_pm_w: { cum: false, kind: 'deaths', digits: 2 },
  cases_pk_w: { cum: false, kind: 'cases', digits: 1 },
  excess_pm: { cum: true, kind: 'excess', digits: 0, static: true },
};

export function metricValue(ctx, u, metric, w) {
  const { model } = ctx;
  const m = METRICS[metric];
  if (m.kind === 'excess') return model.excess[u.id]?.cum_excess_per_1m ?? null;
  if (m.cum) return model.cumPer(u, w, m.kind);
  const s = model.series(u.id);
  return m.kind === 'cases' ? s.ic[w] : s.id[w];
}

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const metric = METRICS[state.get('metric')] ? state.get('metric') : 'deaths_pm';
  const m = METRICS[metric];
  const effWeek = () => {
    if (!m.cum && state.get('week') === '') return model.lastFullWeek;
    return model.weekIndex(state);
  };
  const units = () => filteredUnits(ctx);
  const allInRegion = () => filteredUnits(ctx, { rankOnly: false });
  const metricLabel = (k) => i18n.t('m_' + k);
  const fmt = (v) => (v == null ? i18n.t('na') : i18n.num(v, m.digits));
  const weekNote = h('span', { class: 'qs-card__sub', 'data-testid': 'compare-week-note' });
  const updNote = () => {
    weekNote.textContent = m.static ? i18n.t('excess_window_note') : (!m.cum && state.get('week') === '' ? i18n.t('weekly_default_week', { week: i18n.week(model.meta.weeks[model.lastFullWeek]) })
      : (state.get('week') === '' ? i18n.t('as_of', { date: i18n.date(model.meta.period.end) }) : i18n.t('week_ending_at', { week: i18n.week(model.meta.weeks[effWeek()]) })));
  };
  updNote(); ctx.onUpdate(updNote);

  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select(Object.keys(METRICS).map((k) => [k, metricLabel(k)]), metric, (v) => state.set({ metric: v }), i18n.t('metric'), { 'data-testid': 'metric-select' }),
    regionControl(ctx, select), popControl(ctx, checkbox),
    m.static ? null : weekSlider({ weeks: model.meta.weeks, value: state.get('week'), i18n, onChange: (v) => state.set({ week: v }) }),
    weekNote);

  // ---------- CC-1 map
  const mapEl = chartBox('qs-chart--tall');
  const mapOption = (tk) => {
    const w = effWeek();
    const inScope = new Set(allInRegion().map((u) => u.id));
    const data = [];
    const vals = [];
    for (const f of model.geo.features) {
      const uid = f.properties.unit;
      const u = uid ? model.unitById[uid] : null;
      const v = u && inScope.has(uid) ? metricValue(ctx, u, metric, w) : null;
      if (v != null) vals.push(v);
      data.push({ name: f.properties.name, value: v ?? null, unit: uid, ne: f.properties.ne });
    }
    const br = quantileBreaks(vals, 6);
    const pieces = [];
    const colors = tk.seq.slice(0, br.length + 1);
    for (let i = 0; i <= br.length; i++) {
      const lo = i === 0 ? null : br[i - 1], hi = i === br.length ? null : br[i];
      pieces.push({ ...(lo != null ? { gte: lo } : {}), ...(hi != null ? { lt: hi } : {}), color: colors[i],
        label: lo == null ? `< ${fmt(hi)}` : hi == null ? `≥ ${fmt(lo)}` : `${fmt(lo)} – ${fmt(hi)}` });
    }
    return {
      tooltip: { trigger: 'item', formatter: (p) => {
        const d = p.data || {}; const u = d.unit ? model.unitById[d.unit] : null;
        if (!u) return `${d.ne || p.name}<br><span style="color:${tk.muted}">${i18n.t('map_no_unit')}</span>`;
        const part = u.en !== d.ne && u.members.length > 1 ? `<br><span style="color:${tk.muted}">${i18n.t('map_part_of', { area: d.ne, unit: ctx.name(u) })}</span>` : '';
        return `<b>${ctx.name(u)}</b>${part}<br>${metricLabel(metric)}: <b>${fmt(d.value)}</b>`;
      } },
      visualMap: { type: 'piecewise', pieces, left: 8, bottom: 8, itemWidth: 14, itemHeight: 10, textStyle: { color: tk.text2, fontSize: 11 },
        outOfRange: { color: tk.nodata } },
      series: [{ type: 'map', map: 'qs-world', roam: true, showLegendSymbol: false, scaleLimit: { min: 1, max: 12 }, left: 4, right: 4, top: 6, bottom: 6,
        itemStyle: { areaColor: tk.nodata, borderColor: tk.surface, borderWidth: 0.4 },
        emphasis: { label: { show: false }, itemStyle: { areaColor: tk.accent } }, select: { disabled: true }, data }],
    };
  };

  // ---------- CC-3 Top-N
  const topEl = chartBox('qs-chart--tall');
  const topOption = (tk) => {
    const w = effWeek(); const n = Number(state.get('topn')) || 10;
    const rows = units().map((u) => ({ u, v: metricValue(ctx, u, metric, w) })).filter((r) => r.v != null).sort((a, b) => b.v - a.v).slice(0, n);
    return {
      grid: { top: 8, right: 56, left: 128, containLabel: false }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${fmt(p.value)}</b>` },
      xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
      yAxis: { type: 'category', inverse: true, data: rows.map((r) => ctx.name(r.u)), axisLabel: { width: 116, overflow: 'truncate' } },
      series: [{ type: 'bar', data: rows.map((r) => ({ value: r.v, id: r.u.id, itemStyle: { color: tk.region[r.u.region] } })),
        label: { show: true, position: 'right', color: tk.text2, formatter: (p) => fmt(p.value) } }],
    };
  };

  // ---------- CC-4 lines
  const sel = (state.get('units') || '').split(',').filter((id) => model.unitById[id]);
  const lineEl = chartBox('qs-chart--tall');
  const lineOption = (tk) => {
    const key = state.get('wm') === 'cases' ? 'ic' : 'id';
    const log = state.get('scale') === 'log';
    const pal = [tk.accent, '#d55e00', '#009e73', '#cc79a7', '#e69f00', '#56b4e9', tk.text2, '#8c564b'];
    return {
      legend: { top: 0 }, grid: { top: 40 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
      xAxis: weekAxis(ctx), yAxis: { type: log ? 'log' : 'value', name: i18n.t(key === 'ic' ? 'u_cases_pk' : 'u_deaths_pm'), min: log ? 0.01 : null },
      dataZoom: [{ type: 'inside' }],
      series: sel.map((id, i) => ({ name: ctx.name(model.unitById[id]), type: 'line', showSymbol: false, lineStyle: { width: 1.8 },
        itemStyle: { color: pal[i % pal.length] }, data: model.series(id)[key].map((v) => (log && (v == null || v <= 0) ? null : v)) })),
    };
  };
  const picker = unitPicker({ units: model.countries, selected: sel, i18n, nameOf: ctx.name, onChange: (s) => state.set({ units: s.join(',') }) });

  // ---------- CC-2 table
  const tableBox = h('div');
  const drawTable = () => {
    const w = model.weekIndex(state);
    const rows = allInRegion().map((u) => ({ ...u, _cc: model.series(u.id).cc[w], _cd: model.series(u.id).cd[w],
      _cpk: model.cumPer(u, w, 'cases'), _dpm: model.cumPer(u, w, 'deaths'),
      _cfr: model.series(u.id).cc[w] >= 1000 ? model.series(u.id).cd[w] / model.series(u.id).cc[w] : null, _flags: flagList(ctx, u) }));
    const cols = [
      { key: 'name', label: i18n.t('col_country'), cls: 'l', fmt: (r) => ctx.name(r), sortValue: (r) => ctx.name(r) },
      { key: 'region', label: i18n.t('col_region'), cls: 'l', fmt: (r) => ctx.regionName(r.region), sortValue: (r) => ctx.regionName(r.region) },
      { key: '_cc', label: i18n.t('col_cases'), fmt: (r) => i18n.num(r._cc) },
      { key: '_cpk', label: i18n.t('col_cases_pk'), fmt: (r) => (r._cpk == null ? null : i18n.num(r._cpk, 0)) },
      { key: '_cd', label: i18n.t('col_deaths'), fmt: (r) => i18n.num(r._cd) },
      { key: '_dpm', label: i18n.t('col_deaths_pm'), fmt: (r) => (r._dpm == null ? null : i18n.num(r._dpm, 0)) },
      { key: '_cfr', label: i18n.t('col_cfr'), fmt: (r) => (r._cfr == null ? null : i18n.pct(r._cfr, 2)) },
      { key: '_nflags', label: i18n.t('col_flags'), sortValue: (r) => r._flags.length, fmt: (r) => (r._flags.length ? h('span', { class: 'qs-flag', title: r._flags.join('\n') }, `⚑ ${r._flags.length}`) : '') },
    ];
    const csv = h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'csv-download', onclick: () => downloadCsv(`qstat-covid19-countries-${model.meta.weeks[w]}.csv`,
      ['unit_id', 'name', 'region', 'week_start', 'cum_cases', 'cases_per_100k', 'cum_deaths', 'deaths_per_1m', 'cfr_naive'],
      rows.map((r) => [r.id, ctx.name(r), r.region, model.meta.weeks[w], r._cc, r._cpk?.toFixed(2), r._cd, r._dpm?.toFixed(2), r._cfr?.toFixed(5)])) }, i18n.t('download_csv'));
    tableBox.replaceChildren(h('div', { class: 'qs-controls' }, csv, h('span', { class: 'qs-card__sub' }, i18n.t('table_note', { n: rows.length }))),
      sortableTable({ columns: cols, rows, i18n, initialSort: { key: '_dpm', dir: -1 }, onRowClick: (r) => ctx.openCard(r.id), testid: 'country-table' }));
  };
  drawTable(); ctx.onUpdate((p) => { if ('week' in p) drawTable(); });

  main.append(h('div', { class: 'qs-grid' }, controls,
    card({ title: i18n.t('cc1_title'), sub: metricLabel(metric), body: mapEl, note: i18n.t('map_note'), cls: 'qs-col-8', testid: 'cc-1' }),
    card({ title: i18n.t('cc3_title'), sub: i18n.t('cc3_sub'), cls: 'qs-col-4', testid: 'cc-3', body: topEl,
      tools: select([['5', '5'], ['10', '10'], ['20', '20']], state.get('topn'), (v) => state.set({ topn: v }), 'Top-N') }),
    card({ title: i18n.t('cc4_title'), sub: i18n.t('cc4_sub'), testid: 'cc-4', body: h('div', {}, picker, lineEl),
      tools: [segmented([['deaths', i18n.t('deaths')], ['cases', i18n.t('cases')]], state.get('wm'), (v) => state.set({ wm: v }), i18n.t('metric')),
        segmented([['lin', i18n.t('linear')], ['log', i18n.t('log')]], state.get('scale'), (v) => state.set({ scale: v }), i18n.t('scale'))] }),
    card({ title: i18n.t('cc2_title'), sub: i18n.t('cc2_sub'), body: tableBox, testid: 'cc-2' })));
  const mapItem = host.mount(mapEl, mapOption, { aria: i18n.t('cc1_title') });
  mapItem.chart.on('click', (p) => { if (p.data?.unit) ctx.openCard(p.data.unit); });
  const topItem = host.mount(topEl, topOption, { aria: i18n.t('cc3_title') });
  topItem.chart.on('click', (p) => { if (p.data?.id) ctx.openCard(p.data.id); });
  host.mount(lineEl, lineOption, { aria: i18n.t('cc4_title') });
}
