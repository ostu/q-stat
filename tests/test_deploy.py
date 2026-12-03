"""Automated production deployment (deploy-production.ps1, tools/deploy): local, offline tests.

The server-side behaviour (atomic switch, rollback, watchdog, locks, damaged uploads …) is exercised against the
isolated sandbox on the hosting by tools/deploy/sandbox_tests.py; these tests cover the pure rules."""
import base64
import hashlib
import http.server
import io
import json
import re
import tarfile
import threading
from contextlib import redirect_stdout
from pathlib import Path

import pytest

from tools.deploy import local as L
from tools.deploy import remote as R

ROOT = Path(__file__).resolve().parents[1]
PROD = R.TARGETS["production"]
SBX = R.TARGETS["sandbox"]


def test_targets_are_fixed_and_outside_www():
    for t in R.TARGETS.values():
        assert t["root"].startswith(R.HOME + "/") and t["docroot"].startswith(R.HOME + "/")
        assert not t["root"].startswith(PROD["www"] + "/"), "deploy root must not be reachable over HTTP"
        assert not t["root"].startswith(t["www"] + "/")
    assert PROD["docroot"] == PROD["www"] + "/q-stat.ru"
    assert SBX["base"].startswith(R.HOME + "/") and not SBX["base"].startswith(PROD["www"])


def test_config_matches_helper_rules():
    for target in ("production", "sandbox"):
        cfg = L.load_config(target)
        assert cfg["docroot"] == R.TARGETS[target]["docroot"]
    with pytest.raises(L.DeployError):
        L.load_config("production", {"docroot": PROD["www"] + "/dtree.ru"})


@pytest.mark.parametrize("path", [
    R.HOME, PROD["www"], PROD["www"] + "/dtree.ru", PROD["www"] + "/dtree.ru/index.html",
    PROD["www"] + "/q-stat-backup-20261201", PROD["www"] + "/q-stat-wordpress-backup-20261129/x",
    PROD["www"] + "/q-stat.ru/../dtree.ru", PROD["root"] + "/../www/dtree.ru", PROD["root"] + "//staging",
    PROD["root"] + "/staging/../../www", "/", "", "relative/path", PROD["docroot"] + "/index.html",
    PROD["root"], "/tmp/x", R.HOME + "/q-stat-deploy-other/x"])
def test_guard_refuses_dangerous_paths(path):
    with pytest.raises(R.Refused):
        R.guard(path, PROD, allow_docroot=True)


def test_guard_allows_only_the_deploy_area_and_the_docroot():
    assert R.guard(PROD["root"] + "/staging/20261203T120000Z-1c20c3d", PROD)
    assert R.guard(PROD["root"], PROD, allow_root=True)
    assert R.guard(PROD["docroot"], PROD, allow_docroot=True)
    with pytest.raises(R.Refused):
        R.guard(PROD["docroot"], PROD)                       # the docroot only for the switch itself
    with pytest.raises(R.Refused):
        R.guard(PROD["docroot"], SBX, allow_docroot=True)   # the sandbox never touches the real site
    for name in R.PROTECTED_NAMES:
        with pytest.raises(R.Refused):
            R.guard(SBX["www"] + "/" + name + "/index.html", SBX)


def test_protected_names_cover_every_neighbour():
    assert set(R.PROTECTED_NAMES) == {"drom.dtree.ru", "dtree.ru", "ostu.games", "pano.dtree.ru", "ss.dtree.ru",
                                      "sw.dtree.ru", "q-stat-backup-20261201", "q-stat-wordpress-backup-20261129"}


def test_removal_only_of_own_id_directories():
    rid = "20261203T120000Z-1c20c3d"
    R._dry_rmtree_check(PROD["root"] + "/staging/" + rid, PROD)
    R._dry_rmtree_check(PROD["root"] + "/backups/" + rid, PROD)
    R._dry_rmtree_check(PROD["root"] + "/staging/" + rid + "/site.tmp", PROD)
    for bad in (PROD["root"] + "/backups", PROD["root"] + "/state", PROD["root"] + "/backups/old-backup",
                PROD["root"] + "/backups/" + rid + "/site", PROD["docroot"], PROD["root"] + "/logs/" + rid):
        with pytest.raises(R.Refused):
            R._dry_rmtree_check(bad, PROD)


@pytest.mark.parametrize("rel,ok", [("index.html", True), ("reports/dtp/index.html", True),
                                    ("разработка-интерактивного-дашборда/index.html", True), (".htaccess", True),
                                    ("../x", False), ("/abs", False), ("a//b", False), ("a/./b", False),
                                    ("a\\b", False), ("", False), ("a\x01b", False)])
def test_valid_rel(rel, ok):
    assert R.valid_rel(rel) is ok


