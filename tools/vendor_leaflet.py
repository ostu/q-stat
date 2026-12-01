"""Vendor a pinned Leaflet build into web/assets/vendor/leaflet (no runtime CDN dependency).

    python tools/vendor_leaflet.py [version]

Downloads the npm tarball, verifies its SHA-512 against the npm registry `dist.integrity`, extracts
dist/leaflet.js, dist/leaflet.css and LICENSE (BSD-2-Clause requires shipping it). Map tiles are not vendored: the
Almaty air quality map requests them from tile.openstreetmap.org while the user views the map (OSMF tile policy).
"""
import base64
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = sys.argv[1] if len(sys.argv) > 1 else "1.9.4"
DEST = Path(__file__).resolve().parents[1] / "web" / "assets" / "vendor" / "leaflet"
UA = {"User-Agent": "q-stat-revival-vendor/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


meta = json.loads(get(f"https://registry.npmjs.org/leaflet/{VERSION}"))
tgz = get(meta["dist"]["tarball"])
algo, b64 = meta["dist"]["integrity"].split("-", 1)
assert algo == "sha512" and hashlib.sha512(tgz).digest() == base64.b64decode(b64), "integrity mismatch"
DEST.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
    for inner, name in (("package/dist/leaflet.js", "leaflet.js"), ("package/dist/leaflet.css", "leaflet.css"),
                        ("package/LICENSE", "LICENSE")):
        (DEST / name).write_bytes(t.extractfile(inner).read())
(DEST / "VERSION.json").write_text(json.dumps({"package": "leaflet", "version": VERSION,
                                               "tarball": meta["dist"]["tarball"],
                                               "integrity": meta["dist"]["integrity"],
                                               "license": meta.get("license")}, indent=1) + "\n")
print(f"vendored leaflet {VERSION} -> {DEST}")
