// Section 7 — Data quality and methodology: sources and licences, stations and their periods, coverage heatmap,
// excluded observations with reasons, low-cost vs reference collocation, comparison with the AAI 2025 publication,
// method, limitations and the data date. A full analytical section, not a footnote.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, ug, pct, table, metaLine, monthName } from './common.js';

const REASONS_ORDER = ['rows_read', 'missing', 'source_invalid', 'duplicate_hour', 'dup_aai_hour', 'negative', 'above_cap', 'stuck', 'dead_channel',
  'outside_city_hours', 'outside_city_stations', 'valid_hours', 'openaq_fill_hours', 'openaq_hour_too_few_readings', 'no_coordinates', 'unit_mismatch', 'station_without_valid_day'];

function coverageHeat(ctx, net) {
  const { i18n, host, meta } = ctx;
  const sts = ctx.stations(net).sort((a, b) => (a.provider + a.first).localeCompare(b.provider + b.first));
  const n = meta.networks[net];
  const months = []; for (let y = Number(n.first.slice(0, 4)), mo = Number(n.first.slice(5, 7)); y * 100 + mo <= Number(n.last.slice(0, 4)) * 100 + Number(n.last.slice(5, 7)); mo = mo === 12 ? 1 : mo + 1, y = mo === 1 ? y + 1 : y) months.push(`${y}-${String(mo).padStart(2, '0')}`);
  const dim = (ym) => new Date(Date.UTC(Number(ym.slice(0, 4)), Number(ym.slice(5, 7)), 0)).getUTCDate();
  const data = [];
  sts.forEach((s, r) => months.forEach((ym, c) => { const v = s.months[ym]; if (v) data.push([c, r, +(v[0] / dim(ym)).toFixed(2)]); }));
  const el = chartBox(); el.style.height = Math.max(260, Math.min(1400, sts.length * 7 + 90)) + 'px'; el.setAttribute('data-testid', 'coverage-heatmap');
  host.mount(el, (tk) => ({
    tooltip: { formatter: (p) => `${sts[p.value[1]].name} (${i18n.t('prov_' + sts[p.value[1]].provider)})<br>${months[p.value[0]]}: ${i18n.pct(p.value[2], 0)} ${i18n.t('valid_days_short')}` },
    grid: { left: 8, right: 16, top: 8, bottom: 64, containLabel: true },
    xAxis: { type: 'category', data: months, axisLabel: { interval: 11 } },
    yAxis: { type: 'category', data: sts.map((s) => s.name), axisLabel: { show: sts.length < 40, fontSize: 9 }, inverse: true },
    visualMap: { min: 0, max: 1, orient: 'horizontal', left: 'center', bottom: 0, itemHeight: 160, inRange: { color: ['#f7f4b9', '#41b6c4', '#253494'] }, textStyle: { color: tk.text2 }, text: ['100 %', '0 %'] },
    series: [{ type: 'heatmap', data, progressive: 4000 }],
  }), { aria: i18n.t('coverage_aria') });
  return el;
}

