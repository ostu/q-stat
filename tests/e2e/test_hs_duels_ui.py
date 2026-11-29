"""Playwright UI tests for the static hs-duels report (Chromium, local server on 127.0.0.1)."""
import json
import math
import time
from pathlib import Path

import pytest

from src.hs_duels import metrics as M

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
SHOTS = ROOT / "_docs" / "screenshots" / "hs-duels"
SECTIONS = ["overview", "classes", "choices", "progress", "patches", "methodology"]
DATA = ROOT / "web" / "reports" / "hs-duels" / "data"
PERF = {}


def open_hs(browser, base_url, query="lang=ru&theme=light", section="overview", viewport=(1440, 900), mobile=False):
    ctx = browser.new_context(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1,
                              is_mobile=mobile, has_touch=mobile)
    page = ctx.new_page()
    errors, external = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("request", lambda r: external.append(r.url) if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    t0 = time.perf_counter()
    page.goto(f"{base_url}/reports/hs-duels/index.html?{query}#{section}", wait_until="domcontentloaded")
    try:
        page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
        if section != "methodology":
            page.wait_for_selector("canvas", timeout=30000)
    except Exception as e:
        raise AssertionError(f"hs-duels report did not become ready: errors={errors} app={page.locator('#app').inner_text()[:300]!r}") from e
    page.wait_for_timeout(400)
    page._qs = {"errors": errors, "external": external, "load_s": time.perf_counter() - t0, "ctx": ctx}
    return page


def close(page):
    page._qs["ctx"].close()


@pytest.mark.parametrize("section", SECTIONS)
def test_section_loads_clean_with_source_labels(browser, base_url, section):
    page = open_hs(browser, base_url, section=section)
    try:
        assert page.locator(f"main[data-section='{section}']").count() == 1
        assert page._qs["errors"] == [], page._qs["errors"]
        assert page._qs["external"] == [], page._qs["external"]
        charts = page.locator("section.qs-card:has(.qs-chart)")
        for i in range(charts.count()):
            assert charts.nth(i).locator("[data-testid='source-label']").count() >= 1, charts.nth(i).inner_text()[:80]
        # no Blizzard images or any <img> at all
        assert page.locator("img").count() == 0
        # no "all observations / author only" switch anywhere (privacy decision)
        assert page.locator("button, select option", has_text="Только автор").count() == 0
        PERF[section] = round(page._qs["load_s"], 2)
    finally:
        close(page)


def test_load_performance(browser, base_url):
    page = open_hs(browser, base_url)
    try:
        res = page.evaluate("""() => { const r = performance.getEntriesByType('resource');
            return { bytes: r.reduce((a, x) => a + (x.decodedBodySize || 0), 0), n: r.length }; }""")
        assert page._qs["load_s"] < 5.0, page._qs["load_s"]
        assert res["bytes"] < 2_500_000, res
        PERF["overview_ready_s"] = round(page._qs["load_s"], 2)
        PERF["resources"] = res
        (ROOT / "test-results").mkdir(exist_ok=True)
        (ROOT / "test-results" / "perf_hs_duels.json").write_text(json.dumps(PERF, indent=1))
    finally:
        close(page)


def test_overview_kpis_match_data(browser, base_url):
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))["all"]
    page = open_hs(browser, base_url)
    try:
        assert page.get_by_test_id("kpi-runs").locator(".qs-kpi__value").inner_text().replace(" ", "") == str(stats["n"]["runs"])
        wr = page.get_by_test_id("kpi-winrate").locator(".qs-kpi__value").inner_text()
        assert wr == f"{stats['kpi']['winrate'][2] * 100:.1f}".replace(".", ",") + "%"
        text = page.locator("main").inner_text()
        assert "личная статистика автора" in text.lower() or "Это личная статистика" in text
        assert page.locator("[data-testid='funnel-table'] tr").count() == 4      # author's records only (Stage 21b)
    finally:
        close(page)


def test_js_model_equals_python(browser, base_url):
    page = open_hs(browser, base_url, section="progress")
    try:
        for p in (0.3, 0.5, 0.6, 0.692, 0.8):
            js = page.evaluate(f"(() => {{ const m = window.__qstat.runModel({p}); return [m.dist, m.expectedWins, m.expectedFights, m.reachFight]; }})()")
            py = M.run_model(p)
            assert all(math.isclose(a, b, abs_tol=1e-12) for a, b in zip(js[0], py["dist"]))
            assert math.isclose(js[1], py["expected_wins"], abs_tol=1e-12)
            assert math.isclose(js[2], py["expected_fights"], abs_tol=1e-12)
            assert all(math.isclose(a, b, abs_tol=1e-12) for a, b in zip(js[3], py["reach_fight"]))
    finally:
        close(page)


