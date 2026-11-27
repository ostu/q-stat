// «Выборы губернатора Приморья 2018: три дня голосования в цифрах» — application entry (static; no backend;
// no external requests; no map tiles or API keys).
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import { buildModel } from './sections/common.js';
import * as overview from './sections/overview.js';
import * as territories from './sections/territories.js';
import * as turnout from './sections/turnout.js';
import * as candidates from './sections/candidates.js';
import * as statistics from './sections/statistics.js';
import * as methodology from './sections/methodology.js';

const SECTIONS = { overview, territories, turnout, candidates, statistics, methodology };
const ORDER = ['overview', 'territories', 'turnout', 'candidates', 'statistics', 'methodology'];

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, uik, stats, regions, vl] = await Promise.all([json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'),
      json('./data/uik.json'), json('./data/stats.json'), json('../../assets/geo/ru-regions-ne10m.json'), json('../../assets/geo/vladivostok-osm.json')]);
    data = { dicts: { ru, en }, meta, uik, stats, regions, vl };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const model = buildModel(data.meta, data.uik, data.stats);
  model.region = { type: 'FeatureCollection', features: data.regions.features.filter((f) => f.properties.unit === 'RU-PRI').map((f) => ({ ...f, properties: { name: 'RU-PRI' } })) };
  model.vl = data.vl;
  echarts.registerMap('v18-primorye', model.region);
  const [s, w, n, e] = data.vl.bbox;
  echarts.registerMap('v18-vl-bbox', { type: 'FeatureCollection', features: [{ type: 'Feature', properties: { name: 'bbox' },
    geometry: { type: 'Polygon', coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] } }] });

  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', day: '0', denom: 'boxes', weight: 'voters', size: 'all',
    special: 'incl', group: 'all', cand: '0', tik: 'all', tmetric: 'turnout', scen: 'hist2018', imodel: 'own', zday: '1' });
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
