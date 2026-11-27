// Section 2 — Geography: where waste mass (section I, all waste) is generated, regional shares and concentration.
// Absolute values only unless validated population is available; mass reflects industrial specialisation, not harm.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, choropleth, mt, pct, src1, C, yearItems } from './common.js';

const METRICS = ['generated', 'stock_end', 'utilised', 'placed_burial', 'placed_storage'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const Y = model.years.map(String).includes(state.get('year')) ? state.get('year') : String(model.years[model.years.length - 1]);
  const metric = METRICS.includes(state.get('gmetric')) ? state.get('gmetric') : 'generated';
  const n = ['5', '10', '20'].includes(state.get('topn')) ? Number(state.get('topn')) : 10;
  const vals = model.s1.metrics[metric][Y];
  const byId = Object.fromEntries(model.ids.map((u, i) => [u, vals[i]]));
  const tot = vals.reduce((a, b) => a + (b || 0), 0);
  const kind = model.meta.metrics[metric].kind;
  const m = metaLine(i18n, { period: kind === 'stock' ? i18n.t('p_end_of', { y: Y }) : Y, source: i18n.t('src_s1'), unit: i18n.t('u_mt'),
    category: i18n.t('cat_all'), limit: i18n.t('lim_mass') });
  const fmt = (v) => `${i18n.num(v / 1e6, v >= 1e8 ? 0 : 2)} ${i18n.t('u_mt')}`;

  const mapEl = chartBox('qs-chart--xl');
  host.mount(mapEl, (tk) => choropleth(ctx, tk, byId, fmt, i18n.t('f_' + metric), (v) => i18n.num(v / 1e6, v >= 1e7 ? 0 : 1)), { aria: i18n.t('geo_map_title') });

  const rows = model.ids.map((u, i) => ({ u, v: vals[i] })).filter((x) => x.v != null).sort((a, b) => b.v - a.v);
  const topEl = chartBox('qs-chart--tall');
  host.mount(topEl, (tk) => ({
    grid: { top: 8, right: 70, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${fmt(p.value)}</b> (${pct(i18n, p.value / tot, 1)})` },
    xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.num(v / 1e6, 0) }, name: i18n.t('u_mt') },
    yAxis: { type: 'category', inverse: true, data: rows.slice(0, n).map((r) => ctx.name(r.u)), axisLabel: { width: 150, overflow: 'truncate' } },
    series: [{ type: 'bar', itemStyle: { color: C.all }, data: rows.slice(0, n).map((r) => r.v),
      label: { show: true, position: 'right', color: tk.text2, formatter: (p) => pct(i18n, p.value / tot, 1) } }],
  }), { aria: i18n.t('geo_top_title') });

  const cum = []; let acc = 0;
  for (const r of rows) { acc += r.v; cum.push(acc / tot); }
  const lzEl = chartBox();
  host.mount(lzEl, (tk) => ({
    tooltip: { trigger: 'axis', formatter: (p) => `${i18n.t('geo_cum_n', { n: p[0].axisValue })}: <b>${pct(i18n, p[0].value, 1)}</b>` },
    grid: { left: 8, right: 16, top: 24, bottom: 24, containLabel: true },
    xAxis: { type: 'category', data: cum.map((_, i) => String(i + 1)), name: i18n.t('geo_cum_x'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [{ type: 'line', symbol: 'none', areaStyle: { opacity: 0.15 }, itemStyle: { color: C.all }, data: cum,
      markLine: { symbol: 'none', silent: true, lineStyle: { color: tk.muted, type: 'dashed' }, label: { position: 'insideStartTop', color: tk.muted, formatter: (p) => i18n.pct(p.value, 0) }, data: [{ yAxis: 0.5 }, { yAxis: 0.9 }] } }],
  }), { aria: i18n.t('geo_cum_title') });

  const con = model.s1.concentration[Y];
  const tRows = rows.map((r, i) => [String(i + 1), { t: ctx.name(r.u), l: true }, { t: i18n.t('fd_' + model.subj[r.u].fd_en.replace(/\W/g, '')), l: true },
    mt(i18n, r.v, 2), pct(i18n, r.v / tot, 2)]);
  const missing = model.ids.filter((u, i) => vals[i] == null).map((u) => ctx.name(u));

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'geo-intro', html: i18n.t('geo_intro') }),
    h('div', { class: 'qs-card qs-col-12 qs-controls' },
      select(yearItems(model), Y, (v) => state.set({ year: v }), i18n.t('f_year'), { 'data-testid': 'f-year' }),
      select(METRICS.map((k) => [k, i18n.t('f_' + k)]), metric, (v) => state.set({ gmetric: v }), i18n.t('f_metric'), { 'data-testid': 'f-gmetric' }),
      h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_topn')), segmented([['5', '5'], ['10', '10'], ['20', '20']], String(n), (v) => state.set({ topn: v }), i18n.t('f_topn')))),
    card({ title: i18n.t('geo_map_title'), meta: m, cls: 'qs-col-7', testid: 'geo-map', body: mapEl, note: i18n.t('geo_map_note') }),
    card({ title: i18n.t('geo_top_title', { n }), meta: m, cls: 'qs-col-5', testid: 'geo-top', body: topEl, note: i18n.t('geo_top_note') }),
    card({ title: i18n.t('geo_cum_title'), meta: m, cls: 'qs-col-6', testid: 'geo-cum', body: lzEl,
      note: i18n.t('geo_cum_note', { t5: pct(i18n, cum[4], 1), t10: pct(i18n, cum[9], 1), half: cum.findIndex((c) => c >= 0.5) + 1,
        hhi: metric === 'generated' ? i18n.num(con.hhi, 3) : '—' }) }),
    card({ title: i18n.t('geo_table_title'), meta: m, cls: 'qs-col-6', testid: 'geo-table-card', body: h('div', { class: 'wr-scroll' },
      table(['#', { t: i18n.t('col_subject'), l: true }, { t: i18n.t('col_fd'), l: true }, i18n.t('u_mt'), i18n.t('col_share')], tRows, 'geo-table')),
      note: missing.length ? i18n.t('geo_missing', { list: missing.join(', ') }) : i18n.t('geo_complete') })));
}
