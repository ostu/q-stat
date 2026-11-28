// Q-Stat reusable widgets: shell, segmented toggle, select, week slider, country picker, sortable table, drawer.
import { h, clear } from './core.js';

/** Links to the Q-Stat site, written by the site build into <script type="application/json" id="qs-site">.
 *  Absent when a report is opened from web/ with start-report.cmd. */
export function siteLinks() {
  const el = document.getElementById('qs-site');
  if (!el) return null;
  try { return JSON.parse(el.textContent); } catch (e) { return null; }
}

function siteBar(site, lang) {
  const L = site.labels[lang] || site.labels.ru;
  const items = [h('a', { href: site.home[lang], 'data-testid': 'site-home' }, '← ' + L.home),
    h('a', { href: site.studies[lang], 'data-testid': 'site-studies' }, L.studies)];
  for (const a of site.articles || []) {
    const t = a[lang] || a.ru;
    items.push(h('a', { href: t.url, 'data-testid': 'site-article', hreflang: a[lang] ? lang : 'ru' }, `${L.article}: ${t.title} (${a.year})`));
  }
  return h('nav', { class: 'qs-sitebar', 'aria-label': L.nav }, items);
}

export function shell({ i18n, title, periodHtml, tabs, current, onLang, onTheme, themeMode }) {
  const toggle = (items, value, onChange, label) => h('div', { class: 'qs-toggle', role: 'group', 'aria-label': label },
    items.map(([v, text]) => h('button', { type: 'button', 'aria-pressed': String(v === value), 'data-value': v, onclick: () => onChange(v) }, text)));
  const site = siteLinks();
  return h('header', { class: 'qs-header' },
    site ? siteBar(site, i18n.lang) : null,
    h('div', { class: 'qs-header__row' },
      h('a', { class: 'qs-logo', href: site ? site.home[i18n.lang] : '../../index.html', title: 'Q-Stat', 'aria-label': 'Q-Stat' }, 'Q'),
      h('div', { class: 'qs-brand' }, h('span', { class: 'qs-brand__name' }, 'Q-Stat'), h('span', { class: 'qs-brand__title' }, title)),
      h('div', { class: 'qs-header__spacer' }),
      toggle([['ru', 'RU'], ['en', 'EN']], i18n.lang, onLang, i18n.t('language')),
      toggle([['light', '☀'], ['dark', '☾'], ['system', 'A']], themeMode, onTheme, i18n.t('theme'))),
    h('div', { class: 'qs-period', html: periodHtml }),
    h('nav', { class: 'qs-tabs', 'aria-label': i18n.t('sections') },
      tabs.map(([id, text]) => h('a', { href: `#${id}`, 'data-section': id, 'aria-current': id === current ? 'page' : null }, text))));
}

export function segmented(items, value, onChange, label) {
  return h('div', { class: 'qs-toggle', role: 'group', 'aria-label': label },
    items.map(([v, text]) => h('button', { type: 'button', 'aria-pressed': String(String(v) === String(value)), 'data-value': v, onclick: () => onChange(v) }, text)));
}

export function select(items, value, onChange, label, attrs = {}) {
  const s = h('select', { 'aria-label': label, ...attrs, onchange: (e) => onChange(e.target.value) },
    items.map(([v, text]) => h('option', { value: v, selected: String(v) === String(value) }, text)));
  return h('label', { class: 'qs-field' }, label ? h('span', {}, label) : null, s);
}

export function checkbox(checked, onChange, label, attrs = {}) {
  return h('label', { class: 'qs-field' }, h('input', { type: 'checkbox', checked, ...attrs, onchange: (e) => onChange(e.target.checked) }), label);
}

/** Week slider with "whole period" option and play button. value: index or '' (whole period). */
export function weekSlider({ weeks, value, onChange, i18n, allowAll = true }) {
  const idx = value === '' || value == null ? weeks.length - 1 : Number(value);
  const label = h('span', { class: 'qs-slider__label', 'aria-live': 'polite' });
  const range = h('input', { type: 'range', min: 0, max: weeks.length - 1, step: 1, value: idx, 'aria-label': i18n.t('week'), 'data-testid': 'week-range' });
  const allBtn = allowAll ? h('button', { type: 'button', class: 'qs-btn', 'aria-pressed': String(value === '' || value == null) }, i18n.t('whole_period')) : null;
  let timer = null;
  const play = h('button', { type: 'button', class: 'qs-btn', 'aria-label': i18n.t('play') }, '▶');
  const setLabel = () => { label.textContent = (allowAll && (value === '' || value == null)) ? i18n.t('whole_period_label') : i18n.week(weeks[Number(range.value)]); };
  setLabel();
  range.addEventListener('input', () => { value = String(range.value); setLabel(); });
  range.addEventListener('change', () => onChange(String(range.value)));
  if (allBtn) allBtn.addEventListener('click', () => { value = ''; range.value = weeks.length - 1; setLabel(); onChange(''); });
  play.addEventListener('click', () => {
    if (timer) { clearInterval(timer); timer = null; play.textContent = '▶'; return; }
    play.textContent = '❚❚';
    let i = (value === '' || value == null || Number(range.value) >= weeks.length - 1) ? 0 : Number(range.value);
    timer = setInterval(() => {
      if (!range.isConnected || i >= weeks.length) { clearInterval(timer); timer = null; play.textContent = '▶'; return; }
      range.value = i; value = String(i); setLabel(); onChange(String(i), { animate: true }); i += 2;
    }, 350);
  });
  return h('div', { class: 'qs-slider' }, play, range, label, allBtn);
}

