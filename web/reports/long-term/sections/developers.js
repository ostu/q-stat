// Section 4 — Developers: composition of the historical sample by developer and status. Not a reliability rating:
// the sample contains only delayed buildings, not the developers' whole portfolios.
import { h } from '../../../components/core.js';
import { card, chartBox, STATUSES, STATUS_COLOR, filterObjects, table, statusBadge } from './common.js';
import { filters } from './map.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const list = filterObjects(ctx);
  const N = model.meta.cohort_n;
  const devs = [...new Set(list.map((o) => o.developer))];
  const byDev = devs.map((d) => ({ d, objs: list.filter((o) => o.developer === d) })).sort((a, b) => b.objs.length - a.objs.length || a.d.localeCompare(b.d, 'ru'));
  const present = STATUSES.filter((s) => list.some((o) => o.status === s));

  const el = h('div', { class: 'qs-chart', style: { height: `${Math.max(240, byDev.length * 26 + 80)}px` } });
  if (byDev.length) host.mount(el, (tk) => ({
    legend: { top: 0 }, grid: { top: 36, left: 8, right: 24, bottom: 8, containLabel: true },
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'value', minInterval: 1, name: i18n.t('buildings') },
    yAxis: { type: 'category', inverse: true, data: byDev.map((x) => x.d), axisLabel: { width: 260, overflow: 'truncate', fontSize: 11 } },
    series: present.map((s) => ({ name: i18n.t('st_' + s), type: 'bar', stack: 'd', itemStyle: { color: STATUS_COLOR[s] },
      data: byDev.map((x) => x.objs.filter((o) => o.status === s).length || null) })),
  }), { aria: i18n.t('dv_title') });

  const rows = byDev.map((x) => [{ t: x.d, l: true }, { t: i18n.t('dev_' + x.objs[0].developer_type), l: true }, x.objs.length,
    { node: h('span', {}, x.objs.map((o) => h('a', { href: 'javascript:void 0', class: 'ltc-chip', onclick: () => ctx.openCard(o.id), title: o.id },
      statusBadge(i18n, o.status), ' ', ctx.name(o)))) }]);
  main.append(h('div', { class: 'qs-grid' }, filters(ctx),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'dv-not-rating', html: i18n.t('dv_not_rating') }),
    card({ title: i18n.t('dv_title'), sub: i18n.t('shown_n', { n: list.length, of: N }), source: i18n.t('src_journal', { date: i18n.date(model.meta.snapshot) }),
      body: byDev.length ? el : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')), testid: 'dv-1', note: i18n.t('dv_note') }),
    card({ title: i18n.t('dv_table_title'), source: i18n.t('src_cohort'), testid: 'dv-2',
      body: table([i18n.t('col_developer'), i18n.t('developer_type'), i18n.t('buildings'), { t: i18n.t('col_objects'), l: true }], rows, 'developers-table') })));
}
