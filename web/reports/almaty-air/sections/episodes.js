// Section 6 — High-pollution episodes: distribution of daily values, days above the WHO levels, the most polluted
// days and runs of >= 3 consecutive days above a chosen threshold (a missing day ends a run).
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, filters, metaLine, chartBox, ug, pct, selectionNotes, table, DAILY_BINS, DAILY_PALETTE, binColor, scope, noData } from './common.js';
import { episodes, DAILY_T } from './calc.js';

function histogram(ctx, vals, pre = null) {
  const { i18n, host } = ctx;
  const step = 5, max = Math.max(80, Math.ceil(Math.max(0, ...vals) / step) * step);
  const n = max / step; const counts = pre ? pre.slice() : new Array(n).fill(0);   // analytical build: precomputed counts
  if (!pre) for (const v of vals) counts[Math.min(n - 1, Math.floor(v / step))]++;
  const el = chartBox(); el.setAttribute('data-testid', 'histogram');
  host.mount(el, (tk) => ({
    tooltip: { trigger: 'axis', formatter: (p) => `${p[0].name} ${i18n.t('u')}: <b>${i18n.num(p[0].value)}</b> ${i18n.t('days_short')}` },
    xAxis: { type: 'category', data: counts.map((_, i) => `${i * step}–${(i + 1) * step}`), name: i18n.t('u'), axisLabel: { interval: 1 } },
    yAxis: { type: 'value', name: i18n.t('days_short') },
    series: [{ type: 'bar', barCategoryGap: '8%', data: counts.map((c, i) => ({ value: c, itemStyle: { color: binColor(i * step + step / 2, DAILY_BINS, DAILY_PALETTE) } })),
      markLine: { silent: true, symbol: 'none', lineStyle: { color: tk.danger, type: 'dashed' }, label: { formatter: (p) => p.name, color: tk.danger },
        data: [15, 37.5, 75].map((t) => ({ name: `${i18n.num(t, t % 1 ? 1 : 0)}`, xAxis: Math.floor(t / step) })) } }],
  }), { aria: i18n.t('hist_aria') });
  return el;
}

