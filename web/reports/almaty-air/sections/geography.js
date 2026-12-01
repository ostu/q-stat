// Section 2 — Geography (key section): the map of measured points, a station card with its history and a direct
// comparison of two stations on the days both have valid data.
import { h } from '../../../components/core.js';
import { select, checkbox } from '../../../components/widgets.js';
import { card, filters, metaLine, chartBox, ug, pct, scaleLegend, selectionNotes, table, SERIES, binColor, mapValues } from './common.js';
import { monthly, stationSeries, selection } from './calc.js';
import { mapChart } from './map.js';
import { osmMap } from './basemap.js';

function stationFacts(ctx, key) {
  const { i18n } = ctx; const m = ctx.m;
  const s = ctx.byKey[key]; const e = m.ev.stations[key] || {};
  const rows = [
    [i18n.t('district'), ctx.distName(s.district)], [i18n.t('provider'), i18n.t('prov_' + s.provider)],
    [i18n.t('network'), i18n.t('net_' + s.net)], [i18n.t('coordinates'), `${s.lat.toFixed(4)}, ${s.lon.toFixed(4)}`],
    [i18n.t('station_period'), `${i18n.date(s.first)} – ${i18n.date(s.last)} (${i18n.num(s.valid_days)} ${i18n.t('valid_days_short')})`],
    [i18n.t('mean'), `${ug(i18n, e.mean)} ${i18n.t('u')}`], [i18n.t('median'), `${ug(i18n, e.median)} ${i18n.t('u')}`],
    [i18n.t('p95'), `${ug(i18n, e.p95)} ${i18n.t('u')}`], [i18n.t('days_above_15'), `${pct(i18n, e.share_15)} (${i18n.num(e.above_15 ?? 0)} / ${i18n.num(e.n_days ?? 0)})`],
    [i18n.t('coverage'), `${pct(i18n, e.coverage)}${e.comparable ? '' : ' — ' + i18n.t('not_comparable')}`],
    [i18n.t('data_origin'), i18n.t('origin_' + s.origin.replace('+', '_'))],
  ];
  if (s.moved) rows.push([i18n.t('moved'), i18n.t('moved_note')]);
  if (s.two_hourly_months.length) rows.push([i18n.t('interval'), i18n.t('two_hourly_note', { n: s.two_hourly_months.length })]);
  return h('dl', { class: 'qs-dl', 'data-testid': 'station-facts' }, rows.flatMap(([k, v]) => [h('dt', {}, k), h('dd', {}, v)]));
}

/** analytical build: the station's mean in every calendar year (precomputed year selections), not a monthly series */
function stationYears(ctx, keys) {
  const { i18n, host, meta } = ctx; const m = ctx.m;
  const years = meta.networks[m.net].years;
  const evs = years.map((y) => ctx.evalSel({ year: String(y) }));
  const el = chartBox(); el.setAttribute('data-testid', 'station-history');
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : ug(i18n, v) + ' ' + i18n.t('u')) },
    grid: { left: 8, right: 16, top: 30, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: years.map(String) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: keys.map((k, j) => ({ type: 'bar', name: ctx.stationName(k), itemStyle: { color: SERIES[j] },
      data: evs.map((e) => { const s = e.stations[k]; return s && s.mean != null ? { value: +s.mean.toFixed(2), itemStyle: { opacity: s.comparable ? 1 : 0.35 } } : null; }) })),
  }), { aria: i18n.t('station_history_aria') });
  return el;
}

/** analytical build: the two stations' figures for the selected period side by side */
function periodComparison(ctx, a, b) {
  const { i18n } = ctx; const m = ctx.m;
  const ea = m.ev.stations[a] || {}, eb = m.ev.stations[b] || {};
  const row = (lbl, f) => [{ t: lbl, l: true }, f(ea), f(eb)];
  return table([i18n.t('station'), ctx.stationName(a), ctx.stationName(b)], [
    row(i18n.t('mean'), (e) => ug(i18n, e.mean)), row(i18n.t('median'), (e) => ug(i18n, e.median)), row(i18n.t('p95'), (e) => ug(i18n, e.p95)),
    row(i18n.t('days_above_15'), (e) => pct(i18n, e.share_15)), row(i18n.t('valid_days'), (e) => i18n.num(e.n_days ?? 0)),
    row(i18n.t('coverage'), (e) => `${pct(i18n, e.coverage)}${e.comparable ? '' : ' — ' + i18n.t('not_comparable_short')}`)], 'compare-table');
}

