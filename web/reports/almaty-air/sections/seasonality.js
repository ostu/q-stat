// Section 5 — Seasonality: seasons by district, months by year, the daily cycle (local civil time), working days vs
// weekends, heatmaps month × hour and weekday × hour, heating vs non-heating months.
import { h } from '../../../components/core.js';
import { card, filters, metaLine, chartBox, ug, selectionNotes, SERIES, monthName, table, seasonYears, scope } from './common.js';
import { selection, monthly, preMonthly } from './calc.js';

const SEAS = ['winter', 'spring', 'summer', 'autumn'];

function seasonBars(ctx) {
  const { i18n, host, meta } = ctx; const m = ctx.m;
  const ev = SEAS.map((s) => ctx.evalSel({ year: m.year, season: s }));
  const ids = ['city', ...meta.districts.map((d) => d.id)];
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', 'season-bars');
  const v = (e, id) => { const x = id === 'city' ? e.city : e.districts[id]; return x && x.comparable ? +x.mean.toFixed(2) : null; };
  const colors = ['#1f5fbf', '#009e73', '#e69f00', '#cc79a7'];
  host.mount(el, () => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (x) => (x == null ? i18n.t('not_comparable_short') : ug(i18n, x) + ' ' + i18n.t('u')) },
    grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: ids.map((id) => (id === 'city' ? i18n.t('city_short') : ctx.distName(id))), axisLabel: { interval: 0, rotate: 30 } },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: SEAS.map((s, j) => ({ type: 'bar', name: `${i18n.t('season_' + s)}${m.year === 'all' ? '' : ' ' + seasonYears(s, m.year)}`, itemStyle: { color: colors[j] }, data: ids.map((id) => v(ev[j], id)) })),
  }), { aria: i18n.t('season_bars_aria') });
  return el;
}

function monthsByYear(ctx) {
  const { i18n, host, meta } = ctx; const m = ctx.m;
  // each year with its own comparable stations (as in the yearly view); a month is shown only when the city value
  // exists on >= 75 % of its days
  const years = meta.networks[m.net].years;
  const mm = years.flatMap((y) => { const e = ctx.evalSel({ year: String(y) }); if (m.pre) return preMonthly(e.areas.city);
    const s = selection(m.cal, { year: String(y) }); return monthly(e.cseries, s, m.cal); });
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', 'months-by-year');
  host.mount(el, () => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (x) => (x == null ? i18n.t('na') : ug(i18n, x) + ' ' + i18n.t('u')) },
    grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: Array.from({ length: 12 }, (_, i) => monthName(i18n, i + 1)) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: years.map((y, j) => ({ type: 'line', name: String(y), connectNulls: false, symbolSize: 5, lineStyle: { width: String(y) === m.year ? 3 : 1.3, color: SERIES[j % SERIES.length] }, itemStyle: { color: SERIES[j % SERIES.length] },
      data: Array.from({ length: 12 }, (_, i) => { const r = mm.find((x) => x.ym === `${y}-${String(i + 1).padStart(2, '0')}`); return r && r.mean != null && r.n / r.tot >= 0.75 ? +r.mean.toFixed(2) : null; }) })),
  }), { aria: i18n.t('months_by_year_aria') });
  return el;
}

/** profile cells summed over the months of the selection: {wd: [sum,n]x24, we: [...]} */
function hourCells(prof, months) {
  const wd = Array.from({ length: 24 }, () => [0, 0]), we = Array.from({ length: 24 }, () => [0, 0]);
  const byMonth = Array.from({ length: 12 }, () => Array.from({ length: 24 }, () => [0, 0]));
  for (const ym of months) {
    const c = prof?.m?.[ym]; if (!c) continue;
    const mi = Number(ym.slice(5, 7)) - 1;
    for (let hh = 0; hh < 24; hh++) {
      for (const [arr, off] of [[wd, 0], [we, 24]]) { arr[hh][0] += c[off + hh][0]; arr[hh][1] += c[off + hh][1]; byMonth[mi][hh][0] += c[off + hh][0]; byMonth[mi][hh][1] += c[off + hh][1]; }
    }
  }
  return { wd, we, byMonth };
}
const avg = (c) => (c[1] ? c[0] / c[1] : null);

