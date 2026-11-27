// Section 2 — ТКО by municipality (scheme 2019, table 3.2, average 2013–2015, thousand t/yr). Absolute values and
// shares only: the population column is not a confirmed denominator (see the comparison with the 2010 census), so
// no per-capita metric is computed. The normative forecast (table 4.5) is shown separately as a forecast.
import { h } from '../../../components/core.js';
import { segmented } from '../../../components/widgets.js';
import { card, chartBox, table, metaLine, schemeSrc, moName, C, pct, kpi } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const T = model.hist.tko, F = model.hist.forecast;
  const sort = state.get('tsort') === 'name' ? 'name' : 'tko';
  const rows = [...T.rows].sort((a, b) => (sort === 'tko' ? b.tko_kt - a.tko_kt : moName(a.mo).localeCompare(moName(b.mo), 'ru')));
  const totV = T.sum_verified.tko_kt;
  const bars = [...rows].reverse();
  const barEl = chartBox('qs-chart--xl');
  host.mount(barEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, formatter: (ps) => {
      const r = bars[ps[0].dataIndex];
      return `<b>${moName(r.mo)}</b><br>${i18n.num(r.tko_kt, 1)} ${i18n.t('u_kt_y')}${r.verified ? '' : '<br>' + i18n.t('unverified_row')}`;
    } },
    grid: { left: 8, right: 30, top: 8, bottom: 28, containLabel: true },
    xAxis: { type: 'value', name: i18n.t('u_kt_y'), nameLocation: 'middle', nameGap: 24 },
    yAxis: { type: 'category', data: bars.map((r) => moName(r.mo) + (r.verified ? '' : ' *')), axisLabel: { fontSize: 10, width: 190, overflow: 'truncate' } },
    series: [{ type: 'bar', data: bars.map((r) => ({ value: r.tko_kt, itemStyle: { color: r.verified ? C.hist : C.team, opacity: r.verified ? 1 : 0.6 } })),
      label: { show: true, position: 'right', fontSize: 10, formatter: (p) => i18n.num(p.value, 1) } }],
  }), { aria: i18n.t('tko_bar_title') });

  const tRows = rows.map((r) => [{ t: moName(r.mo), l: true }, i18n.t('type_' + r.type), i18n.num(r.tko_kt, 1), r.verified ? pct(i18n, r.tko_kt / totV, 1) : '—',
    { t: i18n.t('src_' + r.source), l: true }]);
  const popRows = rows.map((r) => [{ t: moName(r.mo), l: true }, i18n.num(r.pop_2015), r.census_2010 == null ? '—' : i18n.num(r.census_2010),
    r.diff_vs_census_pct == null ? '—' : `${r.diff_vs_census_pct > 0 ? '+' : ''}${i18n.num(r.diff_vs_census_pct, 1)}%`, r.equals_census_2010 ? i18n.t('yes') : '']);

  const fEl = chartBox();
  const years = Object.keys(F.total).filter((k) => /^20\d\d$/.test(k));
  host.mount(fEl, (tk) => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => `${i18n.num(v / 1000, 1)} ${i18n.t('u_kt_y')}` },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: years }, yAxis: { type: 'value', name: i18n.t('u_kt_y'), axisLabel: { formatter: (v) => i18n.num(v / 1000, 0) } },
    series: [{ type: 'line', name: i18n.t('forecast'), data: years.map((y) => F.total[y]), lineStyle: { type: 'dashed', color: C.accent }, itemStyle: { color: C.accent } }],
  }), { aria: i18n.t('tko_fc_title') });

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'tko-intro', html: i18n.t('tko_intro') }),
    kpi(i18n.t('k_tko'), `${i18n.num(totV, 1)} ${i18n.t('u_kt_y')}`, i18n.t('k_tko_meta', { n: T.sum_verified.n }), 'kpi-tko-sum', 'qs-col-4'),
    kpi(i18n.t('k_table_total'), `${i18n.num(T.table_total.tko_kt_per_year, 1)}* ${i18n.t('u_kt_y')}`, i18n.t('k_table_total_meta'), 'kpi-tko-table', 'qs-col-4'),
    kpi(i18n.t('k_unverified'), `${i18n.num(T.sum_all.n - T.sum_verified.n)}`, i18n.t('k_unverified_meta', { v: i18n.num(T.sum_all.tko_kt - T.sum_verified.tko_kt, 1) }), 'kpi-tko-unver', 'qs-col-4'),
    card({ title: i18n.t('tko_bar_title'), meta: metaLine(i18n, { period: i18n.t('p_2013_2015'), source: schemeSrc(i18n, '3.2', '26–27'), unit: i18n.t('u_kt_y'), category: i18n.t('cat_tko') }),
      testid: 'tko-bar', tools: segmented([['tko', i18n.t('sort_tko')], ['name', i18n.t('sort_name')]], sort, (v) => state.set({ tsort: v }), i18n.t('sort')),
      body: barEl, note: i18n.t('tko_bar_note') }),
    card({ title: i18n.t('tko_table_title'), meta: metaLine(i18n, { period: i18n.t('p_2013_2015'), source: schemeSrc(i18n, '3.2', '26–27'), unit: i18n.t('u_kt_y'), category: i18n.t('cat_tko') }),
      testid: 'tko-table', cls: 'qs-col-6', body: h('div', { class: 'ws-scroll' }, table([{ t: i18n.t('col_mo'), l: true }, i18n.t('col_type'), i18n.t('u_kt_y'), i18n.t('col_share'), { t: i18n.t('col_provenance'), l: true }], tRows, 'tko-rows')),
      note: i18n.t('tko_table_note') }),
    card({ title: i18n.t('tko_pop_title'), meta: metaLine(i18n, { period: i18n.t('p_pop'), source: i18n.t('src_pop'), unit: i18n.t('u_people'), category: i18n.t('cat_pop') }),
      testid: 'tko-pop', cls: 'qs-col-6', body: h('div', { class: 'ws-scroll' }, table([{ t: i18n.t('col_mo'), l: true }, i18n.t('col_pop2015'), i18n.t('col_census2010'), i18n.t('col_diff'), i18n.t('col_equal2010')], popRows, 'pop-table')),
      note: i18n.t('tko_pop_note', { tbl: i18n.num(T.table_total.pop_2015_01_01), sum: i18n.num(T.sum_verified.pop_2015), census: i18n.num(T.census_2010_total) }) }),
    card({ title: i18n.t('tko_fc_title'), meta: metaLine(i18n, { period: i18n.t('p_fc'), source: schemeSrc(i18n, '4.5', '160–161'), unit: i18n.t('u_kt_y'), category: i18n.t('cat_tko_fc') }),
      testid: 'tko-fc', body: fEl, note: i18n.t('tko_fc_note', { f: i18n.num(F.total['2019'] / 1000, 1), a: i18n.num(totV, 1) }) })));
}
