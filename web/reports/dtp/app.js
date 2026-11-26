// Road safety in Russia 2015–2025 — application entry (static; no backend; no external requests).
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import { makeLaea } from '../../components/geo-laea.js';
import * as overview from './sections/overview.js';
import * as regions from './sections/regions.js';
import * as geography from './sections/geography.js';
import * as time from './sections/time.js';
import * as types from './sections/types.js';
import * as methodology from './sections/methodology.js';
import { openCard } from './sections/card.js';

const SECTIONS = { overview, regions, geography, time, types, methodology };
const ORDER = ['overview', 'regions', 'geography', 'time', 'types', 'methodology'];
const NON_STRUCTURAL = new Set(['card', 'theme']);

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function buildModel(d) {
  const units = d.meta.units;
  const unitById = Object.fromEntries(units.map((u) => [u.unit_id, u]));
  const laea = makeLaea(d.meta.privacy.projection);
  const model = { ...d, units, unitById, laea, years: d.meta.years, mvdYears: d.meta.mvd_years };
  // official value for a unit/year/metric in the selected geography mode; avg3 = 3-year pooled rate
  model.off = (uid, year, metric, mode, avg3 = false) => {
    const src = mode === 'comp' ? d.official.comparable : d.official.units;
    const get = (y) => src[uid]?.[String(y)];
    const val = (y) => {
      const v = get(y); if (!v) return null;
      switch (metric) {
        case 'crashes': case 'killed': case 'injured': return v[metric];
        case 'killed_per_100k': return v.killed_per_100k;
        case 'killed_per_10k_vehicles': return v.killed_per_10k_vehicles;
        case 'severity': return v.killed_per_100_victims;
        case 'crashes_per_100k': return v.pop_implied ? v.crashes / v.pop_implied * 1e5 : null;
        case 'veh_per_1000': return v.pop_implied && v.veh_implied ? v.veh_implied / v.pop_implied * 1000 : null;
        default: return null;
      }
    };
    if (!avg3 || ['crashes', 'killed', 'injured'].includes(metric)) return val(year);
    const ys = [year - 2, year - 1, year].map(get);
    if (ys.some((v) => !v)) return null;
    const sum = (f) => ys.reduce((a, v) => a + (f(v) ?? NaN), 0);
    switch (metric) {
      case 'killed_per_100k': return sum((v) => v.killed) / sum((v) => v.pop_implied) * 1e5;
      case 'killed_per_10k_vehicles': return sum((v) => v.killed) / sum((v) => v.veh_implied) * 1e4;
      case 'severity': return sum((v) => v.killed) / sum((v) => v.killed + v.injured) * 100;
      case 'crashes_per_100k': return sum((v) => v.crashes) / sum((v) => v.pop_implied) * 1e5;
      default: return val(year);
    }
  };
  model.unitsFor = (mode) => units.filter((u) => (mode === 'comp' ? u.comparable === '1' : u.unit_id in d.official.units || u.comparable === '1'));
  return model;
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, official, national, regional, grid, quality, geo] = await Promise.all([
      json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'), json('./data/official.json'),
      json('./data/national.json'), json('./data/regional.json'), json('./data/grid.json'), json('./data/quality.json'),
      json('../../assets/geo/ru-regions-ne10m.json')]);
    data = { dicts: { ru, en }, meta, official, national, regional, grid, quality, geo };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  echarts.registerMap('qs-ru', data.geo);
  const model = buildModel(data);
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', mode: 'comp', year: '2025',
    metric: 'killed_per_100k', fd: 'all', avg3: '0', topn: '10', sel: 'RU-MOW,RU-SPE,RU-KDA,RU-TA,RU-PRI',
    layer: 'all', gyear: '', greg: '', tyear: '', treg: '', share: '1', ryear: '', card: '' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(data.dicts, state.get('lang'));
  let updaters = [];
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const ctx = {
    get i18n() { return i18n; }, state, model, host,
    name: (u) => (u ? (i18n.lang === 'ru' ? u.name_ru : u.name_en) : ''),
    fdName: (u) => (u ? (i18n.lang === 'ru' ? u.federal_district : u.federal_district_en) : ''),
    onUpdate: (fn) => updaters.push(fn),
    openCard: (id) => state.set({ card: id }),
  };
  function renderAll() {
    host.disposeWithin(root);
    updaters = [];
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const periodHtml = i18n.t('period_banner') + ` <a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
    root.replaceChildren(head, main, footer);
    // card-based sections carry a visible warning while the record download is incomplete (no silent gaps)
    const sc = model.meta.status_count || {};
    const total = Object.values(sc).reduce((a, b) => a + b, 0);
    const done = (sc.ok || 0) + (sc.empty_confirmed || 0);
    if (total && done < total && sec !== 'overview' && sec !== 'regions') {
      main.append(h('div', { class: 'qs-note', 'data-testid': 'partial-banner', style: { marginBottom: '12px' } },
        i18n.t('partial_banner', { done: i18n.num(done), total: i18n.num(total), pct: i18n.pct(done / total, 1) })));
    }
    SECTIONS[sec].render(main, ctx);
    if (state.get('card')) openCard(ctx, state.get('card'));
  }
  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(data.dicts, state.get('lang'));
    if ('card' in patch && Object.keys(patch).length === 1) { if (patch.card) openCard(ctx, patch.card); return; }
    if (Object.keys(patch).every((k) => NON_STRUCTURAL.has(k))) { host.renderAll(); updaters.forEach((fn) => fn(patch)); return; }
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state };
}

main();
