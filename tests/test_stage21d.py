"""Stage 21d — release fixes for the Stage 21c review (Codex, CONDITIONAL PASS).

S21C-01 (High)   the boundary of the public folders: an NTFS junction, a symbolic link, another reparse point or a
                 hard link inside site/ or web/ must never let the build read or copy a file kept elsewhere;
                 forbidden names are compared the way Windows sees them (case, trailing dot/space, 8.3, streams).
S21C-02 (Med)    S20-06: a page on which the browser would not run ECharts (tag inside <noscript>, wrong SRI,
                 restrictive CSP) is rejected by the structural check; the browser check of the artefact
                 (src/site/release_check.py, check-release.cmd) is in tests/e2e/test_stage21d_ui.py.
S21C-03 (Med)    a failure while putting the new build in place keeps (restores) the previous build.
All scenarios run on isolated copies (fixture `iso`); real content and dist/ are untouched."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import subprocess
import sys

import pytest

from src.site import boundary, check, cs2
from src.site import build as site_build
from src.site import config as C
from site_iso import iso  # noqa: F401  (iso is a fixture)

WINDOWS = sys.platform == "win32"
MARKER = '{"review_fixture": "outside-the-public-roots"}'


def _junction(link, target):
    import _winapi
    _winapi.CreateJunction(str(target), str(link))


def _outside(tmp_path):
    d = tmp_path / "outside"
    d.mkdir()
    (d / "ordinary.json").write_text(MARKER, encoding="utf-8")
    return d


def _previous_build(iso):
    site_build.build("production")
    out = iso.out("production")
    (out / "previous.txt").write_text("previous build", encoding="utf-8")
    return out


def _no_marker(out):
    return not any(MARKER in f.read_text(encoding="utf-8", errors="replace") for f in out.rglob("*.json"))


# ====================================================================== S21C-01 boundary
@pytest.mark.skipif(not WINDOWS, reason="NTFS junctions")
@pytest.mark.parametrize("where", ["static", "report", "content", "media"])
def test_s21c_01_codex_junction_inside_a_public_folder_stops_the_build(iso, tmp_path, where):
    """Codex 21c: a junction in a copy of the static root resolved outside it; the preflight returned 0 errors and
    the build copied the marker. Now the build stops before reading anything; the previous build is kept."""
    outside = _outside(tmp_path)
    out = _previous_build(iso)
    link = {"static": C.STATIC / "synthetic-junction", "report": C.WEB / "reports" / "dtp" / "data" / "extra",
            "content": C.CONTENT / "synthetic-junction", "media": C.MEDIA / "uploads" / "2019" / "synthetic-junction"}[where]
    _junction(link, outside)
    assert (link / "ordinary.json").resolve() == (outside / "ordinary.json").resolve()   # the redirection works
    errs = check.public_source_errors()
    assert any("NTFS junction" in e and "synthetic-junction" in e or "NTFS junction" in e and "extra" in e for e in errs), errs
    with pytest.raises(SystemExit) as e:
        site_build.build("production")
    assert "NTFS junction" in str(e.value)
    assert (out / "previous.txt").exists() and _no_marker(out)
    os.rmdir(link)


@pytest.mark.skipif(not WINDOWS, reason="NTFS junctions")
def test_s21c_01_public_root_itself_being_a_junction_is_refused(iso, tmp_path):
    real = tmp_path / "static-elsewhere"
    shutil.move(str(C.STATIC), real)
    _junction(C.STATIC, real)
    assert any("public root is a NTFS junction" in e or "NTFS junction inside a public folder" in e for e in boundary.errors())
    with pytest.raises(SystemExit):
        site_build.build("production")
    os.rmdir(C.STATIC)


def test_s21c_01_symbolic_link_is_refused(iso, tmp_path):
    outside = _outside(tmp_path)
    link = C.STATIC / "synthetic-link.json"
    try:
        os.symlink(outside / "ordinary.json", link)
    except OSError as e:                       # Windows without the symlink privilege (WinError 1314)
        pytest.skip(f"symbolic links not available here: {e}")
    assert any("symbolic link" in e for e in boundary.errors())
    with pytest.raises(SystemExit):
        site_build.build("production")


def test_s21c_01_hard_link_to_a_file_elsewhere_is_refused(iso, tmp_path):
    outside = _outside(tmp_path)
    link = C.STATIC / "synthetic-hardlink.json"
    try:
        os.link(outside / "ordinary.json", link)
    except OSError as e:
        pytest.skip(f"hard links not available here: {e}")
    assert any("hard link" in e and "synthetic-hardlink.json" in e for e in boundary.errors())
    with pytest.raises(SystemExit):
        site_build.build("production")


@pytest.mark.skipif(not WINDOWS, reason="NTFS junctions")
def test_s21c_01_every_copied_source_is_checked_again_right_before_reading(iso, tmp_path):
    """A redirection created after the preflight is still caught when the file is read."""
    outside = _outside(tmp_path)
    link = C.WEB / "reports" / "dtp" / "late"
    _junction(link, outside)
    with pytest.raises(boundary.BoundaryError):
        boundary.checked(link / "ordinary.json", C.WEB)
    with pytest.raises(boundary.BoundaryError):
        boundary.files(C.WEB / "reports" / "dtp")
    os.rmdir(link)
    f = C.WEB / "reports" / "dtp" / "index.html"
    assert boundary.checked(f, C.WEB) == f


@pytest.mark.parametrize("rel", [
    "PrIvAtE/sample.json", "TOKEN.JSON", "Error_Log", "backup.SQL", "Data/x.json", "RAW/cards.json", "notes.TXT~",
    ".ENV", "Thumbs.DB", "token.json.", "token.json ", "TOKEN~1.JSO", "x.json:stream", "Credentials/a.json",
])
def test_s21c_01_codex_windows_name_variants_are_forbidden(rel):
    assert check.forbidden_file("assets/site/" + rel), rel


def test_s21c_01_ordinary_public_names_stay_allowed():
    for r in ("reports/panoramas/app.js", "reports/panoramas/data/catalog.json", "reports/dtp/data/meta.json",
              "assets/vendor/echarts/LICENSE", "assets/vendor/echarts/README.md", "reports/wasteRussia/data/LICENSE-ODbL.txt",
              "assets/site/site.css", "wp-content/uploads/2019/11/s1-1024x136.jpg", "assets/geo/LICENSE-ODbL.txt"):
        assert not check.forbidden_file(r), r


@pytest.mark.parametrize("rel", ["PrIvAtE/sample.json", "TOKEN.JSON"])
def test_s21c_01_codex_case_variants_stop_the_build(iso, rel):
    out = _previous_build(iso)
    f = C.STATIC / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text('{"review_fixture":true}', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        site_build.build("production")
    assert "forbidden file" in str(e.value)
    assert (out / "previous.txt").exists() and not list(out.rglob(rel.rsplit("/", 1)[-1]))


def test_s21c_01_real_public_folders_have_no_redirections():
    assert boundary.errors() == []


# ====================================================================== S21C-02 (S20-06) ECharts actually runs
T = cs2.ECHARTS_SRC
FILES = {"theme-boot.js", "i18n.js", "build.js", "data.js", "app.js", "styles.css", "index.html"}
HEAD = '<!doctype html><html><head><meta charset="utf-8"><script src="theme-boot.js"></script>'
TAIL = '<script src="i18n.js"></script><script src="app.js"></script></head><body></body></html>'
LIB = b"/* echarts */ var echarts = {};"


def _sri(alg, data):
    return f"{alg}-" + base64.b64encode(hashlib.new(alg, data).digest()).decode()


@pytest.mark.parametrize("case,tag", [
    ("noscript_inert", f'<noscript><script src="{T}"></script></noscript>'),            # Codex 21c
    ("title_inert", f'<title><script src="{T}"></script></title>'),
    ("textarea_inert", f'<textarea><script src="{T}"></script></textarea>'),
    ("iframe_inert", f'<iframe><script src="{T}"></script></iframe>'),
    ("invalid_sri", f'<script integrity="{_sri("sha384", b"synthetic wrong digest")}" src="{T}"></script>'),  # Codex 21c
    ("sri_weaker_alg_matches_only", f'<script integrity="{_sri("sha256", LIB)} {_sri("sha512", b"x")}" src="{T}"></script>'),
])
def test_s21c_02_codex_pages_without_executed_echarts_are_rejected(case, tag):
    html = HEAD + tag + TAIL
    assert cs2.echarts_loading_problems(html, FILES, LIB), case


@pytest.mark.parametrize("tag", [f'<script src="{T}"></script>',
                                 f'<script integrity="{_sri("sha384", LIB)}" src="{T}"></script>',
                                 f'<script integrity="{_sri("sha256", b"x")} {_sri("sha512", LIB)}" src="{T}"></script>'])
def test_s21c_02_executable_echarts_is_accepted(tag):
    assert cs2.echarts_loading_problems(HEAD + tag + TAIL, FILES, LIB) == []


def test_s21c_02_restrictive_csp_is_rejected():
    for csp in ("script-src 'none'", "default-src 'none'", "script-src https://cdn.example.org"):
        html = HEAD.replace("<head>", f'<head><meta http-equiv="Content-Security-Policy" content="{csp}">') + f'<script src="{T}"></script>' + TAIL
        assert any("Content-Security-Policy" in p for p in cs2.echarts_loading_problems(html, FILES, LIB)), csp
    ok = HEAD.replace("<head>", """<head><meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'">""")
    assert cs2.echarts_loading_problems(ok + f'<script src="{T}"></script>' + TAIL, FILES, LIB) == []


