"""Stage 19: reports inside the site — shared language and theme, navigation, direct links, CS2 offline.
Screenshots: _docs/screenshots/site19/ (CS2 screenshots show team names and pseudonyms -> data/derived/site/screenshots/,
outside Git, until WEB-B6 is decided)."""
from __future__ import annotations

import threading

import pytest

from src.site import config as C
from src.site import cs2
from src.site.build import build
from src.site.serve import make_server

pytestmark = pytest.mark.e2e
SHOTS = C.ROOT / "_docs" / "screenshots" / "site19"
SHOTS_PRIVATE = C.ROOT / "data" / "derived" / "site" / "screenshots"
HAS_CS2 = cs2.available("aggregated")   # the published CS2 variant (site/publish.toml)
READY = "body[data-ready='1']"


@pytest.fixture(scope="module")
def base():
    if not (C.PROFILES["production"] / "reports" / "waste" / "index.html").exists():
        build("production")
    srv = make_server(C.PROFILES["production"])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def ctx_page(browser, base, width=1440, height=900, scheme="light", mobile=False):
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    page._errors, page._external = [], []
    page.on("pageerror", lambda e: page._errors.append(str(e)))
    page.on("console", lambda m: page._errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: page._external.append(r.url) if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    return ctx, page


@pytest.mark.parametrize("rid", C.REPORT_IDS)
@pytest.mark.parametrize("variant", [("ru", "light", 1440, False), ("en", "dark", 390, True), ("ru", "dark", 768, False)])
def test_report_in_site(browser, base, rid, variant):
    lang, scheme, width, mobile = variant
    ctx, page = ctx_page(browser, base, width=width, scheme=scheme, mobile=mobile)
    try:
        page.goto(f"{base}/reports/{rid}/?lang={lang}")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        page.wait_for_timeout(300)
        assert page._errors == [] and page._external == []
        assert page.get_attribute("html", "lang") == lang
        assert page.get_attribute("html", "data-theme") == scheme          # automatic theme follows the system
        bar = page.locator(".qs-sitebar")
        assert bar.count() == 1
        home = page.get_by_test_id("site-home").get_attribute("href")
        assert home == ("/en/" if lang == "en" else "/")
        assert (page.get_by_test_id("site-article").count() >= 1) == (rid != "almaty-air")   # the new 2026 study has no historical article
        assert page.locator(".qs-logo").get_attribute("href") == home
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), "horizontal scroll"
        assert page.locator("[data-testid='static-summary']").count() == 0   # replaced by the running report
    finally:
        ctx.close()


def test_settings_shared_site_to_report_and_back(browser, base):
    ctx, page = ctx_page(browser, base, scheme="light")
    try:
        page.goto(base + "/en/")
        page.click("[data-theme-set='dark']")
        page.click(".site-nav a[href='/en/reports/']")
        page.click(".study-card[data-study='waste'] .study-card__link")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.get_attribute("html", "lang") == "en" and page.get_attribute("html", "data-theme") == "dark"
        # switching the language inside the report is remembered by the site
        page.click(".qs-header__row .qs-toggle button[data-value='ru']")
        page.wait_for_timeout(200)
        assert page.evaluate("localStorage.getItem('qstat-lang')") == "ru"
        page.get_by_test_id("site-home").click()
        page.wait_for_load_state()
        assert page.url == base + "/" and page.get_attribute("html", "lang") == "ru"
        assert page.get_attribute("html", "data-theme") == "dark"
        # a report opened without ?lang uses the remembered language
        page.goto(base + "/en/about/")
        page.goto(base + "/reports/voting2018/")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.get_attribute("html", "lang") == "en"
        assert page._errors == []
    finally:
        ctx.close()


def test_article_to_report_and_back(browser, base):
    ctx, page = ctx_page(browser, base)
    try:
        page.goto(base + "/coronavirus-2019-ncov/")
        page.click(".update[data-study='coronavirus'] a.btn--primary")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.url.startswith(base + "/reports/coronavirus/")
        page.get_by_test_id("site-article").first.click()
        page.wait_for_load_state()
        assert page.url == base + "/coronavirus-2019-ncov/"
        page.click(".update[data-study='coronavirus'] a.btn:not(.btn--primary)")   # methodology link
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.url.endswith("#methodology") and page.locator("main[data-section='methodology']").count() == 1
        assert page._errors == []
    finally:
        ctx.close()


@pytest.mark.parametrize("rid", ["waste", "dtp", "panoramas"])
def test_direct_link_and_reload(browser, base, rid):
    ctx, page = ctx_page(browser, base)
    try:
        page.goto(f"{base}/reports/{rid}/?lang=en#methodology")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        page.reload()
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.get_attribute("html", "lang") == "en" and page.locator("main[data-section='methodology']").count() == 1
        assert page._errors == []
    finally:
        ctx.close()


def test_catalogue_to_every_report(browser, base):
    ctx, page = ctx_page(browser, base)
    try:
        page.goto(base + "/reports/")
        hrefs = page.eval_on_selector_all(".study-card__link", "els => els.map(e => e.getAttribute('href'))")
        assert len(hrefs) == len(list(C.STUDIES.glob('*.toml')))   # every study card (9 + almaty-air)
        for h in hrefs:
            r = page.request.get(base + h)
            assert r.status == 200, h
    finally:
        ctx.close()


