// Section 5 — Infrastructure as of 2019 (scheme 2019): 127 objects of table 6.3 (119 ТКО dumps, 1 ash dump,
// 7 tailings; area in ha) and the licensees selected by the 2019 team from table 7.3. Coordinates come from the 2019
// team (unofficial). Ambiguous cases are listed, not removed. No statement about capacity sufficiency.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, table, metaLine, schemeSrc, moName, C, kpi } from './common.js';

const KINDS = ['all', 'свалка ТКО', 'золоотвал', 'хвостохранилище'];
const KIND_COLOR = { 'свалка ТКО': '#1f5fbf', 'золоотвал': '#8c564b', 'хвостохранилище': '#d55e00' };

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const D = model.hist.dumps, L = model.hist.licensees;
  const kind = KINDS.includes(state.get('ikind')) ? state.get('ikind') : 'all';
  const rows = D.rows.filter((r) => kind === 'all' || r.kind === kind);
  const m = metaLine(i18n, { period: i18n.t('p_2019'), source: schemeSrc(i18n, '6.3', '185–191'), unit: i18n.t('u_ha'), category: i18n.t('cat_objects') });
  const kname = (k) => i18n.t('kind_' + ({ 'свалка ТКО': 'dump', 'золоотвал': 'ash', 'хвостохранилище': 'tailings' }[k] || 'all'));

  const mapEl = chartBox('qs-chart--xl');
  const maxA = Math.max(...D.rows.map((r) => r.area_ha));
  host.mount(mapEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => (p.data?.r ? `<b>${p.data.r.place || ''}</b> (${moName(p.data.r.mo)})<br>${kname(p.data.r.kind)} · ${i18n.num(p.data.r.area_ha, 2)} ${i18n.t('u_ha')}<br>${i18n.t('coord_team')}` : p.data?.l ? `<b>${p.data.l.name}</b><br>${p.data.l.services.join(', ')}<br>${i18n.t('coord_team')}` : '') },
    legend: { top: 0, data: [i18n.t('kind_dump'), i18n.t('kind_ash'), i18n.t('kind_tailings'), i18n.t('licensees')] },
    geo: { map: 'ws-primorye', roam: true, top: 30, bottom: 8, left: 8, right: 8, silent: true, itemStyle: { areaColor: tk.nodata || '#eef0f3', borderColor: tk.axis } },
    series: [
      ...['свалка ТКО', 'золоотвал', 'хвостохранилище'].map((k) => ({ name: kname(k), type: 'scatter', coordinateSystem: 'geo', itemStyle: { color: KIND_COLOR[k], opacity: 0.8, borderColor: '#fff', borderWidth: 0.5 },
        data: rows.filter((r) => r.kind === k && r.lat != null).map((r) => ({ value: [r.lon, r.lat], symbolSize: Math.round(5 + 22 * Math.sqrt(r.area_ha / maxA)), r })) })),
      { name: i18n.t('licensees'), type: 'scatter', coordinateSystem: 'geo', symbol: 'diamond', symbolSize: 7, itemStyle: { color: C.accent },
        data: L.rows.filter((l) => l.lat != null).map((l) => ({ value: [l.lon, l.lat], l })) },
    ],
  }), { aria: i18n.t('inf_map_title') });

  const areas = D.rows.map((r) => r.area_ha);
  const bins = [[0, 1], [1, 2], [2, 5], [5, 10], [10, 20], [20, 70]];
  const hEl = chartBox();
  host.mount(hEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } }, grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: bins.map(([a, b]) => `${a}–${b}`), name: i18n.t('u_ha'), nameLocation: 'middle', nameGap: 26 }, yAxis: { type: 'value', name: i18n.t('u_objects'), minInterval: 1 },
    series: [{ type: 'bar', itemStyle: { color: C.hist }, data: bins.map(([a, b]) => areas.filter((x) => x >= a && x < b).length) }],
  }), { aria: i18n.t('inf_hist_title') });

  const byMo = {};
  for (const r of D.rows) { const k = moName(r.mo); byMo[k] = byMo[k] || { n: 0, a: 0 }; byMo[k].n += 1; byMo[k].a += r.area_ha; }
  const moRows = Object.entries(byMo).sort((x, y) => y[1].a - x[1].a).map(([k, v]) => [{ t: k, l: true }, i18n.num(v.n), i18n.num(v.a, 2)]);
  const amb = D.rows.filter((r) => r.flags.length).map((r) => [String(r.n), { t: moName(r.mo), l: true }, r.place || '—', kname(r.kind), i18n.num(r.area_ha, 2),
    r.area_team == null ? '—' : i18n.num(r.area_team, 2), { t: r.flags.map((f) => i18n.t('flag_' + f)).join('; '), l: true }]);

  const sEl = chartBox();
  const svc = Object.entries(L.by_service);
  host.mount(sEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } }, grid: { left: 8, right: 24, top: 8, bottom: 8, containLabel: true },
    xAxis: { type: 'value', minInterval: 1, name: i18n.t('u_orgs') }, yAxis: { type: 'category', inverse: true, data: svc.map(([k]) => i18n.t('svc_' + k)) },
    series: [{ type: 'bar', itemStyle: { color: C.accent }, data: svc.map(([, v]) => v), label: { show: true, position: 'right' } }],
  }), { aria: i18n.t('inf_svc_title') });
  const locRows = Object.entries(L.by_locality).map(([k, v]) => [{ t: k, l: true }, i18n.num(v)]);
  const S = D.summary;

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'inf-intro', html: i18n.t('inf_intro') }),
    kpi(i18n.t('k_objects'), i18n.num(S.n), i18n.t('k_objects_meta', { d: S.by_kind['свалка ТКО'] || 0, a: S.by_kind['золоотвал'] || 0, t: S.by_kind['хвостохранилище'] || 0 }), 'kpi-inf-n'),
    kpi(i18n.t('k_area'), `${i18n.num(S.area_total, 1)} ${i18n.t('u_ha')}`, i18n.t('k_area_meta', { d: i18n.num(S.dumps_tko_area, 1) }), 'kpi-inf-area'),
    kpi(i18n.t('k_area_median'), `${i18n.num(S.area_median, 2)} ${i18n.t('u_ha')}`, i18n.t('k_area_top10', { s: i18n.pct(S.area_top10_share, 0) }), 'kpi-inf-median'),
    kpi(i18n.t('k_ambiguous'), i18n.num(S.ambiguous), i18n.t('k_ambiguous_meta'), 'kpi-inf-amb'),
    h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
      select(KINDS.map((k) => [k, kname(k)]), kind, (v) => state.set({ ikind: v }), i18n.t('f_kind'), { 'data-testid': 'f-kind' })),
    card({ title: i18n.t('inf_map_title'), meta: m, cls: 'qs-col-7', testid: 'inf-map', body: mapEl, note: i18n.t('inf_map_note') }),
    card({ title: i18n.t('inf_hist_title'), meta: m, cls: 'qs-col-5', testid: 'inf-hist', body: hEl, note: i18n.t('inf_hist_note') }),
    card({ title: i18n.t('inf_mo_title'), meta: m, cls: 'qs-col-5', testid: 'inf-mo', body: h('div', { class: 'ws-scroll' }, table([{ t: i18n.t('col_mo'), l: true }, i18n.t('u_objects'), i18n.t('u_ha')], moRows, 'dumps-by-mo')) }),
    card({ title: i18n.t('inf_amb_title'), meta: m, cls: 'qs-col-7', testid: 'inf-amb', body: h('div', { class: 'ws-scroll' },
      table(['№', { t: i18n.t('col_mo'), l: true }, i18n.t('col_place'), i18n.t('col_kind'), i18n.t('col_area_pdf'), i18n.t('col_area_team'), { t: i18n.t('col_flags'), l: true }], amb, 'ambiguous-table')),
      note: i18n.t('inf_amb_note') }),
    card({ title: i18n.t('inf_svc_title'), meta: metaLine(i18n, { period: i18n.t('p_2019'), source: schemeSrc(i18n, '7.3', '214–220'), unit: i18n.t('u_orgs'), category: i18n.t('cat_lic') }),
      cls: 'qs-col-6', testid: 'inf-svc', body: sEl, note: i18n.t('inf_svc_note', { n: L.rows.length, total: L.table_7_3_rows, m: L.rows.filter((r) => r.in_table_7_3).length }) }),
    card({ title: i18n.t('inf_loc_title'), cls: 'qs-col-6', testid: 'inf-loc', body: h('div', { class: 'ws-scroll' }, table([{ t: i18n.t('col_locality'), l: true }, i18n.t('u_orgs')], locRows, 'lic-locality')),
      note: i18n.t('inf_capacity') })));
}
