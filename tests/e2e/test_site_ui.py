"""Playwright UI tests of the Q-Stat static site (Stage 18): layout, themes, language, search, no JS errors,
no external requests; screenshots for the owner in _docs/screenshots/site/."""
from __future__ import annotations

import threading

import pytest

from src.site import config as C
from src.site.build import build
from src.site.serve import make_server

pytestmark = pytest.mark.e2e
SHOTS = C.ROOT / "_docs" / "screenshots" / "site"
PAGES = ["/", "/en/", "/reports/", "/articles/", "/archive/", "/2019/11/", "/category/powerbi/", "/search/?q=мультимера",
         "/about/", "/methodology/", "/creating-a-table-using-multimeasures/", "/en/hearthstone-duels-analytics/",
         "/waste-in-the-primorskiy-kray/", "/" + "топ-продвинутых-dax-приёмов-в-power-bi-var-topn-rankx-и-друг" + "/", "/no-such-page/"]


@pytest.fixture(scope="module")
def site_urls():
    urls = {}
    servers = []
    for prof in ("production", "staging"):   # one public build and its staging variant (Stage 21b)
        if not (C.PROFILES[prof] / "index.html").exists():
            build(prof)
        srv = make_server(C.PROFILES[prof])
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        urls[prof] = f"http://127.0.0.1:{srv.server_address[1]}"
    yield urls
    for s in servers:
        s.shutdown()


def open_page(browser, base, path, width=1440, height=900, scheme="light", mobile=False):
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, device_scale_factor=1,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "404" not in m.text else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    page.goto(base + C.url_quote(path.split("?")[0]) + (("?" + path.split("?")[1]) if "?" in path else ""), wait_until="load")
    page.wait_for_timeout(150)
    page._qs = {"errors": errors, "external": external, "ctx": ctx}
    return page


@pytest.mark.parametrize("prof", ["production", "staging"])
@pytest.mark.parametrize("path", PAGES)
def test_pages_clean(browser, site_urls, prof, path):
    page = open_page(browser, site_urls[prof], path)
    try:
        assert page._qs["errors"] == [], page._qs["errors"]
        assert page._qs["external"] == [], page._qs["external"]
        assert page.locator("h1").count() >= 1
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    finally:
        page._qs["ctx"].close()


@pytest.mark.parametrize("width", [390, 768, 1100])
@pytest.mark.parametrize("path", ["/", "/reports/", "/creating-a-table-using-multimeasures/", "/date-total-vs-by-day/", "/archive/"])
def test_responsive_no_horizontal_scroll(browser, site_urls, width, path):
    page = open_page(browser, site_urls["production"], path, width=width, height=900, mobile=width < 768)
    try:
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, path)
        # long code / tables scroll inside their own box
        if path == "/date-total-vs-by-day/":
            assert page.locator(".table-scroll").count() >= 1
    finally:
        page._qs["ctx"].close()


