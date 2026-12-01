// «Качество воздуха в Алматы» — application entry (static; no backend; no external requests).
// Data: data/meta.json + districts.json at start; daily-<network>.json (local builds) or results-<network>.json (analytical
// public build: precomputed selections, no station x day series) and profiles-<network>.json on demand.
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import { calendar, selection, evaluate, lookup } from './sections/calc.js';
import * as overview from './sections/overview.js';
import * as geography from './sections/geography.js';
import * as districts from './sections/districts.js';
import * as dynamics from './sections/dynamics.js';
import * as seasonality from './sections/seasonality.js';
import * as episodes from './sections/episodes.js';
import * as quality from './sections/quality.js';

const SECTIONS = { overview, geography, districts, dynamics, seasonality, episodes, quality };
const ORDER = ['overview', 'geography', 'districts', 'dynamics', 'seasonality', 'episodes', 'quality'];
const NON_STRUCTURAL = new Set(['theme']);

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let base;
  try {
    const [ru, en, meta, geo] = await Promise.all([json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'), json('./data/districts.json')]);
    base = { dicts: { ru, en }, meta, geo };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const meta = base.meta;
  echarts.registerMap('almaty-districts', base.geo);
  const cache = { daily: {}, profiles: {} };
  const pre = !!meta.precomputed;
  const loadNet = async (net) => {
    if (!cache.daily[net]) cache.daily[net] = await json(`./data/${pre ? 'results' : 'daily'}-${net}.json`);
    return cache.daily[net];
  };
  const loadProfiles = async (net) => {
    if (!cache.profiles[net]) cache.profiles[net] = await json(`./data/profiles-${net}.json`);
    return cache.profiles[net];
  };
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const DEF = { lang: navLang, theme: storedTheme() || 'system', net: meta.default.net, year: String(meta.default.year),
    season: 'all', m1: String(meta.default.m1 ?? 1), m2: String(meta.default.m2 ?? 12), district: 'all', station: '', cmp: '', thr: '37.5', choro: '0', roll: '0', gmode: 'desc' };
  const state = new UrlState(DEF);
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(base.dicts, state.get('lang'));
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const distName = (id) => { const d = meta.districts.find((x) => x.id === id); return d ? d[i18n.lang] : id; };
  const stations = (net) => meta.stations.filter((s) => s.net === net);
  const byKey = Object.fromEntries(meta.stations.map((s) => [s.key, s]));

  // the current selection of the filters, evaluated once per render (evaluate() is the browser twin of metrics.evaluate)
  async function model() {
    const net = state.get('net');
    const n = meta.networks[net];
    let year = state.get('year');
    if (year !== 'all' && !n.years.includes(Number(year))) year = String(n.default_year ?? n.years[n.years.length - 1]);
    const daily = await loadNet(net);
    const cal = calendar(daily.first, daily.last);
    const season = state.get('season');
    let m1 = Math.min(Number(state.get('m1')) || 1, Number(state.get('m2')) || 12), m2 = Math.max(Number(state.get('m1')) || 1, Number(state.get('m2')) || 12);
    // analytical build: only precomputed month ranges exist; another range is shown as January–December (with a note)
    let snapped = false;
    if (pre && season === 'all' && !daily.ranges.some(([a, b]) => a === m1 && b === m2)) { snapped = true; m1 = 1; m2 = 12; }
    const sel = selection(cal, { year, season, m1, m2 });
    const ctxData = { daily, cal, stations: stations(net), rules: meta.rules };
    let ev = pre ? lookup(daily, { year, season, m1, m2 }, { descriptive: true }) : evaluate(ctxData, sel);
    if (!pre && !ev.city.comparable) {   // no strict city value: the descriptive view (marked; never ranked)
      const d = evaluate(ctxData, sel, { descriptive: true });
      if (d.city.n_days) ev = { ...d, descriptive: true };
    }
    return { net, year, season, m1, m2, daily, cal, sel, ev, data: ctxData, pre, snapped,
      partial: year !== 'all' && !n.full_years.includes(Number(year)) };
  }

  const ctx = {
    get i18n() { return i18n; }, state, meta, geo: base.geo, host, distName, byKey, stations, loadNet, loadProfiles, calendar, selection, evaluate,
    /** the evaluation of any selection of the current network: computed (local builds) or precomputed (analytical build) */
    evalSel: (p) => (ctx.m.pre ? lookup(ctx.m.daily, p) : evaluate(ctx.m.data, selection(ctx.m.cal, p))),
    stationName: (k) => { const s = byKey[k]; return s ? s.name : k; },
    reset: () => state.set({ year: String(meta.default.year), season: 'all', m1: String(meta.default.m1 ?? 1), m2: String(meta.default.m2 ?? 12), district: 'all', station: '', cmp: '',
      net: meta.default.net, thr: '37.5', choro: '0', roll: '0', gmode: 'desc' }),
  };
  let renderId = 0;
  async function renderAll() {
    const my = ++renderId;
    host.disposeWithin(root);
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const m = await model();
    if (my !== renderId) return;
    ctx.m = m;
    const n = meta.networks[m.net];
    const periodHtml = i18n.t('period_banner', { first: i18n.date(meta.networks.lowcost.first), last: i18n.date(meta.networks.reference.last > meta.networks.lowcost.last ? meta.networks.reference.last : meta.networks.lowcost.last) })
      + ` · ${i18n.t('net_' + m.net)}: ${i18n.date(n.first)} – ${i18n.date(n.last)}`
      + ` <a href="#quality" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (t) => state.set({ theme: t }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
    root.replaceChildren(head, main, footer);
    await SECTIONS[sec].render(main, ctx);
    document.body.setAttribute('data-ready', '1');
  }
  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(base.dicts, state.get('lang'));
    if (Object.keys(patch).every((k) => NON_STRUCTURAL.has(k))) { host.renderAll(); return; }
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  await renderAll();
  window.__qstat = { meta, state, ctx, cache };
}

main();
