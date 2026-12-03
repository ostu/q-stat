"""Report covers and the authorship line in Chromium (REPORT_DESIGN_STANDARD §9): all reports, RU/EN, light/dark,
desktop/mobile; picture loaded, credit visible and keyboard-reachable, no layout shift, analytics stay on the first
screen, no external requests and no console errors. Acceptance screenshots: tools in the implementation report."""
from __future__ import annotations

import threading
import tomllib

import pytest

from src.site import config as C
from src.site import cs2
from src.site.build import build
from src.site.serve import make_server

pytestmark = pytest.mark.e2e
HAS_CS2 = cs2.available("aggregated")
REPORTS = list(C.REPORT_IDS) + (["cs2-tournament"] if HAS_CS2 else [])
STUDIES = {s["id"]: s for s in (tomllib.loads(f.read_text(encoding="utf-8")) for f in C.STUDIES.glob("*.toml"))}
READY = "body[data-ready='1']"
HEADERS = []   # (report, width, height, header bottom, band height) — printed for the implementation report
CREDIT = {"author": {"ru": "Алексей Федорищев · GitHub ↗", "en": "Aleksei Fedorishchev · GitHub ↗"},
          "project": {"ru": "Проект Q-Stat · GitHub ↗", "en": "Q-Stat project · GitHub ↗"}}


