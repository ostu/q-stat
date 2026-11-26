// Lambert azimuthal equal-area projection (sphere) shared by the Python pipeline (src/dtp/build.py) and ECharts.
// Reusable for any Q-Stat map of a large country: equal-area cells and a less distorted shape than equirectangular.
const D2R = Math.PI / 180;

export function makeLaea({ lat0 = 60, lon0 = 100, R = 6371.0088 } = {}) {
  const p0 = lat0 * D2R, sinP0 = Math.sin(p0), cosP0 = Math.cos(p0);
  const forward = (lon, lat) => {
    const p = lat * D2R, l = (lon - lon0) * D2R;
    const k = Math.sqrt(2 / (1 + sinP0 * Math.sin(p) + cosP0 * Math.cos(p) * Math.cos(l)));
    return [R * k * Math.cos(p) * Math.sin(l), R * k * (cosP0 * Math.sin(p) - sinP0 * Math.cos(p) * Math.cos(l))];
  };
  const inverse = (x, y) => {
    const rho = Math.hypot(x, y);
    if (rho < 1e-9) return [lon0, lat0];
    const c = 2 * Math.asin(Math.min(1, rho / (2 * R)));
    const lat = Math.asin(Math.cos(c) * sinP0 + (y * Math.sin(c) * cosP0) / rho) / D2R;
    const lon = lon0 + Math.atan2(x * Math.sin(c), rho * cosP0 * Math.cos(c) - y * sinP0 * Math.sin(c)) / D2R;
    return [((lon + 540) % 360) - 180, lat];
  };
  // ECharts geo/map `projection` option: projected y grows upwards, screen y downwards → negate
  const echartsProjection = {
    project: (pt) => { const [x, y] = forward(pt[0], pt[1]); return [x, -y]; },
    unproject: (pt) => inverse(pt[0], -pt[1]),
  };
  return { forward, inverse, echartsProjection };
}
