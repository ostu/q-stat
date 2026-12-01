"""Almaty air quality report in a real browser: every tab loads without errors or external requests, the browser
calculations (calc.js, used by the local builds) equal the Python rules, the published analytical build shows the
precomputed results, filters, map, station card and comparison, mobile layout.
Screenshots: _docs/screenshots/almaty-air/."""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from src.almaty_air import metrics as M

pytestmark = pytest.mark.e2e
ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "web" / "reports" / "almaty-air" / "data"
SHOTS = ROOT / "_docs" / "screenshots" / "almaty-air"
TABS = ["overview", "geography", "districts", "dynamics", "seasonality", "episodes", "quality"]
TAB_CONTENT = {"overview": ["kpi-mean", "ov-dynamics", "ov-districts", "map", "findings"], "geography": ["geo-map", "stations-table"],
               "districts": ["district-table", "ds-bars-winter"], "dynamics": ["yearly-chart", "monthly-areas", "daily-chart"],
               "seasonality": ["season-bars", "diurnal-chart", "heat-month-hour", "heat-weekday-hour", "heating-table"],
               "episodes": ["histogram", "top-days", "above-table", "episodes-table"],
               "quality": ["q-sources", "exclusions-table", "q-collocation", "aai-table", "coverage-heatmap", "q-method", "q-limits", "q-answers"]}
META = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
RES = {n: json.loads((DATA / f"results-{n}.json").read_text(encoding="utf-8")) for n in ("lowcost", "reference")}


def res(net, year="all", season="all", m1=1, m2=12):
    """the precomputed result of a selection of the published (analytical) build"""
    return RES[net]["selections"][f"{year}|{season}|1-12" if season != "all" else f"{year}|all|{m1}-{m2}"]


# The OpenStreetMap map (REPORT_DESIGN_STANDARD §3.7): its two hosts are the only allowed external ones. Tests never reach
# them: tiles get a local 1x1 PNG, the geocoder a fixed answer (a generic point, not a real address).
OSM_HOSTS = ("https://tile.openstreetmap.org/", "https://nominatim.openstreetmap.org/")
PNG_1x1 = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                        "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")
GEOCODED = [{"lat": "43.2380", "lon": "76.9450", "display_name": "Test point, Almaty"}]


def open_page(browser, base_url, query="", tab="overview", width=1366, scheme="light", mobile=False, osm=False, tiles_fail=False):
    ctx = browser.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme, is_mobile=mobile, has_touch=mobile)
    if osm:   # the reader has enabled the OpenStreetMap map before
        ctx.add_init_script("try { localStorage.setItem('qs-osm-map', '1'); } catch (e) {}")
    page = ctx.new_page()
    page._errors, page._external, page._osm = [], [], []
    page.route("https://tile.openstreetmap.org/**", lambda r: r.abort() if tiles_fail else r.fulfill(status=200, content_type="image/png", body=PNG_1x1))
    page.route("https://nominatim.openstreetmap.org/**", lambda r: r.fulfill(status=200, content_type="application/json", body=json.dumps(GEOCODED)))
    page.on("pageerror", lambda e: page._errors.append(str(e)))
    page.on("console", lambda m: page._errors.append(m.text) if m.type == "error" and not (tiles_fail and "ERR_FAILED" in m.text) else None)
    page.on("request", lambda r: (page._osm if r.url.startswith(OSM_HOSTS) else page._external).append(r.url)
            if not r.url.startswith(base_url) and not r.url.startswith(("data:", "blob:")) else None)
    page.goto(f"{base_url}/reports/almaty-air/index.html{('?' + query) if query else ''}#{tab}")
    page.wait_for_selector("body[data-ready='1']", state="attached", timeout=30000)
    page.wait_for_selector(f"main[data-section='{tab}']", timeout=30000)
    page.wait_for_timeout(500)
    return ctx, page


