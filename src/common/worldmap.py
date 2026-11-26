"""World base map from Natural Earth Admin-0 (public domain) for ECharts (Q-Stat common).

Each output feature carries `name` (unique key used by ECharts), `iso3` (resolved code or None) and
`ne` (Natural Earth ADMIN name, English). ISO3 resolution: ISO_A3 → ISO_A3_EH → ADM0_A3, with explicit
fixes. Features are geometry only: their names do not express any position on the legal status of a
territory; statistical attribution is decided by the data source mapping, not by the map.
"""
from __future__ import annotations

import json
from pathlib import Path

from .geo import simplify_geometry

ADM0_FIX = {"KOS": "XKX"}   # Natural Earth uses KOS for Kosovo; UN / JHU-normalised code is XKX


def resolve_iso3(props: dict):
    for k in ("ISO_A3", "ISO_A3_EH"):
        v = props.get(k)
        if v and v != "-99":
            return ADM0_FIX.get(v, v)
    v = props.get("ADM0_A3")
    return ADM0_FIX.get(v, v) if v and v != "-99" else None


def build(path: Path, tol=0.04, decimals=2):
    src = json.loads(path.read_text(encoding="utf-8"))
    feats, seen = [], set()
    for f in src["features"]:
        p = f["properties"]
        iso3 = resolve_iso3(p)
        key = iso3 or p.get("ADM0_A3")
        if key in seen:
            key = f"{key}_{p.get('ADM0_A3')}"
        seen.add(key)
        geom = simplify_geometry(f["geometry"], tol, decimals)
        if geom is None:
            continue
        feats.append({"type": "Feature", "properties": {"name": key, "iso3": iso3, "ne": p.get("ADMIN")},
                      "geometry": geom})
    return {"type": "FeatureCollection", "features": feats}
