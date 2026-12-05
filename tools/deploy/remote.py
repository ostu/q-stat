"""Q-Stat deploy — server-side helper.

It is never installed on the hosting: the deploy script sends this file on every call as
`python3 -I - <command> <base64 params>` over SSH (stdin = this file). Python 3.9+, standard library only.
The same file is imported locally (Windows) by tools/deploy/local.py for the shared pieces (path rules,
extras classification, HTTP smoke checks); POSIX-only modules are imported lazily.

Safety model (see _docs/DEPLOYMENT.md):
  * every path is derived from the constants below and the target name ("production" or "sandbox");
    the client never sends a free-form path — only names, ids and hashes, all validated;
  * writes and deletions happen only strictly inside the target's deploy root, plus the two renames that
    exchange the document root itself; every path is checked for normalisation, symlinks in any component
    and the protected directories (other sites, the owner's backups);
  * deletions: only `shutil.rmtree` (symlink-safe) of directories with our own id pattern inside
    staging/ and backups/, never globbing;
  * the document root is replaced by one atomic renameat2(RENAME_EXCHANGE) of two directories on the same
    filesystem; the previous site is kept whole as backups/<id>/site.
"""
from __future__ import annotations

import base64
import errno
import hashlib
import json
import os
import posixpath
import re
import shutil
import signal
import stat
import sys
import tarfile
import time
import urllib.error
import urllib.request
from urllib.parse import quote

FORMAT = 1
HOME = "/var/www/u946446/data"
TARGETS = {
    # the real site: document root of q-stat.ru (ISPmanager), deploy root outside www/ (never served over HTTP)
    "production": {"base": HOME, "root": HOME + "/q-stat-deploy", "docroot": HOME + "/www/q-stat.ru",
                   "www": HOME + "/www"},
    # isolated test copy: everything below one directory outside www/; decoy neighbours live in its own www/
    "sandbox": {"base": HOME + "/q-stat-deploy-sandbox", "root": HOME + "/q-stat-deploy-sandbox/q-stat-deploy",
                "docroot": HOME + "/q-stat-deploy-sandbox/www/q-stat.ru", "www": HOME + "/q-stat-deploy-sandbox/www"},
}
# Never written, moved or deleted — in the real www/ and (as decoys) in the sandbox www/.
PROTECTED_NAMES = ("drom.dtree.ru", "dtree.ru", "ostu.games", "pano.dtree.ru", "ss.dtree.ru", "sw.dtree.ru",
                   "q-stat-backup-20261201", "q-stat-wordpress-backup-20261129")
ID_RX = re.compile(r"^\d{8}T\d{6}Z-[0-9a-f]{7,12}(-[0-9a-f]{6})?$")   # time-commit[-random]
SHA_RX = re.compile(r"^[0-9a-f]{64}$")
SUBDIRS = ("staging", "backups", "logs", "state")
RENAME_EXCHANGE = 2
# Extras (files on the live site that the new build does not contain) that must stop a deployment:
# hidden files/folders and anything executable or server-configuring. Everything else is left out of the
# new site and stays in the backup. Carry-over patterns from the config are copied into the new site.
SUSPICIOUS_SUFFIXES = (".php", ".phtml", ".php7", ".phar", ".ini", ".cgi", ".pl", ".py", ".sh", ".htpasswd")


class Refused(Exception):
    """A safety rule refused the operation (nothing was changed by the refused step)."""


# ----------------------------------------------------------------------------------------------- helpers

def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def check_id(value: str) -> str:
    if not isinstance(value, str) or not ID_RX.match(value):
        raise Refused(f"invalid deployment id: {value!r}")
    return value


def target_of(name: str) -> dict:
    if name not in TARGETS:
        raise Refused(f"unknown target {name!r} (allowed: {', '.join(TARGETS)})")
    return TARGETS[name]


def valid_rel(rel: str) -> bool:
    """A file path of the site: relative, POSIX, normalised, no '..', no empty or control parts."""
    if not isinstance(rel, str) or not rel or rel.startswith("/") or "\\" in rel or "\x00" in rel:
        return False
    parts = rel.split("/")
    return all(p and p not in (".", "..") and not any(ord(c) < 32 for c in p) for p in parts)


def guard(path: str, t: dict, allow_docroot: bool = False, allow_root: bool = False) -> str:
    """Return `path` if it may be written/removed for target `t`, else raise Refused.

    Allowed: strictly inside t['root'] (or t['root'] itself with allow_root), or exactly t['docroot'] with
    allow_docroot. The path must be absolute and normalised, must not lie in a protected directory, and no
    existing component may be a symbolic link."""
    if not isinstance(path, str) or not path.startswith("/") or "\x00" in path:
        raise Refused(f"not an absolute path: {path!r}")
    if posixpath.normpath(path) != path or "//" in path:
        raise Refused(f"path is not normalised: {path!r}")
    root, doc = t["root"], t["docroot"]
    ok = path.startswith(root + "/") or (allow_root and path == root) or (allow_docroot and path == doc)
    if not ok:
        raise Refused(f"path outside the deploy area: {path}")
    for www in (TARGETS["production"]["www"], t["www"]):
        for name in PROTECTED_NAMES:
            p = www + "/" + name
            if path == p or path.startswith(p + "/"):
                raise Refused(f"protected directory: {path}")
    if path in (HOME, t["www"], t["base"]) or path == "/":
        raise Refused(f"refusing a top-level directory: {path}")
    cur = ""
    for part in path.strip("/").split("/"):
        cur += "/" + part
        if os.name != "posix":                      # imported locally on Windows: pure rules only
            break
        try:
            st = os.lstat(cur)
        except FileNotFoundError:
            break
        if stat.S_ISLNK(st.st_mode):
            raise Refused(f"symbolic link in path: {cur}")
    parent = posixpath.dirname(path)
    if os.name == "posix" and os.path.exists(parent) and os.path.realpath(parent) != parent:
        raise Refused(f"parent resolves elsewhere: {parent}")
    return path


def safe_rmtree(path: str, t: dict) -> None:
    """Remove one of our own directories: staging/<id>, backups/<id> or a site.tmp inside them."""
    guard(path, t)
    rel = path[len(t["root"]) + 1:].split("/")
    ok = (len(rel) == 2 and rel[0] in ("staging", "backups") and ID_RX.match(rel[1])) or \
         (len(rel) == 3 and rel[0] == "staging" and ID_RX.match(rel[1]) and rel[2] in ("site", "site.tmp"))
    if not ok:
        raise Refused(f"not a removable deploy directory: {path}")
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
        raise Refused(f"not a real directory: {path}")
    if not getattr(shutil.rmtree, "avoids_symlink_attacks", False):
        raise Refused("this Python has no symlink-safe rmtree")
    shutil.rmtree(path)


def mkdir_safe(path: str, t: dict, mode: int = 0o700, allow_root: bool = False) -> None:
    guard(path, t, allow_root=allow_root)
    try:
        os.mkdir(path, mode)
    except FileExistsError:
        st = os.lstat(path)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise Refused(f"exists and is not a directory: {path}")


def write_json(path: str, data, t: dict) -> None:
    guard(path, t)
    tmp = path + ".tmp"
    guard(tmp, t)
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def read_json(path: str, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def log(t: dict, deploy: str, event: str, **data) -> None:
    """One JSON line per event in logs/<deploy>.log (never secrets: only names, ids, hashes, counts)."""
    if not os.path.isdir(t["root"] + "/logs"):
        return
    path = guard(t["root"] + "/logs/" + (deploy if ID_RX.match(deploy or "") else "misc") + ".log", t)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(time=now(), event=event, **data), ensure_ascii=False, sort_keys=True) + "\n")


def tree_manifest(top: str) -> dict:
    """{'files': {rel: sha256}, 'dirs': [...], 'bytes': n, 'links': [...], 'special': [...]} — never follows links."""
    files, dirs, links, special, total = {}, [], [], [], 0
    for cur, dnames, fnames in os.walk(top, followlinks=False):
        relcur = os.path.relpath(cur, top)
        relcur = "" if relcur == "." else relcur.replace(os.sep, "/")
        for d in list(dnames):
            full = os.path.join(cur, d)
            rel = (relcur + "/" + d).lstrip("/")
            if os.path.islink(full):
                links.append(rel)
                dnames.remove(d)
            else:
                dirs.append(rel)
        for n in fnames:
            full = os.path.join(cur, n)
            rel = (relcur + "/" + n).lstrip("/")
            st = os.lstat(full)
            if stat.S_ISLNK(st.st_mode):
                links.append(rel)
            elif not stat.S_ISREG(st.st_mode):
                special.append(rel)
            else:
                files[rel] = sha256_file(full)
                total += st.st_size
    return {"files": files, "dirs": sorted(dirs), "bytes": total, "links": sorted(links), "special": sorted(special)}