/** Multi-select of units with search (datalist) and removable chips. */
export function unitPicker({ units, selected, onChange, i18n, max = 8, nameOf }) {
  const listId = 'qs-units-' + Math.random().toString(36).slice(2);
  const input = h('input', { type: 'text', list: listId, placeholder: i18n.t('add_country'), 'aria-label': i18n.t('add_country'), 'data-testid': 'unit-picker' });
  const dl = h('datalist', { id: listId }, units.map((u) => h('option', { value: nameOf(u) })));
  const chips = h('div', { class: 'qs-chips' });
  const render = () => {
    clear(chips);
    selected.forEach((id) => {
      const u = units.find((x) => x.id === id); if (!u) return;
      chips.append(h('span', { class: 'qs-chip' }, nameOf(u), h('button', { type: 'button', 'aria-label': i18n.t('remove') + ' ' + nameOf(u), onclick: () => { selected = selected.filter((x) => x !== id); onChange(selected); } }, '×')));
    });
  };
  input.addEventListener('change', () => {
    const u = units.find((x) => nameOf(x).toLowerCase() === input.value.trim().toLowerCase());
    input.value = '';
    if (!u || selected.includes(u.id)) return;
    selected = [...selected, u.id].slice(-max);
    onChange(selected);
  });
  render();
  return h('div', { class: 'qs-controls', style: { marginBottom: '6px' } }, h('label', { class: 'qs-field' }, input, dl), chips);
}

/** Sortable table. columns: [{key, label, fmt, cls, sortValue}] */
export function sortableTable({ columns, rows, onRowClick, initialSort, i18n, testid }) {
  let sortKey = initialSort?.key ?? columns[0].key, dir = initialSort?.dir ?? -1;
  const tbody = h('tbody');
  const ths = columns.map((c) => h('th', { class: c.cls || '', scope: 'col', tabindex: 0, 'aria-sort': 'none' }, c.label));
  const draw = () => {
    const col = columns.find((c) => c.key === sortKey);
    const val = (r) => (col.sortValue ? col.sortValue(r) : r[col.key]);
    const sorted = [...rows].sort((a, b) => {
      const va = val(a), vb = val(b);
      if (va == null && vb == null) return 0; if (va == null) return 1; if (vb == null) return -1;
      return (typeof va === 'string' ? va.localeCompare(vb, i18n.locale) : va - vb) * dir;
    });
    clear(tbody);
    for (const r of sorted) {
      tbody.append(h('tr', { tabindex: 0, onclick: () => onRowClick?.(r), onkeydown: (e) => { if (e.key === 'Enter') onRowClick?.(r); } },
        columns.map((c) => { const v = c.fmt ? c.fmt(r) : r[c.key]; return h('td', { class: c.cls || '' }, v instanceof Node ? v : (v == null ? h('span', { class: 'qs-na' }, i18n.t('na')) : v)); })));
    }
    ths.forEach((th, i) => th.setAttribute('aria-sort', columns[i].key === sortKey ? (dir > 0 ? 'ascending' : 'descending') : 'none'));
  };
  ths.forEach((th, i) => {
    const act = () => { const k = columns[i].key; if (k === sortKey) dir = -dir; else { sortKey = k; dir = -1; } draw(); };
    th.addEventListener('click', act); th.addEventListener('keydown', (e) => { if (e.key === 'Enter') act(); });
  });
  draw();
  return h('div', { class: 'qs-table-wrap' }, h('table', { class: 'qs-table', 'data-testid': testid || null }, h('thead', {}, h('tr', {}, ths)), tbody));
}

export function drawer({ title, body, onClose, i18n }) {
  const close = () => { back.remove(); panel.remove(); document.removeEventListener('keydown', esc); onClose?.(); };
  const esc = (e) => { if (e.key === 'Escape') close(); };
  const back = h('div', { class: 'qs-drawer-backdrop', onclick: close });
  const panel = h('aside', { class: 'qs-drawer', role: 'dialog', 'aria-modal': 'true', 'aria-label': title, 'data-testid': 'country-card' },
    h('div', { class: 'qs-drawer__head' }, h('h2', {}, title), h('div', { class: 'qs-header__spacer' }),
      h('button', { type: 'button', class: 'qs-btn', onclick: close, 'aria-label': i18n.t('close') }, '✕')),
    body);
  document.addEventListener('keydown', esc);
  document.body.append(back, panel);
  panel.querySelector('button')?.focus();
  return { close, panel };
}
