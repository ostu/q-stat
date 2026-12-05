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


# ------------------------------------------------------------------------------ v1.0.1 Lite regression tests

def test_run_ids_are_unique_within_one_second():
    ids = {L.new_id("abcdef0123") for _ in range(200)}
    assert len(ids) == 200 and all(R.ID_RX.match(i) for i in ids)


def test_no_non_atomic_fallback():
    import inspect
    src = inspect.getsource(R.exchange)
    assert "RENAME_EXCHANGE" in src and "os.rename" not in src and "raise Refused" in src
    assert "check_exchange_supported(t, deploy)" in inspect.getsource(R.cmd_switch)


def test_backups_are_not_removed_by_default(monkeypatch):
    assert L.load_config("production")["keep_backups"] == 0 and L.load_config("sandbox")["keep_backups"] == 0
    removed = []
    monkeypatch.setattr(R, "safe_rmtree", lambda path, t: removed.append(path))
    seven = [{"id": f"2026010{i}T000000Z-abcdef0", "state": "complete", "kind": "previous"} for i in range(1, 8)]
    monkeypatch.setattr(R, "list_backups", lambda t: seven)
    assert R.finish_backups(R.TARGETS["sandbox"], 0, "x") == [] and not removed
    monkeypatch.setattr(R, "list_backups", lambda t: [            # when enabled: registered, complete ones only
        {"id": "20260109T000000Z-abcdef0", "state": "complete", "kind": "previous"},
        {"id": "20260108T000000Z-abcdef0", "state": None, "kind": None},
        {"id": "20260107T000000Z-abcdef0", "state": "complete", "kind": "previous"}])
    assert R.finish_backups(R.TARGETS["sandbox"], 1, "x") == ["20260107T000000Z-abcdef0"]


def test_production_publishes_exactly_origin_main(monkeypatch):
    a, b = "a" * 40, "b" * 40

    def fake_git(*args):
        if args[0] == "ls-remote":
            return f"{a}\trefs/heads/main"
        if args[0] == "rev-parse":
            return b
        if args[0] in ("cat-file", "diff"):
            return ""
        if args[:2] == ("show", "-s"):
            return "1700000000" if "%ct" in args[2] else "subject"
        raise AssertionError(args)

    monkeypatch.setattr(L, "git", fake_git)
    cfg = L.load_config("production")
    rel = L.resolve_release(cfg)
    assert rel["commit"] == a and any("clean export" in w for w in rel["warnings"])
    with pytest.raises(L.DeployError):
        L.resolve_release(cfg, "bbbbbbb")                     # anything but origin/main is refused


def test_package_is_built_from_the_export_not_the_working_tree():
    import inspect
    src = inspect.getsource(L.cmd_deploy)
    assert "export_release(gs, deploy_id)" in src and "cwd=repo" in src and "make_package(cfg, deploy_id, gs, repo" in src
    assert "git_state" not in src and "DIST_SITE" not in inspect.getsource(L)
    assert '"core.autocrlf=false"' in inspect.getsource(L.export_release)


class _FakeSSH:
    def __init__(self, script):
        self.script, self.calls = script, []

    def call(self, command, params, timeout=600, check=True):
        self.calls.append(command)
        res = self.script(command)
        if isinstance(res, Exception):
            raise res
        if check and not res.get("ok"):
            raise L.DeployError(f"server refused {command}: {res.get('error')}")
        return res

    def upload(self, files, remote_dir, timeout=900):
        self.calls.append("upload")


_PROBE = {"ok": True, "info": {"live": {"files": {"index.html": "0" * 64}, "digest": "d0"}, "lock": None,
                               "journal": None, "current": None, "user": "u", "python": "3.9",
                               "disk": {"account_used": 0, "budget": 1, "fs_free": 1 << 40}}}
_PREP = {"ok": True, "plan": {"files": 1, "carry": [], "drop": [], "diff": None}}


