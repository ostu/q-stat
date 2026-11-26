// Section 4 — Time and seasonality: day-of-week × hour, severity by hour, seasonal index; regional profiles.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, src, yearOptions, PALETTE, pv, regRow, periodTotal } from './common.js';

export function render(main, ctx) {
  const { i18n, state, model, host } = ctx;
  const N = model.national;
  const tyear = state.get('tyear');
  const years = tyear ? [Number(tyear)] : model.years;
  const treg = state.get('treg');
  const shareMode = state.get('share') !== '0';
  const dows = [1, 2, 3, 4, 5, 6, 7].map((d) => i18n.t('dow_' + d));
  const hours = Array.from({ length: 24 }, (_, i) => String(i));

  const controls = h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select([['', i18n.t('russia_comp')], ...model.units.filter((u) => u.comparable === '1' || u.unit_id === 'QS-SIRIUS').sort((a, b) => ctx.name(a).localeCompare(ctx.name(b), i18n.locale)).map((u) => [u.unit_id, ctx.name(u)])],
      treg, (v) => state.set({ treg: v }), i18n.t('territory'), { 'data-testid': 'time-region' }),
    treg ? h('span', { class: 'qs-card__sub' }, i18n.t('region_period_only')) : select(yearOptions(ctx), tyear, (v) => state.set({ tyear: v }), i18n.t('year'), { 'data-testid': 'time-year' }),
    treg ? null : segmented([['1', i18n.t('as_share')], ['0', i18n.t('as_count')]], shareMode ? '1' : '0', (v) => state.set({ share: v }), i18n.t('values')));
  const grid = h('div', { class: 'qs-grid' }, controls);
  main.append(grid);

  if (!treg) {
    // day-of-week × hour (sum over selected years; suppressed cells in any year make the cell unknown)
    const mat = Array.from({ length: 7 }, () => Array(24).fill(0));
    const hidden = Array.from({ length: 7 }, () => Array(24).fill(false));
    for (const y of years) {
      const m = N.dowhour[String(y)];
      for (let d = 0; d < 7; d++) for (let hh = 0; hh < 24; hh++) { const v = m[d][hh]; if (v == null) hidden[d][hh] = true; else mat[d][hh] += v; }
    }
    const tot = periodTotal(model, years) ?? mat.flat().reduce((a, b) => a + b, 0);   // all crashes of the period, not only visible cells
    const hmEl = chartBox('qs-chart--tall');
    host.mount(hmEl, (tk) => {
      const data = [];
      for (let d = 0; d < 7; d++) for (let hh = 0; hh < 24; hh++) data.push([hh, d, hidden[d][hh] ? '-' : (shareMode ? mat[d][hh] / tot * 100 : mat[d][hh])]);
      const vals = data.map((x) => x[2]).filter((v) => v !== '-');
      return {
        grid: { top: 10, left: 8, right: 12, bottom: 56, containLabel: true },
        tooltip: { formatter: (p) => `${dows[p.value[1]]}, ${p.value[0]}:00–${p.value[0]}:59<br>${p.value[2] === '-' ? i18n.t('suppressed') : (shareMode ? i18n.num(p.value[2], 2) + '% ' + i18n.t('of_crashes') : i18n.num(p.value[2]) + ' ' + i18n.t('crashes_short'))}` },
        xAxis: { type: 'category', data: hours, name: i18n.t('hour'), nameLocation: 'middle', nameGap: 22 }, yAxis: { type: 'category', data: dows, inverse: true },
        visualMap: { min: vals.length ? Math.min(...vals) : 0, max: vals.length ? Math.max(...vals, Math.min(...vals) + 1e-9) : 1, calculable: false, orient: 'horizontal', left: 'center', bottom: 0, itemHeight: 200, inRange: { color: tk.seq }, textStyle: { color: tk.text2 },
          formatter: (v) => (shareMode ? i18n.num(v, 2) + '%' : i18n.compact(v)) },
        series: [{ type: 'heatmap', data, emphasis: { itemStyle: { borderColor: tk.text, borderWidth: 1 } } }],
      };
    }, { aria: i18n.t('tm1_title') });

    // severity by hour: killed per 100 victims
    const sevEl = chartBox();
    host.mount(sevEl, (tk) => {
      const k = Array(24).fill(0), inj = Array(24).fill(0), hid = Array(24).fill(false);
      for (const y of years) for (let hh = 0; hh < 24; hh++) {
        const a = pv(N.hour_k[String(y)], hh), b = pv(N.hour_i[String(y)], hh);
        if (a == null || b == null) hid[hh] = true; else { k[hh] += a; inj[hh] += b; }
      }
      return {
        grid: { top: 20, right: 16, bottom: 30 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v, 2)) },
        xAxis: { type: 'category', data: hours, name: i18n.t('hour'), nameLocation: 'middle', nameGap: 22 }, yAxis: { type: 'value', min: 0 },
        series: [{ type: 'bar', name: i18n.t('m_severity'), itemStyle: { color: tk.danger }, data: hours.map((_, hh) => (hid[hh] || !(k[hh] + inj[hh]) ? null : k[hh] / (k[hh] + inj[hh]) * 100)) }],
      };
    }, { aria: i18n.t('tm2_title') });

    // seasonal index by month for each year (crashes in month / mean month of that year)
    const seEl = chartBox('qs-chart--tall');
    host.mount(seEl, (tk) => ({
      legend: { top: 0, type: 'scroll' }, grid: { top: 36 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.num(v, 2)) },
      xAxis: { type: 'category', data: Array.from({ length: 12 }, (_, i) => i18n.t('mon_' + (i + 1))) }, yAxis: { type: 'value', scale: true },
      series: model.years.map((y, i) => {
        const row = N.month[String(y)];
        const vals = Array.from({ length: 12 }, (_, m) => pv(row, m + 1));
        const known = vals.filter((v) => v != null);
        const mean = known.length === 12 ? known.reduce((a, b) => a + b, 0) / 12 : null;
        return { name: String(y), type: 'line', showSymbol: false, lineStyle: { width: tyear && Number(tyear) === y ? 3 : 1.2 }, itemStyle: { color: PALETTE[i % PALETTE.length] },
          data: vals.map((v) => (v == null || !mean ? null : v / mean)) };
      }),
    }), { aria: i18n.t('tm3_title') });
    grid.append(
      card({ title: i18n.t('tm1_title'), sub: i18n.t(shareMode ? 'share_of_crashes' : 'count_of_crashes'), source: src(ctx, 'cards', tyear || '2015–2025'), body: hmEl, note: i18n.t('tm1_note'), testid: 'tm-1' }),
      card({ title: i18n.t('tm2_title'), sub: i18n.t('m_severity_short'), source: src(ctx, 'cards', tyear || '2015–2025'), body: sevEl, cls: 'qs-col-6', note: i18n.t('tm2_note'), testid: 'tm-2' }),
      card({ title: i18n.t('tm3_title'), sub: i18n.t('seasonal_index'), source: src(ctx, 'cards', '2015–2025'), body: seEl, cls: 'qs-col-6', note: i18n.t('tm3_note'), testid: 'tm-3' }));
  } else {
    // regional profiles: whole period, protected
    const prof = (table, keys, labelFn, title, testid) => {
      const row = regRow(ctx, table, treg) || {};
      const vals = keys.map((k) => pv(row, k));
      const tot = vals.reduce((a, v) => a + (v ?? 0), 0);
      const el = chartBox();
      host.mount(el, (tk) => ({
        grid: { top: 16, right: 16, bottom: 30 }, tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? i18n.t('suppressed') : i18n.pct(v, 1)) },
        xAxis: { type: 'category', data: keys.map(labelFn) }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
        series: [{ type: 'bar', itemStyle: { color: tk.accent }, data: vals.map((v) => (v == null || !tot ? null : v / tot)) }],
      }), { aria: title });
      return card({ title, source: src(ctx, 'cards_region', `${ctx.name(model.unitById[treg])} · 2015–2025`), body: el, cls: 'qs-col-4', testid,
        note: vals.some((v) => v == null) ? i18n.t('suppressed_note') : null });
    };
    grid.append(
      prof('hour', hours.map(Number), (k) => String(k), i18n.t('tm_reg_hour'), 'tm-r1'),
      prof('dow', [1, 2, 3, 4, 5, 6, 7], (k) => i18n.t('dow_' + k), i18n.t('tm_reg_dow'), 'tm-r2'),
      prof('month', Array.from({ length: 12 }, (_, i) => i + 1), (k) => i18n.t('mon_' + k), i18n.t('tm_reg_month'), 'tm-r3'),
      h('div', { class: 'qs-col-12 qs-note', html: i18n.t('tm_reg_note') }));
  }
}
