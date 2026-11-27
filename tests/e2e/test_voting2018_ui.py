"""Playwright UI tests for «Выборы губернатора Приморья 2018: три дня голосования в цифрах» (Stage 12)."""
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "voting2018"
SECTIONS = ["overview", "territories", "turnout", "candidates", "statistics", "methodology"]


def open_v(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/voting2018/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("main .qs-card", timeout=30000)
        if section not in ("methodology",):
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
    page = open_v(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [] and page._qs["external"] == []
        assert page.locator("img").count() == 0
        charts = page.locator("section.qs-card:has(.qs-chart)")
        for i in range(charts.count()):
            assert charts.nth(i).locator("[data-testid='source-label']").count() >= 1
        assert page._qs["load_s"] < 8
    finally:
        close(page)


def test_overview_three_days_status_and_denominator(browser, base_url):
    page = open_v(browser, base_url)
    try:
        assert "1 465 538" in txt(page, "day-first") and "30,24" in txt(page, "day-first")
        r = txt(page, "day-runoff")
        assert "1 442 328" in r and "35,43" in r and "49,55" in r and "48,06" in r and "недействительными" in r
        assert "61,88" in txt(page, "day-repeat")
        assert "13 УИК" in txt(page, "ov-annulled")
        assert page.locator("[data-testid='recon-table'] tbody tr").count() >= 20 and "✗" not in txt(page, "recon-table")
        page.get_by_test_id("f-denom").select_option("valid")
        page.wait_for_timeout(300)
        assert "denom=valid" in page.url and "50,77" in txt(page, "day-runoff")      # shares follow the chosen denominator
    finally:
        close(page)


def test_overview_denominator_changes_shares(browser, base_url):
    page = open_v(browser, base_url, query="lang=ru&theme=light&denom=valid")
    try:
        r = txt(page, "day-runoff")
        assert "50,77" in r and "49,23" in r
    finally:
        close(page)


def test_territories_tables_and_geo_completeness(browser, base_url):
    page = open_v(browser, base_url, section="territories", query="lang=ru&theme=light&day=1")
    try:
        assert page.locator("[data-testid='tik-table'] tbody tr").count() == 38
        t = txt(page, "tik-table")
        for d in ("Ленинский", "Первомайский", "Первореченский", "Советский", "Фрунзенский"):
            assert d in t
        assert "1 294" in txt(page, "kpi-coord-verified") and "238" in txt(page, "kpi-coord-none")
        page.get_by_test_id("f-tik").select_option(label="Арсеньев")
        page.wait_for_timeout(300)
        assert page.locator("[data-testid='uik-table'] tbody tr").count() == 23 and "tik=" in page.url
        page.get_by_test_id("f-tmetric").select_option("margin")
        page.wait_for_timeout(300)
        assert "tmetric=margin" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_turnout_weights_and_filters(browser, base_url):
    page = open_v(browser, base_url, section="turnout", query="lang=ru&theme=light&day=1")
    try:
        assert "35,43" in txt(page, "kpi-turnout")
        assert "47,03" in txt(page, "kpi-unweighted")                          # mean of % shown only as a contrast
        page.locator(".qs-toggle button[data-value='uik']").first.click()
        page.wait_for_timeout(300)
        assert "weight=uik" in page.url
        page.get_by_test_id("f-special").select_option("excl")
        page.wait_for_timeout(300)
        assert "special=excl" in page.url and "0" == txt(page, "kpi-special").split("\n")[1].strip()
        page.get_by_test_id("f-size").select_option("<100")
        page.wait_for_timeout(300)
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_candidates_three_denominators_and_repeat_note(browser, base_url):
    page = open_v(browser, base_url, section="candidates", query="lang=ru&theme=light&day=1")
    try:
        t = txt(page, "abs-table")
        assert "253 200" in t and "245 550" in t and "49,55" in t and "50,77" in t and "17,55" in t
        assert page.get_by_test_id("ca-scatter").count() == 1
        assert page.get_by_test_id("ca-runoff-note").count() == 1
    finally:
        close(page)
    page = open_v(browser, base_url, section="candidates", query="lang=ru&theme=light&day=2")
    try:
        assert page.get_by_test_id("ca-repeat-note").count() == 1 and page.get_by_test_id("ca-scatter").count() == 0
        assert "61,88" in txt(page, "abs-table")
    finally:
        close(page)


def test_statistics_sensitivity_and_neutrality(browser, base_url):
    page = open_v(browser, base_url, section="statistics", query="lang=ru&theme=light&day=1")
    try:
        assert page.locator("[data-testid='sensitivity-table'] tbody tr").count() == 8
        off = txt(page, "sc-official")
        assert "49,55" in off and "48,06" in off                                   # official results always visible
        assert "46,82" in txt(page, "sc-2018") and "51,41" in txt(page, "sc-2018")
        assert "не исправленный" in txt(page, "sc-intro")
        assert page.locator("[data-testid='ip-table'] tbody tr").count() >= 10
        assert page.locator("[data-testid='alt-explanations']").count() >= 4
        main = page.locator("main").inner_text()
        assert "Без сомнительных" not in main
        page.get_by_test_id("f-scen").select_option("k3")
        page.wait_for_timeout(300)
        assert "scen=k3" in page.url
        page.get_by_test_id("f-imodel").select_option("tik")
        page.wait_for_timeout(300)
        assert "imodel=tik" in page.url and page._qs["errors"] == []
    finally:
        close(page)


def test_methodology_errors_and_legal(browser, base_url):
    page = open_v(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 14
        t = page.locator("main").inner_text()
        for must in ("20.09.2018", "18.09.2018", "19.09.2018", "16.12.2018", "1259", "Блокер публикации", "Mapbox", "Natural Earth", "OpenStreetMap"):
            assert must in t, must
        assert page.locator("[data-testid='sources-table'] tbody tr").count() >= 80
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_v(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='statistics']").inner_text() == "Statistical distributions"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(300)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark" and page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_v(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_voting2018_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_v(browser, base_url, section=s, query="lang=ru&theme=light&day=1")
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    for s in ("overview", "statistics"):
        page = open_v(browser, base_url, query="lang=en&theme=dark&day=1", section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-dark-en.png"), full_page=False)
        close(page)
    for s in ("overview", "turnout", "statistics"):
        page = open_v(browser, base_url, section=s, viewport=(390, 844), mobile=True, query="lang=ru&theme=light&day=1")
        page.wait_for_timeout(600)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
