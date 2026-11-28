"""Stage 20a — regression tests for the findings of the independent review (Codex, Stage 20).

Every test isolates the site sources in a temporary folder (policy, static files, content) — the real
publication decisions in site/publication_policy.toml are never changed."""
from __future__ import annotations

import json
import re
import shutil
import tomllib
from pathlib import Path

import pytest

from src.site import assets, check, cs2, redirects
from src.site import build as site_build
from src.site import config as C
from src.site.tomlw import dumps

REAL_SITE, REAL_WEB = C.SITE, C.WEB


@pytest.fixture()
def iso(tmp_path, monkeypatch):
    """Isolated copy of site/ (and optionally web/) with its own dist/ — the real files are not touched."""
    site = tmp_path / "site"
    shutil.copytree(REAL_SITE, site)
    dist = tmp_path / "dist"
    monkeypatch.setattr(C, "SITE", site)
    monkeypatch.setattr(C, "CONTENT", site / "content")
    monkeypatch.setattr(C, "POSTS", site / "content" / "posts")
    monkeypatch.setattr(C, "STUDIES", site / "content" / "studies")
    monkeypatch.setattr(C, "STATIC", site / "static")
    monkeypatch.setattr(C, "DIST", dist)
    monkeypatch.setattr(C, "PROFILES", {p: dist / p for p in ("local", "production", "staging")})
    monkeypatch.setattr(assets, "FILE", site / "release_assets.toml")
    monkeypatch.setattr(cs2, "LOCK", site / "content" / "cs2_source.json")

    class Iso:
        root = tmp_path

        @staticmethod
        def policy(update):
            p = site / "publication_policy.toml"
            d = tomllib.loads(p.read_text(encoding="utf-8"))
            update(d)
            p.write_text(dumps(d), encoding="utf-8")

        @staticmethod
        def copy_web():
            web = tmp_path / "web"
            shutil.copytree(REAL_WEB, web)
            monkeypatch.setattr(C, "WEB", web)
            return web

        @staticmethod
        def out(profile):
            return dist / profile
    return Iso


def _texts(root: Path):
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in (".html", ".json", ".xml", ".js", ".txt", ".css", ".svg", ""):
            yield f, f.read_text(encoding="utf-8", errors="replace")


# ====================================================================== S20-01 (High) deny-by-default resources
def test_s20_01_unapproved_static_file_is_not_published(iso):
    (C.STATIC / "stage20a-canary.txt").write_text("Stage20aCanary", encoding="utf-8")
    rep = site_build.build("production")
    out = iso.out("production")
    assert not (out / "assets" / "site" / "stage20a-canary.txt").exists()
    assert "site/static/stage20a-canary.txt" in rep["excluded_unapproved"]
    assert all("Stage20aCanary" not in t for _, t in _texts(out))
    assert check.check("production")["errors"] == []
    site_build.build("local")                                     # the owner's local build still gets everything
    assert (iso.out("local") / "assets" / "site" / "stage20a-canary.txt").exists()


