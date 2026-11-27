// Section «Статусы публикации» (Stage 10b): the API field mapsPublishStatus as returned (never re-labelled), its
// distribution by country and by upload-year cohort SEPARATELY (no country × year table), by popularity band, and the
// observed association with shared coordinates. API status ≠ independently verified public accessibility.
import { h } from '../../../components/core.js';
import { card, chartBox, table } from './common.js';
import { CAT_COLORS, catSource, kpiBox, name } from './catcommon.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const St = model.catalog.statuses, M = model.catalog.meta;
  const asOf = i18n.t('as_of', { date: i18n.date(M.export_date) });
  const P = 'PUBLISHED', R = 'REJECTED_UNKNOWN';

  const stacked = (el, cats, items, aria, horizontal = false) => host.mount(el, (tk) => {
    const catAxis = { type: 'category', data: cats, axisLabel: { fontSize: 11, width: 140, overflow: 'truncate' } };
    const valAxis = { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } };
    return {
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => i18n.num(v) }, legend: { top: 0 },
      grid: { left: 8, right: 16, top: 36, bottom: 8, containLabel: true },
      xAxis: horizontal ? valAxis : catAxis, yAxis: horizontal ? catAxis : valAxis,
      series: [[P, CAT_COLORS.pub], [R, CAT_COLORS.rej]].map(([s, color]) => ({ name: s, type: 'bar', stack: 'st', itemStyle: { color }, data: items.map((x) => x[s] || 0) })),
    };
  }, { aria });

  const cohEl = chartBox();
  stacked(cohEl, St.by_cohort.map((x) => x.cohort), St.by_cohort, i18n.t('st_cohort_title'));
  const ctr = [...St.by_country].reverse();
  const ctrEl = chartBox('qs-chart--tall');
  stacked(ctrEl, ctr.map((c) => name(i18n, c)), ctr, i18n.t('st_country_title'), true);
  const bandEl = chartBox();
  stacked(bandEl, St.by_views_band.map((b) => b.band), St.by_views_band, i18n.t('st_band_title'));

  const sc = St.shared_coordinates;
  const scRows = [P, R].map((s) => [s, i18n.num(sc[s].n), i18n.num(sc[s].in_shared_coords), i18n.pct(sc[s].in_shared_coords / sc[s].n, 1)]);
  const pct = (s) => i18n.pct(St.total[s] / M.n, 1);

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'st-intro', html: i18n.t('st_intro') }),
    kpiBox(P, i18n.num(St.total[P]), `${pct(P)} · ${i18n.t('g_views')}: ${i18n.num(St.views[P])} · ${asOf}`, 'kpi-st-published', 'qs-col-6'),
    kpiBox(R, i18n.num(St.total[R]), `${pct(R)} · ${i18n.t('g_views')}: ${i18n.num(St.views[R])} · ${asOf}`, 'kpi-st-rejected', 'qs-col-6'),
    card({ title: i18n.t('st_def_title'), testid: 'st-def', body: h('div', { class: 'qs-prose', html: i18n.t('st_def_html') }) }),
    card({ title: i18n.t('st_cohort_title'), source: catSource(ctx), testid: 'st-cohort', cls: 'qs-col-6', body: cohEl, note: i18n.t('st_cohort_note') }),
    card({ title: i18n.t('st_band_title'), source: catSource(ctx), testid: 'st-band', cls: 'qs-col-6', body: bandEl, note: i18n.t('st_band_note') }),
    card({ title: i18n.t('st_country_title'), source: catSource(ctx), testid: 'st-country', body: ctrEl,
      note: i18n.t('st_country_note', { k: M.k, other: i18n.num(St.by_country_other.n) }) }),
    card({ title: i18n.t('st_shared_title'), source: catSource(ctx), testid: 'st-shared',
      body: table([i18n.t('col_status'), i18n.t('g_n'), i18n.t('st_in_shared'), i18n.t('g_share_n')], scRows, 'shared-table'),
      note: i18n.t('st_shared_note', { groups: i18n.num(St.shared_coordinates_groups), n: i18n.num(St.shared_coordinates_panoramas) }) }),
    card({ title: i18n.t('st_check_title'), testid: 'st-check', body: h('div', { class: 'qs-prose', html: i18n.t('st_check_html') }) })));
}