@pytest.fixture(scope="module")
def base():
    build("production")
    srv = make_server(C.PROFILES["production"])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def open_page(browser, base, width, height, scheme, mobile=False):
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, is_mobile=mobile, has_touch=mobile, locale="ru-RU")
    ctx.route(lambda url: not url.startswith(base), lambda route: route.abort())   # tests never leave the machine
    page = ctx.new_page()
    page._errors, page._external = [], []
    page.on("pageerror", lambda e: page._errors.append(str(e)))
    page.on("console", lambda m: page._errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: page._external.append(r.url) if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    page.add_init_script("""window.__cls = 0; new PerformanceObserver(l => { for (const e of l.getEntries()) if (!e.hadRecentInput) window.__cls += e.value; })
      .observe({type: 'layout-shift', buffered: true});""")
    return ctx, page


def cover_state(page):
    return page.evaluate("""() => {
      const f = document.querySelector('[data-testid=report-cover]');
      const img = [...f.querySelectorAll('.qs-cover__img')].find(i => getComputedStyle(i).display !== 'none');
      const a = f.querySelector('[data-testid=cover-credit]');
      const fr = f.querySelector('.qs-cover__frame').getBoundingClientRect(), ar = a.getBoundingClientRect(), br = f.getBoundingClientRect();
      const text = a.innerText.replace(/\\s+/g, ' ').trim();
      return {loaded: img.complete && img.naturalWidth > 0 && img.currentSrc.includes('/assets/covers/') && img.currentSrc.endsWith('.webp'), alt: img.alt, lang: img.lang, height: br.height, width: br.width,
              frameW: fr.width, frameH: fr.height, credit: text, href: a.href,
              inside: ar.right <= fr.right + 0.5 && ar.bottom <= fr.bottom + 0.5 && ar.left >= fr.left - 0.5,
              cornerRight: fr.right - ar.right, cornerBottom: fr.bottom - ar.bottom,
              first: f === document.body.firstElementChild, scrollW: document.documentElement.scrollWidth};
    }""")


@pytest.mark.parametrize("rid", REPORTS)
def test_cover_desktop_and_mobile(browser, base, rid):
    s = STUDIES[rid]
    for width, height, scheme, mobile, lang in ((1440, 900, "light", False, "ru"), (1280, 800, "dark", False, "en"), (390, 844, "light", True, "en"),
                                                (390, 844, "dark", True, "ru")):
        ctx, page = open_page(browser, base, width, height, scheme, mobile)
        page.goto(base + f"/reports/{rid}/?lang={lang}")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        page.wait_for_function("() => [...document.querySelectorAll('.qs-cover__img')].some(i => getComputedStyle(i).display !== 'none' && i.complete && i.naturalWidth > 0)", timeout=15000)
        page.wait_for_timeout(250)
        st = cover_state(page)
        assert st["loaded"] and st["first"], (rid, st)
        assert st["lang"] == lang and st["alt"] == s["cover"]["alt"][lang]
        assert st["credit"] == CREDIT[s["cover"]["credit"]][lang], st["credit"]
        assert st["href"] == s["cover"]["repo"]
        assert st["inside"] and st["cornerRight"] < 12 and st["cornerBottom"] < 12, st          # bottom-right corner
        assert abs(st["frameW"] / st["frameH"] - 16 / 9) < 0.02                                  # whole picture, no crop
        assert 130 <= st["height"] <= 220, st["height"]                                         # compact band
        assert st["scrollW"] <= width + 1, "no horizontal scroll"
        # analytics start on the first screen: the report header (band included) ends well inside the viewport
        hdr = page.evaluate("() => document.querySelector('header.qs-header, header.hdr').getBoundingClientRect().bottom")
        assert hdr < height * (0.8 if mobile else 0.6), (rid, width, hdr)
        HEADERS.append((rid, width, height, round(hdr), round(st["height"])))
        assert page.evaluate("window.__cls") < 0.05
        assert page._external == [], page._external
        assert page._errors == [], page._errors
        ctx.close()


@pytest.mark.parametrize("rid", ["dtp", "waste", "cs2-tournament"] if HAS_CS2 else ["dtp", "waste"])
def test_credit_language_switch_and_keyboard(browser, base, rid):
    s = STUDIES[rid]
    ctx, page = open_page(browser, base, 1280, 800, "light")
    page.goto(base + f"/reports/{rid}/")
    page.wait_for_selector(READY, state="attached", timeout=30000)
    assert cover_state(page)["credit"] == CREDIT[s["cover"]["credit"]]["ru"]
    page.click("header [aria-pressed][data-value='en'], header [data-lang='en']")
    page.wait_for_function("document.documentElement.lang === 'en'")
    assert cover_state(page)["credit"] == CREDIT[s["cover"]["credit"]]["en"]
    page.reload()                                   # keyboard from the top of the page: the credit is the first stop
    page.wait_for_selector(READY, state="attached", timeout=30000)
    assert cover_state(page)["credit"] == CREDIT[s["cover"]["credit"]]["en"]   # the language choice is remembered
    page.keyboard.press("Tab")
    focused = page.evaluate("() => document.activeElement.dataset.testid")
    assert focused == "cover-credit"
    outline = page.evaluate("() => getComputedStyle(document.activeElement).outlineStyle")
    assert outline != "none"
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    # navigation to GitHub is requested by the link itself (blocked offline — only the URL is checked)
    assert any(u.startswith(s["cover"]["repo"]) for u in page._external) or page.url.startswith(s["cover"]["repo"])
    ctx.close()


@pytest.mark.parametrize("path", ["/", "/en/", "/reports/", "/en/reports/"])
def test_cards_show_covers(browser, base, path):
    for width, scheme in ((1440, "light"), (390, "dark")):
        ctx, page = open_page(browser, base, width, 900, scheme, mobile=width < 500)
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        cards = page.evaluate("""async () => {
          const out = [];
          for (const c of document.querySelectorAll('.study-card')) {
            c.scrollIntoView(); const img = c.querySelector('.study-card__cover');
            await img.decode().catch(() => {});
            const r = img.getBoundingClientRect();
            out.push({id: c.dataset.study, src: img.getAttribute('src'), w: r.width, h: r.height, ok: img.naturalWidth > 0, alt: img.alt,
                      cardW: c.getBoundingClientRect().width});
          }
          return out; }""")
        assert len(cards) == len(STUDIES)
        widths = {round(c["cardW"]) for c in cards}
        assert len(widths) == 1, widths                                                         # uniform cards
        for c in cards:
            assert c["src"] == f"/assets/covers/{c['id']}-card.webp" and c["ok"], c
            assert abs(c["w"] / c["h"] - 16 / 9) < 0.02 and c["alt"] == ""
        assert page._external == [] and page._errors == [], (page._external, page._errors)
        ctx.close()


def test_print_first_screen_budget():
    for row in HEADERS:
        print("first-screen", *row)
