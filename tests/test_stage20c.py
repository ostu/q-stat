"""Stage 20c — regression tests for the defects left open by the Codex re-review (Stage 20b).

S20-01 (High)  approving one report approves exactly its declared files — no folder, no other report, no file
               found by chance; technical files and materials are confirmed separately; dry run by default.
S20-04 (Med)   withheld study fields (update, changes, data_period, kpis) never reach any output file, even when an
               interactive report is published: every output is generated from one allowed view.
S20-06 (Med)   verify_integrated checks the shared files the CS2 page loads and the trusted upstream pin.
S20-07 (Med)   every staging page carries HTML noindex, interactive reports included; production never does.
S20B-02 (Low)  service, log and backup files are refused at any directory depth.
Every test works on temporary copies of site/ and web/; the real policy and allowlists are never changed."""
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
from src.site.content import Policy, study_view
from src.site.tomlw import dumps

REAL_SITE, REAL_WEB = C.SITE, C.WEB
BOTH = ["--confirm", "technical", "--confirm", "materials"]


@pytest.fixture()
def iso(tmp_path, monkeypatch):
    """Isolated copies of site/ and web/ with their own dist/."""
    site, web, dist = tmp_path / "site", tmp_path / "web", tmp_path / "dist"
    shutil.copytree(REAL_SITE, site)
    shutil.copytree(REAL_WEB, web)
    for k, v in dict(SITE=site, CONTENT=site / "content", POSTS=site / "content" / "posts",
                     STUDIES=site / "content" / "studies", STATIC=site / "static", WEB=web, DIST=dist,
                     PROFILES={p: dist / p for p in ("local", "production", "staging")}).items():
        monkeypatch.setattr(C, k, v)
    monkeypatch.setattr(assets, "FILE", site / "release_assets.toml")
    monkeypatch.setattr(assets, "DEPS_FILE", site / "report_dependencies.toml")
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
        def deps(update):
            p = site / "report_dependencies.toml"
            d = tomllib.loads(p.read_text(encoding="utf-8"))
            update(d)
            p.write_text(dumps(d), encoding="utf-8")

        @staticmethod
        def study(sid, update):
            p = site / "content" / "studies" / f"{sid}.toml"
            d = tomllib.loads(p.read_text(encoding="utf-8"))
            update(d)
            p.write_text(dumps(d), encoding="utf-8")

        @staticmethod
        def out(profile):
            return dist / profile
    return Iso


def _hits(root: Path, needles) -> dict:
    files = [f for f in root.rglob("*") if f.is_file()]
    out = {}
    for n in needles:
        b = n.encode("utf-8")
        esc = json.dumps(n, ensure_ascii=True)[1:-1].encode()
        out[n] = sorted(f.relative_to(root).as_posix() for f in files if b in f.read_bytes() or esc in f.read_bytes())
    return out


def _declared(rid):
    d = tomllib.loads(assets.DEPS_FILE.read_text(encoding="utf-8"))[rid]
    return set(d["technical"]) | set(d["materials"])


# ====================================================================== S20-01 (High) explicit report dependencies
def test_s20_01_real_declarations_are_complete_and_valid():
    """Every report of the repository is declared, every file of its folder is listed once, every statically
    referenced file is declared, and no report lists another report's files or a site-wide file."""
    for rid in C.REPORT_IDS:
        decl, problems = assets.declaration(rid)
        assert problems == [], (rid, problems)
        pr = assets.proposal(rid)
        assert pr["diagnostics"]["referenced_not_declared"] == [], rid
        for rel in decl["technical"] + decl["materials"]:
            assert not rel.startswith("reports/") or rel.startswith(f"reports/{rid}/"), rel


