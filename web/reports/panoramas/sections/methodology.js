// Section 4 — Data and methodology: project history since 2013, the 2020 publication, manual collection, granularity,
// the 12 errors P1–P12 and fixes, interpolation and rounding, limits of interpretation, photos and reviews context
// (Google and Yandex kept separate, never mixed with panorama views), Stage 10b plans.
import { h } from '../../../components/core.js';
import { renderCatalogMethodology } from './mecatalog.js';
import { card, table } from './common.js';

const ERRORS = ['P1', 'P2', 'P3', 'P4', 'P5', 'P6', 'P7', 'P8', 'P9', 'P10', 'P11', 'P12'];

export function render(main, ctx) {
  const { i18n, model } = ctx;
  const M = model.meta;
  const hist = [[M.profile_start, i18n.t('h_start')], [M.published, i18n.t('h_pub')], ['2022-12-14', i18n.t('h_last_pan')], [M.last_obs, i18n.t('h_last')]];
  const ctxRows = ['Photos', 'Photos_views', 'Reviews_views', 'Reviews_views_yandex'].map((k) => {
    const L = M.last[k];
    return [{ t: i18n.t('m_' + k), l: true }, L ? (L.rounded_to > 1 ? '≈ ' : '') + i18n.num(L.value) : '—', L ? i18n.date(L.date) : '—', M.n_obs[k]];
  });
  main.append(h('div', { class: 'qs-grid' },
    card({ title: i18n.t('me_history_title'), cls: 'qs-col-6', testid: 'me-1',
      body: h('ol', { class: 'pan-history' }, hist.map(([d, txt]) => h('li', {}, h('b', {}, i18n.date(d)), ' — ', txt))) }),
    card({ title: i18n.t('me_collect_title'), cls: 'qs-col-6', testid: 'me-2', body: h('div', { class: 'qs-prose', html: i18n.t('me_collect_html', { n: i18n.num(M.n_snapshots) }) }) }),
    card({ title: i18n.t('me_err_title'), testid: 'me-3', note: i18n.t('me_err_note'),
      body: table([i18n.t('col_id'), { t: i18n.t('col_error'), l: true }, { t: i18n.t('col_fix'), l: true }],
        ERRORS.map((e) => [e, { t: i18n.t('err_' + e), l: true }, { t: i18n.t('fix_' + e), l: true }]), 'errors-table') }),
    card({ title: i18n.t('me_interp_title'), cls: 'qs-col-6', testid: 'me-4', body: h('div', { class: 'qs-prose', html: i18n.t('me_interp_html', {
      u: i18n.num(M.precision.Panoramas_views?.unit || 100000), since: M.precision.Panoramas_views ? i18n.date(M.precision.Panoramas_views.since) : '—',
      pu: i18n.num(M.precision.Panoramas?.unit || 100), psince: M.precision.Panoramas ? i18n.date(M.precision.Panoramas.since) : '—' }) }) }),
    card({ title: i18n.t('me_limits_title'), cls: 'qs-col-6', testid: 'me-5', body: h('div', { class: 'qs-prose', html: i18n.t('me_limits_html') }) }),
    card({ title: i18n.t('me_context_title'), testid: 'me-6', note: i18n.t('me_context_note'),
      body: table([{ t: i18n.t('col_metric'), l: true }, i18n.t('col_last'), i18n.t('col_last_date'), i18n.t('col_obs')], ctxRows, 'context-table') }),
    card({ title: i18n.t('me_10b_title'), testid: 'me-7', body: h('div', { class: 'qs-prose', html: i18n.t('me_10b_html') }) }),
    card({ title: i18n.t('me_privacy_title'), testid: 'me-8', body: h('div', { class: 'qs-prose', html: i18n.t('me_privacy_html') }) })));
  if (model.catalog) renderCatalogMethodology(main, ctx);     // Stage 10b catalogue methodology
}
