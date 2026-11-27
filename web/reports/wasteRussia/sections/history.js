// Section 8 — Project history: the 2019 team project «Экосеть» (team «Путёвка»). Facts only from preserved materials and
// public sources; no names, no results or awards that are not confirmed, no simulated data as data, no third-party images.
// All texts are i18n keys (hist_*), so the section can be refined point by point (WR-1, WR-2).
import { h } from '../../../components/core.js';
import { card, table } from './common.js';

const TIMELINE = ['t1', 't2', 't3', 't4', 't5', 't6', 't7'];
const COMPARE = ['geo', 'real', 'sim', 'product', 'roles'];
const MATERIALS = ['post1', 'post2', 'repo1', 'repo2', 'pres', 'pbi'];

export function render(main, ctx) {
  const { i18n } = ctx;
  main.append(h('div', { class: 'qs-grid' },
    h('div', { class: 'qs-col-12 qs-info', 'data-testid': 'hi-intro', html: i18n.t('hi_intro') }),
    card({ title: i18n.t('hi_timeline_title'), cls: 'qs-col-6', testid: 'hi-timeline',
      body: h('ol', { class: 'wr-timeline' }, TIMELINE.map((k) => h('li', { html: i18n.t('hist_' + k) }))) }),
    card({ title: i18n.t('hi_product_title'), cls: 'qs-col-6', testid: 'hi-product', body: h('div', { class: 'qs-prose', html: i18n.t('hi_product_html') }) }),
    card({ title: i18n.t('hi_compare_title'), testid: 'hi-compare', body: table([{ t: '', l: true }, { t: i18n.t('hi_col_regional'), l: true }, { t: i18n.t('hi_col_final'), l: true }],
      COMPARE.map((k) => [{ t: i18n.t('hi_cmp_' + k), l: true }, { t: i18n.t('hi_cmp_' + k + '_r'), l: true }, { t: i18n.t('hi_cmp_' + k + '_f'), l: true }]), 'history-compare') }),
    card({ title: i18n.t('hi_sim_title'), cls: 'qs-col-6', testid: 'hi-sim', body: h('div', { class: 'qs-prose', html: i18n.t('hi_sim_html') }) }),
    card({ title: i18n.t('hi_mat_title'), cls: 'qs-col-6', testid: 'hi-materials', body: h('ul', { class: 'wr-timeline' }, MATERIALS.map((k) => h('li', { html: i18n.t('hi_mat_' + k) }))) }),
    card({ title: i18n.t('hi_open_title'), cls: 'qs-col-12 wr-pending', testid: 'hi-open', body: h('div', { class: 'qs-prose', html: i18n.t('hi_open_html') }) })));
}
