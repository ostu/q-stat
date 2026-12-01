// Interactive map of the Geography section: Leaflet with the OpenStreetMap standard tiles (streets, buildings, house
// numbers), three switchable layers — stations, sectors of the nearest station (Voronoi cells clipped by the city
// districts and a radius of applicability) and districts — a chosen point with its three nearest stations, and an
// address search through Nominatim (on submit only, at most one request a second, results cached).
//
// External services (REPORT_DESIGN_STANDARD §3.7): tiles from tile.openstreetmap.org and search from
// nominatim.openstreetmap.org are requested only after the reader enables the OpenStreetMap map (the choice is kept in
// this browser); the tiles a viewer is looking at are the only ones requested (no prefetching); attribution is on the
// map. Without the base map — or when it cannot be loaded — the vector map (ECharts, map.js) stays available, and the
// switch to (re-)enable the OpenStreetMap map is always shown.
//
// Station values come from the map mode (common.mapValues): «available observations» (descriptive, default) or
// «strictly comparable» data.
import { h } from '../../../components/core.js';
import { ug, pct, binColor, NOT_COMPARABLE } from './common.js';

const TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const OSM_ATTR = '© <a href="https://www.openstreetmap.org/copyright" rel="noopener">OpenStreetMap</a>';
const GEOCODER = 'https://nominatim.openstreetmap.org/search';   // configurable endpoint (Nominatim usage policy)
const CONSENT_KEY = 'qs-osm-map';
export const SECTOR_RADIUS_M = 2000;   // a sector reaches at most this far from its station
const ALMATY = { center: [43.255, 76.92], zoom: 11 };

// state kept across re-renders of the section (filters re-render the page)
let view = null;
let current = null;      // the one live Leaflet map (removed before another is created)
let generation = 0;      // the latest mount wins (a slower earlier mount is dropped)
let point = null;
const layersOn = { stations: true, sectors: true, districts: false };
const searchCache = new Map();
let lastSearch = 0;

// ---------------------------------------------------------------------------------------------- loading and consent
let leafletP = null;
function loadLeaflet() {
  if (window.L) return Promise.resolve(window.L);
  if (!leafletP) {
    leafletP = new Promise((resolve, reject) => {
      const css = document.createElement('link');
      css.rel = 'stylesheet'; css.href = '../../assets/vendor/leaflet/leaflet.css';
      document.head.append(css);
      const s = document.createElement('script');
      s.src = '../../assets/vendor/leaflet/leaflet.js';
      s.onload = () => resolve(window.L);
      s.onerror = () => { leafletP = null; reject(new Error('Leaflet could not be loaded')); };
      document.head.append(s);
    });
  }
  return leafletP;
}
export const osmAllowed = () => { try { return localStorage.getItem(CONSENT_KEY) === '1'; } catch { return false; } };
const allowOsm = (on) => { try { if (on) localStorage.setItem(CONSENT_KEY, '1'); else localStorage.removeItem(CONSENT_KEY); } catch { /* private mode */ } };
function dropMap() {
  generation++;
  if (current) { current.remove(); current = null; }
  window.__qstatMap = null;
}

