"""Stage 20e — regression tests for the three defects still open after the Codex verification (Stage 20d).

S20-01 (High)  one permission check for every approval command, the public build and check-site: an explicit
               prohibition (not_published) wins over any approval; the global sections are closed lists; paths are
               never normalised (a non-canonical or case-variant spelling cannot reach a prohibited file);
               a technical approval never covers a material; conflicts stop the build before anything is written.
S20-06 (Med)   the integrated CS2 manifest is mandatory wherever the interactive report is published; shared
               addresses come from the trusted rule + the pin, never from the manifest being checked.
S20B-02 (Low)  service files and version-control folders are refused without mod_alias as well; without
               mod_rewrite the configuration fails closed.
All tests work on temporary copies (fixture `iso` of Stage 20c); the owner's policy and allowlists are untouched."""
from __future__ import annotations

import json
import re
import shutil
import tomllib

import pytest

from src.site import assets, check, cs2, redirects
from src.site import build as site_build
from src.site import config as C
from src.site.tomlw import dumps
from test_stage20c import BOTH, _docker, iso  # noqa: F401  (iso is a fixture)

X = "reports/dtp/data/manifest.json"           # Codex 20d: declared not_published by the dtp report


def _write_approvals(update):
    d = tomllib.loads(assets.FILE.read_text(encoding="utf-8"))
    update(d)
    assets.FILE.write_text(dumps(d), encoding="utf-8")


# ====================================================================== S20-01 (High) deny wins, one check
def test_s20_01_real_approvals_and_declarations_have_no_conflict():
    assert assets.permission_errors() == []


def test_s20_01_codex_global_interactive_cannot_approve_a_not_published_file(iso):
    before = assets.FILE.read_bytes()
    with pytest.raises(SystemExit) as e:
        assets.main(["--approve", "interactive", X])
    msg = str(e.value)
    assert X in msg and "not_published of report 'dtp'" in msg and "explicit prohibition wins" in msg
    assert "[interactive]" in msg                                   # the conflicting rule is named
    assert assets.FILE.read_bytes() == before


def test_s20_01_hand_edited_conflict_stops_the_build_before_anything_is_written(iso):
    """The Codex 20d scenario with the allowlist edited by hand: coronavirus full, the excluded dtp manifest put
    into [interactive]. The build stops before generating; the previous dist is left as it was."""
    assets.main(["--approve-report", "coronavirus", *BOTH])
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    site_build.build("production")
    out = iso.out("production")
    sentinel = out / "previous-build.txt"
    sentinel.write_text("previous", encoding="utf-8")
    _write_approvals(lambda d: d["interactive"].update({X: assets.sha(C.WEB / X)}))
    with pytest.raises(SystemExit, match=r"nothing written: .*reports/dtp/data/manifest\.json: approved in \[interactive\] "
                                         r"but not_published of report 'dtp'"):
        site_build.build("production")
    assert sentinel.is_file() and not (out / X).exists()
    errs = check.public_inventory_errors(out, "production")
    assert any(e.startswith("permission conflict: reports/dtp/data/manifest.json") for e in errs)


@pytest.mark.parametrize("section,rel,why", [
    ("interactive", "components/core.js", "outside the closed list of [interactive]"),
    ("shared", "assets/geo/world-ne50m.json", "a global approval cannot cover a material"),
    ("shared", "reports/coronavirus/app.js", "outside the closed list of [shared]"),
    ("interactive", "reports/dtp/data/meta.json", "outside the closed list of [interactive]"),
])
def test_s20_01_global_sections_are_closed_lists(iso, section, rel, why):
    with pytest.raises(SystemExit, match=re.escape(why)):
        assets.main(["--approve", section, rel])
    _write_approvals(lambda d: d[section].update({rel: assets.sha(C.WEB / rel)}))
    with pytest.raises(SystemExit, match=re.escape(why)):
        site_build.build("staging", "https://new.q-stat.ru")