function stationHistory(ctx, keys) {
  const { i18n, host } = ctx; const m = ctx.m;
  if (m.pre) return stationYears(ctx, keys);
  const all = selection(m.cal, {});
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', 'station-history');
  const series = keys.map((k) => monthly(stationSeries(m.daily, k, all), all, m.cal));
  const months = series[0].map((x) => x.ym);
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : ug(i18n, v) + ' ' + i18n.t('u')) },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 4 }],
    grid: { left: 8, right: 16, top: 30, bottom: 36, containLabel: true },
    xAxis: { type: 'category', data: months.map((ym) => i18n.monthYear(ym + '-01')) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [...series.map((sr, j) => ({ type: 'line', name: ctx.stationName(keys[j]), connectNulls: false, showSymbol: false,
      lineStyle: { width: 2, color: SERIES[j] }, itemStyle: { color: SERIES[j] }, data: sr.map((x) => (x.mean == null || x.n / x.tot < 0.75 ? null : +x.mean.toFixed(2))) })),
      { type: 'line', data: [], markLine: { silent: true, symbol: 'none', lineStyle: { color: tk.danger, type: 'dashed' }, label: { formatter: i18n.t('who_daily_short'), color: tk.danger }, data: [{ yAxis: 15 }] } }],
  }), { aria: i18n.t('station_history_aria') });
  return el;
}

function comparison(ctx, a, b) {
  const { i18n, host } = ctx; const m = ctx.m;
  if (m.pre) return periodComparison(ctx, a, b);
  const sa = stationSeries(m.daily, a, m.sel), sb = stationSeries(m.daily, b, m.sel);
  const both = m.sel.filter((i) => sa.has(i) && sb.has(i));
  if (both.length < 10) return h('p', { class: 'qs-card__sub', 'data-testid': 'compare-empty' }, i18n.t('compare_few', { n: both.length }));
  const va = both.map((i) => sa.get(i)), vb = both.map((i) => sb.get(i));
  const mean = (v) => v.reduce((x, y) => x + y, 0) / v.length;
  const higher = both.filter((i) => sb.get(i) > sa.get(i)).length;
  const el = chartBox(); el.setAttribute('data-testid', 'compare-chart');
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : ug(i18n, v) + ' ' + i18n.t('u')) },
    dataZoom: [{ type: 'inside' }],
    xAxis: { type: 'category', data: m.sel.map((i) => m.cal.iso[i]), axisLabel: { formatter: (v) => i18n.date(v) } },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [a, b].map((k, j) => ({ type: 'line', name: ctx.stationName(k), showSymbol: false, connectNulls: false, lineStyle: { width: 1.4, color: SERIES[j] }, itemStyle: { color: SERIES[j] },
      data: m.sel.map((i) => { const s = j ? sb : sa; return s.has(i) && sa.has(i) && sb.has(i) ? +s.get(i).toFixed(1) : null; }) })),
  }), { aria: i18n.t('compare_aria') });
  return h('div', {},
    h('p', { class: 'aq-compare-sum', 'data-testid': 'compare-summary', html: i18n.t('compare_summary', { n: i18n.num(both.length), a: ctx.stationName(a), b: ctx.stationName(b),
      ma: ug(i18n, mean(va)), mb: ug(i18n, mean(vb)), higher: i18n.pct(higher / both.length, 0) }) }), el);
}