// ---------------------------------------------------------------------------------------------- geometry
const RAD = Math.PI / 180;
/** great-circle distance in metres between [lat, lon] points */
export function distance(a, b) {
  const dlat = (b[0] - a[0]) * RAD, dlon = (b[1] - a[1]) * RAD;
  const s = Math.sin(dlat / 2) ** 2 + Math.cos(a[0] * RAD) * Math.cos(b[0] * RAD) * Math.sin(dlon / 2) ** 2;
  return 2 * 6371000 * Math.asin(Math.sqrt(s));
}
/** local planar projection in metres (enough for a city) */
function projection(lat0) {
  const kx = 111320 * Math.cos(lat0 * RAD), ky = 110574;
  return { f: ([lat, lon]) => [lon * kx, lat * ky], b: ([x, y]) => [y / ky, x / kx] };
}
/** keep the part of a polygon on the side of the bisector of p-q that is closer to p */
function clipBisector(poly, p, q) {
  const nx = q[0] - p[0], ny = q[1] - p[1];
  const c = (nx * (p[0] + q[0]) + ny * (p[1] + q[1])) / 2;
  const f = (v) => nx * v[0] + ny * v[1] - c;
  const out = [];
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length], fa = f(a), fb = f(b);
    if (fa <= 0) out.push(a);
    if ((fa <= 0) !== (fb <= 0)) { const t = fa / (fa - fb); out.push([a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]); }
  }
  return out;
}
/** Sutherland–Hodgman: any (possibly non-convex) subject ring clipped by a convex counter-clockwise ring */
function clipByConvex(subject, clip) {
  let out = subject;
  for (let i = 0; i < clip.length && out.length; i++) {
    const a = clip[i], b = clip[(i + 1) % clip.length];
    const d = (v) => (b[0] - a[0]) * (v[1] - a[1]) - (b[1] - a[1]) * (v[0] - a[0]);
    const inp = out; out = [];
    for (let j = 0; j < inp.length; j++) {
      const p = inp[j], q = inp[(j + 1) % inp.length], dp = d(p), dq = d(q);
      if (dp >= 0) out.push(p);
      if ((dp >= 0) !== (dq >= 0)) { const t = dp / (dp - dq); out.push([p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1])]); }
    }
  }
  return out;
}
/** Sectors: the Voronoi cell of every station with a value, limited to SECTOR_RADIUS_M and clipped by the districts.
 *  Returns [{key, rings: [[lat, lon]...][]}]. */
export function sectors(points, geo) {
  if (!points.length) return [];
  const P = projection(points.reduce((a, p) => a + p.lat, 0) / points.length);
  const xy = points.map((p) => P.f([p.lat, p.lon]));
  const districtRings = geo.features.flatMap((f) => f.geometry.coordinates.map((poly) => poly[0].map(([lon, lat]) => P.f([lat, lon]))));
  return points.map((p, i) => {
    let cell = Array.from({ length: 40 }, (_, k) => [xy[i][0] + SECTOR_RADIUS_M * Math.cos(2 * Math.PI * k / 40), xy[i][1] + SECTOR_RADIUS_M * Math.sin(2 * Math.PI * k / 40)]);
    for (let j = 0; j < xy.length && cell.length; j++) {
      if (j === i || Math.hypot(xy[j][0] - xy[i][0], xy[j][1] - xy[i][1]) > 2 * SECTOR_RADIUS_M) continue;
      cell = clipBisector(cell, xy[i], xy[j]);
    }
    const rings = cell.length >= 3 ? districtRings.map((r) => clipByConvex(r, cell)).filter((r) => r.length >= 3) : [];
    return { key: p.key, rings: rings.map((r) => r.map(P.b)) };
  }).filter((s) => s.rings.length);
}

// ---------------------------------------------------------------------------------------------- the map
/** stations of the network with data in the selection, with their value in the map mode (v) when they have one */
function stationPoints(ctx, values) {
  const m = ctx.m;
  return ctx.stations(m.net).map((s) => ({ ...s, e: m.ev.stations[s.key], v: values.get(s.key) }))
    .filter((s) => s.v || (s.e && s.e.n_days));
}

/** the facts of a station's value in the current mode (popup and nearest table) */
function valueFacts(ctx, s) {
  const { i18n } = ctx; const v = s.v;
  if (!v) return [`${i18n.t('mean')}: ${i18n.t(ctx.state.get('gmode') === 'strict' ? 'not_comparable_short' : 'geo_too_few')}`];
  const out = [`${i18n.t('mean')}: ${ug(i18n, v.mean)} ${i18n.t('u')}`, `${i18n.t('valid_days')}: ${i18n.num(v.n)}`];
  if (v.mode === 'desc') {
    out.push(`${i18n.t('geo_observed')}: ${i18n.date(v.first)} – ${i18n.date(v.last)}`,
      `${i18n.t(ctx.m.season !== 'all' ? 'geo_seasons' : 'geo_years')}: ${i18n.num(v.seasons)}`,
      `${i18n.t('geo_cov_operating')}: ${pct(i18n, v.cov)}`, `${i18n.t('geo_cov_selection')}: ${pct(i18n, v.covSel)}`);
  } else out.push(`${i18n.t('coverage')}: ${pct(i18n, v.cov)}`);
  return out;
}

