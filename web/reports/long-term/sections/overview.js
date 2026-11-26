// Section 1 — Overview: study history, the 2019 cohort, status distribution (denominator always shown), main results.
import { h } from '../../../components/core.js';
import { card, chartBox, STATUSES, STATUS_COLOR, nOf, YEAR_BUCKETS, yearBucket } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const M = model.meta, O = model.objects, N = M.cohort_n;
  const c = M.status_counts;
  const kpi = (key, n, testid) => h('div', { class: 'qs-card qs-col-2 qs-kpi ltc-kpi', 'data-testid': testid, style: { borderTop: `4px solid ${STATUS_COLOR[key] || 'var(--qs-accent)'}` } },
    h('span', { class: 'qs-kpi__label' }, key === 'cohort' ? i18n.t('kpi_cohort') : i18n.t('st_' + key)),
    h('span', { class: 'qs-kpi__value' }, i18n.num(n)),
    h('span', { class: 'qs-kpi__meta' }, key === 'cohort' ? i18n.t('kpi_cohort_meta', { date: i18n.date(M.published_2019) }) : nOf(i18n, n, N)));

  // status distribution: one 100% bar, denominator = whole cohort (unknown is never dropped)
  const distEl = chartBox('qs-chart--sm');
  host.mount(distEl, (tk) => ({
    grid: { left: 8, right: 8, top: 34, bottom: 8, containLabel: false }, legend: { top: 0 },
    tooltip: { trigger: 'item', formatter: (p) => `${p.seriesName}: ${nOf(i18n, p.value, N)}` },
    xAxis: { type: 'value', max: N, show: false }, yAxis: { type: 'category', data: [''], show: false },
    series: STATUSES.filter((s) => c[s]).map((s) => ({ name: i18n.t('st_' + s), type: 'bar', stack: 'all', barWidth: 34,
      itemStyle: { color: STATUS_COLOR[s] }, label: { show: true, color: '#fff', formatter: (p) => (p.value >= 2 ? String(p.value) : '') }, data: [c[s]] })),
  }), { aria: i18n.t('ov_dist_title') });

  // status by original-deadline period
  const byEl = chartBox();
  host.mount(byEl, (tk) => ({
    legend: { top: 0, type: 'plain' }, grid: { top: 70 }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
    xAxis: { type: 'category', data: YEAR_BUCKETS, name: i18n.t('orig_deadline_year'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value', minInterval: 1 },
    series: STATUSES.filter((s) => c[s]).map((s) => ({ name: i18n.t('st_' + s), type: 'bar', stack: 'y', itemStyle: { color: STATUS_COLOR[s] },
      data: YEAR_BUCKETS.map((b) => O.filter((o) => o.status === s && yearBucket(o.deadline_orig) === b).length) })),
  }), { aria: i18n.t('ov_by_year_title') });

  // key results computed from the data
  const comm = O.filter((o) => o.status === 'commissioned');
  const del = comm.map((o) => o.metrics.commission_delay_m).filter(Boolean);
  const loM = del.length ? Math.min(...del.map((x) => x[0])) : null, hiM = del.length ? Math.max(...del.map((x) => x[1])) : null;
  const pub = O.map((o) => o.metrics.delay_at_publication_m).sort((a, b) => a - b);
  const med = pub.length ? (pub[Math.floor((pub.length - 1) / 2)] + pub[Math.ceil((pub.length - 1) / 2)]) / 2 : null;
  const results = [
    i18n.t('res_cohort', { n: N, date: i18n.date(M.published_2019), med: i18n.num(med, 0) }),
    i18n.t('res_commissioned', { n: c.commissioned, of: N, lo: i18n.num(loM / 12, 1), hi: i18n.num(hiM / 12, 1) }),
    c.group_partial ? i18n.t('res_group', { n: c.group_partial }) : null,
    (c.not_commissioned || c.compensation) ? i18n.t('res_not_done', { n: c.not_commissioned, comp: c.compensation }) : null,
    i18n.t('res_unknown', { n: c.unknown, of: N }),
  ].filter(Boolean);

  const history = [
    ['2019-02', i18n.t('hist_feb')], [M.published_2019, i18n.t('hist_pub')], ['2026-09-01', i18n.t('hist_vl_closed')], [M.snapshot, i18n.t('hist_snapshot')],
  ];
  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }),
    kpi('cohort', N, 'kpi-cohort'), ...['commissioned', 'group_partial', 'compensation', 'not_commissioned', 'unknown']
      .filter((s) => c[s] || s === 'unknown' || s === 'commissioned').map((s) => kpi(s, c[s] || 0, 'kpi-' + s)),
    card({ title: i18n.t('ov_dist_title'), sub: i18n.t('denominator', { n: N }), source: i18n.t('src_journal', { date: i18n.date(M.snapshot) }), body: distEl, testid: 'ov-dist',
      note: i18n.t('ov_dist_note') }),
    card({ title: i18n.t('ov_results_title'), cls: 'qs-col-6', testid: 'ov-results', body: h('ul', { class: 'ltc-list' }, results.map((r) => h('li', { html: r }))) }),
    card({ title: i18n.t('ov_by_year_title'), sub: i18n.t('buildings'), source: i18n.t('src_journal', { date: i18n.date(M.snapshot) }), cls: 'qs-col-6', body: byEl, testid: 'ov-by-year',
      note: i18n.t('ov_by_year_note') }),
    card({ title: i18n.t('ov_history_title'), testid: 'ov-history',
      body: h('ol', { class: 'ltc-history' }, history.map(([dte, txt]) => h('li', {}, h('b', {}, dte.length === 7 ? dte : i18n.date(dte)), ' — ', h('span', { html: txt })))) })));
}
