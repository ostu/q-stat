"""CS2 Tournament Analytics — the ninth Q-Stat report, taken from the pinned build of the CS2 repository.

The CS2 repository (ostu/cs2-tournament-analytics) is the single source of truth for the ratings, the data and the
report interface. Q-Stat never recalculates anything: it copies the build `release/<variant>/` that is pinned in
site/content/cs2_source.json, after checking
  * the SHA-256 of manifest.json against the pin;
  * the SHA-256 of every file against the manifest;
  * that the bundled ECharts is byte-identical to the shared copy (web/assets/vendor/echarts) — the bundle's copy
    is then not duplicated and the page loads the shared one.
The page gets the Q-Stat metadata and the #qs-site block (the report shows the site bar when it finds it).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from . import config as C

LOCK = C.CONTENT / "cs2_source.json"
SHARED_ECHARTS = C.WEB / "assets" / "vendor" / "echarts" / "echarts.min.js"
BUNDLE_ECHARTS = "vendor/echarts/echarts.min.js"


class BundleError(SystemExit):
    pass


def lock() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8"))


def bundle_dir(variant: str | None = None) -> Path:
    lk = lock()
    return (C.ROOT / lk["release_dir"]).resolve() / (variant or lk["local_variant"])


def available(variant: str | None = None) -> bool:
    return (bundle_dir(variant) / "manifest.json").exists()


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def verify(variant: str | None = None) -> dict:
    """Check the pinned build; returns the manifest. Raises BundleError on any mismatch."""
    lk = lock()
    variant = variant or lk["local_variant"]
    d = bundle_dir(variant)
    raw = (d / "manifest.json").read_bytes()
    if _sha(raw) != lk["manifests"][variant]:
        raise BundleError(f"CS2 {variant}: manifest.json does not match the pin in cs2_source.json")
    m = json.loads(raw)
    if m["source_commit"] != lk["source_commit"] or m["bundle_version"] != lk["bundle_version"] or m.get("source_dirty"):
        raise BundleError(f"CS2 {variant}: manifest version/commit differs from the pin")
    for rel, sha in m["files"].items():
        p = d / rel
        if not p.is_file() or _sha(p.read_bytes()) != sha:
            raise BundleError(f"CS2 {variant}: file {rel} does not match the manifest")
    if m["files"].get(BUNDLE_ECHARTS) != _sha(SHARED_ECHARTS.read_bytes()):
        raise BundleError("CS2: the bundled ECharts differs from the shared copy — update one of them")
    return m


def files(head_extra: str, title: str, variant: str | None = None) -> dict[str, bytes]:
    """{path inside reports/cs2-tournament/: bytes} for the site build."""
    m = verify(variant)
    d = bundle_dir(variant)
    out = {}
    for rel in m["files"]:
        if rel.startswith("vendor/"):
            continue   # the shared ECharts and its licence files are already in /assets/vendor/echarts/
        out[rel] = (d / rel).read_bytes()
    html = out["index.html"].decode("utf-8")
    html = html.replace('<script src="vendor/echarts/echarts.min.js"></script>', '<script src="../../assets/vendor/echarts/echarts.min.js"></script>', 1)
    html = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", html, count=1, flags=re.S)
    html = re.sub(r'<meta name="description"[^>]*>\n?', "", html, count=1)
    html = html.replace("</head>", head_extra + "\n</head>", 1)
    assert 'src="vendor/' not in html and "<script>" not in html
    out["index.html"] = html.encode("utf-8")
    out["manifest.json"] = (d / "manifest.json").read_bytes()
    return out
