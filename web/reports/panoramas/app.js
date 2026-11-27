// «Google Street View: история моего вклада» — application entry (static; no backend; no external requests).
// Stage 10a: historical profile counters. Stage 10b catalogue sections are added to SECTIONS/ORDER only when
// data/catalog.json exists (meta.catalog === true); the historical sections do not depend on it.
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import * as overview from './sections/overview.js';
import * as views from './sections/views.js';
import * as uploads from './sections/uploads.js';
import * as methodology from './sections/methodology.js';
import * as geography from './sections/geography.js';
import * as popularity from './sections/popularity.js';
import * as generations from './sections/generations.js';
import * as statuses from './sections/statuses.js';

const SECTIONS = { overview, views, uploads, methodology, geography, popularity, generations, statuses };
const ORDER_HISTORY = ['overview', 'views', 'uploads', 'methodology'];
const ORDER_CATALOG = ['overview', 'views', 'geography', 'popularity', 'uploads', 'generations', 'statuses', 'methodology'];
let ORDER = ORDER_HISTORY;

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, history] = await Promise.all([json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'), json('./data/history.json')]);
    data = { dicts: { ru, en }, meta, history, catalog: null };
    if (meta.catalog) {          // Stage 10b catalogue (optional): aggregates + the local world map
      const [catalog, world] = await Promise.all([json('./data/catalog.json'), json('../../assets/geo/world-ne50m.json')]);
      echarts.registerMap('qs-world', world);
      data.catalog = catalog;
      ORDER = ORDER_CATALOG;
    }
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const model = { ...data };
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', counter: 'Panoramas_views', period: 'all',
    cset: 'all', gmetric: 'n', gcountry: '', ugran: 'year' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(data.dicts, state.get('lang'));
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const ctx = { get i18n() { return i18n; }, state, model, host };
  function renderAll() {
    host.disposeWithin(root);
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const periodHtml = i18n.t('period_banner', { first: i18n.date(data.meta.first_obs), last: i18n.date(data.meta.last_obs), n: i18n.num(data.meta.n_snapshots) })
      + ` <a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') + (data.catalog ? ' ' + i18n.t('footer_catalog') : '') });
    root.replaceChildren(head, main, footer);
    SECTIONS[sec].render(main, ctx);
  }
  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(data.dicts, state.get('lang'));
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state };
}

main();