def test_s20_01_approve_report_is_a_dry_run_by_default(iso, capsys):
    before = assets.FILE.read_bytes()
    assert assets.main(["--approve-report", "coronavirus"]) == 0
    out = capsys.readouterr().out
    assert assets.FILE.read_bytes() == before                     # nothing written
    assert "dry run — nothing written" in out and "+ components/core.js" in out
    assert "technical: +11" in out and "materials: +10" in out    # the proposed allowlist diff, per part


def test_s20_01_one_report_approves_only_its_declared_files(iso):
    """Codex 20b: foreign files placed in the shared folders were approved with the report and then published."""
    (C.WEB / "assets" / "review-cross-report.json").write_text('"Stage20cForeignShared"', encoding="utf-8")
    (C.WEB / "components" / "review-component.js").write_text("// Stage20cForeignShared", encoding="utf-8")
    (C.WEB / "assets" / "geo" / "review-extra.json").write_text('"Stage20cForeignShared"', encoding="utf-8")
    assets.main(["--approve-report", "coronavirus", *BOTH])
    appr = assets.load()
    approved = assets.approved_report_paths(appr)["coronavirus"]
    assert approved == _declared("coronavirus")
    assert not any(p.startswith("reports/") and not p.startswith("reports/coronavirus/") for p in approved)
    assert "components/geo-laea.js" not in approved            # used by other reports, not by this one
    assert "assets/geo/ru-regions-ne10m.json" not in approved
    assert set(appr["reports"]) == {"coronavirus"}               # no other report was touched
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    site_build.build("production")
    out = iso.out("production")
    assert _hits(out, ["Stage20cForeignShared"]) == {"Stage20cForeignShared": []}
    assert not (out / "components" / "geo-laea.js").exists() and not (out / "assets" / "geo" / "ru-regions-ne10m.json").exists()
    published = {f.relative_to(out).as_posix() for f in out.rglob("*") if f.is_file()}
    assert {p for p in published if p.startswith(("components/", "assets/geo/", "reports/coronavirus/"))} == \
        (_declared("coronavirus") - {"reports/coronavirus/index.html"}) | {"reports/coronavirus/index.html", "components/theme-boot.js"}
    assert check.public_inventory_errors(out, "production") == []


def test_s20_01_approving_a_second_report_keeps_the_first(iso):
    assets.main(["--approve-report", "coronavirus", *BOTH])
    first = assets.load()["reports"]["coronavirus"]
    assets.main(["--approve-report", "dtp", *BOTH])
    appr = assets.load()
    assert appr["reports"]["coronavirus"] == first
    assert assets.approved_report_paths(appr)["dtp"] == _declared("dtp")
    assert not any(p.startswith("reports/coronavirus/") for p in assets.approved_report_paths(appr)["dtp"])


def test_s20_01_undeclared_file_in_the_report_folder_blocks_approval_and_build(iso):
    """Codex 20b: a file put into the report folder was approved together with the report."""
    assets.main(["--approve-report", "coronavirus", *BOTH])
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    (C.WEB / "reports" / "coronavirus" / "data" / "review-report.json").write_text("{}", encoding="utf-8")
    before = assets.FILE.read_bytes()
    with pytest.raises(SystemExit, match="not declared"):
        assets.main(["--approve-report", "coronavirus", *BOTH])
    assert assets.FILE.read_bytes() == before
    with pytest.raises(SystemExit, match="unapproved file in report 'coronavirus'"):
        site_build.build("production")


def test_s20_01_referenced_but_undeclared_shared_file_blocks_approval(iso, capsys):
    iso.deps(lambda d: d["coronavirus"]["technical"].remove("components/widgets.js"))
    assets.main(["--approve-report", "coronavirus"])
    assert "components/widgets.js" in capsys.readouterr().out.split("referenced by the page but not declared")[1]
    with pytest.raises(SystemExit, match="referenced but not declared"):
        assets.main(["--approve-report", "coronavirus", *BOTH])