function nearestPanel(ctx, panel, values) {
  const { i18n, state } = ctx;
  panel.replaceChildren();
  if (!point) { panel.append(h('p', { class: 'qs-card__sub', 'data-testid': 'point-hint' }, i18n.t('point_hint'))); return; }
  const desc = state.get('gmode') !== 'strict';
  const near = stationPoints(ctx, values).filter((s) => s.v).map((s) => ({ s, d: distance(point, [s.lat, s.lon]) })).sort((a, b) => a.d - b.d).slice(0, 3);
  const km = (d) => (d < 1000 ? `${i18n.num(Math.round(d / 10) * 10)} ${i18n.t('m_short')}` : `${i18n.num(d / 1000, 1)} ${i18n.t('km_short')}`);
  panel.append(
    h('p', { class: 'aq-point-coords', 'data-testid': 'point-coords' }, `${i18n.t('point_coords')}: ${point[0].toFixed(5)}, ${point[1].toFixed(5)}`),
    near.length ? h('div', { class: 'qs-table-wrap' }, h('table', { class: 'qs-table', 'data-testid': 'nearest-table' },
      h('thead', {}, h('tr', {}, [i18n.t('station'), i18n.t('distance'), i18n.t('mean'), i18n.t('valid_days'), i18n.t(desc ? 'geo_cov_operating' : 'coverage'), ''].map((x, j) => h('th', { class: j ? '' : 'l' }, x)))),
      h('tbody', {}, near.map(({ s, d }) => h('tr', { 'data-key': s.key },
        h('td', { class: 'l' }, h('span', { class: 'aq-dot', style: { background: binColor(s.v.mean) } }), s.name),
        h('td', {}, km(d)), h('td', {}, `${ug(i18n, s.v.mean)} ${i18n.t('u')}`), h('td', {}, i18n.num(s.v.n)), h('td', {}, pct(i18n, s.v.cov)),
        h('td', {}, h('button', { type: 'button', class: 'qs-btn aq-btn-sm', onclick: () => state.set({ station: s.key }) }, i18n.t('open_card'))))))))
      : h('p', { class: 'qs-card__sub' }, i18n.t('nearest_none')),
    h('p', { class: 'qs-card__note', 'data-testid': 'point-disclaimer' }, i18n.t(desc ? 'point_disclaimer_desc' : 'point_disclaimer')));
}

function searchBox(ctx, onPick) {
  const { i18n } = ctx;
  const input = h('input', { type: 'search', class: 'qs-input aq-search', placeholder: i18n.t('search_placeholder'), 'aria-label': i18n.t('search_placeholder'), 'data-testid': 'address-input' });
  const list = h('ul', { class: 'aq-search-results', 'data-testid': 'address-results' });
  const status = h('span', { class: 'qs-card__sub' });
  const run = async () => {
    const q = input.value.trim();
    if (q.length < 3) return;
    const key = `${i18n.lang}|${q.toLowerCase()}`;
    let res = searchCache.get(key);
    if (!res) {
      const wait = lastSearch + 1100 - Date.now();      // at most one request a second (Nominatim usage policy)
      if (wait > 0) await new Promise((r) => setTimeout(r, wait));
      lastSearch = Date.now();
      status.textContent = i18n.t('search_wait');
      const params = new URLSearchParams({ q: `${q}, Алматы`, format: 'jsonv2', limit: '5', countrycodes: 'kz', viewbox: '76.70,43.42,77.15,43.03', bounded: '1', 'accept-language': i18n.lang });
      try {
        const r = await fetch(`${GEOCODER}?${params}`);
        res = r.ok ? await r.json() : [];
      } catch { res = null; }
      if (res) searchCache.set(key, res);
    }
    status.textContent = res == null ? i18n.t('search_error') : res.length ? '' : i18n.t('search_none');
    list.replaceChildren(...(res || []).map((x) => h('li', {}, h('button', { type: 'button', class: 'aq-link', onclick: () => { list.replaceChildren(); onPick([Number(x.lat), Number(x.lon)]); } }, x.display_name))));
  };
  const form = h('form', { class: 'aq-search-form', 'data-testid': 'address-form', onsubmit: (e) => { e.preventDefault(); run(); } },
    input, h('button', { type: 'submit', class: 'qs-btn' }, i18n.t('search_btn')), status);
  return h('div', {}, form, list, h('p', { class: 'qs-card__sub aq-search-attr' }, i18n.t('search_attr')));
}

