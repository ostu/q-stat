// Section 7 — Recycling infrastructure in OpenStreetMap (amenity=recycling): containers, centres and objects without a
// type are never mixed; counts are of OSM objects, not of all existing infrastructure; opening hours and availability are
// not promised. © OpenStreetMap contributors, ODbL. No historical partner catalogue, bonuses or prices.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, kpi, pct, C } from './common.js';

const CATS = ['container', 'centre', 'other', 'unspecified'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const O = model.osm;
  if (O.status !== 'ok') {
    main.append(h('div', { class: 'qs-grid' }, h('div', { class: 'qs-col-12 wr-callout', 'data-testid': 'osm-unavailable', html: i18n.t('osm_unavailable') })));
    return;
  }
  const cat = ['all', ...CATS].includes(state.get('ocat')) ? state.get('ocat') : 'all';
  const mats = O.materials_list;
  const mat = mats.includes(state.get('omat')) ? state.get('omat') : 'all';
  const reg = model.idx[state.get('oreg')] != null ? state.get('oreg') : 'all';
  const bit = mat === 'all' ? null : 1 << mats.indexOf(mat);
  const pts = O.points.filter((p) => (cat === 'all' || CATS[p[2]] === cat) && (bit == null || (p[3] & bit)) && (reg === 'all' || p[4] === model.idx[reg]));
  const date = (O.lock.osm_base_timestamp || '').slice(0, 10);
  const m = (unit, lim) => metaLine(i18n, { period: i18n.t('p_osm', { d: date }), source: i18n.t('src_osm'), unit, category: i18n.t('cat_osm'), limit: lim });

  const mapEl = chartBox('qs-chart--xl');
  host.mount(mapEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => (p.data?.c != null ? `${i18n.t('cat_' + CATS[p.data.c])}<br>${ctx.name(model.ids[p.data.s])}` : '') },
    legend: { top: 0, data: CATS.filter((c) => cat === 'all' || c === cat).map((c) => i18n.t('cat_' + c)) },
    geo: { map: 'wr-ru', projection: model.laea.echartsProjection, roam: true, top: 30, bottom: 8, left: 4, right: 4, silent: true,
      itemStyle: { areaColor: tk.nodata, borderColor: tk.surface, borderWidth: 0.4 } },
    series: CATS.filter((c) => cat === 'all' || c === cat).map((c) => ({ type: 'scatter', coordinateSystem: 'geo', name: i18n.t('cat_' + c), symbolSize: 3,
      large: true, itemStyle: { color: C.cat[c], opacity: 0.75 }, data: pts.filter((p) => CATS[p[2]] === c).map((p) => ({ value: [p[1], p[0]], c: p[2], s: p[4] })) })),
  }), { aria: i18n.t('osm_map_title') });

  const tot = model.ids.map((u, i) => ({ u, n: CATS.reduce((a, c) => a + (cat === 'all' || c === cat ? O.by_subject[c][i] : 0), 0) })).sort((a, b) => b.n - a.n);
  const rkEl = chartBox('qs-chart--tall');
  host.mount(rkEl, (tk) => ({
    grid: { top: 8, right: 50, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${i18n.num(p.value)}</b>` },
    xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: tot.slice(0, 15).map((r) => ctx.name(r.u)), axisLabel: { width: 150, overflow: 'truncate' } },
    series: [{ type: 'bar', itemStyle: { color: C.osm }, data: tot.slice(0, 15).map((r) => r.n), label: { show: true, position: 'right', color: tk.text2 } }],
  }), { aria: i18n.t('osm_rank_title') });

  const mc = Object.entries(O.materials).slice(0, 15);
  const mtEl = chartBox('qs-chart--tall');
  host.mount(mtEl, (tk) => ({
    grid: { top: 8, right: 50, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${i18n.num(p.value)}</b>` },
    xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: mc.map(([k]) => i18n.t('mat_' + k)) },
    series: [{ type: 'bar', itemStyle: { color: C.tko }, data: mc.map(([, v]) => v), label: { show: true, position: 'right', color: tk.text2 } }],
  }), { aria: i18n.t('osm_mat_title') });

  const comp = O.completeness;
  const cpEl = chartBox();
  host.mount(cpEl, (tk) => ({
    grid: { top: 8, right: 50, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${i18n.pct(p.value, 1)}</b>` },
    xAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    yAxis: { type: 'category', inverse: true, data: Object.keys(comp).map((k) => i18n.t('attr_' + k)) },
    series: [{ type: 'bar', itemStyle: { color: C.muted }, data: Object.values(comp), label: { show: true, position: 'right', color: tk.text2, formatter: (p) => i18n.pct(p.value, 0) } }],
  }), { aria: i18n.t('osm_comp_title') });

  const zero = model.ids.filter((u, i) => CATS.every((c) => O.by_subject[c][i] === 0)).map((u) => ctx.name(u));
  const tRows = model.ids.map((u, i) => ({ u, i })).sort((a, b) => CATS.reduce((s, c) => s + O.by_subject[c][b.i], 0) - CATS.reduce((s, c) => s + O.by_subject[c][a.i], 0))
    .map(({ u, i }) => [{ t: ctx.name(u), l: true }, ...CATS.map((c) => i18n.num(O.by_subject[c][i])), i18n.num(CATS.reduce((s, c) => s + O.by_subject[c][i], 0)),
      model.percapita.enabled && model.percapita.osm_per_100k ? i18n.num(model.percapita.osm_per_100k[i], 1) : '—']);
  const subjOpts = [['all', i18n.t('all_subjects')], ...model.ids.map((u) => [u, ctx.name(u)]).sort((a, b) => a[1].localeCompare(b[1], i18n.locale))];

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'osm-intro', html: i18n.t('osm_intro') }),
    kpi(i18n.t('k_osm'), i18n.num(O.objects_in_85), i18n.t('k_osm_meta', { d: date }), 'kpi-osm-n'),
    kpi(i18n.t('cat_container'), i18n.num(O.categories.container || 0), pct(i18n, (O.categories.container || 0) / O.objects_in_85, 0), 'kpi-osm-cont'),
    kpi(i18n.t('cat_centre'), i18n.num(O.categories.centre || 0), pct(i18n, (O.categories.centre || 0) / O.objects_in_85, 0), 'kpi-osm-centre'),
    kpi(i18n.t('k_osm_zero'), i18n.num(zero.length), zero.join(', ') || '—', 'kpi-osm-zero'),
    h('div', { class: 'qs-card qs-col-12 qs-controls' },
      select([['all', i18n.t('all')], ...CATS.map((c) => [c, i18n.t('cat_' + c)])], cat, (v) => state.set({ ocat: v }), i18n.t('f_ocat'), { 'data-testid': 'f-ocat' }),
      select([['all', i18n.t('all')], ...mats.filter((k) => O.materials[k]).map((k) => [k, i18n.t('mat_' + k)])], mat, (v) => state.set({ omat: v }), i18n.t('f_omat'), { 'data-testid': 'f-omat' }),
      select(subjOpts, reg, (v) => state.set({ oreg: v }), i18n.t('f_subject'), { 'data-testid': 'f-oreg' })),
    card({ title: i18n.t('osm_map_title'), meta: m(i18n.t('u_objects'), i18n.t('lim_osm')), cls: 'qs-col-12', testid: 'osm-map',
      body: h('div', {}, mapEl, h('div', { class: 'wr-attrib', 'data-testid': 'osm-attribution', html: i18n.t('osm_attribution') })),
      note: i18n.t('osm_map_note', { n: i18n.num(pts.length) }) }),
    card({ title: i18n.t('osm_rank_title'), meta: m(i18n.t('u_objects'), i18n.t('lim_osm')), cls: 'qs-col-6', testid: 'osm-rank', body: rkEl, note: i18n.t('osm_rank_note') }),
    card({ title: i18n.t('osm_mat_title'), meta: m(i18n.t('u_objects'), i18n.t('lim_osm_tags')), cls: 'qs-col-6', testid: 'osm-mat', body: mtEl, note: i18n.t('osm_mat_note') }),
    card({ title: i18n.t('osm_comp_title'), meta: m('%', i18n.t('lim_osm_tags')), cls: 'qs-col-5', testid: 'osm-comp', body: cpEl, note: i18n.t('osm_comp_note') }),
    card({ title: i18n.t('osm_dedup_title'), cls: 'qs-col-7', testid: 'osm-dedup', body: h('div', { class: 'qs-prose', html: i18n.t('osm_dedup_html', {
      raw: i18n.num(O.elements_raw), n: i18n.num(O.elements_by_type.node || 0), w: i18n.num(O.elements_by_type.way || 0), r: i18n.num(O.elements_by_type.relation || 0),
      d1: i18n.num(O.dropped.node_inside_area || 0), d2: i18n.num(O.dropped.identical_node || 0), after: i18n.num(O.objects_after_dedup),
      ins: i18n.num(O.assignment.inside || 0), near: i18n.num(O.assignment.nearest_15km || 0), out: i18n.num(O.assignment.outside_85 || 0) }) }) }),
    card({ title: i18n.t('osm_table_title'), meta: m(i18n.t('u_objects'), i18n.t('lim_osm')), testid: 'osm-table-card', body: h('div', { class: 'wr-scroll' },
      table([{ t: i18n.t('col_subject'), l: true }, ...CATS.map((c) => i18n.t('cat_' + c)), i18n.t('total'), i18n.t('col_per100k')], tRows, 'osm-table')),
      note: model.percapita.enabled ? i18n.t('osm_pc_on') : i18n.t('osm_pc_off') })));
}