export async function render(main, ctx) {
  const { i18n, meta, state } = ctx; const m = ctx.m;
  const q = meta.quality;
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('q_intro', { version: meta.data_version }) }));
  // sources
  grid.append(card({ title: i18n.t('q_sources_title'), testid: 'q-sources', body: h('div', { class: 'qs-prose aq-prose', html: i18n.t('q_sources_html', {
    airdata: meta.sources.airdata.commit.slice(0, 7), aai: meta.sources.aai ? meta.sources.aai.commit.slice(0, 7) : '—', osm: meta.sources.osm?.slice(0, 10) || '—', openaq: meta.sources.openaq || '—' }) }) }));
  // networks table
  const netRows = ['lowcost', 'reference'].map((n) => {
    const st = ctx.stations(n); const nw = meta.networks[n];
    return [{ t: i18n.t('net_' + n), l: true }, { t: nw.providers.map((p) => i18n.t('prov_' + p)).join(', '), l: true }, i18n.num(st.length),
      `${i18n.date(nw.first)} – ${i18n.date(nw.last)}`, periodLabel(ctx, nw.default), i18n.num(q.days[n]?.valid || 0), i18n.num(q.days[n]?.incomplete || 0)];
  });
  grid.append(card({ title: i18n.t('q_networks_title'), testid: 'q-networks', body: table([i18n.t('network'), { t: i18n.t('providers'), l: true }, i18n.t('stations'), i18n.t('period'), i18n.t('default_year'),
    i18n.t('valid_station_days'), i18n.t('incomplete_station_days')], netRows, 'networks-table'), note: i18n.t('q_networks_note') }));
  // exclusions
  const log = q.log.slice().sort((a, b) => (a.network + String(REASONS_ORDER.indexOf(a.reason)).padStart(3, '0')).localeCompare(b.network + String(REASONS_ORDER.indexOf(b.reason)).padStart(3, '0')));
  grid.append(card({ title: i18n.t('q_excl_title'), cls: 'qs-col-6', testid: 'q-exclusions', body: table([i18n.t('stage'), { t: i18n.t('reason'), l: true }, i18n.t('count')],
    log.map((r) => [{ t: i18n.t('stage_' + r.network), l: true }, { t: i18n.t('reason_' + r.reason), l: true }, i18n.num(r.n)]), 'exclusions-table'), note: i18n.t('q_excl_note') }));
  // method checks
  const oc = q.openaq_check;
  grid.append(card({ title: i18n.t('q_checks_title'), cls: 'qs-col-6', testid: 'q-checks', body: h('div', { class: 'qs-prose aq-prose', html: i18n.t('q_checks_html', {
    oq_pairs: oc && oc.pairs ? i18n.num(oc.pairs) : '—', oq_med: oc && oc.median_diff != null ? ug(i18n, oc.median_diff, 2) : '—', oq_w1: oc && oc.within_1 != null ? i18n.pct(oc.within_1, 0) : '—',
    oq_p95: oc && oc.p95_abs != null ? ug(i18n, oc.p95_abs, 1) : '—' }) }) }));
  // collocation
  const co = meta.collocation;
  grid.append(card({ title: i18n.t('q_coll_title'), testid: 'q-collocation', body: co.length ? table([{ t: i18n.t('reference_station'), l: true }, { t: i18n.t('lowcost_station'), l: true }, i18n.t('distance_m'), i18n.t('paired_days'),
    i18n.t('mean_reference'), i18n.t('mean_lowcost'), i18n.t('ratio'), i18n.t('corr_r')], co.map((c) => [{ t: ctx.stationName(c.reference), l: true }, { t: `${ctx.stationName(c.lowcost)} (${i18n.t('prov_' + ctx.byKey[c.lowcost].provider)})`, l: true },
    i18n.num(c.distance_m), i18n.num(c.days), ug(i18n, c.mean_reference), ug(i18n, c.mean_lowcost), c.ratio == null ? '—' : i18n.num(c.ratio, 2), { html: c.r == null ? '—' : i18n.num(c.r, 2) + (c.r < 0.5 ? ` <span class="qs-flag">${i18n.t('suspect')}</span>` : '') }]), 'collocation-table')
    : h('p', {}, i18n.t('na')), note: i18n.t('q_coll_note', { m: i18n.num(meta.rules.collocation_m) }) }));
  // AAI 2025 comparison
  const a = meta.aai2025;
  const ids = Object.keys(a.districts);
  const ind = (x) => (x ? `${ug(i18n, x.mean)} <span class="qs-card__sub">(${i18n.num(x.days)} ${i18n.t('days_short')}, ${i18n.num(x.stations)} ${i18n.t('st_short')})</span>` : '—');
  const rule = (x) => (x && x.comparable ? ug(i18n, x.mean) : '—');
  grid.append(card({ title: i18n.t('q_aai_title'), testid: 'q-aai', body: table([i18n.t('district'), i18n.t('aai_published'), i18n.t('ours_year'), i18n.t('ours_ind_year'), i18n.t('ours_ind_jan_sep')],
    [...ids.map((id) => { const o = a.ours[id];
      return [{ t: ctx.distName(id) + (a.joint.flat().includes(id) ? ' †' : ''), l: true }, ug(i18n, a.districts[id]), rule(o.year), { html: ind(o.indicative_year) }, { html: ind(o.indicative_jan_sep) }]; }),
    [{ t: i18n.t('city'), l: true }, ug(i18n, a.city), rule(a.ours_city.year), ug(i18n, a.indicative_city.year), ug(i18n, a.indicative_city.jan_sep)]], 'aai-table'),
    note: i18n.t('q_aai_note', { url: a.source, report: a.report, date: i18n.date(a.published) }) }));
  // stations and coverage of the chosen network
  const net = state.get('net');
  const netSel = select([['lowcost', i18n.t('net_lowcost')], ['reference', i18n.t('net_reference')]], net, (v) => state.set({ net: v, station: '', cmp: '' }), i18n.t('f_net'), { 'data-testid': 'q-net' });
  grid.append(card({ title: i18n.t('q_cov_title'), testid: 'q-coverage', tools: netSel, meta: metaLine(ctx, { period: i18n.t('whole_history'), unit: i18n.t('unit_valid_share') }),
    body: coverageHeat(ctx, net), note: i18n.t('q_cov_note') }));
  const sts = ctx.stations(net).slice().sort((x, y) => x.district.localeCompare(y.district) || x.name.localeCompare(y.name, i18n.locale));
  grid.append(card({ title: i18n.t('q_stations_title'), testid: 'q-stations', sub: i18n.t('stations_n', { n: sts.length }),
    body: table([{ t: i18n.t('station'), l: true }, { t: i18n.t('district'), l: true }, { t: i18n.t('provider'), l: true }, i18n.t('station_period'), i18n.t('valid_days'), i18n.t('coordinates'), { t: i18n.t('note'), l: true }],
      sts.map((s) => ({ key: s.key, cells: [{ t: s.name, l: true }, { t: ctx.distName(s.district), l: true }, { t: i18n.t('prov_' + s.provider), l: true }, `${i18n.date(s.first)} – ${i18n.date(s.last)}`,
        i18n.num(s.valid_days), `${s.lat.toFixed(4)}, ${s.lon.toFixed(4)}`, { t: [s.moved ? i18n.t('moved') : '', s.two_hourly_months.length ? i18n.t('two_hourly_short') : '', s.origin === 'aai+openaq' ? i18n.t('origin_aai_openaq_short') : ''].filter(Boolean).join('; '), l: true }] })), 'q-stations-table') }));
  // methodology, limitations, licences
  grid.append(
    card({ title: i18n.t('q_method_title'), cls: 'qs-col-6', testid: 'q-method', body: h('div', { class: 'qs-prose aq-prose', html: i18n.t('q_method_html', {
      day: i18n.pct(meta.rules.day_share, 0), sel: i18n.pct(meta.rules.sel_share, 0), month: i18n.pct(meta.rules.month_share, 0), cap: i18n.num(meta.rules.hard_cap),
      stuck: meta.rules.stuck_hours, dead: i18n.num(meta.rules.dead_median), deadd: meta.rules.dead_days, deadw: meta.rules.dead_window, move: meta.rules.move_m, ep: meta.thresholds.episode_min_days }) }) }),
    card({ title: i18n.t('q_limits_title'), cls: 'qs-col-6', testid: 'q-limits', body: h('div', { class: 'qs-prose aq-prose', html: i18n.t('q_limits_html') }) }),
    card({ title: i18n.t('q_answers_title'), testid: 'q-answers', body: h('div', { class: 'qs-prose aq-prose', html: answers(ctx) }), note: i18n.t('q_answers_note') }),
    card({ title: i18n.t('q_licence_title'), testid: 'q-licence', body: h('div', { class: 'qs-prose aq-prose', html: i18n.t('q_licence_html', {
      lc: meta.networks.lowcost.last, rf: meta.networks.reference.last }) }) }));
  main.append(grid);
  void m;
}