@pytest.mark.parametrize("lang,scheme", [("ru", "light"), ("en", "dark")])
def test_all_tabs(browser, base_url, lang, scheme):
    for tab in TABS:
        ctx, page = open_page(browser, base_url, f"lang={lang}", tab, scheme=scheme)
        try:
            for tid in TAB_CONTENT[tab]:
                assert page.get_by_test_id(tid).count() >= 1, (tab, tid)
            assert page._errors == [] and page._external == [], (tab, page._errors, page._external)
            assert page.get_attribute("html", "lang") == lang and page.get_attribute("html", "data-theme") == scheme
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), tab
            # every chart card names its period, source and unit
            metas = page.locator("[data-testid='chart-meta']")
            for i in range(metas.count()):
                t = metas.nth(i).inner_text()
                assert all(w in t for w in (("Период", "Источник", "Единица") if lang == "ru" else ("Period", "Source", "Unit"))), t
        finally:
            ctx.close()


def _synthetic():
    first = dt.date(2024, 1, 1)
    days = [first + dt.timedelta(days=i) for i in range(400)]
    daily = {"a": {d: 8.0 + (i % 11) * 6 for i, d in enumerate(days) if i % 13}, "b": {d: 30.0 + (i % 5) for i, d in enumerate(days[:300])},
             "c": {d: 3.0 + (i % 17) * 4 for i, d in enumerate(days) if i % 4}, "d": {d: 20.0 for d in days[100:]}}
    st = {"a": "x", "b": "x", "c": "y", "d": "z"}
    return first, days[-1], daily, st


@pytest.mark.parametrize("sel", [{"year": "2024"}, {"year": "2025", "season": "winter"}, {"year": "2024", "m1": 3, "m2": 5}, {"year": "all", "season": "summer"}])
def test_browser_rules_equal_python(browser, base_url, sel):
    """calc.js (the engine of the local builds) and metrics.py give the same numbers on the same daily data."""
    first, last, daily, st = _synthetic()
    enc = {k: [(min(v) - first).days, [v.get(min(v) + dt.timedelta(days=i)) for i in range((max(v) - min(v)).days + 1)]] for k, v in daily.items()}
    ctx, page = open_page(browser, base_url)
    try:
        js = page.evaluate("""async ([daily, stations, sel]) => {
            const C = await import('./sections/calc.js'); const cal = C.calendar(daily.first, daily.last);
            const ev = C.evaluate({ daily, cal, stations, rules: window.__qstat.meta.rules }, C.selection(cal, sel));
            return { city: ev.city, districts: ev.districts, comp: Object.keys(ev.stations).filter((k) => ev.stations[k].comparable).sort() };
        }""", [{"first": first.isoformat(), "last": last.isoformat(), "stations": enc}, [{"key": k, "district": d} for k, d in st.items()], sel])
        py = M.evaluate(daily, {k: {"district": d} for k, d in st.items()},
                        M.selection(first, last, sel.get("year", "all"), sel.get("season", "all"), sel.get("m1", 1), sel.get("m2", 12)))
        assert js["comp"] == sorted(k for k, v in py["stations"].items() if v["comparable"])
        for key in ("mean", "median", "p90", "p95", "n_days", "share_15", "above_37.5", "comparable", "districts"):
            a, b = js["city"].get(key), py["city"].get(key)
            assert (a == pytest.approx(b, abs=1e-9)) if isinstance(b, float) else a == b, (key, a, b)
        assert set(js["districts"]) == set(py["districts"])
    finally:
        ctx.close()


def _default_eval():
    d = META["default"]
    return res("lowcost", str(d["year"]), "all", d["m1"], d["m2"])


