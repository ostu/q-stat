"""Playwright UI tests for «Отходы России: региональная статистика и инфраструктура переработки» (Stage 16)."""
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "wasteRussia"
SECTIONS = ["overview", "geography", "dynamics", "tko", "handling", "fkko", "infrastructure", "history", "methodology"]
NO_CHART = ("history", "methodology")
LABELS = ("Период", "Источник", "Единица", "Категория", "Ограничение")


def open_w(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/wasteRussia/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("main .qs-card", timeout=30000)
        if section not in NO_CHART:
            page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"report not ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(500)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


def txt(page, testid):
    return page.get_by_test_id(testid).first.inner_text().replace(" ", " ").replace(" ", " ")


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
            for lbl in LABELS:
                assert lbl in m, (section, i, lbl)
        body = page.locator("main").inner_text()
        assert "undefined" not in body and "NaN" not in body and "Infinity" not in body
        assert page._qs["load_s"] < 10
    finally:
        close(page)


def test_overview_kpis_and_rules(browser, base_url):
    page = open_w(browser, base_url)
    try:
        assert "млрд т" in txt(page, "kpi-gen")
        assert "Кемеровская" in txt(page, "kpi-top5")
        assert "итог РФ*" in txt(page, "kpi-tko").lower() or "итог рф*" in txt(page, "kpi-tko").lower()
        r = txt(page, "ov-rules")
        assert "не суммируются" in r and "не ноль" in r
        assert "85 субъектов" in txt(page, "ov-intro")
    finally:
        close(page)


def test_geography_filters_and_table(browser, base_url):
    page = open_w(browser, base_url, section="geography")
    try:
        assert page.locator("[data-testid='geo-table'] tbody tr").count() == 85
        page.get_by_test_id("f-year").select_option("2021")
        page.wait_for_timeout(300)
        page.get_by_test_id("f-gmetric").select_option("stock_end")
        page.wait_for_timeout(300)
        page.locator(".qs-toggle button[data-value='20']").first.click()
        page.wait_for_timeout(300)
        assert "year=2021" in page.url and "gmetric=stock_end" in page.url and "topn=20" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_dynamics_subject_and_gaps(browser, base_url):
    page = open_w(browser, base_url, section="dynamics")
    try:
        page.get_by_test_id("f-subject").select_option("RU-PRI")
        page.wait_for_timeout(400)
        assert "subject=RU-PRI" in page.url and "Приморский край" in txt(page, "dy-subject")
        assert page.locator("[data-testid='continuity-table'] tbody tr").count() == 6
        page.get_by_test_id("f-dmetric").select_option("stock_end")
        page.wait_for_timeout(300)
        assert "dmetric=stock_end" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_tko_totals_apart_2019_and_missing(browser, base_url):
    page = open_w(browser, base_url, section="tko")
    try:
        assert "Итог РФ*" in txt(page, "kpi-tk-total") and "Сумма 85 субъектов" in txt(page, "kpi-tk-sum")
        assert page.locator("[data-testid='tko-table'] tbody tr").count() == 85
        page.locator(".qs-toggle button[data-value='processing']").first.click()
        page.wait_for_timeout(300)
        assert "tview=processing" in page.url
    finally:
        close(page)
    page = open_w(browser, base_url, section="tko", query="lang=ru&theme=light&tyear=2019")
    try:
        assert page.get_by_test_id("tk-2019").count() == 1 and page.get_by_test_id("tk-scatter").count() == 0
    finally:
        close(page)
    page = open_w(browser, base_url, section="tko", query="lang=ru&theme=light&tyear=2020")
    try:
        assert "Дагестан" in txt(page, "tk-missing")
    finally:
        close(page)


def test_handling_table_and_identity(browser, base_url):
    page = open_w(browser, base_url, section="handling")
    try:
        assert page.locator("[data-testid='handling-table'] tbody tr").count() == 85
        assert "85 из 85" in txt(page, "hd-table-card")
        page.get_by_test_id("f-hyear").select_option("2019")
        page.wait_for_timeout(300)
        assert "hyear=2019" in page.url and "2019" in txt(page, "hd-table-card")
    finally:
        close(page)


def test_fkko_scale_year_and_tables(browser, base_url):
    page = open_w(browser, base_url, section="fkko")
    try:
        assert page.locator("[data-testid='fkko-top'] tbody tr").count() == 25
        assert "Россия в целом" in txt(page, "fk-intro")
        page.locator(".qs-toggle button[data-value='linear']").first.click()
        page.wait_for_timeout(300)
        page.get_by_test_id("f-fyear").select_option("2019")
        page.wait_for_timeout(300)
        assert "fscale=linear" in page.url and "fyear=2019" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_infrastructure_filters_and_attribution(browser, base_url):
    page = open_w(browser, base_url, section="infrastructure")
    try:
        assert "OpenStreetMap" in txt(page, "osm-attribution")
        assert page.locator("[data-testid='osm-table'] tbody tr").count() == 85
        page.get_by_test_id("f-ocat").select_option("centre")
        page.wait_for_timeout(300)
        page.get_by_test_id("f-omat").select_option("batteries")
        page.wait_for_timeout(300)
        page.get_by_test_id("f-oreg").select_option("RU-MOW")
        page.wait_for_timeout(400)
        assert "ocat=centre" in page.url and "omat=batteries" in page.url and "oreg=RU-MOW" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_history_and_methodology(browser, base_url):
    page = open_w(browser, base_url, section="history")
    try:
        t = page.locator("main").inner_text()
        for must in ("«Экосеть»", "«Путёвка»", "Владивосток", "Казан", "27–29.09.2019", "командная работа"):
            assert must in t, must
    finally:
        close(page)
    page = open_w(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 15
        assert page.locator("[data-testid='sources-table'] tbody tr").count() >= 21
        assert page.locator("[data-testid='checks-table'] tbody tr").count() == 7
        t = page.locator("main").inner_text()
        for must in ("ODbL", "1259", "Статистическая отчётность", "29.11.2026", "Natural Earth"):
            assert must in t, must
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_w(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='infrastructure']").inner_text() == "Collection infrastructure"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark" and page._qs["errors"] == []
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
def test_waste_russia_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_w(browser, base_url, section=s)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    for s in ("overview", "infrastructure"):
        page = open_w(browser, base_url, query="lang=en&theme=dark", section=s)
        page.wait_for_timeout(1200)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-dark-en.png"), full_page=False)
        close(page)
    for s in ("overview", "geography", "infrastructure"):
        page = open_w(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
