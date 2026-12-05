"""Q-Stat deploy — local orchestrator (called by deploy-production.ps1; Windows PowerShell 5.1 friendly).

    python -m tools.deploy.local deploy  [--dry-run] [--yes] [--verify-all]
    python -m tools.deploy.local status
    python -m tools.deploy.local rollback [--to <backup id>] [--yes]
    python -m tools.deploy.local unlock   (disabled: points to the manual recovery)
    (all: --target production|sandbox; sandbox = the isolated test copy on the hosting)

Transport: Windows OpenSSH (ssh.exe/scp.exe) with the pinned host keys of tools/deploy/known_hosts and
StrictHostKeyChecking=yes. The server-side helper tools/deploy/remote.py is sent on stdin of every call
(`python3 -I -`), so nothing is installed on the hosting and the helper always matches this commit.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

from . import remote as R

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
WORK = ROOT / "dist" / "_deploy"
LOGS = ROOT / "data" / "deploy-logs"
MARK = "@@QSTAT-DEPLOY-RESULT@@"
ARG_RX = re.compile(r"^[A-Za-z0-9_=+/-]+$")
# never in a public package, whatever the build says (in addition to the build's own checks)
FORBIDDEN_PARTS = {".git", ".svn", ".ssh", ".venv", "__pycache__", "node_modules"}          # anywhere in the path
FORBIDDEN_TOP = {"data", "_internal", "_incoming", "_docs", "tests", "src", "tools", "dist"}  # repository folders
FORBIDDEN_SUFFIXES = (".py", ".pyc", ".toml", ".md", ".env", ".pem", ".key", ".ppk", ".p12", ".pfx", ".sql",
                      ".sqlite", ".db", ".bak", ".log", ".zip", ".gz", ".tar", ".7z", ".pbix", ".pbit", ".xlsx",
                      ".xls", ".csv.bak", ".swp", ".ps1", ".cmd", ".sh")
FORBIDDEN_NAMES = {"id_rsa", "id_ed25519", "q-stat-deploy", "known_hosts", "authorized_keys", ".env", "wp-config.php",
                   "credentials.json", "token.json", "manifest.json.bak"}
SECRET_MARKERS = (b"-----BEGIN OPENSSH PRIVATE KEY", b"-----BEGIN RSA PRIVATE KEY", b"PRIVATE KEY-----",
                  b"u946446_q-stat.sql", b"\\Users\\dtree", b"/Users/dtree")
TEXT_EXT = (".html", ".js", ".css", ".json", ".txt", ".xml", ".svg", ".htaccess", ".webmanifest")


class DeployError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ output

def say(stage: str, msg: str) -> None:
    print(f"[{stage}] {msg}", flush=True)


class Journal:
    """Local deployment log: data/deploy-logs/<id>.json (no secrets: names, hashes, counts, results)."""

    def __init__(self, deploy_id: str | None, kind: str, target: str):
        self.path = (LOGS / f"{deploy_id}.json") if deploy_id else None
        self.data = {"deploy": deploy_id, "kind": kind, "target": target, "started": R.now(), "steps": []}

    def step(self, name: str, ok: bool, **info) -> None:
        self.data["steps"].append(dict(step=name, ok=ok, time=R.now(), **info))
        self.save()

    def set(self, **info) -> None:
        self.data.update(info)
        self.save()

    def save(self) -> None:
        if self.path:
            LOGS.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------------------------------------- config

def load_config(target: str, override: dict | None = None) -> dict:
    cfg = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
    if target not in cfg["targets"]:
        raise DeployError(f"unknown target {target}")
    t = dict(cfg["targets"][target])
    cfg.update(t, target=target)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k] = dict(cfg[k], **v)
        else:
            cfg[k] = v
    if cfg["docroot"] != R.TARGETS[target]["docroot"] and not (override or {}).get("_allow_mismatch"):
        raise DeployError(f"config docroot {cfg['docroot']} differs from the helper's rule for {target}")
    return cfg


def windows_tool(name: str) -> str:
    sysdir = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "OpenSSH" / f"{name}.exe"
    if sysdir.is_file():
        return str(sysdir)
    found = shutil.which(name)
    if not found:
        raise DeployError(f"{name} not found (install the Windows OpenSSH client)")
    return found


# ------------------------------------------------------------------------------------------------- SSH

PACE_FILE = WORK / "ssh-pace.json"


class SSH:
    """Windows OpenSSH with pinned host keys. Connections are paced (ssh.min_interval seconds apart, across all
    local processes through dist/_deploy/ssh-pace.json, which also counts them): a burst of logins looks like an
    attack to the hosting firewall (BitNinja), which then blocks the client's address."""

    def _pace(self) -> None:
        try:
            st = json.loads(PACE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st = {"last": 0.0, "count": 0}
        gap = float(self.cfg["ssh"].get("min_interval", 3)) - (time.time() - float(st.get("last", 0)))
        if gap > 0:
            time.sleep(gap)
        try:
            PACE_FILE.parent.mkdir(parents=True, exist_ok=True)
            PACE_FILE.write_text(json.dumps({"last": time.time(), "count": int(st.get("count", 0)) + 1}),
                                 encoding="utf-8")
        except OSError:
            pass

    def __init__(self, cfg: dict):
        s = cfg["ssh"]
        self.cfg = cfg
        self.dest = f"{s['user']}@{s['host']}"
        self.identity = os.path.expanduser(s["identity"])
        kh = Path(s["known_hosts"])
        self.known_hosts = (kh if kh.is_absolute() else ROOT / kh).as_posix()
        if not Path(self.identity).is_file():
            raise DeployError(f"SSH key not found: {s['identity']} (see _docs/DEPLOYMENT.md, new computer)")
        if not Path(self.known_hosts).is_file():
            raise DeployError(f"pinned host keys not found: {self.known_hosts}")
        self.opts = ["-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
                     "-o", f"UserKnownHostsFile={self.known_hosts}", "-o", f"GlobalKnownHostsFile={self.known_hosts}",
                     "-o", "UpdateHostKeys=no", "-o", "IdentitiesOnly=yes", "-o", "PasswordAuthentication=no",
                     "-o", "KbdInteractiveAuthentication=no", "-o", f"ConnectTimeout={s.get('connect_timeout', 20)}",
                     "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4", "-o", "LogLevel=ERROR",
                     "-i", self.identity]
        self.port = str(int(s["port"]))
        self.src = (HERE / "remote.py").read_bytes()

    def call(self, command: str, params: dict, timeout: int = 600, check: bool = True) -> dict:
        params = dict(params, target=self.cfg["target"])
        b64 = base64.b64encode(json.dumps(params, ensure_ascii=False).encode("utf-8")).decode("ascii")
        if command not in R.COMMANDS or not ARG_RX.match(b64):
            raise DeployError(f"bad remote command {command}")
        argv = [windows_tool("ssh"), *self.opts, "-p", self.port, self.dest, f"python3 -I - {command} {b64}"]
        self._pace()
        try:
            proc = subprocess.run(argv, input=self.src, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise DeployError(f"SSH command {command} timed out after {timeout} s")
        out = proc.stdout.decode("utf-8", "replace")
        if MARK not in out:
            raise DeployError(f"SSH failed ({command}): {ssh_problem(proc.stderr.decode('utf-8', 'replace'))}")
        res = json.loads(out.rsplit(MARK, 1)[1].strip().splitlines()[0])
        if check and not res.get("ok"):
            raise DeployError(f"server refused {command}: {res.get('error') or res.get('problems')}")
        return res

    def upload(self, files: list[Path], remote_dir: str, timeout: int = 900) -> None:
        argv = [windows_tool("scp"), *self.opts, "-P", self.port, "-q", *[str(f) for f in files],
                f"{self.dest}:{remote_dir}/"]
        self._pace()
        try:
            proc = subprocess.run(argv, capture_output=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise DeployError(f"upload timed out after {timeout} s")
        if proc.returncode != 0:
            raise DeployError(f"upload failed: {ssh_problem(proc.stderr.decode('utf-8', 'replace'))}")


def ssh_problem(stderr: str) -> str:
    s = stderr.strip()
    if "Host key verification failed" in s or "REMOTE HOST IDENTIFICATION HAS CHANGED" in s or \
            "No ED25519 host key is known" in s or "host key for" in s.lower():
        return "HOST KEY MISMATCH — the server's key is not the pinned one (tools/deploy/known_hosts). " \
               "Do not continue; confirm the fingerprint with the hosting provider. " + s[-300:]
    if "Permission denied" in s:
        return "authentication refused (key not accepted). " + s[-200:]
    if "Could not resolve" in s or "Name or service not known" in s or "No such host" in s:
        return "host name not resolved. " + s[-200:]
    if "timed out" in s.lower() or "Connection refused" in s or "Connection closed" in s or             "Connection reset" in s or "kex_exchange_identification" in s:
        return "server not reachable (network problem or the hosting firewall blocked this address). " + s[-200:]
    return s[-400:] or "no output"


# ------------------------------------------------------------------------------------------------- git

def git(*args: str) -> str:
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    p = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, env=env, timeout=120)
    if p.returncode != 0:
        raise DeployError(f"git {' '.join(args)} failed: {p.stderr.strip()[-300:]}")
    return p.stdout.strip()


def resolve_release(cfg: dict, commit: str | None = None) -> dict:
    """The one commit that is published. Production: exactly what GitHub has as `require_branch` (origin/main),
    read now; sandbox: HEAD of this checkout (or --commit). The package is built from a clean export of that
    commit (export_release), so the state of this working tree and parallel work in it never reach the site."""
    if not (ROOT / ".git").exists() or not (ROOT / "src" / "site" / "build.py").is_file():
        raise DeployError(f"not the Q-Stat repository: {ROOT}")
    warnings = []
    if cfg["target"] == "production":
        remote = git("ls-remote", "origin", f"refs/heads/{cfg['require_branch']}").split()
        if not remote:
            raise DeployError(f"cannot read origin/{cfg['require_branch']} from GitHub")
        sha = remote[0]
        if commit and not sha.startswith(commit.lower()):
            raise DeployError(f"commit {commit} is not origin/{cfg['require_branch']} ({sha[:7]}): production "
                              f"publishes only that commit")
        label = f"origin/{cfg['require_branch']}"
    else:
        sha = git("rev-parse", "--verify", (commit or "HEAD") + "^{commit}")
        label = commit or git("rev-parse", "--abbrev-ref", "HEAD")
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise DeployError(f"unexpected commit id {sha!r}")
    try:
        git("cat-file", "-e", sha + "^{commit}")
    except DeployError:
        raise DeployError(f"commit {sha[:7]} ({label}) is not in this repository yet — run `git fetch` first")
    head = git("rev-parse", "HEAD")
    if head != sha:
        warnings.append(f"this checkout is at {head[:7]}; publishing {label} = {sha[:7]} from a clean export")
    if git("diff", "--name-only", sha, "--", "tools/deploy", "deploy-production.ps1"):
        warnings.append(f"the deployment tool in this checkout differs from {sha[:7]}")
    for w in warnings:
        say("note", w)
    return {"commit": sha, "branch": label, "warnings": warnings,
            "commit_time": int(git("show", "-s", "--format=%ct", sha)), "subject": git("show", "-s", "--format=%s", sha)}


def export_release(rel: dict, deploy_id: str) -> Path:
    """`git archive <sha>` into dist/_deploy/<id>/src/q-stat (bytes exactly as in Git, no eol conversion) plus a
    copy of the pinned CS2 bundle next to it (the build verifies that bundle against the pin by SHA-256)."""
    src = WORK / deploy_id / "src"
    repo = src / "q-stat"
    if src.exists():
        raise DeployError(f"export folder already exists: {src}")
    repo.mkdir(parents=True)
    tar_path = src / "export.tar"
    with open(tar_path, "wb") as out:
        p = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar",
                            rel["commit"]], cwd=ROOT, stdout=out, stderr=subprocess.PIPE, timeout=300)
    if p.returncode != 0:
        raise DeployError(f"git archive failed: {p.stderr.decode('utf-8', 'replace')[-300:]}")
    with tarfile.open(tar_path) as tf:
        for m in tf:
            if not (m.isreg() or m.isdir()) or not R.valid_rel(m.name.rstrip("/")):
                if m.issym() or m.islnk():
                    raise DeployError(f"link in the commit: {m.name}")
                continue
            tf.extract(m, repo, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
    tar_path.unlink()
    lock = json.loads((repo / "site" / "content" / "cs2_source.json").read_text(encoding="utf-8"))
    common = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir")).parent
    cands = [(ROOT / lock["release_dir"]).resolve(), (common / lock["release_dir"]).resolve()]
    bundle = next((c for c in cands if c.is_dir()), None)
    dest = (repo / lock["release_dir"]).resolve()
    if bundle is None:
        raise DeployError(f"CS2 bundle not found (looked in {', '.join(map(str, cands))})")
    if src.resolve() not in dest.parents:
        raise DeployError(f"unexpected CS2 release_dir {lock['release_dir']!r}")
    shutil.copytree(bundle, dest)
    return repo


def python_exe() -> str:
    venv = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(venv) if venv.is_file() else sys.executable


def run_step(stage: str, argv: list[str], timeout: int, cwd: Path = ROOT) -> None:
    say(stage, " ".join(Path(a).name if i == 0 else a for i, a in enumerate(argv)))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(argv, cwd=cwd, env=env, timeout=timeout, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    tail = "\n".join((p.stdout + p.stderr).strip().splitlines()[-6:])
    if p.returncode != 0:
        raise DeployError(f"{stage} failed (exit {p.returncode}):\n{tail}")
    say(stage, "OK — " + (tail.splitlines()[-1] if tail else "done"))


# --------------------------------------------------------------------------------------------- package

def site_files(root: Path) -> tuple[dict, list, dict]:
    files, dirs, sizes = {}, [], {}
    for p in sorted(root.rglob("*")):
        rel = p.relative_to(root).as_posix()
        if p.is_symlink():
            raise DeployError(f"symbolic link in the build: {rel}")
        if p.is_dir():
            dirs.append(rel)
        elif p.is_file():
            data = p.read_bytes()
            files[rel] = hashlib.sha256(data).hexdigest()
            sizes[rel] = len(data)
        else:
            raise DeployError(f"special file in the build: {rel}")
    return files, dirs, sizes


def package_problems(files: dict, sizes: dict, root: Path, cfg: dict, build_manifest: dict) -> list[str]:
    out = []
    if set(files) != set(build_manifest):
        out += [f"not in the build manifest: {r}" for r in sorted(set(files) - set(build_manifest))][:10]
        out += [f"missing since the build: {r}" for r in sorted(set(build_manifest) - set(files))][:10]
    out += [f"changed since the build: {r}" for r in sorted(set(files) & set(build_manifest))
            if files[r] != build_manifest[r]][:10]
    out += [f"required file missing: {r}" for r in cfg["required_files"] if r not in files]
    for rel in files:
        parts = rel.split("/")
        low = rel.lower()
        if not R.valid_rel(rel):
            out.append(f"unsafe file name: {rel!r}")
        forbidden = set(parts) & FORBIDDEN_PARTS or parts[0] in FORBIDDEN_TOP or parts[-1] in FORBIDDEN_NAMES
        if forbidden or low.endswith(FORBIDDEN_SUFFIXES):
            out.append(f"forbidden file in the package: {rel}")
        if any(p.startswith(".") for p in parts) and rel != ".htaccess":
            out.append(f"hidden file in the package: {rel}")
        if low.endswith(TEXT_EXT) or parts[-1] == ".htaccess":
            data = (root / rel).read_bytes()
            for m in SECRET_MARKERS:
                if m in data:
                    out.append(f"secret/private marker in {rel}")
                    break
    if sum(sizes.values()) <= 0:
        out.append("empty build")
    return out


def write_archive(root: Path, files: dict, dirs: list, mtime: int, arch: Path) -> None:
    """Deterministic tar.gz: sorted entries, PAX (UTF-8 names), uid/gid 0, modes 755/644, one mtime, gzip mtime 0."""
    with open(arch, "wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", compresslevel=9, mtime=0) as gz:
            with tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as tf:
                for d in sorted(dirs):
                    ti = tarfile.TarInfo(d)
                    ti.type, ti.mode, ti.mtime = tarfile.DIRTYPE, 0o755, mtime
                    ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, "", ""
                    tf.addfile(ti)
                for rel in sorted(files):
                    data = (root / rel).read_bytes()
                    if hashlib.sha256(data).hexdigest() != files[rel]:
                        raise DeployError(f"file changed while packing: {rel}")
                    ti = tarfile.TarInfo(rel)
                    ti.size, ti.mode, ti.mtime = len(data), 0o644, mtime
                    ti.uid, ti.gid, ti.uname, ti.gname = 0, 0, "", ""
                    tf.addfile(ti, io.BytesIO(data))


def make_package(cfg: dict, deploy_id: str, gs: dict, repo: Path, fault: str | None = None) -> dict:
    """Verify the export's dist/site against its build manifest and pack it (deterministic tar.gz + manifest)."""
    site, build_meta = repo / "dist" / "site", repo / "dist" / "_build" / "production"
    meta = json.loads((build_meta / "build.json").read_text(encoding="utf-8"))
    if meta.get("profile") != "production" or (cfg["site_url"] and meta.get("base_url") != cfg["site_url"]):
        raise DeployError(f"dist/site is not a production build for {cfg['site_url']} ({meta.get('base_url')})")
    build_manifest = json.loads((build_meta / "MANIFEST.json").read_text(encoding="utf-8"))
    files, dirs, sizes = site_files(site)
    if fault == "incomplete_build":                     # sandbox test: a build that lost a report
        for rel in [r for r in files if r.startswith("reports/almaty-air/")]:
            files.pop(rel), sizes.pop(rel), build_manifest.pop(rel)
    problems = package_problems(files, sizes, site, cfg, build_manifest)
    if problems:
        raise DeployError("the build is not publishable:\n  " + "\n  ".join(problems[:30]))
    used_dirs = sorted({"/".join(r.split("/")[:i]) for r in files for i in range(1, r.count("/") + 1)})
    if fault == "incomplete_build":
        dirs = used_dirs
    if set(dirs) != set(used_dirs):
        raise DeployError(f"empty folders in the build: {sorted(set(dirs) - set(used_dirs))[:5]}")
    out = WORK / deploy_id
    out.mkdir(parents=True, exist_ok=True)
    arch = out / "site.tar.gz"
    write_archive(site, files, dirs, gs["commit_time"], arch)
    manifest = {"format": R.FORMAT, "deploy": deploy_id, "commit": gs["commit"], "branch": gs["branch"],
                "source": f"git archive {gs['commit']}",
                "subject": gs["subject"], "commit_time": gs["commit_time"], "site_url": cfg["site_url"],
                "created": R.now(), "files": files, "dirs": dirs, "count": len(files), "bytes": sum(sizes.values()),
                "digest": R.manifest_digest(files)}
    mf = out / "manifest.json"
    mf.write_text(json.dumps(manifest, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    # re-read the archive: every member equals the manifest
    with tarfile.open(arch, "r:gz") as tf:
        seen = {}
        for m in tf:
            if m.isreg():
                seen[m.name] = hashlib.sha256(tf.extractfile(m).read()).hexdigest()
    if seen != files:
        raise DeployError("archive re-read differs from the manifest")
    return {"dir": out, "archive": arch, "manifest": mf, "archive_sha256": R.sha256_file(str(arch)),
            "manifest_sha256": R.sha256_file(str(mf)), "files": files, "count": len(files),
            "bytes": sum(sizes.values()), "archive_bytes": arch.stat().st_size, "digest": manifest["digest"]}


# ---------------------------------------------------------------------------------------------- smoke

def smoke_checks(cfg: dict, files: dict, diff: dict | None, verify_all: bool = False) -> list[dict]:
    if verify_all:
        return [{"url": "/" + (r[:-len("index.html")] if r.endswith("index.html") else r), "file": r}
                for r in sorted(files) if r != ".htaccess"] + [c for c in cfg["smoke"]["checks"] if "status" in c]
    checks = [dict(c) for c in cfg["smoke"]["checks"]]
    have = {c["url"] for c in checks}
    reports = sorted({r.split("/")[1] for r in files if r.startswith("reports/") and r.count("/") == 2
                      and r.endswith("/index.html")})
    for rid in reports:                                      # every analytical report page
        url = f"/reports/{rid}/"
        if url not in have:
            checks.append({"url": url, "file": f"reports/{rid}/index.html"})
            have.add(url)
    if diff:                                                 # files this deployment changes: the new version is served
        changed = [r for r in diff["added"] + diff["changed"] if r != ".htaccess" and r in files]
        changed.sort(key=lambda r: (not r.endswith((".html", ".css", ".js")), r))
        for rel in changed[: int(cfg["smoke"]["changed_files_to_check"])]:
            url = "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)
            if url not in have:
                checks.append({"url": url, "file": rel})
                have.add(url)
    return [c for c in checks if "file" not in c or c["file"] in files]


def server_smoke(cfg: dict, checks: list) -> list | None:
    """The sandbox is not served by the web server: its smoke checks run on the server (127.0.0.1), inside the
    switch/rollback call. Production is checked over HTTPS from this computer."""
    return checks if cfg["target"] == "sandbox" else None


def run_smoke(cfg: dict, res: dict, checks: list, files: dict, delay: float | None = None) -> dict:
    if cfg["target"] == "sandbox":
        return res.get("smoke") or {"ok": False, "error": "no smoke result from the server"}
    s = cfg["smoke"]
    return R.smoke(cfg["site_url"], checks, files, delay=s["delay"] if delay is None else delay,
                   rounds=int(s["rounds"]), wait=float(s["wait"]))


def rollback_checks(cfg: dict) -> list[dict]:
    """Smoke checks for a restored version whose file list is known only on the server (the server drops the
    checks of files that version does not have)."""
    files = {r: "" for r in cfg["required_files"]}
    files.update({c["file"]: "" for c in cfg["smoke"]["checks"] if "file" in c})
    return smoke_checks(cfg, files, None)


# --------------------------------------------------------------------------------------------- commands

def new_id(commit: str) -> str:
    """Unique per run: time, commit and 6 random hex digits (two runs in the same second never share an id)."""
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + commit[:7] + "-" + os.urandom(3).hex()


def confirm_prompt(text: str, assume_yes: bool) -> None:
    if assume_yes:
        return
    ans = input(f"{text} Type 'yes' to continue: ").strip().lower()
    if ans != "yes":
        raise DeployError("cancelled by the user")


def probe_params(cfg: dict, need: int = 0, manifest: bool = False) -> dict:
    return {"expect_docroot": cfg["docroot"], "budget_mb": cfg["disk_budget_mb"], "min_free_mb": cfg["min_free_mb"],
            "need_bytes": need, "manifest": manifest}


def cmd_deploy(cfg: dict, a: argparse.Namespace) -> int:
    fault = a.fault if cfg["target"] == "sandbox" else None
    if a.fault and cfg["target"] != "sandbox":
        raise DeployError("test faults are allowed for the sandbox only")
    if a.skip_checks and cfg["target"] != "sandbox":
        raise DeployError("--skip-checks is allowed for the sandbox only")
    gs = resolve_release(cfg, a.commit)
    deploy_id = new_id(gs["commit"])
    J = Journal(deploy_id + ("-dry-run" if a.dry_run else ""), "dry-run" if a.dry_run else "deploy", cfg["target"])
    J.set(commit=gs["commit"], branch=gs["branch"], subject=gs["subject"], warnings=gs.get("warnings", []))
    say("preflight", f"target {cfg['target']} ({cfg['site_url'] or cfg['docroot']}), commit {gs['commit'][:7]} "
                     f"= {gs['branch']} ({gs['subject'][:60]})")
    py = python_exe()
    if not a.skip_checks:                                # checks of the deployment tool itself (this checkout)
        run_step("tests", [py, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_deploy.py",
                           "tests/test_security.py"], 900)
    repo = export_release(gs, deploy_id)
    say("export", f"git archive {gs['commit'][:7]} -> {repo.as_posix()}")
    run_step("build", [py, "-m", "src.site.build", "--profile", "production"], 1800, cwd=repo)
    if not a.skip_checks:
        run_step("release-check", [py, "-m", "src.site.release_check", "--profile", "production"], 3600, cwd=repo)
    J.step("checks", True, skipped=bool(a.skip_checks), export=str(repo))
    pkg = make_package(cfg, deploy_id, gs, repo, fault)
    say("package", f"{pkg['count']} files, {pkg['bytes'] / 1e6:.1f} MB, archive {pkg['archive_bytes'] / 1e6:.1f} MB, "
                   f"sha256 {pkg['archive_sha256'][:16]}…")
    J.step("package", True, files=pkg["count"], bytes=pkg["bytes"], archive_sha256=pkg["archive_sha256"],
           manifest_digest=pkg["digest"])

    if fault == "ssh_error":
        cfg["ssh"]["host"] = "q-stat-deploy-test.invalid"
    if fault == "hostkey_mismatch":
        cfg["ssh"]["known_hosts"] = str(fake_known_hosts(cfg))
    if fault == "wrong_path":
        cfg["docroot"] = "/var/www/u946446/data/www/dtree.ru"
    ssh = SSH(cfg)
    need = pkg["bytes"] + pkg["archive_bytes"] + 1024 * 1024
    pr = ssh.call("probe", dict(probe_params(cfg, need, manifest=True), selftest=bool(a.dry_run)), check=False)
    if not pr.get("ok"):
        J.step("probe", False, problems=pr.get("problems") or pr.get("error"))
        raise DeployError(f"server preflight failed: {pr.get('error') or pr.get('problems')}")
    info = pr["info"]
    live = info["live"]
    lock = info.get("lock")
    if lock:
        raise DeployError(f"another deployment is active on the server: {lock.get('deploy')} "
                          f"(started {lock.get('started')}); see -Status")
    if info.get("journal") and info["journal"].get("phase") in ("switching", "switched", "rolling_back"):
        raise DeployError(f"an interrupted deployment needs attention: {info['journal']}")
    d = R.diff_summary(live["files"], pkg["files"])
    ex = R.classify_extras(live["files"], pkg["files"], cfg["carry"], cfg["drop_ok"])
    disk = info["disk"]
    say("server", f"SSH OK, host key pinned, user {info['user']}, python {info['python']}; live site "
                  f"{len(live['files'])} files ({'= current deploy record' if info.get('current') and info['current'].get('digest') == live['digest'] else 'no deploy record' if not info.get('current') else 'DIFFERS from the deploy record'})")
    say("server", f"disk: account {disk['account_used'] / 2**20:.0f} MB used, budget {disk['budget'] / 2**20:.0f} MB, "
                  f"need ~{need / 2**20:.0f} MB; filesystem free {disk['fs_free'] / 2**30:.0f} GB")
    say("plan", f"added {len(d['added'])}, changed {len(d['changed'])}, removed {len(d['removed'])}, "
                f"unchanged {d['unchanged']}; carried over {len(ex['carry'])}; left out (kept in backup) "
                f"{len(ex['drop'])}; blockers {len(ex['blockers'])}")
    for k in ("carry", "drop", "blockers"):
        for r in ex[k][:25]:
            say("plan", f"  {k}: {r}")
    J.step("probe", True, live_files=len(live["files"]), live_digest=live["digest"], disk=disk,
           diff={k: (len(v) if isinstance(v, list) else v) for k, v in d.items()}, extras=ex)
    if ex["blockers"]:
        raise DeployError("unknown server files would be lost — check them and list them in config.json "
                          "('carry' to keep them on the site, 'drop_ok' to leave them in the backup only)")
    if pkg["digest"] == live["digest"] and not ex["carry"]:
        say("plan", "the live site is already exactly this version")
    if a.dry_run:
        sel = info.get("selftest") or {}
        say("dry-run", f"path-guard self-test: {'OK' if sel.get('ok') else 'FAILED ' + str(sel.get('allowed'))}")
        say("dry-run", "nothing was uploaded or changed. RESULT: DRY RUN OK" if sel.get("ok") else "RESULT: FAILED")
        return 0 if sel.get("ok") else 1

    confirm_prompt(f"Publish {gs['commit'][:7]} ({gs['subject'][:60]}) to {cfg['site_url'] or cfg['target']}?", a.yes)
    if cfg["target"] == "production" and resolve_release(cfg)["commit"] != gs["commit"]:
        raise DeployError(f"origin/{cfg['require_branch']} moved during this run (was {gs['commit'][:7]}) — start again")
    phase = "not-begun"                                  # nothing to clean up on the server until begin succeeded
    try:
        ssh.call("begin", {"deploy": deploy_id, "expect_docroot": cfg["docroot"], "commit": gs["commit"],
                           "client": os.environ.get("COMPUTERNAME", "?")})
        phase = "pre-switch"
        J.step("begin", True)
        upload_files = [pkg["archive"], pkg["manifest"]]
        if fault == "corrupt_archive":                      # sandbox test: damaged transfer
            bad = pkg["dir"] / "corrupt" / "site.tar.gz"
            bad.parent.mkdir(exist_ok=True)
            data = bytearray(pkg["archive"].read_bytes())
            data[len(data) // 2] ^= 0xFF
            bad.write_bytes(bytes(data))
            upload_files = [bad, pkg["manifest"]]
        t0 = time.time()
        ssh.upload(upload_files, f"{R.TARGETS[cfg['target']]['root']}/staging/{deploy_id}")
        say("upload", f"done in {time.time() - t0:.1f} s")
        if fault == "kill_after_upload":                    # sandbox test: the computer dies before the switch
            say("fault", "simulated crash before the switch (the lock stays; manual recovery)")
            os._exit(9)
        J.step("upload", True, seconds=round(time.time() - t0, 1))
        prep = ssh.call("prepare", {"deploy": deploy_id, "archive_sha256": pkg["archive_sha256"],
                                    "manifest_sha256": pkg["manifest_sha256"], "carry": cfg["carry"],
                                    "drop_ok": cfg["drop_ok"], "budget_mb": cfg["disk_budget_mb"],
                                    "min_free_mb": cfg["min_free_mb"], "fault": fault}, timeout=900)
        plan = prep["plan"]
        say("prepare", f"archive verified, {plan['files']} files unpacked and verified in staging")
        J.step("prepare", True, files=plan["files"], carry=plan["carry"], drop=plan["drop"])
        if fault == "kill_after_prepare":                   # sandbox test: the computer dies with a prepared candidate
            say("fault", "simulated crash after prepare")
            os._exit(9)
        if fault == "hold_after_prepare":                   # sandbox test: keep the lock for a parallel run
            say("fault", "holding the lock for 60 s")
            time.sleep(60)
        verify_all = a.verify_all and cfg["target"] == "production"
        checks = smoke_checks(cfg, pkg["files"], plan.get("diff"), verify_all)
        phase = "switch-unknown"                         # from here a lost connection means: result unknown
        sw = ssh.call("switch", {"deploy": deploy_id, "watchdog_seconds": cfg["watchdog_seconds"], "check": True,
                                 "fault": fault, "smoke_checks": server_smoke(cfg, checks)}, check=False)
        if not sw.get("ok"):
            if sw.get("live_unchanged") is not True:     # no proof that the live folder was not swapped
                raise DeployError(f"the switch reported an error: {sw.get('error')}")
            phase = "pre-switch"                         # the server proves nothing was swapped
            raise DeployError(f"server refused switch: {sw.get('error')}")
        phase = "post-switch"
        say("switch", f"live: {sw['method']} in {sw['switch_ms']} ms; previous site kept in {sw['backup']}")
        J.step("switch", True, method=sw["method"], ms=sw["switch_ms"], backup=sw["backup"])
        if fault == "kill_after_switch":                    # sandbox test: the computer dies right after the switch
            say("fault", "simulated crash after the switch (the server watchdog must roll back)")
            os._exit(9)
        if fault == "interrupt_after_switch":
            raise KeyboardInterrupt
        vt = sw.get("verify") or {"ok": False, "error": "no folder check result from the server"}
        J.step("verify_tree", vt.get("ok", False), files=vt.get("files"), problems=vt.get("problems"))
        if not vt.get("ok"):
            raise DeployError(f"server-side check of the live folder failed: {vt.get('problems') or vt.get('error')}")
        say("verify", f"live folder = expected version ({vt['files']} files, every SHA-256)")
        sm = run_smoke(cfg, sw, checks, pkg["files"], delay=0.7 if verify_all else None)
        J.step("smoke", sm.get("ok", False), checked=sm.get("checked"), failed=sm.get("failed"), rounds=sm.get("rounds"))
        if not sm.get("ok"):
            raise DeployError(f"smoke tests failed: {json.dumps(sm.get('failed') or sm.get('error'), ensure_ascii=False)[:800]}")
        say("smoke", f"{sm['checked']} HTTP checks passed (new version served)")
        ssh.call("confirm", {"deploy": deploy_id, "keep": cfg["keep_backups"],
                             "smoke_summary": {"checked": sm["checked"], "rounds": sm["rounds"]}})
        J.step("confirm", True)
        J.set(result="published", finished=R.now())
        say("done", f"RESULT: PUBLISHED {gs['commit'][:7]} as {deploy_id}")
        return 0
    except BaseException as e:                              # noqa: BLE001 — every failure ends in a defined state
        reason = "interrupted" if isinstance(e, KeyboardInterrupt) else f"{e}"
        say("error", reason[:1500])
        J.step("failure", False, phase=phase, error=reason[:2000])
        if phase == "switch-unknown":
            J.set(result="UNKNOWN", finished=R.now())
            say("done", "RESULT: UNKNOWN — the result of the switch could not be established; production may "
                        "or may not have changed. Nothing else was attempted. " + UNKNOWN_HINT)
        elif phase == "not-begun":
            J.set(result="not published", finished=R.now())
            say("done", "RESULT: FAILED before anything was written on the server — the live site was not changed")
        elif phase == "post-switch":
            ok = auto_rollback(cfg, ssh, deploy_id, J, reason)
            J.set(result="rolled back" if ok else "UNKNOWN", finished=R.now())
            say("done", "RESULT: FAILED, previous version restored and verified" if ok else
                "RESULT: UNKNOWN — the publication failed after the switch and the automatic rollback could not be "
                "confirmed; production may still serve the new version. " + UNKNOWN_HINT)
        else:
            try:
                ssh.call("finish", {"deploy": deploy_id, "reason": reason[:200]}, check=False)
            except Exception as e2:                          # noqa: BLE001
                say("error", f"cleanup failed ({e2}); run -Status (manual recovery: DEPLOYMENT.md §5)")
            J.set(result="not published", finished=R.now())
            say("done", "RESULT: FAILED before the switch — the live site was not changed")
        return 2


UNKNOWN_HINT = ("Run -Status: it tells from the folders whether the switch happened (then -Rollback -To <id>; the "
                "server watchdog may also restore the replaced version, but it refuses whenever the state is not "
                "exactly known) or not, or that it cannot be told. Delete nothing; manual recovery: "
                "_docs/DEPLOYMENT.md §5")


def auto_rollback(cfg: dict, ssh: SSH, deploy_id: str, J: Journal, reason: str) -> bool:
    try:
        say("rollback", "restoring the previous version …")
        rb = ssh.call("rollback", {"deploy": deploy_id, "reason": "automatic: " + reason[:200], "check": True,
                                   "finish": True, "smoke_checks": server_smoke(cfg, rollback_checks(cfg))})
        vt = rb.get("verify") or {"ok": False, "error": "no folder check result from the server"}
        prev = rb.get("restored_files") or {}
        sm = run_smoke(cfg, rb, smoke_checks(cfg, prev, None), prev)

        J.step("rollback", bool(vt.get("ok")) and sm.get("ok") is not False, method=rb.get("method"),
               verify=vt.get("ok"), smoke=sm.get("ok"), smoke_failed=sm.get("failed"))
        say("rollback", f"previous version live again ({rb.get('method')}); folder check "
                        f"{'OK' if vt.get('ok') else 'FAILED'}; HTTP check {'OK' if sm.get('ok') else sm.get('ok')}")
        return bool(vt.get("ok")) and sm.get("ok") is not False
    except Exception as e:                                   # noqa: BLE001
        J.step("rollback", False, error=str(e)[:500])
        say("rollback", f"FAILED: {e}")
        return False


def fake_known_hosts(cfg: dict) -> Path:
    p = WORK / "fake_known_hosts"
    p.parent.mkdir(parents=True, exist_ok=True)
    s = cfg["ssh"]
    # a syntactically valid ed25519 key that is not the server's
    p.write_text(f"[{s['host']}]:{s['port']} ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl\n",
                 encoding="ascii")
    return p


def cmd_status(cfg: dict, a: argparse.Namespace) -> int:
    ssh = SSH(cfg)
    st = ssh.call("status", probe_params(cfg), check=False)
    if "info" not in st:
        raise DeployError(f"status failed: {st.get('error')}")
    i = st["info"]
    cur = i.get("current") or {}
    say("status", f"target {cfg['target']} — {cfg['site_url'] or cfg['docroot']}")
    say("status", f"live: {i.get('live_files')} files, digest {str(i.get('live_digest'))[:16]}; "
                  f"deploy record: {cur.get('deploy') or 'none (site uploaded by hand)'} commit {str(cur.get('commit'))[:7]} "
                  f"{'(matches the live folder)' if i.get('live_matches_current') else '(live folder differs or no record)'}")
    j = i.get("journal") or {}
    say("status", f"last operation: {j.get('deploy')} {j.get('phase')} {j.get('time')}")
    say("status", f"lock: {i.get('lock') or 'free'}")
    for b in i.get("backups") or []:
        c = b.get("content") or {}
        say("status", f"backup {b['id']} [{b.get('kind')}]: commit {str(c.get('commit'))[:7]} {c.get('note') or ''} "
                      f"{b.get('files')} files {(b.get('bytes') or 0) / 1e6:.1f} MB")
    if i.get("staging"):
        clear = not i.get("lock") and (i.get("settle") or {}).get("state") in (None, "settled") \
            and i.get("live_matches_current")
        say("status", f"staging leftovers: {i['staging']} — " +
            ("no operation is pending; they may be removed by hand (DEPLOYMENT.md §6)" if clear else
             "KEEP them: an operation is locked, interrupted or not confirmed (DEPLOYMENT.md §5)"))
    sug = i.get("rollback_suggestion")
    say("status", f"rollback suggestion: {sug['id']} ({sug['why']}) — to use it: -Rollback -To {sug['id']}" if sug
                  else "rollback suggestion: none")
    dsk = i["disk"]
    say("status", f"disk: account {dsk['account_used'] / 2**20:.0f} MB of budget {dsk['budget'] / 2**20:.0f} MB; "
                  f"deploy area {(i.get('deploy_root_bytes') or 0) / 2**20:.0f} MB")
    if cfg["target"] == "production" and i.get("live_index_sha256"):
        sm = R.smoke(cfg["site_url"], [{"url": "/", "file": "index.html"}], {"index.html": i["live_index_sha256"]},
                     delay=0, rounds=1)
        say("status", f"HTTP: {cfg['site_url']}/ {'serves the live folder' if sm['ok'] else 'PROBLEM ' + json.dumps(sm['failed'])[:300]}")
    stl = i.get("settle") or {}
    if stl.get("state") not in (None, "settled"):
        say("status", f"INTERRUPTED OPERATION: {stl.get('state')} — {stl.get('detail') or json.dumps(stl)[:600]}")
        if stl.get("state") == "ambiguous":
            say("status", "the folders do not match the journal exactly: nothing will be changed automatically; "
                          "follow the manual recovery in _docs/DEPLOYMENT.md §5")
    if st.get("problems"):
        say("status", f"problems: {st['problems']}")
    return 0 if st.get("ok") else 1


def cmd_rollback(cfg: dict, a: argparse.Namespace) -> int:
    """Manual rollback to an EXPLICIT backup id. Without -To nothing is changed: the suggested backup is shown."""
    ssh = SSH(cfg)
    st = ssh.call("status", probe_params(cfg), check=False)
    info = st.get("info") or {}
    backups = [b for b in info.get("backups", []) if b["has_site"]]
    say("rollback", "backups: " + (", ".join(f"{b['id']} [{b.get('kind')}] ({str((b.get('content') or {}).get('commit'))[:7]})"
                                             for b in backups) or "none"))
    sug = info.get("rollback_suggestion")
    if not a.to:
        say("rollback", f"suggested: {sug['id']} — {sug['why']}. To restore it run: -Rollback -To {sug['id']}" if sug
                        else "no suitable backup found")
        say("done", "RESULT: NOTHING CHANGED — a rollback needs an explicit backup id (-To)")
        return 1
    show = next((b for b in info.get("backups", []) if b["id"] == a.to), None)
    if not show or not (show["has_site"] or (sug or {}).get("id") == a.to):   # an interrupted switch: the server
        raise DeployError(f"backup {a.to} not found (or it holds no site)")    # settles it, then verifies the copy
    confirm_prompt(f"Replace the live site with backup {show['id']} [{show.get('kind')}] "
                   f"(commit {str((show.get('content') or {}).get('commit'))[:7]})?", a.yes)
    rid = new_id("0000000")
    J = Journal(rid, "rollback", cfg["target"])
    try:
        rb = ssh.call("rollback", {"deploy": rid, "manual": True, "to": a.to, "reason": "manual",
                                   "client": os.environ.get("COMPUTERNAME", "?"), "check": True, "finish": True,
                                   "smoke_checks": server_smoke(cfg, rollback_checks(cfg))}, check=False)
    except DeployError as e:
        rb = {"ok": False, "error": str(e)}
    if not rb.get("ok"):
        J.step("rollback", False, error=rb.get("error"))
        if rb.get("live_unchanged") is not True:
            J.set(result="UNKNOWN", finished=R.now())
            say("error", str(rb.get("error"))[:1500])
            say("done", "RESULT: UNKNOWN — the result of the rollback could not be established; run -Status")
            return 2
        raise DeployError(f"rollback refused, the live site was not changed: {rb.get('error')}")
    restored = rb.get("restored_files") or {}
    vt = rb.get("verify") or {"ok": False, "error": "no folder check result from the server"}
    sm = run_smoke(cfg, rb, smoke_checks(cfg, restored, None), restored)
    if not vt.get("ok"):
        sm = dict(sm, ok=False, failed=dict(sm.get("failed") or {}, folder=vt.get("problems") or vt.get("error")))
    if not (rb.get("finish") or {}).get("ok"):
        say("rollback", f"clean-up after the rollback failed: {(rb.get('finish') or {}).get('error')}; "
                        "run -Status (manual recovery: DEPLOYMENT.md §5)")
    J.step("rollback", sm.get("ok", False), method=rb.get("method"), restored=rb.get("restored"),
           smoke=sm.get("ok"), failed=sm.get("failed"))
    say("rollback", f"restored {rb.get('restored')} ({rb.get('method')}); HTTP checks "
                    f"{'passed' if sm.get('ok') else 'FAILED ' + json.dumps(sm.get('failed'), ensure_ascii=False)[:500]}")
    say("done", "RESULT: ROLLED BACK" if sm.get("ok") else "RESULT: ROLLED BACK, CHECKS FAILED — see -Status")
    return 0 if sm.get("ok") else 1


def cmd_unlock(cfg: dict, a: argparse.Namespace) -> int:
    """Disabled (Lite): no connection, nothing changed on the server."""
    say("unlock", "-Unlock is disabled: an interrupted publication is not cleaned up automatically. Nothing was "
                  "changed. Run -Status to see the lock, the last phase and the interrupted operation; then follow "
                  "the manual recovery in _docs/DEPLOYMENT.md §5. Delete nothing until the site is checked.")
    say("done", "RESULT: NOTHING CHANGED")
    return 1


def main(argv=None) -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except Exception:                                    # noqa: BLE001
            pass
    ap = argparse.ArgumentParser(prog="deploy-production")
    ap.add_argument("command", choices=["deploy", "status", "rollback", "unlock"])
    ap.add_argument("--target", choices=["production", "sandbox"], default="production")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    ap.add_argument("--verify-all", action="store_true", help="after the switch, compare every file over HTTP")
    ap.add_argument("--to", help="rollback: backup id (required; without it the suggested backup is only shown)")
    ap.add_argument("--commit", help="deploy: the commit to publish (production: must be origin/main, the default)")
    ap.add_argument("--skip-checks", action="store_true", help=argparse.SUPPRESS)   # sandbox tests only
    ap.add_argument("--fault", help=argparse.SUPPRESS)                              # sandbox tests only
    ap.add_argument("--budget-mb", type=int, help=argparse.SUPPRESS)                # sandbox tests only
    a = ap.parse_args(argv)
    try:
        override = {}
        if a.budget_mb is not None:
            if a.target != "sandbox":
                raise DeployError("--budget-mb is for sandbox tests only")
            override["disk_budget_mb"] = a.budget_mb
        cfg = load_config(a.target, override)
        if a.commit and not re.fullmatch(r"[0-9a-fA-F]{7,40}", a.commit):
            raise DeployError(f"invalid commit {a.commit!r}")
        if a.to and not R.ID_RX.match(a.to):
            raise DeployError(f"invalid backup id {a.to!r}")
        return {"deploy": cmd_deploy, "status": cmd_status, "rollback": cmd_rollback, "unlock": cmd_unlock}[a.command](cfg, a)
    except DeployError as e:
        say("error", str(e))
        say("done", "RESULT: FAILED")
        return 1
    except KeyboardInterrupt:
        say("error", "interrupted")
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