def test_default_kpis_match_prepared_data(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en")
    try:
        d = META["default"]
        ev = _default_eval()
        city = ev["city"]
        assert city["mean"] == pytest.approx(META["findings"]["lowcost"]["city"]["mean"], abs=1e-3)   # meta.json keeps 3 decimals
        assert page.get_by_test_id("kpi-mean-value").inner_text().startswith(f"{city['mean']:.1f}")
        assert page.get_by_test_id("kpi-stations-value").inner_text() == str(sum(1 for v in ev["stations"].values() if v["comparable"]))
        assert page.get_by_test_id("kpi-who-value").inner_text() == f"{round(city['share_15'] * 100)}%"
        assert page.locator("[data-testid='f-year']").input_value() == str(d["year"])
        assert page.locator("[data-testid='f-m1']").input_value() == str(d["m1"]) and page.locator("[data-testid='f-m2']").input_value() == str(d["m2"])
    finally:
        ctx.close()


def test_filters_drive_kpis_and_url(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=ru", "overview")
    try:
        before = page.get_by_test_id("kpi-mean-value").inner_text()
        page.select_option("[data-testid='f-year']", "2025")
        page.wait_for_timeout(600)
        assert "year=2025" in page.url and page.get_by_test_id("kpi-mean-value").inner_text() != before
        page.select_option("[data-testid='f-season']", "winter")
        page.wait_for_timeout(600)
        assert page.locator("[data-testid='f-m1']").is_disabled() and "season=winter" in page.url
        txt = page.get_by_test_id("kpi-mean-value").inner_text().split()[0]
        sel = res("lowcost", "2025", "winter")      # no strict city value -> the descriptive value is shown (version 1.4)
        exp = sel["city"]["mean"] if sel["city"].get("comparable") else sel.get("desc", {}).get("city", {}).get("mean")
        assert txt == "—" if exp is None else float(txt.replace(",", ".")) == pytest.approx(exp, abs=0.05)
        page.select_option("[data-testid='f-district']", "turksib")
        page.wait_for_timeout(600)
        assert "Турксибский" in page.get_by_test_id("kpi-mean").inner_text()
        page.get_by_test_id("f-reset").click()
        page.wait_for_timeout(600)
        assert page.get_by_test_id("kpi-mean-value").inner_text() == before and "year=" not in page.url
        assert page._errors == []
    finally:
        ctx.close()


def test_map_station_card_and_comparison(browser, base_url):
    comp = sorted(k for k, v in _default_eval()["stations"].items() if v["comparable"])
    a, b = comp[0], comp[1]
    ctx, page = open_page(browser, base_url, "lang=en", "geography")
    try:
        # the map draws one point per station that has data in the selection
        n = page.evaluate("""() => { const el = document.querySelector('[data-testid=map]'); const ch = echarts.getInstanceByDom(el);
            return ch.getOption().series[0].data.length; }""")
        assert n == page.locator("[data-testid='stations-table'] tbody tr").count()
        page.locator(f"[data-testid='stations-table'] tr[data-key='{a}']").click()
        page.wait_for_selector("[data-testid='station-title']")
        assert f"station={a}" in page.url and page.get_by_test_id("station-history").count() == 1
        page.select_option("[data-testid='f-compare']", b)
        page.wait_for_selector("[data-testid='compare-table']")       # analytical build: the two stations' period figures
        assert page.get_by_test_id("station-history").count() == 1 and "Coverage" in page.get_by_test_id("compare-table").inner_text()
        # clicking a district on the map selects it
        page.get_by_test_id("toggle-choropleth").check()
        page.wait_for_timeout(400)
        assert "choro=1" in page.url and page._errors == []
    finally:
        ctx.close()


def test_incomplete_year_and_reference_notes(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en&year=2026", "districts")
    try:
        assert "incomplete" in page.get_by_test_id("selection-note").inner_text()
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, "lang=en&net=reference&year=2024", "districts")
    try:
        t = page.get_by_test_id("selection-note").inner_text()
        assert "reference network of the public version is one monitor" in t and page.get_by_test_id("district-insufficient").count() == 1
    finally:
        ctx.close()


# ------------------------------------------------------------------ regressions of the review of fb6e78d (P1)
def _series_names(page, testid):
    return page.evaluate("""(tid) => { const el = document.querySelector(`[data-testid=${tid}]`); const ch = el && echarts.getInstanceByDom(el);
        return ch ? ch.getOption().series.map((s) => s.name).filter(Boolean) : null; }""", testid)


def test_district_without_data_is_never_filled_with_another_series(browser, base_url):
    """The reference network has no station in Auezov: every district view shows 'no data', never the city's series."""
    assert not any(s["district"] == "auezov" for s in META["stations"] if s["net"] == "reference")
    q = "lang=en&net=reference&year=2024&district=auezov"
    ctx, page = open_page(browser, base_url, q, "dynamics")
    try:
        # analytical build: no district daily series at all; never the city's series under the district's name
        assert page.get_by_test_id("daily-chart").count() == 0 and page.get_by_test_id("daily-unpublished").count() == 1
        assert "Auezov" not in (_series_names(page, "monthly-areas") or [])
        assert "no data" in page.get_by_test_id("dyn-months").inner_text()
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, q, "episodes")
    try:
        assert page.get_by_test_id("hist-empty").count() == 1 and page.get_by_test_id("top-empty").count() == 1
        assert page.get_by_test_id("top-days").count() == 0 and page.get_by_test_id("histogram").count() == 0
        assert page._errors == []
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, q, "overview")
    try:
        assert page.get_by_test_id("kpi-mean-value").inner_text().startswith("—")
        assert _series_names(page, "monthly-chart") == ["City (mean of districts)"]
        assert "Auezov: no data" in page.get_by_test_id("ov-dynamics").inner_text()
    finally:
        ctx.close()


