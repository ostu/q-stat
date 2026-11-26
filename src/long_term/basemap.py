"""Local OpenStreetMap basemap for Vladivostok (coastline, main roads, place names) — no tiles, no runtime requests.

Obtained once (2026-11-26) with a single Overpass API query (public endpoint, User-Agent identified, retried with
backoff after HTTP 502 as its policy asks); the raw response is cached outside Git and pinned by SHA-256.
Data © OpenStreetMap contributors, ODbL 1.0. The derived file web/assets/geo/vladivostok-osm.json is a Produced
Work / derivative database under ODbL: attribution is shown in the report and the file carries the licence notice.

    python -m src.long_term.basemap      # rebuild the derived basemap from the pinned raw extract
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "long_term" / "osm" / "vladivostok_overpass.json"
RAW_SHA256 = "8fc0992a4ef3611d0c89417ee907a8703c4af29de99369b349d17e1e4af4a93f"
OUT = ROOT / "web" / "assets" / "geo" / "vladivostok-osm.json"
BBOX = (42.95, 131.75, 43.40, 132.25)  # south, west, north, east
QUERY = ('[out:json][timeout:120];(way["natural"="coastline"](42.95,131.75,43.40,132.25);'
         'way["highway"~"^(motorway|trunk|primary|secondary)$"](42.95,131.75,43.40,132.25);'
         'node["place"~"^(city|town|suburb|island)$"](42.95,131.75,43.40,132.25);'
         'relation["boundary"="administrative"]["admin_level"="6"]["name"~"Владивосток"];);out geom;')
ROAD_CLASS = {"motorway": 1, "trunk": 1, "primary": 2, "secondary": 3}
TOL = {"coast": 0.00025, 1: 0.0002, 2: 0.0002, 3: 0.00025}   # Douglas–Peucker tolerance, degrees (~20–25 m)


def _dp(points, tol):
    """Iterative Douglas–Peucker simplification of a polyline [[lon, lat], ...]."""
    if len(points) < 3:
        return points
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (x1, y1), (x2, y2) = points[a], points[b]
        dx, dy = x2 - x1, y2 - y1
        norm = (dx * dx + dy * dy) ** 0.5 or 1e-12
        best, idx = 0.0, None
        for i in range(a + 1, b):
            x0, y0 = points[i]
            d = abs(dy * x0 - dx * y0 + x2 * y1 - y2 * x1) / norm
            if d > best:
                best, idx = d, i
        if idx is not None and best > tol:
            keep[idx] = True
            stack += [(a, idx), (idx, b)]
    return [p for p, k in zip(points, keep) if k]


def build(raw_path: Path = RAW, out_path: Path = OUT) -> dict:
    raw = raw_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RAW_SHA256:
        raise RuntimeError("OSM extract changed: SHA-256 mismatch")
    d = json.loads(raw)
    coast, roads, places = [], [], []
    for e in d["elements"]:
        tags = e.get("tags", {})
        if e["type"] == "way" and e.get("geometry"):
            pts = [[round(p["lon"], 5), round(p["lat"], 5)] for p in e["geometry"]]
            if tags.get("natural") == "coastline":
                pts = _dp(pts, TOL["coast"])
                if len(pts) >= 2:
                    coast.append(pts)
            elif tags.get("highway") in ROAD_CLASS:
                c = ROAD_CLASS[tags["highway"]]
                pts = _dp(pts, TOL[c])
                if len(pts) >= 2:
                    roads.append({"c": c, "p": pts, "bridge": 1 if tags.get("bridge") == "yes" else 0})
        elif e["type"] == "node" and tags.get("place") in ("city", "town", "suburb", "island") and tags.get("name"):
            places.append({"name": tags["name"], "name_en": tags.get("name:en") or "", "kind": tags["place"],
                           "lon": round(e["lon"], 5), "lat": round(e["lat"], 5)})
    out = {
        "licence": "Data © OpenStreetMap contributors, available under the Open Database License (ODbL) 1.0: "
                   "https://www.openstreetmap.org/copyright. Derived (simplified) extract.",
        "attribution": "© OpenStreetMap contributors (ODbL)",
        "osm_base": d.get("osm3s", {}).get("timestamp_osm_base"),
        "bbox": BBOX, "coast": coast, "roads": roads, "places": places,
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return {"coast": len(coast), "roads": len(roads), "places": len(places), "bytes": out_path.stat().st_size,
            "osm_base": out["osm_base"]}


if __name__ == "__main__":
    print(build())