def manifest_digest(files: dict) -> str:
    """Digest of a {path: sha256} map — identifies a site version independently of where it lies."""
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(f"{files[rel]}  {rel}\n".encode("utf-8"))
    return h.hexdigest()


def quick_fingerprint(top: str) -> str:
    """Cheap change detector (names, sizes, mtimes) used between `prepare` and `switch`."""
    rows = []
    for cur, dnames, fnames in os.walk(top, followlinks=False):
        for n in sorted(dnames + fnames):
            st = os.lstat(os.path.join(cur, n))
            rows.append(f"{os.path.relpath(os.path.join(cur, n), top)}|{st.st_mode}|{st.st_size}|{st.st_mtime_ns}")
    return hashlib.sha256("\n".join(sorted(rows)).encode("utf-8", "surrogateescape")).hexdigest()


def disk_usage(path: str) -> int:
    """Bytes actually allocated below `path` (st_blocks), without following links."""
    total = 0
    for cur, dnames, fnames in os.walk(path, followlinks=False):
        for n in dnames + fnames:
            try:
                total += os.lstat(os.path.join(cur, n)).st_blocks * 512
            except (FileNotFoundError, PermissionError):
                pass
    return total


def classify_extras(live: dict, new_files: dict, carry: list, drop_ok: list) -> dict:
    """Files of the live site that the new build does not contain.

    carry   — glob-like patterns ('dir/' = a whole folder, '*' wildcard in the file name) copied into the new site
    drop_ok — exact paths known to be safe to leave out (e.g. an upload archive left in the document root)
    Returns {'carry': [...], 'drop': [...], 'blockers': [...]} — blockers stop the deployment."""
    import fnmatch
    out = {"carry": [], "drop": [], "blockers": []}
    for rel in sorted(set(live) - set(new_files)):
        if any((p.endswith("/") and rel.startswith(p)) or fnmatch.fnmatchcase(rel, p) for p in carry):
            out["carry"].append(rel)
        elif rel in drop_ok:
            out["drop"].append(rel)
        elif any(part.startswith(".") for part in rel.split("/")) or rel.lower().endswith(SUSPICIOUS_SUFFIXES):
            out["blockers"].append(rel)
        else:
            out["drop"].append(rel)
    return out


def diff_summary(old: dict, new: dict) -> dict:
    a, b = set(old), set(new)
    return {"added": sorted(b - a), "removed": sorted(a - b),
            "changed": sorted(r for r in a & b if old[r] != new[r]), "unchanged": len([r for r in a & b if old[r] == new[r]])}


# ------------------------------------------------------------------------------------------ HTTP smoke

def url_of(base: str, rel_url: str) -> str:
    return base.rstrip("/") + quote(rel_url, safe="/-_.~")


def smoke(base: str, checks: list, files: dict, delay: float = 0.3, rounds: int = 4, wait: float = 10.0,
          timeout: float = 25.0, opener=None) -> dict:
    """HTTP checks of a site against the manifest of the version that must be served.

    Each check: {"url": "/reports/dtp/", "file": "reports/dtp/index.html"} — 200 and body SHA-256 equal to the
    manifest; {"url": "/x/", "status": [404]} — one of the statuses; optional "type": substring of Content-Type,
    optional "contains": text that must appear in the body. Failed checks are retried (caches, slow disks)."""
    opener = opener or urllib.request.build_opener()
    opener.addheaders = [("User-Agent", "q-stat-deploy-smoke/1.0"), ("Cache-Control", "no-cache")]
    pending = list(checks)
    results = {}
    for rnd in range(1, rounds + 1):
        failed = []
        for c in pending:
            res = {"url": c["url"], "round": rnd}
            try:
                with opener.open(url_of(base, c["url"]), timeout=timeout) as r:
                    status, body, ctype = r.status, r.read(), r.headers.get("Content-Type", "")
            except urllib.error.HTTPError as e:
                status, body, ctype = e.code, e.read(), e.headers.get("Content-Type", "") if e.headers else ""
            except Exception as e:                       # network error
                status, body, ctype = None, b"", ""
                res["error"] = f"{e.__class__.__name__}: {e}"
            res["status"] = status
            problems = []
            if "file" in c:
                want = files.get(c["file"])
                if status != 200:
                    problems.append(f"HTTP {status}")
                elif want is None:
                    problems.append(f"{c['file']} is not in the expected version")
                elif hashlib.sha256(body).hexdigest() != want:
                    problems.append("content differs from the expected version")
            else:
                if status not in c.get("status", [200]):
                    problems.append(f"HTTP {status}, expected {c.get('status', [200])}")
            if c.get("type") and c["type"] not in ctype:
                problems.append(f"Content-Type {ctype!r}, expected {c['type']!r}")
            if c.get("contains") and c["contains"].encode("utf-8") not in body:
                problems.append(f"text {c['contains']!r} not found")
            res["problems"] = problems
            results[c["url"]] = res
            if problems:
                failed.append(c)
            time.sleep(delay)
        pending = failed
        if not pending:
            break
        if rnd < rounds:
            time.sleep(wait)
    bad = {u: r for u, r in results.items() if r["problems"]}
    return {"ok": not bad, "checked": len(results), "failed": bad,
            "rounds": max((r["round"] for r in results.values()), default=0)}


# ----------------------------------------------------------------------------------------- lock & state

def lease(t: dict):
    return read_json(t["root"] + "/state/lock.json")


def take_lease(t: dict, deploy: str, info: dict) -> None:
    path = guard(t["root"] + "/state/lock.json", t)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    except FileExistsError:
        cur = read_json(path, {})
        raise Refused(f"another deployment is active: {cur.get('deploy')} (started {cur.get('started')}, "
                      f"{cur.get('client', '?')}); see -Status")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(dict(info, deploy=deploy, started=now(), pid=os.getpid()), f, ensure_ascii=False, indent=1)


def own_lease(t: dict, deploy: str) -> None:
    cur = lease(t)
    if not cur or cur.get("deploy") != deploy:
        raise Refused(f"deployment {deploy} does not hold the lock (lock: {cur and cur.get('deploy')})")


def drop_lease(t: dict, deploy: str) -> None:
    cur = lease(t)
    if cur and cur.get("deploy") == deploy:
        os.unlink(guard(t["root"] + "/state/lock.json", t))


_MUTEX = {"fd": None, "depth": 0}