/** '2024' for a full year, 'January–September 2025' for a run of months, '—' when there is none */
function periodLabel(ctx, p) {
  if (!p) return '—';
  if (p.m1 === 1 && p.m2 === 12) return String(p.year);
  return `${monthName(ctx.i18n, p.m1, 'long')}–${monthName(ctx.i18n, p.m2, 'long')} ${p.year}`;
}

function collRange(ctx) {
  // only pairs that move together (r >= 0.7): a pair with r < 0.5 points at a faulty channel, not at a level difference
  const { i18n, meta } = ctx; const r = meta.collocation.filter((c) => c.days >= 30 && c.ratio != null && c.r != null && c.r >= 0.7).map((c) => c.ratio).sort((a, b) => a - b);
  if (!r.length) return '—';
  const med = r.length % 2 ? r[(r.length - 1) / 2] : (r[r.length / 2 - 1] + r[r.length / 2]) / 2;
  return i18n.t('coll_range', { med: i18n.num(med, 2), lo: i18n.num(r[0], 2), hi: i18n.num(r[r.length - 1], 2), n: r.length });
}

function diurnalText(ctx, f) {
  const { i18n } = ctx; const d = f.diurnal, w = f.diurnal_winter;
  if (!d) return i18n.t('na');
  const hh = (x) => `${String(x).padStart(2, '0')}:00`;
  return i18n.t('diurnal_answer', { period: periodLabel(ctx, f.period), lo: hh(d.low_hour), lov: ug(i18n, d.low), hi: hh(d.high_hour), hiv: ug(i18n, d.high),
    wlo: w ? hh(w.low_hour) : '—', whi: w ? hh(w.high_hour) : '—' });
}

