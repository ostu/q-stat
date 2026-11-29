"""Stage 21a, S20-06: browser smoke test of the CS2 report — the static check and the browser must agree.

For every CS2 variant that can be built here (local: the pinned full build; production copies: the public
candidates teams-pseudonymized / aggregated, built in an isolated copy with the policy switched only there), the
page is opened in Chromium: ECharts is fetched from the shared address with 200, is the shared version, charts are
drawn on a canvas of non-zero size in several sections, there are no errors and no requests to other hosts, and
cs2.verify_integrated() of the same folder is empty. The negative case shows a page that passed the Stage 20e
substring rule: the browser does not get ECharts and the parsed check reports it."""
from __future__ import annotations

import hashlib
import json
import threading

import pytest

from src.site import cs2
from src.site.build import build
from src.site.serve import make_server
from test_stage20c import iso  # noqa: F401  (iso is a fixture)

pytestmark = pytest.mark.e2e
READY = "body[data-ready='1']"
VARIANTS = [("local", None)] + [("production", v) for v in cs2.PUBLIC_VARIANTS]


def _serve(root):
    srv = make_server(root)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _profile(iso, profile, variant):
    if profile == "production":
        iso.policy(lambda d: d["reports"]["cs2-tournament"].update(mode="full", variant=variant))
    build(profile)
    return iso.out(profile)


def _open(browser, base, path):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    errors, external, echarts = [], [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    page.on("response", lambda r: echarts.append((r.url, r.status)) if "echarts" in r.url else None)
    page.goto(base + path)
    return ctx, page, errors, external, echarts


@pytest.mark.parametrize("profile,variant", VARIANTS, ids=[f"{p}-{v or 'full'}" for p, v in VARIANTS])
def test_cs2_echarts_smoke(browser, iso, profile, variant):
    if not cs2.available(variant):
        pytest.skip(f"pinned CS2 build {variant or 'full'} not present")
    root = _profile(iso, profile, variant)
    d = root / "reports" / "cs2-tournament"
    assert cs2.verify_integrated(d, root, expected_variant=variant) == []
    srv, base = _serve(root)
    try:
        ctx, page, errors, external, echarts = _open(browser, base, "/reports/cs2-tournament/?lang=ru")
        try:
            page.wait_for_selector(READY, state="attached", timeout=30000)
            assert echarts == [(base + "/assets/vendor/echarts/echarts.min.js", 200)]
            assert page.evaluate("typeof echarts === 'object' && echarts.version") == "6.1.0"
            sections = page.evaluate("""() => [...new Set([...document.querySelectorAll('a[href^="#"]')]
                                         .map(a => a.getAttribute('href').slice(1)).filter(Boolean))]""")
            sections = [s for s in sections if page.locator(f"[data-section-link='{s}'], a[href='#{s}']").count()]
            assert "overview" in sections, sections
            drawn = 0
            for sec in sections:
                page.goto(base + f"/reports/cs2-tournament/?lang=ru#{sec}")
                page.wait_for_selector(f"main[data-section='{sec}']", timeout=30000)
                page.wait_for_timeout(300)
                n = page.evaluate("""() => [...document.querySelectorAll('main canvas')]
                                     .filter(c => c.width > 0 && c.height > 0).length""")
                inst = page.evaluate("""() => [...document.querySelectorAll('main [_echarts_instance_]')]
                                        .filter(e => echarts.getInstanceByDom(e)).length""")
                drawn += min(n, inst)
            assert drawn > 0, "no ECharts chart drawn in any section"
            assert errors == [] and external == []
        finally:
            ctx.close()
    finally:
        srv.shutdown()


@pytest.mark.skipif(not cs2.available(), reason="pinned CS2 build not present")
def test_cs2_page_that_passed_the_substring_rule_really_has_no_echarts(browser, iso):
    root = _profile(iso, "local", None)
    d = root / "reports" / "cs2-tournament"
    page_file = d / "index.html"
    tag = f'<script src="{cs2.ECHARTS_SRC}"></script>'
    page_file.write_text(page_file.read_text(encoding="utf-8").replace(tag, f"<!-- {tag} -->", 1), encoding="utf-8")
    m = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["index.html"] = hashlib.sha256(page_file.read_bytes()).hexdigest()
    (d / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    html = page_file.read_text(encoding="utf-8")
    assert tag in html and 'src="vendor/' not in html                      # the Stage 20e rule was satisfied
    assert any("does not load ECharts from the trusted shared address" in p for p in cs2.verify_integrated(d))
    srv, base = _serve(root)
    try:
        ctx, page, errors, external, echarts = _open(browser, base, "/reports/cs2-tournament/?lang=ru")
        try:
            page.wait_for_timeout(1500)
            assert echarts == [] and page.evaluate("typeof echarts") == "undefined"
            assert page.evaluate("document.querySelectorAll('main [_echarts_instance_], main canvas').length") == 0
        finally:
            ctx.close()
    finally:
        srv.shutdown()