@pytest.mark.parametrize("part,bad,why", [
    ("technical", "components/", "not an explicit file path"),
    ("materials", "assets/geo/*.json", "not an explicit file path"),
    ("technical", "reports/dtp/app.js", "belongs to another report"),
    ("technical", "assets/css/qstat.css", "site-wide file"),
    ("materials", "assets/vendor/echarts/NOTICE", "site-wide file"),
    ("technical", "reports/coronavirus/data/meta.json", "listed twice"),
    ("materials", "components/geo-laea.js", "its type is technical"),
    ("technical", "assets/geo/ru-regions-ne10m.json", "its type is a material"),
    ("technical", "../src/site/build.py", "not an explicit file path"),
])
def test_s20_01_declaration_rules(iso, part, bad, why):
    iso.deps(lambda d: d["coronavirus"][part].append(bad))
    _, problems = assets.declaration("coronavirus")
    assert any(why in p for p in problems), problems
    with pytest.raises(SystemExit, match="refused"):
        assets.main(["--approve-report", "coronavirus", *BOTH])


def test_s20_01_materials_need_their_own_confirmation(iso):
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    assets.main(["--approve-report", "coronavirus", "--confirm", "technical"])
    assert set(assets.load()["reports"]["coronavirus"]) == {"technical"}
    with pytest.raises(SystemExit, match="the materials part is not approved"):
        site_build.build("production")
    assets.main(["--approve-report", "coronavirus", "--confirm", "materials"])
    site_build.build("production")


def test_s20_01_changed_shared_dependency_or_changed_declaration_stops_the_build(iso):
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    assets.main(["--approve-report", "coronavirus", *BOTH])
    site_build.build("production")
    core = C.WEB / "components" / "core.js"
    body = core.read_bytes()
    core.write_bytes(body + b"\n// unreviewed change\n")
    with pytest.raises(SystemExit, match="missing or changed: components/core.js"):
        site_build.build("production")
    core.write_bytes(body)
    iso.deps(lambda d: d["coronavirus"]["materials"].append("assets/geo/vladivostok-osm.json"))
    with pytest.raises(SystemExit, match="approval differs from the declaration"):
        site_build.build("production")


def test_s20_01_adding_a_new_study(iso, monkeypatch, capsys):
    """The workflow for a new interactive report: files -> declaration -> dry run -> confirmation."""
    rid = "stage20c-demo"
    monkeypatch.setattr(C, "REPORT_IDS", C.REPORT_IDS + (rid,))
    d = C.WEB / "reports" / rid
    (d / "data").mkdir(parents=True)
    (d / "index.html").write_text('<link rel="stylesheet" href="../../assets/css/qstat.css"><script type="module" src="./app.js"></script>', encoding="utf-8")
    (d / "app.js").write_text("import { h } from '../../components/core.js';\nfetch('./data/x.json');\n", encoding="utf-8")
    (d / "data" / "x.json").write_text("{}", encoding="utf-8")
    assets.main(["--approve-report", rid])
    assert "is not declared in site/report_dependencies.toml" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="refused"):
        assets.main(["--approve-report", rid, *BOTH])
    iso.deps(lambda x: x.update({rid: {"technical": [f"reports/{rid}/index.html", f"reports/{rid}/app.js", "components/core.js"],
                                       "materials": [f"reports/{rid}/data/x.json"], "not_published": []}}))
    assets.main(["--approve-report", rid])
    out = capsys.readouterr().out
    assert "technical: +3" in out and "materials: +1" in out and "dry run" in out
    assets.main(["--approve-report", rid, *BOTH])
    assert set(assets.report_files(rid)) == {f"reports/{rid}/index.html", f"reports/{rid}/app.js", "components/core.js",
                                             f"reports/{rid}/data/x.json"}


# ====================================================================== S20-04 (Medium) one allowed view of a study
GATED = ("update", "changes", "data_period", "kpis")