def _cs2_installed(iso):
    iso.publish(lambda d: d["reports"].update({"cs2-tournament": {"mode": "full", "variant": "aggregated"}}))
    site_build.build("production")
    root = iso.out("production")
    return root, root / "reports" / "cs2-tournament"


def _rewrite(d, old, new):
    page = d / "index.html"
    html = page.read_bytes().replace(old.encode(), new.encode(), 1)
    page.write_bytes(html)
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["index.html"] = hashlib.sha256(html).hexdigest()       # every hash check stays consistent
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


@pytest.mark.skipif(not cs2.available("aggregated"), reason="pinned CS2 build not present")
@pytest.mark.parametrize("case", ["noscript_inert", "invalid_sri", "valid_sri"])
def test_s21c_02_codex_installed_package_scenarios(iso, case):
    root, d = _cs2_installed(iso)
    tag = f'<script src="{T}"></script>'
    lib = (root / "assets" / "vendor" / "echarts" / "echarts.min.js").read_bytes()
    new = {"noscript_inert": f"<noscript>{tag}</noscript>",
           "invalid_sri": f'<script integrity="{_sri("sha384", b"synthetic wrong digest")}" src="{T}"></script>',
           "valid_sri": f'<script integrity="{_sri("sha384", lib)}" src="{T}"></script>'}[case]
    _rewrite(d, tag, new)
    errs = check.cs2_integrity_errors(root, "production")
    if case == "valid_sri":
        assert errs == []
    else:
        assert errs and not check.check("production")["errors"] == []


