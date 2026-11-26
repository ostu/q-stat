// Section 3 — Deadlines: one row per building — start (interval), original deadline, postponed 2019 deadline, confirmed
// commissioning (interval), last confirmation of «not commissioned», study dates. Unknown events are never drawn with
// invented dates: an unknown status ends at the last dated fact and is marked «?».
import { h } from '../../../components/core.js';
import { card, chartBox, STATUS_COLOR, filterObjects, fmtInterval } from './common.js';
import { filters } from './map.js';

const T0 = Date.UTC(2008, 0, 1), T1 = Date.UTC(2027, 5, 30);
const t = (iso) => Date.parse(iso + 'T00:00:00Z');
const clamp = (x) => Math.max(T0, Math.min(T1, x));

export function render(main, ctx) {
  const { i18n, model, host } = ctx;
  const M = model.meta;
  const list = filterObjects(ctx).slice().sort((a, b) => a.deadline_orig.localeCompare(b.deadline_orig) || a.id.localeCompare(b.id));
  // complex-level facts (e.g. «2 of 4 houses of Life commissioned») get their own row — never pushed down to houses
  const groupRows = [];
  for (const [g, info] of Object.entries(M.groups)) {
    const members = list.filter((o) => o.group === g);
    if (!members.length || !members.some((o) => o.status === 'group_partial')) continue;
    const ev = info.evidence.map((id) => model.evById[id]).filter((e) => e.event_type === 'commissioned' && e.reachable === 'yes' && ['high', 'medium'].includes(e.confidence));
    if (ev.length) groupRows.push({ group: g, label: i18n.t('group_row', { name: i18n.lang === 'ru' ? members[0].complex : members[0].complex_en }), ev, members });
  }
  const rows = [...list.map((o) => ({ o })), ...groupRows];
  const labels = rows.map((r) => (r.o ? `${r.o.id}  ${ctx.name(r.o)}` : r.label));
  const lastHint = (o) => (o.last_hint ? model.evById[o.last_hint] : null);

  const el = h('div', { class: 'qs-chart', style: { height: `${Math.max(360, rows.length * 24 + 110)}px` } });
  const it = host.mount(el, (tk) => ({
    tooltip: { trigger: 'item', confine: true, formatter: (p) => tip(rows[p.value[0]]) },
    grid: { left: 8, right: 24, top: 34, bottom: 40, containLabel: true },
    xAxis: { type: 'time', min: T0, max: T1, axisLabel: { formatter: (v) => String(new Date(v).getUTCFullYear()) }, splitNumber: 10 },
    yAxis: { type: 'category', data: labels, inverse: true, axisLabel: { fontSize: 10, width: 230, overflow: 'truncate' }, axisTick: { show: false } },
    series: [{
      type: 'custom', id: 'rows', data: rows.map((_, i) => [i]), clip: true, animation: false,
      renderItem: (params, api) => {
        const i = api.value(0), r = rows[i];
        const y = api.coord([T0, i])[1], bh = api.size([0, 1])[1];
        const X = (ms) => api.coord([clamp(ms), i])[0];
        const kids = [];
        const seg = (a, b, color, dash, w = 2) => kids.push({ type: 'line', shape: { x1: X(a), y1: y, x2: X(b), y2: y }, style: { stroke: color, lineWidth: w, lineDash: dash ? [4, 3] : null } });
        const dot = (ms, sym, color, hollow) => {
          const x = X(ms), s = 5;
          if (sym === 'diamond') kids.push({ type: 'polygon', shape: { points: [[x, y - s], [x + s, y], [x, y + s], [x - s, y]] }, style: { fill: color } });
          else if (sym === 'cross') kids.push({ type: 'group', children: [
            { type: 'line', shape: { x1: x - s, y1: y - s, x2: x + s, y2: y + s }, style: { stroke: color, lineWidth: 2 } },
            { type: 'line', shape: { x1: x - s, y1: y + s, x2: x + s, y2: y - s }, style: { stroke: color, lineWidth: 2 } }] });
          else kids.push({ type: 'circle', shape: { cx: x, cy: y, r: s - 0.5 }, style: { fill: hollow ? tk.surface : color, stroke: color, lineWidth: 1.6 } });
        };
        if (!r.o) {   // complex-level row
          for (const e of r.ev) {
            const a = t(e.event_from), b = t(e.event_to || e.event_from);
            kids.push({ type: 'rect', shape: { x: X(a) - 3, y: y - bh * 0.28, width: Math.max(6, X(b) - X(a) + 6), height: bh * 0.56 }, style: { fill: STATUS_COLOR.group_partial, opacity: 0.85 } });
          }
          return { type: 'group', children: kids };
        }
        const o = r.o, col = STATUS_COLOR[o.status];
        // construction start interval (thin band)
        const s0 = t(o.start.from), s1 = t(o.start.to);
        kids.push({ type: 'rect', shape: { x: X(s0), y: y - 2, width: Math.max(2, X(s1) - X(s0)), height: 4 }, style: { fill: tk.axis, opacity: 0.7 } });
        const early = [];
        if (s1 < T0) early.push(`${i18n.t('col_start').toLowerCase()} ${o.start.raw}`);
        const d0 = t(o.deadline_orig);
        let end = null, endDash = false;
        if (o.commissioned) end = t(o.commissioned.to);
        else if (o.not_done_as_of) end = t(o.not_done_as_of);
        else if (o.compensation_on) end = t(o.compensation_on);
        else { const hint = lastHint(o); if (hint?.event_from) { end = t(hint.event_to || hint.event_from); endDash = true; } }
        if (end && end > d0) seg(d0, end, col, endDash || o.status === 'unknown');
        if (d0 < T0) early.push(`◆ ${i18n.date(o.deadline_orig)}`);
        else dot(d0, 'diamond', tk.text);
        if (early.length) kids.push({ type: 'text', style: { x: X(T0) + 3, y: y - 12, text: `← ${early.join(' · ')}`, fontSize: 9, fill: tk.text2 } });
        if (o.deadline_new_2019) dot(t(o.deadline_new_2019), 'circle', tk.text2, true);
        if (o.commissioned) {
          const a = t(o.commissioned.from), b = t(o.commissioned.to);
          if (b - a > 86400000 * 2) kids.push({ type: 'rect', shape: { x: X(a), y: y - 5, width: Math.max(4, X(b) - X(a)), height: 10 }, style: { fill: col, opacity: 0.55 } });
          dot(b, 'circle', col, false);
        }
        if (o.not_done_as_of) dot(t(o.not_done_as_of), 'cross', col);
        if (o.compensation_on) kids.push({ type: 'text', style: { x: X(t(o.compensation_on)) - 4, y: y - 6, text: '₽', fontSize: 12, fontWeight: 'bold', fill: STATUS_COLOR.compensation } });
        if (o.status === 'unknown') kids.push({ type: 'text', style: { x: (end && end > d0 ? X(end) : X(o.deadline_new_2019 ? t(o.deadline_new_2019) : d0)) + 7, y: y - 7, text: '?', fontSize: 13, fontWeight: 'bold', fill: col } });
        return { type: 'group', children: kids };
      },
      markLine: { symbol: 'none', silent: true, animation: false, label: { color: tk.text2, fontSize: 10, position: 'insideEndTop' },
        data: [{ xAxis: t(M.published_2019), label: { formatter: i18n.t('ml_published') }, lineStyle: { color: tk.accent, type: 'dashed' } },
          { xAxis: t(M.snapshot), label: { formatter: i18n.t('ml_snapshot') }, lineStyle: { color: tk.danger, type: 'dashed' } }] },
    }],
  }), { aria: i18n.t('tl_title') });
  it.chart.on('click', (p) => { const r = rows[p.value?.[0]]; if (r?.o) ctx.openCard(r.o.id); });

  function tip(r) {
    if (!r.o) return `<b>${r.label}</b><br>${r.ev.map((e) => `${fmtInterval(i18n, e.event_from, e.event_to, e.date_precision)} — ${e.source_name}`).join('<br>')}<br><i>${i18n.t('group_row_note')}</i>`;
    const o = r.o;
    const lines = [`<b>${o.id} ${ctx.name(o)}</b>`, `${i18n.t('col_start')}: ${fmtInterval(i18n, o.start.from, o.start.to, o.start.precision)}`,
      `${i18n.t('col_orig')}: ${i18n.date(o.deadline_orig)}`, `${i18n.t('col_new2019')}: ${o.deadline_new_2019 ? i18n.date(o.deadline_new_2019) : i18n.t('na')}`,
      `${i18n.t('status')}: <b>${i18n.t('st_' + o.status)}</b>`];
    if (o.commissioned) lines.push(`${i18n.t('commissioned_on')}: ${fmtInterval(i18n, o.commissioned.from, o.commissioned.to, o.commissioned.from === o.commissioned.to ? 'day' : 'other')}`);
    if (o.not_done_as_of) lines.push(`${i18n.t('not_done_as_of')}: ${i18n.date(o.not_done_as_of)}`);
    if (o.status === 'unknown') lines.push(`<i>${i18n.t('unknown_tip')}</i>`);
    return lines.join('<br>');
  }

  const legend = h('div', { class: 'ltc-legend', 'data-testid': 'tl-legend', html: i18n.t('tl_legend') });
  main.append(h('div', { class: 'qs-grid' }, filters(ctx),
    card({ title: i18n.t('tl_title'), sub: i18n.t('shown_n', { n: list.length, of: M.cohort_n }), source: i18n.t('src_timeline', { date: i18n.date(M.snapshot) }),
      body: list.length ? h('div', {}, legend, el) : h('p', { class: 'qs-card__sub', 'data-testid': 'empty-selection' }, i18n.t('empty_selection')),
      note: i18n.t('tl_note'), testid: 'tl-1' }),
    metricsCard(ctx, list)));
}