def _mark_study(iso, sid="coronavirus"):
    def upd(d):
        for f in GATED:
            m = f"Stage20c{f}Canary"
            d[f] = {lg: ([m + " " + lg] if f in ("changes", "kpis") else f"{m} {lg} 2026") for lg in C.LANGS}
        d["owner_private_note"] = {lg: f"Stage20cUnknownFieldCanary {lg}" for lg in C.LANGS}
    iso.study(sid, upd)
    return [f"Stage20c{f}Canary" for f in GATED] + ["Stage20cUnknownFieldCanary"]


@pytest.mark.parametrize("profile", ["production", "staging"])
def test_s20_04_withheld_fields_absent_with_interactive_report(iso, profile):
    """Codex 20b: data_period reached the static summary and JSON-LD of a temporarily enabled report."""
    markers = _mark_study(iso)
    assets.main(["--approve-report", "coronavirus", *BOTH])
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    site_build.build(profile, "https://new.q-stat.ru" if profile == "staging" else C.BASE_URL)
    out = iso.out(profile)
    assert _hits(out, markers) == {m: [] for m in markers}
    page = (out / "reports" / "coronavirus" / "index.html").read_text(encoding="utf-8")
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    assert "temporalCoverage" not in ld and "Период данных" not in page
    errs = [e for e in check.check(profile)["errors"] if "withheld" in e or "Stage20c" in e]
    assert errs == []


def test_s20_04_positive_control_fields_appear_only_when_allowed(iso):
    markers = _mark_study(iso)
    assets.main(["--approve-report", "coronavirus", *BOTH])
    iso.policy(lambda d: (d["reports"]["coronavirus"].update(mode="full"),
                          d["defaults"].update(update_blocks=True, study_kpis=True)))
    site_build.build("production")
    hits = _hits(iso.out("production"), markers)
    assert "reports/coronavirus/index.html" in hits["Stage20cdata_periodCanary"]       # summary + JSON-LD
    assert hits["Stage20cupdateCanary"] and hits["Stage20ckpisCanary"] and hits["Stage20cchangesCanary"]
    assert hits["Stage20cUnknownFieldCanary"] == []                                  # deny by default
    iso.policy(lambda d: d["defaults"].update(update_blocks=False))                 # only kpis stay allowed
    site_build.build("production")
    hits = _hits(iso.out("production"), markers)
    assert hits["Stage20cdata_periodCanary"] == hits["Stage20cupdateCanary"] == hits["Stage20cchangesCanary"] == []
    assert hits["Stage20ckpisCanary"]


def test_s20_04_local_profile_keeps_every_field(iso):
    markers = _mark_study(iso)
    site_build.build("local")
    hits = _hits(iso.out("local"), markers[:4])
    assert all(hits[m] for m in markers[:4]), hits
    assert "Stage20cdata_periodCanary" in (iso.out("local") / "reports" / "coronavirus" / "index.html").read_text(encoding="utf-8")


def test_s20_04_study_view_is_a_whitelist():
    s = {"id": "x", "title": {}, "update": {}, "changes": {}, "data_period": {}, "kpis": {}, "new_field": 1}
    pub = Policy("production", {"defaults": {}})
    assert set(study_view(pub, s)) == {"id", "title"}
    assert set(study_view(Policy("staging", {"defaults": {"update_blocks": True}}), s)) == {"id", "title", "update", "changes", "data_period"}
    assert study_view(Policy("local", {}), s) == s


def test_s20_04_scanner_catches_the_data_period(iso):
    site_build.build("production")
    out = iso.out("production")
    assert check.unapproved_text_errors(out, "production") == []
    period = tomllib.loads((C.STUDIES / "coronavirus.toml").read_text(encoding="utf-8"))["data_period"]["en"]
    (out / "reports" / "x.json").parent.mkdir(exist_ok=True)
    (out / "reports" / "x.json").write_text(json.dumps({"temporalCoverage": period}), encoding="utf-8")
    assert any("reports/x.json" in e for e in check.unapproved_text_errors(out, "production"))


