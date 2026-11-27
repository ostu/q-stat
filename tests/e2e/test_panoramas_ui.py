"""Playwright UI tests for «Google Street View: история моего вклада» (Stage 10a, historical profile)."""
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "panoramas"
SECTIONS = ["overview", "views", "uploads", "methodology"]


def open_pan(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/panoramas/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("main .qs-card", timeout=30000)
        if section != "methodology":
            page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"report not ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(400)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_clean(browser, base_url, section):
    page = open_pan(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [] and page._qs["external"] == []
        assert page.locator("img").count() == 0
        charts = page.locator("section.qs-card:has(.qs-chart)")
        for i in range(charts.count()):
            assert charts.nth(i).locator("[data-testid='source-label']").count() >= 1
        assert page._qs["load_s"] < 6
        assert page.locator("text=/географ|оборудован/i").count() == 0 or section == "methodology"   # no empty geography/technology sections
    finally:
        close(page)


def test_overview_kpis_carry_dates_and_rounding(browser, base_url):
    page = open_pan(browser, base_url)
    try:
        v = page.get_by_test_id("kpi-views").inner_text().replace(" ", " ")
        assert "67 800 000" in v and "≈" in v and "14.12.2022" in v and "округлением" in v
        assert "19.12.2023" not in v
        p = page.get_by_test_id("kpi-photo-views").inner_text()
        assert "12.12.2023" in p
        assert "762" in page.get_by_test_id("kpi-snapshots").inner_text()
        assert page.locator(".qs-tabs a").count() == 4
    finally:
        close(page)


def test_views_chart_has_no_daily_points_and_filters(browser, base_url):
    page = open_pan(browser, base_url, section="views")
    try:
        n = page.evaluate("""() => { const c = echarts.getInstanceByDom(document.querySelector("[data-testid='vw-1'] .qs-chart"));
            return c.getOption().series.filter((s) => s.type === 'scatter').reduce((a, s) => a + s.data.length, 0); }""")
        assert n == page.evaluate("window.__qstat.model.history.obs.Panoramas_views.length")
        page.get_by_test_id("f-counter").select_option("Photos_views")
        page.wait_for_timeout(300)
        assert "counter=Photos_views" in page.url
        page.get_by_test_id("f-period").select_option("2020-2023")
        page.wait_for_timeout(300)
        assert "period=2020-2023" in page.url
        rows = page.locator("[data-testid='yearly-table'] tbody tr").all_inner_texts()
        assert rows and all(r.split("\t")[0] in ("2020", "2021", "2022", "2023") for r in rows)
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_uploads_series_and_corrections(browser, base_url):
    page = open_pan(browser, base_url, section="uploads")
    try:
        assert page.locator("[data-testid='series-table'] tbody tr").count() == page.evaluate("window.__qstat.model.history.series.length")
        assert page.locator("[data-testid='corrections-table'] tbody tr").count() == 3
        assert "не обязательно удаление" in page.get_by_test_id("up-4").inner_text()
        page.get_by_test_id("f-period").select_option("2013-2016")
        page.wait_for_timeout(300)
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_methodology_errors_and_context(browser, base_url):
    page = open_pan(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 12
        txt = page.locator("main").inner_text()
        for must in ("31.03.2013", "09.08.2020", "Яндекс", "10b", "вручную"):
            assert must in txt, must
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_pan(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='views']").inner_text() == "View dynamics"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_pan(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_panoramas_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_pan(browser, base_url, section=s)
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    page = open_pan(browser, base_url, query="lang=en&theme=dark", section="views")
    page.wait_for_timeout(800)
    page.screenshot(path=str(SHOTS / "desktop-views-dark-en.png"), full_page=False)
    close(page)
    for s in ("overview", "uploads"):
        page = open_pan(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