/** Answers to the study questions, filled from meta.findings (computed by src/almaty_air/build.py). */
function answers(ctx) {
  const { i18n, meta } = ctx;
  const f = meta.findings.lowcost; const r = meta.findings.reference;
  if (!f) return i18n.t('na');
  const dn = (k) => ctx.distName(k);
  const rk = f.districts_ranked;
  const best = rk.slice(0, 3).map(([k, v]) => `${dn(k)} (${ug(i18n, v)})`).join(', ');
  const worst = rk.slice(-3).reverse().map(([k, v]) => `${dn(k)} (${ug(i18n, v)})`).join(', ');
  const sts = f.stations_ranked.slice(0, 3).map(([k, v]) => `${ctx.stationName(k)} — ${dn(ctx.byKey[k].district)}, ${ug(i18n, v)}`).join('; ');
  const st = f.season_stability;
  const eps = Object.entries(f.episodes).map(([k, v]) => [k, v['37.5']]).sort((a, b) => b[1].days_in_runs - a[1].days_in_runs);
  // years on the same calendar months (build.year_window); * = the data do not cover the window of that year
  const yl = Object.entries(f.yearly).map(([y, v]) => `${y}${v.complete ? '' : '*'}: ${v.comparable ? ug(i18n, v.city) : '—'} (${v.stations})`).join(' · ');
  const win = f.window ? `${monthName(i18n, f.window[0], 'long')}–${monthName(i18n, f.window[1], 'long')}` : '';
  return i18n.t('answers_html', {
    period: periodLabel(ctx, f.period), window: win, best, worst, ratio: i18n.num(rk[rk.length - 1][1] / rk[0][1], 1), stations: sts,
    south: ug(i18n, f.south_third), north: ug(i18n, f.north_third), slope: ug(i18n, f.lat_slope_per_10km),
    rho: st ? i18n.num(st.spearman, 2) : '—', wcity: st ? ug(i18n, st.winter_city) : '—', scity: st ? ug(i18n, st.summer_city) : '—',
    ep1: eps[0] ? `${dn(eps[0][0])} (${i18n.t('ep_fmt', { d: eps[0][1].days_in_runs, l: eps[0][1].longest })})` : '—',
    ep2: eps[1] ? `${dn(eps[1][0])} (${eps[1][1].days_in_runs} ${i18n.t('days_short')})` : '—', epl: eps.length ? `${dn(eps[eps.length - 1][0])} (${eps[eps.length - 1][1].days_in_runs} ${i18n.t('days_short')})` : '—',
    yearly: yl, ref_year: r ? r.year : '—', diurnal: diurnalText(ctx, f),
    lowest: Object.entries(f.extremes).map(([y, e]) => `${y}${e.full ? '' : '*'} — ${dn(e.lowest[0])}`).join(', '),
    highest: Object.entries(f.extremes).map(([y, e]) => `${y}${e.full ? '' : '*'} — ${dn(e.highest[0])}`).join(', '),
    within: f.within_max ? ug(i18n, f.within_max[1]) : '—', within_d: f.within_max ? dn(f.within_max[0]) : '—', between: ug(i18n, f.between_range),
    rho_aai: meta.aai2025.spearman_indicative == null ? '—' : i18n.num(meta.aai2025.spearman_indicative, 2),
    coll: collRange(ctx),
  });
}
