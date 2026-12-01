// Section 1 — Overview: KPIs of the selection, monthly dynamics, districts, a compact map and computed findings.
import { h } from '../../../components/core.js';
import { card, kpi, filters, metaLine, chartBox, ug, pct, binColor, NOT_COMPARABLE, rankedDistricts, selectionNotes, scaleLegend, periodText, SERIES, scope, sparseStations, stationList } from './common.js';
import { monthly, preMonthly, MONTH_VALID } from './calc.js';
import { mapChart } from './map.js';
import { findings } from './findings.js';

/** KPIs of the active area (city, or the district chosen in the filter, or a station). */
export function kpis(ctx) {
  const { i18n, state } = ctx; const m = ctx.m;
  const d = state.get('district'), sk = state.get('station');
  const area = sk && m.ev.stations[sk] ? { ...m.ev.stations[sk], label: ctx.stationName(sk) }
    : d !== 'all' ? { ...(m.ev.districts[d] || { comparable: false, n_days: 0 }), label: ctx.distName(d) }
    : { ...m.ev.city, label: sparseStations(ctx, m.ev) ? i18n.t('sparse_label', { list: stationList(ctx, sparseStations(ctx, m.ev).map(([k]) => [k])) }) : i18n.t('city') };
  const comp = Object.entries(m.ev.stations).filter(([k, v]) => (v.comparable || v.hidden_comparable) && (d === 'all' || ctx.byKey[k].district === d));
  const months = m.sel.map((i) => m.cal.iso[i].slice(0, 7));
  const mset = new Set(months);
  const obs = comp.reduce((a, [k]) => a + Object.entries(ctx.byKey[k].months).filter(([ym]) => mset.has(ym))
    .reduce((s, [ym, [nd, nr]]) => s + nr, 0), 0);
  const dagger = m.ev.descriptive ? ` <span class="qs-flag">${i18n.t('desc_short')}</span>` : area.comparable ? '' : ` <span class="qs-flag">${i18n.t('not_comparable_short')}</span>`;
  return [
    kpi(i18n.t('k_mean'), `${ug(i18n, area.mean)} ${i18n.t('u')}`, i18n.t('k_mean_meta', { area: area.label }) + dagger, 'kpi-mean'),
    kpi(i18n.t('k_median'), `${ug(i18n, area.median)} ${i18n.t('u')}`, i18n.t('k_median_meta'), 'kpi-median'),
    kpi(i18n.t(m.ev.descriptive ? 'k_stations_desc' : 'k_stations'), i18n.num(comp.length), i18n.t('k_stations_meta', { n: ctx.stations(m.net).filter((s) => d === 'all' || s.district === d).length }), 'kpi-stations'),
    kpi(i18n.t('k_obs'), i18n.compact(obs), i18n.t('k_obs_meta'), 'kpi-obs'),
    kpi(i18n.t('k_who'), pct(i18n, area.share_15), i18n.t('k_who_meta', { n: i18n.num(area.above_15 ?? 0), of: i18n.num(area.n_days ?? 0) }), 'kpi-who'),
    kpi(i18n.t('k_period'), m.sel.length ? `${i18n.num(m.sel.length)} ${i18n.t('days_short')}` : '—', periodText(ctx), 'kpi-period'),
  ];
}

/** the selection is one whole calendar year — the only case the WHO annual guideline (5 µg/m³) applies to */
export const wholeYear = (ctx) => { const m = ctx.m; return m.year !== 'all' && m.season === 'all' && m.m1 === 1 && m.m2 === 12 && !m.partial && !m.ev.descriptive; };

export function districtBars(ctx, ev, { metric = 'mean', testid = 'district-bars', cls = 'qs-chart' } = {}) {
  const { i18n, host } = ctx;
  const rows = rankedDistricts(ctx, ev, metric).reverse();
  const el = chartBox(cls); el.setAttribute('data-testid', testid);
  host.mount(el, (tk) => ({
    grid: { left: 8, right: 40, top: 8, bottom: 8, containLabel: true },
    tooltip: { trigger: 'item', formatter: (p) => { const r = rows[p.dataIndex]; return `<b>${ctx.distName(r.id)}</b><br>${i18n.t('m_' + metric)}: ${ug(i18n, r[metric])} ${i18n.t('u')}<br>${i18n.t('stations_n', { n: r.stations || 0 })} · ${i18n.t('coverage')}: ${pct(i18n, r.coverage)}${r.comparable ? '' : '<br><i>' + i18n.t('not_comparable') + '</i>'}`; } },
    xAxis: { type: 'value' },
    yAxis: { type: 'category', data: rows.map((r) => ctx.distName(r.id)) },
    series: [{ type: 'bar', barMaxWidth: 22, data: rows.map((r) => ({ value: r.comparable ? r[metric] : (r[metric] ?? 0),
      itemStyle: { color: r.comparable ? binColor(r[metric]) : 'transparent', borderColor: r.comparable ? tk.border : NOT_COMPARABLE, borderWidth: 1, borderType: r.comparable ? 'solid' : 'dashed' } })),
      label: { show: true, position: 'right', color: tk.text2, formatter: (p) => ug(i18n, rows[p.dataIndex][metric]) },
      markLine: { silent: true, symbol: 'none', lineStyle: { color: tk.danger, type: 'dashed' }, label: { formatter: 'WHO 5', color: tk.danger },
        data: metric === 'mean' && wholeYear(ctx) ? [{ xAxis: 5 }] : [] } }],
  }), { aria: i18n.t('districts_aria') });
  return el;
}