# ====================================================================== S21C-03 replacing the output folder
def test_s21c_03_codex_failing_final_rename_keeps_the_previous_build(iso, monkeypatch):
    out = _previous_build(iso)
    before = (out / "index.html").read_bytes()
    real = site_build._rename

    def failing(src, dst, attempts=8):
        if src.name.startswith("_tmp-"):
            raise PermissionError(5, "simulated: access denied")
        return real(src, dst, attempts=1)
    monkeypatch.setattr(site_build, "_rename", failing)
    with pytest.raises(SystemExit) as e:
        site_build.build("production")
    assert "previous build was restored" in str(e.value)
    assert (out / "index.html").read_bytes() == before and (out / "previous.txt").exists()
    assert (out.parent / "_tmp-site" / "index.html").exists()             # the prepared build is kept for inspection
    assert not (out.parent / "_prev-site").exists()
    monkeypatch.setattr(site_build, "_rename", real)
    site_build.build("production")                                       # the next build succeeds and cleans up
    assert not (out / "previous.txt").exists() and not (out.parent / "_tmp-site").exists()
    assert not (out.parent / "_prev-site").exists()


def test_s21c_03_if_even_the_restore_fails_the_previous_build_is_kept_and_named(iso, monkeypatch):
    out = _previous_build(iso)
    real = site_build._rename
    calls = []

    def failing(src, dst, attempts=8):
        calls.append((src.name, dst.name))
        if len(calls) == 1:
            return real(src, dst, attempts=1)                            # out -> _prev-site works
        raise PermissionError(5, "simulated: access denied")
    monkeypatch.setattr(site_build, "_rename", failing)
    with pytest.raises(SystemExit) as e:
        site_build.build("production")
    prev = out.parent / "_prev-site"
    assert str(prev) in str(e.value) and (prev / "previous.txt").exists()


def test_s21c_03_transient_lock_is_retried(tmp_path, monkeypatch):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    real = type(a).rename
    n = {"i": 0}

    def flaky(self, target):
        n["i"] += 1
        if n["i"] < 3:
            raise PermissionError(32, "simulated: in use")
        return real(self, target)
    monkeypatch.setattr(type(a), "rename", flaky)
    site_build._rename(a, b)
    assert b.exists() and n["i"] == 3


def test_s21c_03_no_leftover_folders_after_a_normal_build(iso):
    site_build.build("production")
    site_build.build("production")
    assert sorted(p.name for p in C.DIST.iterdir()) == ["_build", "site"]


# ====================================================================== release command
def test_check_release_command_exists_and_uses_the_artefact():
    t = (C.ROOT / "check-release.cmd").read_text(encoding="utf-8")
    assert "src.site.release_check" in t and "--build" not in t and "build-site" not in t.split("rem Run")[0].split("Usage")[1]
    gi = (C.ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "!/check-release.cmd" in gi
    tracked = subprocess.run(["git", "ls-files", "check-release.cmd"], cwd=C.ROOT, capture_output=True, text=True).stdout.strip()
    assert tracked in ("check-release.cmd", "")                          # tracked once committed
