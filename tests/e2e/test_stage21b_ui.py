"""Stage 21b, AC-10: Yandex.Metrika waits for consent (QSTAT_SIMPLIFIED_BUILD_PLAN §6).

Metrika is enabled only in an isolated copy with test details (the real analytics.toml keeps it off). Requests to
mc.yandex.ru are intercepted and answered locally — the test never contacts Yandex. Checked: nothing is requested
and no counter cookie exists before consent or after "Decline"; "Accept" loads the counter; "Cookie settings"
reopens the banner and declining then removes the counter cookies and stops the counter after the reload."""
from __future__ import annotations

import threading

import pytest

from src.site.build import build
from src.site.serve import make_server
from site_iso import iso  # noqa: F401  (iso is a fixture)

pytestmark = pytest.mark.e2e
STUB = "window.__qsMetrikaStub = (window.__qsMetrikaStub || 0) + 1;"


@pytest.fixture()
def metrika_site(iso):
    iso.analytics(lambda d: d["metrika"].update(enabled=True, counter_id="12345678", operator_contact="owner@example.org",
                                                 rkn_notification="test only"))
    build("production")
    srv = make_server(iso.out("production"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def _ctx(browser, base, mobile=False):
    ctx = browser.new_context(viewport={"width": 390 if mobile else 1280, "height": 844 if mobile else 900}, is_mobile=mobile,
                              has_touch=mobile)
    seen = []

    def handle(route):
        seen.append(route.request.url)
        route.fulfill(status=200, content_type="application/javascript", body=STUB)
    ctx.route("**/mc.yandex.ru/**", handle)
    ctx.route("**/mc.yandex.com/**", handle)
    return ctx, seen


def _ym_cookies(ctx):
    return [c["name"] for c in ctx.cookies() if c["name"].startswith("_ym")]


@pytest.mark.parametrize("mobile", [False, True])
def test_ac10_nothing_before_consent_and_after_decline(browser, metrika_site, mobile):
    ctx, seen = _ctx(browser, metrika_site, mobile)
    page = ctx.new_page()
    try:
        page.goto(metrika_site + "/")
        page.wait_for_selector("#qs-consent", timeout=10000)
        page.wait_for_timeout(500)
        assert seen == [] and _ym_cookies(ctx) == [] and page.evaluate("typeof window.ym") == "undefined"
        assert page.locator("#qs-consent [data-consent]").count() == 2                     # two buttons of equal weight
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
        page.click("#qs-consent [data-consent='denied']")
        page.wait_for_timeout(300)
        assert seen == [] and page.locator("#qs-consent").count() == 0
        page.goto(metrika_site + "/reports/")                                               # the choice is remembered
        page.wait_for_timeout(500)
        assert seen == [] and page.locator("#qs-consent").count() == 0 and _ym_cookies(ctx) == []
    finally:
        ctx.close()


def test_ac10_accept_loads_the_counter_and_withdrawal_stops_it(browser, metrika_site):
    ctx, seen = _ctx(browser, metrika_site)
    page = ctx.new_page()
    try:
        page.goto(metrika_site + "/about/")
        page.wait_for_selector("#qs-consent", timeout=10000)
        assert seen == []
        page.click("#qs-consent [data-consent='granted']")
        for _ in range(50):                                   # (wait_for_function needs eval, which the CSP forbids)
            if page.evaluate("window.__qsMetrikaStub === 1"):
                break
            page.wait_for_timeout(100)
        assert page.evaluate("window.__qsMetrikaStub === 1")
        assert any("metrika/tag.js" in u for u in seen)
        assert page.evaluate("Array.isArray(window.ym.a) && window.ym.a[0][1] === 'init'")
        ctx.add_cookies([{"name": "_ym_uid", "value": "1", "url": metrika_site}])      # as the counter would set it
        page.click("[data-consent-settings]")                                              # footer: cookie settings
        page.wait_for_selector("#qs-consent", timeout=5000)
        with page.expect_navigation():
            page.click("#qs-consent [data-consent='denied']")                              # withdraw -> reload
        page.wait_for_timeout(500)
        n = len(seen)
        assert _ym_cookies(ctx) == [] and page.evaluate("typeof window.ym") == "undefined"
        page.goto(metrika_site + "/")
        page.wait_for_timeout(500)
        assert len(seen) == n                                                              # stopped
        priv = page.goto(metrika_site + "/privacy/")
        assert priv.status == 200 and "owner@example.org" in page.content()
        assert page.goto(metrika_site + "/consent/").status == 200
    finally:
        ctx.close()
