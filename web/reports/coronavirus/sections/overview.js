// Section 1 — Global Overview (GO-KPI, GO-2, GO-3, GO-4).
import { h } from '../../../components/core.js';
import { segmented, weekSlider } from '../../../components/widgets.js';
import { card, chartBox, weekAxis, annotationLines, REGIONS } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const g = model.global;
  const W = model.W;
  const kpiBox = h('div', { class: 'qs-grid qs-col-12' });
  const drawKpi = () => {
    const w = model.weekIndex(state);
    const whole = state.get('week') === '';
    const at = whole ? i18n.t('as_of', { date: i18n.date(model.meta.period.end) }) : i18n.t('week_ending_at', { week: i18n.week(model.meta.weeks[w]) });
    const wp = model.meta.world_pop['2020'];
    const items = [
      [i18n.t('kpi_cases'), i18n.compact(g.world.cc[w], 2), at + (whole ? '' : ' · ' + i18n.t('new_in_week', { v: i18n.compact(g.world.nc[w]) }))],
      [i18n.t('kpi_deaths'), i18n.compact(g.world.cd[w], 2), at + (whole ? '' : ' · ' + i18n.t('new_in_week', { v: i18n.compact(g.world.nd[w]) }))],
      [i18n.t('kpi_deaths_pm'), i18n.num(g.world.cd[w] / wp * 1e6, 0), i18n.t('kpi_deaths_pm_note')],
      [i18n.t('kpi_units'), String(model.meta.kpi.countries), i18n.t('kpi_units_note', { n: model.meta.kpi.special_units })],
    ];
    kpiBox.replaceChildren(...items.map(([l, v, m], i) => h('div', { class: 'qs-card qs-col-3 qs-kpi', 'data-testid': `kpi-${i}` },
      h('span', { class: 'qs-kpi__label' }, l), h('span', { class: 'qs-kpi__value' }, v), h('span', { class: 'qs-kpi__meta' }, m))));
  };
  drawKpi();
  ctx.onUpdate(drawKpi);

  const abs = state.get('abs') === 'abs';
  const toggle = segmented([['abs', i18n.t('absolute')], ['pc', i18n.t('per_capita')]], state.get('abs'), (v) => state.set({ abs: v }), i18n.t('scale_kind'));
  const slider = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    weekSlider({ weeks: model.meta.weeks, value: state.get('week'), i18n, onChange: (v) => state.set({ week: v }) }), toggle);

  const weeklyChart = (kind) => (tk) => {
    const key = kind === 'cases' ? (abs ? 'nc' : 'ic') : (abs ? 'nd' : 'id');
    const sel = state.get('week') === '' ? null : model.weekIndex(state);
    const partial = new Set(model.meta.partial_weeks);
    const regions = abs ? [...REGIONS, 'Special'] : REGIONS;
    const series = regions.map((r) => ({
      name: ctx.regionName(r), type: abs ? 'bar' : 'line', stack: abs ? 'total' : null, showSymbol: false, barCategoryGap: '10%',
      itemStyle: { color: tk.region[r] }, lineStyle: { width: 1.6 }, emphasis: { focus: 'series' },
      data: g.regions[r][key].map((v, i) => (abs && partial.has(i) ? { value: v, itemStyle: { opacity: 0.45 } } : v)),
    }));
    if (!abs) series.push({ name: i18n.t('world'), type: 'line', showSymbol: false, lineStyle: { width: 2.4, color: tk.text }, itemStyle: { color: tk.text }, data: g.world[key] });
    series[0].markLine = annotationLines(ctx, tk, sel);
    const unit = kind === 'cases' ? (abs ? i18n.t('u_cases') : i18n.t('u_cases_pk')) : (abs ? i18n.t('u_deaths') : i18n.t('u_deaths_pm'));
    return {
      legend: { top: 0 }, grid: { top: 40 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
        formatter: (ps) => {
          const i = ps[0].dataIndex;
          const rows = ps.filter((p) => p.value != null && (p.value?.value ?? p.value) !== 0).map((p) => `${p.marker}${p.seriesName}: <b>${abs ? i18n.num(p.value?.value ?? p.value) : i18n.num(p.value, 2)}</b>`);
          const tot = abs ? `<br>${i18n.t('total')}: <b>${i18n.num(kind === 'cases' ? g.world.nc[i] : g.world.nd[i])}</b>` : '';
          return `<b>${i18n.week(model.meta.weeks[i])}</b>${partial.has(i) ? ' · ' + i18n.t('partial_week') : ''}<br>${rows.join('<br>')}${tot}<br><span style="color:${tk.muted}">${unit}</span>`;
        } },
      xAxis: weekAxis(ctx), yAxis: { type: 'value', name: unit, axisLabel: { formatter: (v) => i18n.compact(v) } },
      dataZoom: [{ type: 'inside' }], series,
    };
  };
  const c2 = chartBox('qs-chart--tall'), c3 = chartBox('qs-chart--tall'), c4 = chartBox();
  const shareChart = (tk) => {
    const w = model.weekIndex(state); const whole = state.get('week') === '';
    const vals = REGIONS.map((r) => (whole ? g.regions[r].nd.reduce((a, b) => a + b, 0) : g.regions[r].nd[w]));
    const tot = vals.reduce((a, b) => a + Math.max(0, b), 0);
    return {
      grid: { top: 10 }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${i18n.num(p.value)}</b> (${i18n.pct(tot ? Math.max(0, p.value) / tot : null)})` },
      xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
      yAxis: { type: 'category', data: REGIONS.map((r) => ctx.regionName(r)), inverse: true },
      series: [{ type: 'bar', data: vals.map((v, i) => ({ value: v, itemStyle: { color: tk.region[REGIONS[i]] } })),
        label: { show: true, position: 'right', color: tk.text2, formatter: (p) => i18n.pct(tot ? Math.max(0, p.value) / tot : null) } }],
    };
  };
  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'jhu-end-note' }, i18n.t('jhu_end_note')),
    kpiBox, slider,
    card({ title: i18n.t('go2_title'), sub: i18n.t('go_sub'), body: c2, note: i18n.t('go_note_partial'), testid: 'go-2' }),
    card({ title: i18n.t('go3_title'), sub: i18n.t('go_sub'), body: c3, note: i18n.t('go3_note'), testid: 'go-3' }),
    card({ title: i18n.t('go4_title'), sub: i18n.t('go4_sub'), body: c4, cls: 'qs-col-12', testid: 'go-4' })));
  host.mount(c2, weeklyChart('cases'), { aria: i18n.t('go2_title') });
  host.mount(c3, weeklyChart('deaths'), { aria: i18n.t('go3_title') });
  host.mount(c4, shareChart, { aria: i18n.t('go4_title') });
}
