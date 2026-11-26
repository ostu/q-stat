// Hearthstone Duels: a retrospective of recorded runs, 2021–2022 — application entry (static, no external requests).
import { h, I18n, UrlState, applyTheme, storedTheme, ChartHost } from '../../components/core.js';
import { shell, select } from '../../components/widgets.js';
import { runModel } from './sections/model.js';
import * as overview from './sections/overview.js';
import * as classes from './sections/classes.js';
import * as choices from './sections/choices.js';
import * as progress from './sections/progress.js';
import * as patches from './sections/patches.js';
import * as methodology from './sections/methodology.js';

const SECTIONS = { overview, classes, choices, progress, patches, methodology };
const ORDER = ['overview', 'classes', 'choices', 'progress', 'patches', 'methodology'];
const FILTERED = new Set(['overview', 'classes', 'choices', 'progress']);   // sections that follow the patch filter
const NON_STRUCTURAL = new Set(['p']);                                          // model slider: charts update in place

async function json(path) {
  const r = await fetch(path);
  if (!r.ok) throw new Error(`${path}: HTTP ${r.status}`);
  return r.json();
}

async function main() {
  const root = document.getElementById('app');
  let data;
  try {
    const [ru, en, meta, stats, patchesData, economy, quality] = await Promise.all([
      json('./i18n/ru.json'), json('./i18n/en.json'), json('./data/meta.json'), json('./data/stats.json'),
      json('./data/patches.json'), json('./data/economy.json'), json('./data/quality.json')]);
    data = { dicts: { ru, en }, meta, stats, patches: patchesData, economy, quality };
  } catch (e) {
    root.replaceChildren(h('div', { class: 'qs-error' }, 'Failed to load data: ' + e.message + '. Run start-report.cmd (a local web server is required).'));
    throw e;
  }
  const model = data;
  const navLang = (navigator.language || 'ru').toLowerCase().startsWith('ru') ? 'ru' : 'en';
  const state = new UrlState({ lang: navLang, theme: storedTheme() || 'system', patch: 'all', cls: '', pscope: 'all', p: '50' });
  applyTheme(state.get('theme'));
  const host = new ChartHost();
  let i18n = new I18n(data.dicts, state.get('lang'));
  let updaters = [];
  const section = () => (ORDER.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'overview');
  const patchKey = () => (state.get('patch') in model.stats ? state.get('patch') : 'all');
  const patchInfo = (key) => model.meta.patches.find((p) => p.key === key);
  const ctx = {
    get i18n() { return i18n; }, state, model, host,
    stats: () => model.stats[patchKey()],
    patchKey,
    patchLabel: () => (patchKey() === 'all' ? i18n.t('all_patches') : i18n.t('patch_n', { n: patchName(patchKey()) })),
    patchName,
    onUpdate: (fn) => updaters.push(fn),
  };
  function patchName(key) {
    const p = patchInfo(key);
    if (!p) return key;
    return p.num + (p.preview ? ' ' + i18n.t('preview_suffix') : '');
  }
  function filterBar(sec) {
    if (!FILTERED.has(sec)) {
      return h('div', { class: 'qs-info', 'data-testid': 'whole-period-note', style: { marginBottom: '12px' } }, i18n.t('filter_not_applied'));
    }
    const items = [['all', i18n.t('all_patches')], ...model.meta.patches.map((p) => [p.key,
      `${patchName(p.key)} · ${i18n.date(p.date)} · ${i18n.t('runs_short', { n: p.runs })}`])];
    return h('div', { class: 'qs-controls', 'data-testid': 'patch-filter' },
      select(items, patchKey(), (v) => state.set({ patch: v }), i18n.t('patch'), { 'data-testid': 'patch-select' }),
      patchKey() !== 'all' ? h('span', { class: 'qs-flag' }, i18n.t('patch_small_note')) : null);
  }
  function renderAll() {
    host.disposeWithin(root);
    updaters = [];
    document.documentElement.lang = i18n.lang;
    document.title = i18n.t('doc_title');
    const sec = section();
    const [d0, d1] = model.meta.period;
    // one inline block: the shared .qs-period is a flex row and would split bare text nodes into separate items
    const periodHtml = `<span>${i18n.t('period_banner', { from: i18n.date(d0), to: i18n.date(d1) })} ` +
      `<a href="#methodology" data-testid="period-info">${i18n.t('period_info_link')}</a></span>`;
    const head = shell({ i18n, title: i18n.t('report_title'), periodHtml, current: sec, themeMode: state.get('theme'),
      tabs: ORDER.map((id) => [id, i18n.t('tab_' + id)]), onLang: (l) => state.set({ lang: l }), onTheme: (m) => state.set({ theme: m }) });
    const main = h('main', { class: 'qs-main', id: 'main', 'data-section': sec });
    const footer = h('footer', { class: 'qs-footer', html: i18n.t('footer_sources') });
    root.replaceChildren(head, main, footer);
    main.append(filterBar(sec));
    SECTIONS[sec].render(main, ctx);
  }
  state.on((patch) => {
    if ('theme' in patch) { applyTheme(state.get('theme')); renderAll(); return; }
    if ('lang' in patch) i18n = new I18n(data.dicts, state.get('lang'));
    if (Object.keys(patch).every((k) => NON_STRUCTURAL.has(k))) { updaters.forEach((fn) => fn(patch)); return; }
    renderAll();
  });
  window.addEventListener('hashchange', () => { renderAll(); window.scrollTo(0, 0); });
  window.matchMedia?.('(prefers-color-scheme: dark)').addEventListener?.('change', () => { if (state.get('theme') === 'system') { applyTheme('system'); renderAll(); } });
  renderAll();
  document.body.setAttribute('data-ready', '1');
  window.__qstat = { model, state, runModel };
}

main();