@pytest.mark.parametrize("rel", [
    "assets/vendor/echarts/../../../reports/dtp/data/manifest.json",
    "./reports/dtp/data/manifest.json",
    "reports//dtp/data/manifest.json",
    "/reports/dtp/data/manifest.json",
    "reports\\dtp\\data\\manifest.json",
    "reports/dtp/data/./manifest.json",
    "Reports/DTP/data/MANIFEST.json",                # same file on a case-insensitive file system
    " reports/dtp/data/manifest.json",
])
def test_s20_01_path_spelling_cannot_bypass_the_prohibition(iso, rel):
    with pytest.raises(SystemExit):
        assets.main(["--approve", "interactive", rel])
    _write_approvals(lambda d: d["interactive"].update({rel: "0" * 64}))
    errs = assets.permission_errors()
    assert errs and any(rel in e or repr(rel) in e for e in errs), errs
    with pytest.raises(SystemExit, match="permission conflict"):
        site_build.build("production")


def test_s20_01_per_report_approval_cannot_override_not_published(iso):
    assets.main(["--approve-report", "dtp", *BOTH])
    iso.policy(lambda d: d["reports"]["dtp"].update(mode="full"))
    site_build.build("production")
    assert not (iso.out("production") / X).exists()              # O-4: the excluded manifest stays out
    _write_approvals(lambda d: d["reports"]["dtp"]["materials"].update({X: assets.sha(C.WEB / X)}))
    with pytest.raises(SystemExit, match=r"approved in \[reports\.dtp\.materials\] but not_published of report 'dtp'"):
        site_build.build("production")


def test_s20_01_technical_approval_does_not_cover_a_material(iso):
    assets.main(["--approve-report", "coronavirus", *BOTH])
    geo = "assets/geo/world-ne50m.json"

    def move(d):
        t = d["reports"]["coronavirus"]
        t["technical"][geo] = t["materials"].pop(geo)
    _write_approvals(move)
    errs = assets.permission_errors()
    assert any("technical approval of report 'coronavirus' cannot cover a material" in e for e in errs)
    iso.policy(lambda d: d["reports"]["coronavirus"].update(mode="full"))
    with pytest.raises(SystemExit, match="cannot cover a material"):
        site_build.build("production")


def test_s20_01_declared_publishable_and_not_published_elsewhere(iso):
    iso.deps(lambda d: d["coronavirus"]["materials"].append(X))
    errs = assets.permission_errors()
    assert any("declared publishable and not_published of report 'dtp'" in e for e in errs)
    with pytest.raises(SystemExit, match="refused"):
        assets.main(["--approve-report", "coronavirus", *BOTH])


@pytest.mark.parametrize("update,why", [
    (lambda d: d.update({"extra": {"assets/x.json": "0" * 64}}), "unknown section"),
    (lambda d: d["reports"].update({"no-such-report": {"technical": {}}}), "unknown report"),
    (lambda d: d["reports"].update({"dtp": {"everything": {X: "0" * 64}}}), "unknown part"),
])
def test_s20_01_unknown_sections_parts_and_reports_are_denied(iso, update, why):
    _write_approvals(update)
    assert any(why in e for e in assets.permission_errors())
    with pytest.raises(SystemExit, match=why):
        site_build.build("production")


def test_s20_01_status_lists_conflicts(iso, capsys):
    _write_approvals(lambda d: d["interactive"].update({X: "0" * 64}))
    assets.main(["--status"])
    assert "CONFLICT" in capsys.readouterr().out


# ====================================================================== S20-06 (Medium) mandatory CS2 integrity
HAS_PUBLIC = all(cs2.available(v) for v in cs2.PUBLIC_VARIANTS)


def _cs2_profile(iso, profile):
    if profile != "local":
        iso.policy(lambda d: d["reports"]["cs2-tournament"].update(mode="full", variant="aggregated"))
    site_build.build(profile, "https://new.q-stat.ru" if profile == "staging" else C.BASE_URL)
    root = iso.out(profile)
    assert check.cs2_integrity_errors(root, profile) == []
    return root, root / "reports" / "cs2-tournament"