def _deploy_with(monkeypatch, tmp_path, script):
    import argparse
    cfg = L.load_config("sandbox")
    monkeypatch.setattr(L, "resolve_release", lambda cfg, commit=None: {
        "commit": "c" * 40, "branch": "test", "warnings": [], "commit_time": 0, "subject": "s"})
    monkeypatch.setattr(L, "export_release", lambda rel, i: tmp_path)
    monkeypatch.setattr(L, "run_step", lambda *a, **k: None)
    monkeypatch.setattr(L, "make_package", lambda *a, **k: {
        "dir": tmp_path, "archive": tmp_path / "a", "manifest": tmp_path / "m", "archive_sha256": "1" * 64,
        "manifest_sha256": "2" * 64, "files": {"index.html": "0" * 64}, "count": 1, "bytes": 1,
        "archive_bytes": 1, "digest": "d1"})
    monkeypatch.setattr(L, "LOGS", tmp_path / "logs")
    fake = _FakeSSH(script)
    monkeypatch.setattr(L, "SSH", lambda cfg: fake)
    a = argparse.Namespace(fault=None, skip_checks=True, dry_run=False, yes=True, verify_all=False, commit=None)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = L.cmd_deploy(cfg, a)
    return rc, buf.getvalue(), fake.calls


def test_lost_connection_during_switch_is_unknown_and_nothing_is_cleaned(monkeypatch, tmp_path):
    def script(cmd):
        return {"probe": _PROBE, "prepare": _PREP,
                "switch": L.DeployError("SSH failed (switch): connection lost")}.get(cmd, {"ok": True})
    rc, out, calls = _deploy_with(monkeypatch, tmp_path, script)
    assert rc == 2 and "RESULT: UNKNOWN" in out and "finish" not in calls and "rollback" not in calls


def test_failed_begin_never_cleans_up_another_run(monkeypatch, tmp_path):
    def script(cmd):
        return {"probe": _PROBE, "begin": {"ok": False, "error": "another deployment is active"}}.get(cmd, {"ok": True})
    rc, out, calls = _deploy_with(monkeypatch, tmp_path, script)
    assert rc == 2 and calls == ["probe", "begin"] and "before anything was written" in out


def test_refused_switch_cleans_up_the_own_candidate(monkeypatch, tmp_path):
    def script(cmd):
        return {"probe": _PROBE, "prepare": _PREP,
                "switch": {"ok": False, "error": "atomic directory exchange is not available",
                           "live_unchanged": True}}.get(cmd, {"ok": True})
    rc, out, calls = _deploy_with(monkeypatch, tmp_path, script)
    assert rc == 2 and calls[-1] == "finish" and "rollback" not in calls and "before the switch" in out


def test_state_changing_commands_run_under_the_one_lock():
    assert R.LOCKED >= {"begin", "prepare", "switch", "confirm", "rollback", "finish"}
    import inspect
    for fn in (R.cmd_begin, R.cmd_confirm, R.cmd_rollback, R.cmd_finish, R.watchdog_fire):
        assert "with Mutex(t):" in inspect.getsource(fn), fn.__name__
    wd = inspect.getsource(R.watchdog_fire)                   # cleanup only after its own rollback
    assert wd.index("do_rollback(") < wd.index("safe_staging_removal(") < wd.index("drop_lease(")


def test_helper_stays_python_39_compatible():
    import ast
    ast.parse((Path(R.__file__)).read_text(encoding="utf-8"), feature_version=(3, 9))


# ---- v1.0.2 Lite: the three Codex P1 findings

def test_unlock_is_disabled_and_changes_nothing(monkeypatch, capsys):
    """Final Lite: -Unlock makes no connection and changes nothing; it points to the manual recovery (§5). The
    server command refuses without touching state and is not a state-changing (locked) command."""
    import argparse
    import inspect
    monkeypatch.setattr(L, "SSH", lambda cfg: (_ for _ in ()).throw(AssertionError("no SSH connection expected")))
    assert L.cmd_unlock(L.load_config("sandbox"), argparse.Namespace(yes=True)) == 1
    out = capsys.readouterr().out
    assert "disabled" in out and "DEPLOYMENT.md §5" in out and "NOTHING CHANGED" in out
    assert "unlock" not in R.LOCKED
    src = inspect.getsource(R.cmd_unlock)
    assert "raise Refused" in src
    for forbidden in ("Mutex", "settle", "set_phase", "drop_lease", "rmtree", "unlink", "rename", "write_json"):
        assert forbidden not in src, forbidden


def test_undetermined_switch_keeps_everything():
    """Final Lite: identical old/new digests -> ambiguous (checked before any reading of the folders);
    switch_failed is only reported (no journal change, no metadata removal); no staging clean-up advice unless no
    operation is pending."""
    import inspect
    st = inspect.getsource(R.settle)
    assert st.index("if old == new:") < st.index("if D == old and S == new")
    assert st.index("if R == A:") < st.index("if D == R and B == A:")
    failed = st[st.index("if D == old and S == new"):st.index("if D == new and")]
    assert "set_phase" not in failed and "remove_pending_backup" not in failed
    assert inspect.getsource(R.cmd_switch).count("remove_pending_backup(") == 1   # only after a proven renameat2 error
    status = inspect.getsource(L.cmd_status)
    assert "KEEP them" in status and 'i.get("lock")' in status