function diurnal(ctx, cells) {
  const { i18n, host } = ctx;
  const all = cells.wd.map((c, i) => [c[0] + cells.we[i][0], c[1] + cells.we[i][1]]);
  const el = chartBox(); el.setAttribute('data-testid', 'diurnal-chart');
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (x) => (x == null ? i18n.t('na') : ug(i18n, x) + ' ' + i18n.t('u')) },
    xAxis: { type: 'category', data: Array.from({ length: 24 }, (_, i) => `${String(i).padStart(2, '0')}:00`) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [{ type: 'line', name: i18n.t('all_days'), lineStyle: { width: 3, color: tk.text }, itemStyle: { color: tk.text }, data: all.map((c) => r1(avg(c))) },
      { type: 'line', name: i18n.t('working_days'), lineStyle: { color: SERIES[0] }, itemStyle: { color: SERIES[0] }, data: cells.wd.map((c) => r1(avg(c))) },
      { type: 'line', name: i18n.t('weekends'), lineStyle: { color: SERIES[1], type: 'dashed' }, itemStyle: { color: SERIES[1] }, data: cells.we.map((c) => r1(avg(c))) }],
  }), { aria: i18n.t('diurnal_aria') });
  const vals = all.map(avg);
  const ok = vals.filter((x) => x != null);
  if (!ok.length) return el;
  const lo = vals.indexOf(Math.min(...ok)), hi = vals.indexOf(Math.max(...ok));
  return h('div', {}, el, h('p', { class: 'aq-compare-sum', 'data-testid': 'diurnal-summary', html: i18n.t('diurnal_summary', { lo: `${String(lo).padStart(2, '0')}:00`, lov: ug(i18n, vals[lo]), hi: `${String(hi).padStart(2, '0')}:00`, hiv: ug(i18n, vals[hi]) }) }));
}
const r1 = (x) => (x == null ? null : +x.toFixed(1));

function heat(ctx, { rows, cols, cell, testid, aria }) {
  const { i18n, host } = ctx;
  const data = []; let max = 0;
  rows.forEach((_, r) => cols.forEach((_, c) => { const v = cell(r, c); if (v != null) { data.push([c, r, +v.toFixed(1)]); max = Math.max(max, v); } }));
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', testid);
  host.mount(el, (tk) => ({
    tooltip: { formatter: (p) => `${rows[p.value[1]]}, ${cols[p.value[0]]}: <b>${ug(i18n, p.value[2])}</b> ${i18n.t('u')}` },
    grid: { left: 8, right: 16, top: 8, bottom: 64, containLabel: true },
    xAxis: { type: 'category', data: cols, splitArea: { show: false } },
    yAxis: { type: 'category', data: rows, inverse: true },
    visualMap: { min: 0, max: Math.max(15, Math.ceil(max)), calculable: false, orient: 'horizontal', left: 'center', bottom: 0, itemHeight: 160, itemWidth: 12,
      inRange: { color: ['#fff7bc', '#fec44f', '#ec7014', '#8c2d04'] }, textStyle: { color: tk.text2 }, text: [i18n.t('u'), ''] },
    series: [{ type: 'heatmap', data, emphasis: { itemStyle: { borderColor: tk.text, borderWidth: 1 } } }],
  }), { aria });
  return el;
}

function heatingTable(ctx) {
  const { i18n, meta } = ctx; const m = ctx.m;
  const he = ctx.evalSel({ year: m.year, season: 'heating' });
  const ne = ctx.evalSel({ year: m.year, season: 'nonheating' });
  const ids = ['city', ...meta.districts.map((d) => d.id)];
  const g = (e, id) => (id === 'city' ? e.city : e.districts[id]);
  return table([i18n.t('area'), i18n.t('season_heating'), i18n.t('season_nonheating'), i18n.t('ratio')], ids.map((id) => {
    const a = g(he, id), b = g(ne, id);
    const ok = a && b && a.comparable && b.comparable;
    return [{ t: id === 'city' ? i18n.t('city') : ctx.distName(id), l: true }, a && a.comparable ? ug(i18n, a.mean) : '—', b && b.comparable ? ug(i18n, b.mean) : '—', ok ? '×' + i18n.num(a.mean / b.mean, 1) : '—'];
  }), 'heating-table');
}

