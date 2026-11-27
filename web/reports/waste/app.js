// «Отходы Приморья: исторические данные и современная статистика» — application entry (static; no backend;
// no external requests). Historical (scheme 2019) and modern (2-ТП 2019–2025) data are separate models.
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import * as overview from './sections/overview.js';
import * as tko from './sections/tko.js';
import * as balance from './sections/balance.js';
import * as structure from './sections/structure.js';
import * as infrastructure from './sections/infrastructure.js';
import * as modern from './sections/modern.js';
import * as methodology from './sections/methodology.js';

const SECTIONS = { overview, tko, balance, structure, infrastructure, modern, methodology };
const ORDER = ['overview', 'tko', 'balance', 'structure', 'infrastructure', 'modern', 'methodology'];

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, hist, mod, regions] = await Promise.all([json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'),
      json('./data/historical.json'), json('./data/modern.json'), json('../../assets/geo/ru-regions-ne10m.json')]);
    data = { dicts: { ru, en }, meta, hist, mod, regions };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const model = { meta: data.meta, hist: data.hist, mod: data.mod };
  echarts.registerMap('ws-primorye', { type: 'FeatureCollection', features: data.regions.features.filter((f) => f.properties.unit === 'RU-PRI') });
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', tsort: 'tko', hscale: 'log', hmeasure: 'generated', ikind: 'all', mflow: 'generated' });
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
    const periodHtml = i18n.t('period_banner') + ` <a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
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