export async function render(main, ctx) {
  const { i18n, state } = ctx; const m = ctx.m;
  const grid = h('div', { class: 'qs-grid' });
  const choro = state.get('choro') === '1';
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('geo_intro') }), filters(ctx, { station: true }));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  const key = state.get('station'); const cmp = state.get('cmp');
  const tools = checkbox(choro, (v) => state.set({ choro: v ? '1' : '0' }), i18n.t('show_choropleth'), { 'data-testid': 'toggle-choropleth' });
  // the OpenStreetMap map (streets, buildings, layers, nearest stations); the vector map is its fallback
  const gmode = state.get('gmode') === 'strict' ? 'strict' : 'desc';
  const values = mapValues(ctx);
  const modeSel = select([['desc', i18n.t('gmode_desc')], ['strict', i18n.t('gmode_strict')]], gmode, (v) => state.set({ gmode: v }), i18n.t('gmode'), { 'data-testid': 'f-gmode' });
  const vector = () => h('div', {}, tools, scaleLegend(i18n), mapChart(ctx, { choropleth: choro, highlight: [key, cmp].filter(Boolean), values }));
  grid.append(card({ title: i18n.t('geo_map_title'), cls: 'qs-col-8', testid: 'geo-map', tools: modeSel,
    meta: metaLine(ctx, { unit: i18n.t('unit_period_mean'), note: i18n.t(gmode === 'strict' ? 'gmode_strict_note' : 'gmode_desc_note', { n: i18n.num(values.size) }) }),
    body: osmMap(ctx, { fallback: vector, values }), note: i18n.t('map_note') }));
  // station card / comparison
  const opts = ctx.stations(m.net).filter((s) => m.ev.stations[s.key]?.n_days).sort((a, b) => a.name.localeCompare(b.name, i18n.locale))
    .map((s) => [s.key, `${s.name} · ${ctx.distName(s.district)}`]);
  const side = h('div', {});
  if (key && ctx.byKey[key]) {
    side.append(h('h3', { class: 'aq-station-title', 'data-testid': 'station-title' }, ctx.stationName(key)), stationFacts(ctx, key),
      h('div', { class: 'qs-controls', style: { marginTop: '10px' } },
        select([['', i18n.t('compare_none')], ...opts.filter(([k]) => k !== key)], cmp, (v) => state.set({ cmp: v }), i18n.t('compare_with'), { 'data-testid': 'f-compare' }),
        h('button', { type: 'button', class: 'qs-btn', onclick: () => state.set({ station: '', cmp: '' }) }, i18n.t('clear_station'))));
  } else side.append(h('p', { class: 'qs-card__sub', 'data-testid': 'station-hint' }, i18n.t('geo_pick_hint')));
  grid.append(card({ title: i18n.t('geo_station_title'), cls: 'qs-col-4', testid: 'geo-station', body: side }));
  if (key && ctx.byKey[key]) {
    grid.append(card({ title: i18n.t('geo_history_title'), testid: 'geo-history', meta: metaLine(ctx, { period: i18n.t('whole_history'), unit: i18n.t(m.pre ? 'unit_period_mean' : 'unit_monthly_mean') }),
      body: stationHistory(ctx, [key, cmp].filter((k) => k && ctx.byKey[k])), note: i18n.t(m.pre ? 'pre_history_note' : 'geo_history_note') }));
    if (cmp && ctx.byKey[cmp]) grid.append(card({ title: i18n.t('geo_compare_title'), testid: 'geo-compare', meta: metaLine(ctx, { unit: i18n.t('unit_period_mean') }),
      body: comparison(ctx, key, cmp), note: i18n.t(m.pre ? 'pre_compare_note' : 'geo_compare_note') }));
  }
  // table of all stations of the selection
  const rows = ctx.stations(m.net).filter((s) => m.ev.stations[s.key]?.n_days && (state.get('district') === 'all' || s.district === state.get('district')))
    .map((s) => ({ s, e: m.ev.stations[s.key] })).sort((a, b) => (b.e.comparable - a.e.comparable) || ((a.e.mean ?? 1e9) - (b.e.mean ?? 1e9)));
  grid.append(card({ title: i18n.t('geo_table_title'), testid: 'geo-table', meta: metaLine(ctx), sub: i18n.t('stations_n', { n: rows.length }),
    body: table([i18n.t('station'), { t: i18n.t('district'), l: true }, { t: i18n.t('provider'), l: true }, i18n.t('mean'), i18n.t('median'), i18n.t('p95'), i18n.t('days_above_15'), i18n.t('coverage'), { t: i18n.t('status'), l: true }],
      rows.map(({ s, e }) => ({ key: s.key, onclick: () => state.set({ station: s.key }), cells: [
        { html: `<span class="aq-dot" style="background:${e.comparable ? binColor(e.mean) : 'transparent'}"></span>${esc(s.name)}`, l: true },
        { t: ctx.distName(s.district), l: true }, { t: i18n.t('prov_' + s.provider), l: true }, ug(i18n, e.mean), ug(i18n, e.median), ug(i18n, e.p95), pct(i18n, e.share_15), pct(i18n, e.coverage),
        { t: e.comparable ? i18n.t('comparable') : i18n.t('not_comparable_short'), l: true }] })), 'stations-table') }));
  main.append(grid);
}

const esc = (s) => String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
