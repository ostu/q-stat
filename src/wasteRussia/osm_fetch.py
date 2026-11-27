"""OpenStreetMap recycling facilities in Russia (amenity=recycling) — one reproducible Overpass query (Stage 16).

    python -m src.wasteRussia.osm_fetch            # skips if a snapshot is already locked
    python -m src.wasteRussia.osm_fetch --new      # a new dated snapshot (the old one is kept)

One query, `out center tags` (nodes, ways and relations; ways/relations get their centre point). Public Overpass instances
are tried in order with exponential backoff (60 s, 120 s, 240 s …) so that the load stays at one request at a time.
The raw response is stored outside Git in data/raw/osm/; the query, endpoint, OSM data timestamp (osm3s), size and
SHA-256 go to src/wasteRussia/osm_lock.json. Data © OpenStreetMap contributors, ODbL 1.0.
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
RAW = ROOT / "data" / "raw" / "osm"
LOCK = Path(__file__).with_name("osm_lock.json")
ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter",
             "https://overpass.kumi.systems/api/interpreter"]
UA = "Q-Stat research (static report; single query)"
# Russia (admin_level 2) and the Crimea areas by ISO 3166-2 (whatever their admin_level in OSM): the report uses the 85
# subjects of the Rosprirodnadzor publication; every object is later assigned to a subject by point-in-polygon.
QUERY = """[out:json][timeout:900];
(area["ISO3166-1"="RU"]["admin_level"="2"];
 area["ISO3166-2"="UA-43"]; area["ISO3166-2"="UA-40"]; area["ISO3166-2"="RU-CR"]; area["ISO3166-2"="RU-SEV"];)->.a;
nwr["amenity"="recycling"](area.a);
out center tags;"""


def post(url: str, query: str) -> bytes:
    data = urllib.parse.urlencode({"data": query}).encode()
    req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=1000) as r:
        return r.read()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--new", action="store_true")
    ap.add_argument("--attempts", type=int, default=6)
    a = ap.parse_args(argv)
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {}
    if lock.get("status") == "ok" and (ROOT / lock["path"]).exists() and not a.new:
        print("[osm] snapshot already locked:", lock["path"])
        return
    RAW.mkdir(parents=True, exist_ok=True)
    wait, last = 60, None
    for i in range(a.attempts):
        url = ENDPOINTS[i % len(ENDPOINTS)]
        try:
            body = post(url, QUERY)
            d = json.loads(body)
            if not d.get("elements"):
                raise ValueError(f"empty response: {str(d.get('remark', ''))[:200]}")
            if "remark" in d and "error" in str(d["remark"]).lower():
                raise ValueError(str(d["remark"])[:200])
            stamp = d.get("osm3s", {}).get("timestamp_osm_base", "")
            dest = RAW / f"recycling_ru_{stamp[:10] or dt.date.today().isoformat()}.json"
            dest.write_bytes(body)
            lock = {"status": "ok", "path": str(dest.relative_to(ROOT)).replace("\\", "/"), "endpoint": url, "query": QUERY,
                    "osm_base_timestamp": stamp, "retrieved": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                    "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest(), "elements": len(d["elements"]),
                    "licence": "ODbL 1.0 — © OpenStreetMap contributors (https://www.openstreetmap.org/copyright)"}
            LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            print(f"[osm] {len(d['elements'])} elements from {url}, OSM base {stamp}")
            return
        except Exception as e:  # noqa: BLE001 — network errors are reported and retried with backoff
            last = f"{url}: {type(e).__name__}: {str(e)[:160]}"
            print(f"[osm] attempt {i + 1} failed — {last}; waiting {wait} s", flush=True)
            time.sleep(wait)
            wait *= 2
    LOCK.write_text(json.dumps({"status": "failed", "last_error": last, "query": QUERY}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    sys.exit(f"[osm] all attempts failed: {last}")


if __name__ == "__main__":
    main()
