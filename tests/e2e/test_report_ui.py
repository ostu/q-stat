"""Playwright UI tests for the static COVID-19 report (Chromium, local server on 127.0.0.1)."""
import functools
import http.server
import json
import threading
import time
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright, expect

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
SHOTS = ROOT / "_docs" / "screenshots" / "coronavirus"
SECTIONS = ["overview", "compare", "waves", "mortality", "methodology"]
PERF = {}


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="session")
def base_url():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Quiet, directory=str(WEB)))
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


@pytest.fixture(scope="session")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


def open_page(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith("data:") and not r.url.startswith("blob:") else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/coronavirus/index.html?{query}#{section}", wait_until="domcontentloaded")
    failed = []
    page.on("requestfailed", lambda r: failed.append(f"{r.url} {r.failure}"))
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"report did not become ready: errors={errors} failed={failed} "
                             f"app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(400)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_without_errors_or_external_requests(browser, base_url, section):
    page = open_page(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page.locator("canvas").count() >= 1
        assert page._qs["errors"] == [], page._qs["errors"]
        assert page._qs["external"] == [], page._qs["external"]
        assert page.locator(".qs-period strong").inner_text().startswith("22.01.2020")
        PERF[section] = round(page._qs["load_s"], 2)
    finally:
        close(page)


def test_load_performance(browser, base_url):
    page = open_page(browser, base_url)
    try:
        timing = page.evaluate("""() => { const n = performance.getEntriesByType('navigation')[0];
            const r = performance.getEntriesByType('resource');
            return { dcl: n.domContentLoadedEventEnd, load: n.loadEventEnd, bytes: r.reduce((a, x) => a + (x.transferSize || x.decodedBodySize || 0), 0), n: r.length }; }""")
        ready = page._qs["load_s"]
        assert ready < 6.0, ready
        PERF["overview_ready_s"] = round(ready, 2)
        PERF["resources"] = timing
        (ROOT / "test-results").mkdir(exist_ok=True)
        (ROOT / "test-results" / "perf.json").write_text(json.dumps(PERF, indent=1))
    finally:
        close(page)


def test_kpi_values_and_jhu_end_note(browser, base_url):
    page = open_page(browser, base_url)
    try:
        assert "676,6" in page.get_by_test_id("kpi-0").inner_text()
        assert "6,88" in page.get_by_test_id("kpi-1").inner_text()
        note = page.get_by_test_id("jhu-end-note").inner_text()
        assert "не окончания пандемии" in note
    finally:
        close(page)


def test_language_switch(browser, base_url):
    page = open_page(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='overview']").inner_text() == "Overview"
        assert "lang=ru" not in page.url        # default language for this browser is omitted from the URL
        assert "not the end of the pandemic" in page.get_by_test_id("jhu-end-note").inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_theme_switch(browser, base_url):
    page = open_page(browser, base_url)
    try:
        assert page.evaluate("document.documentElement.dataset.theme") == "light"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert bg != "rgb(243, 245, 248)"
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_compare_filters_and_country_card(browser, base_url):
    page = open_page(browser, base_url, section="compare")
    try:
        rows_all = page.locator("[data-testid='country-table'] tbody tr").count()
        assert rows_all == 196
        page.get_by_test_id("region-select").select_option("Europe")
        page.wait_for_timeout(500)
        rows_eu = page.locator("[data-testid='country-table'] tbody tr").count()
        assert 30 < rows_eu < rows_all and "region=Europe" in page.url
        page.get_by_test_id("metric-select").select_option("cases_pk_w")
        page.wait_for_timeout(500)
        assert "metric=cases_pk_w" in page.url
        assert "последняя полная неделя" in page.get_by_test_id("compare-week-note").inner_text()
        page.get_by_test_id("week-range").fill("60")
        page.get_by_test_id("week-range").dispatch_event("change")
        page.wait_for_timeout(500)
        assert "week=60" in page.url
        page.get_by_test_id("pop-toggle").uncheck()
        page.wait_for_timeout(400)
        assert "pop=0" in page.url
        page.locator("[data-testid='country-table'] tbody tr").first.click()
        card = page.get_by_test_id("country-card")
        expect(card).to_be_visible()
        assert "card=" in page.url
        page.keyboard.press("Escape")
        expect(card).to_have_count(0)
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_waves_and_mortality_controls(browser, base_url):
    page = open_page(browser, base_url, section="waves")
    try:
        page.get_by_test_id("sort-select").select_option("peak")
        page.wait_for_timeout(500)
        page.get_by_test_id("peaks-toggle").uncheck()
        page.wait_for_timeout(500)
        assert "sort=peak" in page.url and "peaks=0" in page.url
        page.goto(page.url.split("#")[0] + "#mortality")
        page.wait_for_timeout(800)
        page.get_by_test_id("excess-select").select_option("USA")
        page.wait_for_timeout(500)
        page.get_by_test_id("lags-toggle").check()
        page.wait_for_timeout(500)
        assert "exc=USA" in page.url and "lags=1" in page.url
        assert "IFR" in page.get_by_test_id("mortality-definitions").inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_page(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for theme in ("light",):
        for s in SECTIONS:
            page = open_page(browser, base_url, query=f"lang=ru&theme={theme}", section=s)
            page.wait_for_timeout(600)
            page.screenshot(path=str(SHOTS / f"desktop-{s}-{theme}.png"), full_page=True)
            close(page)
    page = open_page(browser, base_url, query="lang=en&theme=dark", section="overview")
    page.screenshot(path=str(SHOTS / "desktop-overview-dark-en.png"), full_page=False)
    close(page)
    page = open_page(browser, base_url, query="lang=ru&theme=light&card=RUS", section="compare")
    page.wait_for_timeout(600)
    page.screenshot(path=str(SHOTS / "desktop-country-card.png"), full_page=False)
    close(page)
    for s in ("overview", "compare", "waves", "mortality"):
        page = open_page(browser, base_url, query="lang=ru&theme=light", section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
    page = open_page(browser, base_url, query="lang=ru&theme=dark&card=BRA", section="overview", viewport=(390, 844), mobile=True)
    page.wait_for_timeout(600)
    page.screenshot(path=str(SHOTS / "mobile-country-card-dark.png"), full_page=False)
    close(page)


def test_annotation_lines_static_during_play(browser, base_url):
    """Annotation markLines (WHO pandemic, JHU recovered stop, end of JHU) must not re-animate on week changes."""
    page = open_page(browser, base_url)
    try:
        js_state = """() => { const el = document.querySelector("[data-testid='go-2'] .qs-chart");
            const c = echarts.getInstanceByDom(el); const m = c.getOption().series[0].markLine; const ml = Array.isArray(m) ? m[0] : m;
            return { id: c.id, animation: ml.animation, lines: ml.data.map((d) => d.xAxis) }; }"""
        before = page.evaluate(js_state)
        assert before["animation"] is False and len(before["lines"]) == 3
        page.locator("button[aria-label='Воспроизвести по неделям']").first.click()
        page.wait_for_timeout(1200)
        during = page.evaluate(js_state)
        page.locator("button[aria-label='Воспроизвести по неделям']").first.click()   # pause
        assert "week=" in page.url
        assert during["id"] == before["id"], "chart instance was re-created"
        assert during["animation"] is False
        assert during["lines"][:3] == before["lines"], "annotation lines moved"
        assert len(during["lines"]) == 4                     # + selected week marker
        assert page._qs["errors"] == []
    finally:
        close(page)
