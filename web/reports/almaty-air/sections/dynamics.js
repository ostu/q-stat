// Section 4 — Dynamics: years (each year with its own comparable stations, same months in every year), months and
// days. Gaps stay gaps: lines are never drawn across missing months or days.
import { h } from '../../../components/core.js';
import { checkbox } from '../../../components/widgets.js';
import { card, filters, metaLine, chartBox, ug, selectionNotes, SERIES, monthName, scope, noData } from './common.js';
import { selection, stationSeries } from './calc.js';
import { monthlyChart } from './overview.js';

const monthEnd = (y, mo) => new Date(Date.UTC(y, mo, 0)).toISOString().slice(0, 10);
/** the year's window m1..m2 lies entirely inside the network's data period */
export const windowComplete = (n, y, m1, m2) => `${y}-${String(m1).padStart(2, '0')}-01` >= n.first && monthEnd(y, m2) <= n.last;

function yearly(ctx) {
  const { i18n, host, meta, state } = ctx; const m = ctx.m;
  const n = meta.networks[m.net];
  // every year on the same calendar months; a year whose window is not fully inside the data period is marked *
  const per = n.years.map((y) => { const sel = selection(m.cal, { year: String(y), season: m.season, m1: m.m1, m2: m.m2 });
    const full = m.season !== 'all' ? n.full_years.includes(y) : windowComplete(n, y, m.m1, m.m2);
    return { y, sel, full, ev: ctx.evalSel({ year: String(y), season: m.season, m1: m.m1, m2: m.m2 }) }; });
  const ids = meta.districts.map((d) => d.id).filter((id) => state.get('district') === 'all' || id === state.get('district'));
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', 'yearly-chart');
  const val = (e) => (e && e.comparable ? +e.mean.toFixed(2) : null);
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : ug(i18n, v) + ' ' + i18n.t('u')) },
    grid: { left: 8, right: 16, top: 56, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: per.map((p) => (p.full ? String(p.y) : `${p.y}*`)) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [{ type: 'line', name: i18n.t('city'), lineStyle: { width: 3, color: tk.text }, itemStyle: { color: tk.text }, symbolSize: 7, connectNulls: false,
      data: per.map((p) => val(p.ev.city)) },
    ...ids.map((id, j) => ({ type: 'line', name: ctx.distName(id), connectNulls: false, symbolSize: 5, lineStyle: { width: 1.4, color: SERIES[j % SERIES.length] }, itemStyle: { color: SERIES[j % SERIES.length] },
      data: per.map((p) => val(p.ev.districts[id])) }))],
  }), { aria: i18n.t('yearly_aria') });
  const rows = per.map((p) => `${p.y}${p.full ? '' : '*'}: ${p.ev.city.comparable ? ug(i18n, p.ev.city.mean) : '—'} (${i18n.t('stations_n', { n: p.ev.city.stations })}, ${i18n.t('districts_n', { n: p.ev.city.districts })})`);
  const dm = (iso) => i18n.date(iso, { day: '2-digit', month: '2-digit' });
  const notes = [];
  if (m.season === 'all') notes.push(i18n.t('yearly_window', { from: dm(`2001-${String(m.m1).padStart(2, '0')}-01`), to: dm(monthEnd(2001, m.m2)) }));
  const inc = per.filter((p) => !p.full && p.sel.length).map((p) => `${p.y}: ${i18n.date(m.cal.iso[p.sel[0]])} – ${i18n.date(m.cal.iso[p.sel[p.sel.length - 1]])}`);
  if (inc.length) notes.push(i18n.t('yearly_incomplete', { list: inc.join('; ') }));
  return h('div', {}, el, h('p', { class: 'qs-card__note', 'data-testid': 'yearly-list' }, rows.join(' · ')),
    h('p', { class: 'qs-card__note', 'data-testid': 'yearly-window' }, notes.join(' ')));
}

