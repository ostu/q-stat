// COVID-19 retrospective — application entry (static, no backend, no external requests).
import { h, clear, I18n, UrlState, applyTheme, storedTheme, resolveTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import * as overview from './sections/overview.js';
import * as compare from './sections/compare.js';
import * as waves from './sections/waves.js';
import * as mortality from './sections/mortality.js';
import * as methodology from './sections/methodology.js';
import { openCard } from './sections/card.js';

const SECTIONS = { overview, compare, waves, mortality, methodology };
const ORDER = ['overview', 'compare', 'waves', 'mortality', 'methodology'];
// state keys whose change requires rebuilding the section DOM (others only refresh charts / labels)
const STRUCTURAL = new Set(['lang', 'metric', 'region', 'pop', 'units', 'wm', 'sort', 'scale', 'exc', 'topn', 'peaks', 'abs', 'cfru', 'lags']);

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

function buildModel(meta, units, weekly, global, excess, quality) {
  const unitById = Object.fromEntries(units.map((u) => [u.id, u]));
  const W = meta.weeks.length;
  const series = (id) => weekly.units[id];
  return {
    meta, units, unitById, weekly, global, excess, quality, W,
    countries: units.filter((u) => u.type === 'country'),
    series,
    lastFullWeek: W - 2,
    weekIndex(state) { const w = state.get('week'); return w === '' || w == null ? W - 1 : Math.min(W - 1, Math.max(0, Number(w))); },
    pop2020: (u) => (u.pop ? u.pop['2020'] : null),
    cumPer(u, w, kind) {           // cumulative per capita at the end of week w (denominator: 1 July 2020)
      const p = u.pop ? u.pop['2020'] : null; const s = series(u.id);
      if (!p || !s) return null;
      return kind === 'cases' ? s.cc[w] / p * 1e5 : s.cd[w] / p * 1e6;
    },
    weekOf(dateIso) { let k = 0; for (let i = 0; i < W; i++) if (meta.weeks[i] <= dateIso) k = i; return k; },
  };
}

async function main() {
  const root = document.getElementById('app');
  const base = './data/';
  let dicts, meta, units, weekly, global, excess, quality, geo;
  try {
    [dicts, meta, units, weekly, global, excess, quality, geo] = await Promise.all([
      Promise.all([json('./i18n/ru.json'), json('./i18n/en.json')]).then(([ru, en]) => ({ ru, en })),
      json(base + 'meta.json'), json(base + 'units.json'), json(base + 'weekly.json'), json(base + 'global.json'),
      json(base + 'excess.json'), json(base + 'quality.json'), json('../../assets/geo/world-ne50m.json')]);
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  echarts.registerMap('qs-world', geo);
  const model = buildModel(meta, units, weekly, global, excess, quality);
  model.geo = geo;
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', week: '', metric: 'deaths_pm', region: 'all', pop: '1',
    units: 'RUS,USA,BRA,IND,DEU,ZAF', wm: 'deaths', sort: 'region', scale: 'lin', exc: 'RUS', card: '', abs: 'abs', topn: '10',
    peaks: '1', cfru: '', lags: '0' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(dicts, state.get('lang'));
  let updaters = [];
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');

  const ctx = {
    get i18n() { return i18n; }, state, model, host,
    name: (u) => (i18n.lang === 'ru' ? u.ru : u.en),
    regionName: (r) => i18n.t('region_' + (r || 'Special')),
    onUpdate: (fn) => updaters.push(fn),
    openCard: (id) => state.set({ card: id }),
  };

  function renderAll() {
    host.disposeWithin(root);
    updaters = [];
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const p = meta.period;
    const periodHtml = i18n.t('period_banner', { start: i18n.date(p.start), end: i18n.date(p.end) }) +
      ` <a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]),
      onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
    root.replaceChildren(head, main, footer);
    SECTIONS[sec].render(main, ctx);
    if (state.get('card')) openCard(ctx, state.get('card'));
  }

  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(dicts, state.get('lang'));
    if ('card' in patch && Object.keys(patch).length === 1) { if (patch.card) openCard(ctx, patch.card); return; }
    if (Object.keys(patch).some((k) => STRUCTURAL.has(k))) { renderAll(); return; }
    host.renderAll();
    updaters.forEach((fn) => fn(patch));
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state, resolveTheme };
}

main();
