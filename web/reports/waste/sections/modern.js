// Section 6 — Recent statistics 2019–2025 (Rosprirodnadzor, 2-ТП (отходы), section 1 by subjects, Primorsky Krai,
// all waste, tonnes). Stocks and flows separately; the 2022 shift of «storage» into «burial» and the year-to-year
// stock gaps are shown, not smoothed. Not spliced with the 2015–2017 balance.
import { h } from '../../../components/core.js';
import { segmented } from '../../../components/widgets.js';
import { card, chartBox, table, metaLine, rpnSrc, mt, kt, C } from './common.js';

const FLOWS = ['generated', 'utilised', 'processed', 'neutralised', 'placed_storage', 'placed_burial'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const M = model.mod;
  const ok = M.years.filter((y) => y.status === 'ok');
  const yrs = ok.map((y) => String(y.year));
  const v = (y, k) => y.values[k];
  const m = metaLine(i18n, { period: `${yrs[0]}–${yrs[yrs.length - 1]}`, source: rpnSrc(i18n), unit: i18n.t('u_mt'), category: i18n.t('cat_all') });

  const sEl = chartBox();
  host.mount(sEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (x) => `${i18n.num(x / 1e6, 1)} ${i18n.t('u_mt')}` }, legend: { top: 0 },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: yrs }, yAxis: { type: 'value', name: i18n.t('u_mt'), axisLabel: { formatter: (x) => i18n.num(x / 1e6, 0) } },
    series: [{ name: i18n.t('f_stock_start'), type: 'bar', itemStyle: { color: C.muted }, data: ok.map((y) => v(y, 'stock_start')) },
      { name: i18n.t('f_stock_end'), type: 'bar', itemStyle: { color: C.modern }, data: ok.map((y) => v(y, 'stock_end')) }],
  }), { aria: i18n.t('md_stock_title') });

  const flow = FLOWS.includes(state.get('mflow')) ? state.get('mflow') : 'generated';
  const fEl = chartBox();
  host.mount(fEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (x) => `${i18n.num(x / 1e6, 3)} ${i18n.t('u_mt')}` }, legend: { top: 0, type: 'plain' },
    grid: { left: 8, right: 16, top: 70, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: yrs }, yAxis: { type: 'log', min: 1e3, name: i18n.t('u_t_log'), nameGap: 14, axisLabel: { formatter: (x) => i18n.compact(x) } },
    series: FLOWS.map((k, i) => ({ name: i18n.t('f_' + k), type: 'line', symbolSize: k === flow ? 8 : 4, lineStyle: { width: k === flow ? 3 : 1.2 },
      itemStyle: { color: ['#1f5fbf', '#009e73', '#56b4e9', '#e69f00', '#8c564b', '#d55e00'][i] }, data: ok.map((y) => v(y, k) || null) })),
  }), { aria: i18n.t('md_flow_title') });

  const tEl = chartBox();
  host.mount(tEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (x) => `${i18n.num(x / 1e3, 1)} ${i18n.t('u_kt')}` }, grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: yrs }, yAxis: { type: 'value', name: i18n.t('u_kt'), axisLabel: { formatter: (x) => i18n.num(x / 1e3, 0) } },
    series: [{ type: 'bar', itemStyle: { color: C.accent }, data: ok.map((y) => v(y, 'tko_to_regop')) }],
  }), { aria: i18n.t('md_tko_title') });

  const cols = ['stock_start', 'generated', 'received_total', 'processed', 'utilised', 'neutralised', 'tko_to_regop', 'placed_storage', 'placed_burial', 'stock_end'];
  const tRows = ok.map((y) => [String(y.year), i18n.t('layout_n', { n: (y.layout.match(/(\d+) граф/) || [, '?'])[1] }), ...cols.map((k) => mt(i18n, v(y, k), 3)), mt(i18n, y.residual, 3)]);
  const cont = M.continuity.map((c) => [`${c.from} → ${c.to}`, mt(i18n, c.end, 1), mt(i18n, c.next_start, 1), mt(i18n, c.gap, 1)]);
  const files = model.meta.rpn.files;
  const fRows = Object.values(files).map((f) => [String(f.year), { t: f.file, l: true }, i18n.num(f.bytes), { t: f.sha256.slice(0, 12) + '…', l: true }, (f.retrieved || '').slice(0, 10).replace(/-/g, '‑'), { t: f.url, l: true }]);

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'md-intro', html: i18n.t('md_intro') }),
    h('div', { class: 'qs-col-12 ws-callout', 'data-testid': 'md-2022', html: i18n.t('md_2022', {
      b: mt(i18n, v(ok.find((y) => y.year === 2022), 'placed_burial'), 1), e: mt(i18n, v(ok.find((y) => y.year === 2022), 'stock_end'), 1),
      s: mt(i18n, v(ok.find((y) => y.year === 2022), 'stock_start'), 1) }) }),
    card({ title: i18n.t('md_stock_title'), meta: m, cls: 'qs-col-6', testid: 'md-stock', body: sEl, note: i18n.t('md_stock_note') }),
    card({ title: i18n.t('md_flow_title'), meta: metaLine(i18n, { period: `${yrs[0]}–${yrs[yrs.length - 1]}`, source: rpnSrc(i18n), unit: i18n.t('u_t'), category: i18n.t('cat_all') }),
      cls: 'qs-col-6', testid: 'md-flow', tools: segmented(FLOWS.map((k) => [k, i18n.t('fs_' + k)]), flow, (x) => state.set({ mflow: x }), i18n.t('f_highlight')),
      body: fEl, note: i18n.t('md_flow_note') }),
    card({ title: i18n.t('md_tko_title'), meta: metaLine(i18n, { period: `${yrs[0]}–${yrs[yrs.length - 1]}`, source: rpnSrc(i18n), unit: i18n.t('u_kt'), category: i18n.t('cat_tko_regop') }),
      cls: 'qs-col-6', testid: 'md-tko', body: tEl, note: i18n.t('md_tko_note') }),
    card({ title: i18n.t('md_cont_title'), cls: 'qs-col-6', testid: 'md-cont', body: table([i18n.t('col_years'), i18n.t('f_stock_end'), i18n.t('col_next_start'), i18n.t('col_gap')], cont, 'modern-continuity'),
      note: i18n.t('md_cont_note') }),
    card({ title: i18n.t('md_table_title'), meta: m, testid: 'md-table', body: h('div', { class: 'qs-table-wrap' }, table([i18n.t('col_year'), i18n.t('col_layout'),
      ...cols.map((k) => i18n.t('f_' + k)), i18n.t('col_residual')], tRows, 'modern-table')), note: i18n.t('md_table_note') }),
    card({ title: i18n.t('md_files_title'), testid: 'md-files', body: h('div', { class: 'ws-scroll' }, table([i18n.t('col_year'), { t: i18n.t('col_file'), l: true }, i18n.t('col_bytes'), { t: 'SHA-256', l: true },
      i18n.t('col_retrieved'), { t: 'URL', l: true }], fRows, 'rpn-files')), note: i18n.t('md_files_note') })));
}
