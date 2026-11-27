// Section 2 — Territories: 38 ТИК of 2018 (five Vladivostok districts separately). No historical polygons exist in the
// project, so ТИК are drawn as circles at the ТИК office addresses over the regional outline (Natural Earth) — a
// schematic, not boundaries. Precincts are drawn only where the 2018 address list gives coordinates whose address
// matches the ТИК; others stay in tables and totals. Coordinates are never invented.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, table, filters, dayIndex, denom, sums, share, turnout, tikName, candName, pct, srcProtocols, kpi } from './common.js';

const METRICS = ['turnout', 'cand', 'margin'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const di = dayIndex(ctx), day = model.days[di], d = denom(ctx);
  const nc = day.candidates.length;
  const ci = Math.min(nc - 1, Math.max(0, Number(state.get('cand')) || 0));
  const metric = METRICS.includes(state.get('tmetric')) ? state.get('tmetric') : 'turnout';
  const useMargin = metric === 'margin' && nc === 2;
  const val = (t) => (metric === 'turnout' ? turnout(t) : useMargin ? (t.votes[0] - t.votes[1]) / t.boxes : share(t, ci, d));
  const byTik = model.tiks.map((tk, i) => ({ tk, i, t: sums(day.rows.filter((o) => o.tik === i), nc) })).filter((x) => x.t.n);
  const unknown = sums(day.rows.filter((o) => o.tik < 0), nc);
  const vals = byTik.map((x) => val(x.t));
  const vmin = Math.min(...vals), vmax = Math.max(...vals);
  const maxReg = Math.max(...byTik.map((x) => x.t.reg));
  const metricLabel = metric === 'turnout' ? i18n.t('m_turnout') : useMargin ? i18n.t('m_margin', { a: candName(i18n, day.candidates[0]), b: candName(i18n, day.candidates[1]) })
    : `${candName(i18n, day.candidates[ci])} · ${i18n.t('denom_' + d)}`;

  const mapEl = chartBox('qs-chart--xl');
  host.mount(mapEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => (p.data?.t ? `<b>${p.data.name}</b><br>${metricLabel}: ${pct(i18n, p.data.v, 2)}<br>${i18n.t('m_registered')}: ${i18n.num(p.data.t.reg)}<br>${i18n.t('m_uik')}: ${i18n.num(p.data.t.n)}` : '') },
    visualMap: { type: 'continuous', min: useMargin ? -Math.max(Math.abs(vmin), Math.abs(vmax)) : vmin, max: useMargin ? Math.max(Math.abs(vmin), Math.abs(vmax)) : vmax,
      dimension: 2, seriesIndex: 0, left: 8, bottom: 8, itemHeight: 90, calculable: false, textStyle: { color: tk.text2, fontSize: 11 },
      formatter: (v) => i18n.pct(v, 0), inRange: { color: useMargin ? ['#1f77b4', '#f7f7f7', '#d62728'] : ['#deebf7', '#6baed6', '#08306b'] } },
    geo: { map: 'v18-primorye', roam: true, left: 8, right: 8, top: 8, bottom: 8, silent: true, itemStyle: { areaColor: tk.nodata || '#eef0f3', borderColor: tk.axis } },
    series: [{ type: 'scatter', coordinateSystem: 'geo', itemStyle: { borderColor: '#fff', borderWidth: 0.8, opacity: 0.9 },
      data: byTik.filter((x) => model.meta.tik_points[x.tk.id]).map((x) => ({ name: tikName(i18n, x.tk), value: [...model.meta.tik_points[x.tk.id], val(x.t)], v: val(x.t), t: x.t,
        symbolSize: 8 + 30 * Math.sqrt(x.t.reg / maxReg) })) }],
  }), { aria: i18n.t('tr_map_title') });

  // Vladivostok precinct map on the OSM-derived basemap (verified coordinates only)
  const vlEl = chartBox('qs-chart--xl');
  const vlRows = day.rows.filter((o) => o.lat != null && o.tik >= 0 && model.tiks[o.tik].group === 'vladivostok');
  const pv = (o) => val({ ...sums([o], nc) });
  host.mount(vlEl, (tk) => {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    const bm = model.vl;
    return {
      tooltip: { trigger: 'item', formatter: (p) => (p.data?.o ? `${i18n.t('uik_n', { n: p.data.o.uik })} · ${tikName(i18n, model.tiks[p.data.o.tik])}<br>${metricLabel}: ${pct(i18n, p.data.value[2], 1)}<br>${i18n.t('m_registered')}: ${i18n.num(p.data.o.reg)}` : '') },
      visualMap: { type: 'continuous', min: useMargin ? -1 : 0, max: 1, dimension: 2, seriesIndex: 2, left: 8, bottom: 8, itemHeight: 80, calculable: false,
        formatter: (v) => i18n.pct(v, 0), textStyle: { color: tk.text2, fontSize: 11 }, inRange: { color: useMargin ? ['#1f77b4', '#f7f7f7', '#d62728'] : ['#deebf7', '#6baed6', '#08306b'] } },
      geo: { map: 'v18-vl-bbox', roam: true, aspectScale: Math.cos(43.1 * Math.PI / 180), left: 4, right: 4, top: 4, bottom: 24, silent: true,
        itemStyle: { areaColor: 'transparent', borderColor: 'transparent' } },
      series: [
        { type: 'lines', coordinateSystem: 'geo', polyline: true, silent: true, animation: false, lineStyle: { color: dark ? '#4f7fa8' : '#6a9cc9', width: 1 }, data: bm.coast.map((c) => ({ coords: c })) },
        { type: 'lines', coordinateSystem: 'geo', polyline: true, silent: true, animation: false, progressive: 2000,
          data: bm.roads.filter((r) => r.c <= 2).map((r) => ({ coords: r.p, lineStyle: { width: r.c === 1 ? 1.2 : 0.7, color: dark ? '#5b606a' : '#c9ccd1' } })) },
        { type: 'scatter', coordinateSystem: 'geo', symbolSize: (v, p) => 4 + 8 * Math.sqrt(p.data.o.reg / 3000), itemStyle: { borderColor: dark ? '#111' : '#fff', borderWidth: 0.6 },
          data: vlRows.map((o) => ({ value: [o.lon, o.lat, pv(o)], o })) },
      ],
      graphic: [{ type: 'text', right: 8, bottom: 4, style: { text: bm.attribution, fill: tk.muted, fontSize: 10 } }],
    };
  }, { aria: i18n.t('tr_vl_title') });

  const rows = byTik.map((x) => [{ t: tikName(i18n, x.tk), l: true }, i18n.t('grp_' + x.tk.group), i18n.num(x.t.n), i18n.num(x.t.reg), pct(i18n, turnout(x.t), 1),
    ...day.candidates.map((c, i) => pct(i18n, share(x.t, i, d), 1)), i18n.num(day.rows.filter((o) => o.tik === x.i && o.special).length)]);
  if (unknown.n) rows.push([{ t: i18n.t('tik_unknown'), l: true }, '—', i18n.num(unknown.n), i18n.num(unknown.reg), pct(i18n, turnout(unknown), 1),
    ...day.candidates.map((c, i) => pct(i18n, share(unknown, i, d), 1)), '']);

  const tikSel = state.get('tik') === 'all' ? null : Number(state.get('tik'));
  const uikRows = day.rows.filter((o) => tikSel == null ? false : o.tik === tikSel).map((o) => [i18n.num(o.uik), i18n.num(o.reg), pct(i18n, o.issued / o.reg, 1),
    ...day.candidates.map((c, i) => pct(i18n, d === 'boxes' ? o.votes[i] / o.boxes : d === 'valid' ? o.votes[i] / o.valid : o.votes[i] / o.reg, 1)),
    o.special ? i18n.t('yes') : '', i18n.t('match_' + o.match), i18n.t('coord_' + o.coord)]);
  const cc = day.rows.reduce((a, o) => ({ ...a, [o.coord]: (a[o.coord] || 0) + 1 }), {});

  main.append(h('div', { class: 'qs-grid' },
    filters(ctx, { denom: true }),
    h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
      select(METRICS.filter((m) => m !== 'margin' || nc === 2).map((m) => [m, i18n.t('tm_' + m)]), metric, (v) => state.set({ tmetric: v }), i18n.t('f_metric'), { 'data-testid': 'f-tmetric' }),
      metric === 'cand' ? select(day.candidates.map((c, i) => [String(i), candName(i18n, c)]), String(ci), (v) => state.set({ cand: v }), i18n.t('f_cand'), { 'data-testid': 'f-cand' }) : null),
    card({ title: i18n.t('tr_map_title'), sub: metricLabel, source: srcProtocols(i18n) + ' · Natural Earth', cls: 'qs-col-6', testid: 'tr-map', body: mapEl, note: i18n.t('tr_map_note') }),
    card({ title: i18n.t('tr_vl_title'), sub: metricLabel, source: srcProtocols(i18n) + ' · © OpenStreetMap (ODbL)', cls: 'qs-col-6', testid: 'tr-vl', body: vlEl,
      note: i18n.t('tr_vl_note', { n: i18n.num(vlRows.length), of: i18n.num(day.rows.filter((o) => o.tik >= 0 && model.tiks[o.tik].group === 'vladivostok').length) }) }),
    kpi(i18n.t('coord_verified'), i18n.num(cc.verified || 0), i18n.t('geo_of', { n: i18n.num(day.rows.length) }), 'kpi-coord-verified', 'qs-col-4'),
    kpi(i18n.t('coord_none'), i18n.num(cc.none || 0), i18n.t('geo_none_meta'), 'kpi-coord-none', 'qs-col-4'),
    kpi(i18n.t('coord_tik_unconfirmed'), i18n.num((cc.tik_unconfirmed || 0) + (cc.outside_region || 0)), i18n.t('geo_unconf_meta'), 'kpi-coord-unconf', 'qs-col-4'),
    card({ title: i18n.t('tr_table_title'), sub: i18n.t('denom_' + d), source: srcProtocols(i18n), testid: 'tr-table',
      body: table([{ t: i18n.t('col_tik'), l: true }, i18n.t('col_group'), i18n.t('m_uik'), i18n.t('m_registered'), i18n.t('m_turnout'),
        ...day.candidates.map((c) => candName(i18n, c)), i18n.t('col_special')], rows, 'tik-table'), note: i18n.t('tr_table_note') }),
    card({ title: i18n.t('tr_uik_title'), source: srcProtocols(i18n), testid: 'tr-uik',
      tools: select([['all', i18n.t('choose_tik')], ...byTik.map((x) => [String(x.i), tikName(i18n, x.tk)])], tikSel == null ? 'all' : String(tikSel),
        (v) => state.set({ tik: v }), i18n.t('col_tik'), { 'data-testid': 'f-tik' }),
      body: tikSel == null ? h('p', { class: 'qs-card__sub' }, i18n.t('choose_tik_hint')) : h('div', { class: 'v18-scroll' },
        table([i18n.t('col_uik'), i18n.t('m_registered'), i18n.t('m_turnout'), ...day.candidates.map((c) => candName(i18n, c)), i18n.t('col_special'),
          i18n.t('col_match'), i18n.t('col_coord')], uikRows, 'uik-table')), note: i18n.t('tr_uik_note') })));
}
