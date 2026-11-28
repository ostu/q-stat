// Q-Stat shared UI core: DOM helper, i18n + formatting, URL state, theme tokens, ECharts host.
// Plain ES module, no build step. Requires the global `echarts` (vendored) for ChartHost.

export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2).toLowerCase(), v);
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const c of children.flat(Infinity)) {
    if (c == null || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }

// ---------------------------------------------------------------- i18n
export class I18n {
  constructor(dicts, lang) { this.dicts = dicts; this.lang = dicts[lang] ? lang : 'ru'; }
  t(key, vars) {
    let s = this.dicts[this.lang]?.[key] ?? this.dicts.ru?.[key] ?? key;
    if (vars) for (const [k, v] of Object.entries(vars)) s = s.split(`{${k}}`).join(String(v));
    return s;
  }
  get locale() { return this.lang === 'ru' ? 'ru-RU' : 'en-GB'; }
  num(v, digits = 0) {
    if (v == null || Number.isNaN(v)) return this.t('na');
    return new Intl.NumberFormat(this.locale, { maximumFractionDigits: digits, minimumFractionDigits: digits }).format(v);
  }
  compact(v, digits = 1) {
    if (v == null || Number.isNaN(v)) return this.t('na');
    const a = Math.abs(v);
    if (a < 10000) return this.num(v, 0);
    const units = this.lang === 'ru' ? [[1e9, ' млрд'], [1e6, ' млн'], [1e3, ' тыс.']] : [[1e9, 'B'], [1e6, 'M'], [1e3, 'K']];
    for (const [d, s] of units) if (a >= d) return this.num(v / d, a / d >= 100 ? Math.max(0, digits - 1) : digits) + s;
    return this.num(v, 0);
  }
  pct(v, digits = 1) { return v == null ? this.t('na') : this.num(v * 100, digits) + '%'; }
  date(iso, opts = { day: '2-digit', month: '2-digit', year: 'numeric' }) {
    if (!iso) return this.t('na');
    const [y, m, d] = iso.split('-').map(Number);
    return new Intl.DateTimeFormat(this.locale, { ...opts, timeZone: 'UTC' }).format(new Date(Date.UTC(y, m - 1, d)));
  }
  week(iso) { return this.t('week_of', { date: this.date(iso) }); }
  monthYear(iso) { return this.date(iso, { month: 'short', year: 'numeric' }); }
}

// ---------------------------------------------------------------- URL state
export class UrlState {
  constructor(defaults) {
    this.defaults = defaults; this.listeners = [];
    const p = new URLSearchParams(location.search);
    this.values = { ...defaults };
    // language chosen on the Q-Stat site or in another report (shared key, like 'qstat-theme')
    if ('lang' in defaults && !p.has('lang')) { const l = storedLang(); if (l) this.values.lang = l; }
    for (const k of Object.keys(defaults)) if (p.has(k)) this.values[k] = p.get(k);
  }
  get(k) { return this.values[k]; }
  set(patch, { silent = false } = {}) {
    Object.assign(this.values, patch);
    if ('lang' in patch) storeLang(patch.lang);
    const p = new URLSearchParams();
    for (const [k, v] of Object.entries(this.values)) if (v !== '' && v != null && String(v) !== String(this.defaults[k])) p.set(k, v);
    const qs = p.toString();
    history.replaceState(null, '', location.pathname + (qs ? '?' + qs : '') + location.hash);
    if (!silent) this.listeners.forEach((fn) => fn(patch));
  }
  on(fn) { this.listeners.push(fn); }
}

// ---------------------------------------------------------------- language (shared with the site)
export function storedLang() {
  try { const l = localStorage.getItem('qstat-lang'); return l === 'ru' || l === 'en' ? l : null; } catch (e) { return null; }
}
export function storeLang(l) { try { if (l === 'ru' || l === 'en') localStorage.setItem('qstat-lang', l); } catch (e) { /* storage may be unavailable */ } }

// ---------------------------------------------------------------- theme
export function resolveTheme(mode) {
  if (mode === 'light' || mode === 'dark') return mode;
  return window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}
export function applyTheme(mode) {
  document.documentElement.setAttribute('data-theme', resolveTheme(mode));
  try { localStorage.setItem('qstat-theme', mode); } catch (e) { /* storage may be unavailable */ }
}
export function storedTheme() { try { return localStorage.getItem('qstat-theme'); } catch (e) { return null; } }
export function tokens() {
  const cs = getComputedStyle(document.documentElement);
  const v = (n) => cs.getPropertyValue(n).trim();
  return {
    text: v('--qs-text'), text2: v('--qs-text-2'), muted: v('--qs-muted'), surface: v('--qs-surface'), border: v('--qs-border'),
    grid: v('--qs-grid'), axis: v('--qs-axis'), accent: v('--qs-accent'), nodata: v('--qs-nodata'), danger: v('--qs-danger'),
    font: v('--qs-font'),
    seq: [0, 1, 2, 3, 4, 5, 6].map((i) => v(`--qs-seq-${i}`)),
    region: { 'Africa': v('--qs-r-africa'), 'Asia': v('--qs-r-asia'), 'Europe': v('--qs-r-europe'),
      'Latin America and the Caribbean': v('--qs-r-latam'), 'Northern America': v('--qs-r-namerica'),
      'Oceania': v('--qs-r-oceania'), 'Special': v('--qs-r-special') },
  };
}
export function baseOption(tk) {
  return {
    backgroundColor: 'transparent', animationDuration: 300,
    textStyle: { fontFamily: tk.font, color: tk.text },
    tooltip: { backgroundColor: tk.surface, borderColor: tk.border, textStyle: { color: tk.text, fontSize: 12 }, confine: true },
    grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
  };
}
// axis styling is applied only to axes the chart declares (maps / pies must not get cartesian axes)
export function styleAxes(opt, tk) {
  const axis = { axisLine: { lineStyle: { color: tk.axis } }, axisLabel: { color: tk.text2 }, splitLine: { lineStyle: { color: tk.grid } },
    axisTick: { lineStyle: { color: tk.axis } }, nameTextStyle: { color: tk.muted, align: 'left' } };
  for (const k of ['xAxis', 'yAxis']) {
    if (!opt[k]) continue;
    opt[k] = Array.isArray(opt[k]) ? opt[k].map((a) => merge(axis, a)) : merge(axis, opt[k]);
  }
  if (opt.legend) opt.legend = merge({ textStyle: { color: tk.text2 }, type: 'scroll', pageTextStyle: { color: tk.text2 } }, opt.legend);
  return opt;
}
// deep merge for plain objects (arrays replaced)
export function merge(a, b) {
  if (Array.isArray(b) || typeof b !== 'object' || b === null) return b;
  const out = { ...(a && typeof a === 'object' && !Array.isArray(a) ? a : {}) };
  for (const [k, v] of Object.entries(b)) out[k] = merge(out[k], v);
  return out;
}

// ---------------------------------------------------------------- charts
export class ChartHost {
  constructor() { this.items = new Set(); this.ro = new ResizeObserver((es) => es.forEach((e) => e.target.__qsChart?.resize())); }
  mount(el, build, { aria } = {}) {
    const chart = echarts.init(el, null, { renderer: 'canvas' });
    el.__qsChart = chart;
    el.setAttribute('role', 'img');
    const item = { el, chart, build, aria };
    this.items.add(item);
    this.ro.observe(el);
    this.render(item);
    return item;
  }
  // First render replaces the option; state updates (e.g. week slider / play) merge into it, so unchanged
  // elements (bars, annotation lines) stay in place instead of being re-created and re-animated.
  render(item, { update = false } = {}) {
    const tk = tokens();
    const opt = styleAxes(item.build(tk), tk);
    const base = baseOption(tk);
    if (!opt.xAxis && !opt.yAxis) delete base.grid;
    item.chart.setOption(merge(base, opt), { notMerge: !update });
    const label = typeof item.aria === 'function' ? item.aria() : item.aria;
    if (label) item.el.setAttribute('aria-label', label);
  }
  renderAll() { for (const it of this.items) if (it.el.isConnected) this.render(it, { update: true }); else this.drop(it); }
  // Stage 20c (O-1 / S20B-01): a progressive canvas paint can leave a continuation queued with
  // requestAnimationFrame; ECharts runs it only while the painter's redraw id is unchanged. dispose() empties the
  // painter but keeps that id, so the queued frame used to read the released layers ('layerStack' of null).
  // The id is invalidated before dispose (ECharts' own check then skips the frame) and the disposed painter's
  // paint entry becomes a no-op, so no queued frame can touch a released chart.
  drop(it) {
    this.ro.unobserve(it.el);
    if (it.el.__qsChart === it.chart) it.el.__qsChart = null;
    const zr = it.chart.isDisposed() ? null : it.chart.getZr();
    const painter = zr && zr.painter;
    if (painter) painter._redrawId = NaN;
    if (!it.chart.isDisposed()) it.chart.dispose();
    if (painter && typeof painter._paintList === 'function') painter._paintList = () => {};
    this.items.delete(it);
  }
  disposeWithin(root) { for (const it of [...this.items]) if (root.contains(it.el) || !it.el.isConnected) this.drop(it); }
}

export function downloadCsv(filename, header, rows) {
  const esc = (v) => (v == null ? '' : /[",\n;]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));
  const text = '﻿' + [header, ...rows].map((r) => r.map(esc).join(',')).join('\n');
  const a = h('a', { href: URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' })), download: filename });
  document.body.append(a); a.click(); a.remove();
}
