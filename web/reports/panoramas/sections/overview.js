// Section 1 — Overview: latest observed value of each counter with its own date and precision; cumulative charts
// of observed snapshots (points) joined by thin dashed lines that are NOT data.
import { h } from '../../../components/core.js';
import { card, chartBox, t, fmtValue, roundNote, timeAxis, COLORS } from './common.js';
import { renderCatalogOverview } from './ovcatalog.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const M = model.meta, O = model.history.obs;
  if (model.catalog) renderCatalogOverview(main, ctx);       // Stage 10b snapshot block (three sources, never summed)
  const kpi = (key, testid) => {
    const L = M.last[key];
    return h('div', { class: 'qs-card qs-col-3 qs-kpi', 'data-testid': testid },
      h('span', { class: 'qs-kpi__label' }, i18n.t('m_' + key)),
      h('span', { class: 'qs-kpi__value' }, fmtValue(i18n, L?.value, L?.rounded_to)),
      h('span', { class: 'qs-kpi__meta' }, L ? i18n.t('as_of', { date: i18n.date(L.date) }) + (L.rounded_to > 1 ? ' · ' + roundNote(i18n, L.rounded_to) : '') : i18n.t('na')));
  };
  const obsSeries = (key, color, yAxisIndex = 0, xAxisIndex = 0) => [
    { type: 'line', name: i18n.t('m_' + key) + ' — ' + i18n.t('line_not_data'), xAxisIndex, yAxisIndex, showSymbol: false, silent: true,
      lineStyle: { type: 'dashed', width: 1, color, opacity: 0.6 }, data: O[key].map((o) => [t(o[0]), o[1]]), tooltip: { show: false } },
    { type: 'scatter', name: i18n.t('m_' + key), xAxisIndex, yAxisIndex, symbolSize: 4, itemStyle: { color },
      data: O[key].map((o) => ({ value: [t(o[0]), o[1]], itemStyle: o[2] > 1 ? { color: 'transparent', borderColor: COLORS.rounded, borderWidth: 1.4 } : { color } })) },
  ];
  const tip = (p) => `${i18n.date(new Date(p.value[0]).toISOString().slice(0, 10))}<br>${p.seriesName}: <b>${i18n.num(p.value[1])}</b>`;

  const mainEl = chartBox('qs-chart--tall');
  host.mount(mainEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: tip },
    title: [{ text: i18n.t('m_Panoramas'), left: 8, top: 0, textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } },
      { text: i18n.t('m_Panoramas_views'), left: 8, top: '50%', textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } }],
    grid: [{ top: 24, height: '34%', left: 8, right: 16, containLabel: true }, { top: '58%', bottom: 8, left: 8, right: 16, containLabel: true }],
    xAxis: [timeAxis(i18n, { gridIndex: 0 }), timeAxis(i18n, { gridIndex: 1 })],
    yAxis: [{ type: 'value', gridIndex: 0, axisLabel: { formatter: (v) => i18n.compact(v) } }, { type: 'value', gridIndex: 1, axisLabel: { formatter: (v) => i18n.compact(v) } }],
    series: [...obsSeries('Panoramas', COLORS.series, 0, 0), ...obsSeries('Panoramas_views', COLORS.obs, 1, 1)],
  }), { aria: i18n.t('ov_main_title') });

  const phEl = chartBox();
  host.mount(phEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: tip }, legend: { top: 0, data: [i18n.t('m_Panoramas_views'), i18n.t('m_Photos_views')] }, grid: { top: 36 },
    xAxis: timeAxis(i18n), yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [...obsSeries('Panoramas_views', COLORS.obs), ...obsSeries('Photos_views', COLORS.photo)],
  }), { aria: i18n.t('ov_photos_title') });

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }),
    kpi('Panoramas', 'kpi-panoramas'), kpi('Panoramas_views', 'kpi-views'), kpi('Photos', 'kpi-photos'), kpi('Photos_views', 'kpi-photo-views'),
    h('div', { class: 'qs-card qs-col-6 qs-kpi', 'data-testid': 'kpi-snapshots' },
      h('span', { class: 'qs-kpi__label' }, i18n.t('kpi_snapshots')), h('span', { class: 'qs-kpi__value' }, i18n.num(M.n_snapshots)),
      h('span', { class: 'qs-kpi__meta' }, i18n.t('kpi_snapshots_meta'))),
    h('div', { class: 'qs-card qs-col-6 qs-kpi', 'data-testid': 'kpi-period' },
      h('span', { class: 'qs-kpi__label' }, i18n.t('kpi_period')), h('span', { class: 'qs-kpi__value', style: { fontSize: '22px' } }, `${i18n.date(M.first_obs)} – ${i18n.date(M.last_obs)}`),
      h('span', { class: 'qs-kpi__meta' }, i18n.t('kpi_period_meta'))),
    card({ title: i18n.t('ov_main_title'), source: i18n.t('src_profile'), body: mainEl, testid: 'ov-1', note: i18n.t('ov_main_note') }),
    card({ title: i18n.t('ov_photos_title'), source: i18n.t('src_profile'), body: phEl, testid: 'ov-2', note: i18n.t('ov_photos_note') })));
}
