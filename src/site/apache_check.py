"""Local Apache stand and route check of the whole URL map (Stage 20a: S20-02, S20-09).

    python -m src.site.apache_check                    # build profile 'production' must exist in dist/
    python -m src.site.apache_check --profile staging
    python -m src.site.apache_check --keep             # leave the container running (http://127.0.0.1:8890/)
    python -m src.site.apache_check --profile staging --auth   # Basic Auth switched on in the copy (Stage 20c, S20-07)
    python -m src.site.apache_check --modules no-alias         # httpd without mod_alias (Stage 20e, S20B-02)
    python -m src.site.apache_check --modules no-rewrite       # httpd without mod_rewrite: must fail closed (500)

Runs the official image httpd:2.4 (pinned by digest below) in Docker, with dist/<profile> mounted read-only as the
document root and the generated .htaccess active, plus a canary .sql file mounted read-only to prove that such a
file is never served. httpd is started with -D QSTAT_HOST_RULES so that the two host rows of the URL map
(http -> https via X-Forwarded-Proto, www -> bare host) can be tested; on the hosting that define is absent.
Every row of the Stage 17 URL map is requested, redirects are followed (max 6 hops) and the result is compared with
the contract. Synthetic service / log / backup files are placed at several depths of the copy and must be refused
(Stage 20c, S20B-02). A local Apache is NOT proof of compatibility with WebHost1.
"""
from __future__ import annotations

import argparse
import base64
import json
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from collections import Counter
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from . import config as C

IMAGE = "httpd@sha256:eef26a140e2817b6d9fa9b9eba883eb79b5a40032ca988503c8f7e40f90d0959"   # httpd:2.4 = Apache 2.4.71
CONF = C.ROOT / "tools" / "apache-stand" / "qstat.conf"
NAME = "qstat-apache-stand"


def docker(*args, check=True, capture=True):
    return subprocess.run(["docker", *args], check=check, capture_output=capture, text=True)


# Module sets of the stand (Stage 20e, S20B-02): the image loads mod_alias by default and the stand config loads
# mod_rewrite. no-alias comments mod_alias out of httpd.conf; no-rewrite includes the stand config without its
# LoadModule rewrite_module line. The set that actually ran is read back with `httpd -M`.
MODULE_SETS = {
    "standard": "",
    "no-alias": "sed -i '/^LoadModule alias_module /s/^/#/' conf/httpd.conf && ",
    "no-rewrite": "",
}


def start(root: Path, port: int, auth_dir: Path | None = None, modules: str = "standard") -> None:
    docker("rm", "-f", NAME, check=False)
    extra = ["-v", f"{auth_dir}:/srv/auth:ro"] if auth_dir else []
    conf = "conf/extra/qstat.conf"
    prep = MODULE_SETS[modules]
    if modules == "no-rewrite":
        prep = "grep -v '^LoadModule rewrite_module' conf/extra/qstat.conf > conf/extra/qstat-norewrite.conf && "
        conf = "conf/extra/qstat-norewrite.conf"
    docker("run", "-d", "--name", NAME, "-p", f"127.0.0.1:{port}:80", *extra,
           "-v", f"{root}:/srv/site:ro", "-v", f"{CONF}:/usr/local/apache2/conf/extra/qstat.conf:ro", IMAGE, "sh", "-c",
           prep + f"echo 'Include {conf}' >> conf/httpd.conf && "
           "httpd -t -D QSTAT_HOST_RULES && exec httpd-foreground -D QSTAT_HOST_RULES")
    for _ in range(60):
        try:
            c = HTTPConnection("127.0.0.1", port, timeout=2)
            c.request("GET", "/")
            c.getresponse().read()
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit("Apache stand did not start: " + docker("logs", NAME, check=False).stdout[-2000:])


def loaded_modules() -> list[str]:
    out = docker("exec", NAME, "httpd", "-M", check=False).stdout.splitlines()
    return sorted(x.split()[0] for x in out if x.strip().endswith(")") and x.strip().split()[0].endswith("_module"))


