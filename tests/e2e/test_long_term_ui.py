"""Playwright UI tests for «Долгострои Владивостока: семь лет спустя» (Chromium, local server on 127.0.0.1)."""
import time
from pathlib import Path

import pytest
from playwright.sync_api import expect

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "long-term"
SECTIONS = ["overview", "map", "timeline", "developers", "methodology"]


def open_ltc(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/long-term/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        page.wait_for_selector("main .qs-card", timeout=30000)
        if section != "methodology":
            page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"report not ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(500)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_clean(browser, base_url, section):
    page = open_ltc(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [], page._qs["errors"]
        assert page._qs["external"] == [], page._qs["external"]
        assert page.locator("img").count() == 0                       # no third-party photos
        charts = page.locator("section.qs-card:has(.qs-chart)")
        for i in range(charts.count()):
            assert charts.nth(i).locator("[data-testid='source-label']").count() >= 1
        assert page._qs["load_s"] < 6
    finally:
        close(page)


def test_overview_denominator_and_statuses(browser, base_url):
    page = open_ltc(browser, base_url)
    try:
        model = page.evaluate("window.__qstat.model.meta")
        total = sum(model["status_counts"].values())
        assert total == 31
        assert page.get_by_test_id("kpi-cohort").inner_text().split("\n")[1].strip() == "31"
        assert "из 31" in page.get_by_test_id("kpi-unknown").inner_text()
        assert "n = 31" in page.get_by_test_id("ov-dist").inner_text()
    finally:
        close(page)


def test_map_points_filters_and_card(browser, base_url):
    page = open_ltc(browser, base_url, section="map")
    try:
        n = page.evaluate("""() => { const c = echarts.getInstanceByDom(document.querySelector("[data-testid='map-1'] .qs-chart"));
            return c.getOption().series.find((s) => s.id === 'houses').data.length; }""")
        assert n == 31
        assert "OpenStreetMap" in page.evaluate("""() => JSON.stringify(echarts.getInstanceByDom(document.querySelector("[data-testid='map-1'] .qs-chart")).getOption().graphic)""")
        rows = page.locator("[data-testid='objects-table'] tbody tr")
        assert rows.count() == 31
        page.get_by_test_id("f-status").select_option("commissioned")
        page.wait_for_timeout(400)
        k = page.evaluate("window.__qstat.model.meta.status_counts.commissioned")
        assert rows.count() == k and "status=commissioned" in page.url
        page.get_by_test_id("f-dev").select_option("cooperative")          # no commissioned cooperative → empty selection
        page.wait_for_timeout(400)
        assert page.get_by_test_id("empty-selection").count() == 2 or page.get_by_test_id("empty-selection").count() == 1
        assert page._qs["errors"] == []
        page.get_by_test_id("f-status").select_option("all")
        page.get_by_test_id("f-dev").select_option("all")
        page.wait_for_timeout(400)
        page.locator("[data-testid='objects-table'] tbody tr[data-id='LTC-31']").click()
        card = page.get_by_test_id("house-card-drawer")
        expect(card).to_be_visible()
        assert "card=LTC-31" in page.url
        txt = card.inner_text()
        assert "Выплаты вместо дома" in txt and "Фонд развития территорий" in txt
        assert card.locator("[data-testid='card-events'] li").count() >= 3
        assert card.locator("a[href^='http']").count() >= 3
        page.keyboard.press("Escape")
        expect(card).to_have_count(0)
    finally:
        close(page)


def test_card_for_unknown_and_unknown_id(browser, base_url):
    page = open_ltc(browser, base_url, query="lang=ru&theme=light&card=LTC-15")
    try:
        card = page.get_by_test_id("house-card-drawer")
        expect(card).to_be_visible()
        assert "Статус неизвестен" in card.inner_text()
        assert "Подтверждающих записей нет" in card.get_by_test_id("card-basis").inner_text()
        page.keyboard.press("Escape")
        page.goto(page.url.split("?")[0] + "?lang=ru&card=LTC-99#overview")
        page.wait_for_selector("body[data-ready='1']", state="attached")
        page.wait_for_timeout(300)
        assert page.get_by_test_id("house-card-drawer").count() == 0
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_timeline_has_no_invented_dates(browser, base_url):
    page = open_ltc(browser, base_url, section="timeline")
    try:
        rows = page.evaluate("""() => echarts.getInstanceByDom(document.querySelector("[data-testid='tl-1'] .qs-chart")).getOption().yAxis[0].data.length""")
        assert rows >= 31
        assert page.locator("[data-testid='delay-table'] tbody tr").count() == 31
        unknown = page.evaluate("window.__qstat.model.objects.filter((o) => o.status === 'unknown').map((o) => o.id)")
        for uid in unknown:
            row = page.locator(f"[data-testid='delay-table'] tbody tr:has-text('{uid}')")
            cells = row.locator("td").all_inner_texts()
            assert cells[4] == "—" and cells[5] == "—", (uid, cells)      # no delay to commissioning, no continuing delay
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_developers_not_a_rating(browser, base_url):
    page = open_ltc(browser, base_url, section="developers")
    try:
        assert "не рейтинг" in page.get_by_test_id("dv-not-rating").inner_text()
        assert page.locator("[data-testid='developers-table'] tbody tr").count() >= 10
    finally:
        close(page)


def test_methodology_content(browser, base_url):
    page = open_ltc(browser, base_url, section="methodology")
    try:
        assert page.locator("[data-testid='errors-table'] tbody tr").count() == 13
        assert page.locator(".ltc-extra").count() == 3
        text = page.locator("main").inner_text()
        for must in ("23.10.2019", "26.11.2026", "ODbL", "OpenStreetMap", "Отсутствие сведений" if False else "отсутствие сведений"):
            assert must.lower() in text.lower(), must
        total = page.locator("[data-testid='journal'] > li").count()
        page.get_by_test_id("f-evkind").select_option("fund")
        page.wait_for_timeout(400)
        assert 0 < page.locator("[data-testid='journal'] > li").count() < total
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_ltc(browser, base_url)
    try:
        page.locator(".qs-header .qs-toggle button[data-value='en']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.locator(".qs-tabs a[data-section='timeline']").inner_text() == "Deadlines"
        page.locator(".qs-header .qs-toggle button[data-value='dark']").click()
        page.wait_for_timeout(400)
        assert page.evaluate("document.documentElement.dataset.theme") == "dark"
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_ltc(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_long_term_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_ltc(browser, base_url, section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    page = open_ltc(browser, base_url, query="lang=ru&theme=light&card=LTC-07", section="map")
    page.wait_for_timeout(900)
    page.screenshot(path=str(SHOTS / "desktop-house-card.png"), full_page=False)
    close(page)
    page = open_ltc(browser, base_url, query="lang=en&theme=dark", section="map")
    page.wait_for_timeout(900)
    page.screenshot(path=str(SHOTS / "desktop-map-dark-en.png"), full_page=False)
    close(page)
    for s in ("overview", "map", "timeline"):
        page = open_ltc(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(700)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
    page = open_ltc(browser, base_url, query="lang=ru&theme=dark&card=LTC-31", section="overview", viewport=(390, 844), mobile=True)
    page.wait_for_timeout(700)
    page.screenshot(path=str(SHOTS / "mobile-house-card-dark.png"), full_page=False)
    close(page)


KM_JS = """() => { const c = echarts.getInstanceByDom(document.querySelector("[data-testid='map-1'] .qs-chart"));
  const lat = 43.15, lon = 131.95, p0 = c.convertToPixel({geoIndex: 0}, [lon, lat]);
  const pe = c.convertToPixel({geoIndex: 0}, [lon + 1 / (111.32 * Math.cos(lat * Math.PI / 180)), lat]);
  const pn = c.convertToPixel({geoIndex: 0}, [lon, lat + 1 / 110.57]);
  return [pe[0] - p0[0], p0[1] - pn[1]]; }"""


@pytest.mark.parametrize("viewport,mobile", [((1440, 900), False), ((390, 844), True)])
def test_map_is_not_stretched(browser, base_url, viewport, mobile):
    """One kilometre must have the same length on screen east–west and north–south (also after a resize)."""
    page = open_ltc(browser, base_url, section="map", viewport=viewport, mobile=mobile)
    try:
        ex, ny = page.evaluate(KM_JS)
        assert abs(ex / ny - 1) < 0.03, (ex, ny)
        page.set_viewport_size({"width": viewport[1] if mobile else 1000, "height": viewport[0] if mobile else 700})
        page.wait_for_timeout(600)
        ex, ny = page.evaluate(KM_JS)
        assert abs(ex / ny - 1) < 0.03, ("after resize", ex, ny)
        # every building is inside the initial view
        inside = page.evaluate("""() => { const c = echarts.getInstanceByDom(document.querySelector("[data-testid='map-1'] .qs-chart"));
          const w = c.getWidth(), h = c.getHeight();
          return window.__qstat.model.objects.every((o) => { const [x, y] = c.convertToPixel({geoIndex: 0}, [o.lon, o.lat]); return x >= 0 && x <= w && y >= 0 && y <= h; }); }""")
        assert inside
        assert page._qs["errors"] == []
    finally:
        close(page)
