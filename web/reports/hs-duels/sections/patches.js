// Section 5 — Patches and economy (whole period; the patch filter does not apply here).
import { h } from '../../../components/core.js';
import { sortableTable } from '../../../components/widgets.js';
import { card, chartBox, ent, isSpecial, sizeClass, wrText, PALETTE } from './common.js';
import { expectedBy } from './model.js';

export function render(main, ctx) {
  const { i18n, host, model, state } = ctx;
  const P = model.patches, E = model.economy;
  const pct = (v, d = 1) => i18n.pct(v, d);
  const srcW = (k) => [i18n.t('src_s2'), i18n.t('subset_' + k), i18n.t('whole_period_all_patches')].join(' · ');
  const grid = h('div', { class: 'qs-grid' }, h('div', { class: 'qs-col-12 qs-info', html: i18n.t('pt_intro') }));
  main.append(grid);
  const pinfo = (key) => model.meta.patches.find((p) => p.key === key);
  const note = (p) => (i18n.lang === 'ru' ? p.note_ru : p.note_en) || '';

  // 1. patch table + win rate by patch
  const rows = P.rows.map((r) => ({ ...r, name: ctx.patchName(r.key), date: pinfo(r.key).date, note: note(pinfo(r.key)), p: r.winrate?.[2] }));
  const table = sortableTable({ i18n, testid: 'patch-table', initialSort: { key: 'date', dir: 1 }, rows, columns: [
    { key: 'name', label: i18n.t('patch') }, { key: 'date', label: i18n.t('col_from'), fmt: (r) => i18n.date(r.date) },
    { key: 'note', label: i18n.t('col_note'), cls: 'l' }, { key: 'runs', label: i18n.t('col_runs'), fmt: (r) => i18n.num(r.runs) },
    { key: 'fights', label: i18n.t('col_fights'), fmt: (r) => i18n.num(r.fights) },
    { key: 'p', label: i18n.t('col_wr_ci'), fmt: (r) => wrText(ctx, r.winrate), sortValue: (r) => (r.winrate && sizeClass(ctx, r.fights) !== 'hidden' ? r.p : null) },
    { key: 'mean_wins', label: i18n.t('col_mean_wins'), fmt: (r) => (r.mean_wins == null ? null : i18n.num(r.mean_wins, 2)) }] });
  grid.append(card({ title: i18n.t('pt_table_title'), source: srcW('fights'), body: table, note: i18n.t('pt_table_note'), testid: 'pt-table' }));
  const shownP = rows.filter((r) => r.winrate && sizeClass(ctx, r.fights) !== 'hidden');
  const c1 = chartBox('', { 'data-testid': 'patch-wr-chart' });
  host.mount(c1, (tk) => ({
    grid: { top: 16, bottom: 8, right: 36 }, tooltip: { trigger: 'item', formatter: (p) => {
      const r = shownP[p.dataIndex]; return r ? `${r.name}<br>${pct(r.winrate[2])} [${pct(r.winrate[3])}; ${pct(r.winrate[4])}]<br>${i18n.t('n_fights', { n: r.fights })}` : '';
    } },
    xAxis: { type: 'category', data: shownP.map((r) => r.name), axisLabel: { rotate: 30 } },
    yAxis: { type: 'value', min: 0.3, max: 1, axisLabel: { formatter: (v) => pct(v, 0) } },
    series: [
      { type: 'custom', silent: true, renderItem: (p, api) => {
        const x = api.coord([api.value(0), 0])[0], y1 = api.coord([0, api.value(1)])[1], y2 = api.coord([0, api.value(2)])[1];
        return { type: 'line', shape: { x1: x, y1, x2: x, y2 }, style: { stroke: tk.text2, lineWidth: 1.5 } };
      }, data: shownP.map((r, i) => [i, r.winrate[3], r.winrate[4]]), encode: { x: 0, y: [1, 2] } },
      { type: 'scatter', symbolSize: 9, data: shownP.map((r) => ({ value: r.winrate[2], itemStyle: { color: tk.accent, opacity: sizeClass(ctx, r.fights) === 'small' ? 0.45 : 1 } })),
        markLine: { symbol: 'none', silent: true, lineStyle: { color: tk.muted, type: 'dashed' }, label: { formatter: '50%', color: tk.muted }, data: [{ yAxis: 0.5 }] } },
    ],
  }), { aria: i18n.t('pt_wr_title') });
  grid.append(card({ title: i18n.t('pt_wr_title'), source: srcW('fights'), body: c1, note: i18n.t('pt_wr_note'), testid: 'pt-wr' }));

  // 2. E18 — entity availability: share among observed opponents per patch; null before the first observation
  const ents = Object.keys(P.opponent_share).sort((a, b) => (isSpecial(ctx, a) - isSpecial(ctx, b)) || ent(ctx, a).localeCompare(ent(ctx, b), i18n.locale));
  const cells = [], before = [];
  ents.forEach((e, y) => P.opponent_share[e].forEach((v, x) => {
    if (v == null) before.push({ value: [x, y, 0] });
    else cells.push({ value: [x, y, v[1] ? v[0] / v[1] : 0], raw: v });
  }));
  const av = chartBox('qs-chart--tall', { 'data-testid': 'availability-heatmap', 'data-before-cells': String(before.length) });
  host.mount(av, (tk) => ({
    grid: { top: 10, bottom: 64, left: 8, right: 16, containLabel: true },
    tooltip: { formatter: (p) => {
      const e = ents[p.value[1]], k = P.keys[p.value[0]];
      if (!p.data.raw) return `${ent(ctx, e)} · ${ctx.patchName(k)}<br>${i18n.t('not_observed_yet')}`;
      return `${ent(ctx, e)} · ${ctx.patchName(k)}<br>${pct(p.value[2])} (${p.data.raw[0]} / ${p.data.raw[1]})`;
    } },
    xAxis: { type: 'category', data: P.keys.map((k) => ctx.patchName(k)), axisLabel: { rotate: 30, fontSize: 10 } },
    yAxis: { type: 'category', data: ents.map((e) => ent(ctx, e) + (isSpecial(ctx, e) ? ' ◆' : '')), axisLabel: { fontSize: 10 } },
    visualMap: { seriesIndex: 0, min: 0, max: 0.25, orient: 'horizontal', left: 'center', bottom: 0, itemHeight: 120,
      inRange: { color: [tk.seq[0], tk.seq[3], tk.seq[5]] }, text: ['25%+', '0%'], textStyle: { color: tk.text2 } },
    series: [
      { type: 'heatmap', data: cells, label: { show: true, fontSize: 8, color: tk.text, formatter: (p) => i18n.num(p.value[2] * 100, 0) } },
      { type: 'heatmap', data: before, itemStyle: { color: 'transparent', borderColor: tk.border, borderWidth: 1 }, label: { show: true, fontSize: 9, color: tk.muted, formatter: '—' } },
    ],
  }), { aria: i18n.t('pt_avail_title') });
  grid.append(card({ title: i18n.t('pt_avail_title'), source: srcW('opponents'), body: av, note: i18n.t('pt_avail_note'), testid: 'pt-availability' }));

  // 3. economy (heroic runs with a confirmed final result and recorded rewards)
  const per = E.per_wins;
  const gold = per.map((r) => (r.gold ? r.gold[1] : null)), dust = per.map((r) => (r.dust ? r.dust[1] : null));
  const obs = model.stats.all.kpi.winrate ? model.stats.all.kpi.winrate[2] : null;
  const ci = (c, f) => (c ? `[${f(c[2])}; ${f(c[3])}]` : '');
  const g0 = (v) => i18n.num(v, 0);
  const kpi = (id, label, value, meta) => h('div', { class: 'qs-card qs-col-3 qs-kpi', 'data-testid': `eco-${id}` },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value' }, value), h('span', { class: 'qs-kpi__meta' }, meta));
  grid.append(h('div', { class: 'qs-col-12', html: `<h2 class="qs-card__title" style="margin:8px 0 0">${i18n.t('eco_heading')}</h2>` }),
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'eco-scope-note', html: i18n.t('eco_scope_note', { n: i18n.num(E.n), entry: E.entry_gold }) }),
    kpi('entry', i18n.t('eco_entry'), i18n.t('gold_n', { n: E.entry_gold }), i18n.t('eco_entry_meta')),
    kpi('payback', i18n.t('eco_payback'), pct(E.gold_ge_entry[2]), i18n.t('eco_payback_meta', { k: E.gold_ge_entry[0], n: E.gold_ge_entry[1], ci: `[${pct(E.gold_ge_entry[3])}; ${pct(E.gold_ge_entry[4])}]` })),
    kpi('gold', i18n.t('eco_gold_mean'), g0(E.gold_mean[1]), i18n.t('eco_net_meta', { ci: ci(E.gold_mean, g0), net: g0(E.gold_mean[1] - E.entry_gold) })),
    kpi('dust', i18n.t('eco_dust_mean'), g0(E.dust_mean[1]), i18n.t('eco_dust_meta', { ci: ci(E.dust_mean, g0), pack: g0(E.pack_dust_mean[1]) })));

  const ecoBar = (vals, cis, color, entry) => (tk) => ({
    grid: { top: 16, bottom: 30, right: 56 }, tooltip: { trigger: 'axis', formatter: (ps) => {
      const i = ps[0].dataIndex, r = per[i], c = cis[i];
      return `${i18n.t('final_wins')}: ${i}<br>${c ? `${g0(c[1])} [${g0(c[2])}; ${g0(c[3])}]` : i18n.t('na')}<br>${i18n.t('n_runs', { n: r.n })}`;
    } },
    xAxis: { type: 'category', data: per.map((r) => String(r.wins)), name: i18n.t('final_wins'), nameLocation: 'middle', nameGap: 26 },
    yAxis: { type: 'value' },
    series: [{ type: 'bar', data: vals, itemStyle: { color } },
      { type: 'custom', silent: true, renderItem: (p, api) => {
        const x = api.coord([api.value(0), 0])[0], y1 = api.coord([0, api.value(1)])[1], y2 = api.coord([0, api.value(2)])[1];
        return { type: 'line', shape: { x1: x, y1, x2: x, y2 }, style: { stroke: tk.text2, lineWidth: 1.5 } };
      }, data: cis.map((c, i) => (c ? [i, c[2], c[3]] : [i, null, null])), encode: { x: 0, y: [1, 2] },
      markLine: entry ? { symbol: 'none', silent: true, lineStyle: { color: tk.danger, type: 'dashed' }, label: { formatter: i18n.t('entry_line', { n: entry }), color: tk.danger }, data: [{ yAxis: entry }] } : undefined }],
  });
  const eg = chartBox('', { 'data-testid': 'eco-gold-chart' }), ed = chartBox('', { 'data-testid': 'eco-dust-chart' });
  host.mount(eg, ecoBar(gold, per.map((r) => r.gold), '#e69f00', E.entry_gold), { aria: i18n.t('eco_gold_title') });
  host.mount(ed, ecoBar(dust, per.map((r) => r.dust), '#7f5fbf', null), { aria: i18n.t('eco_dust_title') });
  grid.append(card({ title: i18n.t('eco_gold_title'), source: srcW('economy'), body: eg, note: i18n.t('eco_gold_note'), cls: 'qs-col-6', testid: 'eco-gold' }),
    card({ title: i18n.t('eco_dust_title'), source: srcW('economy'), body: ed, note: i18n.t('eco_dust_note', { exact100: E.pack_dust_exact_100 }), cls: 'qs-col-6', testid: 'eco-dust' }));

  // expected reward vs theoretical win rate (model x empirical means per final wins); point = current model p
  const ps = Array.from({ length: 51 }, (_, i) => 0.3 + i * 0.01);
  const curveG = ps.map((p) => expectedBy(p, gold).value), curveD = ps.map((p) => expectedBy(p, dust).value);
  const pNow = () => Math.min(0.8, Math.max(0.3, Number(state.get('p')) / 100 || 0.5));
  const readout = h('div', { class: 'qs-card__note', 'data-testid': 'eco-readout' });
  const payRate = per.map((r) => (r.gold_ge_entry ? r.gold_ge_entry[2] : null));
  const range = h('input', { type: 'range', min: 30, max: 80, step: 0.1, value: pNow() * 100, 'aria-label': i18n.t('model_p'), 'data-testid': 'eco-range' });
  range.addEventListener('input', () => state.set({ p: range.value }));
  const ec = chartBox('qs-chart--tall', { 'data-testid': 'eco-curve-chart' });
  const item = host.mount(ec, (tk) => {
    const p = pNow(), g = expectedBy(p, gold).value, d = expectedBy(p, dust).value;
    return {
      legend: { top: 0 }, grid: { top: 40, bottom: 30, right: 24 }, tooltip: { trigger: 'axis', valueFormatter: (v) => g0(v) },
      xAxis: { type: 'value', min: 0.3, max: 0.8, name: i18n.t('model_p'), nameLocation: 'middle', nameGap: 26, axisLabel: { formatter: (v) => pct(v, 0) } },
      yAxis: { type: 'value' },
      series: [
        { name: i18n.t('exp_net_gold'), type: 'line', showSymbol: false, data: ps.map((p, i) => [p, curveG[i] - E.entry_gold]), itemStyle: { color: '#e69f00' },
          markLine: { symbol: 'none', silent: true, data: [{ yAxis: 0 }, ...(obs ? [{ xAxis: obs, label: { formatter: i18n.t('observed_wr_short') } }] : [])],
            lineStyle: { color: tk.muted, type: 'dashed' }, label: { color: tk.muted } },
          markPoint: { symbol: 'circle', symbolSize: 10, data: [{ coord: [p, g - E.entry_gold], value: '' }], itemStyle: { color: '#e69f00' }, label: { show: false } } },
        { name: i18n.t('exp_dust'), type: 'line', showSymbol: false, data: ps.map((p, i) => [p, curveD[i]]), itemStyle: { color: '#7f5fbf' },
          markPoint: { symbol: 'circle', symbolSize: 10, data: [{ coord: [p, d], value: '' }], itemStyle: { color: '#7f5fbf' }, label: { show: false } } },
      ],
    };
  }, { aria: i18n.t('eco_curve_title') });
  const update = () => {
    const p = pNow(), g = expectedBy(p, gold).value, d = expectedBy(p, dust).value;
    range.value = p * 100;
    readout.textContent = i18n.t('eco_readout', { p: pct(p), g: g0(g), net: g0(g - E.entry_gold), d: g0(d), pay: pct(expectedBy(p, payRate).value) });
    host.render(item, { update: true });
  };
  ctx.onUpdate(update);
  update();
  grid.append(card({ title: i18n.t('eco_curve_title'), source: i18n.t('model_source') + ' · ' + srcW('economy'),
    body: h('div', {}, h('div', { class: 'qs-controls' }, h('label', { class: 'qs-field', style: { flex: '1 1 320px' } }, i18n.t('model_p'), range)), ec, readout), note: i18n.t('eco_curve_note'), testid: 'eco-curve' }));
}
