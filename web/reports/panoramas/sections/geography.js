// Section «География» (Stage 10b): countries (map + table), regions, cities (GeoNames rule) and an aggregated density
// grid. Geographic aggregates only — no years, months or dates (time lives in other sections). Views per panorama
// describe the snapshot and depend on the age of the uploads; they are not a measure of a place's attractiveness.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, table } from './common.js';
import { CAT_COLORS, catSet, catSetKey, catSource, setFilter, name } from './catcommon.js';

const METRICS = ['n', 'views', 'per', 'median'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const S = catSet(ctx), G = S.geography, all = model.catalog.sets.all;
  const metric = METRICS.includes(state.get('gmetric')) ? state.get('gmetric') : 'n';
  const fmt = (m, v) => (m === 'per' ? i18n.num(v, 0) : i18n.num(v));
  const totN = S.n, totV = S.views;

  // 1. country map (choropleth)
  const mapEl = chartBox('qs-chart--tall');
  const vals = G.countries.map((c) => c[metric]);
  host.mount(mapEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => {
      const c = G.countries.find((x) => x.iso3 === p.name);
      return c ? `<b>${name(i18n, c)}</b><br>${i18n.t('g_n')}: ${i18n.num(c.n)}<br>${i18n.t('g_views')}: ${i18n.num(c.views)}<br>${i18n.t('g_per')}: ${i18n.num(c.per, 0)}<br>${i18n.t('g_median')}: ${i18n.num(c.median)}` : '';
    } },
    visualMap: { type: 'continuous', min: Math.min(...vals), max: Math.max(...vals), left: 8, bottom: 8, calculable: false, itemHeight: 90,
      text: [fmt(metric, Math.max(...vals)), fmt(metric, Math.min(...vals))], textStyle: { color: tk.text2, fontSize: 11 },
      inRange: { color: ['#c6dbef', '#6baed6', '#2171b5', '#08306b'] } },
    series: [{ type: 'map', map: 'qs-world', roam: true, scaleLimit: { min: 1, max: 20 }, left: 4, right: 4, top: 6, bottom: 6, showLegendSymbol: false,
      itemStyle: { areaColor: tk.nodata || '#e8e8e8', borderColor: tk.surface, borderWidth: 0.4 }, emphasis: { label: { show: false } }, select: { disabled: true },
      data: G.countries.map((c) => ({ name: c.iso3, value: c[metric] })) }],
  }), { aria: i18n.t('geo_map_title') });

  // 2. countries table
  const crows = G.countries.map((c) => [{ t: name(i18n, c), l: true }, i18n.num(c.n), i18n.pct(c.n / totN, 1), i18n.num(c.views), i18n.pct(c.views / totV, 1),
    i18n.num(c.per, 0), i18n.num(c.median), c.coastal ? i18n.num(c.coastal) : '—']);
  if (G.countries_other.n) crows.push([{ t: i18n.t('g_other', { k: model.catalog.meta.k }), l: true }, i18n.num(G.countries_other.n), '', i18n.num(G.countries_other.views), '', '', '', '']);
  const heads = [{ t: i18n.t('col_country'), l: true }, i18n.t('g_n'), i18n.t('g_share_n'), i18n.t('g_views'), i18n.t('g_share_v'), i18n.t('g_per'), i18n.t('g_median'), i18n.t('g_coastal')];

  // 3. regions: top bars
  const regEl = chartBox('qs-chart--tall');
  const regs = G.admin1.slice(0, 20).reverse();
  host.mount(regEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => fmt(metric, v) },
    grid: { left: 8, right: 24, top: 8, bottom: 8, containLabel: true },
    xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    yAxis: { type: 'category', data: regs.map((r) => name(i18n, r)), axisLabel: { fontSize: 11, width: 150, overflow: 'truncate' } },
    series: [{ type: 'bar', itemStyle: { color: CAT_COLORS.all }, data: regs.map((r) => r[metric]) }],
  }), { aria: i18n.t('geo_regions_title') });
  const rrows = G.admin1.map((r) => [{ t: name(i18n, r), l: true }, name(i18n, G.countries.find((c) => c.iso3 === r.iso3) || { ru: r.iso3, en: r.iso3 }),
    i18n.num(r.n), i18n.num(r.views), i18n.num(r.per, 0), i18n.num(r.median)]);
  if (G.admin1_other.n) rrows.push([{ t: i18n.t('g_other', { k: model.catalog.meta.k }), l: true }, '', i18n.num(G.admin1_other.n), i18n.num(G.admin1_other.views), '', '']);

  // 4. cities
  const cirows = G.cities.map((c) => [{ t: name(i18n, c), l: true }, name(i18n, G.countries.find((x) => x.iso3 === c.iso3) || { ru: c.iso3, en: c.iso3 }),
    i18n.num(c.n), i18n.num(c.views), i18n.num(c.per, 0), i18n.num(c.median)]);
  if (G.cities_other.n) cirows.push([{ t: i18n.t('g_other_cities'), l: true }, '', i18n.num(G.cities_other.n), i18n.num(G.cities_other.views), '', '']);
  const noCity = S.n - G.city_assigned;

  // 5. density grid (whole catalogue only; no dates). Area = a published city (zoomed) or the whole world.
  const Gr = all.grid;
  const areas = all.geography.cities.filter((c) => Gr.cells.some((x) => x.city === c.gid));
  const area = state.get('gcountry') === 'world' ? null : (areas.find((c) => String(c.gid) === state.get('gcountry')) || areas[0]);
  const cells = Gr.cells;
  const inC = area ? cells.filter((c) => c.city === area.gid) : cells;
  const lons = inC.map((c) => c.lon), lats = inC.map((c) => c.lat);
  const center = area ? [(Math.min(...lons) + Math.max(...lons)) / 2, (Math.min(...lats) + Math.max(...lats)) / 2] : [60, 30];
  const span = area ? Math.max(Math.max(...lons) - Math.min(...lons), (Math.max(...lats) - Math.min(...lats)) * 1.6, 0.15) : 360;
  const zoom = area ? Math.max(1, Math.min(400, 300 / span)) : 1;
  const gridEl = chartBox('qs-chart--tall');
  const maxN = Math.max(...inC.map((c) => c.n), 1);
  const sym = (n) => Math.round(area ? 5 + 22 * Math.sqrt(n / maxN) : 3 + 10 * Math.sqrt(n / maxN));
  host.mount(gridEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => p.data ? `${i18n.t('grid_cell', { km: p.data.km })}<br>${i18n.t('g_n')}: <b>${i18n.num(p.data.n)}</b><br>${i18n.t('g_views')}: ${i18n.num(p.data.views)}` : '' },
    legend: { top: 0, data: ['1', '5', '25'].map((k) => i18n.t('grid_leg', { km: k })) },
    geo: { map: 'qs-world', roam: true, center, zoom, scaleLimit: { min: 1, max: 400 }, top: 30, bottom: 6, left: 4, right: 4, silent: true,
      itemStyle: { areaColor: tk.nodata || '#e8e8e8', borderColor: tk.surface, borderWidth: 0.6 } },
    series: [1, 5, 25].map((km) => ({ type: 'scatter', coordinateSystem: 'geo', name: i18n.t('grid_leg', { km }),
      itemStyle: { color: CAT_COLORS['grid' + km], opacity: 0.75, borderColor: '#fff', borderWidth: 0.3 },
      data: cells.filter((c) => c.km === km).map((c) => ({ value: [c.lon, c.lat], symbolSize: sym(c.n), n: c.n, km: c.km, views: c.views })) })),
  }), { aria: i18n.t('geo_grid_title') });
  const hiddenHere = Object.values(Gr.hidden).reduce((a, b) => a + b, 0);

  main.append(h('div', { class: 'qs-grid' }, setFilter(ctx, [
    select(METRICS.map((m) => [m, i18n.t('gm_' + m)]), metric, (v) => state.set({ gmetric: v }), i18n.t('g_metric'), { 'data-testid': 'f-gmetric' })]),
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'geo-intro', html: i18n.t('geo_intro', {
      n: i18n.num(S.n), c: i18n.num(G.countries.length + (G.countries_other.groups || 0)), coast: i18n.num(G.coastal_total), coastp: i18n.pct(G.coastal_total / S.n, 0) }) }),
    card({ title: i18n.t('geo_map_title'), sub: i18n.t('gm_' + metric), source: catSource(ctx), testid: 'geo-map', cls: 'qs-col-7', body: mapEl, note: i18n.t('geo_map_note') }),
    card({ title: i18n.t('geo_regions_title'), sub: i18n.t('gm_' + metric) + ' · ' + i18n.t('top_n', { n: 20 }), source: catSource(ctx), testid: 'geo-regions', cls: 'qs-col-5', body: regEl }),
    card({ title: i18n.t('geo_countries_title'), source: catSource(ctx), testid: 'geo-countries', body: table(heads, crows, 'countries-table'), note: i18n.t('geo_countries_note') }),
    card({ title: i18n.t('geo_cities_title'), sub: `${G.cities.length}`, source: catSource(ctx), testid: 'geo-cities', cls: 'qs-col-6',
      body: table([{ t: i18n.t('col_city'), l: true }, i18n.t('col_country'), i18n.t('g_n'), i18n.t('g_views'), i18n.t('g_per'), i18n.t('g_median')], cirows, 'cities-table'),
      note: i18n.t('geo_cities_note', { assigned: i18n.pct(G.city_assigned / S.n, 1), none: i18n.num(noCity), edge: i18n.pct(G.city_ambiguous / Math.max(1, G.city_assigned), 0), k: model.catalog.meta.k }) }),
    card({ title: i18n.t('geo_admin1_title'), sub: `${G.admin1.length}`, source: catSource(ctx), testid: 'geo-admin1', cls: 'qs-col-6',
      body: table([{ t: i18n.t('col_region'), l: true }, i18n.t('col_country'), i18n.t('g_n'), i18n.t('g_views'), i18n.t('g_per'), i18n.t('g_median')], rrows, 'regions-table') }),
    card({ title: i18n.t('geo_grid_title'), source: catSource(ctx), testid: 'geo-grid',
      tools: select([['world', i18n.t('grid_world')], ...areas.map((c) => [String(c.gid), name(i18n, c)])], area ? String(area.gid) : 'world',
        (v) => state.set({ gcountry: v }), i18n.t('grid_area'), { 'data-testid': 'f-gcountry' }),
      body: gridEl,
      note: i18n.t('geo_grid_note', { k: Gr.k, hidden: i18n.num(hiddenHere), cells: i18n.num(inC.length) }) + (catSetKey(ctx) === 'published' ? ' ' + i18n.t('geo_grid_all_only') : '') })));
}