def test_calculator_controls(browser, base_url):
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))["all"]
    page = open_hs(browser, base_url, section="progress")
    try:
        assert page.get_by_test_id("model-ew").inner_text() == "2,99"           # default p = 50 %
        page.get_by_test_id("model-observed").click()
        page.wait_for_timeout(300)
        p = round(stats["kpi"]["winrate"][2] * 100, 1)
        assert f"p={p}" in page.url.replace("%2E", ".")
        assert page.get_by_test_id("model-ew").inner_text() == f"{M.run_model(p / 100)['expected_wins']:.2f}".replace(".", ",")
        page.get_by_test_id("model-range").fill("80")
        page.wait_for_timeout(300)
        assert page.get_by_test_id("model-p-label").inner_text().startswith("80")
        assert page.locator("[data-testid='model-reach-table'] tr").count() == 12
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_patch_filter_changes_numbers(browser, base_url):
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
    key = max(meta["patches"], key=lambda p: p["runs"])["key"]
    page = open_hs(browser, base_url)
    try:
        page.get_by_test_id("patch-select").select_option(key)
        page.wait_for_timeout(400)
        assert f"patch={key}" in page.url
        v = page.get_by_test_id("kpi-runs").locator(".qs-kpi__value").inner_text()
        assert v == str(stats[key]["n"]["runs"])
        page.goto(page.url.split("#")[0] + "#patches")
        page.wait_for_timeout(500)
        assert page.get_by_test_id("whole-period-note").count() == 1
    finally:
        close(page)


def test_thresholds_respected(browser, base_url):
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))["all"]
    page = open_hs(browser, base_url, section="classes")
    try:
        hm = page.get_by_test_id("matchup-heatmap")
        shown = int(hm.get_attribute("data-cells-shown")); hidden = int(hm.get_attribute("data-cells-hidden"))
        assert shown == sum(1 for c in stats["matchups"].values() if c[1] >= 20)
        assert hidden == sum(1 for c in stats["matchups"].values() if c[1] < 20)
        forest = page.get_by_test_id("class-forest")
        assert int(forest.get_attribute("data-shown")) == sum(1 for c in stats["class_wr"].values() if c[1] >= 20)
        # table: classes with < 20 fights show only n, 20–49 carry the small-sample flag
        rows = page.locator("[data-testid='class-table'] tbody tr")
        for i in range(rows.count()):
            cells = rows.nth(i).locator("td")
            n = int(cells.nth(3).inner_text().replace(" ", ""))
            wr = cells.nth(4).inner_text()
            if n < 20:
                assert wr.startswith("n =") and "%" not in wr
            elif n < 50:
                assert "малая выборка" in wr
    finally:
        close(page)


def test_choices_and_e17(browser, base_url):
    page = open_hs(browser, base_url, section="choices")
    try:
        assert page.get_by_test_id("ch-e17-note").count() == 1
        for t in ("forest-hp", "forest-tr", "forest-feat", "forest-p1", "forest-p2"):
            assert page.get_by_test_id(t).count() == 1
        opts = page.get_by_test_id("class-select").locator("option")
        page.get_by_test_id("class-select").select_option(opts.nth(1).get_attribute("value"))
        page.wait_for_timeout(300)
        assert "cls=" in page.url
        assert "пар пассивок исключена" in page.locator("main").inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


def test_availability_marks_unavailable_heroes(browser, base_url):
    page = open_hs(browser, base_url, section="patches")
    try:
        assert int(page.get_by_test_id("availability-heatmap").get_attribute("data-before-cells")) > 0
        assert page.locator("[data-testid='patch-table'] tbody tr").count() == len(json.loads((DATA / "patches.json").read_text(encoding="utf-8"))["rows"])
        assert "Окупаемость золотом" in page.locator("main").inner_text()
        page.get_by_test_id("eco-range").fill("70")
        page.wait_for_timeout(300)
        assert "p = 70" in page.get_by_test_id("eco-readout").inner_text()
    finally:
        close(page)


def test_language_and_theme(browser, base_url):
    page = open_hs(browser, base_url, query="lang=en&theme=dark", section="methodology")
    try:
        assert page.evaluate("document.documentElement.lang") == "en"
        assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
        text = page.locator("main").inner_text()
        assert "The author's data only" in text and "Hearthstone® is a trademark" in text
        assert page.locator("[data-testid='m-errors'] tbody tr").count() == 18
        page.locator("button[data-value='ru']").click()
        page.wait_for_timeout(300)
        assert "Только данные автора" in page.locator("main").inner_text()
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.parametrize("section", SECTIONS)
def test_mobile_no_horizontal_scroll(browser, base_url, section):
    page = open_hs(browser, base_url, section=section, viewport=(390, 844), mobile=True)
    try:
        sw, iw = page.evaluate("[document.documentElement.scrollWidth, window.innerWidth]")
        assert sw <= iw + 1, (sw, iw)
        assert page._qs["errors"] == []
    finally:
        close(page)


@pytest.mark.screenshots
def test_hs_duels_screenshots(browser, base_url):
    SHOTS.mkdir(parents=True, exist_ok=True)
    for s in SECTIONS:
        page = open_hs(browser, base_url, section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-light.png"), full_page=True)
        close(page)
    for s, q in (("overview", "lang=en&theme=dark"), ("progress", "lang=en&theme=dark&p=69.2")):
        page = open_hs(browser, base_url, query=q, section=s)
        page.wait_for_timeout(900)
        page.screenshot(path=str(SHOTS / f"desktop-{s}-dark-en.png"), full_page=False)
        close(page)
    for s in SECTIONS:
        page = open_hs(browser, base_url, section=s, viewport=(390, 844), mobile=True)
        page.wait_for_timeout(700)
        page.screenshot(path=str(SHOTS / f"mobile-{s}.png"), full_page=False)
        close(page)
