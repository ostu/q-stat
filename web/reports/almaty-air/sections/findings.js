// Key findings of the current selection — sentences filled only with numbers computed from the data (never typed in).
import { h } from '../../../components/core.js';
import { ug, sparseStations, stationList } from './common.js';

export function northSouth(ctx, ev) {
  const pts = Object.entries(ev.stations).filter(([, v]) => v.comparable).map(([k, v]) => [ctx.byKey[k].lat, v.mean]).sort((a, b) => a[0] - b[0]);
  const t = Math.floor(pts.length / 3);
  if (t < 2) return null;
  const avg = (a) => a.reduce((s, p) => s + p[1], 0) / a.length;
  return { south: avg(pts.slice(0, t)), north: avg(pts.slice(-t)), n: t };
}

export function seasonPair(ctx) {
  const m = ctx.m;
  if (m.year === 'all' || m.season !== 'all') return null;
  const w = ctx.evalSel({ year: m.year, season: 'winter' });
  const s = ctx.evalSel({ year: m.year, season: 'summer' });
  if (!w.city.comparable || !s.city.comparable) return null;
  return { w, s };
}

export function findings(ctx) {
  const { i18n } = ctx; const m = ctx.m; const ev = m.ev;
  const items = [];
  if (ctx.m.ev.descriptive) {
    items.push(i18n.t('fd_desc', { mean: ug(i18n, ev.city.mean), median: ug(i18n, ev.city.median), share: i18n.pct(ev.city.share_15 ?? 0, 0),
      n: i18n.num(ev.city.above_15 ?? 0), of: i18n.num(ev.city.n_days ?? 0) }));
    return h('ul', { class: 'aq-findings', 'data-testid': 'findings' }, items.map((t) => h('li', { html: t })));
  }
  const sparse = sparseStations(ctx, ev);
  if (sparse) {
    items.push(i18n.t('fd_sparse', { n: sparse.length, list: stationList(ctx, sparse) }));
    if (ctx.m.net === 'lowcost') items.push(i18n.t('fd_caveat'));
    return h('ul', { class: 'aq-findings', 'data-testid': 'findings' }, items.map((t) => h('li', { html: t })));
  }
  const ds = Object.entries(ev.districts).filter(([, v]) => v.comparable).sort((a, b) => a[1].mean - b[1].mean);
  if (ds.length >= 2) {
    const [lo, hi] = [ds[0], ds[ds.length - 1]];
    items.push(i18n.t('fd_districts', { lo: ctx.distName(lo[0]), lov: ug(i18n, lo[1].mean), hi: ctx.distName(hi[0]), hiv: ug(i18n, hi[1].mean),
      ratio: i18n.num(hi[1].mean / lo[1].mean, 1), n: ds.length }));
  } else items.push(i18n.t('fd_no_districts'));
  const ss = Object.entries(ev.stations).filter(([, v]) => v.comparable).sort((a, b) => a[1].mean - b[1].mean);
  if (ss.length >= 3) {
    items.push(i18n.t('fd_stations', { list: ss.slice(0, 3).map(([k, v]) => `${ctx.stationName(k)} (${ctx.distName(ctx.byKey[k].district)}, ${ug(i18n, v.mean)})`).join('; ') }));
  }
  const ns = northSouth(ctx, ev);
  if (ns) items.push(i18n.t('fd_north_south', { s: ug(i18n, ns.south), n: ug(i18n, ns.north), k: ns.n, ratio: i18n.num(ns.north / ns.south, 1) }));
  // the WHO annual guideline (5) applies to a whole calendar year only (never to a quarter, a season or all years together)
  const wholeYear = m.year !== 'all' && m.season === 'all' && m.m1 === 1 && m.m2 === 12 && !m.partial;
  if (ev.city.n_days) items.push(i18n.t(wholeYear ? 'fd_who' : 'fd_who_period', { share: i18n.pct(ev.city.share_15, 0), n: i18n.num(ev.city.above_15), of: i18n.num(ev.city.n_days),
    mean: ug(i18n, ev.city.mean), x: i18n.num(ev.city.mean / 5, 1) }));
  const sp = seasonPair(ctx);
  if (sp) items.push(i18n.t('fd_season', { w: ug(i18n, sp.w.city.mean), s: ug(i18n, sp.s.city.mean), x: i18n.num(sp.w.city.mean / sp.s.city.mean, 1) }));
  if (ctx.m.net === 'lowcost') items.push(i18n.t('fd_caveat'));
  return h('ul', { class: 'aq-findings', 'data-testid': 'findings' }, items.map((t) => h('li', { html: t })));
}
