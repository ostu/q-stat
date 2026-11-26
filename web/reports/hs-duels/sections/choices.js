// Section 3 — Choices before and during the run.
// Pre-run choices (hero power, signature treasure, starting-deck feature) are known for every fight of the run.
// Passives are acquired during the run and the deck code stores only the end state (E17): run level only.
import { h } from '../../../components/core.js';
import { select, segmented } from '../../../components/widgets.js';
import { card, chartBox, src, forest, wilsonItems, ent, dname } from './common.js';

function runItems(ctx, cells, kind) {
  return Object.entries(cells || {}).map(([id, c]) => ({ id, label: dname(ctx, kind, id), n: c[0], value: c[2] == null ? null : c[1], lo: c[2], hi: c[3] }));
}
const wmean = (cells) => {
  let s = 0, n = 0;
  for (const c of Object.values(cells || {})) { s += c[0] * c[1]; n += c[0]; }
  return n ? s / n : null;
};

export function render(main, ctx) {
  const { i18n, state } = ctx;
  const s = ctx.stats();
  const classes = Object.keys(s.choices).sort((a, b) => (s.player_runs[b] || 0) - (s.player_runs[a] || 0));
  const grid = h('div', { class: 'qs-grid' }, h('div', { class: 'qs-col-12 qs-info', html: i18n.t('ch_intro') }));
  main.append(grid);
  if (!classes.length) { grid.append(h('div', { class: 'qs-col-12 qs-note' }, i18n.t('no_data_patch'))); return; }
  const cls = classes.includes(state.get('cls')) ? state.get('cls') : classes[0];
  const pct = (v) => i18n.pct(v, 0);
  const num1 = (v) => i18n.num(v, 1);
  const clsSelect = select(classes.map((c) => [c, `${ent(ctx, c)} · ${i18n.t('runs_short', { n: s.player_runs[c] || 0 })}`]), cls,
    (v) => state.set({ cls: v }), i18n.t('recorder_class'), { 'data-testid': 'class-select' });
  grid.append(h('div', { class: 'qs-col-12 qs-controls' }, clsSelect));

  const cwr = s.class_wr[cls];
  for (const [kind, key] of [['hero_power', 'hp'], ['treasure', 'tr'], ['feature', 'feat']]) {
    const el = chartBox('', { 'data-testid': `forest-${key}` });
    const note = forest(ctx, el, wilsonItems(ctx, s.choices[cls][key], (id) => dname(ctx, kind, id)),
      { ref: cwr ? cwr[2] : null, refLabel: i18n.t('class_overall'), fmt: pct, aria: i18n.t('ch_' + key + '_title') });
    grid.append(card({ title: i18n.t('ch_' + key + '_title', { cls: ent(ctx, cls) }), source: src(ctx, 'fights'), body: el,
      note: [note, i18n.t('ch_prerun_note')].filter(Boolean).join(' '), cls: 'qs-col-4', testid: `ch-${key}` }));
  }

  // passives — run level (E17)
  const scope = state.get('pscope') === 'class' ? 'class' : 'all';
  const ps = scope === 'class' ? s.passives[cls] : s.passives._all;
  const scopeToggle = segmented([['all', i18n.t('all_classes')], ['class', ent(ctx, cls)]], scope, (v) => state.set({ pscope: v }), i18n.t('scope'));
  for (const which of ['p1', 'p2']) {
    const el = chartBox('', { 'data-testid': `forest-${which}` });
    const cells = ps ? ps[which] : {};
    const ref = wmean(cells);
    const note = forest(ctx, el, runItems(ctx, cells, which === 'p1' ? 'passive1' : 'passive2'),
      { xMin: 0, xMax: 12, ref, refLabel: i18n.t('mean_in_subset'), fmt: num1, unit: 'runs', aria: i18n.t('ch_' + which + '_title') });
    grid.append(card({ title: i18n.t('ch_' + which + '_title'), source: src(ctx, which === 'p1' ? 'final' : 'final_ge1'),
      tools: which === 'p1' ? scopeToggle : null, body: el,
      note: [note, i18n.t('ch_' + which + '_note', { n: i18n.num(ps ? ps['n_' + which] : 0) })].filter(Boolean).join(' '),
      cls: 'qs-col-6', testid: `ch-${which}` }));
  }
  grid.append(h('div', { class: 'qs-col-12 qs-note', 'data-testid': 'ch-e17-note', html: i18n.t('ch_e17_note') }));
}