/** The Geography map: the OpenStreetMap map when enabled; otherwise (or when it cannot be loaded) the vector map from
 *  `fallback()` with the switch to enable it. Enabling and disabling work any number of times without a reload. */
export function osmMap(ctx, { fallback, values = new Map() }) {
  const { i18n } = ctx;
  const wrap = h('div', { class: 'aq-osm', 'data-testid': 'osm-wrap' });
  const gate = (why) => {
    dropMap();
    wrap.replaceChildren(
      ...(why ? [h('p', { class: 'qs-note', 'data-testid': 'osm-fallback' }, why)] : []),
      h('div', { class: 'aq-osm-gate', 'data-testid': 'osm-gate' },
        h('p', { html: i18n.t('osm_enable_text') }),
        h('button', { type: 'button', class: 'qs-btn qs-btn--primary', 'data-testid': 'osm-enable', onclick: () => { allowOsm(true); mount(); } }, i18n.t('osm_enable_btn'))),
      fallback());
  };
  if (!osmAllowed()) { gate(); return wrap; }
  queueMicrotask(mount);
  return wrap;

  async function mount() {
    dropMap();
    const my = generation;
    let L;
    try { L = await loadLeaflet(); } catch { gate(i18n.t('osm_fallback')); return; }
    if (my !== generation || !wrap.isConnected) return;        // a newer mount or a re-render took over
    const m = ctx.m;
    const box = h('div', { class: 'aq-leaflet', 'data-testid': 'osm-map' });
    const toggles = h('div', { class: 'qs-controls aq-layer-toggles', 'data-testid': 'layer-toggles' },
      ['stations', 'sectors', 'districts'].map((k) => h('label', { class: 'aq-check' },
        h('input', { type: 'checkbox', checked: layersOn[k] ? 'checked' : null, 'data-testid': `layer-${k}`, onchange: (e) => { layersOn[k] = e.target.checked; sync(); } }),
        ' ', i18n.t('layer_' + k))),
      h('button', { type: 'button', class: 'aq-link', 'data-testid': 'osm-disable', onclick: () => { allowOsm(false); gate(i18n.t('osm_disabled')); } }, i18n.t('osm_disable')));
    const panel = h('div', { class: 'aq-point', 'data-testid': 'point-panel' });
    wrap.replaceChildren(searchBox(ctx, (ll) => { setPoint(ll); map.setView(ll, 18); }), toggles, box,
      h('p', { class: 'qs-card__note', 'data-testid': 'sectors-note', html: i18n.t('sectors_note', { r: i18n.num(SECTOR_RADIUS_M / 1000, 0) }) }), panel);
    const map = L.map(box, { zoomControl: true, minZoom: 10, maxZoom: 19, maxBounds: [[42.9, 76.5], [43.6, 77.4]] });
    current = map;
    map.setView(view ? view.center : ALMATY.center, view ? view.zoom : ALMATY.zoom);
    map.on('moveend', () => { view = { center: map.getCenter(), zoom: map.getZoom() }; });
    let loaded = 0, failed = 0;
    L.tileLayer(TILE_URL, { maxZoom: 19, attribution: OSM_ATTR })
      .on('tileload', () => { loaded++; box.dataset.tiles = String(loaded); })
      .on('tileerror', () => { failed++; if (!loaded && failed >= 6 && current === map) gate(i18n.t('osm_fallback')); })
      .addTo(map);
    map.attributionControl.setPrefix('<a href="https://leafletjs.com" rel="noopener">Leaflet</a>');

    // layers
    const pts = stationPoints(ctx, values);
    const geo = ctx.geo;
    const districtsLayer = L.geoJSON(geo, { interactive: false, style: (f) => {
      const e = m.ev.districts[f.properties.name];
      const v = e && e.comparable ? e.mean : null;
      return { color: '#38414d', weight: 1.4, fillColor: v != null ? binColor(v) : '#000', fillOpacity: v != null ? 0.3 : 0 };
    } });
    const sectorLayer = L.layerGroup(sectors(pts.filter((s) => s.v), geo).map((sec) => {
      const v = values.get(sec.key);
      return L.polygon(sec.rings, { interactive: false, stroke: true, weight: 0.6, color: '#ffffff', opacity: 0.7, fillColor: binColor(v.mean), fillOpacity: 0.35 });
    }));
    const stationLayer = L.layerGroup(pts.map((s) => {
      const has = !!s.v;
      const mk = L.circleMarker([s.lat, s.lon], { radius: 6, weight: 1.5, color: has ? '#1b1f24' : NOT_COMPARABLE, fillColor: has ? binColor(s.v.mean) : '#ffffff', fillOpacity: has ? 0.95 : 0.4 });
      mk.bindPopup(() => h('div', { class: 'aq-popup', 'data-testid': 'station-popup' },
        h('b', {}, s.name), h('br'),
        ...valueFacts(ctx, s).flatMap((x) => [x, h('br')]),
        `${i18n.t('provider')}: ${i18n.t('prov_' + s.provider)}`, h('br'),
        `${i18n.t('station_period')}: ${i18n.date(s.first)} – ${i18n.date(s.last)}`,
        ...(s.v && s.v.mode === 'desc' ? [h('p', { class: 'aq-osm-warn' }, i18n.t('geo_desc_warning'))] : [h('br')]),
        h('button', { type: 'button', class: 'qs-btn aq-btn-sm', onclick: () => ctx.state.set({ station: s.key }) }, i18n.t('open_card'))));
      return mk;
    }));
    const legend = L.control({ position: 'bottomleft' });
    legend.onAdd = () => {
      const bins = [5, 10, 15, 25, 35, 50];
      const el = h('div', { class: 'aq-map-legend', 'data-testid': 'map-legend' }, h('b', {}, i18n.t('legend_title')), h('br'),
        bins.map((b, j) => h('span', { class: 'aq-scale__item' }, h('i', { style: { background: binColor(b - 0.01) } }), j === 0 ? `≤ ${b}` : `${bins[j - 1]}–${b}`)),
        h('span', { class: 'aq-scale__item' }, h('i', { style: { background: binColor(51) } }), '> 50'));
      L.DomEvent.disableClickPropagation(el);
      return el;
    };
    legend.addTo(map);
    let pointMarker = null;
    function setPoint(ll) {
      point = ll;
      if (pointMarker) pointMarker.remove();
      pointMarker = L.circleMarker(ll, { radius: 7, color: '#d62728', weight: 3, fillOpacity: 0 }).addTo(map);
      nearestPanel(ctx, panel, values);
    }
    function sync() {
      for (const [k, layer] of [['districts', districtsLayer], ['sectors', sectorLayer], ['stations', stationLayer]]) {
        if (layersOn[k] && !map.hasLayer(layer)) layer.addTo(map);
        if (!layersOn[k] && map.hasLayer(layer)) layer.remove();
      }
      if (map.hasLayer(stationLayer)) stationLayer.eachLayer((l) => l.bringToFront());
    }
    sync();
    map.on('click', (e) => setPoint([e.latlng.lat, e.latlng.lng]));
    if (point) setPoint(point); else nearestPanel(ctx, panel, values);
    window.__qstatMap = map;   // for tests
  }
}
