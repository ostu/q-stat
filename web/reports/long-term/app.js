// «Долгострои Владивостока: семь лет спустя» — application entry (static; no backend; no external requests).
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell } from '../../components/widgets.js';
import * as overview from './sections/overview.js';
import * as map from './sections/map.js';
import * as timeline from './sections/timeline.js';
import * as developers from './sections/developers.js';
import * as methodology from './sections/methodology.js';
import { openCard } from './sections/card.js';

const SECTIONS = { overview, map, timeline, developers, methodology };
const ORDER = ['overview', 'map', 'timeline', 'developers', 'methodology'];
const NON_STRUCTURAL = new Set(['card', 'theme']);

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, objects, evidence, extras, basemap] = await Promise.all([
      json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'), json('./data/objects.json'),
      json('./data/evidence.json'), json('./data/extras.json'), json('../../assets/geo/vladivostok-osm.json')]);
    data = { dicts: { ru, en }, meta, objects, evidence, extras, basemap };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const model = {
    ...data,
    byId: Object.fromEntries(data.objects.map((o) => [o.id, o])),
    evById: Object.fromEntries(data.evidence.map((e) => [e.ev_id, e])),
  };
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', status: 'all', dev: 'all', year: 'all',
    group: 'all', evkind: 'all', card: '' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(data.dicts, state.get('lang'));
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const ctx = {
    get i18n() { return i18n; }, state, model, host,
    name: (o) => (i18n.lang === 'ru' ? `${o.complex}${o.house ? ', ' + o.house : ''}` : `${o.complex_en}${o.house ? ', ' + o.house.replace('д. ', 'bldg ') : ''}`),
    openCard: (id) => state.set({ card: id }),
  };
  function renderAll() {
    host.disposeWithin(root);
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const periodHtml = i18n.t('period_banner', { snapshot: i18n.date(data.meta.snapshot), published: i18n.date(data.meta.published_2019) })
      + ` <a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
    root.replaceChildren(head, main, footer);
    SECTIONS[sec].render(main, ctx);
    if (state.get('card')) openCard(ctx, state.get('card'));
  }
  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(data.dicts, state.get('lang'));
    if ('card' in patch && Object.keys(patch).length === 1) { if (patch.card) openCard(ctx, patch.card); return; }
    if (Object.keys(patch).every((k) => NON_STRUCTURAL.has(k))) { host.renderAll(); return; }
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state };
}

main();