export function monthlyChart(ctx, { testid = 'monthly-chart', areas } = {}) {
  const { i18n, host } = ctx; const m = ctx.m;
  const list = areas || [{ id: 'city', label: i18n.t('city'), series: m.ev.cseries }];
  const mon = (a) => (m.pre ? preMonthly(m.ev.areas[a.id]) : monthly(a.series, m.sel, m.cal));
  // complete months (>= 75 % of days) form the line; incomplete months with >= 7 valid days are hollow markers
  // (descriptive); months without values stay gaps and are never bridged
  const rows = list.map((a) => mon(a));
  const months = rows[0].map((x) => x.ym);
  const full = (x) => x && x.mean != null && x.n / x.tot >= MONTH_VALID;
  const part = (x) => x && x.mean != null && x.n / x.tot < MONTH_VALID;
  const color = (a, j, tk) => (a.id === 'city' ? tk.text : SERIES[j % SERIES.length]);
  const el = chartBox(); el.setAttribute('data-testid', testid);
  host.mount(el, (tk) => ({
    legend: list.length > 1 ? { top: 0 } : undefined, grid: { left: 8, right: 16, top: list.length > 1 ? 56 : 36, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', formatter: (ps) => {
      const i = ps[0].dataIndex;
      return `<b>${i18n.monthYear(months[i] + '-01')}</b><br>` + list.map((a, j) => {
        const x = rows[j][i];
        const v = x && x.mean != null ? `${ug(i18n, x.mean)} ${i18n.t('u')}` : i18n.t('na');
        const extra = part(x) ? ` <i>${i18n.t('month_incomplete', { n: i18n.num(x.n), cov: i18n.pct(x.n / x.tot, 0) })}</i>` : '';
        return `${a.label}: <b>${v}</b>${extra}`;
      }).join('<br>');
    } },
    xAxis: { type: 'category', data: months.map((ym) => i18n.monthYear(ym + '-01')) },
    yAxis: { type: 'value', name: i18n.t('u'), min: 0 },
    series: [...list.map((a, j) => ({ type: 'line', name: a.label, connectNulls: false, showSymbol: true, symbolSize: 4,
      lineStyle: { width: a.id === 'city' ? 2.6 : 1.6, color: color(a, j, tk) }, itemStyle: { color: color(a, j, tk) },
      data: rows[j].map((x) => (full(x) ? +x.mean.toFixed(2) : null)) })),
      ...list.map((a, j) => ({ type: 'line', connectNulls: false, showSymbol: true, symbol: 'emptyCircle', symbolSize: 9, lineStyle: { opacity: 0 },
        itemStyle: { color: color(a, j, tk), borderWidth: 2 }, z: 4, data: rows[j].map((x) => (part(x) ? +x.mean.toFixed(2) : null)) })),
      { type: 'line', data: [], tooltip: { show: false }, markLine: { silent: true, symbol: 'none', lineStyle: { color: tk.danger, type: 'dashed' },
        label: { formatter: i18n.t('who_daily_monthly'), color: tk.danger, position: 'insideEndTop' }, data: [{ yAxis: 15 }] } }],
  }), { aria: i18n.t('monthly_aria') });
  return el;
}

/** Areas of the monthly chart: the city, plus the district of the filter when it has data. A district without data
 *  is never replaced by another series: it is left out and named in the meta line (review of fb6e78d, P1). */
export function monthlyAreas(ctx) {
  const { i18n, state } = ctx; const m = ctx.m; const d = state.get('district');
  const areas = [{ id: 'city', label: i18n.t('city'), series: m.ev.cseries }];
  if (d !== 'all' && m.ev.dseries[d]) areas.push({ id: d, label: ctx.distName(d), series: m.ev.dseries[d] });
  const missing = d !== 'all' && !m.ev.dseries[d] ? i18n.t('no_area_data_short', { area: ctx.distName(d) })
    : d !== 'all' && m.pre && !m.ev.areas[d]?.monthly ? i18n.t('pre_single_monthly', { area: ctx.distName(d) }) : '';
  const area = d === 'all' ? scope(ctx, 'city') : i18n.t('scope_city_and', { area: ctx.distName(d) });
  return { areas, missing, area };
}

export async function render(main, ctx) {
  const { i18n } = ctx; const m = ctx.m;
  const ma = monthlyAreas(ctx);
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }), filters(ctx));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  grid.append(...kpis(ctx));
  grid.append(
    card({ title: i18n.t('ov_dyn_title'), cls: 'qs-col-7', testid: 'ov-dynamics', meta: metaLine(ctx, { area: ma.area, unit: i18n.t('unit_monthly_mean'), note: ma.missing }),
      body: monthlyChart(ctx, { areas: ma.areas }), note: i18n.t('ov_dyn_note') }),
    card({ title: i18n.t('ov_districts_title') + (m.ev.descriptive ? ' — ' + i18n.t('desc_not_ranking') : ''), cls: 'qs-col-5', testid: 'ov-districts', meta: metaLine(ctx, { area: scope(ctx, 'all'), unit: i18n.t('unit_period_mean'), note: m.ev.descriptive ? i18n.t('desc_short') : '' }),
      body: districtBars(ctx, m.ev), note: i18n.t('ov_districts_note') }),
    card({ title: i18n.t('ov_map_title'), cls: 'qs-col-5', testid: 'ov-map', meta: metaLine(ctx, { area: scope(ctx, 'all'), unit: i18n.t('unit_period_mean') }),
      body: h('div', {}, scaleLegend(i18n), mapChart(ctx, { cls: 'qs-chart--tall' })), note: i18n.t('ov_map_note') }),
    card({ title: i18n.t('ov_findings_title'), cls: 'qs-col-7', testid: 'ov-findings', meta: metaLine(ctx, { area: scope(ctx, 'all'), unit: i18n.t('unit_period_mean') }),
      body: findings(ctx), note: i18n.t('ov_findings_note') }),
  );
  main.append(grid);
}