@pytest.mark.skipif(not (cs2.available() and HAS_PUBLIC), reason="pinned CS2 builds not present")
@pytest.mark.parametrize("profile", ["local", "production", "staging"])
def test_s20_06_missing_manifest_is_an_error(iso, profile):
    root, d = _cs2_profile(iso, profile)
    (d / "manifest.json").unlink()
    assert cs2.verify_integrated(d) == ["integrated manifest.json missing"]
    assert "CS2 integrated manifest: integrated manifest.json missing" in check.check(profile)["errors"]
    shutil.rmtree(d)                                                 # the whole package gone
    assert check.cs2_integrity_errors(root, profile) == ["interactive CS2 report expected by the policy but not installed"]


@pytest.mark.skipif(not (cs2.available() and HAS_PUBLIC), reason="pinned CS2 builds not present")
@pytest.mark.parametrize("profile", ["local", "production", "staging"])
def test_s20_06_codex_repointed_shared_address_is_detected(iso, profile):
    """Codex 20d: same bytes moved to another address and the installed manifest repointed — accepted before."""
    root, d = _cs2_profile(iso, profile)
    real = root / "assets" / "vendor" / "echarts" / "echarts.min.js"
    real.rename(real.with_name("echarts-review-copy.js"))
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["shared_files"]["vendor/echarts/echarts.min.js"]["replaced_by"] = "/assets/vendor/echarts/echarts-review-copy.js"
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    probs = cs2.verify_integrated(d)
    assert "shared /assets/vendor/echarts/echarts.min.js" in probs
    assert any(p.startswith("shared_files differ from the trusted map") for p in probs)
    assert any("echarts.min.js" in e for e in check.cs2_integrity_errors(root, profile))


@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_several_related_fields_changed_together(iso):
    """NOTICE bytes, its address, its hash in shared_files and the manifest entries changed consistently."""
    import hashlib
    root, d = _cs2_profile(iso, "local")
    notice = root / "assets" / "vendor" / "echarts" / "NOTICE"
    moved = root / "assets" / "vendor" / "echarts" / "NOTICE-2"
    moved.write_bytes(notice.read_bytes() + b"\nStage20e")
    notice.unlink()
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["shared_files"]["vendor/echarts/NOTICE"] = {"replaced_by": "/assets/vendor/echarts/NOTICE-2",
                                                  "sha256": hashlib.sha256(moved.read_bytes()).hexdigest()}
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    probs = cs2.verify_integrated(d)
    assert "shared /assets/vendor/echarts/NOTICE" in probs
    assert any(p.startswith("shared_files differ from the trusted map") for p in probs)


@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_required_file_removed_with_its_manifest_entry(iso):
    root, d = _cs2_profile(iso, "local")
    (d / "app.js").unlink()
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    del m["files"]["app.js"]
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    probs = cs2.verify_integrated(d)
    assert "missing required file app.js" in probs and "upstream file app.js missing from the integrated manifest" in probs


