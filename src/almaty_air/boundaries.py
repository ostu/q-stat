"""Administrative districts of Almaty from OpenStreetMap — one reproducible Overpass query.

    python -m src.almaty_air.boundaries          # skips the download if the locked snapshot is present
    python -m src.almaty_air.boundaries --new    # a new snapshot (re-writes osm_lock.json)

The eight districts of the city (admin_level = 6 inside the city relation 2465058 «Алматы») are fetched by their
relation ids with `out geom`; outer and inner ways are stitched into closed rings here (no external GIS library).
The raw response is stored outside Git (data/raw/almaty-air/osm/); query, endpoint, OSM timestamp and SHA-256 go to
src/almaty_air/osm_lock.json. Data © OpenStreetMap contributors, ODbL 1.0.

The boundaries are those of the snapshot date and are applied to the whole period (limitation documented in the
methodology): a station is assigned to the district whose polygon contains its coordinates.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "almaty-air" / "osm" / "districts_overpass.json"
LOCK = Path(__file__).with_name("osm_lock.json")
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter"]
UA = "Q-Stat research (static report; single query)"
CITY_RELATION = 2465058
# relation id -> (district id used in the report, RU name, EN name); names follow the official Russian spelling
DISTRICTS = {
    3072216: ("alatau", "Алатауский", "Alatau"),
    3072807: ("almaly", "Алмалинский", "Almaly"),
    3072808: ("auezov", "Ауэзовский", "Auezov"),
    3390291: ("bostandyk", "Бостандыкский", "Bostandyk"),
    3072130: ("zhetysu", "Жетысуский", "Zhetysu"),
    3072217: ("medeu", "Медеуский", "Medeu"),
    5460063: ("nauryzbay", "Наурызбайский", "Nauryzbay"),
    3072001: ("turksib", "Турксибский", "Turksib"),
}
QUERY = "[out:json][timeout:180];rel(id:" + ",".join(str(i) for i in [CITY_RELATION, *DISTRICTS]) + ");out geom;"


def post(url: str, query: str) -> bytes:
    data = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def download(attempts: int = 4) -> None:
    last = None
    for i in range(attempts):
        for ep in ENDPOINTS:
            try:
                body = post(ep, QUERY)
                json.loads(body)
                RAW.parent.mkdir(parents=True, exist_ok=True)
                RAW.write_bytes(body)
                d = json.loads(body)
                LOCK.write_text(json.dumps({
                    "query": QUERY, "endpoint": ep, "osm_base": d.get("osm3s", {}).get("timestamp_osm_base"),
                    "retrieved": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                    "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "licence": "ODbL 1.0",
                    "attribution": "© OpenStreetMap contributors"}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
                return
            except Exception as e:   # noqa: BLE001 - try the next public endpoint
                last = e
        time.sleep(60 * 2 ** i)
    raise SystemExit(f"Overpass failed: {last}")


def load() -> dict:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    body = RAW.read_bytes()
    if hashlib.sha256(body).hexdigest() != lock["sha256"]:
        raise SystemExit(f"{RAW} does not match osm_lock.json; run with --new to take a new snapshot")
    return json.loads(body)


def _key(p):
    return (round(p[0], 7), round(p[1], 7))


def stitch(ways: list[list[tuple]]) -> list[list[tuple]]:
    """Join open way segments sharing end points into closed rings (OSM multipolygon assembly)."""
    segs = [list(w) for w in ways if len(w) >= 2]
    rings = []
    while segs:
        ring = segs.pop(0)
        guard = 0
        while _key(ring[0]) != _key(ring[-1]) and segs and guard < 10000:
            guard += 1
            end = _key(ring[-1])
            for i, s in enumerate(segs):
                if _key(s[0]) == end:
                    ring += s[1:]
                elif _key(s[-1]) == end:
                    ring += s[::-1][1:]
                else:
                    continue
                segs.pop(i)
                break
            else:
                break
        if _key(ring[0]) == _key(ring[-1]) and len(ring) >= 4:
            rings.append(ring)
    return rings


def ring_area(ring) -> float:
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:]))


def point_in_ring(lon: float, lat: float, ring) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def point_in_polygon(lon: float, lat: float, polygon: list) -> bool:
    """polygon = [outer, hole1, ...] (GeoJSON Polygon coordinates)."""
    return point_in_ring(lon, lat, polygon[0]) and not any(point_in_ring(lon, lat, h) for h in polygon[1:])


def relation_polygons(rel: dict) -> list:
    outer = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["type"] == "way" and m.get("role") in ("outer", "")]
    inner = [[(p["lon"], p["lat"]) for p in m["geometry"]] for m in rel["members"] if m["type"] == "way" and m.get("role") == "inner"]
    outers, inners = stitch(outer), stitch(inner)
    polys = [[o] for o in sorted(outers, key=lambda r: -abs(ring_area(r)))]
    for h in inners:
        for poly in polys:
            if point_in_ring(*h[0], poly[0]):
                poly.append(h)
                break
    return polys


def districts() -> list[dict]:
    """[{id, osm_id, ru, en, polygons: [[outer, *holes], ...]}] in report order, full resolution."""
    d = load()
    rels = {e["id"]: e for e in d["elements"] if e["type"] == "relation"}
    out = []
    for rid, (key, ru, en) in DISTRICTS.items():
        polys = relation_polygons(rels[rid])
        if not polys:
            raise SystemExit(f"district {key}: no closed ring assembled")
        out.append({"id": key, "osm_id": rid, "ru": ru, "en": en, "polygons": polys})
    return sorted(out, key=lambda x: x["ru"])


def assign(lon: float, lat: float, dists: list[dict]) -> str | None:
    for dd in dists:
        if any(point_in_polygon(lon, lat, p) for p in dd["polygons"]):
            return dd["id"]
    return None


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", action="store_true")
    a = ap.parse_args(argv)
    if a.new or not RAW.exists() or not LOCK.exists():
        download()
    for dd in districts():
        print(dd["id"], dd["ru"], len(dd["polygons"]), "polygon(s)", sum(len(r) for p in dd["polygons"] for r in p), "points")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
