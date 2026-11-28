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
PUBLIC_VARIANTS = ("teams-pseudonymized", "aggregated")   # "full" is local only
# The one trusted rule for the bundle's vendor files (Stage 20e, S20-06): vendor/<x> of the pinned bundle is served
# from /assets/vendor/<x> of the site, and the page loads ECharts from exactly this address.
ECHARTS_SRC = "../../assets/vendor/echarts/echarts.min.js"


def shared_target(rel: str) -> str:
    """Site address of a vendor file of the bundle (never read from an installed manifest)."""
    return "/assets/" + rel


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
    if m.get("variant") != variant:
        raise BundleError(f"CS2: manifest declares variant {m.get('variant')!r}, expected {variant!r}")
    if m["source_commit"] != lk["source_commit"] or m["bundle_version"] != lk["bundle_version"] or m.get("source_dirty"):
        raise BundleError(f"CS2 {variant}: manifest version/commit differs from the pin")
    for rel, sha in m["files"].items():
        p = d / rel
        if not p.is_file() or _sha(p.read_bytes()) != sha:
            raise BundleError(f"CS2 {variant}: file {rel} does not match the manifest")
    if m["files"].get(BUNDLE_ECHARTS) != _sha(SHARED_ECHARTS.read_bytes()):
        raise BundleError("CS2: the bundled ECharts differs from the shared copy — update one of them")
    return m


