// Country card (drawer) — available from all sections.
import { h } from '../../../components/core.js';
import { drawer } from '../../../components/widgets.js';
import { chartBox, weekAxis, flagList } from './common.js';

let current = null;

export function openCard(ctx, id) {
  const { i18n, model, host, state } = ctx;
  const u = model.unitById[id];
  if (!u) { state.set({ card: '' }, { silent: true }); return; }
  if (current) { current.close(); current = null; }
  const s = model.series(id);
  const ex = model.excess[id];
  const pop = u.pop?.['2020'];
  const last = model.W - 1;
  const dl = h('dl', { class: 'qs-dl' },
    h('dt', {}, i18n.t('source_unit')), h('dd', {}, `${u.en}${u.type === 'special' ? ' · ' + i18n.t('special_unit') : ''}`),
    h('dt', {}, i18n.t('col_region')), h('dd', {}, ctx.regionName(u.region)),
    h('dt', {}, i18n.t('composition')), h('dd', {}, u.members.length > 1 ? i18n.t('composition_multi', { n: u.members.length, list: u.members.join(', ') }) : (u.members[0] || '—')),
    h('dt', {}, i18n.t('population_2020')), h('dd', {}, pop ? i18n.num(pop) : i18n.t('na')),
    h('dt', {}, i18n.t('col_cases')), h('dd', {}, `${i18n.num(s.cc[last])}${pop ? ` · ${i18n.num(s.cc[last] / pop * 1e5, 0)} ${i18n.t('u_per100k_short')}` : ''}`),
    h('dt', {}, i18n.t('col_deaths')), h('dd', {}, `${i18n.num(s.cd[last])}${pop ? ` · ${i18n.num(s.cd[last] / pop * 1e6, 0)} ${i18n.t('u_per1m_short')}` : ''}`),
    h('dt', {}, i18n.t('col_cfr')), h('dd', {}, u.cfr_naive == null ? i18n.t('na') : i18n.pct(u.cfr_naive, 2)),
    h('dt', {}, i18n.t('auto_peaks')), h('dd', {}, u.peaks?.length ? u.peaks.map((p) => i18n.week(p)).join('; ') : i18n.t('none')),
    ex ? h('dt', {}, i18n.t('mo1_y')) : null, ex ? h('dd', {}, `${i18n.num(ex.cum_excess_per_1m, 0)} (${i18n.t('mo1_window', { end: i18n.date(ex.window_end), unit: i18n.t('tu_' + ex.time_unit) })})`) : null,
  );
  const flags = flagList(ctx, u);
  const chartEl = chartBox('qs-chart');
  const body = h('div', {},
    h('p', { class: 'qs-card__sub' }, i18n.t('card_period', { start: i18n.date(model.meta.period.start), end: i18n.date(model.meta.period.end) })),
    dl,
    h('h3', { class: 'qs-card__title', style: { margin: '14px 0 6px' } }, i18n.t('card_chart_title')), chartEl,
    h('h3', { class: 'qs-card__title', style: { margin: '14px 0 6px' } }, i18n.t('quality_flags')),
    flags.length ? h('ul', {}, flags.map((f) => h('li', {}, f))) : h('p', { class: 'qs-card__sub' }, i18n.t('no_flags')),
    h('p', { class: 'qs-card__note' }, i18n.t('names_note')));
  current = drawer({ title: ctx.name(u), body, i18n, onClose: () => { host.disposeWithin(current?.panel || document.createElement('div')); current = null; state.set({ card: '' }, { silent: true }); } });
  if (u.type === 'country') {
    host.mount(chartEl, (tk) => ({
      legend: { top: 0 }, grid: { top: 64 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('na') : i18n.num(v, 2)) },
      xAxis: weekAxis(ctx), yAxis: [{ type: 'value', name: i18n.t('u_deaths_pm') }, { type: 'value', name: i18n.t('u_cases_pk'), splitLine: { show: false } }],
      series: [
        { name: i18n.t('deaths_pm_w'), type: 'line', showSymbol: false, data: s.id, itemStyle: { color: tk.danger },
          markPoint: { symbol: 'triangle', symbolRotate: 180, symbolSize: 9, label: { show: false }, data: (u.peaks || []).map((p) => ({ coord: [p, s.id[model.meta.weeks.indexOf(p)]] })) } },
        { name: i18n.t('cases_pk_w'), type: 'line', yAxisIndex: 1, showSymbol: false, data: s.ic, itemStyle: { color: tk.accent }, lineStyle: { width: 1, opacity: 0.7 } },
      ],
    }), { aria: i18n.t('card_chart_title') });
  } else {
    chartEl.replaceWith(h('p', { class: 'qs-card__sub' }, i18n.t('special_no_rates')));
  }
}
