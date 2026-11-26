// Section 3 — Geography: protected density grid (equal-area 5 km cells, ≥10 accidents), concentration, settlements, roads.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, src, yearOptions, SETTLE, ROADS, PALETTE, pv, yearTotal, wrapLegend } from './common.js';

const BREAKS = [10, 25, 50, 100, 250, 500, 1000];

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const g = model.grid;
  const s = g.cell_km;
  const layer = state.get('layer') === 'fatal' ? 'fatal' : 'all';
  const gyear = state.get('gyear');
  const yIdx = gyear ? model.years.indexOf(Number(gyear)) : -1;
  const effLayer = yIdx >= 0 ? 'all' : layer;           // yearly values exist only for the «all crashes» layer
  const greg = state.get('greg');
  const lp = model.laea;

  // region bbox in projected km for zooming
  const proj = (lon, lat) => lp.forward(lon, lat);
  const bbox = (features) => {
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const f of features) {
      const polys = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates;
      for (const poly of polys) for (const [lon, lat] of poly[0]) { const [x, y] = proj(lon, lat); x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
    }
    return [x0, y0, x1, y1];
  };
  const all = bbox(model.geo.features);
  let center = null, zoom = 1;
  if (greg) {
    const fs = model.geo.features.filter((f) => f.properties.unit === greg);
    if (fs.length) {
      const b = bbox(fs);
      center = lp.inverse((b[0] + b[2]) / 2, (b[1] + b[3]) / 2);
      zoom = Math.max(1, Math.min(60, 0.85 * Math.min((all[2] - all[0]) / Math.max(20, b[2] - b[0]), (all[3] - all[1]) / Math.max(20, b[3] - b[1]))));
    }
  }
  const value = (c) => (yIdx >= 0 ? (c[4] ? c[4][yIdx] : null) : (effLayer === 'fatal' ? c[3] : c[2]));
  const cells = g.cells.map((c) => [c[0], c[1], value(c)]).filter((c) => c[2] != null);

  const mapEl = chartBox('qs-chart--xl');
  const mapOpt = (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => (p.seriesType === 'custom'
      ? `${i18n.t(effLayer === 'fatal' ? 'grid_tt_fatal' : 'grid_tt_all', { n: i18n.num(p.value[2]), km: s })}${gyear ? ' · ' + gyear : ' · 2015–2025'}`
      : (model.unitById[p.data?.unit] ? ctx.name(model.unitById[p.data.unit]) : '')) },
    geo: { map: 'qs-ru', projection: lp.echartsProjection, roam: true, ...(center ? { center, zoom } : {}), left: 4, right: 4, top: 4, bottom: 40,
      itemStyle: { areaColor: tk.surface, borderColor: tk.axis, borderWidth: 0.5 }, emphasis: { disabled: true }, silent: false, select: { disabled: true } },
    visualMap: { type: 'piecewise', dimension: 2, seriesIndex: 0, orient: 'horizontal', left: 'center', bottom: 4, itemWidth: 14, itemHeight: 10,
      textStyle: { color: tk.text2, fontSize: 11 },
      pieces: BREAKS.map((b, i) => ({ gte: b, ...(i < BREAKS.length - 1 ? { lt: BREAKS[i + 1] } : {}), color: tk.seq[Math.min(i, 6)],
        label: i < BREAKS.length - 1 ? `${b}–${BREAKS[i + 1] - 1}` : `≥ ${b}` })) },
    series: [{
      type: 'custom', coordinateSystem: 'geo', data: cells, progressive: 4000, animation: false,
      renderItem: (params, api) => {
        const i = api.value(0), j = api.value(1);
        const pts = [[i, j], [i + 1, j], [i + 1, j + 1], [i, j + 1]].map(([a, b]) => api.coord(lp.inverse(a * s, b * s)));
        // thin same-colour outline keeps 5 km cells visible at country scale
        return { type: 'polygon', shape: { points: pts }, style: { fill: api.visual('color'), stroke: api.visual('color'), lineWidth: 0.9 } };
      },
    }],
  });

  // concentration curve
  const coEl = chartBox();
  const coOpt = (tk) => ({
    grid: { top: 20, right: 20, bottom: 36 }, tooltip: { trigger: 'axis', formatter: (ps) => `${i18n.t('conc_x')}: ${i18n.pct(ps[0].value[0], 1)}<br>${i18n.t('conc_y')}: ${i18n.pct(ps[0].value[1], 1)}` },
    xAxis: { type: 'value', min: 0, max: 1, name: i18n.t('conc_x'), nameLocation: 'middle', nameGap: 24, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    yAxis: { type: 'value', min: 0, max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [{ type: 'line', showSymbol: false, data: g.concentration.map((r) => [r[1], r[2]]), areaStyle: { opacity: 0.12 }, itemStyle: { color: tk.accent } },
      { type: 'line', showSymbol: false, silent: true, data: [[0, 0], [1, 1]], lineStyle: { type: 'dashed', color: tk.axis }, tooltip: { show: false } }],
  });

  // settlement and road shares by year (national, comparable geography)
  // denominator = all crashes of the year (protected month table), so hidden categories never inflate visible shares
  const share = (table, keys) => model.years.map((y) => {
    const row = model.national[table][String(y)] || {};
    const tot = yearTotal(model, y);
    return keys.map((k) => (pv(row, k) == null || !tot ? null : pv(row, k) / tot));
  });
  const stackedShare = (table, keys, label) => (tk) => {
    const sh = share(table, keys);
    return {
      legend: wrapLegend(tk), grid: { top: 76, bottom: 28 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
      xAxis: { type: 'category', data: model.years.map(String) }, yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: keys.map((k, i) => ({ name: i18n.t(label + k), type: 'bar', stack: 's', itemStyle: { color: PALETTE[i % PALETTE.length] }, data: sh.map((r) => r[i]) })),
    };
  };
  const stEl = chartBox(), rdEl = chartBox();
  const hiddenShare = 1 - (model.meta.grid_stats.crashes_in_shown_cells_share || 0);

  const regs = model.units.filter((u) => u.comparable === '1').sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale));
  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    segmented([['all', i18n.t('layer_all')], ['fatal', i18n.t('layer_fatal')]], effLayer, (v) => state.set({ layer: v, ...(v === 'fatal' ? { gyear: '' } : {}) }), i18n.t('layer')),
    select(yearOptions(ctx), gyear, (v) => state.set({ gyear: v, ...(v ? { layer: 'all' } : {}) }), i18n.t('year'), { 'data-testid': 'grid-year' }),
    select([['', i18n.t('whole_country')], ...regs.map((u) => [u.unit_id, ctx.name(u)])], greg, (v) => state.set({ greg: v }), i18n.t('zoom_to'), { 'data-testid': 'grid-region' }));

  main.append(h('div', { class: 'qs-grid' }, controls,
    card({ title: i18n.t('ge1_title'), sub: i18n.t(effLayer === 'fatal' ? 'layer_fatal' : 'layer_all'), source: src(ctx, 'grid', gyear || '2015–2025'), body: mapEl, testid: 'ge-1',
      note: i18n.t('ge1_note', { k: model.meta.privacy.k, km: s, hidden: i18n.pct(hiddenShare, 1), yearly: i18n.num(model.meta.grid_stats.cells_with_yearly_values) }) }),
    card({ title: i18n.t('ge2_title'), source: src(ctx, 'cards', '2015–2025'), body: coEl, cls: 'qs-col-4', testid: 'ge-2',
      note: i18n.t('ge2_note', { c25: i18n.num(g.cells_for_share['25']), c50: i18n.num(g.cells_for_share['50']), km: s }) }),
    card({ title: i18n.t('ge3_title'), source: src(ctx, 'cards', '2015–2025'), body: stEl, cls: 'qs-col-4', testid: 'ge-3', note: i18n.t('ge3_note') }),
    card({ title: i18n.t('ge4_title'), source: src(ctx, 'cards', '2015–2025'), body: rdEl, cls: 'qs-col-4', testid: 'ge-4', note: i18n.t('ge4_note') })));
  host.mount(mapEl, mapOpt, { aria: i18n.t('ge1_title') });
  host.mount(coEl, coOpt, { aria: i18n.t('ge2_title') });
  host.mount(stEl, stackedShare('settle', SETTLE, 'settle_'), { aria: i18n.t('ge3_title') });
  host.mount(rdEl, stackedShare('road', ROADS, 'road_'), { aria: i18n.t('ge4_title') });
}
