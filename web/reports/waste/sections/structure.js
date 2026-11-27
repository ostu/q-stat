// Section 4 — Structure and hazard classes (scheme 2019, table 4.1, 2017, tonnes, all waste of the krai). Absolute
// values and shares by class, the largest ФККО codes and concentration. Mass is not a measure of harm; no weights are
// assigned to hazard classes.
import { h } from '../../../components/core.js';
import { segmented } from '../../../components/widgets.js';
import { card, chartBox, table, metaLine, schemeSrc, C, pct, kpi } from './common.js';

const ROMAN = { 1: 'I', 2: 'II', 3: 'III', 4: 'IV', 5: 'V' };

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const Z = model.hist.hazard;
  const measure = state.get('hmeasure') === 'stock_start' ? 'stock_start' : 'generated';
  const log = state.get('hscale') !== 'linear';
  const tot = Z.total[measure];
  const cls = [1, 2, 3, 4, 5];
  const m = metaLine(i18n, { period: measure === 'generated' ? i18n.t('p_2017_gen') : i18n.t('p_2017_stock'), source: schemeSrc(i18n, '4.1', '54–145'), unit: i18n.t('u_t'), category: i18n.t('cat_all') });

  const cEl = chartBox();
  host.mount(cEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => `${i18n.num(v, 3)} ${i18n.t('u_t')}` },
    grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
    xAxis: { type: 'category', data: cls.map((k) => i18n.t('class_n', { c: ROMAN[k] })) },
    yAxis: { type: log ? 'log' : 'value', min: log ? 1 : 0, name: i18n.t('u_t'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ type: 'bar', data: cls.map((k, i) => ({ value: Z.classes[k][measure], itemStyle: { color: C.cls[i] } })),
      label: { show: true, position: 'top', fontSize: 10, formatter: (p) => i18n.pct(p.value / tot, p.value / tot < 0.001 ? 4 : 2) } }],
  }), { aria: i18n.t('st_class_title') });

  const clsRows = cls.map((k) => [i18n.t('class_n', { c: ROMAN[k] }), i18n.num(Z.classes[k].generated, 3), pct(i18n, Z.classes[k].generated / Z.total.generated, 4),
    i18n.num(Z.classes[k].stock_start, 3), pct(i18n, Z.classes[k].stock_start / Z.total.stock_start, 4), i18n.num(Z.classes[k].n_codes)]);
  clsRows.push([i18n.t('total'), i18n.num(Z.total.generated, 3), '100%', i18n.num(Z.total.stock_start, 3), '100%', i18n.num(Z.n_rows)]);
  const top = [...Z.rows_top].sort((a, b) => b[measure] - a[measure]).slice(0, 25);
  const topRows = top.map((r, i) => [String(i + 1), { t: r.name, l: true }, r.fkko || '—', r.hazard_class ? ROMAN[r.hazard_class] : '—', i18n.num(r[measure], 3), pct(i18n, r[measure] / tot, 2)]);
  const cc = Z.concentration;

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'st-intro', html: i18n.t('st_intro') }),
    h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
      h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_measure')), segmented([['generated', i18n.t('m_generated')], ['stock_start', i18n.t('m_stock')]], measure, (v) => state.set({ hmeasure: v }), i18n.t('f_measure'))),
      h('label', { class: 'qs-field' }, h('span', {}, i18n.t('f_scale')), segmented([['log', i18n.t('scale_log')], ['linear', i18n.t('scale_linear')]], log ? 'log' : 'linear', (v) => state.set({ hscale: v }), i18n.t('f_scale')))),
    kpi(i18n.t('k_top1'), pct(i18n, cc.top1, 1), i18n.t('k_top1_meta'), 'kpi-top1', 'qs-col-4'),
    kpi(i18n.t('k_top10'), pct(i18n, cc.top10, 1), i18n.t('k_top10_meta'), 'kpi-top10', 'qs-col-4'),
    kpi(i18n.t('k_codes'), i18n.num(cc.codes_with_generation), i18n.t('k_codes_meta', { n: i18n.num(Z.n_rows) }), 'kpi-codes', 'qs-col-4'),
    card({ title: i18n.t('st_class_title'), meta: m, cls: 'qs-col-6', testid: 'st-class', body: cEl, note: i18n.t('st_class_note') }),
    card({ title: i18n.t('st_class_table_title'), meta: metaLine(i18n, { period: '2017', source: schemeSrc(i18n, '4.1', '54–145'), unit: i18n.t('u_t'), category: i18n.t('cat_all') }),
      cls: 'qs-col-6', testid: 'st-class-table', body: table([i18n.t('col_class'), i18n.t('m_generated'), i18n.t('col_share'), i18n.t('m_stock'), i18n.t('col_share'), i18n.t('col_codes')], clsRows, 'class-table'),
      note: i18n.t('st_class_table_note') }),
    card({ title: i18n.t('st_top_title'), meta: m, testid: 'st-top', body: h('div', { class: 'ws-scroll' },
      table(['#', { t: i18n.t('col_waste'), l: true }, i18n.t('col_fkko'), i18n.t('col_class'), i18n.t('u_t'), i18n.t('col_share')], topRows, 'top-fkko')), note: i18n.t('st_top_note') }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'st-harm', html: i18n.t('st_harm') })));
}
