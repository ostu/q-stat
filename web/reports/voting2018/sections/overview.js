// Section 1 — Overview: the three voting days side by side (registered voters, ballots issued, turnout, candidate
// shares with an explicit denominator), the status of each result, a short chronology and the reconciliation.
import { h } from '../../../components/core.js';
import { card, chartBox, table, kpi, filters, denom, DENOMS, sums, share, turnout, candName, dayLabel, pct, srcProtocols, C } from './common.js';

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const d = denom(ctx);
  const dayCards = model.days.map((day, di) => {
    const t = sums(day.rows, day.candidates.length);
    const lead = day.candidates.map((c, i) => [c, share(t, i, d)]).sort((a, b) => b[1] - a[1]);
    const status = h('span', { class: `v18-badge ${day.kind === 'runoff' ? 'v18-badge--warn' : ''}`, 'data-testid': `status-${day.kind}` }, i18n.t('status_' + day.kind));
    return h('section', { class: 'qs-card qs-col-4', 'data-testid': `day-${day.kind}` },
      h('div', { class: 'qs-card__head' }, h('h2', { class: 'qs-card__title' }, dayLabel(i18n, day)), status),
      table([{ t: i18n.t('col_metric'), l: true }, i18n.t('col_value')], [
        [{ t: i18n.t('m_registered'), l: true }, i18n.num(t.reg)],
        [{ t: i18n.t('m_issued'), l: true }, i18n.num(t.issued)],
        [{ t: i18n.t('m_turnout'), l: true }, pct(i18n, turnout(t), 2)],
        [{ t: i18n.t('m_boxes'), l: true }, i18n.num(t.boxes)],
        [{ t: i18n.t('m_invalid'), l: true }, i18n.num(t.inv)],
        [{ t: i18n.t('m_uik'), l: true }, i18n.num(t.n)],
        ...lead.map(([c, s]) => [{ t: candName(i18n, c), l: true }, `${i18n.num(t.votes[day.candidates.indexOf(c)])} · ${pct(i18n, s, 2)}`]),
      ], `day-table-${di}`));
  });

  const barEl = chartBox('qs-chart--tall');
  host.mount(barEl, (tk) => {
    const cats = [];
    const data = [];
    model.days.forEach((day) => {
      const t = sums(day.rows, day.candidates.length);
      day.candidates.forEach((c, i) => { cats.push(`${candName(i18n, c)}\n${i18n.date(day.date)}`); data.push({ value: share(t, i, d), itemStyle: { color: c.color } }); });
    });
    return { tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' }, valueFormatter: (v) => pct(i18n, v, 2) },
      grid: { left: 8, right: 16, top: 16, bottom: 8, containLabel: true },
      xAxis: { type: 'category', data: cats, axisLabel: { fontSize: 10, interval: 0 } }, yAxis: { type: 'value', axisLabel: { formatter: (v) => i18n.pct(v, 0) } },
      series: [{ type: 'bar', data, label: { show: true, position: 'top', fontSize: 10, formatter: (p) => i18n.pct(p.value, 1) } }] };
  }, { aria: i18n.t('ov_bar_title') });

  const recon = model.meta.reconciliation.map((r) => [i18n.date(r.day), { t: i18n.t('rc_' + r.check.split(':')[0]) + (r.check.includes(':') ? ` — ${r.check.split(':')[1].split(' ')[0]}` : ''), l: true },
    typeof r.local === 'number' && r.local < 1 ? pct(i18n, r.local, 2) : i18n.num(r.local), typeof r.reference === 'number' && r.reference < 1 ? pct(i18n, r.reference, 2) : i18n.num(r.reference),
    r.ok ? '✓' : '✗']);

  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'ov-intro', html: i18n.t('ov_intro') }),
    filters(ctx, { day: false, denom: true }),
    ...dayCards,
    h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ov-annulled', html: i18n.t('ov_annulled', { n: model.meta.annulled_runoff.length }) }),
    card({ title: i18n.t('ov_bar_title'), sub: i18n.t('denom_' + d), source: srcProtocols(i18n), testid: 'ov-bar', body: barEl, note: i18n.t('ov_bar_note') }),
    card({ title: i18n.t('ov_chrono_title'), cls: 'qs-col-6', testid: 'ov-chrono', body: h('ol', { class: 'v18-timeline' },
      ['c1', 'c2', 'c3', 'c4', 'c5', 'c6', 'c7'].map((k) => h('li', { html: i18n.t('chrono_' + k) }))), note: i18n.t('ov_chrono_note') }),
    card({ title: i18n.t('ov_recon_title'), cls: 'qs-col-6', testid: 'ov-recon', body: h('div', { class: 'v18-scroll' },
      table([i18n.t('col_day'), { t: i18n.t('col_check'), l: true }, i18n.t('col_local'), i18n.t('col_reference'), ''], recon, 'recon-table')), note: i18n.t('ov_recon_note') })));
}