@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_s20_06_page_must_load_echarts_from_the_trusted_address(iso):
    import hashlib
    root, d = _cs2_profile(iso, "local")
    page = d / "index.html"
    page.write_text(page.read_text(encoding="utf-8").replace(cs2.ECHARTS_SRC, "../../assets/vendor/echarts/other.js"), encoding="utf-8")
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["index.html"] = hashlib.sha256(page.read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    assert cs2.verify_integrated(d) == ["index.html does not load ECharts from the trusted shared address"]


@pytest.mark.skipif(not HAS_PUBLIC, reason="pinned CS2 builds not present")
def test_s20_06_installed_variant_must_be_the_approved_one(iso):
    iso.policy(lambda d: d["reports"]["cs2-tournament"].update(mode="full", variant="teams-pseudonymized"))
    site_build.build("production")
    root = iso.out("production")
    iso.policy(lambda d: d["reports"]["cs2-tournament"].update(variant="aggregated"))   # policy now asks for another one
    errs = check.cs2_integrity_errors(root, "production")
    assert "variant 'teams-pseudonymized' installed, 'aggregated' expected" in errs
    assert any("does not match the trusted pin of variant 'aggregated'" in e for e in errs)


def test_s20_06_card_profile_needs_no_package_but_rejects_leftovers(iso):
    site_build.build("production")                                   # owner policy: card
    root = iso.out("production")
    assert check.cs2_integrity_errors(root, "production") == []
    (root / "reports" / "cs2-tournament" / "data.js").write_text("x", encoding="utf-8")
    assert check.cs2_integrity_errors(root, "production") == ["integrated manifest.json missing"]


# ====================================================================== S20B-02 (Low) without mod_alias
SERVICE = ["error_log", "assets/a/b/c/ERROR_LOG", "assets/a/php_errorlog", "assets/a/old.SQL", "assets/a/copy.backup",
           "assets/a/note.txt~", "assets/a/.env.local", "assets/.git/config", ".git/HEAD", "assets/.svn/entries",
           "assets/.hg/requires", "assets/a/db.sqlite3", "assets/a/.user.ini", "assets/a/.DS_Store", "assets/a/Thumbs.db",
           "assets/a/sample.pbit", "assets/a/test.log", "u946446_q-stat.sql", "assets/a/.git/objects/ab/cd"]


def _fallback_patterns():
    h = redirects.htaccess(redirects.rules())
    rewrite = h.split("RewriteBase /", 1)[1]
    block = rewrite.split("<IfModule !mod_alias.c>", 1)[1].split("</IfModule>", 1)[0]
    rules = re.findall(r'RewriteRule "([^"]+)" - \[([A-Z,]+)\]', block)
    assert len(rules) == 4 and all("G" in f.split(",") for _, f in rules)
    head = rewrite.split("<IfModule !mod_alias.c>", 1)[0]
    assert "RewriteRule" not in head and "RewriteCond" not in head     # the fallback comes before every other rule
    return [re.compile(p, re.I if "NC" in f.split(",") else 0) for p, f in rules]


def test_s20b_02_rewrite_fallback_covers_every_service_path():
    pats = _fallback_patterns()
    for rel in SERVICE:
        assert any(p.search(rel) for p in pats), rel


def test_s20b_02_rewrite_fallback_blocks_no_published_file():
    for profile in ("production", "local"):
        if not (C.PROFILES[profile] / ".htaccess").exists():
            site_build.build(profile)
    pats = _fallback_patterns()
    for profile in ("production", "local"):
        root = C.PROFILES[profile]
        for f in root.rglob("*"):
            if f.is_file() and f.name != ".htaccess":
                rel = f.relative_to(root).as_posix()
                assert not any(p.search(rel) for p in pats), rel


@pytest.mark.apache
@pytest.mark.skipif(not _docker(), reason="Docker with the pinned httpd:2.4 image is not available")
@pytest.mark.parametrize("modules", ["standard", "no-alias"])
@pytest.mark.parametrize("profile", ["production", "staging"])
def test_s20b_02_apache_with_and_without_mod_alias(tmp_path, profile, modules):
    from src.site import apache_check
    site_build.build(profile, "https://new.q-stat.ru" if profile == "staging" else C.BASE_URL)
    out = tmp_path / "apache.json"
    rc = apache_check.main(["--profile", profile, "--port", "8895", "--modules", modules, "--out", str(out)])
    res = json.loads(out.read_text(encoding="utf-8"))
    assert ("alias_module" in res["loaded_modules"]) == (modules == "standard") and "rewrite_module" in res["loaded_modules"]
    assert res["ok"] == res["rows"] == 550, res["failures"][:5]
    assert all(v["ok"] and v["status"] == 410 for v in res["service_files"].values()), res["service_files"]
    assert {r for r in apache_check.SERVICE_CANARIES if "/.git/" in "/" + r or "/.svn/" in "/" + r or "/.hg/" in "/" + r} <= set(res["service_files"])
    assert rc == 0


@pytest.mark.apache
@pytest.mark.skipif(not _docker(), reason="Docker with the pinned httpd:2.4 image is not available")
def test_s20b_02_apache_without_mod_rewrite_fails_closed(tmp_path):
    from src.site import apache_check
    site_build.build("production")
    out = tmp_path / "apache.json"
    rc = apache_check.main(["--profile", "production", "--port", "8896", "--modules", "no-rewrite", "--out", str(out)])
    res = json.loads(out.read_text(encoding="utf-8"))
    assert "rewrite_module" not in res["loaded_modules"]
    assert res["fail_closed"] and all(v["status"] == 500 and not v["body_leak"] for v in res["fail_closed"].values())
    assert rc == 0
