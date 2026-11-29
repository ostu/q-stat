"""Release check of the exact artefact that will be uploaded (Stage 21d, S21C-02 / S21C-04).

    python -m src.site.release_check                    # dist/site (production) as it is — nothing is rebuilt
    python -m src.site.release_check --profile staging  # dist/staging

The folder is checked as it lies on disk, so that what passed is byte for byte what is uploaded:
  1. MANIFEST.json of the build matches every file of the folder (no file added, missing or changed since the build);
  2. the static checks of check.py (secrets, forbidden files, links, URL map, CS2 integrity …) on that folder;
  3. a real browser (Chromium, Playwright) opens every interactive report of the folder at desktop and phone width,
     served from a local server on 127.0.0.1, and requires: the shared local ECharts fetched from
     /assets/vendor/echarts/echarts.min.js with 200, the library actually executed (window.echarts, version of the
     shared copy), at least one chart initialised with a non-empty canvas, the report ready (data-ready), no
     JavaScript error, no request to another host and no other ECharts file loaded; the home page and the article
     list open without errors.
Results: dist/_build/<profile>/release-check.json; exit code 1 on any failure. Requires Playwright with Chromium
(the project .venv)."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
from pathlib import Path

from . import config as C

ECHARTS_PATH = "/assets/vendor/echarts/echarts.min.js"
WIDTHS = ((1280, 900, False), (390, 844, True))
SECTION_LINKS = """() => [...new Set([...document.querySelectorAll('a[href^="#"]')]
    .map(a => a.getAttribute('href').slice(1)).filter(Boolean))]"""
CHARTS = """() => {
  if (typeof echarts !== 'object') return 0;
  return [...document.querySelectorAll('[_echarts_instance_]')].filter(el => {
    const c = echarts.getInstanceByDom(el);
    const canvas = el.querySelector('canvas');
    return c && !c.isDisposed() && canvas && canvas.width > 0 && canvas.height > 0;
  }).length;
}"""


def manifest_problems(root: Path, profile: str) -> list[str]:
    mf = C.DIST / "_build" / profile / "MANIFEST.json"
    if not mf.is_file():
        return ["MANIFEST.json of the build is missing"]
    want = json.loads(mf.read_text(encoding="utf-8"))
    have = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file()}
    out = [f"file not in the build manifest: {r}" for r in sorted(set(have) - set(want))]
    out += [f"file of the build manifest missing: {r}" for r in sorted(set(want) - set(have))]
    out += [f"file changed since the build: {r}" for r in sorted(set(want) & set(have))
            if hashlib.sha256(have[r].read_bytes()).hexdigest() != want[r]]
    return out


def _reports(root: Path) -> list[str]:
    return sorted(p.parent.name for p in (root / "reports").glob("*/index.html")
                  if (p.parent / "app.js").is_file())


def browser_problems(root: Path, browser=None) -> tuple[list[str], dict]:
    """browser: an already launched Playwright browser (tests share one); otherwise Chromium is started here."""
    from .serve import make_server
    shared = (root / ECHARTS_PATH.lstrip("/")).read_bytes()
    version = re.search(rb'version\s*[:=]\s*"(\d+\.\d+\.\d+)"', shared)
    version = version.group(1).decode() if version else None
    srv = make_server(root)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    problems, details = [], {}
    def run(b):
        out_p, out_d = [], {}
        for rid in _reports(root):
            for w, h, mobile in WIDTHS:
                key = f"{rid}@{w}"
                res = _report(b, base, rid, w, h, mobile, version)
                out_d[key] = res
                out_p += [f"{key}: {p}" for p in res["problems"]]
        for path in ("/", "/articles/", "/en/"):
            res = _page(b, base, path)
            out_d[path] = res
            out_p += [f"{path}: {p}" for p in res["problems"]]
        return out_p, out_d
    try:
        if browser is not None:
            problems, details = run(browser)
        else:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                b = pw.chromium.launch()
                try:
                    problems, details = run(b)
                finally:
                    b.close()
    finally:
        srv.shutdown()
    return problems, details


def _context(browser, base, w=1280, h=900, mobile=False):
    ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    log = {"errors": [], "external": [], "echarts": [], "failed": []}
    page.on("pageerror", lambda e: log["errors"].append(str(e)))
    page.on("console", lambda m: log["errors"].append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: log["external"].append(r.url)
            if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    page.on("requestfailed", lambda r: log["failed"].append(r.url))
    page.on("response", lambda r: log["echarts"].append((r.url[len(base):] if r.url.startswith(base) else r.url, r.status))
            if "echarts" in r.url.lower() else None)
    return ctx, page, log


def _report(browser, base, rid, w, h, mobile, version) -> dict:
    ctx, page, log = _context(browser, base, w, h, mobile)
    problems, charts_seen, sections = [], 0, []
    try:
        page.goto(f"{base}/reports/{rid}/?lang=ru", wait_until="load")
        try:
            page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        except Exception:
            problems.append("report not ready (no data-ready)")
        page.wait_for_timeout(400)
        lib = page.evaluate("typeof echarts === 'object' && typeof echarts.init === 'function' ? echarts.version : null")
        if lib is None:
            problems.append("ECharts was not executed (window.echarts missing)")
        elif version and lib != version:
            problems.append(f"ECharts {lib} executed, the shared copy is {version}")
        charts_seen = page.evaluate(CHARTS)
        sections = [s for s in page.evaluate(SECTION_LINKS) if re.fullmatch(r"[a-z0-9_-]+", s)][:10]
        for sec in sections:
            if charts_seen:
                break
            page.goto(f"{base}/reports/{rid}/?lang=ru#{sec}")
            page.wait_for_timeout(500)
            charts_seen = page.evaluate(CHARTS)
        if not charts_seen:
            problems.append("no ECharts chart initialised")
        if page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"):
            problems.append("horizontal scroll")
        if not log["echarts"] or any(x != (ECHARTS_PATH, 200) for x in log["echarts"]):
            problems.append(f"ECharts loads: {log['echarts']} (expected only {ECHARTS_PATH} with 200)")
        if log["external"]:
            problems.append(f"requests to other hosts: {log['external'][:5]}")
        if log["errors"]:
            problems.append(f"JavaScript errors: {log['errors'][:3]}")
        if log["failed"]:
            problems.append(f"failed requests: {log['failed'][:5]}")
    finally:
        ctx.close()
    return {"echarts": log["echarts"], "charts": charts_seen, "sections_tried": sections, "problems": problems}


def _page(browser, base, path) -> dict:
    ctx, page, log = _context(browser, base)
    try:
        r = page.goto(base + path, wait_until="load")
        page.wait_for_timeout(300)
        problems = [] if r and r.status == 200 else [f"HTTP {r.status if r else 'no response'}"]
        problems += [f"JavaScript errors: {log['errors'][:3]}"] if log["errors"] else []
        problems += [f"requests to other hosts: {log['external'][:5]}"] if log["external"] else []
    finally:
        ctx.close()
    return {"problems": problems}


def release_check(profile: str = "production", root: Path | None = None, browser=None) -> dict:
    from .check import check
    root = root or C.PROFILES[profile]
    if not (root / "index.html").is_file():
        raise SystemExit(f"{root} has no build — run build-site.cmd {profile} first")
    out = {"profile": profile, "folder": root.name}
    out["manifest"] = manifest_problems(root, profile)
    static = check(profile) if root == C.PROFILES[profile] else {"errors": []}
    out["static_errors"] = static["errors"]
    out["browser"], out["details"] = browser_problems(root, browser)
    out["ok"] = not (out["manifest"] or out["static_errors"] or out["browser"])
    meta = C.DIST / "_build" / profile
    meta.mkdir(parents=True, exist_ok=True)
    (meta / "release-check.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["production", "staging"], default="production")
    a = ap.parse_args(argv)
    res = release_check(a.profile)
    n = len([k for k in res["details"] if not k.startswith("/")])
    print(f"[{a.profile}] {C.PROFILES[a.profile].relative_to(C.ROOT)}: manifest {len(res['manifest'])} problem(s), "
          f"static {len(res['static_errors'])} error(s), browser {len(res['browser'])} problem(s) in {n} report runs")
    for p in (res["manifest"] + res["static_errors"] + res["browser"])[:40]:
        print("  FAIL", p)
    print("  RELEASE CHECK " + ("PASSED" if res["ok"] else "FAILED"))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
