"""Playwright UI tests for the static DTP report (Chromium, local server on 127.0.0.1)."""
import json
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "dtp"
SECTIONS = ["overview", "regions", "geography", "time", "types", "methodology"]
PERF = {}


def open_dtp(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/dtp/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"DTP report did not become ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(500)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


def wait(page, ms=500):
    page.wait_for_timeout(ms)


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_clean_with_source_labels(browser, base_url, section):
    page = open_dtp(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [], page._qs["errors"]
        assert page._qs["external"] == [], page._qs["external"]
        assert page.locator(".qs-period strong").inner_text() == "2015–2025"
        # every chart card states its source and period
        charts = page.locator("section.qs-card:has(.qs-chart)")
        n = charts.count()
        assert n >= 1
        for i in range(n):
            assert charts.nth(i).locator("[data-testid='source-label']").count() >= 1, charts.nth(i).inner_text()[:80]
        PERF[section] = round(page._qs["load_s"], 2)
    finally:
        close(page)


def test_load_performance(browser, base_url):
    page = open_dtp(browser, base_url)
    try:
        res = page.evaluate("""() => { const r = performance.getEntriesByType('resource');
            return { bytes: r.reduce((a, x) => a + (x.decodedBodySize || 0), 0), n: r.length }; }""")
        assert page._qs["load_s"] < 6.0, page._qs["load_s"]
        assert res["bytes"] < 4_000_000, res
        PERF["overview_ready_s"] = round(page._qs["load_s"], 2)
        PERF["resources"] = res
        (ROOT / "test-results").mkdir(exist_ok=True)
        (ROOT / "test-results" / "perf_dtp.json").write_text(json.dumps(PERF, indent=1))
    finally:
        close(page)


def test_overview_kpis_are_official_mvd(browser, base_url):
    page = open_dtp(browser, base_url)
    try:
        assert "127 994" in page.get_by_test_id("kpi-crashes").inner_text().replace(" ", " ")
        assert "13 928" in page.get_by_test_id("kpi-killed").inner_text().replace(" ", " ")
        assert "Крымский" in page.locator("[data-testid='ov-1']").inner_text()
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_dtp(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        wait(page)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='types']").inner_text() == "Crash types and road users"
        assert "Source: MVD" in page.locator("[data-testid='ov-1'] [data-testid='source-label']").inner_text()
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        wait(page)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") != "rgb(243, 245, 248)"
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_regions_filters_table_and_card(browser, base_url):
    page = open_dtp(browser, base_url, section="regions")
    try:
        rows = page.locator("[data-testid='region-table'] tbody tr")
        assert rows.count() == 85
        page.get_by_test_id("fd-select").select_option(index=1)
        wait(page)
        assert 0 < rows.count() < 85 and "fd=" in page.url
        page.get_by_test_id("fd-select").select_option("all")
        page.locator(".qs-toggle button[data-value='full']").click()
        wait(page)
        assert rows.count() == 86 and "mode=full" in page.url       # Sirius separately (MVD unit since 2021)
        page.get_by_test_id("metric-select").select_option("killed_per_10k_vehicles")
        page.get_by_test_id("year-select").select_option("2019")
        wait(page)
        assert "metric=killed_per_10k_vehicles" in page.url and "year=2019" in page.url
        page.get_by_test_id("avg3-toggle").check()
        wait(page)
        assert "avg3=1" in page.url
        rows.first.click()
        card = page.get_by_test_id("region-card-drawer")
        expect(card).to_be_visible()
        assert "card=" in page.url
        assert card.locator("[data-testid='source-label']").count() >= 3
        page.keyboard.press("Escape")
        expect(card).to_have_count(0)
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_region_card_for_unit_without_mvd_and_unknown_id(browser, base_url):
    page = open_dtp(browser, base_url, query="lang=ru&theme=light&card=SRC-1123")
    try:
        card = page.get_by_test_id("region-card-drawer")
        expect(card).to_be_visible()
        assert "нет в итогах МВД" in card.inner_text()
        page.keyboard.press("Escape")
        page.goto(page.url.split("?")[0] + "?lang=ru&card=NOPE#overview")
        page.wait_for_selector("body[data-ready='1']", state="attached")
        wait(page)
        assert page.get_by_test_id("region-card-drawer").count() == 0
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_empty_selection_trends(browser, base_url):
    page = open_dtp(browser, base_url, query="lang=ru&theme=light&sel=", section="regions")
    try:
        assert page.locator("[data-testid='rg-4'] canvas").count() >= 1
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_geography_controls(browser, base_url):
    page = open_dtp(browser, base_url, section="geography")
    try:
        page.locator(".qs-toggle button[data-value='fatal']").click()
        wait(page)
        assert "layer=fatal" in page.url
        page.get_by_test_id("grid-year").select_option("2015")
        wait(page)
        assert "gyear=2015" in page.url and "layer=fatal" not in page.url   # yearly values exist only for all crashes
        page.get_by_test_id("grid-region").select_option("RU-MOW")
        wait(page)
        assert "greg=RU-MOW" in page.url
        assert "10" in page.locator("[data-testid='ge-1'] .qs-card__note").inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_time_and_types_region_profiles(browser, base_url):
    page = open_dtp(browser, base_url, section="time")
    try:
        assert page.locator("[data-testid='tm-1'] canvas").count() >= 1
        page.locator(".qs-toggle button[data-value='0']").click()
        wait(page)
        assert "share=0" in page.url
        page.get_by_test_id("time-year").select_option("2015")
        wait(page)
        page.get_by_test_id("time-region").select_option("RU-TA")
        wait(page)
        assert page.locator("[data-testid='tm-r1'] canvas").count() >= 1
        assert page.get_by_test_id("time-year").count() == 0           # no region × year combinations
        page.goto(page.url.split("#")[0] + "#types")
        wait(page, 800)
        assert page.locator("[data-testid='ty-1'] canvas").count() >= 1
        assert page.locator("[data-testid='ty-3']").count() == 0         # national-only panels hidden for a region
        page.get_by_test_id("types-region").select_option("")
        wait(page)
        assert page.locator("[data-testid='ty-6'] canvas").count() >= 1
        assert "риск" in page.locator(".qs-info").first.inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_methodology_content(browser, base_url):
    page = open_dtp(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 13
        assert page.locator("[data-testid='sources-table'] tbody tr").count() >= 13
        assert page.get_by_test_id("status-counts").inner_text().strip() != ""
        assert page.locator("[data-testid='hist-table'] tbody tr").count() == 3
        assert page.locator("[data-testid='anomalies-table'] tbody tr").count() >= 1
        page.get_by_test_id("rec-year").select_option("2015")
        wait(page)
        assert "ryear=2015" in page.url
        assert page.locator("[data-testid='rec-regional'] tbody tr").count() >= 85
        text = page.locator("main").inner_text()
        for must in ("10.10.2018", "25.10.2018", "10.05.2016", "Natural Earth", "HTTP"):
            assert must in text, must
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_dtp(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_dtp_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_dtp(browser, base_url, section=s)
        wait(page, 900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    page = open_dtp(browser, base_url, query="lang=ru&theme=light&card=RU-TA", section="regions")
    wait(page, 900)
    page.screenshot(path=str(SHOTS / "desktop-region-card.png"), full_page=False)
    close(page)
    page = open_dtp(browser, base_url, query="lang=en&theme=dark", section="geography")
    wait(page, 900)
    page.screenshot(path=str(SHOTS / "desktop-geography-dark-en.png"), full_page=False)
    close(page)
    for s in ("overview", "regions", "time"):
        page = open_dtp(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        wait(page, 700)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
    page = open_dtp(browser, base_url, query="lang=ru&theme=dark&card=RU-KDA", section="overview", viewport=(390, 844), mobile=True)
    wait(page, 700)
    page.screenshot(path=str(SHOTS / "mobile-region-card-dark.png"), full_page=False)
    close(page)