def test_theme_switch_persists(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/", scheme="light")
    try:
        assert page.get_attribute("html", "data-theme") == "light"
        page.click("[data-theme-set='dark']")
        assert page.get_attribute("html", "data-theme") == "dark"
        assert page.evaluate("localStorage.getItem('qstat-theme')") == "dark"
        page.goto(site_urls["production"] + "/archive/")
        assert page.get_attribute("html", "data-theme") == "dark"
        assert page.locator("[data-theme-set='dark']").get_attribute("aria-pressed") == "true"
        page.click("[data-theme-set='system']")
        assert page.get_attribute("html", "data-theme") == "light"   # system = light in this context
        # dark colours really apply
        page.click("[data-theme-set='dark']")
        bg = page.evaluate("getComputedStyle(document.body).backgroundColor")
        assert bg == "rgb(14, 19, 26)"
    finally:
        page._qs["ctx"].close()


def test_auto_theme_follows_system(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/", scheme="dark")
    try:
        assert page.get_attribute("html", "data-theme") == "dark"
    finally:
        page._qs["ctx"].close()


def test_language_switch(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/coronavirus-2019-ncov/")
    try:
        page.click("a.site-lang")
        page.wait_for_load_state()
        assert page.url.endswith("/en/coronavirus-2019-ncov/")
        assert page.get_attribute("html", "lang") == "en"
        assert page.evaluate("localStorage.getItem('qstat-lang')") == "en"
    finally:
        page._qs["ctx"].close()


def test_mobile_menu(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/", width=390, height=844, mobile=True)
    try:
        nav = page.locator("#site-nav")
        assert not nav.is_visible()
        page.click(".site-menu-btn")
        assert nav.is_visible() and page.get_attribute(".site-menu-btn", "aria-expanded") == "true"
        box = page.locator(".site-nav a").first.bounding_box()
        assert box["height"] >= 44   # touch target
    finally:
        page._qs["ctx"].close()


def test_search(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/search/?q=мультимера")
    try:
        page.wait_for_selector("#search-results li")
        titles = page.locator("#search-results h2").all_inner_texts()
        assert any("мультимер" in t.lower() for t in titles)
        page.fill("#q", "отходов")
        page.wait_for_timeout(150)
        assert any("Отходы" in t for t in page.locator("#search-results h2").all_inner_texts())
        page.fill("#q", "ёжиквтумане")
        page.wait_for_timeout(150)
        assert page.locator("#search-results li").count() == 0 and page.locator("#search-status").inner_text()
    finally:
        page._qs["ctx"].close()


def test_study_filter(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/reports/")
    try:
        page.click("[data-filter='waste']")
        visible = page.locator(".study-grid--catalogue .study-card:visible")
        assert visible.count() == 2
        page.click("[data-filter='']")
        assert page.locator(".study-grid--catalogue .study-card:visible").count() == len(list(C.STUDIES.glob('*.toml')))
    finally:
        page._qs["ctx"].close()


def test_report_links_from_articles_work(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/dtp-russia/")
    try:
        link = page.locator(".update a.btn--primary")
        assert link.count() == 1
        link.click()
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        assert "/reports/dtp/" in page.url and page._qs["errors"] == []
    finally:
        page._qs["ctx"].close()


def test_404_page(browser, site_urls):
    page = open_page(browser, site_urls["production"], "/no-such-page/")
    try:
        assert page.locator(".nf:visible").count() == 1
        assert page.locator(".nf:visible h1").inner_text() in ("Страница не найдена", "Page not found")
    finally:
        page._qs["ctx"].close()


SHOT_SPECS = [
    ("home-desktop-light", "production", "/", 1440, 900, "light", False, True),
    ("home-desktop-dark", "production", "/", 1440, 900, "dark", False, False),
    ("home-mobile-light", "production", "/", 390, 844, "light", True, True),
    ("home-mobile-dark", "production", "/", 390, 844, "dark", True, False),
    ("home-production-desktop", "production", "/", 1440, 900, "light", False, True),
    ("article-desktop", "production", "/creating-a-table-using-multimeasures/", 1440, 900, "light", False, False),
    ("article-desktop-dark", "production", "/date-total-vs-by-day/", 1440, 900, "dark", False, False),
    ("article-mobile", "production", "/coronavirus-2019-ncov/", 390, 844, "light", True, False),
    ("article-update-block", "production", "/dtp-russia/", 1440, 900, "light", False, True),
    ("article-team-card-production", "production", "/lod2020-final/", 1440, 900, "light", False, False),
    ("article-tutorial-images", "production", "/time-period-selection/", 1440, 900, "light", False, False),
    ("studies-desktop", "production", "/reports/", 1440, 900, "light", False, True),
    ("studies-mobile", "production", "/reports/", 390, 844, "dark", True, False),
    ("study-card-production", "production", "/reports/voting2018/", 1440, 900, "light", False, False),
    ("search-desktop", "production", "/search/?q=отходы", 1440, 900, "light", False, False),
    ("search-mobile", "production", "/search/?q=power bi", 390, 844, "dark", True, False),
    ("archive-desktop", "production", "/archive/", 1440, 900, "light", False, True),
    ("archive-month", "production", "/2019/11/", 1440, 900, "light", False, False),
    ("category-desktop", "production", "/category/powerbi/", 1440, 900, "dark", False, False),
    ("about-desktop", "production", "/about/", 1440, 900, "light", False, True),
    ("not-found", "production", "/no-such-page/", 1440, 900, "light", False, False),
]


@pytest.mark.screenshots
@pytest.mark.parametrize("spec", SHOT_SPECS, ids=[s[0] for s in SHOT_SPECS])
def test_screenshots(browser, site_urls, spec):
    name, prof, path, w, h, scheme, mobile, full = spec
    SHOTS.mkdir(parents=True, exist_ok=True)
    page = open_page(browser, site_urls[prof], path, width=w, height=h, scheme=scheme, mobile=mobile)
    try:
        if path.startswith("/search/"):
            page.wait_for_selector("#search-results li", timeout=5000)
        if name in ("article-update-block", "article-tutorial-images"):
            page.locator(".update" if name == "article-update-block" else ".prose img").first.scroll_into_view_if_needed()
            page.screenshot(path=str(SHOTS / f"{name}.png"))
        else:
            page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=full)
        assert page._qs["errors"] == []
    finally:
        page._qs["ctx"].close()
