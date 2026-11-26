// Section 5 — Data & Methodology (DM-1 sources, DM-2 definitions, DM-3 quality, DM-4 recovered, DM-6 history, DM-7 data).
import { h } from '../../../components/core.js';
import { sortableTable } from '../../../components/widgets.js';
import { card, chartBox, weekAxis } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const q = model.quality; const meta = model.meta;
  const nameOf = (id) => (model.unitById[id] ? ctx.name(model.unitById[id]) : id);

  // DM-1 sources
  const srcRows = meta.sources.map((s) => ({ ...s, _short: s.sha256.slice(0, 12) + '…' }));
  const srcTable = sortableTable({ i18n, rows: srcRows, initialSort: { key: 'title', dir: 1 }, testid: 'sources-table', columns: [
    { key: 'title', label: i18n.t('src_title'), cls: 'l', fmt: (r) => h('a', { href: r.url, rel: 'noopener', target: '_blank' }, r.title) },
    { key: 'version', label: i18n.t('src_version'), cls: 'l', fmt: (r) => (r.version.length > 20 ? r.version.slice(0, 7) : r.version) },
    { key: '_short', label: 'SHA-256', cls: 'l', fmt: (r) => h('code', { title: r.sha256 }, r._short) },
    { key: 'license', label: i18n.t('src_license'), cls: 'l', fmt: (r) => h('span', { style: { whiteSpace: 'normal' } }, r.license) },
    { key: 'publish_raw', label: i18n.t('src_raw'), fmt: (r) => (r.publish_raw ? i18n.t('yes') : i18n.t('no_derived')) },
  ] });
  const attributions = h('ul', {}, [...new Set(meta.sources.map((s) => s.attribution))].map((a) => h('li', {}, a)));

  // DM-3 corrections chart
  const corrEl = chartBox();
  const corrOption = (tk) => {
    const top = q.negative_cases.most_frequent.slice(0, 15);
    const dmap = Object.fromEntries(q.negative_deaths.most_frequent);
    return {
      legend: { top: 0 }, grid: { top: 36 }, tooltip: { trigger: 'axis' },
      xAxis: { type: 'value' }, yAxis: { type: 'category', inverse: true, data: top.map(([id]) => nameOf(id)) },
      series: [{ name: i18n.t('neg_days_cases'), type: 'bar', data: top.map(([, n]) => n), itemStyle: { color: tk.accent } },
        { name: i18n.t('neg_days_deaths'), type: 'bar', data: top.map(([id]) => dmap[id] || 0), itemStyle: { color: tk.danger } }],
    };
  };
  const largest = sortableTable({ i18n, testid: 'corrections-table', rows: [...q.negative_cases.largest.slice(0, 10).map((r) => ({ ...r, kind: 'cases' })), ...q.negative_deaths.largest.slice(0, 10).map((r) => ({ ...r, kind: 'deaths' }))],
    initialSort: { key: 'value', dir: 1 }, columns: [
      { key: 'unit', label: i18n.t('col_country'), cls: 'l', fmt: (r) => nameOf(r.unit), sortValue: (r) => nameOf(r.unit) },
      { key: 'kind', label: i18n.t('metric'), cls: 'l', fmt: (r) => i18n.t(r.kind) },
      { key: 'date', label: i18n.t('date'), cls: 'l', fmt: (r) => i18n.date(r.date) },
      { key: 'value', label: i18n.t('correction'), fmt: (r) => i18n.num(r.value) },
      { key: 'share_of_cum', label: i18n.t('share_of_cum'), fmt: (r) => i18n.pct(r.share_of_cum, 2) },
    ] });
  const rev = q.revisions;
  const revTable = h('table', { class: 'qs-table', 'data-testid': 'revisions-table' },
    h('thead', {}, h('tr', {}, [i18n.t('rev_version'), i18n.t('metric'), i18n.t('rev_changed'), i18n.t('rev_then'), i18n.t('rev_final')].map((t, i) => h('th', { class: i < 2 ? 'l' : '' }, t)))),
    h('tbody', {}, Object.entries(rev).flatMap(([tag, kinds]) => Object.entries(kinds).map(([k, r]) => h('tr', {},
      h('td', { class: 'l' }, i18n.date(tag)), h('td', { class: 'l' }, i18n.t(k === 'confirmed' ? 'cases' : 'deaths')),
      h('td', {}, i18n.pct(r.share_changed, 1)), h('td', {}, i18n.num(r.global_then)), h('td', {}, i18n.num(r.global_final) + ` (${r.rel_diff >= 0 ? '+' : ''}${i18n.pct(r.rel_diff, 1)})`))))));
  const who = q.who;
  const whoTable = h('table', { class: 'qs-table', 'data-testid': 'who-table' },
    h('thead', {}, h('tr', {}, [i18n.t('date'), i18n.t('who_deaths'), i18n.t('jhu_deaths'), i18n.t('ratio'), i18n.t('who_cases_ratio')].map((t, i) => h('th', { class: i ? '' : 'l' }, t)))),
    h('tbody', {}, who.checks.map((c) => h('tr', {}, h('td', { class: 'l' }, i18n.date(c.date)), h('td', {}, i18n.num(c.who_deaths)), h('td', {}, i18n.num(c.jhu_deaths)),
      h('td', {}, i18n.num(c.deaths_ratio, 3)), h('td', {}, i18n.num(c.cases_ratio, 3))))));
  const stale = model.countries.filter((u) => u.flags?.stale_since_deaths || u.flags?.stale_since_cases)
    .map((u) => `${ctx.name(u)} (${i18n.date(u.flags.stale_since_deaths || u.flags.stale_since_cases)})`);

  // DM-4 recovered coverage
  const recEl = chartBox();
  const recOption = (tk) => ({
    legend: { top: 0 }, grid: { top: 40 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('no_data') : i18n.num(v, 1)) },
    xAxis: weekAxis(ctx), yAxis: [{ type: 'value', name: '%', max: 100 }, { type: 'value', name: i18n.t('us_recovered_axis'), axisLabel: { formatter: (v) => i18n.compact(v) }, splitLine: { show: false } }],
    series: [{ name: i18n.t('rec_cov_series'), type: 'line', showSymbol: false, data: model.global.recovered_coverage.map((v) => (v == null ? null : v * 100)), itemStyle: { color: tk.accent }, areaStyle: { opacity: 0.12 } },
      { name: i18n.t('us_recovered_series'), type: 'line', yAxisIndex: 1, showSymbol: false, data: model.global.us_recovered, itemStyle: { color: tk.danger }, lineStyle: { type: 'dashed' } }],
  });

  const p = meta.params;
  const rob = q.peaks_robustness;
  const fixes = i18n.t('fixes_list');
  main.append(h('div', { class: 'qs-grid' },
    card({ title: i18n.t('dm_scope_title'), body: h('div', { class: 'qs-prose', html: i18n.t('dm_scope', { start: i18n.date(meta.period.start), end: i18n.date(meta.period.end), stop: i18n.date(meta.period.collection_stopped) }) }), testid: 'dm-scope' }),
    card({ title: i18n.t('dm1_title'), sub: i18n.t('dm1_sub'), body: h('div', {}, srcTable, h('h3', { class: 'qs-card__title', style: { marginTop: '12px' } }, i18n.t('attribution')), attributions), testid: 'dm-1' }),
    card({ title: i18n.t('dm2_title'), body: h('div', { class: 'qs-prose', html: i18n.t('dm2_body', {
      cfr_min: i18n.num(p.cfr_min_cum_cases), lag_den: i18n.num(p.cfr_lag_min_denom), win: p.cfr_window_weeks, lag: p.cfr_lag_weeks,
      sm: p.peaks.smooth, rh: i18n.pct(p.peaks.min_rel_height, 0), rp: i18n.pct(p.peaks.min_rel_prominence, 0), dist: p.peaks.min_distance, mabs: p.peaks.min_abs,
      rob_n: rob.units_tested, rob_neg: i18n.pct(rob.share_stable_negative_correction, 0), rob_bi: i18n.pct(rob.share_stable_biweekly, 0),
      min_pop: i18n.num(meta.rank_min_pop) }) }), testid: 'dm-2' }),
    card({ title: i18n.t('dm_geo_title'), body: h('div', { class: 'qs-prose', html: i18n.t('dm_geo', { unmapped: meta.map.unmapped_features.join(', ') }) }), testid: 'dm-geo' }),
    card({ title: i18n.t('dm3_title'), sub: i18n.t('dm3_sub', { n: q.negative_cases.total_negative_days, m: q.negative_deaths.total_negative_days }), cls: 'qs-col-6', body: corrEl, testid: 'dm-3' }),
    card({ title: i18n.t('dm3b_title'), cls: 'qs-col-6', body: largest, testid: 'dm-3b' }),
    card({ title: i18n.t('dm3c_title'), sub: i18n.t('dm3c_sub'), cls: 'qs-col-6', body: h('div', { class: 'qs-table-wrap' }, revTable), note: i18n.t('dm3c_note'), testid: 'dm-3c' }),
    card({ title: i18n.t('dm3d_title'), sub: i18n.t('dm3d_sub'), cls: 'qs-col-6', body: h('div', { class: 'qs-table-wrap' }, whoTable),
      note: i18n.t('dm3d_note', { n: who.n_units_ge_1000_deaths, list: who.outliers_gt_5pct.map(([id, r]) => `${nameOf(id)} ${r == null ? '—' : i18n.num(r, 2)}`).join(', ') }), testid: 'dm-3d' }),
    card({ title: i18n.t('dm3e_title'), body: h('p', { class: 'qs-card__sub' }, stale.join('; ')), testid: 'dm-3e' }),
    card({ title: i18n.t('dm4_title'), sub: i18n.t('dm4_sub'), body: h('div', {}, h('div', { class: 'qs-prose', html: i18n.t('dm4_body') }), recEl), testid: 'dm-4' }),
    card({ title: i18n.t('dm6_title'), body: h('div', { class: 'qs-prose', html: i18n.t('dm6_body') + fixes }), testid: 'dm-6' }),
    card({ title: i18n.t('dm7_title'), body: h('div', { class: 'qs-prose' }, h('p', {}, i18n.t('dm7_body')),
      h('ul', {}, ['meta.json', 'units.json', 'weekly.json', 'global.json', 'excess.json', 'quality.json', 'manifest.json'].map((f) => h('li', {}, h('a', { href: './data/' + f, download: f }, f))))), testid: 'dm-7' })));
  host.mount(corrEl, corrOption, { aria: i18n.t('dm3_title') });
  host.mount(recEl, recOption, { aria: i18n.t('dm4_title') });
}
