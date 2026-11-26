"""Minimal GeoJSON simplification (Q-Stat common, stdlib only).

Douglas–Peucker per ring + coordinate rounding. Not topology-preserving: adequate for small-scale
choropleths (world / country overview), not for analysis of shared borders.
"""
from __future__ import annotations


def _perp(p, a, b):
    (x, y), (x1, y1), (x2, y2) = p, a, b
    dx, dy = x2 - x1, y2 - y1
    if dx == 0 and dy == 0:
        return ((x - x1) ** 2 + (y - y1) ** 2) ** 0.5
    return abs(dy * x - dx * y + x2 * y1 - y2 * x1) / (dx * dx + dy * dy) ** 0.5


def douglas_peucker(points, tol):
    if len(points) < 3:
        return list(points)
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        s, e = stack.pop()
        dmax, idx = 0.0, -1
        for i in range(s + 1, e):
            d = _perp(points[i], points[s], points[e])
            if d > dmax:
                dmax, idx = d, i
        if dmax > tol and idx > 0:
            keep[idx] = True
            stack.append((s, idx))
            stack.append((idx, e))
    return [p for p, k in zip(points, keep) if k]


def simplify_ring(ring, tol, decimals):
    pts = douglas_peucker(ring, tol)
    out = []
    for x, y in pts:
        q = [round(x, decimals), round(y, decimals)]
        if not out or out[-1] != q:
            out.append(q)
    if out and out[0] != out[-1]:
        out.append(out[0])
    return out if len(out) >= 4 else None


def simplify_geometry(geom, tol, decimals=2):
    """Returns simplified geometry or None if it collapses. Supports Polygon / MultiPolygon."""
    if geom is None:
        return None
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    out = []
    for poly in polys:
        rings = []
        for i, ring in enumerate(poly):
            r = simplify_ring(ring, tol, decimals)
            if r is None:
                if i == 0:
                    rings = []
                    break
                continue
            rings.append(r)
        if rings:
            out.append(rings)
    if not out:
        # keep tiny islands visible: fall back to bounding box of the largest outer ring
        ring = max((p[0] for p in polys), key=len)
        xs, ys = [p[0] for p in ring], [p[1] for p in ring]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        out = [[[[round(x0, decimals), round(y0, decimals)], [round(x1, decimals), round(y0, decimals)],
                 [round(x1, decimals), round(y1, decimals)], [round(x0, decimals), round(y1, decimals)],
                 [round(x0, decimals), round(y0, decimals)]]]]
    return {"type": "MultiPolygon", "coordinates": out} if len(out) > 1 else {"type": "Polygon", "coordinates": out[0]}
