// Section 3 — Pandemic Waves (PW-1 heatmap, PW-2 regions, PW-3 small multiples with automatic peaks).
import { h } from '../../../components/core.js';
import { select, checkbox, segmented, unitPicker } from '../../../components/widgets.js';
import { card, chartBox, weekAxis, filteredUnits, regionControl, popControl, REGIONS } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const cases = state.get('wm') === 'cases';
  const key = cases ? 'ic' : 'id';
  const unitLbl = i18n.t(cases ? 'u_cases_pk' : 'u_deaths_pm');
  const showPeaks = state.get('peaks') === '1';
  const weeks = model.meta.weeks;
  const staleKey = cases ? 'stale_since_cases' : 'stale_since_deaths';

  const sortBy = state.get('sort');
  const firstPeak = (u) => (u.peaks && u.peaks.length ? u.peaks[0] : '9999');
  let rows = filteredUnits(ctx);
  rows.sort((a, b) => sortBy === 'severity' ? (b.deaths_per_1m ?? -1) - (a.deaths_per_1m ?? -1)
    : sortBy === 'peak' ? firstPeak(a).localeCompare(firstPeak(b))
      : (REGIONS.indexOf(a.region) - REGIONS.indexOf(b.region)) || ctx.name(a).localeCompare(ctx.name(b), i18n.locale));

  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    segmented([['deaths', i18n.t('deaths_pm_w')], ['cases', i18n.t('cases_pk_w')]], state.get('wm'), (v) => state.set({ wm: v }), i18n.t('metric')),
    regionControl(ctx, select), popControl(ctx, checkbox),
    select([['region', i18n.t('sort_region')], ['peak', i18n.t('sort_peak')], ['severity', i18n.t('sort_severity')]], sortBy, (v) => state.set({ sort: v }), i18n.t('sort'), { 'data-testid': 'sort-select' }),
    checkbox(showPeaks, (c) => state.set({ peaks: c ? '1' : '0' }), i18n.t('show_peaks'), { 'data-testid': 'peaks-toggle' }));

  // ---------- PW-1 heatmap
  const heatEl = chartBox('qs-chart--xl');
  const heatOption = (tk) => {
    const data = []; const vals = [];
    rows.forEach((u, y) => {
      const s = model.series(u.id)[key];
      const stale = u.flags?.[staleKey];
      s.forEach((v, x) => {
        if (stale && weeks[x] > stale) { data.push([x, y, -1, 'stale']); return; }
        if (v == null) { data.push([x, y, -1, 'na']); return; }
        if (v < 0) { data.push([x, y, -1, 'neg', v]); return; }
        const t = Math.log10(1 + v); vals.push(t); data.push([x, y, t, 'ok', v]);
      });
    });
    vals.sort((a, b) => a - b);
    const vmax = vals.length ? vals[Math.floor(vals.length * 0.99)] : 1;
    const peaks = [];
    if (showPeaks) rows.forEach((u, y) => (u.peaks || []).forEach((p) => peaks.push([weeks.indexOf(p), y])));
    const many = rows.length > 45;
    return {
      grid: { top: 10, left: 8, right: many ? 36 : 12, bottom: 56, containLabel: true },
      tooltip: { trigger: 'item', formatter: (p) => {
        if (p.seriesType === 'scatter') return `${ctx.name(rows[p.value[1]])}<br>${i18n.t('auto_peak')}: ${i18n.week(weeks[p.value[0]])}`;
        const [x, y, , st, raw] = p.data;
        const u = rows[y];
        const v = st === 'stale' ? i18n.t('stale_cell') : st === 'na' ? i18n.t('na') : st === 'neg' ? i18n.t('neg_cell', { v: i18n.num(raw, 2) }) : `<b>${i18n.num(raw, 2)}</b> ${unitLbl}`;
        return `<b>${ctx.name(u)}</b><br>${i18n.week(weeks[x])}<br>${v}`;
      } },
      xAxis: { type: 'category', data: weeks, axisLabel: { formatter: (v) => i18n.monthYear(v), hideOverlap: true }, splitArea: { show: false } },
      yAxis: { type: 'category', data: rows.map((u) => ctx.name(u)), inverse: true, axisLabel: { fontSize: 10, width: 110, overflow: 'truncate', interval: 0 } },
      visualMap: { type: 'continuous', min: 0, max: Math.max(vmax, 0.1), dimension: 2, orient: 'horizontal', left: 'center', bottom: 4, itemHeight: 220, calculable: false,
        text: [i18n.t('more'), i18n.t('less')], textStyle: { color: tk.text2 }, inRange: { color: tk.seq }, outOfRange: { color: tk.nodata }, seriesIndex: 0,
        formatter: (v) => i18n.num(Math.pow(10, v) - 1, 1) },
      dataZoom: many ? [{ type: 'slider', yAxisIndex: 0, right: 4, width: 14, start: 0, end: Math.min(100, 4500 / rows.length), filterMode: 'empty', showDetail: false }, { type: 'inside', yAxisIndex: 0, zoomOnMouseWheel: false, moveOnMouseWheel: true }] : [],
      series: [
        { type: 'heatmap', data, progressive: 0, emphasis: { itemStyle: { borderColor: tk.text, borderWidth: 1 } } },
        { type: 'scatter', data: peaks, symbol: 'triangle', symbolSize: 7, itemStyle: { color: tk.danger }, z: 5 },
      ],
    };
  };

  // ---------- PW-2 regions per capita
  const regEl = chartBox('qs-chart');
  const regOption = (tk) => ({
    legend: { top: 0 }, grid: { top: 40 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
    xAxis: weekAxis(ctx), yAxis: { type: 'value', name: unitLbl }, dataZoom: [{ type: 'inside' }],
    series: REGIONS.map((r) => ({ name: ctx.regionName(r), type: 'line', showSymbol: false, itemStyle: { color: tk.region[r] }, lineStyle: { width: 1.7 }, data: model.global.regions[r][key] })),
  });

  // ---------- PW-3 small multiples
  const sel = (state.get('units') || '').split(',').filter((id) => model.unitById[id]).slice(0, 12);
  const picker = unitPicker({ units: model.countries, selected: sel, i18n, max: 12, nameOf: ctx.name, onChange: (s) => state.set({ units: s.join(',') }) });
  const smallGrid = h('div', { class: 'qs-grid' });
  const smallEls = sel.map((id) => {
    const el = chartBox('qs-chart--sm');
    smallGrid.append(h('div', { class: 'qs-col-4', style: { minWidth: 0 } }, h('div', { class: 'qs-card__sub' }, ctx.name(model.unitById[id])), el));
    return [id, el];
  });
  const smallOption = (id) => (tk) => {
    const u = model.unitById[id]; const s = model.series(id)[key];
    const pk = showPeaks ? (u.peaks || []).map((p) => ({ coord: [p, s[weeks.indexOf(p)]], value: '' })) : [];
    return {
      grid: { top: 10, left: 4, right: 8, bottom: 4, containLabel: true }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
      xAxis: weekAxis(ctx, { axisTick: { show: false }, axisLabel: { formatter: (v) => v.slice(0, 4), fontSize: 10, interval: (i, v) => i > 0 && v.slice(0, 4) !== weeks[i - 1].slice(0, 4) } }), yAxis: { type: 'value', axisLabel: { fontSize: 10 } },
      series: [{ type: 'line', name: unitLbl, showSymbol: false, areaStyle: { opacity: 0.15 }, lineStyle: { width: 1.4 }, itemStyle: { color: tk.accent }, data: s,
        markPoint: { symbol: 'triangle', symbolSize: 9, symbolRotate: 180, itemStyle: { color: tk.danger }, label: { show: false }, data: pk } }],
    };
  };

  main.append(h('div', { class: 'qs-grid' }, controls,
    card({ title: i18n.t('pw1_title'), sub: unitLbl + ' · ' + i18n.t('pw1_sub', { n: rows.length }), body: heatEl, note: i18n.t('pw1_note'), testid: 'pw-1' }),
    card({ title: i18n.t('pw2_title'), sub: unitLbl, body: regEl, testid: 'pw-2' }),
    card({ title: i18n.t('pw3_title'), sub: i18n.t('pw3_sub'), body: h('div', {}, picker, smallGrid), note: i18n.t('peaks_note'), testid: 'pw-3' })));
  host.mount(heatEl, heatOption, { aria: i18n.t('pw1_title') });
  host.mount(regEl, regOption, { aria: i18n.t('pw2_title') });
  smallEls.forEach(([id, el]) => host.mount(el, smallOption(id), { aria: ctx.name(model.unitById[id]) }));
}
