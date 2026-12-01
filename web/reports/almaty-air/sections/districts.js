// Section 3 — Districts: ranking by the mean and by winter pollution, percentiles of daily values, WHO exceedance,
// number of stations and coverage. Districts without enough coverage are listed separately, never ranked.
import { h } from '../../../components/core.js';
import { sortableTable } from '../../../components/widgets.js';
import { card, filters, metaLine, ug, pct, selectionNotes, binColor, seasonYears } from './common.js';
import { districtBars } from './overview.js';

export async function render(main, ctx) {
  const { i18n, meta } = ctx; const m = ctx.m;
  const grid = h('div', { class: 'qs-grid' });
  grid.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('ds_intro') }), filters(ctx, { district: false }));
  const note = selectionNotes(ctx); if (note) grid.append(note);
  // winter of the same year (December of the previous year + January–February)
  const wev = ctx.evalSel({ year: m.year, season: 'winter' });
  const wlabel = m.year === 'all' ? i18n.t('all_winters') : `${i18n.t('season_winter')} ${seasonYears('winter', m.year)}`;
  const rows = meta.districts.map((d) => {
    const e = m.ev.districts[d.id] || { comparable: false, stations: 0 };
    const w = wev.districts[d.id];
    return { id: d.id, name: d[i18n.lang], ...e, winter: w && w.comparable ? w.mean : null, winterComparable: !!(w && w.comparable),
      allStations: ctx.stations(m.net).filter((s) => s.district === d.id && m.ev.stations[s.key]?.n_days).length };
  });
  const ranked = rows.filter((r) => r.comparable);
  const rest = rows.filter((r) => !r.comparable);
  const cols = [
    { key: 'name', label: i18n.t('district'), cls: 'l', fmt: (r) => h('span', {}, h('span', { class: 'aq-dot', style: { background: binColor(r.mean) } }), r.name) },
    { key: 'mean', label: i18n.t('mean'), fmt: (r) => ug(i18n, r.mean) },
    { key: 'winter', label: wlabel, fmt: (r) => (r.winter == null ? '—' : ug(i18n, r.winter)) },
    { key: 'median', label: i18n.t('median'), fmt: (r) => ug(i18n, r.median) },
    { key: 'p90', label: i18n.t('p90'), fmt: (r) => ug(i18n, r.p90) },
    { key: 'p95', label: i18n.t('p95'), fmt: (r) => ug(i18n, r.p95) },
    { key: 'share_15', label: i18n.t('days_above_15'), fmt: (r) => pct(i18n, r.share_15) },
    { key: 'share_37.5', label: i18n.t('days_above_375'), fmt: (r) => pct(i18n, r['share_37.5']) },
    { key: 'stations', label: i18n.t('stations_comparable'), fmt: (r) => `${i18n.num(r.stations)} / ${i18n.num(r.allStations)}${r.stations === 1 ? ' ⚠' : ''}` },
    { key: 'coverage', label: i18n.t('coverage'), fmt: (r) => pct(i18n, r.coverage) },
  ];
  grid.append(card({ title: m.ev.descriptive ? i18n.t('ds_desc_title') : i18n.t('ds_table_title'), testid: 'ds-table', meta: metaLine(ctx, { unit: i18n.t('unit_ds_table'), note: m.ev.descriptive ? i18n.t('desc_short') : '' }),
    body: ranked.length ? sortableTable({ columns: cols, rows: ranked, initialSort: { key: 'mean', dir: 1 }, i18n, testid: 'district-table' })
      : h('p', { class: 'qs-card__sub' }, i18n.t('fd_no_districts')),
    note: i18n.t('ds_table_note') }));
  if (rest.length) {
    grid.append(card({ title: i18n.t('ds_rest_title'), testid: 'ds-rest', body: h('ul', { class: 'aq-list', 'data-testid': 'district-insufficient' },
      rest.map((r) => h('li', {}, `${r.name}: ${r.stations ? i18n.t('ds_rest_cov', { cov: pct(i18n, r.coverage), n: r.stations }) : i18n.t('ds_rest_none', { n: r.allStations })}`))),
      note: i18n.t('ds_rest_note') }));
  }
  grid.append(
    card({ title: i18n.t('ds_bar_mean'), cls: 'qs-col-6', testid: 'ds-bar-mean', meta: metaLine(ctx, { unit: i18n.t('unit_period_mean') }), body: districtBars(ctx, m.ev, { testid: 'ds-bars-mean' }) }),
    card({ title: i18n.t('ds_bar_winter', { w: wlabel }), cls: 'qs-col-6', testid: 'ds-bar-winter', meta: metaLine(ctx, { period: wlabel, unit: i18n.t('unit_period_mean') }),
      body: districtBars(ctx, wev, { testid: 'ds-bars-winter' }), note: i18n.t('ds_bar_winter_note') }),
    card({ title: i18n.t('ds_p95_title'), cls: 'qs-col-12', testid: 'ds-bar-p95', meta: metaLine(ctx, { unit: i18n.t('unit_daily_mean') }),
      body: districtBars(ctx, m.ev, { metric: 'p95', testid: 'ds-bars-p95' }), note: i18n.t('ds_p95_note') }));
  main.append(grid);
}