def test_ids():
    assert R.ID_RX.match(L.new_id("1c20c3d6273c122842de72b0718c4719f57e927e"))
    for bad in ("x", "20261203T120000Z-1C20C3D", "20261203T120000Z-1c20c3d/../..", "../20261203T120000Z-1c20c3d"):
        with pytest.raises(R.Refused):
            R.check_id(bad)


def test_classify_extras():
    live = {"index.html": "a", "old.svg": "b", "site-ispmanager.tar.gz": "c", ".well-known/acme/x": "d",
            "yandex_123.html": "e", ".user.ini": "f", "x/shell.php": "g", "error_log": "h"}
    new = {"index.html": "z"}
    ex = R.classify_extras(live, new, [".well-known/", "google*.html", "yandex_*.html"],
                           ["site-ispmanager.tar.gz", "error_log"])
    assert ex["carry"] == [".well-known/acme/x", "yandex_123.html"]
    assert ex["drop"] == ["error_log", "old.svg", "site-ispmanager.tar.gz"]
    assert ex["blockers"] == [".user.ini", "x/shell.php"]


def test_diff_and_digest():
    d = R.diff_summary({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "9", "d": "4"})
    assert d == {"added": ["d"], "removed": ["c"], "changed": ["b"], "unchanged": 1}
    assert R.manifest_digest({"b": "2", "a": "1"}) == R.manifest_digest({"a": "1", "b": "2"})
    assert R.manifest_digest({"a": "1"}) != R.manifest_digest({"a": "2"})


def _tree(tmp_path):
    root = tmp_path / "site"
    (root / "reports" / "dtp").mkdir(parents=True)
    (root / "разработка").mkdir()
    (root / "index.html").write_text("<h1>home</h1>", encoding="utf-8")
    (root / ".htaccess").write_text("Options -Indexes\n", encoding="utf-8")
    (root / "reports" / "dtp" / "index.html").write_text("dtp", encoding="utf-8")
    (root / "разработка" / "index.html").write_text("ru", encoding="utf-8")
    return root


def test_archive_is_deterministic_and_complete(tmp_path):
    root = _tree(tmp_path)
    files, dirs, sizes = L.site_files(root)
    a1, a2 = tmp_path / "a1.tar.gz", tmp_path / "a2.tar.gz"
    L.write_archive(root, files, dirs, 1764770000, a1)
    L.write_archive(root, files, dirs, 1764770000, a2)
    assert a1.read_bytes() == a2.read_bytes()
    with tarfile.open(a1, "r:gz") as tf:
        members = tf.getmembers()
        got = {m.name: hashlib.sha256(tf.extractfile(m).read()).hexdigest() for m in members if m.isreg()}
        assert {m.name for m in members if m.isdir()} == set(dirs)
        assert all(m.uid == 0 and m.gid == 0 and m.mtime == 1764770000 for m in members)
        assert all(m.mode == (0o755 if m.isdir() else 0o644) for m in members)
    assert got == files and "разработка/index.html" in got


def test_package_problems(tmp_path):
    root = _tree(tmp_path)
    cfg = {"required_files": ["index.html", ".htaccess", "reports/dtp/index.html"]}
    files, dirs, sizes = L.site_files(root)
    assert L.package_problems(files, sizes, root, cfg, dict(files)) == []
    (root / "notes.md").write_text("x", encoding="utf-8")
    (root / "data").mkdir()
    (root / "data" / "raw.json").write_text("{}", encoding="utf-8")
    (root / ".env").write_text("x", encoding="utf-8")
    (root / "key.txt").write_text("-----BEGIN OPENSSH " + "PRIVATE KEY-----", encoding="utf-8")
    files2, _, sizes2 = L.site_files(root)
    probs = L.package_problems(files2, sizes2, root, dict(cfg, required_files=cfg["required_files"] + ["404.html"]),
                               dict(files))
    text = "\n".join(probs)
    assert "forbidden file in the package: notes.md" in text
    assert "hidden file in the package: .env" in text
    assert "secret/private marker in key.txt" in text
    assert "required file missing: 404.html" in text
    assert "not in the build manifest" in text
    assert "forbidden file in the package: data/raw.json" in text


def test_smoke_against_a_local_server(tmp_path):
    root = _tree(tmp_path)
    files, _, _ = L.site_files(root)

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=str(root), **k)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        checks = [{"url": "/", "file": "index.html", "type": "text/html"},
                  {"url": "/reports/dtp/", "file": "reports/dtp/index.html"},
                  {"url": "/разработка/", "file": "разработка/index.html"},
                  {"url": "/missing/", "status": [404]}]
        ok = R.smoke(base, checks, files, delay=0, rounds=1)
        assert ok["ok"], ok
        bad = R.smoke(base, checks, dict(files, **{"index.html": "0" * 64}), delay=0, rounds=2, wait=0)
        assert not bad["ok"] and list(bad["failed"]) == ["/"] and bad["rounds"] == 2
        assert "differs" in bad["failed"]["/"]["problems"][0]
    finally:
        srv.shutdown()


