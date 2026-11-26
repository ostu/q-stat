// Section 1 — Overview: official МВД national series 2014–2025, KPIs, rates.
import { h } from '../../../components/core.js';
import { segmented } from '../../../components/widgets.js';
import { card, chartBox, src } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const T = model.official.totals;
  const ys = model.mvdYears;
  const last = 2025, first = 2015;
  const kpi = (key, digits, note) => {
    const v = T[last][key], v0 = T[first][key];
    const ch = v != null && v0 ? (v / v0 - 1) : null;
    return h('div', { class: 'qs-card qs-col-3 qs-kpi', 'data-testid': `kpi-${key}` },
      h('span', { class: 'qs-kpi__label' }, i18n.t('kpi_' + key)),
      h('span', { class: 'qs-kpi__value' }, digits === 0 ? i18n.num(v) : i18n.num(v, digits)),
      h('span', { class: 'qs-kpi__meta' }, i18n.t('kpi_meta', { year: last, change: ch == null ? i18n.t('na') : (ch > 0 ? '+' : '−') + i18n.pct(Math.abs(ch), 1), base: first }) + (note ? ' · ' + note : '')));
  };
  const xYears = { type: 'category', data: ys.map(String) };
  const x2014 = { ...xYears, axisLabel: { formatter: (v) => (v === '2014' ? '2014*' : v) } };
  const c1 = chartBox('qs-chart--tall'), c2 = chartBox('qs-chart--tall'), c3 = chartBox('qs-chart--tall');
  host.mount(c1, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v)) }, grid: { top: 16 },
    xAxis: x2014, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    // 2014 (excl. Crimean FD) is drawn lighter: context only, not comparable with 2015+
    series: [{ name: i18n.t('m_crashes'), type: 'bar', data: ys.map((y) => ({ value: T[y].crashes, itemStyle: { color: tk.accent, opacity: y === 2014 ? 0.35 : 1 } })) }],
  }), { aria: i18n.t('ov1_title') });
  host.mount(c2, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v)) },
    title: [{ text: i18n.t('m_killed'), left: 8, top: 0, textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } },
      { text: i18n.t('m_injured'), left: 8, top: '50%', textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } }],
    grid: [{ top: 24, height: '34%', left: 8, right: 16, containLabel: true }, { top: '58%', bottom: 8, left: 8, right: 16, containLabel: true }],
    axisPointer: { link: [{ xAxisIndex: 'all' }] },
    xAxis: [{ ...x2014, gridIndex: 0 }, { ...x2014, gridIndex: 1 }],
    yAxis: [{ type: 'value', gridIndex: 0, axisLabel: { formatter: (v) => i18n.compact(v) } }, { type: 'value', gridIndex: 1, axisLabel: { formatter: (v) => i18n.compact(v) } }],
    series: [{ name: i18n.t('m_killed'), type: 'line', xAxisIndex: 0, yAxisIndex: 0, data: ys.map((y) => T[y].killed), itemStyle: { color: tk.danger } },
      { name: i18n.t('m_injured'), type: 'line', xAxisIndex: 1, yAxisIndex: 1, data: ys.map((y) => T[y].injured), itemStyle: { color: tk.accent } }],
  }), { aria: i18n.t('ov2_title') });
  const rates = [['killed_per_100k', 'm_killed_per_100k'], ['killed_per_10k_vehicles', 'm_killed_per_10k_vehicles'], ['killed_per_100_victims', 'm_severity']];
  host.mount(c3, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
    title: rates.map(([, l], i) => ({ text: i18n.t(l), left: `${i * 33.5 + 1}%`, top: 0, textStyle: { fontSize: 11, color: tk.text2, fontWeight: 'normal' } })),
    grid: rates.map((_, i) => ({ left: `${i * 33.5 + 1}%`, width: '30%', top: 36, bottom: 8, containLabel: true })),
    xAxis: rates.map((_, i) => ({ ...xYears, gridIndex: i, axisLabel: { interval: 2 } })),
    yAxis: rates.map((_, i) => ({ type: 'value', gridIndex: i, scale: true })),
    series: rates.map(([k, l], i) => ({ name: i18n.t(l), type: 'line', xAxisIndex: i, yAxisIndex: i, data: ys.map((y) => T[y][k]),
      itemStyle: { color: [tk.danger, '#e69f00', tk.accent][i] }, connectNulls: false })),
  }), { aria: i18n.t('ov3_title') });

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-definition', html: i18n.t('ov_definition') }),
    kpi('crashes', 0), kpi('killed', 0), kpi('injured', 0), kpi('killed_per_100k', 2),
    card({ title: i18n.t('ov1_title'), source: src(ctx, 'mvd', '2014–2025'), body: c1, note: i18n.t('ov_note_2014'), cls: 'qs-col-6', testid: 'ov-1' }),
    card({ title: i18n.t('ov2_title'), source: src(ctx, 'mvd', '2014–2025'), body: c2, cls: 'qs-col-6', testid: 'ov-2' }),
    card({ title: i18n.t('ov3_title'), source: src(ctx, 'mvd', '2014–2025'), body: c3, note: i18n.t('ov3_note'), testid: 'ov-3' }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ov-geography-note', html: i18n.t('ov_geography_note') })));
}
