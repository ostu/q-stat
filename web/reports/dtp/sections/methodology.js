// Section 6 — Data and methodology: sources, definitions, geography, historical vs new data, completeness,
// cards ↔ МВД reconciliation, the 13 errors of the original report, privacy rules, limitations.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, src } from './common.js';

export const STATUSES = ['ok', 'empty_confirmed', 'incomplete', 'unconfirmed', 'invalid', 'access_denied', 'not_requested'];
const STATUS_COLOR = { ok: '#009e73', empty_confirmed: '#9ecae1', incomplete: '#e69f00', unconfirmed: '#d55e00', invalid: '#cc79a7', access_denied: '#7a0000', not_requested: '#bdbdbd' };
const ERRORS = ['D1', 'D2', 'D3', 'D4', 'D5', 'D6', 'D7', 'D8', 'D9', 'D10', 'D11', 'D12', 'D13'];

export function table(headers, rows, testid) {
  return h('div', { class: 'qs-table-wrap', 'data-testid': testid || null },
    h('table', { class: 'qs-table' },
      h('thead', {}, h('tr', {}, headers.map((x, i) => h('th', { class: i === 0 || x.l ? 'l' : '', scope: 'col', style: { cursor: 'default' } }, x.t ?? x)))),
      h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: 'default' } }, r.map((c, i) => h('td', { class: i === 0 || (c && c.l) ? 'l' : '', html: c && c.html != null ? c.html : null }, c && c.html != null ? null : (c && c.t != null ? c.t : c))))))));
}

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const q = model.quality, meta = model.meta;
  const grid = h('div', { class: 'qs-grid' });
  main.append(grid);

  // 1. sources
  const srcRows = meta.sources.map((s) => [
    { html: s.url ? `<a href="${s.url}" rel="noopener noreferrer" target="_blank">${s.title}</a>` : s.title },
    s.version || '—', { t: s.license || '—', l: true }, s.sha256 ? s.sha256.slice(0, 12) + '…' : '—', s.retrieved || '—']);
  grid.append(card({ title: i18n.t('me_sources_title'), body: table([i18n.t('col_source'), i18n.t('col_version'), { t: i18n.t('col_license'), l: true }, 'SHA-256', i18n.t('col_retrieved')], srcRows, 'sources-table'),
    note: i18n.t('me_sources_note'), testid: 'me-1' }));

  // 2. definitions + 3. geography
  grid.append(
    card({ title: i18n.t('me_def_title'), body: h('div', { class: 'qs-prose', html: i18n.t('me_def_html') }), cls: 'qs-col-6', testid: 'me-2' }),
    card({ title: i18n.t('me_geo_title'), body: h('div', { class: 'qs-prose', html: i18n.t('me_geo_html', { n: meta.comparable_units.length, unmapped: meta.unmapped_units.map((id) => ctx.name(model.unitById[id])).join('; ') }) }), cls: 'qs-col-6', testid: 'me-3' }));

  // 4. historical data (2016–2018 export used by the original report)
  const hist = q.historical?.reconciliation;
  const histRows = hist ? Object.entries(hist).map(([y, r]) => [y, i18n.num(r.official.crashes), i18n.num(r.local_unique.cards), i18n.pct(r.coverage_cards, 0),
    i18n.num(r.official.killed), i18n.num(r.local_unique.fatalities_amount), i18n.num(r.official.injured), i18n.num(r.local_unique.victims_amount)]) : [];
  grid.append(card({ title: i18n.t('me_hist_title'), source: i18n.t('src_hist'),
    body: hist ? table([i18n.t('year'), i18n.t('h_off_crashes'), i18n.t('h_cards'), i18n.t('h_coverage'), i18n.t('h_off_killed'), i18n.t('h_fat_field'), i18n.t('h_off_injured'), i18n.t('h_vic_field')], histRows, 'hist-table')
      : h('p', { class: 'qs-card__sub' }, i18n.t('na')),
    note: i18n.t('me_hist_note'), testid: 'me-4' }));

  // 5. new download completeness: unit × month status matrix
  const months = q.completeness.months;
  const units = model.units.filter((u) => q.completeness.units[u.unit_id]).sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale));
  const sc = meta.status_count || {};
  const totalCells = Object.values(sc).reduce((a, b) => a + b, 0);
  const finalCells = (sc.ok || 0) + (sc.empty_confirmed || 0);
  const cmEl = h('div', { class: 'qs-chart', style: { height: `${Math.max(560, units.length * 12 + 100)}px` } });
  host.mount(cmEl, (tk) => {
    const data = [];
    units.forEach((u, yi) => q.completeness.units[u.unit_id].forEach((s, xi) => data.push([xi, yi, STATUSES.indexOf(s)])));
    return {
      tooltip: { formatter: (p) => `${ctx.name(units[p.value[1]])} · ${months[p.value[0]]}<br><b>${i18n.t('st_' + STATUSES[p.value[2]])}</b>` },
      grid: { top: 8, left: 8, right: 8, bottom: 70, containLabel: true },
      xAxis: { type: 'category', data: months, axisLabel: { interval: 11, formatter: (v) => v.slice(0, 4) }, splitArea: { show: false } },
      yAxis: { type: 'category', data: units.map((u) => ctx.name(u)), inverse: true, axisLabel: { fontSize: 9, interval: 0, width: 170, overflow: 'truncate' } },
      visualMap: { type: 'piecewise', dimension: 2, orient: 'horizontal', left: 'center', bottom: 0, textStyle: { color: tk.text2, fontSize: 11 },
        pieces: STATUSES.map((s, i) => ({ value: i, label: i18n.t('st_' + s), color: STATUS_COLOR[s] })) },
      series: [{ type: 'heatmap', data, progressive: 0, animation: false }],
    };
  }, { aria: i18n.t('me_comp_title') });
  const scList = h('p', { class: 'qs-card__sub', 'data-testid': 'status-counts' },
    STATUSES.filter((s) => sc[s]).map((s) => `${i18n.t('st_' + s)}: ${i18n.num(sc[s])}`).join(' · '));
  grid.append(card({ title: i18n.t('me_comp_title'), source: src(ctx, 'cards', '2015-01 – 2025-12'),
    sub: i18n.t('me_comp_sub', { done: i18n.num(finalCells), total: i18n.num(totalCells), pct: i18n.pct(totalCells ? finalCells / totalCells : 0, 1) }),
    body: h('div', {}, scList, cmEl), note: i18n.t('me_comp_note'), testid: 'me-5' }));

  // 6. reconciliation cards ↔ МВД
  const NR = q.national_reconciliation;
  const ys = model.years.map(String);
  const ratio = (a, b) => (a != null && b ? a / b : null);
  const reEl = chartBox();
  host.mount(reEl, (tk) => ({
    legend: { top: 0 }, grid: { top: 40, right: 16 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.pct(v, 1)) },
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'value', scale: true, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: ['crashes', 'killed', 'injured'].map((k, i) => ({ name: i18n.t('m_' + k), type: 'line', itemStyle: { color: [tk.accent, tk.danger, '#e69f00'][i] },
      data: ys.map((y) => ratio(NR[y]?.cards_comparable?.[k], NR[y]?.mvd_total?.[k])) })),
  }), { aria: i18n.t('me_rec_title') });
  const recYear = state.get('ryear') || '2025';
  const recRows = model.units.filter((u) => q.reconciliation[u.unit_id]).map((u) => {
    const r = q.reconciliation[u.unit_id][recYear] || {};
    const c = r.cards, m = r.mvd;
    const cell = (k) => (c?.lt_k ? i18n.t('lt_k', { k: meta.privacy.k }) : c ? i18n.num(c[k]) : '—');
    const rt = (k) => (c && !c.lt_k && m?.[k] ? i18n.pct(c[k] / m[k], 1) : '—');
    return [ctx.name(u), cell('crashes'), m ? i18n.num(m.crashes) : '—', rt('crashes'), cell('killed'), m ? i18n.num(m.killed) : '—', rt('killed')];
  }).sort((a, b) => a[0].localeCompare(b[0], i18n.locale));
  const natRows = ys.map((y) => { const r = NR[y] || {}; const c = r.cards_comparable || {}, f = r.cards_full || {}, m = r.mvd_total || {};
    return [y, i18n.num(c.crashes), i18n.num(f.crashes), i18n.num(m.crashes), c.crashes ? i18n.pct(c.crashes / m.crashes, 1) : '—', i18n.num(c.killed), i18n.num(m.killed), c.killed ? i18n.pct(c.killed / m.killed, 1) : '—']; });
  grid.append(
    card({ title: i18n.t('me_rec_title'), source: i18n.t('src_rec'), body: reEl, cls: 'qs-col-6', note: i18n.t('me_rec_note'), testid: 'me-6' }),
    card({ title: i18n.t('me_rec_nat_title'), source: i18n.t('src_rec'), cls: 'qs-col-6', testid: 'me-7',
      body: table([i18n.t('year'), i18n.t('r_cards_comp'), i18n.t('r_cards_full'), i18n.t('r_mvd'), i18n.t('r_ratio'), i18n.t('r_cards_k'), i18n.t('r_mvd_k'), i18n.t('r_ratio')], natRows, 'rec-national') }),
    card({ title: i18n.t('me_rec_reg_title'), source: i18n.t('src_rec') + ' · ' + recYear, testid: 'me-8',
      tools: select(model.years.map((y) => [String(y), String(y)]), recYear, (v) => state.set({ ryear: v }), i18n.t('year'), { 'data-testid': 'rec-year' }),
      body: table([i18n.t('col_unit'), i18n.t('r_cards'), i18n.t('r_mvd'), i18n.t('r_ratio'), i18n.t('r_cards_k'), i18n.t('r_mvd_k'), i18n.t('r_ratio')], recRows, 'rec-regional'),
      note: i18n.t('me_rec_reg_note') }));

  // 7. 13 errors of the original report
  grid.append(card({ title: i18n.t('me_err_title'), testid: 'me-9', note: i18n.t('me_err_note'),
    body: table([i18n.t('col_id'), { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
      ERRORS.map((e) => [e, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table') }));

  // 8. card checks, privacy, limitations
  const cc = meta.card_checks || {};
  const pctOf = (n) => (cc.cards ? i18n.pct(n / cc.cards, 2) : i18n.t('na'));
  const checks = table([{ t: i18n.t('col_check'), l: true }, i18n.t('col_result')], [
    [{ t: i18n.t('chk_cards'), l: true }, i18n.num(cc.cards)],
    [{ t: i18n.t('chk_dups'), l: true }, i18n.num(meta.duplicates_removed)],
    [{ t: i18n.t('chk_killed'), l: true }, `${i18n.num(cc.killed_matches_participants)} (${pctOf(cc.killed_matches_participants)})`],
    [{ t: i18n.t('chk_injured'), l: true }, `${i18n.num(cc.injured_matches_participants)} (${pctOf(cc.injured_matches_participants)})`],
    [{ t: i18n.t('chk_kuch'), l: true }, `${i18n.num(cc.participants_match_k_uch)} (${pctOf(cc.participants_match_k_uch)})`],
    [{ t: i18n.t('chk_novictims'), l: true }, i18n.num(cc.no_victims)],
    [{ t: i18n.t('chk_month'), l: true }, i18n.num(cc.month_mismatch)],
  ], 'checks-table');
  const supTot = Object.values(meta.suppression || {}).reduce((a, s) => [a[0] + s.primary, a[1] + s.secondary], [0, 0]);
  const gs = meta.grid_stats || {};
  grid.append(
    card({ title: i18n.t('me_checks_title'), source: src(ctx, 'cards', '2015–2025'), body: checks, cls: 'qs-col-6', note: i18n.t('me_checks_note') + ' ' + i18n.t('chk_injured_note'), testid: 'me-10' }),
    card({ title: i18n.t('me_priv_title'), cls: 'qs-col-6', testid: 'me-11',
      body: h('div', { class: 'qs-prose', html: i18n.t('me_priv_html', { k: meta.privacy.k, km: meta.privacy.grid_km, p: i18n.num(supTot[0]), s: i18n.num(supTot[1]),
        cells: i18n.num(gs.cells_total), shown: i18n.num(gs.cells_shown_period), fatal: i18n.num(gs.cells_shown_fatal), yearly: i18n.num(gs.cells_with_yearly_values),
        share: i18n.pct(gs.crashes_in_shown_cells_share, 1) }) }) }),
    card({ title: i18n.t('me_anom_title'), source: i18n.t('src_mvd'), testid: 'me-14',
      note: i18n.t('me_anom_note', { lo: (q.veh_per_1000_bounds || [])[0], hi: (q.veh_per_1000_bounds || [])[1] }),
      body: table([{ t: i18n.t('col_unit'), l: true }, i18n.t('year'), i18n.t('m_killed_per_10k_vehicles'), i18n.t('m_veh_per_1000')],
        (q.mvd_anomalies || []).map((a) => [{ t: ctx.name(model.unitById[a.unit]), l: true }, a.year, i18n.num(a.value, 2), i18n.num(a.implied_veh_per_1000, 1)]), 'anomalies-table') }),
    card({ title: i18n.t('me_lim_title'), testid: 'me-12', body: h('div', { class: 'qs-prose', html: i18n.t('me_lim_html') }) }),
    card({ title: i18n.t('me_hist_vs_new_title'), testid: 'me-13', body: h('div', { class: 'qs-prose', html: i18n.t('me_hist_vs_new_html') }) }));
}
