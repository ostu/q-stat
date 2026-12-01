// Map of measured points: district outlines from OpenStreetMap (ODbL) and stations coloured by their mean PM2.5 in
// the selection. Only measured points are drawn — no interpolation between stations (methodology §6).
import { h } from '../../../components/core.js';
import { binColor, NOT_COMPARABLE, chartBox } from './common.js';

export function mapChart(ctx, { cls = 'qs-chart--xl', choropleth = false, onPick, highlight = [], values = null } = {}) {
  const { i18n, meta, host } = ctx; const m = ctx.m;
  const el = chartBox(cls);
  el.setAttribute('data-testid', 'map');
  const ev0 = m.ev;
  // with `values` (Geography map mode) the points take the mode's values; districts keep the evaluation
  const ev = values ? { ...ev0, stations: Object.fromEntries(Object.entries(ev0.stations).map(([k, e]) => {
    const v = values.get(k);
    return [k, v ? { ...e, mean: v.mean, comparable: true, coverage: v.cov, n_days: v.n } : { ...e, comparable: false }];
  })) } : ev0;
  const st = ctx.stations(m.net).filter((s) => ev.stations[s.key] && ev.stations[s.key].n_days > 0);
  const dist = ctx.state.get('district');
  const item = host.mount(el, (tk) => {
    const dark = document.documentElement.getAttribute('data-theme') === 'dark';
    const regions = meta.districts.map((d) => {
      const e = ev.districts[d.id];
      const fill = choropleth && e && e.comparable ? binColor(e.mean) : (dark ? '#1b2430' : '#f4f6f9');
      return { name: d.id, itemStyle: { areaColor: fill, opacity: choropleth ? 0.55 : 1,
        borderColor: dist === d.id ? tk.accent : (dark ? '#5d6a7b' : '#9aa4b2'), borderWidth: dist === d.id ? 2.2 : 1 } };
    });
    const pts = st.map((s) => {
      const e = ev.stations[s.key];
      const hl = highlight.includes(s.key);
      return { name: s.name, value: [s.lon, s.lat, e.mean], key: s.key,
        symbol: s.net === 'reference' ? 'diamond' : 'circle',
        symbolSize: hl ? 18 : (s.net === 'reference' ? 14 : 10),
        itemStyle: e.comparable ? { color: binColor(e.mean), borderColor: hl ? tk.accent : (dark ? '#111' : '#333'), borderWidth: hl ? 3 : 0.8 }
          : { color: 'transparent', borderColor: NOT_COMPARABLE, borderWidth: 1.6 } };
    });
    return {
      tooltip: { trigger: 'item', formatter: (p) => {
        if (p.seriesType === 'map') {
          const e = ev.districts[p.name];
          return `<b>${ctx.distName(p.name)}</b><br>` + (e ? `${i18n.t('mean')}: ${i18n.num(e.mean, 1)} ${i18n.t('u')} · ${i18n.t('stations_n', { n: e.stations })}${e.comparable ? '' : '<br>' + i18n.t('not_comparable')}` : i18n.t('no_comparable_stations'));
        }
        const s = ctx.byKey[p.data.key]; const e = ev.stations[s.key];
        return `<b>${s.name}</b><br>${ctx.distName(s.district)} · ${i18n.t('prov_' + s.provider)}<br>`
          + `${i18n.t('mean')}: <b>${i18n.num(e.mean, 1)}</b> ${i18n.t('u')} · ${i18n.t('median')}: ${i18n.num(e.median, 1)}<br>`
          + `${i18n.t('days_above_15')}: ${i18n.pct(e.share_15 ?? 0, 0)} · ${i18n.t('coverage')}: ${i18n.pct(e.coverage, 0)}<br>`
          + `${i18n.t('station_period')}: ${i18n.date(s.first)} – ${i18n.date(s.last)}`
          + (e.comparable ? '' : `<br><i>${i18n.t('not_comparable')}</i>`);
      } },
      geo: { map: 'almaty-districts', roam: true, left: 6, right: 6, top: 6, bottom: 18,
        regions, itemStyle: { areaColor: dark ? '#1b2430' : '#f4f6f9', borderColor: dark ? '#5d6a7b' : '#9aa4b2' },
        label: { show: true, color: tk.muted, fontSize: 11, formatter: (p) => ctx.distName(p.name) },
        emphasis: { label: { show: true, color: tk.text }, itemStyle: { areaColor: dark ? '#243040' : '#e8eef7' } },
        select: { disabled: true }, scaleLimit: { min: 0.8, max: 12 } },
      series: [{ type: 'scatter', id: 'stations', coordinateSystem: 'geo', z: 5, data: pts, animation: false,
        emphasis: { scale: 1.4 } }],
      graphic: [{ type: 'text', right: 6, bottom: 4, style: { text: base(meta), fill: tk.muted, fontSize: 10 } }],
    };
  }, { aria: i18n.t('map_aria') });
  item.chart.on('click', (p) => {
    if (p.seriesId === 'stations' && p.data?.key) onPick ? onPick(p.data.key) : ctx.state.set({ station: p.data.key });
    else if (p.componentType === 'geo' && p.name) ctx.state.set({ district: ctx.state.get('district') === p.name ? 'all' : p.name, station: '' });
  });
  return el;
}

const base = () => '© OpenStreetMap contributors (ODbL)';

export function mapNote(ctx) {
  return h('div', { class: 'qs-card__note', html: ctx.i18n.t('map_note') });
}
