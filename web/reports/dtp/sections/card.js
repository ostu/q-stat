// Region card (drawer): official МВД series and rates, card-based protected profiles, reconciliation, data quality.
import { h } from '../../../components/core.js';
import { drawer } from '../../../components/widgets.js';
import { chartBox, CTYPES, pv, regRow } from './common.js';

let current = null;

export function openCard(ctx, id) {
  const { i18n, model, host, state } = ctx;
  const u = model.unitById[id];
  if (!u) { state.set({ card: '' }, { silent: true }); return; }
  if (current) { current.close(); current = null; }
  const off = model.official.units[id] || {};
  const hasMvd = Object.keys(off).length > 0;
  const q = model.quality;
  const k = model.meta.privacy.k;
  const comp = q.completeness.units[id] || [];
  const fin = comp.filter((s) => s === 'ok' || s === 'empty_confirmed').length;
  const coord = q.coordinates[id];
  const last = off['2025'];
  const parent = u.comparable === '0' && u.comparable_unit ? model.unitById[u.comparable_unit] : null;

  const dl = h('dl', { class: 'qs-dl' },
    h('dt', {}, i18n.t('fd')), h('dd', {}, ctx.fdName(u) || '—'),
    h('dt', {}, i18n.t('codes')), h('dd', {}, `${i18n.t('code_gibdd')} ${u.gibdd_code || '—'} · ${i18n.t('code_okato')} ${u.okato || '—'}`),
    h('dt', {}, i18n.t('geography')), h('dd', {}, u.comparable === '1' ? i18n.t('geo_comparable')
      : parent ? i18n.t('geo_merged', { parent: ctx.name(parent) }) : i18n.t('geo_full_only')),
    h('dt', {}, i18n.t('map_geometry')), h('dd', {}, u.ne_iso ? i18n.t('geom_yes') : i18n.t('geom_no')),
    h('dt', {}, i18n.t('kpi_killed') + ' 2025'), h('dd', {}, last ? `${i18n.num(last.killed)} · ${i18n.num(last.killed_per_100k, 2)} ${i18n.t('per_100k_short')}` : i18n.t('na_mvd')),
    h('dt', {}, i18n.t('card_completeness')), h('dd', { 'data-testid': 'card-completeness' }, i18n.t('card_completeness_val', { done: fin, total: comp.length, pct: i18n.pct(comp.length ? fin / comp.length : 0, 1) })),
    h('dt', {}, i18n.t('card_coords')), h('dd', {}, !coord ? i18n.t('na') : coord.lt_k ? i18n.t('coords_lt_k', { k })
      : i18n.t('coords_val', { ok: i18n.num(coord.ok), bad: i18n.num(coord.bad), pct: i18n.pct(coord.ok + coord.bad ? coord.ok / (coord.ok + coord.bad) : 0, 1) })));

  const chSeries = chartBox('qs-chart'), chRates = chartBox('qs-chart'), chRec = chartBox('qs-chart--sm qs-chart'), chHour = chartBox('qs-chart--sm qs-chart'), chType = chartBox('qs-chart');
  const sub = (t) => h('h3', { class: 'qs-card__title', style: { margin: '14px 0 2px' } }, t);
  const srcl = (t) => h('div', { class: 'qs-card__sub', 'data-testid': 'source-label' }, t);
  const hasProfile = !!regRow(ctx, 'hour', id);
  const body = h('div', { 'data-testid': 'region-card' },
    dl,
    sub(i18n.t('card_series_title')), srcl(i18n.t('src_mvd') + ' · 2014–2025'), hasMvd ? chSeries : h('p', { class: 'qs-card__sub' }, i18n.t('no_mvd_unit')),
    hasMvd ? sub(i18n.t('card_rates_title')) : null, hasMvd ? srcl(i18n.t('src_mvd') + ' · 2014–2025') : null, hasMvd ? chRates : null,
    sub(i18n.t('card_rec_title')), srcl(i18n.t('src_rec')), chRec,
    sub(i18n.t('card_hour_title')), srcl(i18n.t('src_cards_region') + ' · 2015–2025'), hasProfile ? chHour : h('p', { class: 'qs-card__sub' }, i18n.t('no_profile')),
    hasProfile ? sub(i18n.t('card_type_title')) : null, hasProfile ? srcl(i18n.t('src_cards_region') + ' · 2015–2025') : null, hasProfile ? chType : null,
    h('p', { class: 'qs-card__note', html: i18n.t('card_note', { k }) }));
  current = drawer({ title: ctx.name(u), body, i18n, onClose: () => { host.disposeWithin(current?.panel || document.createElement('div')); current = null; state.set({ card: '' }, { silent: true }); } });
  current.panel.setAttribute('data-testid', 'region-card-drawer');

  const ys = model.mvdYears.map(String);
  if (hasMvd) {
    host.mount(chSeries, (tk) => ({
      legend: { top: 0 }, grid: { top: 36, right: 50 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v)) },
      xAxis: { type: 'category', data: ys }, yAxis: [{ type: 'value', name: i18n.t('m_crashes'), axisLabel: { formatter: (v) => i18n.compact(v) } }, { type: 'value', name: i18n.t('m_killed'), splitLine: { show: false }, axisLabel: { formatter: (v) => i18n.compact(v) } }],
      series: [{ name: i18n.t('m_crashes'), type: 'bar', itemStyle: { color: tk.accent, opacity: 0.7 }, data: ys.map((y) => off[y]?.crashes ?? null) },
        { name: i18n.t('m_killed'), type: 'line', yAxisIndex: 1, itemStyle: { color: tk.danger }, data: ys.map((y) => off[y]?.killed ?? null) }],
    }), { aria: i18n.t('card_series_title') });
    const T = model.official.totals;
    host.mount(chRates, (tk) => ({
      legend: { top: 0, type: 'scroll' }, grid: { top: 40, right: 16 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
      xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', scale: true },
      series: [
        { name: i18n.t('m_killed_per_100k'), type: 'line', itemStyle: { color: tk.danger }, data: ys.map((y) => off[y]?.killed_per_100k ?? null) },
        { name: i18n.t('m_killed_per_100k') + ' — ' + i18n.t('russia'), type: 'line', lineStyle: { type: 'dashed' }, itemStyle: { color: tk.muted }, data: ys.map((y) => T[y]?.killed_per_100k ?? null) },
        { name: i18n.t('m_killed_per_10k_vehicles'), type: 'line', itemStyle: { color: '#e69f00' }, data: ys.map((y) => off[y]?.killed_per_10k_vehicles ?? null) },
      ],
    }), { aria: i18n.t('card_rates_title') });
  }
  const R = q.reconciliation[id] || {};
  const cys = model.years.map(String);
  host.mount(chRec, (tk) => ({
    legend: { top: 0 }, grid: { top: 30, right: 16, bottom: 24 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.pct(v, 1)) },
    xAxis: { type: 'category', data: cys }, yAxis: { type: 'value', scale: true, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: ['crashes', 'killed'].map((m, i) => ({ name: i18n.t('m_' + m), type: 'line', itemStyle: { color: [tk.accent, tk.danger][i] },
      data: cys.map((y) => { const c = R[y]?.cards, o = R[y]?.mvd; return c && !c.lt_k && o?.[m] ? c[m] / o[m] : null; }) })),
  }), { aria: i18n.t('card_rec_title') });
  if (hasProfile) {
    const hr = regRow(ctx, 'hour', id);
    const hv = Array.from({ length: 24 }, (_, i) => pv(hr, i));
    const ht = hv.reduce((a, v) => a + (v ?? 0), 0);
    host.mount(chHour, (tk) => ({
      grid: { top: 10, right: 16, bottom: 24 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
      xAxis: { type: 'category', data: hv.map((_, i) => String(i)) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: [{ type: 'bar', itemStyle: { color: tk.accent }, data: hv.map((v) => (v == null || !ht ? null : v / ht)) }],
    }), { aria: i18n.t('card_hour_title') });
    const ct = regRow(ctx, 'ctype', id);
    host.mount(chType, (tk) => ({
      grid: { top: 8, right: 56, left: 8, bottom: 8, containLabel: true }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v)) },
      xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: CTYPES.map((t) => i18n.t('ct_' + t)) },
      series: [{ type: 'bar', itemStyle: { color: tk.accent }, label: { show: true, position: 'right', color: tk.text2, formatter: (p) => (p.value == null ? i18n.t('suppressed_short') : i18n.num(p.value)) },
        data: CTYPES.map((t) => pv(ct, t)) }],
    }), { aria: i18n.t('card_type_title') });
  }
}
