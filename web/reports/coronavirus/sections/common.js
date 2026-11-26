// Shared helpers for the coronavirus sections.
import { h } from '../../../components/core.js';

export const REGIONS = ['Africa', 'Asia', 'Europe', 'Latin America and the Caribbean', 'Northern America', 'Oceania'];

export function card({ title, sub, tools, body, note, cls = 'qs-col-12', testid }) {
  return h('section', { class: `qs-card ${cls}`, 'data-testid': testid || null },
    h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, title), sub ? h('span', { class: 'qs-card__sub' }, sub) : null,
      tools ? h('div', { class: 'qs-card__tools' }, tools) : null),
    body, note ? h('div', { class: 'qs-card__note', html: note }) : null);
}

export function chartBox(cls = '') { return h('div', { class: `qs-chart ${cls}` }); }

export function weekAxis(ctx, extra = {}) {
  const { i18n, model } = ctx;
  return {
    type: 'category', data: model.meta.weeks, boundaryGap: true,
    axisLabel: { formatter: (v) => i18n.monthYear(v), hideOverlap: true },
    ...extra,
  };
}

/** markLine items for annotated dates + optional selected week. */
export function annotationLines(ctx, tk, selected) {
  const { i18n, model } = ctx;
  const data = model.meta.annotations.map((a) => ({
    xAxis: model.meta.weeks[model.weekOf(a.date)],
    label: { formatter: i18n.t(a.key), color: tk.text2, fontSize: 10, position: 'insideEndTop' },
    lineStyle: { color: tk.axis, type: 'dashed' },
  }));
  if (selected != null) data.push({ xAxis: model.meta.weeks[selected], label: { show: false }, lineStyle: { color: tk.accent, width: 2, type: 'solid' } });
  // dates of the annotations never change → no enter/update animation (they must not "run" during play)
  return { symbol: 'none', silent: true, animation: false, data };
}

export function filteredUnits(ctx, { rankOnly = true } = {}) {
  const { state, model } = ctx;
  const region = state.get('region');
  const popOnly = state.get('pop') === '1';
  return model.countries.filter((u) => (region === 'all' || u.region === region) && (!rankOnly || !popOnly || u.rankable));
}

export function regionControl(ctx, select) {
  const { i18n, state } = ctx;
  return select([['all', i18n.t('all_regions')], ...REGIONS.map((r) => [r, i18n.t('region_' + r)])], state.get('region'),
    (v) => state.set({ region: v }), i18n.t('region'), { 'data-testid': 'region-select' });
}

export function popControl(ctx, checkbox) {
  const { i18n, state } = ctx;
  return checkbox(state.get('pop') === '1', (c) => state.set({ pop: c ? '1' : '0' }), i18n.t('pop_threshold'), { 'data-testid': 'pop-toggle' });
}

export function flagList(ctx, u) {
  const { i18n } = ctx; const f = u.flags || {};
  const out = [];
  if (f.stale_since_deaths) out.push(i18n.t('flag_stale_deaths', { date: i18n.date(f.stale_since_deaths) }));
  if (f.stale_since_cases) out.push(i18n.t('flag_stale_cases', { date: i18n.date(f.stale_since_cases) }));
  if (f.negative_days_cases || f.negative_days_deaths) out.push(i18n.t('flag_negative', { c: f.negative_days_cases, d: f.negative_days_deaths }));
  if (f.irregular_reporting_2022 != null && f.irregular_reporting_2022 > 0.6) out.push(i18n.t('flag_irregular', { share: i18n.pct(f.irregular_reporting_2022, 0) }));
  if (f.who_deaths_ratio != null && Math.abs(f.who_deaths_ratio - 1) > 0.05) out.push(i18n.t('flag_who', { r: i18n.num(f.who_deaths_ratio, 2) }));
  if (f.revision_share_deaths_2021_08_09 != null && f.revision_share_deaths_2021_08_09 > 0.1) out.push(i18n.t('flag_revised', { share: i18n.pct(f.revision_share_deaths_2021_08_09, 0) }));
  return out;
}

export function quantileBreaks(values, k = 6) {
  const v = values.filter((x) => x != null && Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return [];
  const out = [];
  for (let i = 1; i < k; i++) out.push(v[Math.floor((v.length - 1) * i / k)]);
  return [...new Set(out)];
}