function daily(ctx) {
  const { i18n, host, state } = ctx; const m = ctx.m;
  const d = state.get('district'); const sk = state.get('station');
  const roll = state.get('roll') === '1';
  // analytical public build: only the city's daily series is published (low-cost network, >= 3 districts)
  if (m.pre && (sk || d !== 'all')) return h('p', { class: 'aq-empty', 'data-testid': 'daily-unpublished' }, i18n.t('pre_no_daily'));
  if (m.pre && !m.ev.cityDaily) return h('p', { class: 'aq-empty', 'data-testid': 'daily-unpublished' }, i18n.t('pre_no_city_daily'));
  // the series of exactly the chosen area: a station, the district or the city — never another area's series
  const series = sk && m.ev.stations[sk] ? stationSeries(m.daily, sk, m.sel) : d !== 'all' ? m.ev.dseries[d] : m.ev.cseries;
  const label = sk && m.ev.stations[sk] ? ctx.stationName(sk) : d !== 'all' ? ctx.distName(d) : i18n.t('city');
  if (!series || !series.size) return noData(ctx, label, 'daily-empty');
  const v = (i) => { const x = series.get(i); return x == null ? null : Array.isArray(x) ? x[0] : x; };
  const vals = m.sel.map((i) => v(i));
  const rolled = vals.map((_, j) => { const w = vals.slice(Math.max(0, j - 6), j + 1).filter((x) => x != null); return j >= 6 && w.length >= 5 ? w.reduce((a, b) => a + b, 0) / w.length : null; });
  const el = chartBox('qs-chart--tall'); el.setAttribute('data-testid', 'daily-chart');
  host.mount(el, (tk) => ({
    legend: { top: 0 },
    tooltip: { trigger: 'axis', valueFormatter: (x) => (x == null ? i18n.t('na') : ug(i18n, x) + ' ' + i18n.t('u')) },
    dataZoom: [{ type: 'inside' }, { type: 'slider', height: 18, bottom: 4 }],
    grid: { left: 8, right: 16, top: 30, bottom: 36, containLabel: true },
    xAxis: { type: 'category', data: m.sel.map((i) => m.cal.iso[i]), axisLabel: { formatter: (x) => i18n.date(x, { month: 'short', year: '2-digit' }) } },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [{ type: 'bar', name: label, barCategoryGap: 0, itemStyle: { color: tk.accent, opacity: roll ? 0.35 : 0.85 }, data: vals.map((x) => (x == null ? null : +x.toFixed(1))),
      markLine: { silent: true, symbol: 'none', lineStyle: { color: tk.danger, type: 'dashed' }, label: { formatter: i18n.t('who_daily_short'), color: tk.danger }, data: [{ yAxis: 15 }] } },
    ...(roll ? [{ type: 'line', name: i18n.t('rolling7'), showSymbol: false, connectNulls: false, lineStyle: { width: 2, color: tk.text }, data: rolled.map((x) => (x == null ? null : +x.toFixed(1))) }] : [])],
  }), { aria: i18n.t('daily_aria') });
  const missing = vals.filter((x) => x == null).length;
  return h('div', {}, el, h('p', { class: 'qs-card__note' }, i18n.t('daily_missing', { n: i18n.num(missing), of: i18n.num(vals.length) })));
}

export async function render(main, ctx) {
  const { i18n, state, meta } = ctx; const m = ctx.m;
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('dyn_intro') }), filters(ctx, { station: true }));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  const n = meta.networks[m.net];
  // the same calendar months in every year: January .. the last month complete in the final year of data (build.year_window)
  const [w1, w2] = n.year_window || [1, 12];
  const same = h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'same-months', onclick: () => state.set({ season: 'all', m1: String(w1), m2: String(w2), year: 'all' }) },
    i18n.t('same_months', { m1: monthName(i18n, w1, 'long'), m2: monthName(i18n, w2, 'long') }));
  grid.append(card({ title: i18n.t('dyn_years_title'), testid: 'dyn-years', tools: same,
    meta: metaLine(ctx, { period: i18n.t('dyn_years_period', { months: m.season !== 'all' ? i18n.t('season_' + m.season) : `${monthName(i18n, m.m1)}–${monthName(i18n, m.m2)}` }),
      area: state.get('district') === 'all' ? scope(ctx, 'all') : i18n.t('scope_city_and', { area: ctx.distName(state.get('district')) }), unit: i18n.t('unit_period_mean') }),
    body: yearly(ctx), note: i18n.t('dyn_years_note') }));
  const d = state.get('district');
  const areas = [{ id: 'city', label: i18n.t('city'), series: m.ev.cseries }];
  const dlist = d !== 'all' ? [d] : Object.keys(m.ev.dseries);
  for (const id of dlist) if (m.ev.dseries[id]) areas.push({ id, label: ctx.distName(id), series: m.ev.dseries[id] });
  const sk = state.get('station');
  if (sk && m.ev.stations[sk] && !m.pre) areas.push({ id: sk, label: ctx.stationName(sk), series: stationSeries(m.daily, sk, m.sel) });
  const missing = d !== 'all' && !m.ev.dseries[d] ? i18n.t('no_area_data_short', { area: ctx.distName(d) })
    : d !== 'all' && m.pre && !m.ev.areas[d]?.monthly ? i18n.t('pre_single_monthly', { area: ctx.distName(d) }) : '';
  grid.append(card({ title: i18n.t('dyn_months_title'), testid: 'dyn-months', meta: metaLine(ctx, { area: d === 'all' ? scope(ctx, 'all') : i18n.t('scope_city_and', { area: ctx.distName(d) }), unit: i18n.t('unit_monthly_mean'), note: missing }),
    body: monthlyChart(ctx, { areas, testid: 'monthly-areas' }), note: i18n.t('dyn_months_note') }));
  grid.append(card({ title: i18n.t('dyn_days_title'), testid: 'dyn-days', meta: metaLine(ctx, { area: sk && m.ev.stations[sk] ? ctx.stationName(sk) : scope(ctx) }),
    tools: checkbox(state.get('roll') === '1', (x) => state.set({ roll: x ? '1' : '0' }), i18n.t('rolling7'), { 'data-testid': 'toggle-rolling' }),
    body: daily(ctx), note: i18n.t('dyn_days_note') }));
  main.append(grid);
}
