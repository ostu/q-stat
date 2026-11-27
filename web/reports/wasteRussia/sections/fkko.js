// Section 6 — Structure by ФККО (2-ТП section I «по видам отходов ФККО», Russia as a whole — no regional detail exists).
// Rows are non-overlapping entries (sum of rows = source total each year), so blocks and types are sums of rows by code
// prefix without parent/child double counting. Hazard class describes properties, mass describes quantity — no weights.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, metaLine, table, kpi, mt, pct, C, yearItems, yearsLabel , LEG, GRID_L } from './common.js';

const BLOCKS = ['1', '2', '3', '4', '6', '7', '8', '9'];
const PAL = ['#999933', '#8c564b', '#1f5fbf', '#e69f00', '#d55e00', '#009e73', '#7e57c2', '#56b4e9'];

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const F = model.fkko;
  const ys = model.years.map(String);
  const Y = ys.includes(state.get('fyear')) ? state.get('fyear') : ys[ys.length - 1];
  const log = state.get('fscale') !== 'linear';
  const D = F.years[Y];
  const tot = D.total_source.generated;
  const bname = (b) => (F.names[b] || b).replace(/\s*\(.*$/, '');
  const short = (s) => (s.length > 34 ? s.slice(0, 33) + '…' : s);
  const m = (unit, lim) => metaLine(i18n, { period: Y, source: i18n.t('src_fkko'), unit, category: i18n.t('cat_all'), limit: lim });

  const clsKeys = ['1', '2', '3', '4', '5', 'na'].filter((k) => D.hazard_class[k] != null);
  const clEl = chartBox();
  host.mount(clEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${i18n.num(p.value, 0)} ${i18n.t('u_t')}</b> (${pct(i18n, p.value / tot, 4)})` },
    grid: { left: 8, right: 16, top: 24, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: clsKeys.map((k) => (k === 'na' ? i18n.t('class_na') : i18n.t('class_n', { c: 'I II III IV V'.split(' ')[Number(k) - 1] }))) },
    yAxis: { type: log ? 'log' : 'value', min: log ? 1 : 0, name: i18n.t(log ? 'u_t_log' : 'u_t'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', data: clsKeys.map((k, i) => ({ value: D.hazard_class[k], itemStyle: { color: C.cls[k === 'na' ? 5 : i] } })),
      label: { show: true, position: 'top', color: tk.text2, fontSize: 10, formatter: (p) => pct(i18n, p.value / tot, p.value / tot < 0.001 ? 4 : 1) } }],
  }), { aria: i18n.t('fk_class_title') });

  const blEl = chartBox('qs-chart--tall');
  const blocks = BLOCKS.filter((b) => D.block[b] != null).sort((a, b) => D.block[b] - D.block[a]);
  host.mount(blEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => `${p.name}: <b>${mt(i18n, p.value, 1)} ${i18n.t('u_mt')}</b>` },
    grid: { left: 8, right: 70, top: 8, bottom: 8, containLabel: true },
    xAxis: { type: log ? 'log' : 'value', min: log ? 1e5 : 0, axisLabel: { formatter: (v) => i18n.num(v / 1e6, v < 1e6 ? 1 : 0) } },
    yAxis: { type: 'category', inverse: true, data: blocks.map((b) => `${b} · ${bname(b)}`), axisLabel: { width: 230, overflow: 'truncate' } },
    series: [{ type: 'bar', itemStyle: { color: C.all }, data: blocks.map((b) => D.block[b]), label: { show: true, position: 'right', color: tk.text2, formatter: (p) => pct(i18n, p.value / tot, 1) } }],
  }), { aria: i18n.t('fk_block_title') });

  const cuEl = chartBox();
  host.mount(cuEl, () => ({
    tooltip: { trigger: 'axis', formatter: (p) => `${i18n.t('fk_cum_n', { n: p[0].axisValue })}: <b>${pct(i18n, p[0].value, 1)}</b>` },
    grid: { left: 8, right: 16, top: 24, bottom: 24, containLabel: true },
    xAxis: { type: 'category', data: D.top_cum_share.map((_, i) => String(i + 1)), name: i18n.t('fk_cum_x'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
    series: [{ type: 'line', symbol: 'none', areaStyle: { opacity: 0.15 }, itemStyle: { color: C.all }, data: D.top_cum_share }],
  }), { aria: i18n.t('fk_cum_title') });

  const dyEl = chartBox('qs-chart--tall');
  host.mount(dyEl, () => ({
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${i18n.num(v / 1e6, 1)} ${i18n.t('u_mt')}`) }, legend: LEG,
    grid: GRID_L(96),
    xAxis: { type: 'category', data: ys }, yAxis: { type: 'log', name: i18n.t('u_mt_log'), axisLabel: { formatter: (v) => i18n.num(v / 1e6, v < 1e6 ? 1 : 0) } },
    series: BLOCKS.map((b, i) => ({ type: 'line', name: `${b} · ${short(bname(b))}`, itemStyle: { color: PAL[i] }, data: ys.map((y) => F.years[y].block[b] || null) })),
  }), { aria: i18n.t('fk_dyn_title') });

  const topRows = D.top.map((t, i) => [String(i + 1), { t: t.code.replace(/^(\d)(\d{2})(\d{3})(\d{2})(\d{2})(\d)$/, '$1 $2 $3 $4 $5 $6'), l: true }, { t: t.name, l: true },
    t.classes.length ? t.classes.map((c) => 'I II III IV V'.split(' ')[c - 1]).join(', ') : '—', mt(i18n, t.generated, 2), pct(i18n, t.generated / tot, 2)]);
  const dynCodes = Object.keys(F.top_dynamics);
  const dynRows = dynCodes.map((c) => [{ t: (D.top.find((t) => t.code === c) || F.years[ys[ys.length - 1]].top.find((t) => t.code === c) || {}).name || c, l: true },
    ...F.top_dynamics[c].map((v) => mt(i18n, v, 1))]);

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'fk-intro', html: i18n.t('fk_intro') }),
    h('div', { class: 'qs-card qs-col-12 qs-controls' },
      select(yearItems(model), Y, (v) => state.set({ fyear: v }), i18n.t('f_year'), { 'data-testid': 'f-fyear' }),
      h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_scale')), segmented([['log', i18n.t('scale_log')], ['linear', i18n.t('scale_linear')]], log ? 'log' : 'linear', (v) => state.set({ fscale: v }), i18n.t('f_scale')))),
    kpi(i18n.t('k_fk_mining'), pct(i18n, D.block['2'] / tot, 1), i18n.t('k_fk_mining_meta', { y: Y }), 'kpi-fk-mining'),
    kpi(i18n.t('k_fk_top10'), pct(i18n, D.top_cum_share[9], 1), i18n.t('k_fk_top10_meta'), 'kpi-fk-top10'),
    kpi(i18n.t('k_fk_codes'), i18n.num(D.codes_with_generation), i18n.t('k_fk_codes_meta', { n: i18n.num(D.codes), r: i18n.num(D.rows) }), 'kpi-fk-codes'),
    kpi(i18n.t('k_fk_haz'), pct(i18n, ['1', '2', '3', '4'].reduce((a, k) => a + (D.hazard_class[k] || 0), 0) / tot, 2), i18n.t('k_fk_haz_meta'), 'kpi-fk-haz'),
    card({ title: i18n.t('fk_class_title'), meta: m(i18n.t(log ? 'u_t_log' : 'u_t'), i18n.t('lim_harm')), cls: 'qs-col-6', testid: 'fk-class', body: clEl,
      note: i18n.t(Y === '2019' ? 'fk_class_note_2019' : 'fk_class_note') }),
    card({ title: i18n.t('fk_block_title'), meta: m(i18n.t(log ? 'u_mt_log' : 'u_mt'), i18n.t('lim_mass')), cls: 'qs-col-6', testid: 'fk-block', body: blEl, note: i18n.t('fk_block_note') }),
    card({ title: i18n.t('fk_cum_title'), meta: m('%', i18n.t('lim_codes')), cls: 'qs-col-5', testid: 'fk-cum', body: cuEl, note: i18n.t('fk_cum_note') }),
    card({ title: i18n.t('fk_dyn_title'), cls: 'qs-col-7', testid: 'fk-dyn', body: dyEl,
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_fkko'), unit: i18n.t('u_mt_log'), category: i18n.t('cat_all'), limit: i18n.t('lim_form2019') }), note: i18n.t('fk_dyn_note') }),
    card({ title: i18n.t('fk_top_title'), meta: m(`${i18n.t('u_mt')}; %`, i18n.t('lim_codes')), testid: 'fk-top-card', body: h('div', { class: 'wr-scroll' },
      table(['#', { t: i18n.t('col_code'), l: true }, { t: i18n.t('col_waste'), l: true }, i18n.t('col_class'), i18n.t('u_mt'), i18n.t('col_share')], topRows, 'fkko-top')),
      note: i18n.t('fk_top_note', { rep: i18n.num(D.repeated_rows), grp: i18n.num(D.group_code_rows) }) }),
    card({ title: i18n.t('fk_topdyn_title'), testid: 'fk-topdyn', body: h('div', { class: 'wr-scroll' },
      table([{ t: i18n.t('col_waste'), l: true }, ...ys], dynRows, 'fkko-topdyn')),
      meta: metaLine(i18n, { period: yearsLabel(model), source: i18n.t('src_fkko'), unit: i18n.t('u_mt'), category: i18n.t('cat_all'), limit: i18n.t('lim_codes') }),
      note: i18n.t('fk_topdyn_note') })));
}