def test_filter_scope_is_labelled(browser, base_url):
    """Overview: the district filter drives the KPI and the monthly chart (city + district); rankings, map and findings
    always cover all districts and say so."""
    d = META["findings"]["lowcost"]["districts_ranked"][-1][0]
    name = next(x["en"] for x in META["districts"] if x["id"] == d)
    ctx, page = open_page(browser, base_url, f"lang=en&district={d}", "overview")
    try:
        assert _series_names(page, "monthly-chart") == ["City (mean of districts)", name]
        assert f"Area: the city and {name}" in page.get_by_test_id("ov-dynamics").inner_text()
        for tid in ("ov-districts", "ov-map", "ov-findings"):
            assert "district filter does not apply here" in page.get_by_test_id(tid).inner_text(), tid
    finally:
        ctx.close()


def test_sparse_reference_names_stations_instead_of_ranking(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en&net=reference&year=2024", "overview")
    try:
        t = page.get_by_test_id("findings").inner_text()
        assert "too few to rank districts" in t and "cleanest air" not in t
        assert page.get_by_test_id("kpi-mean").inner_text().count("Stations:") == 1
    finally:
        ctx.close()


def test_same_months_button_uses_one_calendar_window(browser, base_url):
    """Years are compared on January .. the last complete month of the final year — the same dates in every year."""
    n = META["networks"]["lowcost"]
    w1, w2 = n["year_window"]
    ctx, page = open_page(browser, base_url, "lang=en", "dynamics")
    try:
        page.get_by_test_id("same-months").click()
        page.wait_for_selector("[data-testid='yearly-window']")
        page.wait_for_timeout(500)
        assert f"m1={w1}" in page.url or w1 == 1
        assert f"m2={w2}" in page.url and "year=all" in page.url
        t = page.get_by_test_id("yearly-window").inner_text()
        assert t.startswith("The same dates in every year")
        opt = page.evaluate("""() => { const ch = echarts.getInstanceByDom(document.querySelector('[data-testid=yearly-chart]'));
            const o = ch.getOption(); return { x: o.xAxis[0].data, city: o.series[0].data }; }""")
        first, last = dt.date.fromisoformat(n["first"]), dt.date.fromisoformat(n["last"])
        for label, v in zip(opt["x"], opt["city"]):
            y = int(label.rstrip("*"))
            complete = dt.date(y, w1, 1) >= first and (dt.date(y + (w2 == 12), w2 % 12 + 1, 1) - dt.timedelta(days=1)) <= last
            assert label.endswith("*") is (not complete), label
            py = res("lowcost", str(y), "all", w1, w2)["city"]
            assert (v is None) is (not py["comparable"]) and (v is None or v == pytest.approx(round(py["mean"], 2), abs=0.006)), label
            if not complete and py["n_days"]:
                assert str(y) in t
    finally:
        ctx.close()


def test_analytical_build_shows_precomputed_results(browser, base_url):
    """No station x day file is requested; KPIs, district values and the city daily chart come from results-*.json."""
    ctx, page = open_page(browser, base_url, "lang=en&year=2023&season=winter", "overview")
    try:
        urls = page.evaluate("performance.getEntriesByType('resource').map((e) => e.name)")
        assert not any("daily-" in u for u in urls) and any("results-lowcost.json" in u for u in urls)
        e = res("lowcost", "2023", "winter")
        assert page.get_by_test_id("kpi-mean-value").inner_text().startswith(f"{e['city']['mean']:.1f}")
        assert "applies to a full calendar year" in page.get_by_test_id("findings").inner_text()   # a season is never compared with the annual guideline
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, "lang=en&year=2024", "overview")
    try:
        assert "times the WHO annual guideline" in page.get_by_test_id("findings").inner_text()       # a whole calendar year
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, "lang=en&m1=3&m2=5", "overview")
    try:
        assert "precomputed selections" in page.get_by_test_id("selection-note").inner_text()
    finally:
        ctx.close()