function metricsCard(ctx, list) {
  const { i18n } = ctx;
  const fmtM = (v) => (v == null ? '—' : i18n.num(v, 1));
  const rng = (a) => (a ? (a[0] === a[1] ? fmtM(a[0]) : `${fmtM(a[0])}–${fmtM(a[1])}`) : '—');
  const rows = list.map((o) => [o.id, ctx.name(o), fmtM(o.metrics.delay_at_publication_m), fmtM(o.metrics.shift_2019_m), rng(o.metrics.commission_delay_m),
    o.metrics.delay_at_last_confirmation_m != null ? `≥ ${fmtM(o.metrics.delay_at_last_confirmation_m)} (${i18n.date(o.not_done_as_of)})` : '—']);
  const head = [i18n.t('col_id'), i18n.t('col_object'), i18n.t('m1'), i18n.t('m2'), i18n.t('m3'), i18n.t('m4')];
  const wrap = h('div', { class: 'qs-table-wrap', 'data-testid': 'delay-table' }, h('table', { class: 'qs-table' },
    h('thead', {}, h('tr', {}, head.map((x, i) => h('th', { class: i < 2 ? 'l' : '', style: { cursor: 'default' } }, x)))),
    h('tbody', {}, rows.map((r) => h('tr', { style: { cursor: 'pointer' }, onclick: () => ctx.openCard(r[0]) }, r.map((c, i) => h('td', { class: i < 2 ? 'l' : '' }, c)))))));
  return card({ title: i18n.t('delays_title'), source: i18n.t('src_journal', { date: i18n.date(ctx.model.meta.snapshot) }), body: wrap, testid: 'tl-2', note: i18n.t('delays_note') });
}