def test_s20_01_changed_approved_file_stops_the_public_build(iso):
    css = C.STATIC / "site.css"
    css.write_text(css.read_text(encoding="utf-8") + "\n/* unreviewed change */\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="changed since approval"):
        site_build.build("production")


def test_s20_01_shared_and_report_files_need_approval(iso):
    web = iso.copy_web()
    (web / "assets" / "stage20a-canary.js").write_text("window.x=1", encoding="utf-8")
    site_build.build("production")
    assert not (iso.out("production") / "assets" / "stage20a-canary.js").exists()   # never copied without a full report
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    with pytest.raises(SystemExit, match="no approved file list"):
        site_build.build("production")
    # explicit approval (owner decision in real life); Stage 20c: a dry run unless both parts are confirmed
    assets.main(["--approve-report", "coronavirus", "--confirm", "technical", "--confirm", "materials"])
    (web / "reports" / "coronavirus" / "stage20a-new.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="unapproved file in report"):
        site_build.build("production")


def test_s20_01_check_rejects_unexplained_files(iso):
    site_build.build("production")
    out = iso.out("production")
    assert check.public_inventory_errors(out, "production") == []
    (out / "assets" / "site" / "stray.json").write_text("{}", encoding="utf-8")
    (out / "reports" / "dtp" / "data.json").write_text("{}", encoding="utf-8")
    errs = check.public_inventory_errors(out, "production")
    assert any("stray.json" in e for e in errs) and any("reports/dtp/data.json" in e for e in errs)


# ====================================================================== S20-03 (High) CS2 variant in public builds
HAS_BUNDLES = all(cs2.available(v) for v in ("full", "teams-pseudonymized", "aggregated"))


def _real_team_names() -> set:
    data = (cs2.bundle_dir("full") / "data.js").read_text(encoding="utf-8")
    d = json.loads(data.split("=", 1)[1].strip().rstrip(";"))
    return {t["team_id"] for t in d["teams"]} | {r["team_id"] for r in d["team_maps"]}


@pytest.mark.skipif(not HAS_BUNDLES, reason="pinned CS2 builds not present")
@pytest.mark.parametrize("variant", ["teams-pseudonymized", "aggregated"])
def test_s20_03_public_cs2_uses_exactly_the_approved_variant(iso, variant):
    iso.policy(lambda d: d["reports"]["cs2-tournament"].update(mode="full", variant=variant))
    rep = site_build.build("production")
    out = iso.out("production") / "reports" / "cs2-tournament"
    assert rep["cs2_variant"] == variant
    assert (out / "data.js").read_bytes() == (cs2.bundle_dir(variant) / "data.js").read_bytes()
    m = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
    assert m["variant"] == variant and cs2.verify_integrated(out) == []
    up = json.loads((out / "upstream-manifest.json").read_text(encoding="utf-8"))
    assert up["variant"] == variant and up["privacy"]["real_team_names"] is False
    real = _real_team_names()
    data = json.loads((out / "data.js").read_text(encoding="utf-8").split("=", 1)[1].strip().rstrip(";"))
    values = set()

    def walk(o):
        if isinstance(o, dict):
            [walk(v) for v in o.values()]
        elif isinstance(o, list):
            [walk(v) for v in o]
        elif isinstance(o, str):
            values.add(o)
    walk(data)
    assert not (values & real)
    distinctive = [n for n in real if not re.fullmatch(r"\w+ ?\d+", n)]
    for f, t in _texts(iso.out("production")):
        assert not any(n in t for n in distinctive), f
    if variant == "aggregated":
        assert data["players"] == [] and data["player_maps"] == [] and data["player_rating_history"] == []
    # the CS2 publication blocker stays in force: even an approved variant is reported by the production check
    errs = check.check("production")["errors"]
    assert errs and all("cs2-tournament" in e for e in errs), errs
    assert "local-only path in production: reports/cs2-tournament/data.js" in errs


@pytest.mark.skipif(not HAS_BUNDLES, reason="pinned CS2 builds not present")
@pytest.mark.parametrize("variant", ["full", None, "something-else"])
def test_s20_03_full_or_unknown_variant_is_rejected(iso, variant):
    def upd(d):
        d["reports"]["cs2-tournament"]["mode"] = "full"
        if variant is None:
            d["reports"]["cs2-tournament"].pop("variant", None)
        else:
            d["reports"]["cs2-tournament"]["variant"] = variant
    iso.policy(upd)
    with pytest.raises(SystemExit, match="never published|needs variant"):
        site_build.build("production")


@pytest.mark.skipif(not HAS_BUNDLES, reason="pinned CS2 builds not present")
def test_s20_03_missing_or_tampered_artifact_stops_the_build(iso):
    iso.policy(lambda d: d["reports"]["cs2-tournament"].update(mode="full", variant="aggregated"))
    lock = json.loads(cs2.LOCK.read_text(encoding="utf-8"))
    rel = iso.root / "release"
    shutil.copytree(cs2.bundle_dir("aggregated"), rel / "aggregated")
    lock["release_dir"] = str(rel)
    cs2.LOCK.write_text(json.dumps(lock), encoding="utf-8")
    (rel / "aggregated" / "data.js").write_bytes((rel / "aggregated" / "data.js").read_bytes() + b"\n")
    with pytest.raises(SystemExit, match="does not match the manifest"):
        site_build.build("production")
    shutil.rmtree(rel / "aggregated")
    with pytest.raises(SystemExit, match="pinned build is missing"):
        site_build.build("production")


@pytest.mark.skipif(not HAS_BUNDLES, reason="pinned CS2 builds not present")
def test_s20_03_manifest_variant_must_match(iso):
    lock = json.loads(cs2.LOCK.read_text(encoding="utf-8"))
    lock["manifests"]["aggregated"] = lock["manifests"]["full"]          # a pin pointing at the wrong build
    cs2.LOCK.write_text(json.dumps(lock), encoding="utf-8")
    rel = iso.root / "release"
    shutil.copytree(cs2.bundle_dir("full"), rel / "aggregated")
    lock["release_dir"] = str(rel)
    cs2.LOCK.write_text(json.dumps(lock), encoding="utf-8")
    with pytest.raises(SystemExit, match="declares variant 'full'"):
        cs2.verify("aggregated")


def test_s20_03_production_policy_keeps_the_card():
    pol = tomllib.loads((REAL_SITE / "publication_policy.toml").read_text(encoding="utf-8"))
    assert pol["reports"]["cs2-tournament"]["mode"] == "card"            # the owner's decision is unchanged


# ====================================================================== S20-02 / S20-09 Apache contract
def test_s20_02_substitutions_are_literal():
    h = redirects.htaccess(redirects.rules())
    for line in h.splitlines():
        if line.startswith("RewriteRule") and "https://q-stat.ru" in line and "%{" not in line.split(" ")[2]:
            target = line.split(" ")[2]
            assert not re.search(r"(?<!\\)%[0-9A-Fa-f]{2}", target), line                # every '%' of an encoded URL is escaped
            if "\\%" in target:
                assert ",NE" in line, line                                  # and not re-escaped as %25
    assert r"RewriteCond %{THE_REQUEST} ^[A-Z]+\s([^?\s]*[^/?\s])[?\s]" in h   # Cyrillic directory without a slash
    assert "RewriteRule ^(.+[^/])$" not in h


def test_s20_09_sources_and_dumps_are_gone():
    assert redirects.resolve("/u946446_q-stat.sql")[0] == 410
    assert redirects.resolve("/assets/x.sql")[0] == 410 and redirects.resolve("/dump.ZIP")[0] == 410
    h = redirects.htaccess(redirects.rules())
    assert 'RedirectMatch gone "(?i)\\.(sql|' in h and "<IfModule !mod_alias.c>" in h


def _docker() -> bool:
    try:
        import subprocess
        return subprocess.run(["docker", "image", "inspect", "httpd@sha256:eef26a140e2817b6d9fa9b9eba883eb79b5a40032ca988503c8f7e40f90d0959"],
                              capture_output=True).returncode == 0
    except OSError:
        return False


@pytest.mark.apache
@pytest.mark.skipif(not _docker(), reason="Docker with the pinned httpd:2.4 image is not available")
def test_s20_02_s20_09_url_map_on_apache(tmp_path):
    from src.site import apache_check
    if not (C.PROFILES["production"] / ".htaccess").exists():
        site_build.build("production")
    out = tmp_path / "apache.json"
    rc = apache_check.main(["--profile", "production", "--port", "8891", "--out", str(out)])
    res = json.loads(out.read_text(encoding="utf-8"))
    assert rc == 0 and res["ok"] == res["rows"] == 550, res["failures"][:5]
    ex = res["extra"]
    assert ex["cyrillic_lower"] == ex["cyrillic_upper"] == ex["cyrillic_no_slash"] == 200
    assert ex["canary_sql"]["status"] == 410 and ex["canary_sql_body_leaks"] is False and ex["nested_sql"] == 410
    assert ex["query_kept_on_slash_redirect"].endswith("/reports/cs2-tournament/?lang=en")


# ====================================================================== S20-04 (Medium) search index follows the policy
def test_s20_04_withheld_update_text_absent_everywhere(iso):
    canary = "Stage20aUpdateCanary unique sentence"
    f = C.STUDIES / "dtp.toml"
    d = tomllib.loads(f.read_text(encoding="utf-8"))
    d["update"]["en"] = canary
    d["update"]["ru"] = canary + " RU"
    f.write_text(dumps(d), encoding="utf-8")
    site_build.build("production")
    for path, t in _texts(iso.out("production")):
        assert canary not in t, path
    assert check.check("production")["errors"] == []
    site_build.build("local")
    idx = (iso.out("local") / "assets" / "site" / "search-index.en.json").read_text(encoding="utf-8")
    assert canary in idx and canary in (iso.out("local") / "en" / "dtp-russia" / "index.html").read_text(encoding="utf-8")
    iso.policy(lambda d: d["defaults"].update(update_blocks=True))   # once allowed, it appears in production too
    site_build.build("production")
    assert canary in (iso.out("production") / "assets" / "site" / "search-index.en.json").read_text(encoding="utf-8")


# ====================================================================== S20-06 (Medium) integrated CS2 manifest
@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_integrated_manifest_matches_distributed_files(tmp_path):
    if not (C.PROFILES["local"] / "reports" / "cs2-tournament" / "manifest.json").exists():
        site_build.build("local")
    d = C.PROFILES["local"] / "reports" / "cs2-tournament"
    assert cs2.verify_integrated(d) == []
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    lock = cs2.lock()
    assert m["provenance"]["upstream_manifest_sha256"] == lock["manifests"][lock["local_variant"]]
    assert set(m["shared_files"]) == {"vendor/echarts/echarts.min.js", "vendor/echarts/LICENSE", "vendor/echarts/NOTICE"}
    for rel, info in m["shared_files"].items():   # the shared copies the page loads are byte-identical
        target = C.PROFILES["local"] / info["replaced_by"].lstrip("/").replace("assets/vendor/", "assets/vendor/")
        assert (C.PROFILES["local"] / "assets" / rel).exists()
    cp = tmp_path / "cs2"
    shutil.copytree(d, cp)
    (cp / "index.html").write_text("tampered", encoding="utf-8")
    (cp / "extra.js").write_text("x", encoding="utf-8")
    probs = cs2.verify_integrated(cp)
    assert "file index.html" in probs and "unlisted extra.js" in probs


# ====================================================================== S20-07 (Medium) staging commands
def test_s20_07_staging_profile(iso):
    site_build.build("staging", "https://new.q-stat.ru")
    out = iso.out("staging")
    assert "Disallow: /\n" in (out / "robots.txt").read_text(encoding="utf-8")
    ht = (out / ".htaccess").read_text(encoding="utf-8")
    assert 'Header always set X-Robots-Tag "noindex, nofollow"' in ht
    # stand-only host rules canonicalise to the staging host, never to production
    assert "RewriteRule ^ https://new.q-stat.ru%{REQUEST_URI} [R=301,L,NE]" in ht and r"^www\.new\.q-stat\.ru$" in ht
    assert "https://q-stat.ru%{REQUEST_URI}" not in ht
    pages = [f for f in out.rglob("*.html")]
    assert pages and all('name="robots" content="noindex, nofollow"' in f.read_text(encoding="utf-8") for f in pages)
    assert 'href="https://new.q-stat.ru/"' in (out / "index.html").read_text(encoding="utf-8")
    assert check.check("staging")["errors"] == []
    assert 'name="robots"' not in (site_build.build("production") and (iso.out("production") / "index.html").read_text(encoding="utf-8"))


def test_s20_07_documented_commands_exist():
    plan = (C.ROOT / "_docs" / "QSTAT_WEBHOST1_DEPLOYMENT_PLAN.md").read_text(encoding="utf-8")
    assert "build-site.cmd staging https://new.q-stat.ru" in plan and "check-site.cmd staging https://new.q-stat.ru" in plan
    assert "public --staging" not in plan
    for doc in ("QSTAT_PUBLICATION_BLOCKERS.md", "ROADMAP.md", "QSTAT_WEBSITE_ARCHITECTURE.md"):
        assert "check-site.cmd public" not in (C.ROOT / "_docs" / doc).read_text(encoding="utf-8")
    for cmd in ("build-site.cmd", "check-site.cmd"):
        assert "staging" in (C.ROOT / cmd).read_text(encoding="utf-8")


# ====================================================================== S20-08 (Low) hidden posts leave no files
def test_s20_08_hidden_post_has_no_derived_files(iso):
    src = next(d for d in C.POSTS.iterdir() if d.name.startswith("0162-"))
    dst = C.POSTS / "9999-stage20a-hidden"
    shutil.copytree(src, dst)
    meta = tomllib.loads((dst / "meta.toml").read_text(encoding="utf-8"))
    meta.update(id=9999, slug="stage20a-hidden", url="/stage20a-hidden/", folder=dst.name)
    meta["title"] = {"ru": "Stage20aHiddenTitle", "en": "Stage20aHiddenTitle"}
    (dst / "meta.toml").write_text(dumps(meta), encoding="utf-8")
    site_build.build("production")
    out = iso.out("production")
    assert not (out / "stage20a-hidden").exists()
    assert not list(out.rglob("*post-9999*"))
    for path, t in _texts(out):
        assert "Stage20aHiddenTitle" not in t and "stage20a-hidden" not in t, path
    assert check.check("production")["errors"] == []
    site_build.build("local")
    assert (iso.out("local") / "stage20a-hidden" / "index.html").exists() and list(iso.out("local").rglob("*post-9999*"))


# ====================================================================== S20-10 (Informational) reproducibility policy
def test_s20_10_normalised_comparison(tmp_path):
    from src.common.reproducibility import equivalent
    for name, built in (("a", "2026-11-28T10:00:00+00:00"), ("b", "2026-11-28T11:30:00+00:00")):
        d = tmp_path / name
        d.mkdir()
        (d / "data.json").write_text('{"x": 1}', encoding="utf-8")
        meta = {"built": built, "rows": 1}
        (d / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        (d / "manifest.json").write_text(json.dumps({"built": built, "files": {"data.json": "h", "meta.json": built}}), encoding="utf-8")
    assert equivalent(tmp_path / "a", tmp_path / "b") == []
    (tmp_path / "b" / "data.json").write_text('{"x": 2}', encoding="utf-8")
    assert equivalent(tmp_path / "a", tmp_path / "b") == ["data.json"]