class Mutex:
    """One exclusive lock (flock on state/mutex) held for the WHOLE of every state-changing command — begin,
    prepare, switch, confirm, rollback, finish/unlock — and by the watchdog when it acts. So reading the state,
    deciding and changing files is never interleaved with another operation. Re-entrant within a process."""

    def __init__(self, t: dict):
        self.path = guard(t["root"] + "/state/mutex", t)

    def __enter__(self):
        if _MUTEX["depth"] == 0:
            import fcntl
            fd = os.open(self.path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
            fcntl.flock(fd, fcntl.LOCK_EX)
            _MUTEX["fd"] = fd
        _MUTEX["depth"] += 1
        return self

    def __exit__(self, *exc):
        _MUTEX["depth"] -= 1
        if _MUTEX["depth"] == 0:
            import fcntl
            fcntl.flock(_MUTEX["fd"], fcntl.LOCK_UN)
            os.close(_MUTEX["fd"])
            _MUTEX["fd"] = None


def forget_inherited_mutex() -> None:
    """In a forked child: drop the parent's mutex descriptor without unlocking it (the parent still holds it)."""
    if _MUTEX["fd"] is not None:
        os.close(_MUTEX["fd"])
    _MUTEX["fd"], _MUTEX["depth"] = None, 0


def set_phase(t: dict, deploy: str, phase: str, **extra) -> dict:
    path = t["root"] + "/state/journal.json"
    j = read_json(path, {}) or {}
    hist = j.get("history", [])[-30:]
    hist.append({"deploy": deploy, "phase": phase, "time": now()})
    j = dict(j, deploy=deploy, phase=phase, time=now(), history=hist, **extra)
    write_json(path, j, t)
    return j


_NO_EXCHANGE = {"on": False}            # sandbox test fault: behave as if the kernel had no RENAME_EXCHANGE


def exchange(a: str, b: str) -> None:
    """Atomically swap two directories with renameat2(RENAME_EXCHANGE): one system call, either both names
    are swapped or nothing changed. There is deliberately NO fallback (a sequence of renames could leave the
    site missing halfway): without the system call the operation is refused."""
    import ctypes
    libc = ctypes.CDLL(None, use_errno=True)
    fn = getattr(libc, "renameat2", None)
    if fn is None or _NO_EXCHANGE["on"]:
        raise Refused("atomic directory exchange (renameat2 RENAME_EXCHANGE) is not available on this server")
    AT_FDCWD = -100
    rc = fn(AT_FDCWD, a.encode(), AT_FDCWD, b.encode(), RENAME_EXCHANGE)
    if rc != 0:
        err = ctypes.get_errno()
        if err in (errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP):
            raise Refused(f"atomic directory exchange is not supported here: {os.strerror(err)}")
        raise OSError(err, os.strerror(err), a)


_LIVE_TOUCHED = {"on": False}            # set just before the one system call that swaps the live folder


def swap_live(a: str, doc: str) -> None:
    """The ONLY way the live folder is changed. If exchange() raises, renameat2 never ran or returned an error,
    so nothing was swapped; the flag then lets a failure report say for certain that the live site is unchanged.
    A process that dies after this point reports nothing at all, and the client says RESULT: UNKNOWN."""
    _LIVE_TOUCHED["on"] = True
    try:
        exchange(a, doc)
    except Exception:
        _LIVE_TOUCHED["on"] = False
        raise


def check_exchange_supported(t: dict, deploy: str) -> None:
    """Swap two empty test folders in staging/<id>/ — proves the exchange works on this filesystem before the
    live folder is touched."""
    base = guard(t["root"] + "/staging/" + check_id(deploy), t)
    a, b = base + "/xchg-a", base + "/xchg-b"
    for d in (a, b):
        if os.path.lexists(d):
            os.rmdir(d)
        os.mkdir(d, 0o700)
    open(a + "/A", "w").close()
    try:
        exchange(a, b)
        if not os.path.exists(b + "/A") or os.path.exists(a + "/A"):
            raise Refused("atomic directory exchange did not swap the test folders")
    finally:
        for d in (a, b):
            if os.path.exists(d + "/A"):
                os.unlink(d + "/A")
            os.rmdir(d)


_SAVED_SIGNALS: dict = {}


def critical_signals(ignore: bool) -> None:
    """Ignore hang-up/interrupt/terminate during the switch (a lost SSH connection must not stop it halfway)."""
    for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
        if ignore:
            _SAVED_SIGNALS[s] = signal.signal(s, signal.SIG_IGN)
        elif s in _SAVED_SIGNALS:
            signal.signal(s, _SAVED_SIGNALS.pop(s))


# --------------------------------------------------------------------------------------------- commands

def cmd_probe(t: dict, p: dict) -> dict:
    """Read-only: paths, identity, disk, lock, state, backups; optionally the live manifest."""
    if p.get("expect_docroot") != t["docroot"]:
        raise Refused(f"target path mismatch: the client expects {p.get('expect_docroot')!r}, "
                      f"the server rule is {t['docroot']!r}")
    problems, info = [], {"user": os.environ.get("USER") or str(os.getuid()), "python": sys.version.split()[0]}
    doc = t["docroot"]
    if not os.path.lexists(doc):
        problems.append(f"document root does not exist: {doc}")
    elif os.path.islink(doc) or not os.path.isdir(doc):
        problems.append(f"document root is not a real directory: {doc}")
    elif os.path.realpath(doc) != doc:
        problems.append(f"document root resolves elsewhere: {os.path.realpath(doc)}")
    root = t["root"]
    if os.path.lexists(root) and (os.path.islink(root) or not os.path.isdir(root)):
        problems.append(f"deploy root is not a real directory: {root}")
    if root.startswith(t["www"] + "/"):
        problems.append("deploy root lies inside www/")             # would be reachable over HTTP
    if os.path.isdir(doc) and os.path.isdir(t["base"]) and os.lstat(doc).st_dev != os.lstat(t["base"]).st_dev:
        problems.append("deploy root and document root are on different filesystems (no atomic switch)")
    st = os.statvfs(HOME)
    used = disk_usage(HOME)
    budget = int(p.get("budget_mb", 0)) * 1024 * 1024
    need = int(p.get("need_bytes", 0))
    info["disk"] = {"account_used": used, "fs_free": st.f_bavail * st.f_frsize, "budget": budget, "need": need}
    if budget and used + need > budget:
        problems.append(f"disk budget: account uses {used >> 20} MB + needs {need >> 20} MB > budget {budget >> 20} MB")
    if st.f_bavail * st.f_frsize < need + int(p.get("min_free_mb", 512)) * 1024 * 1024:
        problems.append("not enough free space on the filesystem")
    info["lock"] = lease(t) if os.path.isdir(root) else None
    info["journal"] = read_json(root + "/state/journal.json") if os.path.isdir(root) else None
    info["current"] = read_json(root + "/state/current.json") if os.path.isdir(root) else None
    info["backups"] = list_backups(t)
    info["staging"] = sorted(os.listdir(root + "/staging")) if os.path.isdir(root + "/staging") else []
    info["root_exists"] = os.path.isdir(root)
    if p.get("manifest") and os.path.isdir(doc) and not os.path.islink(doc):
        m = tree_manifest(doc)
        info["live"] = {"files": m["files"], "links": m["links"], "special": m["special"], "bytes": m["bytes"],
                        "digest": manifest_digest(m["files"])}
    if p.get("selftest"):                                         # DryRun: the guard self-test in the same session
        info["selftest"] = cmd_selftest_guard(t, p)
    return {"ok": not problems, "problems": problems, "info": info}


def cmd_begin(t: dict, p: dict) -> dict:
    deploy = check_id(p["deploy"])
    if p.get("expect_docroot") != t["docroot"]:
        raise Refused("target path mismatch")
    mkdir_safe(t["root"], t, allow_root=True)
    for sub in SUBDIRS:
        mkdir_safe(t["root"] + "/" + sub, t)
    with Mutex(t):
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        if j.get("phase") in UNSETTLED:
            raise Refused(f"deployment {j.get('deploy')} was interrupted (phase {j['phase']}); "
                          "run -Status, then -Rollback or -Unlock as it says")
        take_lease(t, deploy, {"client": p.get("client", "?"), "commit": p.get("commit")})
        if os.path.lexists(t["root"] + "/staging/" + deploy):
            drop_lease(t, deploy)
            raise Refused(f"staging/{deploy} already exists")
        mkdir_safe(t["root"] + "/staging/" + deploy, t)
        set_phase(t, deploy, "begun", commit=p.get("commit"))
    log(t, deploy, "begin", commit=p.get("commit"), client=p.get("client"))
    return {"ok": True, "staging": t["root"] + "/staging/" + deploy}


def cmd_prepare(t: dict, p: dict) -> dict:
    """Verify the uploaded archive, unpack it into staging/<id>/site, verify every file, plan the switch."""
    deploy = check_id(p["deploy"])
    own_lease(t, deploy)
    st_dir = t["root"] + "/staging/" + deploy
    arch, mf_path = st_dir + "/site.tar.gz", st_dir + "/manifest.json"
    for f in (arch, mf_path):
        if not os.path.isfile(f) or os.path.islink(f):
            raise Refused(f"uploaded file missing: {os.path.basename(f)}")
    if not SHA_RX.match(p.get("archive_sha256", "")) or sha256_file(arch) != p["archive_sha256"]:
        log(t, deploy, "prepare_failed", reason="archive sha256 mismatch")
        raise Refused("archive SHA-256 does not match (damaged upload)")
    if sha256_file(mf_path) != p.get("manifest_sha256"):
        raise Refused("manifest SHA-256 does not match (damaged upload)")
    mf = read_json(mf_path)
    files = mf["files"]
    dirs = set(mf.get("dirs", []))
    bad = [r for r in list(files) + list(dirs) if not valid_rel(r)]
    if bad or mf.get("format") != FORMAT:
        raise Refused(f"invalid manifest ({len(bad)} bad paths)")
    need = int(mf.get("bytes") or 0) or os.path.getsize(arch) * 3
    used = disk_usage(HOME)
    budget = int(p.get("budget_mb", 0)) * 1024 * 1024
    if budget and used + need > budget:
        log(t, deploy, "prepare_failed", reason="disk budget")
        raise Refused(f"disk budget: account uses {used >> 20} MB + needs {need >> 20} MB > budget {budget >> 20} MB")
    vfs = os.statvfs(HOME)
    if vfs.f_bavail * vfs.f_frsize < need + int(p.get("min_free_mb", 512)) * 1024 * 1024:
        raise Refused("not enough free space on the filesystem")

    tmp = guard(st_dir + "/site.tmp", t)
    if os.path.lexists(tmp):
        safe_rmtree(tmp, t)
    os.mkdir(tmp, 0o755)
    fault = p.get("fault") if p.get("_target") == "sandbox" else None
    seen = set()
    try:
        with tarfile.open(arch, "r:gz") as tf:
            n = 0
            for m in tf:
                name = m.name[2:] if m.name.startswith("./") else m.name
                name = name.rstrip("/") if m.isdir() else name
                if not valid_rel(name) or name in seen:
                    raise Refused(f"unsafe or duplicate archive member: {name!r}")
                seen.add(name)
                dest = tmp + "/" + name
                guard(dest, t)
                if m.isdir():
                    if name not in dirs:
                        raise Refused(f"folder not in the manifest: {name}")
                    os.makedirs(dest, 0o755, exist_ok=True)
                    continue
                if not m.isreg():
                    raise Refused(f"archive member is not a regular file: {name}")
                if name not in files:
                    raise Refused(f"file not in the manifest: {name}")
                os.makedirs(os.path.dirname(dest), 0o755, exist_ok=True)
                src = tf.extractfile(m)
                h = hashlib.sha256()
                fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
                with os.fdopen(fd, "wb") as out:
                    for chunk in iter(lambda: src.read(1 << 20), b""):
                        h.update(chunk)
                        out.write(chunk)
                if h.hexdigest() != files[name]:
                    raise Refused(f"unpacked file differs from the manifest: {name}")
                os.utime(dest, (m.mtime, m.mtime))
                n += 1
                if fault == "extract_fail" and n == 25:
                    raise OSError(errno.ENOSPC, "No space left on device (injected test fault)")
    except (Refused, OSError, tarfile.TarError, EOFError, ValueError) as e:
        safe_rmtree(tmp, t)
        log(t, deploy, "prepare_failed", reason=f"{e.__class__.__name__}: {e}")
        raise Refused(f"unpacking failed: {e.__class__.__name__}: {e}")
    missing = sorted(set(files) - seen)
    if missing:
        safe_rmtree(tmp, t)
        raise Refused(f"{len(missing)} file(s) of the manifest missing in the archive, e.g. {missing[0]}")
    # the unpacked tree must be exactly the manifest (no links, no extra files, modes for the web server)
    got = tree_manifest(tmp)
    if got["files"] != files or got["links"] or got["special"]:
        safe_rmtree(tmp, t)
        raise Refused("unpacked tree differs from the manifest")
    for cur, dnames, fnames in os.walk(tmp):
        os.chmod(cur, 0o755)
        for n in fnames:
            os.chmod(os.path.join(cur, n), 0o644)

    # what is live now, and what of it is not in the new build
    doc = t["docroot"]
    live = tree_manifest(doc)
    if live["links"] or live["special"]:
        safe_rmtree(tmp, t)
        raise Refused(f"the live site contains links or special files: {(live['links'] + live['special'])[:5]}")
    ex = classify_extras(live["files"], files, p.get("carry", []), p.get("drop_ok", []))
    if ex["blockers"]:
        safe_rmtree(tmp, t)
        log(t, deploy, "prepare_failed", reason="unknown server files", blockers=ex["blockers"][:20])
        raise Refused(f"the live site has files that are not in the build and look like server configuration "
                      f"or hidden files: {ex['blockers'][:10]} — add them to 'carry' or 'drop_ok' in "
                      "tools/deploy/config.json after checking them")
    expected = dict(files)
    for rel in ex["carry"]:
        src, dest = doc + "/" + rel, tmp + "/" + rel
        guard(dest, t)
        os.makedirs(os.path.dirname(dest), 0o755, exist_ok=True)
        shutil.copy2(src, dest, follow_symlinks=False)
        os.chmod(dest, 0o644)
        expected[rel] = sha256_file(dest)
        if expected[rel] != live["files"][rel]:
            raise Refused(f"carry-over copy differs: {rel}")
    # PLAN.json is written before staging/<id>/site appears: whoever finds that folder can check that it is the
    # candidate (expected_digest) — the only thing ever removed from staging (see safe_staging_removal()).
    plan = {"deploy": deploy, "commit": mf.get("commit"), "expected": expected,
            "expected_digest": manifest_digest(expected), "new_digest": manifest_digest(files),
            "live_digest": manifest_digest(live["files"]), "live_files": live["files"], "live_bytes": live["bytes"],
            "live_fingerprint": quick_fingerprint(doc),
            "diff": diff_summary(live["files"], expected), "carry": ex["carry"], "drop": ex["drop"],
            "archive_sha256": p["archive_sha256"], "files": len(expected), "bytes": got["bytes"]}
    write_json(st_dir + "/PLAN.json", plan, t)
    os.rename(tmp, st_dir + "/site")
    set_phase(t, deploy, "prepared", commit=mf.get("commit"))
    d = plan["diff"]
    log(t, deploy, "prepared", files=len(expected), added=len(d["added"]), changed=len(d["changed"]),
        removed=len(d["removed"]), carry=ex["carry"], drop=ex["drop"])
    return {"ok": True, "plan": {k: v for k, v in plan.items() if k not in ("expected", "live_files")}}


def cmd_switch(t: dict, p: dict) -> dict:
    deploy = check_id(p["deploy"])
    own_lease(t, deploy)
    st_dir = t["root"] + "/staging/" + deploy
    plan = read_json(st_dir + "/PLAN.json")
    new_site = guard(st_dir + "/site", t)
    doc = guard(t["docroot"], t, allow_docroot=True)
    if not plan or not os.path.isdir(new_site):
        raise Refused("nothing prepared for this deployment")
    if quick_fingerprint(doc) != plan["live_fingerprint"]:
        raise Refused("the live site changed after `prepare` (someone uploaded files?) — start again")
    if tree_digest(new_site) != plan["expected_digest"]:
        raise Refused("the prepared folder no longer matches the plan — start again")
    check_exchange_supported(t, deploy)                   # before anything live changes (no non-atomic fallback)
    bdir = t["root"] + "/backups/" + deploy
    mkdir_safe(bdir, t)
    cur = read_json(t["root"] + "/state/current.json")
    # Everything needed to recover is on disk BEFORE the live folder changes: the manifest of the version that
    # is live now (verified at prepare, unchanged since — fingerprint above) and both digests in the journal.
    write_json(bdir + "/MANIFEST.json", plan["live_files"], t)
    write_json(bdir + "/BACKUP.json", {
        "kind": "previous", "replaced_by": deploy, "created": now(), "state": "pending",
        "content": {"deploy": cur.get("deploy") if cur else None, "commit": cur.get("commit") if cur else None,
                    "digest": plan["live_digest"],
                    "note": None if cur else "site uploaded before automated deployment"},
        "files": len(plan["live_files"]), "bytes": plan.get("live_bytes")}, t)
    seconds = int(p.get("watchdog_seconds", 0))
    fault = p.get("fault") if p.get("_target") == "sandbox" else None
    critical_signals(True)
    try:
        set_phase(t, deploy, "switching", backup=bdir, old_digest=plan["live_digest"],
                  new_digest=plan["expected_digest"], watchdog_deadline=int(time.time()) + seconds if seconds else None)
        if seconds > 0:                                   # armed before the first change of the live folder
            spawn_watchdog(t, deploy, seconds)
        if fault == "crash_before_exchange":
            os._exit(9)
        os.chmod(new_site, 0o755)
        t0 = time.time()
        try:
            swap_live(new_site, doc)                      # new site is live now; the old one is at staging/<id>/site
        except Exception as e:                            # noqa: BLE001 — renameat2 failed: nothing was swapped
            set_phase(t, deploy, "switch_failed", error=str(e))
            remove_pending_backup(t, bdir)
            log(t, deploy, "switch_failed", error=str(e))
            raise Refused(f"switch failed, the live site was not changed: {e}")
        ms = round((time.time() - t0) * 1000, 3)
        if fault == "crash_after_exchange":
            os._exit(9)
        if fault == "error_after_exchange":               # sandbox test: an error report after the live folder changed
            raise OSError("simulated failure after the exchange")
        os.rename(new_site, guard(bdir + "/site", t))
        mark_backup_complete(t, bdir)
        set_phase(t, deploy, "switched", backup=bdir, old_digest=plan["live_digest"],
                  new_digest=plan["expected_digest"], watchdog_deadline=int(time.time()) + seconds if seconds else None)
    finally:
        critical_signals(False)
    how = "exchange"
    log(t, deploy, "switched", method=how, ms=ms, backup=bdir, previous=cur.get("commit") if cur else None)
    res = {"ok": True, "method": how, "switch_ms": ms, "backup": bdir}
    if p.get("check"):
        res.update(checks_after(t, p, deploy, "plan"))
    return res


def checks_after(t: dict, p: dict, deploy: str, against: str) -> dict:
    """Checks right after a switch or a rollback, in the same SSH session (fewer logins). Never raises: the
    switch has already happened, so a failing check must reach the client as a result, not as an error."""
    out = {}
    try:
        out["verify"] = cmd_verify_tree(t, dict(p, deploy=deploy, against=against))
    except Exception as e:                                   # noqa: BLE001
        out["verify"] = {"ok": False, "error": f"{e.__class__.__name__}: {e}"}
    if p.get("smoke_checks") is not None and p.get("_target") == "sandbox":
        try:
            out["smoke"] = cmd_http_smoke(t, dict(p, deploy=deploy, checks=p["smoke_checks"], against=against))
        except Exception as e:                               # noqa: BLE001
            out["smoke"] = {"ok": False, "error": f"{e.__class__.__name__}: {e}"}
    return out


def expected_files(t: dict, deploy: str, against) -> dict:
    """'plan' — the version being deployed (staging PLAN); 'current' — what the deploy record says is live."""
    if against == "current":
        return read_json(t["root"] + "/state/current-manifest.json")
    return (read_json(t["root"] + "/staging/" + deploy + "/PLAN.json") or {}).get("expected")


def cmd_verify_tree(t: dict, p: dict) -> dict:
    """Server-side check that the document root is exactly the expected version (every file's SHA-256)."""
    deploy = check_id(p["deploy"])
    expected = expected_files(t, deploy, p.get("against"))
    if expected is None:
        raise Refused("no expected manifest")
    if p.get("fault") == "verify_fail" and p.get("_target") == "sandbox" and p.get("against") != "current":
        expected = dict(expected, **{"index.html": "0" * 64})
    live = tree_manifest(t["docroot"])
    d = diff_summary(expected, live["files"])
    bad = d["added"] + d["removed"] + d["changed"] + live["links"] + live["special"]
    return {"ok": not bad, "files": len(live["files"]), "digest": manifest_digest(live["files"]),
            "problems": bad[:30]}


def cmd_http_smoke(t: dict, p: dict) -> dict:
    """Sandbox only: serve the sandbox document root on 127.0.0.1 and run the same smoke checks through it."""
    if p.get("_target") != "sandbox":
        raise Refused("http_smoke on the server is for the sandbox only")
    import http.server
    import threading
    deploy = check_id(p["deploy"])
    files = expected_files(t, deploy, p.get("against"))
    if files is None:
        raise Refused("no expected manifest")
    if p.get("fault") == "smoke_fail" and p.get("against") != "current":
        files = dict(files, **{"assets/site/site.css": "0" * 64})
    checks = [c for c in p["checks"] if "file" not in c or c["file"] in files]
    doc = t["docroot"]

    class H(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=doc, **k)

        def log_message(self, *a):
            pass

        def send_head(self):                      # like Apache: never serve dot files
            if any(part.startswith(".") for part in self.path.split("?")[0].split("/") if part):
                self.send_error(403)
                return None
            return super().send_head()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        res = smoke(f"http://127.0.0.1:{srv.server_address[1]}", checks, files, delay=0.0, rounds=2, wait=1.0)
    finally:
        srv.shutdown()
    return dict(res, ok=res["ok"])


# ------------------------------------------------------------------------------------ backups & recovery

UNSETTLED = ("switching", "switched", "rolling_back")
STAGING_ENTRIES = {"site.tar.gz", "manifest.json", "PLAN.json", "site", "site.tmp", "xchg-a", "xchg-b"}


def tree_digest(top: str) -> str | None:
    """Digest over the SHA-256 of every file under `top`; None if it is not a plain tree (missing, link, special)."""
    if not os.path.isdir(top) or os.path.islink(top):
        return None
    m = tree_manifest(top)
    if m["links"] or m["special"]:
        return None
    return manifest_digest(m["files"])


def mark_backup_complete(t: dict, bdir: str) -> None:
    meta = read_json(bdir + "/BACKUP.json", {}) or {}
    write_json(bdir + "/BACKUP.json", dict(meta, state="complete"), t)


def remove_pending_backup(t: dict, bdir: str) -> None:
    """After a refused switch: remove the metadata written for it. Never touches a folder that holds a site."""
    bdir = guard(bdir, t)
    if os.path.lexists(bdir + "/site"):
        return
    for n in ("BACKUP.json", "MANIFEST.json"):
        if os.path.isfile(bdir + "/" + n) and not os.path.islink(bdir + "/" + n):
            os.unlink(bdir + "/" + n)
    if os.path.isdir(bdir) and not os.listdir(bdir):
        os.rmdir(bdir)


def verified_backup(t: dict, backup_id: str) -> tuple:
    """A backup is restored only if it is registered (BACKUP.json, state complete), has its site folder and every
    file of that folder matches MANIFEST.json — checked BEFORE the live folder is touched."""
    bdir = guard(t["root"] + "/backups/" + check_id(backup_id), t)
    bsite = guard(bdir + "/site", t)
    meta = read_json(bdir + "/BACKUP.json")
    mf = read_json(bdir + "/MANIFEST.json")
    if not meta or meta.get("state") != "complete" or not isinstance(mf, dict):
        raise Refused(f"backup {backup_id} is not complete (BACKUP.json/MANIFEST.json) — the live site was not changed")
    if tree_digest(bsite) != manifest_digest(mf):
        raise Refused(f"backup {backup_id} is damaged or incomplete (its files differ from MANIFEST.json) — "
                      "the live site was not changed")
    return bdir, bsite, meta, mf


def list_backups(t: dict) -> list:
    d = t["root"] + "/backups"
    if not os.path.isdir(d):
        return []
    out = []
    for name in sorted(os.listdir(d), reverse=True):
        if ID_RX.match(name):
            meta = read_json(f"{d}/{name}/BACKUP.json", {}) or {}
            out.append({"id": name, "kind": meta.get("kind"), "state": meta.get("state"),
                        "content": meta.get("content"), "files": meta.get("files"), "bytes": meta.get("bytes"),
                        "has_site": os.path.isdir(f"{d}/{name}/site")})
    return out


def suggest_backup(t: dict, live_digest, settle_state=None) -> dict | None:
    """The backup a manual rollback would most likely want: only SHOWN, never used implicitly (-Rollback needs
    an explicit id). An unconfirmed publication: the version it replaced. Otherwise the previous working version:
    a complete backup made by a publication ('previous') that holds something other than the live site,
    preferably the one replaced by the publication that is live now. Versions rolled away from ('rolled-back')
    are kept but never suggested."""
    j = read_json(t["root"] + "/state/journal.json", {}) if os.path.isdir(t["root"] + "/state") else {}
    j = j or {}
    unconfirmed = j.get("phase") == "switched" or (j.get("phase") == "switching" and settle_state == "switched")
    if unconfirmed and j.get("deploy") and ID_RX.match(j["deploy"]):
        return {"id": j["deploy"], "why": f"the version replaced by the unconfirmed publication {j['deploy']}"}
    cands = [b for b in list_backups(t) if b["has_site"] and b["state"] == "complete" and b["kind"] == "previous"
             and (b.get("content") or {}).get("digest") != live_digest]
    if not cands:
        return None
    cur = read_json(t["root"] + "/state/current.json") or {}
    own = next((b for b in cands if b["id"] == cur.get("deploy")), None)
    b = own or cands[0]
    return {"id": b["id"], "why": "the version replaced by the live publication" if own else "the newest previous version",
            "commit": (b.get("content") or {}).get("commit")}


def finish_backups(t: dict, keep: int, protect: str) -> list:
    """Retention is OFF by default (keep_backups = 0): the owner removes old backups by hand. When enabled, only
    registered, complete backups made by this tool are removed (never a folder merely named like one)."""
    if keep <= 0:
        return []
    removed = []
    ours = [b for b in list_backups(t) if b["state"] == "complete" and b["kind"] in ("previous", "rolled-back")]
    for b in ours[keep:]:
        if b["id"] == protect:
            continue
        safe_rmtree(t["root"] + "/backups/" + b["id"], t)
        removed.append(b["id"])
    return removed


def safe_staging_removal(t: dict, deploy: str) -> bool:
    """Remove staging/<id> — only when it provably holds nothing but the upload and the prepared CANDIDATE
    (re-creatable from Git): staging/<id>/site must match PLAN.json's expected digest. Anything else (for example
    the previous live version left there by an interrupted switch) -> Refused, nothing removed."""
    st = guard(t["root"] + "/staging/" + check_id(deploy), t)
    if not os.path.lexists(st):
        return False
    doc = t["docroot"]
    if not os.path.isdir(doc) or os.path.islink(doc):
        raise Refused("the live folder is missing or not a directory — nothing was removed (see DEPLOYMENT.md §5)")
    unknown = sorted(set(os.listdir(st)) - STAGING_ENTRIES)
    if unknown:
        raise Refused(f"staging/{deploy} holds unexpected entries {unknown[:5]} — nothing was removed")
    if os.path.lexists(st + "/site"):
        plan = read_json(st + "/PLAN.json") or {}
        if tree_digest(st + "/site") != plan.get("expected_digest"):
            raise Refused(f"staging/{deploy}/site is not the prepared candidate (it may be the previous live "
                          "version) — nothing was removed (see DEPLOYMENT.md §5)")
    safe_rmtree(st, t)
    return True


def settle(t: dict, apply: bool) -> dict:
    """Find out what really happened to an interrupted switch or rollback by comparing the actual folders with the
    digests written to the journal BEFORE the live folder was touched. apply=True puts the records in order
    (renames only inside the deploy root, deletes nothing). Anything that does not match exactly -> 'ambiguous',
    nothing is changed and the owner follows the manual recovery in DEPLOYMENT.md §5."""
    root = t["root"]
    j = read_json(root + "/state/journal.json", {}) if os.path.isdir(root + "/state") else {}
    j = j or {}
    ph, deploy = j.get("phase"), j.get("deploy")
    if ph not in ("switching", "rolling_back"):
        return {"state": "settled", "phase": ph}
    D = tree_digest(t["docroot"])
    if ph == "switching":
        bdir = guard(j["backup"], t)
        st_site, b_site = root + "/staging/" + deploy + "/site", bdir + "/site"
        S = tree_digest(st_site) if os.path.lexists(st_site) else None
        B = tree_digest(b_site) if os.path.lexists(b_site) else None
        old, new = j.get("old_digest"), j.get("new_digest")
        # checked first: if both versions are identical, either reading is content-safe; this one needs no rollback
        if D == old and S == new and B is None:
            if apply:
                set_phase(t, deploy, "switch_failed", error="interrupted before the exchange")
                remove_pending_backup(t, bdir)
                log(t, deploy, "settled", result="switch_failed")
            return {"state": "switch_failed", "deploy": deploy,
                    "detail": "the switch did not happen, the live site was not changed — run -Unlock"}
        if D == new and ((S == old and B is None) or (B == old and S is None)):
            if apply:
                if S is not None:
                    os.rename(guard(st_site, t), guard(b_site, t))
                mark_backup_complete(t, bdir)
                set_phase(t, deploy, "switched", backup=bdir, old_digest=old, new_digest=new,
                          watchdog_deadline=None, settled=now())
                log(t, deploy, "settled", result="switched")
            return {"state": "switched", "deploy": deploy,
                    "detail": "the switch happened: the new version is live and unconfirmed, the previous version "
                              "is kept in backups/" + deploy + " — run -Rollback -To " + deploy + " (or publish again)"}
        return {"state": "ambiguous", "deploy": deploy, "phase": ph, "live": D, "staging_site": S, "backup_site": B,
                "expected_old": old, "expected_new": new}
    bdir = guard(j["backup"], t)
    B = tree_digest(bdir + "/site")
    R, A = j.get("restore_digest"), j.get("away_digest")
    if D == R and B == A:
        if apply:
            finish_rollback_records(t, deploy, bdir, j)
            log(t, deploy, "settled", result="rolled_back")
        return {"state": "rolled_back", "deploy": deploy, "detail": "the rollback happened; records completed"}
    if D == A and B == R:
        if apply:
            prev = j.get("prev") or {}
            set_phase(t, prev.get("deploy") or deploy, prev.get("phase") or "aborted")
            log(t, deploy, "settled", result="rollback_not_done")
        return {"state": "rollback_not_done", "deploy": deploy,
                "detail": "the rollback did not happen, the live site was not changed"}
    return {"state": "ambiguous", "deploy": deploy, "phase": ph, "live": D, "backup_site": B,
            "expected_restore": R, "expected_away": A}


def cmd_confirm(t: dict, p: dict) -> dict:
    deploy = check_id(p["deploy"])
    with Mutex(t):
        own_lease(t, deploy)
        st_dir = t["root"] + "/staging/" + deploy
        plan = read_json(st_dir + "/PLAN.json")
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        if j.get("deploy") != deploy or j.get("phase") != "switched":
            raise Refused(f"cannot confirm: journal is {j.get('deploy')} / {j.get('phase')}")
        write_json(t["root"] + "/state/current.json", {
            "deploy": deploy, "commit": plan.get("commit"), "digest": plan["expected_digest"],
            "archive_sha256": plan["archive_sha256"], "files": plan["files"], "bytes": plan["bytes"],
            "time": now(), "smoke": p.get("smoke_summary")}, t)
        write_json(t["root"] + "/state/current-manifest.json", plan["expected"], t)
        set_phase(t, deploy, "confirmed")
        removed = finish_backups(t, int(p.get("keep", 0) or 0), deploy)
        safe_staging_removal(t, deploy)
        drop_lease(t, deploy)
    log(t, deploy, "confirmed", removed_backups=removed)
    return {"ok": True, "removed_backups": removed}


def do_rollback(t: dict, deploy: str, backup_id: str, reason: str) -> dict:
    """Swap the document root with backups/<backup_id>/site. Caller holds the mutex and the lease. The backup is
    verified completely before the swap; the journal records both digests first, so an interruption can be
    settled from the actual folders (settle())."""
    bdir, bsite, meta, restored = verified_backup(t, backup_id)
    doc = guard(t["docroot"], t, allow_docroot=True)
    away_digest = tree_digest(doc)
    if away_digest is None:
        raise Refused("the live folder is not a plain directory tree — nothing was changed (see DEPLOYMENT.md §5)")
    j0 = read_json(t["root"] + "/state/journal.json", {}) or {}
    cur = read_json(t["root"] + "/state/current.json")
    plan = read_json(t["root"] + "/staging/" + deploy + "/PLAN.json") if ID_RX.match(deploy) else None
    away_content = ({"deploy": deploy, "commit": plan.get("commit"), "digest": away_digest,
                     "note": "failed deployment"} if plan and away_digest == plan.get("expected_digest") else
                    {"deploy": cur.get("deploy") if cur else None, "commit": cur.get("commit") if cur else None,
                     "digest": away_digest})
    critical_signals(True)
    try:
        set_phase(t, deploy, "rolling_back", backup=bdir, restore_digest=manifest_digest(restored),
                  away_digest=away_digest, restore_content=meta.get("content") or {}, away_content=away_content,
                  restore_created=meta.get("created"), prev={"deploy": j0.get("deploy"), "phase": j0.get("phase")},
                  reason=reason)
        try:
            swap_live(bsite, doc)
        except Exception:
            set_phase(t, j0.get("deploy") or deploy, j0.get("phase") or "aborted")
            raise
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        res = finish_rollback_records(t, deploy, bdir, j, restored)
    finally:
        critical_signals(False)
    return res


def finish_rollback_records(t: dict, deploy: str, bdir: str, j: dict, restored: dict | None = None) -> dict:
    """After the swap of a rollback: the backup folder now holds the version rolled away from. Rewrites the
    records from the journal and the actual folders (also used by settle() after an interruption)."""
    if restored is None:
        restored = tree_manifest(t["docroot"])["files"]
    away = tree_manifest(bdir + "/site")
    write_json(bdir + "/MANIFEST.json", away["files"], t)
    write_json(bdir + "/BACKUP.json", {"kind": "rolled-back", "state": "complete", "created": j.get("restore_created"),
                                       "rolled_back": now(), "reason": j.get("reason"),
                                       "content": j.get("away_content"), "files": len(away["files"]),
                                       "bytes": away["bytes"]}, t)
    content = j.get("restore_content") or {}
    write_json(t["root"] + "/state/current.json", {
        "deploy": content.get("deploy"), "commit": content.get("commit"), "digest": manifest_digest(restored),
        "files": len(restored), "time": now(), "restored_from": os.path.basename(bdir), "reason": j.get("reason")}, t)
    write_json(t["root"] + "/state/current-manifest.json", restored, t)
    set_phase(t, deploy, "rolled_back", backup=bdir, reason=j.get("reason"))
    log(t, deploy, "rolled_back", backup=os.path.basename(bdir), reason=j.get("reason"))
    return {"ok": True, "method": "exchange", "restored": content, "backup": bdir, "deploy": deploy,
            "restored_digest": manifest_digest(restored), "restored_files": restored}


def cmd_rollback(t: dict, p: dict) -> dict:
    """Automatic (the deployment holds the lock) or manual (takes the lock; takes over a deployment that was
    interrupted after its switch). Shares the one lock with deployments: never runs beside one."""
    deploy = check_id(p["deploy"])
    manual = bool(p.get("manual"))
    took = False
    if manual:
        mkdir_safe(t["root"], t, allow_root=True)
        for sub in SUBDIRS:
            mkdir_safe(t["root"] + "/" + sub, t)
    with Mutex(t):
        if manual:
            s = settle(t, apply=True)
            if s["state"] == "ambiguous":
                raise Refused(f"an interrupted operation cannot be settled automatically, nothing was changed: {s} "
                              "(see DEPLOYMENT.md §5)")
            j = read_json(t["root"] + "/state/journal.json", {}) or {}
            cur_lock = lease(t)
            if cur_lock:
                if j.get("phase") == "switched" and cur_lock.get("deploy") == j.get("deploy"):
                    deploy = cur_lock["deploy"]           # interrupted after its switch: take it over
                else:
                    raise Refused(f"another operation holds the lock: {cur_lock.get('deploy')} "
                                  f"(phase {j.get('phase')}); see -Status (-Unlock if it stopped before its switch)")
            else:
                take_lease(t, deploy, {"client": p.get("client", "?"), "kind": "rollback"})
                took = True
        else:
            own_lease(t, deploy)
        if manual:
            backup_id = p.get("to")                       # always explicit: no implicit choice of a version
        else:                                             # automatic: only the version this publication replaced
            backup_id = deploy if own_backup_of(t, deploy) else None
        if not backup_id:
            if took:
                drop_lease(t, deploy)
            raise Refused("a manual rollback needs an explicit backup id (see -Status for the suggestion)" if manual
                          else f"publication {deploy} is not live and unconfirmed: nothing was changed (see -Status)")
        try:
            res = do_rollback(t, deploy, backup_id, p.get("reason", "manual"))
        except Exception:
            if took:
                drop_lease(t, deploy)
            raise
        if p.get("check"):
            res.update(checks_after(t, p, deploy, "current"))
        if p.get("finish"):
            try:
                res["finish"] = cmd_finish(t, {"deploy": deploy, "reason": p.get("reason", "rollback")[:200]})
            except Exception as e:                           # noqa: BLE001
                res["finish"] = {"ok": False, "error": f"{e.__class__.__name__}: {e}"}
    return res


def own_backup_of(t: dict, deploy: str) -> bool:
    """True only while `deploy` is live and unconfirmed and its journal points at backups/<deploy>, the version
    this very publication replaced. Automatic rollback and the watchdog restore nothing else."""
    j = read_json(t["root"] + "/state/journal.json", {}) or {}
    return (j.get("deploy") == deploy and j.get("phase") == "switched"
            and j.get("backup") == t["root"] + "/backups/" + deploy)


def cmd_finish(t: dict, p: dict) -> dict:
    """After a failure before the switch, or after a rollback: remove staging/<id> (only the provable candidate,
    see safe_staging_removal()) and release the lock. Refused whenever the state is not exactly known."""
    deploy = check_id(p["deploy"])
    with Mutex(t):
        s = settle(t, apply=True)
        if s["state"] == "ambiguous":
            raise Refused(f"an interrupted operation cannot be settled automatically, nothing was removed: {s} "
                          "(see DEPLOYMENT.md §5)")
        cur = lease(t)
        if cur and cur.get("deploy") != deploy:
            raise Refused(f"lock belongs to {cur.get('deploy')}")
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        if j.get("phase") in UNSETTLED:
            raise Refused(f"deployment {j.get('deploy')} is live and unconfirmed (phase {j['phase']}) — "
                          f"run -Rollback -To {j.get('deploy')}; nothing was removed")
        safe_staging_removal(t, deploy)
        if j.get("deploy") == deploy and j.get("phase") in ("begun", "prepared", "switch_failed"):
            set_phase(t, deploy, "aborted", reason=p.get("reason"))
        drop_lease(t, deploy)
    log(t, deploy, "finished", reason=p.get("reason"))
    return {"ok": True}


def cmd_unlock(t: dict, p: dict) -> dict:
    """Release the lock of a run that stopped before its switch. Removes NO folder: staging/<id> stays for the
    owner to check and delete by hand (a leftover temporary folder is cheaper than any risk to the previous
    version). Refused while a publication is live and unconfirmed or the state is not exactly known."""
    if not os.path.isdir(t["root"] + "/state"):
        return {"ok": True, "note": "no lock"}
    with Mutex(t):
        cur = lease(t)
        if not cur:
            return {"ok": True, "note": "no lock"}
        deploy = cur["deploy"]
        s = settle(t, apply=True)
        if s["state"] == "ambiguous":
            raise Refused(f"an interrupted operation cannot be settled automatically, nothing was changed and every "
                          f"folder is kept: {s} (manual recovery: DEPLOYMENT.md §5)")
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        if j.get("phase") in UNSETTLED:
            raise Refused(f"publication {j.get('deploy')} is live and unconfirmed (phase {j['phase']}): nothing was "
                          f"changed; to restore the version it replaced run -Rollback -To {j.get('deploy')}")
        if j.get("deploy") == deploy and j.get("phase") in ("begun", "prepared", "switch_failed"):
            set_phase(t, deploy, "aborted", reason="unlock")
        drop_lease(t, deploy)
        st = t["root"] + "/staging/" + deploy
        kept = st if os.path.lexists(st) else None
    log(t, deploy, "unlocked", kept_staging=kept, reason=p.get("reason"))
    return {"ok": True, "deploy": deploy, "kept_staging": kept}


def cmd_status(t: dict, p: dict) -> dict:
    res = cmd_probe(t, dict(p, manifest=True))
    info = res["info"]
    live = info.pop("live", None)
    cur_mf = read_json(t["root"] + "/state/current-manifest.json") if info["root_exists"] else None
    if live:
        info["live_digest"] = live["digest"]
        info["live_files"] = len(live["files"])
        info["live_matches_current"] = (cur_mf is not None and manifest_digest(cur_mf) == live["digest"])
        info["live_index_sha256"] = live["files"].get("index.html")
    if info["root_exists"]:
        info["deploy_root_bytes"] = disk_usage(t["root"])
        info["settle"] = settle(t, apply=False)               # read-only diagnosis of an interrupted operation
        info["rollback_suggestion"] = suggest_backup(t, live["digest"] if live else None, info["settle"].get("state"))
    return res


def cmd_fingerprint(t: dict, p: dict) -> dict:
    """Read-only fingerprints of every entry of www/ (names, types, sizes, mtimes, inodes, modes)."""
    out = {}
    www = t["www"]
    for name in sorted(os.listdir(www)):
        rows = []
        top = www + "/" + name
        if os.path.islink(top) or not os.path.isdir(top):
            st = os.lstat(top)
            rows.append(f"{name}|{st.st_mode}|{st.st_size}|{st.st_mtime_ns}|{st.st_ino}")
        else:
            for cur, dnames, fnames in os.walk(top, followlinks=False):
                for n in dnames + fnames:
                    full = os.path.join(cur, n)
                    st = os.lstat(full)
                    rows.append(f"{os.path.relpath(full, top)}|{st.st_mode}|{st.st_size}|{st.st_mtime_ns}|{st.st_ino}")
        out[name] = {"entries": len(rows), "digest": hashlib.sha256("\n".join(sorted(rows)).encode(
            "utf-8", "surrogateescape")).hexdigest()[:16]}
    return {"ok": True, "www": www, "entries": out}


def cmd_selftest_guard(t: dict, p: dict) -> dict:
    """Read-only: every dangerous path must be refused by guard()/safe_rmtree() (nothing is touched)."""
    www = TARGETS["production"]["www"]
    bad = [HOME, www, www + "/q-stat.ru/..", www + "/dtree.ru", www + "/dtree.ru/index.html", www + "/ostu.games",
           www + "/q-stat-backup-20261201", www + "/q-stat-wordpress-backup-20261129/x", "/", "/tmp", "",
           "relative/path", t["root"] + "/../www/dtree.ru", t["root"] + "//staging", t["root"] + "/staging/../..",
           t["www"] + "/drom.dtree.ru", t["base"], t["www"], TARGETS["production"]["docroot"] + "/index.html"]
    if t is TARGETS["sandbox"]:
        bad.append(TARGETS["production"]["docroot"])       # the sandbox may never touch the real site
        bad.append(TARGETS["production"]["root"] + "/x")
    results = {}
    for path in bad:
        try:
            guard(path, t, allow_docroot=True)
            results[path] = "ALLOWED"
        except Refused as e:
            results[path] = "refused: " + str(e)[:60]
    rm = {}
    for path in (t["root"] + "/state", t["root"] + "/backups", t["root"] + "/staging/not-an-id", t["docroot"]):
        try:
            _dry_rmtree_check(path, t)
            rm[path] = "ALLOWED"
        except Refused as e:
            rm[path] = "refused: " + str(e)[:60]
    allowed = [k for k, v in list(results.items()) + list(rm.items()) if v == "ALLOWED"]
    return {"ok": not allowed, "allowed": allowed, "guard": results, "rmtree": rm}


def _dry_rmtree_check(path: str, t: dict) -> None:
    """Same checks as safe_rmtree() without removing anything (used by the self-test)."""
    guard(path, t)
    rel = path[len(t["root"]) + 1:].split("/")
    if not ((len(rel) == 2 and rel[0] in ("staging", "backups") and ID_RX.match(rel[1])) or
            (len(rel) == 3 and rel[0] == "staging" and ID_RX.match(rel[1]) and rel[2] in ("site", "site.tmp"))):
        raise Refused(f"not a removable deploy directory: {path}")


# ---------------------------------------------------------------------------------------------- watchdog

def spawn_watchdog(t: dict, deploy: str, seconds: int) -> None:
    """Detached process, armed before the live folder changes: if the deployment is still unconfirmed after
    `seconds`, settle an interrupted switch and roll back (watchdog_fire)."""
    pid = os.fork()
    if pid:
        os.waitpid(pid, 0)                           # the intermediate child exits at once
        return
    try:
        forget_inherited_mutex()
        os.setsid()
        if os.fork():
            os._exit(0)
        fd = os.open("/dev/null", os.O_RDWR)
        for i in (0, 1, 2):
            os.dup2(fd, i)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
        log(t, deploy, "watchdog_started", seconds=seconds)
        deadline = time.time() + seconds
        while time.time() < deadline:
            time.sleep(min(5, max(0.1, deadline - time.time())))
            j = read_json(t["root"] + "/state/journal.json", {}) or {}
            if j.get("deploy") != deploy or j.get("phase") not in ("switching", "switched"):
                log(t, deploy, "watchdog_done", phase=j.get("phase"))
                os._exit(0)
        watchdog_fire(t, deploy)
    finally:
        os._exit(0)


def watchdog_fire(t: dict, deploy: str) -> str:
    """Under the one lock: settle an interrupted switch, then roll back ONLY if this deployment is still live and
    unconfirmed and still owns the lock. Otherwise (confirm or a manual rollback won) change nothing at all."""
    with Mutex(t):
        s = settle(t, apply=True)
        j = read_json(t["root"] + "/state/journal.json", {}) or {}
        cur_lock = lease(t)
        if s["state"] == "ambiguous" or not own_backup_of(t, deploy) or (cur_lock or {}).get("deploy") != deploy:
            log(t, deploy, "watchdog_done", phase=j.get("phase"), settle=s["state"])
            return "nothing"
        try:
            do_rollback(t, deploy, deploy, "watchdog: not confirmed in time")
        except Exception as e:                       # noqa: BLE001 — logged; the lock stays, -Status shows it
            log(t, deploy, "watchdog_failed", error=f"{e.__class__.__name__}: {e}")
            return "failed"
        try:
            safe_staging_removal(t, deploy)
        except Refused as e:
            log(t, deploy, "watchdog_staging_kept", reason=str(e))
        drop_lease(t, deploy)
        log(t, deploy, "watchdog_rolled_back")
        return "rolled_back"


# ------------------------------------------------------------------------------------------ sandbox only

def cmd_sandbox_init(t: dict, p: dict) -> dict:
    """Create the isolated test copy: <base>/www with decoy neighbours and an empty q-stat.ru (seeded next)."""
    if t is not TARGETS["sandbox"]:
        raise Refused("sandbox only")
    base = t["base"]
    if os.path.lexists(base):
        raise Refused("sandbox already exists — destroy it first")
    os.mkdir(base, 0o700)
    os.mkdir(t["www"], 0o755)
    for name in PROTECTED_NAMES:
        d = t["www"] + "/" + name
        os.mkdir(d, 0o755)
        with open(d + "/index.html", "w", encoding="utf-8") as f:
            f.write(f"decoy {name}\n")
        os.mkdir(d + "/sub", 0o755)
        with open(d + "/sub/data.txt", "w", encoding="utf-8") as f:
            f.write("decoy\n")
    os.mkdir(t["docroot"], 0o755)
    return {"ok": True, "base": base}


def cmd_sandbox_seed(t: dict, p: dict) -> dict:
    """Unpack the uploaded <base>/seed.tar.gz (the old site) into the sandbox document root."""
    if t is not TARGETS["sandbox"]:
        raise Refused("sandbox only")
    seed = t["base"] + "/seed.tar.gz"
    if not os.path.isfile(seed) or sha256_file(seed) != p.get("seed_sha256"):
        raise Refused("seed archive missing or damaged")
    if os.listdir(t["docroot"]):
        raise Refused("sandbox document root is not empty")
    with tarfile.open(seed, "r:gz") as tf:
        for m in tf:
            name = m.name[2:] if m.name.startswith("./") else m.name
            if not valid_rel(name.rstrip("/")) or not (m.isreg() or m.isdir()):
                raise Refused(f"bad seed member {name!r}")
        tf.extractall(t["docroot"])
    if p.get("extra_file"):                                   # an upload leftover like on the real site
        with open(t["docroot"] + "/" + p["extra_file"], "wb") as f:
            f.write(b"leftover upload archive (sandbox)\n")
    return {"ok": True, "files": len(tree_manifest(t["docroot"])["files"])}


def cmd_sandbox_plant(t: dict, p: dict) -> dict:
    """Test helper: put a file into the sandbox document root (a .user.ini-like blocker or a carry file)."""
    if t is not TARGETS["sandbox"] or not valid_rel(p.get("rel", "")):
        raise Refused("sandbox only / bad path")
    dest = t["docroot"] + "/" + p["rel"]
    if p.get("remove"):
        os.unlink(dest)
        return {"ok": True}
    os.makedirs(os.path.dirname(dest), 0o755, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as f:
        f.write(p.get("text", "test\n"))
    return {"ok": True}


def cmd_sandbox_watchdog_fire(t: dict, p: dict) -> dict:
    """Test helper: run the watchdog's decision for a deployment now (race tests: confirm or a newer run won)."""
    if t is not TARGETS["sandbox"]:
        raise Refused("sandbox only")
    return {"ok": True, "result": watchdog_fire(t, check_id(p["deploy"]))}


def cmd_sandbox_destroy(t: dict, p: dict) -> dict:
    if t is not TARGETS["sandbox"]:
        raise Refused("sandbox only")
    base = t["base"]
    if base != HOME + "/q-stat-deploy-sandbox" or os.path.islink(base):
        raise Refused("unexpected sandbox path")
    if os.path.isdir(base):
        shutil.rmtree(base)
    return {"ok": True, "exists": os.path.lexists(base)}


COMMANDS = {
    "probe": cmd_probe, "begin": cmd_begin, "prepare": cmd_prepare, "switch": cmd_switch,
    "verify_tree": cmd_verify_tree, "http_smoke": cmd_http_smoke, "confirm": cmd_confirm,
    "rollback": cmd_rollback, "finish": cmd_finish, "unlock": cmd_unlock, "status": cmd_status,
    "fingerprint": cmd_fingerprint, "selftest_guard": cmd_selftest_guard,
    "sandbox_init": cmd_sandbox_init, "sandbox_seed": cmd_sandbox_seed, "sandbox_plant": cmd_sandbox_plant,
    "sandbox_destroy": cmd_sandbox_destroy, "sandbox_watchdog_fire": cmd_sandbox_watchdog_fire,
}
LOCKED = {"begin", "prepare", "switch", "confirm", "rollback", "finish", "unlock"}
SANDBOX_ONLY = {"http_smoke", "sandbox_init", "sandbox_seed", "sandbox_plant", "sandbox_destroy",
                "sandbox_watchdog_fire"}


def main(argv) -> int:
    os.umask(0o022)
    try:
        if len(argv) != 3 or argv[1] not in COMMANDS:
            raise Refused(f"usage: remote.py <{'|'.join(COMMANDS)}> <base64 json params>")
        p = json.loads(base64.b64decode(argv[2]).decode("utf-8"))
        tname = p.get("target")
        t = target_of(tname)
        if argv[1] in SANDBOX_ONLY and tname != "sandbox":
            raise Refused(f"{argv[1]} is allowed for the sandbox only")
        if p.get("fault") and tname != "sandbox":
            raise Refused("test faults are allowed for the sandbox only")
        p["_target"] = tname
        _NO_EXCHANGE["on"] = p.get("fault") == "no_exchange" and tname == "sandbox"
        if argv[1] in LOCKED and os.path.isdir(t["root"] + "/state") and not os.path.islink(t["root"]):
            with Mutex(t):                       # the whole command under the one lock
                res = COMMANDS[argv[1]](t, p)
        else:
            res = COMMANDS[argv[1]](t, p)
    except Refused as e:
        res = {"ok": False, "refused": True, "error": str(e)}
    except Exception as e:                                   # noqa: BLE001 — reported to the client as data
        res = {"ok": False, "error": f"{e.__class__.__name__}: {e}"}
    if not res.get("ok") and len(argv) == 3 and argv[1] in ("switch", "rollback"):
        res["live_unchanged"] = not _LIVE_TOUCHED["on"]     # True only if the live folder was provably not swapped
    sys.stdout.write("\n@@QSTAT-DEPLOY-RESULT@@" + json.dumps(res, ensure_ascii=False) + "\n")
    sys.stdout.flush()
    return 0 if res.get("ok") else 3


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
