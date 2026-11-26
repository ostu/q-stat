"""Vendor a pinned Apache ECharts build into web/assets/vendor/echarts (no runtime CDN dependency).

    python tools/vendor_echarts.py [version]

Downloads the npm tarball, verifies its SHA-512 against the npm registry `dist.integrity`, extracts
dist/echarts.min.js plus LICENSE and NOTICE (Apache-2.0 requires shipping them).
"""
import base64
import hashlib
import io
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

VERSION = sys.argv[1] if len(sys.argv) > 1 else "6.1.0"
DEST = Path(__file__).resolve().parents[1] / "web" / "assets" / "vendor" / "echarts"
UA = {"User-Agent": "q-stat-revival-vendor/1.0"}


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


meta = json.loads(get(f"https://registry.npmjs.org/echarts/{VERSION}"))
tgz = get(meta["dist"]["tarball"])
algo, b64 = meta["dist"]["integrity"].split("-", 1)
assert algo == "sha512" and hashlib.sha512(tgz).digest() == base64.b64decode(b64), "integrity mismatch"
DEST.mkdir(parents=True, exist_ok=True)
with tarfile.open(fileobj=io.BytesIO(tgz), mode="r:gz") as t:
    for inner, name in (("package/dist/echarts.min.js", "echarts.min.js"), ("package/LICENSE", "LICENSE"),
                        ("package/NOTICE", "NOTICE")):
        (DEST / name).write_bytes(t.extractfile(inner).read())
(DEST / "VERSION.json").write_text(json.dumps({"package": "echarts", "version": VERSION,
                                               "tarball": meta["dist"]["tarball"],
                                               "integrity": meta["dist"]["integrity"],
                                               "license": meta.get("license")}, indent=1) + "\n")
print(f"vendored echarts {VERSION} -> {DEST}")