# ====================================================================== S20-06 (Medium) integrated CS2 integrity
@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_shared_file_change_is_detected(iso):
    site_build.build("local")
    root = iso.out("local")
    d = root / "reports" / "cs2-tournament"
    assert cs2.verify_integrated(d) == []
    notice = root / "assets" / "vendor" / "echarts" / "NOTICE"
    notice.write_bytes(notice.read_bytes() + b"\nStage20cSharedCanary")        # Codex 20b: returned [] before
    assert cs2.verify_integrated(d) == ["shared /assets/vendor/echarts/NOTICE"]
    assert any("CS2 integrated manifest: shared /assets/vendor/echarts/NOTICE" in e for e in check.check("local")["errors"])
    notice.unlink()
    assert "shared /assets/vendor/echarts/NOTICE" in cs2.verify_integrated(d)


@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_consistent_rewrite_is_caught_by_the_pin(iso):
    """Changing a file and its manifest entry together, or the upstream manifest and its provenance hash together,
    passes the self-consistency checks — the trusted pin in cs2_source.json still catches it."""
    import hashlib
    site_build.build("local")
    d = iso.out("local") / "reports" / "cs2-tournament"
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    data = d / "data.js"
    data.write_bytes(data.read_bytes() + b"\n/* Stage20c */")
    m["files"]["data.js"] = hashlib.sha256(data.read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert cs2.verify_integrated(d) == ["file data.js: hash differs from the pinned upstream manifest"]
    up = d / "upstream-manifest.json"
    u = json.loads(up.read_text(encoding="utf-8"))
    u["files"]["data.js"] = m["files"]["data.js"]
    up.write_text(json.dumps(u), encoding="utf-8")
    m["provenance"]["upstream_manifest_sha256"] = m["files"]["upstream-manifest.json"] = hashlib.sha256(up.read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert cs2.verify_integrated(d) == ["upstream manifest does not match the trusted pin of variant "
                                        f"{m['variant']!r}"]


# ====================================================================== S20-07 (Medium) staging noindex on reports
def test_s20_07_every_staging_report_page_has_html_noindex(iso):
    for rid in C.REPORT_IDS:
        assets.main(["--approve-report", rid, *BOTH])

    def full(d):
        for rid in C.REPORT_IDS:
            d["reports"][rid]["mode"] = "full"
        if all(cs2.available(v) for v in cs2.PUBLIC_VARIANTS):
            d["reports"]["cs2-tournament"].update(mode="full", variant="aggregated")
    iso.policy(full)
    site_build.build("staging", "https://new.q-stat.ru")
    st = iso.out("staging")
    pages = sorted(st.glob("reports/*/index.html"))
    assert len(pages) >= len(C.REPORT_IDS)                   # 8 reports (+ CS2 when its pinned builds are present)
    for p in pages:
        assert '<meta name="robots" content="noindex, nofollow">' in p.read_text(encoding="utf-8"), p
    assert not [e for e in check.check("staging")["errors"] if "noindex" in e]
    assert "Disallow: /\n" in (st / "robots.txt").read_text(encoding="utf-8")
    ht = (st / ".htaccess").read_text(encoding="utf-8")
    assert 'Header always set X-Robots-Tag "noindex, nofollow"' in ht and "#   AuthType Basic" in ht
    site_build.build("production")                           # the same policy in production: indexable
    for p in sorted(iso.out("production").glob("reports/*/index.html")):
        assert 'content="noindex' not in p.read_text(encoding="utf-8"), p
    assert not [e for e in check.check("production")["errors"] if "noindex" in e]
    assert "X-Robots-Tag" not in (iso.out("production") / ".htaccess").read_text(encoding="utf-8")


# ====================================================================== S20B-02 (Low) service files at any depth
SERVICE = ["/error_log", "/assets/error_log", "/reports/coronavirus/data/error_log", "/a/b/c/d/error_log",
           "/php_errorlog", "/x/php_error_log", "/reports/debug.log", "/.env", "/assets/.env.local",
           "/assets/site/site.css.bak", "/assets/site/site.css~", "/index.html.orig", "/reports/index.html.old",
           "/assets/.index.html.swp", "/backup.tar", "/assets/site/dump.sqlite", "/assets/x.yml", "/wp-config.php.save",
           "/assets/.DS_Store", "/.git/config", "/ERROR_LOG", "/u946446_q-stat.sql", "/assets/x.SQL"]


def _gone_patterns() -> list:
    h = redirects.htaccess(redirects.rules())
    block = h.split("<IfModule mod_alias.c>", 1)[1].split("</IfModule>", 1)[0]
    pats = re.findall(r'RedirectMatch gone "([^"]+)"', block)
    assert len(pats) >= 4
    return [re.compile(p) for p in pats]


def test_s20b_02_service_files_are_gone_at_any_depth():
    pats = _gone_patterns()
    for url in SERVICE:
        assert any(p.search(url) for p in pats), url


def test_s20b_02_no_published_file_is_blocked():
    for profile in ("production", "local"):
        root = C.PROFILES[profile]
        if not (root / ".htaccess").exists():
            site_build.build(profile)
    pats = _gone_patterns()
    for profile in ("production", "local"):
        root = C.PROFILES[profile]
        for f in root.rglob("*"):
            if f.is_file() and f.name != ".htaccess":
                url = "/" + f.relative_to(root).as_posix()
                assert not any(p.search(url) for p in pats), url


def test_s20b_02_check_rejects_service_files(iso):
    site_build.build("production")
    out = iso.out("production")
    for rel in ("assets/error_log", "reports/x.sqlite", "assets/site/site.css~", "assets/.env.local", "x.yml"):
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_text("x", encoding="utf-8")
    errs = check.check("production")["errors"]
    for rel in ("assets/error_log", "reports/x.sqlite", "assets/site/site.css~", "assets/.env.local", "x.yml"):
        assert f"forbidden file: {rel}" in errs, rel


def _docker() -> bool:
    try:
        import subprocess
        from src.site.apache_check import IMAGE
        return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
    except OSError:
        return False


@pytest.mark.apache
@pytest.mark.skipif(not _docker(), reason="Docker with the pinned httpd:2.4 image is not available")
@pytest.mark.parametrize("profile", ["production", "staging"])
def test_s20b_02_s20_07_apache_service_files_and_staging_headers(tmp_path, profile):
    from src.site import apache_check
    site_build.build(profile, "https://new.q-stat.ru" if profile == "staging" else C.BASE_URL)
    out = tmp_path / "apache.json"
    rc = apache_check.main(["--profile", profile, "--port", "8892", "--out", str(out)])
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["ok"] == res["rows"] == 550, res["failures"][:5]
    assert all(v["ok"] for v in res["service_files"].values()), res["service_files"]
    assert len(res["service_files"]) == len(apache_check.SERVICE_CANARIES)
    if profile == "staging":
        assert set(res["x_robots_by_resource"].values()) == {"noindex, nofollow"}
    assert rc == 0


@pytest.mark.apache
@pytest.mark.skipif(not _docker(), reason="Docker with the pinned httpd:2.4 image is not available")
def test_s20_07_staging_basic_auth_on_the_stand(tmp_path):
    from src.site import apache_check
    site_build.build("staging", "https://new.q-stat.ru")
    out = tmp_path / "auth.json"
    rc = apache_check.main(["--profile", "staging", "--port", "8893", "--auth", "--out", str(out)])
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["auth"] and all(v["ok"] for v in res["auth"].values()), res["auth"]
    assert all(v["anonymous"] == 401 and not v["anonymous_body_leak"] for v in res["auth"].values())
    assert rc == 0