export async function render(main, ctx) {
  const { i18n, state, meta } = ctx; const m = ctx.m;
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('ep_intro') }), filters(ctx));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  const thr = Number(state.get('thr')) || 37.5;
  const d = state.get('district');
  // the series of exactly the chosen area; a district without data gets an empty state, never the city's series
  const label = d !== 'all' ? ctx.distName(d) : i18n.t('city');
  // analytical build: precomputed histogram, top days and episode runs of the city and the districts (no district daily series)
  const pa = m.pre ? m.ev.areas[d !== 'all' ? d : 'city'] : null;
  const series = m.pre ? (pa ? new Map(pa.top.map(([i, v, n]) => [i, [v, n]])) : null) : d !== 'all' ? m.ev.dseries[d] : m.ev.cseries;
  const has = m.pre ? !!pa : !!(series && series.size);
  const vals = m.pre ? [] : has ? m.sel.filter((i) => series.has(i)).map((i) => series.get(i)[0]) : [];
  const nvals = m.pre ? (pa ? pa.hist.reduce((a, b) => a + b, 0) : 0) : vals.length;
  grid.append(card({ title: i18n.t('ep_hist_title', { area: label }), cls: 'qs-col-6', testid: 'ep-hist', meta: metaLine(ctx, { area: scope(ctx) }),
    body: has ? histogram(ctx, vals, pa && pa.hist) : m.pre && d !== 'all' && m.ev.districts[d] ? h('p', { class: 'aq-empty', 'data-testid': 'hist-hidden' }, i18n.t('pre_hidden_area')) : noData(ctx, label, 'hist-empty'), note: has ? i18n.t('ep_hist_note', { n: i18n.num(nvals) }) : null }));
  // top days of the city / district
  const top = has ? [...series.keys()].filter((i) => m.pre || m.sel.includes(i)).sort((a, b) => series.get(b)[0] - series.get(a)[0]).slice(0, 10) : [];
  grid.append(card({ title: i18n.t('ep_top_title', { area: label }), cls: 'qs-col-6', testid: 'ep-top', meta: metaLine(ctx, { area: scope(ctx) }),
    body: !has && !(m.pre && d !== 'all' && m.ev.districts[d]) ? noData(ctx, label, 'top-empty') : m.pre && !top.length ? h('p', { class: 'aq-empty', 'data-testid': 'top-unpublished' }, i18n.t('pre_top_hidden')) : table([i18n.t('date'), i18n.t('daily_mean'), i18n.t('reporting')], top.map((i) => [{ t: i18n.date(m.cal.iso[i]), l: true },
      { html: `<span class="aq-dot" style="background:${binColor(series.get(i)[0], DAILY_BINS, DAILY_PALETTE)}"></span>${ug(i18n, series.get(i)[0])}` },
      d !== 'all' ? i18n.t('stations_n', { n: series.get(i)[1] }) : i18n.t('districts_n', { n: series.get(i)[1] })]), 'top-days'), note: i18n.t('ep_top_note') }));
  // days above thresholds by district
  const ids = meta.districts.map((x) => x.id);
  const rows = [['city', m.ev.city], ...ids.map((id) => [id, m.ev.districts[id]])].filter(([, e]) => e && e.comparable);
  grid.append(card({ title: i18n.t('ep_above_title'), testid: 'ep-above', meta: metaLine(ctx, { area: scope(ctx, 'all'), unit: i18n.t('unit_days') }),
    body: table([i18n.t('area'), i18n.t('valid_days'), ...DAILY_T.map((t) => `> ${i18n.num(t, t % 1 ? 1 : 0)}`)],
      rows.map(([id, e]) => [{ t: id === 'city' ? i18n.t('city') : ctx.distName(id), l: true }, i18n.num(e.n_days),
        ...DAILY_T.map((t) => `${i18n.num(e['above_' + t])} (${pct(i18n, e['share_' + t])})`)]), 'above-table'),
    note: i18n.t('ep_above_note') }));
  // episodes
  const thrSel = select(DAILY_T.map((t) => [String(t), `> ${i18n.num(t, t % 1 ? 1 : 0)} ${i18n.t('u')}`]), String(thr), (v) => state.set({ thr: v }), i18n.t('threshold'), { 'data-testid': 'f-thr' });
  const erows = [['city', m.ev.cseries, m.ev.city], ...ids.filter((id) => m.ev.dseries[id]).map((id) => [id, m.ev.dseries[id], m.ev.districts[id]])]
    .filter(([, , e]) => e && e.comparable)
    .map(([id, s]) => { const runs = m.pre ? (m.ev.areas[id]?.eps[String(thr)] || []) : episodes(s, m.sel, thr, meta.thresholds.episode_min_days); return { id, runs, longest: Math.max(0, ...runs.map((r) => r[2])), days: runs.reduce((a, r) => a + r[2], 0) }; })
    .sort((a, b) => b.days - a.days);
  grid.append(card({ title: i18n.t('ep_runs_title'), testid: 'ep-runs', tools: thrSel, meta: metaLine(ctx, { area: scope(ctx, 'all'), unit: i18n.t('unit_days') }),
    body: table([i18n.t('area'), i18n.t('ep_count'), i18n.t('ep_longest'), i18n.t('ep_days'), i18n.t('ep_longest_dates')], erows.map((r) => {
      const lr = r.runs.find((x) => x[2] === r.longest);
      return [{ t: r.id === 'city' ? i18n.t('city') : ctx.distName(r.id), l: true }, i18n.num(r.runs.length), i18n.num(r.longest), i18n.num(r.days),
        { t: lr ? `${i18n.date(m.cal.iso[lr[0]])} – ${i18n.date(m.cal.iso[lr[1]])}` : '—', l: true }];
    }), 'episodes-table'), note: i18n.t('ep_runs_note', { n: meta.thresholds.episode_min_days }) }));
  main.append(grid);
}
