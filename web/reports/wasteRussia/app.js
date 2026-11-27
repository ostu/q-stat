// «Отходы России: региональная статистика и инфраструктура переработки» — application entry (static; no backend;
// no external requests). Data: Rosprirodnadzor 2-ТП (отходы) sections I and II by subjects, section I by ФККО (Russia),
// OpenStreetMap recycling facilities (ODbL). No data of the 2019 prototype is used.
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import { makeLaea } from '../../components/geo-laea.js';
import * as overview from './sections/overview.js';
import * as geography from './sections/geography.js';
import * as dynamics from './sections/dynamics.js';
import * as tko from './sections/tko.js';
import * as handling from './sections/handling.js';
import * as fkko from './sections/fkko.js';
import * as infrastructure from './sections/infrastructure.js';
import * as history from './sections/history.js';
import * as methodology from './sections/methodology.js';

const SECTIONS = { overview, geography, dynamics, tko, handling, fkko, infrastructure, history, methodology };
const ORDER = ['overview', 'geography', 'dynamics', 'tko', 'handling', 'fkko', 'infrastructure', 'history', 'methodology'];

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let d;
  try {
    const names = ['meta', 's1', 's2', 'fkko', 'osm', 'percapita'];
    const [ru, en, geo, ...rest] = await Promise.all([json('./i18n/ru.json'), json('./i18n/en.json'), json('../../assets/geo/ru-regions-ne10m.json'),
      ...names.map((n) => json(`./data/${n}.json`))]);
    d = { dicts: { ru, en }, geo, ...Object.fromEntries(names.map((n, i) => [n, rest[i]])) };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  echarts.registerMap('wr-ru', d.geo);
  const ids = d.meta.subjects.map((s) => s.id);
  const model = { ...d, ids, idx: Object.fromEntries(ids.map((u, i) => [u, i])), subj: Object.fromEntries(d.meta.subjects.map((s) => [s.id, s])),
    years: d.meta.years, laea: makeLaea({ lat0: 60, lon0: 100 }) };
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', year: String(model.years[model.years.length - 1]), gmetric: 'generated',
    gscale: 'log', topn: '10', subject: 'RU-KEM', dmetric: 'generated', tyear: String(model.years[model.years.length - 1]), tview: 'burial',
    hyear: String(model.years[model.years.length - 1]), fyear: String(model.years[model.years.length - 1]), fscale: 'log', ocat: 'all', omat: 'all', oreg: 'all' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(d.dicts, state.get('lang'));
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const ctx = { get i18n() { return i18n; }, state, model, host, name: (id) => (model.subj[id] ? model.subj[id][i18n.lang] : id) };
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
    if ('lang' in patch) i18n = new I18n(d.dicts, state.get('lang'));
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state };
}

main();
