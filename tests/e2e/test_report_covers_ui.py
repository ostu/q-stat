"""Study covers and the authorship line in Chromium (REPORT_DESIGN_STANDARD §1.12, Report Covers v1.2):
* the 10 analytical reports show no cover block and load no cover image (compact layout as before the covers);
* every study card on the home page and in the catalogue (RU/EN, light/dark, desktop/mobile) shows its cover with the
  authorship link over the bottom-right corner — visible without hover, not adding height to the card;
* the card link and the credit link are independent targets for mouse, keyboard and touch.
No request leaves the machine (every outside request is recorded and aborted)."""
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
CREDIT = {"author": {"ru": "Алексей Федорищев · GitHub ↗", "en": "Aleksei Fedorishchev · GitHub ↗"},
          "project": {"ru": "Проект Q-Stat · GitHub ↗", "en": "Q-Stat project · GitHub ↗"}}
PAGES = {"/": "ru", "/en/": "en", "/reports/": "ru", "/en/reports/": "en"}


@pytest.fixture(scope="module")
def base():
    build("production")
    srv = make_server(C.PROFILES["production"])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def open_page(browser, base, width, height, scheme, mobile=False):
    ctx = browser.new_context(viewport={"width": width, "height": height}, color_scheme=scheme, is_mobile=mobile, has_touch=mobile,
                              locale="ru-RU")
    ctx.route(lambda url: not url.startswith(base), lambda route: route.abort())   # tests never leave the machine
    page = ctx.new_page()
    page._errors, page._external, page._requests = [], [], []
    page.on("pageerror", lambda e: page._errors.append(str(e)))
    page.on("console", lambda m: page._errors.append(m.text) if m.type == "error" and "ERR_FAILED" not in m.text else None)
    page.on("request", lambda r: page._requests.append(r.url))
    page.on("request", lambda r: page._external.append(r.url) if not r.url.startswith(base) and not r.url.startswith(("data:", "blob:")) else None)
    return ctx, page


def load_cards(page):
    """Scroll every card into view and wait for its cover (the covers are lazy-loaded)."""
    return page.evaluate("""async () => {
      const out = [];
      for (const c of document.querySelectorAll('.study-card')) {
        c.scrollIntoView({block: 'center'});
        const img = c.querySelector('.study-card__cover');
        await Promise.race([img.decode().catch(() => {}), new Promise(r => setTimeout(r, 4000))]);
        const a = c.querySelector('[data-testid=card-credit]'), box = c.querySelector('.study-card__credit-box');
        const ir = img.getBoundingClientRect(), ar = a.getBoundingClientRect(), br = box.getBoundingClientRect();
        const cs = getComputedStyle(a);
        const hitCredit = document.elementFromPoint(ar.left + ar.width / 2, ar.top + ar.height / 2);
        const hitImage = document.elementFromPoint(ir.left + ir.width / 2, ir.top + ir.height / 3);
        out.push({id: c.dataset.study, src: img.getAttribute('src'), ok: img.naturalWidth > 0, alt: img.alt,
                  ratio: ir.width / ir.height, cardW: Math.round(c.getBoundingClientRect().width),
                  text: a.innerText.replace(/\\s+/g, ' ').trim(), href: a.getAttribute('href'),
                  right: ir.right - ar.right, bottom: ir.bottom - ar.bottom, inside: ar.left >= ir.left && ar.top >= ir.top,
                  boxMatches: Math.abs(br.height - ir.height) < 1 && Math.abs(br.top - ir.top) < 1,
                  position: getComputedStyle(box).position, visible: cs.visibility === 'visible' && +cs.opacity === 1 && cs.display !== 'none',
                  tall: ar.height, wide: ar.width,
                  hitCredit: hitCredit === a || a.contains(hitCredit),
                  hitImage: !!hitImage && !!hitImage.closest('.study-card__link'),
                  nested: !!a.closest('.study-card__link') || !!c.querySelector('.study-card__link a')});
      }
      return out; }""")


@pytest.mark.parametrize("rid", REPORTS)
def test_reports_without_cover(browser, base, rid):
    for width, height, scheme, mobile, lang in ((1440, 900, "light", False, "ru"), (390, 844, "dark", True, "en")):
        ctx, page = open_page(browser, base, width, height, scheme, mobile)
        page.goto(base + f"/reports/{rid}/?lang={lang}")
        page.wait_for_selector(READY, state="attached", timeout=30000)
        page.wait_for_timeout(300)
        st = page.evaluate("""() => ({cover: document.querySelectorAll('.qs-cover, [data-testid=report-cover], [data-testid=cover-credit]').length,
                                       top: document.querySelector('header.qs-header, header.hdr').getBoundingClientRect().top,
                                       scrollW: document.documentElement.scrollWidth})""")
        assert st["cover"] == 0 and st["top"] < 1, (rid, st)              # the report header is again at the very top
        assert st["scrollW"] <= width + 1
        assert not [u for u in page._requests if "/assets/covers/" in u or "report-cover" in u], rid
        assert page._external == [], page._external
        assert page._errors == [], page._errors
        ctx.close()