# ------------------------------------------------------------------ owner feedback: map, 2025, whole period
def test_osm_map_is_opt_in_and_lazy(browser, base_url):
    """No external request before the reader enables the map; after it, Leaflet and OSM tiles in the Geography only."""
    ctx, page = open_page(browser, base_url, "lang=en", "geography")
    try:
        assert page.get_by_test_id("osm-gate").count() == 1 and page.get_by_test_id("map").count() == 1   # vector map meanwhile
        assert page._osm == [] and page._external == []
        assert not page.evaluate("typeof L !== 'undefined'")                                               # Leaflet not loaded
        page.get_by_test_id("osm-enable").click()
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        assert page._osm and all(u.startswith("https://tile.openstreetmap.org/") for u in page._osm)
        assert "OpenStreetMap" in page.locator(".leaflet-control-attribution").inner_text()
        assert page._external == [] and page._errors == []
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, "lang=en", "overview", osm=True)
    try:
        page.wait_for_timeout(500)
        assert page._osm == [] and not page.evaluate("typeof L !== 'undefined'")                            # only in Geography
    finally:
        ctx.close()


def test_osm_map_zooms_to_houses_layers_and_nearest_stations(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en&year=2024", "geography", osm=True)
    try:
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        n_paths = page.locator("[data-testid='osm-map'] .leaflet-overlay-pane path").count()
        assert n_paths > 20                                                         # sectors + station markers
        # houses: zoom 19 requests z=19 tiles
        page.evaluate("window.__qstatMap.setView([43.2380, 76.9450], 19, { animate: false })")
        page.wait_for_timeout(800)
        assert page.evaluate("window.__qstatMap.getZoom()") == 19 and any("/19/" in u for u in page._osm)
        # layers switch off / on
        page.get_by_test_id("layer-sectors").uncheck()
        page.evaluate("window.__qstatMap.setView([43.25, 76.92], 12, { animate: false })")
        page.wait_for_timeout(400)
        without = page.locator("[data-testid='osm-map'] .leaflet-overlay-pane path").count()
        page.get_by_test_id("layer-sectors").check()
        page.wait_for_timeout(300)
        assert page.locator("[data-testid='osm-map'] .leaflet-overlay-pane path").count() > without
        page.get_by_test_id("layer-districts").check()
        page.wait_for_timeout(300)
        assert page.locator("[data-testid='osm-map'] .leaflet-overlay-pane path").count() > without + 7
        # a chosen point shows the three nearest stations with values, distances and a card link
        page.evaluate("window.__qstatMap.fire('click', { latlng: L.latLng(43.2380, 76.9450) })")
        page.wait_for_selector("[data-testid='nearest-table']")
        rows = page.locator("[data-testid='nearest-table'] tbody tr")
        assert rows.count() == 3 and "not a measurement" in page.get_by_test_id("point-disclaimer").inner_text()
        key = rows.nth(0).get_attribute("data-key")
        g = res("lowcost", "2024")["geo"][key]                       # the map's default mode: available observations
        assert f"{g[0]:.1f}" in rows.nth(0).inner_text()
        rows.nth(0).locator("button").click()
        page.wait_for_timeout(600)
        assert f"station={key}" in page.url
        # the address search sends one request on submit only (none while typing)
        page.get_by_test_id("address-input").fill("Test street 10")
        page.wait_for_timeout(300)
        assert not any("nominatim" in u for u in page._osm)
        page.get_by_test_id("address-input").press("Enter")
        page.wait_for_selector("[data-testid='address-results'] button")
        assert sum("nominatim" in u for u in page._osm) == 1 and page._external == [] and page._errors == []
    finally:
        ctx.close()


def test_osm_map_follows_the_period_and_falls_back(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en&year=2024", "geography", osm=True)
    try:
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        a = page.evaluate("[...document.querySelectorAll('[data-testid=osm-map] .leaflet-overlay-pane path')].map((p) => p.getAttribute('fill')).join()")
        page.select_option("[data-testid='f-year']", "2026")
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        page.wait_for_timeout(500)
        b = page.evaluate("[...document.querySelectorAll('[data-testid=osm-map] .leaflet-overlay-pane path')].map((p) => p.getAttribute('fill')).join()")
        assert a and b and a != b                                                   # sectors and stations of 2026
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, "lang=en", "geography", osm=True, tiles_fail=True)
    try:
        page.wait_for_selector("[data-testid='osm-fallback']", timeout=15000)
        assert page.get_by_test_id("map").count() == 1                             # the vector map stays available
    finally:
        ctx.close()


@pytest.mark.parametrize("query", ["year=2025", "year=all"])
def test_incomplete_periods_are_viewable_and_marked(browser, base_url, query):
    """2025 and the whole period: descriptive values with the actual period, stations and completeness; no ranking and
    no comparison with the WHO annual guideline; strict year comparisons unchanged."""
    ctx, page = open_page(browser, base_url, f"lang=en&{query}", "overview")
    try:
        note = page.get_by_test_id("selection-note").inner_text()
        assert "Descriptive figures" in note and "completeness" in note and "hourly readings" in note
        y = query.split("=")[1]
        d = RES["lowcost"]["selections"][f"{y}|all|1-12"]["desc"]
        assert page.get_by_test_id("kpi-mean-value").inner_text().startswith(f"{d['city']['mean']:.1f}")
        assert "descriptive" in page.get_by_test_id("kpi-mean").inner_text()
        f = page.get_by_test_id("findings").inner_text()
        assert "descriptive values" in f and "times the WHO annual guideline" not in f
        assert "not a ranking" in page.get_by_test_id("ov-districts").inner_text()
        assert len([v for v in (page.evaluate("""() => { const ch = echarts.getInstanceByDom(document.querySelector('[data-testid=monthly-chart]'));
            return ch.getOption().series[0].data; }""")) if v is not None]) >= 3
    finally:
        ctx.close()
    ctx, page = open_page(browser, base_url, f"lang=en&{query}", "districts")
    try:
        assert "not a ranking" in page.get_by_test_id("ds-table").inner_text()
    finally:
        ctx.close()


# ------------------------------------------------------------------ final owner feedback (version 1.5)
def test_osm_toggle_three_cycles(browser, base_url):
    """Enable / disable the OpenStreetMap map three times without a reload: one Leaflet map at a time, no tile request
    while it is off, the switch always available, filters and the choice kept."""
    ctx, page = open_page(browser, base_url, "lang=en&year=all&season=heating", "geography")
    try:
        for cycle in range(3):
            page.get_by_test_id("osm-enable").click()
            page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
            assert page.locator(".leaflet-container").count() == 1, cycle
            assert page.evaluate("localStorage.getItem('qs-osm-map')") == "1"
            page.get_by_test_id("osm-disable").click()
            page.wait_for_selector("[data-testid='osm-gate']")
            n = len(page._osm)
            page.wait_for_timeout(600)
            assert page.locator(".leaflet-container").count() == 0 and len(page._osm) == n, cycle   # nothing while off
            assert page.get_by_test_id("map").count() == 1 and page.evaluate("localStorage.getItem('qs-osm-map')") is None
            assert "season=heating" in page.url and "year=all" in page.url
        assert page._errors == [] and page._external == []
    finally:
        ctx.close()


@pytest.mark.parametrize("query,key,min_desc", [("year=all&season=heating", "all|heating|1-12", 150), ("year=all&season=nonheating", "all|nonheating|1-12", 120),
                                               ("year=all", "all|all|1-12", 150), ("year=2025", "2025|all|1-12", 100), ("year=2024", "2024|all|1-12", 23)])
def test_map_modes_colour_stations_and_sectors(browser, base_url, query, key, min_desc):
    """Available observations (default): the stations with >= 30 valid days on >= 50 % of their operating period are
    coloured, with their sectors; strictly comparable data: only the strict comparable stations."""
    geo = res("lowcost", *([key.split("|")[0], key.split("|")[1]] if key.split("|")[1] != "all" else [key.split("|")[0]]))["geo"]
    assert len(geo) >= min_desc
    count = """() => { let st = 0, sec = 0; window.__qstatMap.eachLayer((l) => { if (l instanceof L.CircleMarker) { if (l.options.fillOpacity > 0.9) st++; }
        else if (l instanceof L.Polygon && !l.feature) sec++; }); return [st, sec]; }"""
    ctx, page = open_page(browser, base_url, f"lang=en&{query}", "geography", osm=True)
    try:
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        st, sec = page.evaluate(count)
        assert st == len(geo) and 0 < sec <= st, (st, sec)
        page.select_option("[data-testid='f-gmode']", "strict")
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        page.wait_for_timeout(400)
        sel = RES["lowcost"]["selections"][key]
        strict = sum(1 for e in sel["stations"].values() if e.get("comparable") and e.get("mean") is not None)
        assert page.evaluate(count)[0] == strict
        assert page._errors == []
    finally:
        ctx.close()


def test_map_popup_facts_and_dark_button(browser, base_url):
    ctx, page = open_page(browser, base_url, "lang=en&year=all&season=heating", "geography", osm=True, scheme="dark")
    try:
        page.wait_for_selector("[data-testid='osm-map'] .leaflet-tile-loaded", timeout=15000)
        page.evaluate("""() => { let mk = null; window.__qstatMap.eachLayer((l) => { if (!mk && l instanceof L.CircleMarker && l.options.fillOpacity > 0.9) mk = l; }); mk.openPopup(); }""")
        pop = page.get_by_test_id("station-popup")
        t = pop.inner_text()
        for w in ("Mean", "Valid days", "Observed", "Seasons with data", "Completeness in operating period", "Completeness in the whole selection", "not directly comparable"):
            assert w in t, w
        bg, fg = page.evaluate("""() => { const b = document.querySelector('[data-testid=station-popup] button'); const c = getComputedStyle(b); return [c.backgroundColor, c.color]; }""")
        assert bg != fg and fg != "rgb(255, 255, 255)"      # dark text on the light accent of the dark theme
    finally:
        ctx.close()


def test_monthly_chart_marks_incomplete_months(browser, base_url):
    """All years: January–April 2025 are incomplete months (hollow markers, tooltip with days and coverage); May 2025
    has no valid day and stays a gap; the WHO line is labelled as the 24-hour guideline."""
    ctx, page = open_page(browser, base_url, "lang=en&year=all", "overview")
    try:
        o = page.evaluate("""() => { const o = echarts.getInstanceByDom(document.querySelector('[data-testid=monthly-chart]')).getOption();
            return { x: o.xAxis[0].data, line: o.series[0].data, part: o.series[1].data, who: o.series[2].markLine.label.formatter }; }""")
        idx = {m: i for i, m in enumerate(o["x"])}
        sel = RES["lowcost"]["selections"]["all|all|1-12"]
        mon = (sel["desc"] if "desc" in sel else sel)["areas"]["city"]["monthly"]
        for ym, mean, n, tot in mon:
            i = [k for k, v in idx.items()][[x[0] for x in mon].index(ym)]
            j = idx[i]
            if mean is None:
                assert o["line"][j] is None and o["part"][j] is None, ym                  # a gap
            elif n / tot >= 0.75:
                assert o["line"][j] is not None and o["part"][j] is None, ym
            else:
                assert o["part"][j] is not None and o["line"][j] is None and n >= 7, ym   # incomplete, hollow marker
        may = [x for x in mon if x[0] == "2025-05"][0]
        assert may[1] is None and may[2] == 0
        assert "24-hour" in o["who"]
    finally:
        ctx.close()


def test_geo_descriptive_twin(browser, base_url):
    """calc.geoDescriptive (local builds) equals results.geo_values (public build) on the same daily data."""
    from src.almaty_air import results as RS
    first = dt.date(2024, 1, 1)
    days = [first + dt.timedelta(days=i) for i in range(500)]
    daily = {"a": {d: 10.0 + (i % 9) for i, d in enumerate(days[30:200])}, "b": {d: 40.0 for i, d in enumerate(days) if i % 3 == 0},
             "c": {d: 25.0 for d in days[300:320]}}
    stations = {k: {"district": "x", "provider": "clarity"} for k in daily}
    enc = {k: [(min(v) - first).days, [v.get(min(v) + dt.timedelta(days=i)) for i in range((max(v) - min(v)).days + 1)]] for k, v in daily.items()}
    ctx, page = open_page(browser, base_url)
    try:
        for season in ("all", "heating", "winter"):
            sel = M.selection(first, days[-1], "all", season)
            py = RS.geo_values(daily, stations, sel, season, first)
            js = page.evaluate("""async ([daily, st, season]) => { const C = await import('./sections/calc.js'); const cal = C.calendar(daily.first, daily.last);
                return C.geoDescriptive(daily, st, C.selection(cal, { season }), cal, season); }""",
                [{"first": first.isoformat(), "last": days[-1].isoformat(), "stations": enc}, [{"key": k} for k in daily], season])
            assert set(js) == set(py), season
            for k in py:
                assert js[k][0] == pytest.approx(py[k][0], abs=1e-3) and js[k][1] == py[k][1] and js[k][6] == py[k][6], (season, k)
                assert js[k][2] == pytest.approx(py[k][2], abs=1e-3) and js[k][4:6] == py[k][4:6]
    finally:
        ctx.close()


def test_mobile_layout(browser, base_url):
    for tab in ("overview", "geography", "seasonality", "quality"):
        ctx, page = open_page(browser, base_url, "lang=ru", tab, width=390, mobile=True)
        try:
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), tab
            assert page._errors == []
        finally:
            ctx.close()


@pytest.mark.parametrize("name,query,tab,width,scheme,mobile", [
    ("desktop-light-overview", "lang=ru", "overview", 1366, "light", False),
    ("desktop-dark-overview", "lang=en", "overview", 1366, "dark", False),
    ("mobile-overview", "lang=ru", "overview", 390, "light", True),
    ("geography", "lang=ru", "geography", 1366, "light", False),
    ("geography-station", "lang=ru&station=clarity-DIWEV3860&cmp=clarity-DMKZM8328", "geography", 1366, "light", False),
    ("seasonality", "lang=ru", "seasonality", 1366, "light", False),
    ("districts", "lang=ru", "districts", 1366, "light", False),
    ("quality-en-dark", "lang=en", "quality", 1366, "dark", False),
    ("report-2025", "lang=ru&year=2025", "overview", 1366, "light", False),
])
def test_screenshots(browser, base_url, name, query, tab, width, scheme, mobile):
    SHOTS.mkdir(parents=True, exist_ok=True)
    ctx, page = open_page(browser, base_url, query, tab, width=width, scheme=scheme, mobile=mobile)
    try:
        page.wait_for_timeout(800)
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=True)
        assert page._errors == []
    finally:
        ctx.close()
