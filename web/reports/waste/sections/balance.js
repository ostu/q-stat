// Section 3 — Balance of all waste 2015–2017 (scheme 2019, table 8.1, million t). Stocks and flows are drawn on
// separate charts; the within-year identity and the year-to-year continuity are checked and shown. No Sankey: the
// flows do not close into a consistent balance (see the reason). Shares use «generated in the year» as denominator.
import { h } from '../../../components/core.js';
import { card, chartBox, table, metaLine, schemeSrc, C, pct } from './common.js';

const FLOWS = ['generated', 'utilised', 'neutralised', 'received_total', 'transferred_total', 'placed_own_storage', 'placed_on_territory'];

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const B = model.hist.balance;
  const yrs = B.rows.map((r) => String(r.year));
  const m = metaLine(i18n, { period: '2015–2017', source: schemeSrc(i18n, '8.1', '295'), unit: i18n.t('u_mt'), category: i18n.t('cat_all') });

  const sEl = chartBox();
  host.mount(sEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v, 2)} ${i18n.t('u_mt')}` }, legend: { top: 0 },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: yrs }, yAxis: { type: 'value', name: i18n.t('u_mt'), scale: true },
    series: [{ name: i18n.t('f_stock_start'), type: 'bar', itemStyle: { color: C.muted }, data: B.rows.map((r) => r.stock_start) },
      { name: i18n.t('f_stock_end'), type: 'bar', itemStyle: { color: C.hist }, data: B.rows.map((r) => r.stock_end) }],
  }), { aria: i18n.t('bal_stock_title') });

  const fEl = chartBox('qs-chart--tall');
  host.mount(fEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v, 3)} ${i18n.t('u_mt')}`) }, legend: { top: 0, type: 'plain' },
    grid: { left: 8, right: 16, top: 70, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: yrs, boundaryGap: true }, yAxis: { type: 'log', min: 0.01, name: i18n.t('u_mt_log'), nameGap: 14 },
    series: FLOWS.map((k, i) => ({ name: i18n.t('f_' + k), type: 'line', symbol: 'circle', symbolSize: 9, lineStyle: { width: 1.2 }, data: B.rows.map((r) => (r[k] ? r[k] : null)),   // dots on a log axis: no bar baseline
     
      itemStyle: { color: ['#1f5fbf', '#009e73', '#56b4e9', '#e69f00', '#cc79a7', '#8c564b', '#d55e00'][i] } })),
  }), { aria: i18n.t('bal_flow_title') });

  const tRows = B.rows.map((r) => [String(r.year), ...['stock_start', 'generated', 'processed', 'utilised', 'received_total', 'neutralised', 'placed_own_storage', 'placed_on_territory', 'transferred_total', 'stock_end']
    .map((k) => (r[k] == null ? '—' : i18n.num(r[k], 3)))]);
  const chk = B.within_year.map((c) => [String(c.year), i18n.num(c.stock_end, 2), i18n.num(c.computed, 2), i18n.num(c.residual, 2)]);
  const cont = B.continuity.map((c) => [`${c.from} → ${c.to}`, i18n.num(c.end, 2), i18n.num(c.next_start, 2), i18n.num(c.gap, 2)]);
  const shares = B.rows.map((r) => [String(r.year), pct(i18n, r.utilised / r.generated, 1), pct(i18n, r.neutralised / r.generated, 2), pct(i18n, r.placed_own_storage / r.generated, 1)]);

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'bal-intro', html: i18n.t('bal_intro') }),
    card({ title: i18n.t('bal_stock_title'), meta: m, cls: 'qs-col-6', testid: 'bal-stock', body: sEl, note: i18n.t('bal_stock_note') }),
    card({ title: i18n.t('bal_flow_title'), meta: m, cls: 'qs-col-6', testid: 'bal-flow', body: fEl, note: i18n.t('bal_flow_note') }),
    card({ title: i18n.t('bal_table_title'), meta: m, testid: 'bal-table', body: table(['', i18n.t('f_stock_start'), i18n.t('f_generated'), i18n.t('f_processed'), i18n.t('f_utilised'),
      i18n.t('f_received_total'), i18n.t('f_neutralised'), i18n.t('f_placed_own_storage'), i18n.t('f_placed_on_territory'), i18n.t('f_transferred_total'), i18n.t('f_stock_end')], tRows, 'balance-table'),
      note: i18n.t('bal_table_note') }),
    card({ title: i18n.t('bal_check_title'), cls: 'qs-col-6', testid: 'bal-check', body: h('div', {},
      table([i18n.t('col_year'), i18n.t('f_stock_end'), i18n.t('col_computed'), i18n.t('col_residual')], chk, 'balance-check'),
      table([i18n.t('col_years'), i18n.t('f_stock_end'), i18n.t('col_next_start'), i18n.t('col_gap')], cont, 'balance-continuity')), note: i18n.t('bal_check_note') }),
    card({ title: i18n.t('bal_share_title'), cls: 'qs-col-6', testid: 'bal-share', meta: metaLine(i18n, { period: '2015–2017', source: schemeSrc(i18n, '8.1', '295'), unit: '%', category: i18n.t('cat_all') }),
      body: table([i18n.t('col_year'), i18n.t('sh_util'), i18n.t('sh_neutr'), i18n.t('sh_storage')], shares, 'balance-shares'), note: i18n.t('bal_share_note') }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'bal-nosankey', html: i18n.t('bal_nosankey') })));
}
