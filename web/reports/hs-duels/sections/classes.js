// Section 2 — Classes and matchups (recorder's perspective only; special heroes kept apart from classes, E18).
import { h } from '../../../components/core.js';
import { sortableTable } from '../../../components/widgets.js';
import { card, chartBox, src, forest, wilsonItems, ent, isSpecial, sizeClass, wrText, PALETTE } from './common.js';

const order = (ctx, ids) => [...ids].sort((a, b) => (isSpecial(ctx, a) - isSpecial(ctx, b)) || ent(ctx, a).localeCompare(ent(ctx, b), ctx.i18n.locale));

export function render(main, ctx) {
  const { i18n, host, model } = ctx;
  const s = ctx.stats();
  const pct = (v) => i18n.pct(v, 0);
  const wr = s.kpi.winrate;

  const fEl = chartBox('', { 'data-testid': 'class-forest' });
  const hiddenNote = forest(ctx, fEl, wilsonItems(ctx, s.class_wr, (id) => ent(ctx, id), (id) => isSpecial(ctx, id)),
    { ref: wr ? wr[2] : null, refLabel: i18n.t('overall'), fmt: pct, aria: i18n.t('cl_forest_title') });

  // matchup heat map: rows = recorder's entity, columns = opponent entity
  const rowsIds = order(ctx, Object.keys(s.class_wr));
  const colIds = order(ctx, Object.keys(s.opponents));
  const shown = [], hidden = [];
  for (const [key, c] of Object.entries(s.matchups)) {
    const [a, b] = key.split('|');
    const y = rowsIds.indexOf(a), x = colIds.indexOf(b);
    if (x < 0 || y < 0) continue;
    (sizeClass(ctx, c[1]) === 'hidden' ? hidden : shown).push({ value: [x, y, sizeClass(ctx, c[1]) === 'hidden' ? 0 : c[2]], c });
  }
  const hm = chartBox('qs-chart--tall', { 'data-testid': 'matchup-heatmap', 'data-cells-shown': String(shown.length), 'data-cells-hidden': String(hidden.length) });
  host.mount(hm, (tk) => ({
    grid: { top: 10, bottom: 70, left: 8, right: 16, containLabel: true },
    tooltip: { formatter: (p) => {
      const c = p.data.c; const a = rowsIds[p.data.value[1]], b = colIds[p.data.value[0]];
      const head = `${ent(ctx, a)} → ${ent(ctx, b)}<br>`;
      if (sizeClass(ctx, c[1]) === 'hidden') return head + i18n.t('hidden_cell', { n: c[1], min: model.meta.thresholds.min_show });
      return head + `${i18n.pct(c[2], 1)} [${i18n.pct(c[3], 1)}; ${i18n.pct(c[4], 1)}]<br>${i18n.t('n_fights', { n: c[1] })}` +
        (sizeClass(ctx, c[1]) === 'small' ? `<br>${i18n.t('small_sample')}` : '');
    } },
    xAxis: { type: 'category', data: colIds.map((id) => ent(ctx, id)), name: i18n.t('opponent'), nameLocation: 'middle', nameGap: 56,
      axisLabel: { rotate: 45, fontSize: 10 }, splitArea: { show: false } },
    yAxis: { type: 'category', data: rowsIds.map((id) => ent(ctx, id)), name: i18n.t('recorder_class'), axisLabel: { fontSize: 10 } },
    visualMap: { seriesIndex: 0, min: 0.2, max: 0.8, calculable: false, orient: 'horizontal', left: 'center', bottom: 0, itemHeight: 120,
      inRange: { color: ['#b2182b', '#f7f7f7', '#2166ac'] }, text: ['80%', '20%'], textStyle: { color: tk.text2 } },
    series: [
      { type: 'heatmap', data: shown, label: { show: true, fontSize: 9, color: '#111',
        formatter: (p) => i18n.pct(p.data.c[2], 0) + (sizeClass(ctx, p.data.c[1]) === 'small' ? '*' : '') } },
      { type: 'heatmap', data: hidden, itemStyle: { color: tk.nodata }, label: { show: true, fontSize: 8, color: tk.text2, formatter: (p) => String(p.data.c[1]) } },
    ],
  }), { aria: i18n.t('cl_matchup_title') });

  // observed opponents (popularity within the recorder's matchmaking pool — not the global meta)
  const opp = Object.entries(s.opponents);
  const oTotal = opp.reduce((a, [, v]) => a + v, 0);
  const oEl = chartBox('', { 'data-testid': 'opponent-chart' });
  host.mount(oEl, (tk) => ({
    grid: { top: 16, bottom: 8 }, tooltip: { trigger: 'axis', valueFormatter: (v) => i18n.pct(v, 1) },
    xAxis: { type: 'category', data: opp.map(([id]) => ent(ctx, id)), axisLabel: { rotate: 45, fontSize: 10 } },
    yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [{ type: 'bar', name: i18n.t('share_of_opponents'), data: opp.map(([id, v]) => ({ value: v / oTotal, itemStyle: { color: isSpecial(ctx, id) ? PALETTE.special : tk.accent } })) }],
  }), { aria: i18n.t('cl_opp_title') });

  const rowsT = Object.entries(s.class_wr).map(([id, c]) => ({ id, name: ent(ctx, id), kind: i18n.t(isSpecial(ctx, id) ? 'kind_special' : 'kind_class'),
    runs: s.player_runs[id] || 0, fights: c[1], p: c[2], c }));
  const table = sortableTable({ i18n, testid: 'class-table', initialSort: { key: 'fights', dir: -1 }, rows: rowsT, columns: [
    { key: 'name', label: i18n.t('col_entity') }, { key: 'kind', label: i18n.t('col_kind'), cls: 'l' },
    { key: 'runs', label: i18n.t('col_runs'), fmt: (r) => i18n.num(r.runs) }, { key: 'fights', label: i18n.t('col_fights'), fmt: (r) => i18n.num(r.fights) },
    { key: 'p', label: i18n.t('col_wr_ci'), fmt: (r) => wrText(ctx, r.c), sortValue: (r) => (sizeClass(ctx, r.fights) === 'hidden' ? null : r.p) }] });

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', html: i18n.t('cl_intro') }),
    card({ title: i18n.t('cl_forest_title'), source: src(ctx, 'fights'), body: fEl, note: [hiddenNote, i18n.t('cl_forest_note')].filter(Boolean).join(' '), cls: 'qs-col-6', testid: 'cl-forest' }),
    card({ title: i18n.t('cl_opp_title'), source: src(ctx, 'opponents'), body: oEl, note: i18n.t('cl_opp_note'), cls: 'qs-col-6', testid: 'cl-opp' }),
    card({ title: i18n.t('cl_matchup_title'), source: src(ctx, 'opponents'), body: hm,
      note: i18n.t('cl_matchup_note', { shown: shown.length, hidden: hidden.length, min: model.meta.thresholds.min_show, solid: model.meta.thresholds.min_solid }), testid: 'cl-matchups' }),
    card({ title: i18n.t('cl_table_title'), source: src(ctx, 'fights'), body: table, testid: 'cl-table' })));
}