def files(head_extra: str, title: str, variant: str | None = None, public: bool = False) -> dict[str, bytes]:
    """{path inside reports/cs2-tournament/: bytes} for the site build.

    The upstream manifest is kept as provenance (upstream-manifest.json); manifest.json describes the integrated
    tree that is actually distributed: every file with its SHA-256, the transformations made by Q-Stat and the
    shared files the page loads instead of the bundle's own copies (S20-06)."""
    m = verify(variant)
    if public:
        p = m.get("privacy", {})
        if variant not in PUBLIC_VARIANTS or p.get("real_team_names") or p.get("team_pseudonym_mapping_included"):
            raise BundleError(f"CS2: variant {variant!r} is not publishable (privacy flags in its manifest)")
        if variant == "aggregated" and p.get("player_level_data"):
            raise BundleError("CS2: the aggregated variant declares player-level data")
    d = bundle_dir(variant)
    out = {}
    for rel in m["files"]:
        if rel.startswith("vendor/"):
            continue   # the shared ECharts and its licence files are already in /assets/vendor/echarts/
        out[rel] = (d / rel).read_bytes()
    html = out["index.html"].decode("utf-8")
    html = html.replace('<script src="vendor/echarts/echarts.min.js"></script>', f'<script src="{ECHARTS_SRC}"></script>', 1)
    html = re.sub(r"<title>.*?</title>", f"<title>{title}</title>", html, count=1, flags=re.S)
    html = re.sub(r'<meta name="description"[^>]*>\n?', "", html, count=1)
    html = html.replace("</head>", head_extra + "\n</head>", 1)
    assert 'src="vendor/' not in html and "<script>" not in html
    out["index.html"] = html.encode("utf-8")
    upstream = (d / "manifest.json").read_bytes()
    out["upstream-manifest.json"] = upstream
    shared = {rel: {"replaced_by": shared_target(rel), "sha256": m["files"][rel]} for rel in m["files"] if rel.startswith("vendor/")}
    integrated = {
        "name": "cs2-tournament-analytics (integrated in Q-Stat)", "variant": m["variant"],
        "bundle_version": m["bundle_version"], "source_commit": m["source_commit"],
        "provenance": {"upstream_manifest": "upstream-manifest.json", "upstream_manifest_sha256": hashlib.sha256(upstream).hexdigest(),
                       "pin": "site/content/cs2_source.json"},
        "transformations": {"index.html": "Q-Stat metadata, site links block, title and description replaced; ECharts path points to the shared copy",
                            "vendor/": "not copied — the page loads the byte-identical shared files listed in shared_files"},
        "shared_files": shared,
        "files": {rel: hashlib.sha256(b).hexdigest() for rel, b in sorted(out.items())},
    }
    out["manifest.json"] = (json.dumps(integrated, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")
    return out


def verify_integrated(directory: Path, site_root: Path | None = None, expected_variant: str | None = None) -> list[str]:
    """Check an installed, integrated CS2 folder (empty list = consistent). Stage 20c/20e (S20-06).

    Trust comes only from the pin (site/content/cs2_source.json) and from Q-Stat's own rules, never from the
    manifest being checked:
      * the integrated manifest.json is mandatory (its absence is an error, not a skip);
      * the kept upstream manifest must hash to the pin of the expected variant (expected_variant: the variant
        the policy / lock prescribes for this profile; if omitted, the variant named in the manifest);
      * every required file = every non-vendor file of the PINNED upstream manifest: present, and with the pinned
        SHA-256 unless it is the file Q-Stat transforms (index.html);
      * every shared file is looked up at the address given by shared_target() (resolved against the site root,
        two levels above reports/cs2-tournament), must exist there with the pinned SHA-256, and shared_files in
        the installed manifest must equal that trusted map exactly (a repointed address is an error);
      * index.html loads ECharts from ECHARTS_SRC and nothing from the bundle's vendor/ folder;
      * every file listed in manifest.json matches its hash and no unlisted file is present."""
    site_root = site_root if site_root is not None else directory.parent.parent
    mf = directory / "manifest.json"
    if not mf.is_file():
        return ["integrated manifest.json missing"]
    try:
        m = json.loads(mf.read_text(encoding="utf-8"))
        files, provenance = dict(m["files"]), dict(m["provenance"])
    except (ValueError, KeyError, TypeError):
        return ["integrated manifest.json unreadable"]
    problems = []
    variant = expected_variant if expected_variant is not None else m.get("variant")
    if m.get("variant") != variant:
        problems.append(f"variant {m.get('variant')!r} installed, {variant!r} expected")
    for rel, h in files.items():
        p = directory / rel
        if not p.is_file() or _sha(p.read_bytes()) != h:
            problems.append(f"file {rel}")
    extra = sorted(p.relative_to(directory).as_posix() for p in directory.rglob("*") if p.is_file())
    extra = [x for x in extra if x not in files and x != "manifest.json"]
    problems += [f"unlisted {x}" for x in extra]
    up = directory / "upstream-manifest.json"
    if provenance.get("upstream_manifest") != "upstream-manifest.json":
        problems.append("provenance points to another upstream manifest")
    if not up.is_file() or _sha(up.read_bytes()) != provenance.get("upstream_manifest_sha256"):
        problems.append("upstream manifest")
        return problems
    raw = up.read_bytes()
    pin = lock()["manifests"].get(variant)
    if pin is None or _sha(raw) != pin:
        problems.append(f"upstream manifest does not match the trusted pin of variant {variant!r}")
        return problems
    upstream = json.loads(raw)
    if upstream.get("variant") != variant:
        problems.append("variant differs from the pinned upstream manifest")
    vendor = {rel: h for rel, h in upstream["files"].items() if rel.startswith("vendor/")}
    for rel, h in sorted(vendor.items()):           # shared files: trusted address, pinned hash
        target = site_root / shared_target(rel).lstrip("/")
        if not target.is_file() or _sha(target.read_bytes()) != h:
            problems.append(f"shared {shared_target(rel)}")
    trusted = {rel: {"replaced_by": shared_target(rel), "sha256": h} for rel, h in vendor.items()}
    installed = m.get("shared_files") or {}
    if installed != trusted:
        bad = sorted(set(trusted) ^ set(installed)) or sorted(rel for rel in trusted if installed.get(rel) != trusted[rel])
        problems.append(f"shared_files differ from the trusted map (pin + shared_target): {bad}")
    for rel, h in sorted(upstream["files"].items()):  # required files of the pinned build
        if rel.startswith("vendor/"):
            continue
        p = directory / rel
        if not p.is_file():
            problems.append(f"missing required file {rel}")
        elif rel != "index.html" and _sha(p.read_bytes()) != h:
            problems.append(f"file {rel}: hash differs from the pinned upstream manifest")
        if rel not in files:
            problems.append(f"upstream file {rel} missing from the integrated manifest")
    for rel in sorted(files):
        if rel not in upstream["files"] and rel != "upstream-manifest.json":
            problems.append(f"file {rel} is not part of the pinned build")
    page = directory / "index.html"
    if page.is_file():
        html = page.read_text(encoding="utf-8", errors="replace")
        if f'<script src="{ECHARTS_SRC}"></script>' not in html or 'src="vendor/' in html:
            problems.append("index.html does not load ECharts from the trusted shared address")
    return problems