export async function render(main, ctx) {
  const { i18n, state } = ctx; const m = ctx.m;
  const prof = await ctx.loadProfiles(m.net);
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('sea_intro') }), filters(ctx));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  const area = state.get('district') === 'all' ? 'city' : state.get('district');
  const areaLabel = area === 'city' ? i18n.t('city') : ctx.distName(area);
  const months = [...new Set(m.sel.map((i) => m.cal.iso[i].slice(0, 7)))];
  const cells = hourCells(prof[area], months);
  const pmeta = metaLine(ctx, { area: areaLabel, unit: i18n.t('unit_hourly_mean'), note: i18n.t('profile_note_short', { area: areaLabel }) });
  grid.append(
    card({ title: i18n.t('sea_bars_title'), testid: 'sea-bars', meta: metaLine(ctx, { period: m.year === 'all' ? i18n.t('all_years') : m.year, area: scope(ctx, 'all'), unit: i18n.t('unit_period_mean') }),
      body: seasonBars(ctx), note: i18n.t('sea_bars_note') }),
    card({ title: i18n.t('sea_months_title'), cls: 'qs-col-6', testid: 'sea-months', meta: metaLine(ctx, { period: i18n.t('whole_history'), area: scope(ctx, 'city'), unit: i18n.t('unit_monthly_mean') }),
      body: monthsByYear(ctx), note: i18n.t('sea_months_note') }),
    card({ title: i18n.t('sea_diurnal_title', { area: areaLabel }), cls: 'qs-col-6', testid: 'sea-diurnal', meta: pmeta, body: diurnal(ctx, cells), note: i18n.t('sea_diurnal_note') }),
    card({ title: i18n.t('sea_heat_mh_title', { area: areaLabel }), cls: 'qs-col-6', testid: 'sea-heat-mh', meta: pmeta,
      body: heat(ctx, { rows: Array.from({ length: 12 }, (_, i) => monthName(i18n, i + 1)), cols: Array.from({ length: 24 }, (_, i) => String(i)),
        cell: (r, c) => avg(cells.byMonth[r][c]), testid: 'heat-month-hour', aria: i18n.t('heat_mh_aria') }) }),
  );
  // weekday × hour: meteorological seasons of the selection
  const skeys = Object.keys(prof[area]?.s || {}).filter((k) => {
    const [s, y] = k.split('-');
    return (m.year === 'all' || y === m.year) && (m.season === 'all' || m.season === s || (m.season === 'heating' && (s === 'winter')) || (m.season === 'nonheating' && s === 'summer'));
  });
  const wcells = Array.from({ length: 168 }, () => [0, 0]);
  for (const k of skeys) prof[area].s[k].forEach((c, i) => { wcells[i][0] += c[0]; wcells[i][1] += c[1]; });
  const days = Array.from({ length: 7 }, (_, i) => new Intl.DateTimeFormat(i18n.locale, { weekday: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2024, 0, 1 + i))));
  grid.append(
    card({ title: i18n.t('sea_heat_wh_title', { area: areaLabel }), cls: 'qs-col-6', testid: 'sea-heat-wh', meta: metaLine(ctx, { area: areaLabel, unit: i18n.t('unit_hourly_mean'), note: i18n.t('wh_note') }),
      body: heat(ctx, { rows: days, cols: Array.from({ length: 24 }, (_, i) => String(i)), cell: (r, c) => avg(wcells[r * 24 + c]), testid: 'heat-weekday-hour', aria: i18n.t('heat_wh_aria') }) }),
    card({ title: i18n.t('sea_heating_title'), testid: 'sea-heating', meta: metaLine(ctx, { period: m.year === 'all' ? i18n.t('all_years') : `${i18n.t('season_heating')} ${seasonYears('heating', m.year)} / ${i18n.t('season_nonheating')} ${m.year}`, area: scope(ctx, 'all'), unit: i18n.t('unit_period_mean') }),
      body: heatingTable(ctx), note: i18n.t('sea_heating_note') }));
  main.append(grid);
}