def test_smoke_checks_cover_reports_and_changed_files():
    cfg = L.load_config("production")
    files = {r: "x" for r in cfg["required_files"]}
    files.update({"about/index.html": "x", "assets/covers/new.webp": "x"})
    diff = {"added": ["assets/covers/new.webp"], "changed": ["about/index.html"], "removed": ["old.svg"]}
    urls = {c["url"] for c in L.smoke_checks(cfg, files, diff)}
    for rid in ("almaty-air", "dtp", "cs2-tournament", "wasteRussia"):
        assert f"/reports/{rid}/" in urls
    assert {"/about/", "/assets/covers/new.webp", "/assets/site/site.css", "/.htaccess"} <= urls


def _run_remote(command, params):
    buf = io.StringIO()
    b64 = base64.b64encode(json.dumps(params).encode()).decode()
    with redirect_stdout(buf):
        rc = R.main(["remote.py", command, b64])
    return rc, json.loads(buf.getvalue().rsplit(L.MARK, 1)[1])


def test_remote_refuses_faults_and_sandbox_commands_on_production():
    rc, res = _run_remote("probe", {"target": "production", "fault": "smoke_fail", "expect_docroot": PROD["docroot"]})
    assert rc and res["refused"] and "sandbox only" in res["error"]
    for cmd in ("http_smoke", "sandbox_init", "sandbox_plant", "sandbox_destroy"):
        rc, res = _run_remote(cmd, {"target": "production"})
        assert rc and res["refused"], cmd
    rc, res = _run_remote("probe", {"target": "production", "expect_docroot": PROD["www"] + "/dtree.ru"})
    assert rc and "mismatch" in res["error"]
    rc, res = _run_remote("probe", {"target": "../www/dtree.ru"})
    assert rc and "unknown target" in res["error"]


def test_local_refuses_test_options_for_production(capsys):
    assert L.main(["deploy", "--target", "production", "--fault", "smoke_fail"]) == 1
    assert L.main(["deploy", "--target", "production", "--budget-mb", "1"]) == 1
    assert "sandbox" in capsys.readouterr().out


def test_ssh_options_keep_host_key_checking():
    src = (ROOT / "tools" / "deploy" / "local.py").read_text(encoding="utf-8")
    assert '"StrictHostKeyChecking=yes"' in src and "BatchMode=yes" in src and "UpdateHostKeys=no" in src
    for f in ("tools/deploy/local.py", "tools/deploy/remote.py", "deploy-production.ps1"):
        text = (ROOT / f).read_text(encoding="utf-8")
        assert "StrictHostKeyChecking=no" not in text and "sudo " not in text, f


def test_pinned_host_keys_are_public_keys_of_the_host():
    lines = [ln for ln in (ROOT / "tools" / "deploy" / "known_hosts").read_text(encoding="ascii").splitlines() if ln]
    assert len(lines) == 3
    for ln in lines:
        host, kind, key = ln.split()[:3]
        assert host == "[s137.webhost1.ru]:9999"
        assert kind in ("ssh-ed25519", "ssh-rsa", "ecdsa-sha2-nistp256") and re.fullmatch(r"[A-Za-z0-9+/=]+", key)
    assert "PRIVATE" not in (ROOT / "tools" / "deploy" / "known_hosts").read_text(encoding="ascii")


def test_no_private_key_or_deploy_artifacts_tracked():
    import subprocess
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert not [f for f in files if f.split("/")[-1] in ("q-stat-deploy", "id_rsa", "id_ed25519")]
    assert not [f for f in files if f.startswith(("dist/", "data/"))]


def test_powershell_wrapper_is_ascii_and_51_compatible():
    text = (ROOT / "deploy-production.ps1").read_bytes()
    text.decode("ascii")                                     # PowerShell 5.1 reads BOM-less files as ANSI
    s = text.decode("ascii")
    assert "&&" not in s and "??" not in s and "?." not in s
    for p in ("-DryRun", "-Status", "-Rollback", "-Unlock", "-Yes"):
        assert f"${p[1:]}" in s


def test_checks_after_switch_never_raise():
    # the switch has already happened when these run: a failing check must come back as a result, not an error
    out = R.checks_after(R.TARGETS["sandbox"], {"_target": "sandbox", "smoke_checks": []},
                         "20260101T000000Z-abcdef0", "current")
    assert out["verify"]["ok"] is False and "error" in out["verify"]
    assert out["smoke"]["ok"] is False


def test_rollback_checks_cover_every_report_page():
    cfg = L.load_config("sandbox")
    urls = {c["url"] for c in L.rollback_checks(cfg)}
    for rel in cfg["required_files"]:
        if rel.startswith("reports/") and rel.endswith("/index.html") and rel.count("/") == 2:
            assert "/" + rel[:-len("index.html")] in urls
    assert L.server_smoke(cfg, [1]) == [1] and L.server_smoke(L.load_config("production"), [1]) is None