def stop() -> None:
    docker("rm", "-f", NAME, check=False)


HOST = "q-stat.ru"   # host of the checked build (from dist/_build/<profile>/build.json; staging: new.q-stat.ru)


def get(port: int, target: str, headers: dict | None = None) -> dict:
    c = HTTPConnection("127.0.0.1", port, timeout=8)
    c.request("GET", target, headers=headers or {"Host": HOST})
    r = c.getresponse()
    body = r.read()
    c.close()
    return {"status": r.status, "location": r.getheader("Location"), "type": r.getheader("Content-Type"),
            "x_robots": r.getheader("X-Robots-Tag"), "body": body}


def request_target(url: str) -> str:
    u = urlsplit(url)
    return quote(u.path or "/", safe="/%") + (("?" + u.query) if u.query else "")


def follow(port: int, target: str, headers=None) -> tuple:
    hops, seen = [], set()
    for _ in range(6):
        key = (target, json.dumps(headers, sort_keys=True))
        if key in seen:
            return "loop", hops
        seen.add(key)
        r = get(port, target, headers)
        hops.append({k: v for k, v in r.items() if k != "body"})
        if not (300 <= r["status"] < 400) or not r["location"]:
            return r["status"], hops
        u = urlsplit(r["location"])
        if u.hostname not in (None, HOST):
            return "external", hops
        target, headers = request_target(r["location"]), None
    return "long chain", hops


def _published_media() -> set:
    """Old-site images listed in site/publish.toml (Stage 21b): served with 200; every other old upload — 404."""
    import tomllib
    return set(tomllib.loads((C.SITE / "publish.toml").read_text(encoding="utf-8")).get("media", {}).get("files", []))


def expected_status(row: dict) -> int:
    kind, typ = row["handling"], row["type"]
    if typ.startswith("media"):
        path = unquote(urlsplit(row["old_url"]).path)
        return 200 if path.startswith("/wp-content/uploads/") and path[len("/wp-content/uploads/"):] in _published_media() else 404
    if kind == "drop_404" or typ == "webmaster verification":
        return 404       # media without confirmed rights: 404 (owner decision, Stage 19); verification files not copied
    if kind == "gone_410":
        return 410
    if kind == "redirect_301":
        return 301
    if kind == "keep" and typ in ("year archive", "month archive") and "/2016/" in row["old_url"]:
        return 301       # WEB-D3: the DTP article is dated 2018-08
    return 200


def check_rows(port: int) -> dict:
    rows = json.loads(C.URL_MAP.read_text(encoding="utf-8"))
    results = []
    for r in rows:
        old = r["old_url"] or r["new_url"]
        u = urlsplit(old.replace("*", "x"))
        if r["type"] == "host":   # http://q-stat.ru/* and https://www.q-stat.ru/*: tested with headers
            headers = {"Host": HOST, "X-Forwarded-Proto": "http"} if u.scheme == "http" else {"Host": "www." + HOST}
            target = "/dtp-russia/"
        else:
            headers, target = None, request_target(old.replace("*", "x"))
        end, hops = follow(port, target, headers)
        exp = expected_status(r)
        first = hops[0]["status"]
        ok = first == exp and (exp != 301 or end == 200)
        if exp == 301 and r["type"] == "host":
            ok = ok and hops[0]["location"] == f"https://{HOST}/dtp-russia/"
        if exp == 301 and r["handling"] == "redirect_301" and r["new_url"] and r["type"] != "host":
            ok = ok and unquote(urlsplit(hops[0]["location"]).path) == unquote(urlsplit(r["new_url"]).path)
        results.append({"old_url": old, "handling": r["handling"], "type": r["type"], "expected": exp, "first": first,
                        "end": end, "hops": len(hops) - 1, "location": hops[0]["location"], "ok": ok})
    return {"rows": len(results), "ok": sum(x["ok"] for x in results),
            "matrix": dict(Counter(f"{x['handling']}:{x['first']}" for x in results)),
            "failures": [x for x in results if not x["ok"]], "results": results}