@pytest.mark.skipif(not HAS_CS2, reason="pinned CS2 build not present")
@pytest.mark.parametrize("variant", [("ru", "light", 1440, False), ("en", "dark", 390, True), ("en", "light", 768, False)])
def test_cs2_v2_in_site(browser, base, variant):
    lang, scheme, width, mobile = variant
    ctx, page = ctx_page(browser, base, width=width, scheme=scheme, mobile=mobile)
    try:
        page.goto(base + f"/reports/cs2-tournament?lang={lang}")   # the historical address without a slash redirects
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert "/reports/cs2-tournament/" in page.url
        assert page.evaluate("echarts.version") == "6.1.0"                    # the shared local copy
        assert page.get_attribute("html", "lang") == lang and page.get_attribute("html", "data-theme") == scheme
        assert page.get_by_test_id("site-home").get_attribute("href") == ("/en/" if lang == "en" else "/")
        present = page.evaluate("""() => [...new Set([...document.querySelectorAll('a[href^="#"]')].map(a => a.getAttribute('href').slice(1)))]""")
        assert "players" not in present                                      # aggregated variant: no player profiles
        for sec in [s for s in ("overview", "teams", "teammap", "rating", "methodology") if s in present]:
            page.goto(base + f"/reports/cs2-tournament/?lang={lang}#{sec}")
            page.wait_for_selector(f"main[data-section='{sec}']", timeout=30000)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), sec
        assert page._errors == [] and page._external == []
    finally:
        ctx.close()


@pytest.mark.skipif(not HAS_CS2, reason="pinned CS2 build not present")
def test_cs2_settings_shared_with_site(browser, base):
    ctx, page = ctx_page(browser, base, scheme="light")
    try:
        page.goto(base + "/en/")
        page.click("[data-theme-set='dark']")
        page.goto(base + "/reports/cs2-tournament/")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.get_attribute("html", "lang") == "en" and page.get_attribute("html", "data-theme") == "dark"
        page.click("[data-lang='ru']")
        page.get_by_test_id("site-home").click()
        page.wait_for_load_state()
        assert page.url == base + "/" and page.get_attribute("html", "data-theme") == "dark"
        assert page.evaluate("localStorage.getItem('qstat-lang')") == "ru"
        page.goto(base + "/reports/")
        page.click(".study-card[data-study='cs2-tournament'] .study-card__link")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        assert page.locator("main[data-section='overview']").count() == 1 and page._errors == []
    finally:
        ctx.close()


SHOT_SPECS = [
    ("catalogue-desktop", "/reports/", 1440, 900, "light", False, True, SHOTS),
    ("catalogue-mobile", "/reports/", 390, 844, "dark", True, False, SHOTS),
    ("catalogue-tablet", "/en/reports/", 768, 1024, "light", False, False, SHOTS),
    ("article-update-block-voting2018", "/elections-and-rigging-2018/", 1440, 900, "light", False, False, SHOTS),
    ("report-from-article-voting2018", "/reports/voting2018/", 1440, 900, "light", False, False, SHOTS),
    ("report-en-dark-waste", "/reports/waste/?lang=en", 1440, 900, "dark", False, False, SHOTS),
    ("report-mobile-wasteRussia-history", "/reports/wasteRussia/#history", 390, 844, "light", True, False, SHOTS),
    ("report-tablet-coronavirus", "/reports/coronavirus/", 768, 1024, "dark", False, False, SHOTS),
    ("cs2-v2-overview-desktop", "/reports/cs2-tournament/?lang=ru#overview", 1440, 900, "light", False, True, SHOTS_PRIVATE),
    ("cs2-v2-teammap-desktop-dark", "/reports/cs2-tournament/?lang=en#teammap", 1440, 900, "dark", False, False, SHOTS_PRIVATE),
    ("cs2-v2-rating-desktop", "/reports/cs2-tournament/?lang=ru#rating", 1440, 900, "light", False, True, SHOTS_PRIVATE),
    ("cs2-v2-overview-mobile", "/reports/cs2-tournament/?lang=ru#overview", 390, 844, "light", True, False, SHOTS_PRIVATE),
    ("cs2-v2-teams-mobile-dark", "/reports/cs2-tournament/?lang=en#teams", 390, 844, "dark", True, False, SHOTS_PRIVATE),
]


@pytest.mark.screenshots
@pytest.mark.parametrize("spec", SHOT_SPECS, ids=[s[0] for s in SHOT_SPECS])
def test_screenshots(browser, base, spec):
    name, path, w, h, scheme, mobile, full, folder = spec
    if name.startswith("cs2") and not HAS_CS2:
        pytest.skip("no CS2 source")
    folder.mkdir(parents=True, exist_ok=True)
    ctx, page = ctx_page(browser, base, width=w, height=h, scheme=scheme, mobile=mobile)
    try:
        page.goto(base + path)
        if path.startswith("/reports/") and path != "/reports/":
            page.wait_for_selector(READY, state="attached", timeout=30000)
        page.wait_for_timeout(900)
        if name.startswith("article-update-block"):
            page.locator(".update").first.scroll_into_view_if_needed()
        page.screenshot(path=str(folder / f"{name}.png"), full_page=full)
        assert page._errors == []
    finally:
        ctx.close()
