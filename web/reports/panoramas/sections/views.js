// Section 2 — View dynamics: observed snapshots (points) vs connecting lines; intervals between snapshots and the
// AVERAGE daily growth within each interval (drawn as a horizontal segment spanning the interval — not daily data);
// long gaps, precision changes, negative corrections, observation density and year-over-year changes.
import { h } from '../../../components/core.js';
import { card, chartBox, t, filters, inPeriod, overlaps, table, timeAxis, COLORS } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host, state } = ctx;
  const M = model.meta, Hs = model.history;
  const key = state.get('counter') === 'Photos_views' ? 'Photos_views' : 'Panoramas_views';
  const obs = Hs.obs[key].filter((o) => inPeriod(ctx, o[0]));
  const ivs = Hs.intervals[key].filter((iv) => overlaps(ctx, iv.from, iv.to));
  const prec = M.precision[key];
  const kind = (iv) => (iv.negative ? 'negative' : iv.rounded ? 'rounded' : iv.long_gap ? 'gap' : 'obs');

  // 1. observations
  const obsEl = chartBox('qs-chart--tall');
  if (obs.length) host.mount(obsEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => `${i18n.date(new Date(p.value[0]).toISOString().slice(0, 10))}<br><b>${i18n.num(p.value[1])}</b>${p.data?.r > 1 ? '<br>' + i18n.t('rounded_to', { u: i18n.num(p.data.r) }) : ''}` },
    legend: { top: 0, data: [i18n.t('leg_exact'), i18n.t('leg_rounded'), i18n.t('line_not_data')] }, grid: { top: 36 },
    xAxis: timeAxis(i18n), yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [
      { type: 'line', name: i18n.t('line_not_data'), showSymbol: false, silent: true, lineStyle: { type: 'dashed', width: 1, color: tk.axis }, data: obs.map((o) => [t(o[0]), o[1]]), tooltip: { show: false } },
      { type: 'scatter', name: i18n.t('leg_exact'), symbolSize: 5, itemStyle: { color: COLORS.obs }, data: obs.filter((o) => o[2] === 1).map((o) => ({ value: [t(o[0]), o[1]], r: 1 })) },
      { type: 'scatter', name: i18n.t('leg_rounded'), symbolSize: 6, itemStyle: { color: 'transparent', borderColor: COLORS.rounded, borderWidth: 1.5 },
        data: obs.filter((o) => o[2] > 1).map((o) => ({ value: [t(o[0]), o[1]], r: o[2] })) },
    ],
  }), { aria: i18n.t('vw1_title') });

  // 2. average growth per day within each interval (segments)
  const rateEl = chartBox('qs-chart--tall');
  if (ivs.length) host.mount(rateEl, (tk) => ({
    tooltip: { trigger: 'item', formatter: (p) => { const iv = ivs[p.dataIndex]; return `${i18n.date(iv.from)} → ${i18n.date(iv.to)} (${i18n.t('n_days', { n: iv.days })})<br>`
      + `${i18n.t('delta')}: <b>${i18n.num(iv.delta)}</b><br>${i18n.t('avg_per_day')}: <b>${i18n.num(iv.per_day, 0)}</b>`
      + (iv.rounded ? `<br>± ${i18n.num(iv.per_day_uncertainty, 0)} ${i18n.t('per_day_round_unc')}` : '') + (iv.long_gap ? `<br>${i18n.t('long_gap_tip')}` : '') + (iv.negative ? `<br>${i18n.t('negative_tip')}` : ''); } },
    grid: { top: 16 }, xAxis: timeAxis(i18n), yAxis: { type: 'value', name: i18n.t('avg_per_day'), axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{
      type: 'custom', data: ivs.map((iv) => [t(iv.from), t(iv.to), iv.per_day, iv.per_day_uncertainty]), animation: false,
      encode: { x: [0, 1], y: 2 },   // dims 0–1 = interval on the time axis, dim 2 = average per day
      renderItem: (params, api) => {
        const iv = ivs[params.dataIndex];
        const a = api.coord([api.value(0), api.value(2)]), b = api.coord([api.value(1), api.value(2)]);
        const col = COLORS[kind(iv)];
        const kids = [{ type: 'line', shape: { x1: a[0], y1: a[1], x2: Math.max(b[0], a[0] + 1), y2: b[1] }, style: { stroke: col, lineWidth: iv.long_gap ? 2 : 3, opacity: iv.long_gap ? 0.55 : 1, lineDash: iv.long_gap ? [5, 3] : null } }];
        if (api.value(3) > 0) {
          const hi = api.coord([(api.value(0) + api.value(1)) / 2, api.value(2) + api.value(3)]), lo = api.coord([(api.value(0) + api.value(1)) / 2, api.value(2) - api.value(3)]);
          kids.push({ type: 'line', shape: { x1: hi[0], y1: hi[1], x2: lo[0], y2: lo[1] }, style: { stroke: col, lineWidth: 1 } });
        }
        return { type: 'group', children: kids };
      },
    }],
  }), { aria: i18n.t('vw2_title') });

  // 3. observation density per year
  const denEl = chartBox();
  host.mount(denEl, (tk) => ({
    tooltip: { trigger: 'axis' }, grid: { top: 16 },
    xAxis: { type: 'category', data: M.snapshot_density.map((d) => String(d.year)) }, yAxis: { type: 'value', name: i18n.t('snapshots_per_year') },
    series: [{ type: 'bar', itemStyle: { color: tk.accent }, data: M.snapshot_density.map((d) => d.n) }],
  }), { aria: i18n.t('vw3_title') });

  const gaps = M.long_gaps.filter((g) => overlaps(ctx, g.from, g.to));
  const yr = Hs.yearly[key].filter((y) => inPeriod(ctx, `${y.year}-06-30`));
  const legend = h('div', { class: 'pan-legend', html: i18n.t('vw2_legend') });
  main.append(h('div', { class: 'qs-grid' }, filters(ctx),
    card({ title: i18n.t('vw1_title'), sub: i18n.t('m_' + key), source: i18n.t('src_profile'), testid: 'vw-1',
      body: obs.length ? obsEl : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')),
      note: i18n.t('vw1_note') + (prec ? ' ' + i18n.t('precision_since', { u: i18n.num(prec.unit), since: i18n.date(prec.since), n: prec.n }) : '') }),
    card({ title: i18n.t('vw2_title'), sub: i18n.t('m_' + key), source: i18n.t('src_profile'), testid: 'vw-2',
      body: ivs.length ? h('div', {}, legend, rateEl) : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')), note: i18n.t('vw2_note') }),
    card({ title: i18n.t('vw3_title'), source: i18n.t('src_profile'), body: denEl, cls: 'qs-col-6', testid: 'vw-3', note: i18n.t('vw3_note') }),
    card({ title: i18n.t('vw4_title'), sub: `${gaps.length}`, cls: 'qs-col-6', testid: 'vw-4',
      body: table([i18n.t('col_from'), i18n.t('col_to'), i18n.t('col_days')], gaps.map((g) => [i18n.date(g.from), i18n.date(g.to), g.days]), 'gaps-table') }),
    card({ title: i18n.t('vw5_title'), sub: i18n.t('m_' + key), source: i18n.t('src_profile'), testid: 'vw-5', note: i18n.t('vw5_note'),
      body: table([i18n.t('col_year'), i18n.t('col_obs'), i18n.t('col_change'), { t: i18n.t('col_span'), l: true }],
        yr.map((y) => [String(y.year), y.obs_in_year, y.change == null ? '—' : (y.rounded ? '≈ ' : '') + i18n.num(y.change),
          { t: y.change == null ? i18n.t('yr_not_computed') : `${i18n.date(y.span_from)} – ${i18n.date(y.span_to)} (${i18n.t('n_days', { n: y.span_days })})${y.rounded ? ' · ' + i18n.t('rounded_short') : ''}`, l: true }]), 'yearly-table') })));
}
