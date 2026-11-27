// Shared helpers for the Stage 10b catalogue sections (Street View Publish API snapshot).
// Privacy: the browser data (data/catalog.json) holds GEOGRAPHY and TIME aggregates in separate sets; no section
// offers a filter that combines a place with a time. The only filter shared by all catalogue sections is the set
// («whole catalogue» / «API status PUBLISHED»), which is neither a place nor a time.
import { h } from '../../../components/core.js';
import { select } from '../../../components/widgets.js';

export const CAT_COLORS = { all: '#1f5fbf', pub: '#009e73', rej: '#d55e00', accent: '#e69f00', grid1: '#1f5fbf', grid5: '#cc79a7', grid25: '#8c8c8c' };

export const catSetKey = (ctx) => (ctx.state.get('cset') === 'published' ? 'published' : 'all');
export const catSet = (ctx) => ctx.model.catalog.sets[catSetKey(ctx)];

/** «as of» + source label of the catalogue */
export function catSource(ctx) {
  const { i18n, model } = ctx;
  return i18n.t('src_catalog', { date: i18n.date(model.catalog.meta.export_date) });
}

export function setFilter(ctx, extra = []) {
  const { i18n, state } = ctx;
  return h('div', { class: 'qs-card qs-col-12 qs-controls', style: { marginBottom: 0 } },
    select([['all', i18n.t('cset_all')], ['published', i18n.t('cset_published')]], catSetKey(ctx), (v) => state.set({ cset: v }),
      i18n.t('cset'), { 'data-testid': 'f-cset' }),
    ...extra,
    h('span', { class: 'qs-card__sub', 'data-testid': 'cset-note' }, i18n.t(catSetKey(ctx) === 'published' ? 'cset_published_note' : 'cset_all_note')));
}

export function kpiBox(label, value, meta, testid, cls = 'qs-col-3') {
  return h('div', { class: `qs-card ${cls} qs-kpi`, 'data-testid': testid },
    h('span', { class: 'qs-kpi__label' }, label), h('span', { class: 'qs-kpi__value' }, value), meta ? h('span', { class: 'qs-kpi__meta', html: meta }) : null);
}

export const name = (i18n, item) => (i18n.lang === 'ru' ? item.ru : item.en) || item.en || item.ru;

export function binLabel(i18n, b) {
  return b.to_excl ? `${i18n.compact(b.from)}–${i18n.compact(b.to_excl - 1)}` : `${i18n.compact(b.from)}+`;
}