@pytest.mark.parametrize("path", list(PAGES))
def test_cards_show_cover_and_credit(browser, base, path):
    lang = PAGES[path]
    for width, height, scheme, mobile in ((1440, 900, "light", False), (1440, 900, "dark", False), (390, 844, "light", True), (390, 844, "dark", True)):
        ctx, page = open_page(browser, base, width, height, scheme, mobile)
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        cards = load_cards(page)
        assert len(cards) == len(STUDIES)
        assert len({c["cardW"] for c in cards}) == 1                      # uniform cards
        for c in cards:
            s = STUDIES[c["id"]]
            assert c["src"] == f"/assets/covers/{c['id']}-card.webp" and c["ok"] and c["alt"] == "", c
            assert abs(c["ratio"] - 16 / 9) < 0.02, c
            assert c["text"] == CREDIT[s["cover"]["credit"]][lang] and c["href"] == s["cover"]["repo"], c
            assert c["visible"] and c["inside"] and 0 <= c["right"] <= 12 and 0 <= c["bottom"] <= 12, c   # bottom-right, no hover needed
            assert c["boxMatches"] and c["position"] == "absolute", c     # overlay: the card is not taller
            assert c["tall"] >= 24 and c["tall"] <= 30 and c["wide"] < 0.75 * 960, c   # compact, but a usable target
            assert c["hitCredit"] and c["hitImage"] and not c["nested"], c
        assert page._external == [] and page._errors == [], (page._external, page._errors)
        ctx.close()


def test_card_heights_unchanged_by_credit(browser, base):
    ctx, page = open_page(browser, base, 1440, 900, "light")
    page.goto(base + "/reports/")
    page.wait_for_load_state("networkidle")
    heights = page.evaluate("""() => [...document.querySelectorAll('.study-card')].map(c => {
        const h1 = c.getBoundingClientRect().height; const box = c.querySelector('.study-card__credit-box');
        box.style.display = 'none'; const h2 = c.getBoundingClientRect().height; box.style.display = ''; return [h1, h2]; })""")
    assert all(abs(a - b) < 0.5 for a, b in heights), heights
    ctx.close()


CLICK_CASES = [("dtp", "/"), ("waste", "/reports/"), ("cs2-tournament", "/en/") if HAS_CS2 else ("panoramas", "/en/")]


@pytest.mark.parametrize("sid,path", CLICK_CASES)
def test_two_independent_targets(browser, base, sid, path):
    s = STUDIES[sid]
    repo, report = s["cover"]["repo"], s["report"]
    card = f".study-card[data-study='{sid}']"
    for mode in ("mouse", "keyboard", "touch"):
        mobile = mode == "touch"
        ctx, page = open_page(browser, base, 390 if mobile else 1440, 844 if mobile else 900, "light", mobile)
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        page.locator(card).scroll_into_view_if_needed()
        credit = page.locator(f"{card} [data-testid=card-credit]")
        # 1) the credit goes to GitHub (the request is recorded and aborted) and the page does not open the report
        with page.expect_request(lambda r: r.url.startswith(repo), timeout=5000):
            if mode == "mouse":
                credit.click()
            elif mode == "touch":
                credit.tap()
            else:
                page.locator(f"{card} .study-card__link").focus()
                page.keyboard.press("Tab")
                assert page.evaluate("document.activeElement.dataset.testid") == "card-credit"
                assert page.evaluate("getComputedStyle(document.activeElement).outlineStyle") != "none"
                page.keyboard.press("Enter")
        page.wait_for_timeout(200)
        assert report not in page.url
        # 2) the cover (outside the credit) and the title open the report
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        page.locator(card).scroll_into_view_if_needed()
        img = page.locator(f"{card} .study-card__cover")
        if mode == "mouse":
            img.click(position={"x": 40, "y": 40})
        elif mode == "touch":
            img.tap(position={"x": 40, "y": 40})
        else:
            page.locator(f"{card} .study-card__link").focus()
            page.keyboard.press("Enter")
        page.wait_for_url(f"**{report}**", timeout=10000)
        assert not [u for u in page._external if u.startswith(repo)][1:], "credit and card fired together"
        ctx.close()
