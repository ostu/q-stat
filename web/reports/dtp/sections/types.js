// Section 5 — Crash types and participants (structure, not risk): types & severity, roles, conditions, violations, deficiencies.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';
import { card, chartBox, src, yearOptions, CTYPES, ROLES, LIGHTS, SURFACES, WEATHERS, PALETTE, pv, regRow, yearTotal, periodTotal, wrapLegend } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const N = model.national;
  const tyear = state.get('tyear');
  const years = tyear ? [Number(tyear)] : model.years;
  const treg = state.get('treg');
  const per = tyear || '2015–2025';
  const sumYears = (table, key) => {
    let s = 0;
    for (const y of years) { const v = pv(N[table][String(y)], key); if (v == null) return null; s += v; }
    return s;
  };
  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select([['', i18n.t('russia_comp')], ...model.units.filter((u) => u.comparable === '1' || u.unit_id === 'QS-SIRIUS').sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale)).map((u) => [u.unit_id, ctx.name(u)])],
      treg, (v) => state.set({ treg: v }), i18n.t('territory'), { 'data-testid': 'types-region' }),
    treg ? h('span', { class: 'qs-card__sub' }, i18n.t('region_period_only')) : select(yearOptions(ctx), tyear, (v) => state.set({ tyear: v }), i18n.t('year'), { 'data-testid': 'types-year' }));
  const grid = h('div', { class: 'qs-grid' }, controls);
  main.append(h('div', { class: 'qs-col-12 qs-info', html: i18n.t('types_structure_note') }), grid);

  // crash types: number and severity (separate panels)
  const tyEl = chartBox('qs-chart--tall');
  const tyData = CTYPES.map((t) => {
    if (treg) {
      const row = regRow(ctx, 'ctype', treg) || {}, rk = regRow(ctx, 'ctype_k', treg) || {};
      return { t, n: pv(row, t), k: pv(rk, t), i: null };
    }
    return { t, n: sumYears('ctype', t), k: sumYears('ctype_k', t), i: sumYears('ctype_i', t) };
  });
  host.mount(tyEl, (tk) => ({
    tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v, 1)) },
    title: [{ text: i18n.t('m_crashes'), left: 8, top: 0, textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } },
      { text: treg ? i18n.t('killed_per_100_crashes') : i18n.t('m_severity'), left: '54%', top: 0, textStyle: { fontSize: 12, color: tk.text2, fontWeight: 'normal' } }],
    grid: [{ left: 8, width: '44%', top: 26, bottom: 8, containLabel: true }, { left: '54%', right: 16, top: 26, bottom: 8, containLabel: true }],
    xAxis: [{ type: 'value', gridIndex: 0, axisLabel: { formatter: (v) => i18n.compact(v) } }, { type: 'value', gridIndex: 1 }],
    yAxis: [{ type: 'category', gridIndex: 0, inverse: true, data: CTYPES.map((t) => i18n.t('ct_' + t)) }, { type: 'category', gridIndex: 1, inverse: true, data: CTYPES.map((t) => i18n.t('ct_' + t)), axisLabel: { show: false } }],
    series: [
      { type: 'bar', name: i18n.t('m_crashes'), xAxisIndex: 0, yAxisIndex: 0, itemStyle: { color: tk.accent }, data: tyData.map((d) => d.n) },
      { type: 'bar', name: treg ? i18n.t('killed_per_100_crashes') : i18n.t('m_severity'), xAxisIndex: 1, yAxisIndex: 1, itemStyle: { color: tk.danger },
        data: tyData.map((d) => (treg ? (d.n && d.k != null ? d.k / d.n * 100 : null) : (d.k != null && d.i != null && d.k + d.i ? d.k / (d.k + d.i) * 100 : null))) },
    ],
  }), { aria: i18n.t('ty1_title') });

  // participants: killed and injured by role
  const roEl = chartBox();
  const roVal = (role, oc) => (treg ? pv(regRow(ctx, 'role', treg) || {}, `${role}|${oc}`) : sumYears('role', `${role}|${oc}`));
  host.mount(roEl, (tk) => ({
    legend: { top: 0 }, grid: { top: 36, right: 16 }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v)) },
    xAxis: { type: 'category', data: ROLES.map((r) => i18n.t('role_' + r)) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
    series: [{ name: i18n.t('m_killed'), type: 'bar', itemStyle: { color: tk.danger }, data: ROLES.map((r) => roVal(r, 'killed')) },
      { name: i18n.t('m_injured'), type: 'bar', itemStyle: { color: tk.accent }, data: ROLES.map((r) => roVal(r, 'injured')) }],
  }), { aria: i18n.t('ty2_title') });

  grid.append(
    card({ title: i18n.t('ty1_title'), source: src(ctx, treg ? 'cards_region' : 'cards', treg ? `${ctx.name(model.unitById[treg])} · 2015–2025` : per), body: tyEl, testid: 'ty-1', note: i18n.t('ty1_note') }),
    card({ title: i18n.t('ty2_title'), source: src(ctx, treg ? 'cards_region' : 'cards', treg ? `${ctx.name(model.unitById[treg])} · 2015–2025` : per), body: roEl, cls: 'qs-col-6', testid: 'ty-2', note: i18n.t('ty2_note') }));

  if (!treg) {
    // conditions: 100% stacked by year (lighting, surface); weather non-exclusive shares
    const stack = (table, keys, prefix) => (tk) => ({
      legend: wrapLegend(tk), grid: { top: 64, bottom: 28 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
      xAxis: { type: 'category', data: model.years.map(String) }, yAxis: { type: 'value', max: 1, axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: keys.map((k, i) => ({ name: i18n.t(prefix + k), type: 'bar', stack: 's', itemStyle: { color: PALETTE[i % PALETTE.length] },
        data: model.years.map((y) => { const row = N[table][String(y)] || {}; const tot = yearTotal(model, y); const v = pv(row, k); return v == null || !tot ? null : v / tot; }) })),
    });
    const liEl = chartBox(), suEl = chartBox(), weEl = chartBox();
    host.mount(liEl, stack('light', LIGHTS, 'light_'), { aria: i18n.t('ty3_title') });
    host.mount(suEl, stack('surface', SURFACES, 'surf_'), { aria: i18n.t('ty4_title') });
    host.mount(weEl, (tk) => {
      const tot = periodTotal(model, years);
      return {
        grid: { top: 10, right: 50, left: 8, containLabel: true }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
        xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } }, yAxis: { type: 'category', inverse: true, data: WEATHERS.map((w) => i18n.t('wx_' + w)) },
        series: [{ type: 'bar', itemStyle: { color: tk.accent }, label: { show: true, position: 'right', color: tk.text2, formatter: (p) => (p.value == null ? '' : i18n.pct(p.value, 1)) },
          data: WEATHERS.map((w) => { const v = sumYears('weather', w); return v == null || !tot ? null : v / tot; }) }],
      };
    }, { aria: i18n.t('ty5_title') });
    // violations (top) for drivers and pedestrians
    const viEl = chartBox('qs-chart--tall');
    const vkeys = Object.keys(N.viol[String(model.years[0])] || {});
    const vrows = vkeys.map((k) => ({ k, v: sumYears('viol', k) })).sort((a, b) => (b.v ?? -1) - (a.v ?? -1));
    host.mount(viEl, (tk) => ({
      grid: { top: 10, right: 56, left: 8, containLabel: true }, tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v)) },
      xAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.compact(v) } },
      yAxis: { type: 'category', inverse: true, data: vrows.map((r) => `${i18n.t('role_' + r.k.split('|')[0])}: ${r.k.split('|')[1]}`), axisLabel: { width: 320, overflow: 'truncate', fontSize: 10 } },
      series: [{ type: 'bar', data: vrows.map((r) => ({ value: r.v, itemStyle: { color: r.k.startsWith('driver') ? tk.accent : '#d55e00' } })) }],
    }), { aria: i18n.t('ty6_title') });
    // deficiencies share by year
    const deEl = chartBox();
    host.mount(deEl, (tk) => ({
      grid: { top: 20, right: 16 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
      xAxis: { type: 'category', data: model.years.map(String) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: [{ type: 'line', itemStyle: { color: tk.accent }, data: model.years.map((y) => { const r = N.defic[String(y)] || {}; const a = pv(r, 'any'), n = pv(r, 'none'); return a == null || n == null ? null : a / (a + n); }) }],
    }), { aria: i18n.t('ty7_title') });
    grid.append(
      card({ title: i18n.t('ty3_title'), source: src(ctx, 'cards', '2015–2025'), body: liEl, cls: 'qs-col-6', testid: 'ty-3' }),
      card({ title: i18n.t('ty4_title'), source: src(ctx, 'cards', '2015–2025'), body: suEl, cls: 'qs-col-6', testid: 'ty-4' }),
      card({ title: i18n.t('ty5_title'), source: src(ctx, 'cards', per), body: weEl, cls: 'qs-col-6', testid: 'ty-5', note: i18n.t('ty5_note') }),
      card({ title: i18n.t('ty7_title'), source: src(ctx, 'cards', '2015–2025'), body: deEl, cls: 'qs-col-6', testid: 'ty-7', note: i18n.t('ty7_note') }),
      card({ title: i18n.t('ty6_title'), source: src(ctx, 'cards', per), body: viEl, testid: 'ty-6', note: i18n.t('ty6_note') }));
  } else {
    grid.append(h('div', { class: 'qs-col-12 qs-note', html: i18n.t('tm_reg_note') }));
  }
}
