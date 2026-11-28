"""Stage 20a, S20-05: no horizontal overflow of the reports on narrow phones in Chromium, Firefox and WebKit.

Codex reproduced scrollWidth 381-389 px at 320/360 px on the coronavirus report (the slider row with the
'.qs-btn' play button did not wrap). Each browser engine is launched separately; a missing engine fails the test
instead of being skipped, so the three-browser claim cannot pass silently."""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.e2e
ENGINES = ("chromium", "firefox", "webkit")
WIDTHS = (320, 360, 390)
SECTIONS = ("overview", "compare", "waves", "mortality", "methodology")
REPORTS = ("coronavirus", "dtp", "hs-duels", "long-term", "panoramas", "voting2018", "waste", "wasteRussia")

OVERFLOW_JS = """() => {
  const vw = document.documentElement.clientWidth;
  const wide = [...document.querySelectorAll('body *')].filter(e => {
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.right > vw + 1 && getComputedStyle(e).position !== 'fixed' && !e.closest('[data-scroll-x], .qs-table-wrap, .table-wrap, canvas');
  }).slice(0, 3).map(e => e.tagName.toLowerCase() + '.' + [...e.classList].join('.'));
  return {vw, sw: document.documentElement.scrollWidth, wide};
}"""


@pytest.fixture(scope="module", params=ENGINES)
def engine(request, playwright_instance):
    b = getattr(playwright_instance, request.param).launch()
    yield request.param, b
    b.close()


def _open(b, base_url, path, width):
    ctx = b.new_context(viewport={"width": width, "height": 800}, device_scale_factor=1)
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{base_url}{path}", wait_until="domcontentloaded")
    page.wait_for_selector("body[data-ready='1']", state="attached", timeout=45000)
    page.wait_for_timeout(500)
    return ctx, page, errors


@pytest.mark.parametrize("lang", ["ru", "en"])
def test_s20_05_coronavirus_fits_narrow_phones(engine, base_url, lang):
    name, b = engine
    bad = []
    for w in WIDTHS:
        ctx, page, errors = _open(b, base_url, f"/reports/coronavirus/index.html?lang={lang}&theme=light#overview", w)
        try:
            for s in SECTIONS:
                page.evaluate("s => { location.hash = s; }", s)
                # let the charts of the section finish painting: switching sections faster than ~0.4 s raises a
                # pre-existing ECharts teardown error in Firefox (Stage 20a observation O-1, not part of S20-05)
                page.wait_for_timeout(1200)
                r = page.evaluate(OVERFLOW_JS)
                if r["sw"] > r["vw"]:
                    bad.append((name, lang, w, s, r))
                # Codex retest: the edge of every control button stays inside the window and takes keyboard focus
                btns = page.evaluate("""() => [...document.querySelectorAll('main .qs-btn')].filter(b => b.offsetParent).map(b => {
                    const r = b.getBoundingClientRect(); b.focus();
                    return {cls: b.className, left: r.left, right: r.right, vw: document.documentElement.clientWidth,
                            focused: document.activeElement === b};
                })""")
                for bt in btns:
                    if bt["left"] < 0 or bt["right"] > bt["vw"] or not bt["focused"]:
                        bad.append((name, lang, w, s, bt))
            assert not errors, (name, w, errors)
        finally:
            ctx.close()
    assert not bad, bad


def test_s20_05_all_reports_fit_320(engine, base_url):
    name, b = engine
    bad = []
    for rid in REPORTS:
        for lang in ("ru", "en"):
            ctx, page, _ = _open(b, base_url, f"/reports/{rid}/index.html?lang={lang}", 320)
            try:
                r = page.evaluate(OVERFLOW_JS)
                if r["sw"] > r["vw"]:
                    bad.append((name, rid, lang, r))
            finally:
                ctx.close()
    assert not bad, bad
