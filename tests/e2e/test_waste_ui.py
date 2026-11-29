"""Playwright UI tests for «Отходы Приморья: исторические данные и современная статистика» (Stage 14)."""
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "waste"
SECTIONS = ["overview", "tko", "balance", "structure", "infrastructure", "modern", "methodology"]
NO_CHART = ("overview", "methodology")


def open_w(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/waste/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("main .qs-card", timeout=30000)
        if section not in NO_CHART:
            page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"report not ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(400)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


def txt(page, testid):
    return page.get_by_test_id(testid).inner_text().replace(" ", " ").replace(" ", " ")


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_clean(browser, base_url, section):
    page = open_w(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [] and page._qs["external"] == []
        assert page.locator("img").count() == 0
        charts = page.locator("section.qs-card:has(.qs-chart)")
        for i in range(charts.count()):
            meta = charts.nth(i).locator("[data-testid='chart-meta']")
            assert meta.count() == 1, i
            m = meta.inner_text()
            for lbl in ("Период", "Источник", "Единица", "Категория"):
                assert lbl in m, (i, lbl)
        body = page.locator("main").inner_text()
        assert "undefined" not in body and "NaN" not in body
        assert page._qs["load_s"] < 8
    finally:
        close(page)


def test_overview_kpis_and_no_splice(browser, base_url):
    page = open_w(browser, base_url)
    try:
        assert "747,0" in txt(page, "kpi-tko")
        assert "127" in txt(page, "kpi-objects")
        assert "2025" in txt(page, "kpi-mgen")
        assert "не склеиваются" in txt(page, "ov-nosplice") and "1 101,5" in txt(page, "ov-nosplice")
        assert page.locator("[data-testid='ov-cmp-table'] tbody tr").count() == 8
        assert "«Путёвка»" in txt(page, "ov-project")
    finally:
        close(page)


def test_tko_unverified_population_and_sort(browser, base_url):
    page = open_w(browser, base_url, section="tko")
    try:
        assert page.locator("[data-testid='tko-rows'] tbody tr").count() == 34
        assert "780,5" in txt(page, "kpi-tko-table")
        assert page.locator("[data-testid='pop-table'] tbody tr").count() >= 30
        page.locator(".qs-toggle button[data-value='name']").first.click()
        page.wait_for_timeout(300)
        assert "tsort=name" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_balance_checks_and_no_sankey(browser, base_url):
    page = open_w(browser, base_url, section="balance")
    try:
        assert page.locator("[data-testid='balance-table'] tbody tr").count() == 3
        c = txt(page, "balance-continuity")
        assert "20,37" in c and "65,01" in c
        assert "Sankey" in txt(page, "bal-nosankey")
        assert page.locator("[data-testid='balance-shares']").count() == 1
    finally:
        close(page)


def test_structure_scale_and_measure(browser, base_url):
    page = open_w(browser, base_url, section="structure")
    try:
        assert page.locator("[data-testid='class-table'] tbody tr").count() == 6        # 5 classes + total
        assert page.locator("[data-testid='top-fkko'] tbody tr").count() == 25
        page.locator(".qs-toggle button[data-value='linear']").first.click()
        page.wait_for_timeout(300)
        page.locator(".qs-toggle button[data-value='stock_start']").first.click()
        page.wait_for_timeout(300)
        assert "hscale=linear" in page.url and "hmeasure=stock_start" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_infrastructure_filter_and_ambiguous(browser, base_url):
    page = open_w(browser, base_url, section="infrastructure")
    try:
        assert page.locator("[data-testid='ambiguous-table'] tbody tr").count() == 23
        assert "389,7" in txt(page, "kpi-inf-area")
        assert "неофициальн" in txt(page, "inf-map")
        page.get_by_test_id("f-kind").select_option("хвостохранилище")
        page.wait_for_timeout(300)
        assert "ikind=" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_modern_2022_and_files(browser, base_url):
    page = open_w(browser, base_url, section="modern")
    try:
        t22 = txt(page, "md-2022")
        assert "1 101,5" in t22 and "наблюдаемое изменение" in t22 and "учётный перевод" not in t22          # WS-13
        assert page.locator("[data-testid='modern-table'] tbody tr").count() == 7
        assert page.locator("[data-testid='rpn-files'] tbody tr").count() == 7
        assert page.locator("[data-testid='modern-continuity'] tbody tr").count() == 6
        page.locator(".qs-toggle button[data-value='placed_burial']").first.click()
        page.wait_for_timeout(300)
        assert "mflow=placed_burial" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_methodology_errors_rights_comparability(browser, base_url):
    page = open_w(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 14
        assert page.locator("[data-testid='comparability-table'] tbody tr").count() == 8
        assert page.locator("[data-testid='provenance-table'] tbody tr").count() == 8
        t = page.locator("main").inner_text()
        for must in ("29.11.2026", "1259", "Natural Earth", "«Путёвка»", "q-stat-ru/waste", "data.csv"):
            assert must in t, must
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_w(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='modern']").inner_text() == "Recent statistics 2019–2025"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark" and page._qs["errors"] == []
    finally:
        close(page)
    page = open_w(browser, base_url, section="methodology", query="lang=en&theme=dark")
    try:
        t = page.locator("main").inner_text()
        assert "Project history" in t and "граф" not in t and "среднее" not in t
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_w(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_waste_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_w(browser, base_url, section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    for s in ("overview", "modern"):
        page = open_w(browser, base_url, query="lang=en&theme=dark", section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-dark-en.png"), full_page=False)
        close(page)
    for s in ("overview", "balance", "infrastructure"):
        page = open_w(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
