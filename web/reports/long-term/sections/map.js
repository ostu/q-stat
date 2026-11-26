// Section 2 — Map and objects: all 31 buildings on a local OpenStreetMap-derived basemap (no tiles), filters, table.
import { h, downloadCsv } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, STATUSES, STATUS_COLOR, statusBadge, filterObjects, YEAR_BUCKETS, DEV_TYPES, table } from './common.js';

let registered = false;
function registerBasemap(bm) {
  if (registered) return;
  const [s, w, n, e] = bm.bbox;
  // an invisible bounding polygon gives the geo component its extent; coastline and roads are drawn as lines
  echarts.registerMap('ltc-bbox', { type: 'FeatureCollection', features: [{ type: 'Feature', properties: { name: 'bbox' },
    geometry: { type: 'Polygon', coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] } }] });
  registered = true;
}

export function filters(ctx) {
  const { i18n, state, model } = ctx;
  const groups = [...new Set(model.objects.map((o) => o.group).filter(Boolean))];
  return h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select([['all', i18n.t('all')], ...STATUSES.filter((s) => model.meta.status_counts[s]).map((s) => [s, i18n.t('st_' + s)])], state.get('status'),
      (v) => state.set({ status: v }), i18n.t('status'), { 'data-testid': 'f-status' }),
    select([['all', i18n.t('all')], ...DEV_TYPES.map((d) => [d, i18n.t('dev_' + d)])], state.get('dev'), (v) => state.set({ dev: v }), i18n.t('developer_type'), { 'data-testid': 'f-dev' }),
    select([['all', i18n.t('all')], ...YEAR_BUCKETS.map((y) => [y, y])], state.get('year'), (v) => state.set({ year: v }), i18n.t('orig_deadline_year'), { 'data-testid': 'f-year' }),
    select([['all', i18n.t('all')], ['single', i18n.t('single_buildings')], ...groups.map((g) => [g, model.objects.find((o) => o.group === g)[i18n.lang === 'ru' ? 'complex' : 'complex_en']])],
      state.get('group'), (v) => state.set({ group: v }), i18n.t('complex'), { 'data-testid': 'f-group' }));
}

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const bm = model.basemap;
  registerBasemap(bm);
  const list = filterObjects(ctx);
  const N = model.meta.cohort_n;
  const mapEl = chartBox('qs-chart--xl');
  const midLat = (bm.bbox[0] + bm.bbox[2]) / 2;
  // initial view fits all cohort buildings (not only the filtered ones), with a margin
  const all = model.objects;
  const pad = 0.02;
  const lonMin = Math.min(...all.map((o) => o.lon)) - pad, lonMax = Math.max(...all.map((o) => o.lon)) + pad;
  const latMin = Math.min(...all.map((o) => o.lat)) - pad, latMax = Math.max(...all.map((o) => o.lat)) + pad;
  const mi = host.mount(mapEl, (tk) => {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    return {
      tooltip: { trigger: 'item', formatter: (p) => (p.seriesId === 'houses' ? `<b>${p.data.label}</b><br>${p.data.address}<br>${i18n.t('st_' + p.data.status)}` : '') },
      geo: { map: 'ltc-bbox', roam: true, aspectScale: Math.cos(midLat * Math.PI / 180), boundingCoords: [[lonMin, latMax], [lonMax, latMin]], scaleLimit: { min: 0.5, max: 40 },
        left: 4, right: 4, top: 4, bottom: 28, silent: true, itemStyle: { areaColor: 'transparent', borderColor: 'transparent' }, emphasis: { disabled: true } },
      series: [
        { type: 'lines', id: 'coast', coordinateSystem: 'geo', polyline: true, silent: true, animation: false, z: 1,
          lineStyle: { color: dark ? '#4f7fa8' : '#6a9cc9', width: 1.1, opacity: 0.9 }, data: bm.coast.map((c) => ({ coords: c })) },
        { type: 'lines', id: 'roads', coordinateSystem: 'geo', polyline: true, silent: true, animation: false, z: 2, progressive: 2000,
          data: bm.roads.map((r) => ({ coords: r.p, lineStyle: { width: r.c === 1 ? 1.6 : r.c === 2 ? 1.1 : 0.6, color: dark ? (r.c === 1 ? '#8a8f98' : '#5b606a') : (r.c === 1 ? '#a3a7ad' : '#c9ccd1') } })) },
        { type: 'scatter', id: 'places', coordinateSystem: 'geo', silent: true, z: 3, symbolSize: 0, animation: false,
          label: { show: true, formatter: (p) => p.data.name, color: tk.muted, fontSize: 10 },
          data: bm.places.filter((p) => /район$/.test(p.name) || ['Русский', 'Трудовое'].includes(p.name)).map((p) => ({ name: i18n.lang === 'ru' ? p.name : (p.name_en || p.name), value: [p.lon, p.lat] })) },
        { type: 'scatter', id: 'houses', coordinateSystem: 'geo', z: 5, symbolSize: 11, animation: false,
          itemStyle: { borderColor: dark ? '#111' : '#fff', borderWidth: 1.2 },
          data: list.map((o) => ({ value: [o.lon, o.lat], id: o.id, label: ctx.name(o), address: o.address, status: o.status, itemStyle: { color: STATUS_COLOR[o.status] } })) },
      ],
      graphic: [{ type: 'text', right: 8, bottom: 4, style: { text: bm.attribution, fill: tk.muted, fontSize: 10 } }],
    };
  }, { aria: i18n.t('map_title') });
  mi.chart.on('click', (p) => { if (p.seriesId === 'houses' && p.data?.id) ctx.openCard(p.data.id); });

  const legend = h('div', { class: 'ltc-legend', 'data-testid': 'map-legend' }, STATUSES.filter((s) => model.meta.status_counts[s])
    .map((s) => h('span', { class: 'ltc-legend__item' }, h('i', { style: { background: STATUS_COLOR[s] } }), i18n.t('st_' + s), ` (${model.meta.status_counts[s]})`)));
  const rows = list.map((o) => ({ id: o.id, onclick: () => ctx.openCard(o.id), cells: [
    { t: o.id, l: true }, { t: ctx.name(o), l: true }, { t: o.address, l: true }, { t: o.developer, l: true },
    i18n.date(o.deadline_orig), o.deadline_new_2019 ? i18n.date(o.deadline_new_2019) : i18n.t('na'), { node: statusBadge(i18n, o.status) }] }));
  const csv = h('button', { type: 'button', class: 'qs-btn', 'data-testid': 'csv-download', onclick: () => downloadCsv('qstat-long-term-objects.csv',
    ['id', 'complex', 'house', 'address', 'developer', 'deadline_orig', 'deadline_new_2019', 'status', 'commissioned_from', 'commissioned_to', 'not_done_as_of', 'evidence'],
    list.map((o) => [o.id, o.complex, o.house, o.address, o.developer, o.deadline_orig, o.deadline_new_2019, o.status, o.commissioned?.from, o.commissioned?.to, o.not_done_as_of, o.basis.join(' ')])) }, i18n.t('download_csv'));
  main.append(h('div', { class: 'qs-grid' }, filters(ctx),
    card({ title: i18n.t('map_title'), sub: i18n.t('shown_n', { n: list.length, of: N }), source: i18n.t('src_map'), body: h('div', {}, legend, mapEl), testid: 'map-1',
      note: i18n.t('map_note') }),
    card({ title: i18n.t('objects_title'), sub: i18n.t('shown_n', { n: list.length, of: N }), source: i18n.t('src_journal', { date: i18n.date(model.meta.snapshot) }), testid: 'map-2',
      body: list.length ? h('div', {}, h('div', { class: 'qs-controls' }, csv), table([i18n.t('col_id'), i18n.t('col_object'), i18n.t('col_address'), i18n.t('col_developer'),
        i18n.t('col_orig'), i18n.t('col_new2019'), i18n.t('status')], rows, 'objects-table'))
        : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')) })));
}
