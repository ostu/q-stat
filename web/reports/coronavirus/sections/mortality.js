// Section 4 — Mortality (definitions, MO-1 reported vs excess, MO-2 country P-scores, MO-3 CFR).
import { h } from '../../../components/core.js';
import { select, checkbox, segmented } from '../../../components/widgets.js';
import { card, chartBox, weekAxis } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const ex = model.excess;
  const exUnits = Object.keys(ex).map((id) => model.unitById[id]).filter(Boolean).sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale));

  const defs = h('section', { class: 'qs-card qs-col-12', 'data-testid': 'mortality-definitions' }, h('div', { class: 'qs-prose', html: i18n.t('mo_definitions') }));

  // ---------- MO-1 scatter
  const scEl = chartBox('qs-chart--tall');
  const scOption = (tk) => {
    const pts = exUnits.map((u) => ({ value: [ex[u.id].reported_deaths_per_1m, ex[u.id].cum_excess_per_1m], id: u.id, name: ctx.name(u),
      itemStyle: { color: tk.region[u.region] || tk.region.Special } })).filter((p) => p.value[0] != null && p.value[1] != null);
    const mx = Math.min(Math.max(...pts.map((p) => p.value[0])), Math.max(...pts.map((p) => p.value[1])));
    const mn = Math.min(0, ...pts.map((p) => p.value[1]));
    return {
      grid: { top: 40, right: 24, bottom: 36 },
      tooltip: { trigger: 'item', formatter: (p) => {
        if (!p.data?.id) return '';
        const e = ex[p.data.id];
        return `<b>${p.data.name}</b><br>${i18n.t('mo1_x')}: <b>${i18n.num(p.value[0], 0)}</b><br>${i18n.t('mo1_y')}: <b>${i18n.num(p.value[1], 0)}</b><br>` +
          `<span style="color:${tk.muted}">${i18n.t('mo1_window', { end: i18n.date(e.window_end), unit: i18n.t('tu_' + e.time_unit) })}` +
          `${e.comparison_scope === 'metropolitan' ? '<br>' + i18n.t('mo1_metropolitan') : ''}</span>`;
      } },
      xAxis: { type: 'value', name: i18n.t('mo1_x'), nameLocation: 'middle', nameGap: 28, min: 0, axisLabel: { formatter: (v) => i18n.num(v) } },
      yAxis: { type: 'value', name: i18n.t('mo1_y'), min: Math.floor(mn / 500) * 500, axisLabel: { formatter: (v) => i18n.num(v) } },
      series: [{ type: 'scatter', symbolSize: 9, data: pts, emphasis: { scale: 1.6 } },
        { type: 'line', silent: true, symbol: 'none', tooltip: { show: false }, data: [[0, 0], [mx, mx]], lineStyle: { color: tk.axis, type: 'dashed', width: 1.2 },
          endLabel: { show: true, formatter: 'y = x', color: tk.muted } }],
    };
  };

  // ---------- MO-2 country P-score + weekly reported deaths
  const exId = ex[state.get('exc')] ? state.get('exc') : (exUnits[0]?.id);
  const mo2El = chartBox('qs-chart--tall');
  const mo2Option = (tk) => {
    const e = ex[exId]; const s = model.series(exId);
    const wk = model.meta.weeks;
    const end = model.meta.period.excess_window[1];
    const deaths = wk.map((w, i) => (w <= end ? [w, s.id[i]] : null)).filter(Boolean);
    return {
      tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 1)) },
      axisPointer: { link: [{ xAxisIndex: 'all' }] },
      grid: [{ top: 28, height: '38%', left: 8, right: 16, containLabel: true }, { top: '58%', bottom: 8, left: 8, right: 16, containLabel: true }],
      title: [{ text: i18n.t('mo2_p'), textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' }, left: 8, top: 4 },
        { text: i18n.t('mo2_reported'), textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' }, left: 8, top: '52%' }],
      xAxis: [{ type: 'time', gridIndex: 0, min: '2020-01-01', max: end, axisLabel: { hideOverlap: true, formatter: (v) => i18n.monthYear(new Date(v).toISOString().slice(0, 10)) } }, { type: 'time', gridIndex: 1, min: '2020-01-01', max: end, axisLabel: { hideOverlap: true, formatter: (v) => i18n.monthYear(new Date(v).toISOString().slice(0, 10)) } }],
      yAxis: [{ type: 'value', gridIndex: 0, axisLabel: { formatter: '{value}%' } }, { type: 'value', gridIndex: 1 }],
      series: [
        { type: 'line', name: i18n.t('mo2_p'), xAxisIndex: 0, yAxisIndex: 0, showSymbol: e.time_unit === 'monthly', data: e.p_score, itemStyle: { color: tk.danger },
          markLine: { silent: true, symbol: 'none', data: [{ yAxis: 0 }], lineStyle: { color: tk.axis } } },
        { type: 'bar', name: i18n.t('u_deaths_pm'), xAxisIndex: 1, yAxisIndex: 1, data: deaths, itemStyle: { color: tk.accent }, barMaxWidth: 6 },
      ],
    };
  };
  const exSelect = select(exUnits.map((u) => [u.id, ctx.name(u)]), exId, (v) => state.set({ exc: v }), i18n.t('country'), { 'data-testid': 'excess-select' });

  // ---------- MO-3 CFR
  const cfrUnit = model.unitById[state.get('cfru')] ? state.get('cfru') : '';
  const showLags = state.get('lags') === '1';
  const cfrEl = chartBox('qs-chart--tall');
  const cfrOption = (tk) => {
    const c = model.global.cfr;
    const pct = (arr) => arr.map((v) => (v == null ? null : v * 100));
    const series = [
      { name: i18n.t('cfr_naive_world'), type: 'line', showSymbol: false, data: pct(c.naive), itemStyle: { color: tk.text2 }, lineStyle: { width: 1.6, type: 'dotted' } },
      { name: i18n.t('cfr_lag_world'), type: 'line', showSymbol: false, data: pct(c.lag2), itemStyle: { color: tk.accent }, lineStyle: { width: 2.2 } },
    ];
    if (showLags) [0, 1, 3].forEach((l) => series.push({ name: i18n.t('cfr_lag_n', { n: l }), type: 'line', showSymbol: false, data: pct(c['lag' + l]), lineStyle: { width: 1, type: 'dashed' } }));
    if (cfrUnit) series.push({ name: i18n.t('cfr_lag_unit', { name: ctx.name(model.unitById[cfrUnit]) }), type: 'line', showSymbol: false, data: pct(model.weekly.cfr_lag[cfrUnit] || []), itemStyle: { color: tk.danger }, lineStyle: { width: 1.8 } });
    return {
      legend: { top: 0 }, grid: { top: 44 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2) + '%') },
      xAxis: weekAxis(ctx), yAxis: { type: 'value', name: '%', max: (v) => Math.min(20, Math.ceil(v.max)) }, dataZoom: [{ type: 'inside' }], series,
    };
  };
  const cfrTools = [
    select([['', i18n.t('world_only')], ...model.countries.filter((u) => u.rankable).sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale)).map((u) => [u.id, ctx.name(u)])],
      cfrUnit, (v) => state.set({ cfru: v }), i18n.t('add_country_short'), { 'data-testid': 'cfr-unit' }),
    checkbox(showLags, (c) => state.set({ lags: c ? '1' : '0' }), i18n.t('show_lag_sensitivity'), { 'data-testid': 'lags-toggle' }),
  ];

  main.append(h('div', { class: 'qs-grid' }, defs,
    card({ title: i18n.t('mo1_title'), sub: i18n.t('mo1_sub', { n: exUnits.length }), body: scEl, note: i18n.t('mo1_note'), cls: 'qs-col-12', testid: 'mo-1' }),
    card({ title: i18n.t('mo2_title'), sub: i18n.t('mo2_sub'), tools: exSelect, body: mo2El, note: i18n.t('mo2_note'), cls: 'qs-col-12', testid: 'mo-2' }),
    card({ title: i18n.t('mo3_title'), sub: i18n.t('mo3_sub'), tools: cfrTools, body: cfrEl, note: i18n.t('mo3_note'), cls: 'qs-col-12', testid: 'mo-3' })));
  const sc = host.mount(scEl, scOption, { aria: i18n.t('mo1_title') });
  sc.chart.on('click', (p) => { if (p.data?.id) ctx.openCard(p.data.id); });
  host.mount(mo2El, mo2Option, { aria: i18n.t('mo2_title') });
  host.mount(cfrEl, cfrOption, { aria: i18n.t('mo3_title') });
}