# Stage 20c (S20B-02): harmless synthetic service / log / backup files at several depths of the document-root COPY
# (never of a build). Each must be refused (410 or 403) without its body.
CANARY_BODY = b"STAGE20C-SERVICE-CANARY"
SERVICE_CANARIES = ["error_log", "assets/error_log", "reports/coronavirus/data/error_log", "assets/site/x/y/error_log",
                    "php_errorlog", "assets/php_error_log", "reports/debug.log", ".env", "assets/.env.local",
                    "assets/site/site.css.bak", "assets/site/site.css~", "index.html.orig", "reports/index.html.old",
                    "assets/.index.html.swp", "backup.tar", "assets/site/dump.sqlite", "assets/x.yml", "wp-config.php.save",
                    "assets/.DS_Store", ".git/config",
                    # Stage 20e: version-control folders at depth and the remaining names of the Codex 20d scenario
                    "assets/.git/config", "assets/a/.git/HEAD", ".svn/entries", "assets/.svn/entries", ".hg/requires",
                    "assets/.hg/requires", "assets/a/b/c/ERROR_LOG", "assets/a/copy.backup", "assets/a/old.tmp",
                    "assets/a/note.txt~", "assets/a/db.sqlite3", "assets/a/.user.ini", "assets/a/Thumbs.db",
                    "assets/a/sample.pbit", "assets/a/test.log", "assets/a/old.SQL"]


def service_checks(port: int) -> dict:
    out = {}
    for rel in SERVICE_CANARIES:
        r = get(port, "/" + quote(rel))
        out[rel] = {"status": r["status"], "body_leak": CANARY_BODY in r["body"],
                    "ok": r["status"] in (401, 403, 410) and CANARY_BODY not in r["body"]}
    return out


def sample_resources(root: Path) -> list[str]:
    """One or more direct URLs of every kind of file in the build (pages, reports, JSON, JS, CSS, images, feeds)."""
    picks = ["/", "/reports/", "/robots.txt", "/sitemap.xml", "/feed/", "/assets/site/search-index.ru.json"]
    seen = set()
    for f in sorted(root.rglob("*")):
        if not f.is_file() or f.name == ".htaccess":
            continue
        rel = f.relative_to(root).as_posix()
        kind = ("report-" if rel.startswith("reports/") else "") + (f.suffix or f.name)
        if kind not in seen:
            seen.add(kind)
            picks.append("/" + quote(rel))
    return picks


def header_checks(port: int, root: Path) -> dict:
    """X-Robots-Tag on direct requests to every kind of resource (staging: must be noindex everywhere)."""
    return {u: get(port, u)["x_robots"] for u in sample_resources(root)}


def auth_checks(port: int, root: Path, user: str, one_time_secret: str) -> dict:
    """Basic Auth switched on: every kind of resource is 401 without credentials (no body leak) and 200 with them."""
    token = base64.b64encode(f"{user}:{one_time_secret}".encode()).decode()
    out = {}
    for u in sample_resources(root):
        anon = get(port, u)
        auth = get(port, u, {"Host": HOST, "Authorization": "Basic " + token})
        rel = unquote(u).lstrip("/")
        body = (root / rel).read_bytes() if rel and (root / rel).is_file() else b""
        out[u] = {"anonymous": anon["status"], "anonymous_body_leak": bool(body) and body[:200] in anon["body"],
                  "authenticated": auth["status"], "x_robots": auth["x_robots"]}
        out[u]["ok"] = (anon["status"] == 401 and not out[u]["anonymous_body_leak"] and auth["status"] in (200, 301)
                        and auth["x_robots"] == "noindex, nofollow")
    return out