def test_fix02_rollback_needs_an_explicit_id_and_automatic_rollback_only_its_own_backup(monkeypatch, tmp_path, capsys):
    """FIX-02: -Rollback without -To changes nothing and names the suggested backup; with -To it sends exactly that
    id. Automatic rollback and the watchdog restore only backups/<the unconfirmed publication>."""
    import argparse
    import inspect
    status = {"ok": True, "info": {"backups": [{"id": "20261201T000000Z-aaaaaaa-111111", "kind": "previous",
                                                "has_site": True, "content": {"commit": "a" * 40}}],
                                   "rollback_suggestion": {"id": "20261201T000000Z-aaaaaaa-111111",
                                                           "why": "the version replaced by the live publication"}}}
    fake = _FakeSSH(lambda cmd: status if cmd == "status" else {"ok": True, "restored_files": {}, "verify": {"ok": True},
                                                                "finish": {"ok": True}})
    monkeypatch.setattr(L, "SSH", lambda cfg: fake)
    monkeypatch.setattr(L, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(L, "run_smoke", lambda *a, **k: {"ok": True})
    cfg = L.load_config("sandbox")
    assert L.cmd_rollback(cfg, argparse.Namespace(to=None, yes=True)) == 1
    out = capsys.readouterr().out
    assert fake.calls == ["status"] and "-Rollback -To 20261201T000000Z-aaaaaaa-111111" in out and "NOTHING CHANGED" in out
    sent = {}
    orig = fake.call
    fake.call = lambda c, p, timeout=600, check=True: (sent.update({c: p}), orig(c, p, timeout, check))[1]
    assert L.cmd_rollback(cfg, argparse.Namespace(to="20261201T000000Z-aaaaaaa-111111", yes=True)) == 0
    assert sent["rollback"]["to"] == "20261201T000000Z-aaaaaaa-111111" and sent["rollback"]["manual"] is True
    rb = inspect.getsource(R.cmd_rollback)
    assert 'backup_id = p.get("to")' in rb and "own_backup_of(t, deploy)" in rb and "cands" not in rb
    assert "own_backup_of(t, deploy)" in inspect.getsource(R.watchdog_fire)
    assert 'kind"] == "previous"' in inspect.getsource(R.suggest_backup)       # rolled-back versions not offered


def test_fix03_unproven_switch_or_rollback_result_is_unknown(monkeypatch, tmp_path):
    """FIX-03: a switch error without the server's proof (live_unchanged) and a failed automatic rollback both end
    in RESULT: UNKNOWN with a pointer to -Status; nothing claims production is unchanged, nothing is cleaned up."""
    def after_exchange(cmd):
        return {"probe": _PROBE, "prepare": _PREP,
                "switch": {"ok": False, "error": "OSError: rename failed", "live_unchanged": False}}.get(cmd, {"ok": True})
    rc, out, calls = _deploy_with(monkeypatch, tmp_path, after_exchange)
    assert rc == 2 and "RESULT: UNKNOWN" in out and "-Status" in out and "not changed" not in out
    assert "finish" not in calls and "rollback" not in calls

    def rollback_lost(cmd):
        return {"probe": _PROBE, "prepare": _PREP,
                "switch": {"ok": True, "method": "exchange", "switch_ms": 1, "backup": "b",
                           "verify": {"ok": False, "problems": ["x"]}},
                "rollback": L.DeployError("SSH failed (rollback): connection lost")}.get(cmd, {"ok": True})
    rc, out, calls = _deploy_with(monkeypatch, tmp_path, rollback_lost)
    assert rc == 2 and "RESULT: UNKNOWN" in out and "-Status" in out and "rolls back automatically" not in out
    import re
    src = Path(R.__file__).read_text(encoding="utf-8")             # the live folder is swapped only via swap_live()
    assert re.findall(r"(?<![\w.])exchange\((\w+), (\w+)\)", src) == [("a", "doc"), ("a", "b")]
    assert re.findall(r"(?<!def )swap_live\((\w+), (\w+)\)", src) == [("new_site", "doc"), ("bsite", "doc")]