def extra_checks(port: int) -> dict:
    cyr = "/разработка-интерактивного-дашборда/"
    enc = quote(cyr, safe="/")
    out = {
        "cyrillic_lower": get(port, enc.lower())["status"],
        "cyrillic_upper": get(port, enc)["status"],
        "cyrillic_no_slash": follow(port, enc.rstrip("/"))[0],
        "cyrillic_no_slash_location": get(port, enc.rstrip("/"))["location"],
        "query_kept_on_slash_redirect": get(port, "/reports/cs2-tournament?lang=en")["location"],
        "canary_sql": {k: v for k, v in get(port, "/u946446_q-stat.sql").items() if k != "body"},
        "canary_sql_body_leaks": b"STAGE20A-CANARY" in get(port, "/u946446_q-stat.sql")["body"],
        "nested_sql": get(port, "/assets/x.sql")["status"],
        "error_log": get(port, "/error_log")["status"],
        "missing": get(port, "/no-such-page/")["status"],
        "search": get(port, "/?s=Power%20BI")["location"],
        "x_robots_tag_home": get(port, "/")["x_robots"],
    }
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="production", choices=["production", "staging"])
    ap.add_argument("--port", type=int, default=8890)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--out", default=None, help="write the full JSON result here")
    ap.add_argument("--modules", choices=sorted(MODULE_SETS), default="standard",
                    help="httpd module set: standard | no-alias | no-rewrite (no-rewrite must fail closed with 500)")
    ap.add_argument("--auth", action="store_true", help="staging: switch the documented Basic Auth on in the copy "
                    "(random one-time test credentials) and check anonymous / authenticated access instead of the URL map")
    a = ap.parse_args(argv)
    global HOST
    root = C.PROFILES[a.profile]
    if not (root / ".htaccess").exists():
        raise SystemExit(f"{root} has no build — run build-site.cmd {a.profile}")
    info = C.DIST / "_build" / a.profile / "build.json"
    if info.exists():
        HOST = urlsplit(json.loads(info.read_text(encoding="utf-8")).get("base_url", "https://q-stat.ru")).hostname
    # --keep: the copy must outlive this process because the container keeps serving it
    tmp = tempfile.mkdtemp(prefix="qstat-apache-")
    try:
        # a copy of the build with a canary SQL file in the document root (the build itself never contains one)
        work = Path(tmp) / "site"
        shutil.copytree(root, work)
        (work / "u946446_q-stat.sql").write_text("STAGE20A-CANARY - must never be served\n", encoding="utf-8")
        for rel in SERVICE_CANARIES:
            (work / rel).parent.mkdir(parents=True, exist_ok=True)
            (work / rel).write_bytes(CANARY_BODY + b"\n")
        auth_dir = None
        if a.auth:
            if a.profile != "staging":
                raise SystemExit("--auth is for the staging profile")
            user = "stand"
            one_time_secret = secrets.token_urlsafe(18)   # one-time per run, kept in memory only (htpasswd stores a bcrypt hash)
            auth_dir = Path(tmp) / "auth"
            auth_dir.mkdir()
            line = docker("run", "--rm", IMAGE, "htpasswd", "-nbB", user, one_time_secret).stdout.strip()
            (auth_dir / ".htpasswd").write_text(line + "\n", encoding="utf-8")
            ht = (work / ".htaccess").read_text(encoding="utf-8")
            ht = ht.replace("#   AuthType Basic", "AuthType Basic").replace('#   AuthName "Q-Stat staging"', 'AuthName "Q-Stat staging"')
            ht = ht.replace("#   AuthUserFile /home/<account>/.htpasswd-qstat-staging", "AuthUserFile /srv/auth/.htpasswd")
            ht = ht.replace("#   Require valid-user", "Require valid-user")
            assert "\nAuthType Basic" in ht and "\nRequire valid-user" in ht, "staging .htaccess has no Basic Auth template"
            (work / ".htaccess").write_text(ht, encoding="utf-8")
        start(work.resolve(), a.port, auth_dir, a.modules)
        try:
            modules = loaded_modules()
            if a.modules == "no-rewrite":
                # unsupported configuration: the .htaccess needs mod_rewrite, so every request must fail (500)
                # and nothing — page, data or canary — may be served
                probes = ["/", "/reports/", "/assets/site/search-index.ru.json", "/u946446_q-stat.sql"] + \
                         ["/" + quote(x) for x in SERVICE_CANARIES]
                got = {u: get(a.port, u) for u in probes}
                fc = {u: {"status": r["status"], "body_leak": CANARY_BODY in r["body"] or b"STAGE20A-CANARY" in r["body"]}
                      for u, r in got.items()}
                res = {"rows": 0, "ok": 0, "matrix": {}, "results": [], "extra": {},
                       "fail_closed": fc, "service_files": {},
                       "failures": [u for u, v in fc.items() if v["status"] != 500 or v["body_leak"]]}
            elif a.auth:
                res = {"rows": 0, "ok": 0, "matrix": {}, "failures": [], "results": [],
                       "auth": auth_checks(a.port, root, user, one_time_secret)}
                res["service_files"] = service_checks(a.port)
                res["extra"] = {}
            else:
                res = check_rows(a.port)
                res["extra"] = extra_checks(a.port)
                res["service_files"] = service_checks(a.port)
                res["x_robots_by_resource"] = header_checks(a.port, root)
            res["image"] = IMAGE
            res["modules"] = a.modules
            res["loaded_modules"] = modules
            res["profile"] = a.profile
            res["host"] = HOST
        finally:
            if not a.keep:
                stop()
    finally:
        if not a.keep:
            shutil.rmtree(tmp, ignore_errors=True)
        else:
            print(f"container kept: http://127.0.0.1:{a.port}/ (document root copy: {tmp}); stop: docker rm -f {NAME}")
    if a.out:
        Path(a.out).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[{a.profile}] modules={a.modules} (alias_module {'loaded' if 'alias_module' in res['loaded_modules'] else 'absent'}, "
          f"rewrite_module {'loaded' if 'rewrite_module' in res['loaded_modules'] else 'absent'})")
    if a.modules == "no-rewrite":
        ok = not res["failures"]
        print(f"  fail closed without mod_rewrite: {len(res['fail_closed']) - len(res['failures'])} / {len(res['fail_closed'])} "
              f"requests 500 without body" + ("" if ok else f" — SERVED: {res['failures'][:10]}"))
        return 0 if ok else 1
    print(f"[{a.profile}] {res['ok']} / {res['rows']} URL-map rows as expected")
    for k, v in sorted(res["matrix"].items()):
        print(f"  {k}: {v}")
    for f in res["failures"][:20]:
        print("  FAIL", f["old_url"][:90], f["expected"], f["first"], f["end"], (f["location"] or "")[:90])
    print("  extra:", json.dumps(res["extra"], ensure_ascii=False))
    if a.auth:
        nok = {k: v for k, v in res["auth"].items() if not v["ok"]}
        print(f"  Basic Auth: {len(res['auth']) - len(nok)} / {len(res['auth'])} resources 401 anonymous, 200 + noindex "
              f"with credentials" + (f" — FAILED: {nok}" if nok else ""))
        res["failures"] = list(nok)
    elif a.profile == "staging":
        nok = {k: v for k, v in res["x_robots_by_resource"].items() if v != "noindex, nofollow"}
        print(f"  X-Robots-Tag noindex on direct requests: {len(res['x_robots_by_resource']) - len(nok)} / "
              f"{len(res['x_robots_by_resource'])}" + (f" — MISSING: {nok}" if nok else ""))
        res["failures"] += [{"old_url": k, "expected": "X-Robots-Tag", "first": None, "end": None, "location": v} for k, v in nok.items()]
    bad = {k: v for k, v in res["service_files"].items() if not v["ok"]}
    print(f"  service/log/backup canaries refused: {len(res['service_files']) - len(bad)} / {len(res['service_files'])}"
          + (f" — SERVED: {bad}" if bad else ""))
    return 0 if not res["failures"] and not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
