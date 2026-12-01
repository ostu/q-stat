"""Almaty air quality (new 2026 study): calculation rules with known results, ETL cleaning steps, prepared data,
texts and site integration. Browser checks: tests/e2e/test_almaty_air_ui.py.

Formula tests need nothing but the code. Data tests read the committed results of the analytical build
(web/reports/almaty-air/data: precomputed selections, no station x day series).
The determinism test rebuilds from the raw cache (data/raw/almaty-air, outside Git) and is skipped without it."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import tomllib
from pathlib import Path

import pytest

from src.almaty_air import etl, metrics as M
from src.almaty_air import build as B

ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "web" / "reports" / "almaty-air"
DATA = REPORT / "data"
D = dt.date


def meta():
    return json.loads((DATA / "meta.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------ time
def test_local_time_change_2024():
    # 2024-02-29 17:00 UTC = 23:00 at UTC+6; 18:00 UTC = 23:00 at UTC+5 (clocks went back at 00:00 on 1 March)
    h1 = etl.hour_index(dt.datetime(2024, 2, 29, 17))
    h2 = etl.hour_index(dt.datetime(2024, 2, 29, 18))
    assert etl.local_offset(h1) == 6 and etl.local_offset(h2) == 5
    assert etl.local_time(h1) == dt.datetime(2024, 2, 29, 23) == etl.local_time(h2)
    assert etl.local_day(etl.hour_index(dt.datetime(2024, 2, 29, 19))) == D(2024, 3, 1)
    assert etl.local_day(etl.hour_index(dt.datetime(2023, 12, 31, 18))) == D(2024, 1, 1)   # UTC+6 before the change
    assert etl.local_day(etl.hour_index(dt.datetime(2025, 12, 31, 19))) == D(2026, 1, 1)   # UTC+5 after it
    assert etl.day_hours(D(2024, 2, 29)) == 25 and etl.day_hours(D(2024, 3, 1)) == 24
    # the local day of 29 Feb 2024 really spans 25 UTC hours
    hours = [h for h in range(etl.hour_index(dt.datetime(2024, 2, 28)), etl.hour_index(dt.datetime(2024, 3, 2))) if etl.local_day(h) == D(2024, 2, 29)]
    assert len(hours) == 25


def test_aai_times_are_utc_plus_5():
    # an AAI row stamped 2023-06-01 05:00 (UTC+5) is 00:00 UTC, i.e. 06:00 local (UTC+6) on the same day
    t = dt.datetime(2023, 6, 1, 5) - dt.timedelta(hours=etl.AAI_OFFSET_H)
    h = etl.hour_index(t)
    assert etl.hour_dt(h) == dt.datetime(2023, 6, 1, 0) and etl.local_time(h) == dt.datetime(2023, 6, 1, 6)


# ------------------------------------------------------------------------------------------------ day completeness
@pytest.mark.parametrize("n,day,interval,ok", [
    (18, D(2024, 5, 1), 1, True), (17, D(2024, 5, 1), 1, False),
    (9, D(2021, 5, 1), 2, True), (8, D(2021, 5, 1), 2, False),          # AirKaz, readings every 2 h
    (19, D(2024, 2, 29), 1, True), (18, D(2024, 2, 29), 1, False),      # 25-hour local day: 75 % of 25 = 18.75
])
def test_day_valid(n, day, interval, ok):
    assert M.day_valid(n, day, interval) is ok


def test_missing_hours_are_not_zero():
    # a day with 18 readings of 20 µg/m³ has the daily mean 20 (not 20 * 18 / 24 = 15)
    s = etl.Station("x", "clarity", "x", "x", 43.2, 76.9, "aai",
                    hours={etl.hour_index(dt.datetime(2024, 5, 1, 0)) + i: 20.0 for i in range(18)}, interval={})
    vals, nread, status = B.daily_values(s)
    assert list(vals.values()) == [20.0] and status == {"valid": 1, "incomplete": 0}


# ------------------------------------------------------------------------------------------------ percentiles, means, shares
def test_percentile_type7():
    assert M.percentile([1, 2, 3, 4], 50) == 2.5
    assert M.percentile([1, 2, 3, 4], 90) == pytest.approx(3.7)
    assert M.percentile([10, 20, 30, 40, 50], 95) == pytest.approx(48)
    assert M.percentile([7], 95) == 7 and M.percentile([], 50) is None


def test_summary_shares_use_valid_days_as_denominator():
    s = M.summary([10, 20, 16, 40, 80])
    assert s["n_days"] == 5 and s["mean"] == 33.2 and s["median"] == 20
    assert s["above_15"] == 4 and s["share_15"] == 0.8          # 16 > 15 counts, 10 does not
    assert s["above_37.5"] == 2 and s["share_37.5"] == 0.4
    assert s["above_75"] == 1


# ------------------------------------------------------------------------------------------------ selections and coverage
def test_selection_seasons_cross_new_year():
    first, last = D(2023, 1, 1), D(2025, 12, 31)
    w = M.selection(first, last, "2025", "winter")
    assert w[0] == D(2024, 12, 1) and w[-1] == D(2025, 2, 28) and len(w) == 31 + 31 + 28
    h = M.selection(first, last, "2025", "heating")
    assert h[0] == D(2024, 11, 1) and h[-1] == D(2025, 3, 31)
    m = M.selection(first, last, "2024", "all", 1, 3)
    assert m[0] == D(2024, 1, 1) and m[-1] == D(2024, 3, 31) and len(m) == 91
    assert len(M.selection(first, last, "2024")) == 366


def test_summer_only_station_is_not_comparable_with_a_year():
    year = M.selection(D(2024, 1, 1), D(2024, 12, 31), "2024")
    summer = {d for d in year if d.month in (5, 6, 7, 8, 9)}
    all_year = {d for d in year if d.day != 1}                      # 12 missing days, every month mostly covered
    assert M.comparable(summer, year)[0] is False
    assert M.comparable(all_year, year)[0] is True
    # 80 % of the year but one month missing entirely -> not comparable
    no_march = {d for d in year if d.month != 3}
    ok, cov = M.comparable(no_march, year)
    assert cov > 0.9 and ok is False
    # 74 % of days -> not comparable even when every month has > 50 %
    s74 = {d for i, d in enumerate(year) if i % 100 < 74}
    assert M.comparable(s74, year)[0] is False


def test_district_and_city_aggregation():
    days = [D(2024, 1, 1), D(2024, 1, 2)]
    daily = {"a": {days[0]: 10.0, days[1]: 30.0}, "b": {days[0]: 20.0}, "c": {days[0]: 100.0, days[1]: 50.0}}
    stations = {"a": {"district": "d1"}, "b": {"district": "d1"}, "c": {"district": "d2"}}
    ser = M.area_daily(daily, ["a", "b"], days)
    assert ser[days[0]] == (15.0, 2) and ser[days[1]] == (30.0, 1)    # equal weight per station, missing = absent
    city = M.city_daily({"d1": ser, "d2": M.area_daily(daily, ["c"], days)})
    assert city[days[0]] == (57.5, 2)                                 # equal weight per district, not per station
    # with three districts a city-day needs two of them
    city3 = M.city_daily({"d1": {days[0]: (1, 1)}, "d2": {days[1]: (2, 1)}, "d3": {days[1]: (4, 1)}})
    assert days[0] not in city3 and city3[days[1]] == (3.0, 2)
    ev = M.evaluate(daily, stations, days)
    assert ev["stations"]["b"]["comparable"] is False                 # 1 of 2 days = 50 % < 75 %
    assert set(ev["district_series"]) == {"d1", "d2"}
    assert ev["district_series"]["d1"][days[0]] == (10.0, 1)          # only comparable stations enter the district


def test_episodes_break_on_missing_day():
    days = [D(2024, 1, 1) + dt.timedelta(days=i) for i in range(8)]
    series = {days[0]: 60, days[1]: 70, days[2]: 80, days[4]: 90, days[5]: 90, days[6]: 90, days[7]: 10}
    assert M.episodes(series, days, 50) == [(days[0], days[2], 3), (days[4], days[6], 3)]
    assert M.episodes(series, days, 85) == [(days[4], days[6], 3)]
    assert M.episodes({days[0]: 60, days[1]: 60}, days, 50) == []      # 2 days < 3


# ------------------------------------------------------------------------------------------------ cleaning steps
def test_dedupe_and_ranges():
    log = etl.Log()
    hours = etl.dedupe([(1, 10.0), (1, 99.0), (2, -1.0), (3, 1000.0), (4, 999.9)], "lowcost", log)
    assert hours == {1: 10.0, 2: -1.0, 3: 1000.0, 4: 999.9}
    hours = etl.range_checks(hours, "lowcost", log)
    assert hours == {1: 10.0, 4: 999.9}
    assert log.c[("lowcost", "duplicate_hour")] == 1 and log.c[("lowcost", "negative")] == 1 and log.c[("lowcost", "above_cap")] == 1


def test_stuck_and_dead_channels():
    base = etl.hour_index(dt.datetime(2024, 6, 1))
    stuck = {base + i: 7.0 for i in range(24)}                         # 24 identical hours -> frozen
    short = {base + 100 + i: 7.0 for i in range(23)}                   # 23 -> kept
    assert etl.stuck_runs({**stuck, **short}) == set(stuck)
    two_h = {base + 2 * i: 5.0 for i in range(12)}                     # AirKaz: 12 readings 2 h apart = 23 h
    assert etl.stuck_runs(two_h, max_gap=2) == set()
    mid = etl.hour_index(dt.datetime(2024, 5, 31, 19))                # local midnight of 1 June 2024 (UTC+5)
    low = {mid + d * 24 + h: 0.5 for d in range(10) for h in range(24)}
    assert len(etl.dead_days(low)) == 10                               # 10 days of median < 1 within 30 days
    assert etl.dead_days({k: v for k, v in low.items() if k < mid + 9 * 24}) == set()    # 9 days -> kept


def test_native_interval_only_for_airkaz():
    base = etl.hour_index(dt.datetime(2021, 4, 1))
    hours = {base + 2 * i: 10.0 for i in range(12 * 30)}
    assert set(etl.native_interval(hours, "airkaz").values()) == {2}
    assert set(etl.native_interval(hours, "clarity").values()) == {1}


def test_station_move_splits():
    rows = [(1, 10.0, 43.2, 76.9), (2, 11.0, 43.2001, 76.9001), (3, 12.0, 43.21, 76.9)]   # last one ~1.1 km away
    parts = etl.split_moves("ag-1", {"provider": "airgradient", "source_id": "1", "name": "x", "origin": "aai", "rows": rows})
    assert [p["key"] for p in parts] == ["ag-1~1", "ag-1~2"] and len(parts[0]["rows"]) == 2


def test_point_in_polygon_with_hole():
    from src.almaty_air import boundaries as BD
    outer = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
    hole = [(4, 4), (6, 4), (6, 6), (4, 6), (4, 4)]
    assert BD.point_in_polygon(1, 1, [outer, hole]) and not BD.point_in_polygon(5, 5, [outer, hole])
    assert BD.stitch([[(0, 0), (1, 0)], [(1, 1), (1, 0)], [(1, 1), (0, 0)]])[0][0] == (0, 0)


def _airdata_fixture(tmp_path, monkeypatch):
    """A tiny AirData.kz file: a confirmed Kazhydromet post (56), an unconfirmed address post (155), the US Embassy."""
    import gzip
    d = tmp_path / "airdata_pm25"
    d.mkdir()
    head = "datetime_utc,station_id,station_name,source,lat,lon,value_ugm3,raw_value,raw_unit,conversion_note,cluster_id,cluster_name\n"
    rows = ["2024-05-01 00:00:00+00:00,kgmt_56,PCP #1,kgmt,43.22,76.92,20.0,0.02,mg/m3,,,",
            "2024-05-01 00:00:00+00:00,kgmt_155,НИИ астрофизики,kgmt,43.17,76.96,21.0,0.021,mg/m3,,,",
            "2024-05-01 00:00:00+00:00,kgmt_300,Ерменсай,kgmt_auto,43.17,76.91,22.0,0.022,mg/m3,,,",
            "2024-05-01 00:00:00+00:00,oaq_8876,Almaty,openaq,43.25,76.93,23.0,23.0,µg/m³,,,"]
    with gzip.open(d / "almaty_pm25.csv.gz", "wt", encoding="utf-8") as f:
        f.write(head + "\n".join(rows) + "\n")
    monkeypatch.setattr(etl, "RAW", tmp_path)


def test_unconfirmed_kazhydromet_posts_are_not_reference(tmp_path, monkeypatch):
    """Review of fb6e78d, P1: posts 155, 157, 159, 299, 300 repeat nearby AirKaz sensors — never reference monitors."""
    _airdata_fixture(tmp_path, monkeypatch)
    assert etl.KGMT_UNCONFIRMED == {"155", "157", "159", "299", "300"}
    log = etl.Log()
    full = etl.read_airdata(log, "full")
    assert set(full) == {"kgm-56", "us-embassy"}
    assert log.c[("reference", "kgmt_unconfirmed_instrument")] == 2


def test_licensed_profile_keeps_only_licensed_reference(tmp_path, monkeypatch):
    """Licensed-only build: no Kazhydromet series (no explicit right of further distribution); the US Embassy monitor stays."""
    _airdata_fixture(tmp_path, monkeypatch)
    log = etl.Log()
    pub = etl.read_airdata(log, "licensed")
    assert set(pub) == {"us-embassy"}
    assert log.c[("reference", "not_licensed_for_publication")] == 1


def test_years_are_compared_on_the_same_calendar_window():
    """Review of fb6e78d, P1: every year is cut at the same month, the last one complete in the final year of data."""
    first, last = D(2019, 1, 10), D(2026, 10, 19)
    assert B.year_window(first, last) == (1, 9)                       # October 2026 is incomplete -> January–September
    assert B.year_window(first, D(2026, 10, 31)) == (1, 10)
    assert B.year_window(first, D(2026, 12, 31)) == (1, 12)
    assert B.window_complete(2024, 1, 9, first, last) and B.window_complete(2026, 1, 9, first, last)
    assert not B.window_complete(2019, 1, 9, first, last)               # data start on 10 January 2019
    assert B.complete_months(2024, D(2024, 4, 24), D(2025, 10, 10)) == (5, 12)
    assert B.complete_months(2025, D(2024, 4, 24), D(2025, 10, 10)) == (1, 9)
    # the same dates in every year: the selections differ only in the year
    for y in (2024, 2026):
        sel = M.selection(first, last, str(y), "all", 1, 9)
        assert (sel[0].month, sel[0].day, sel[-1].month, sel[-1].day) == (1, 1, 9, 30)


def test_default_period_falls_back_to_complete_months():
    ok = {"city": {"comparable": True}, "districts": {str(i): {"comparable": True} for i in range(8)}}
    bad = {"city": {"comparable": False}, "districts": {}}
    first, last = D(2024, 4, 24), D(2025, 10, 10)
    # no full year -> the latest year whose complete months (>= 6) support a ranking
    assert B.default_period({2024: bad, 2025: bad}, first, last, lambda sel: ok) == {"year": 2025, "m1": 1, "m2": 9}
    assert B.default_period({2024: bad, 2025: bad}, first, last, lambda sel: bad) is None
    # a full year that supports a ranking wins
    assert B.default_period({2023: ok, 2024: bad}, D(2023, 1, 1), D(2024, 6, 1), lambda sel: ok) == {"year": 2023, "m1": 1, "m2": 12}


# ------------------------------------------------------------------------------------------------ prepared data
def results(net: str) -> dict:
    return json.loads((DATA / f"results-{net}.json").read_text(encoding="utf-8"))


SUMMARY_KEYS = {"comparable", "coverage", "n_days", "mean", "median", "p90", "p95", "max", "stations", "districts", "hidden", "hidden_comparable",
                *(f"{p}_{t}" for p in ("above", "share") for t in M.DAILY_THRESHOLDS)}


def test_analytical_build_publishes_no_station_series():
    """The published (analytical) build holds own statistical results only: no hourly values, no station x day or
    station x month series; daily series exist only for the city (low-cost, >= 3 districts); district areas carry
    monthly means, histogram counts, the ten worst days and episode runs (ALMATY_AIR_DATA_SOURCES §6)."""
    m = meta()
    assert m["profile"] == "analytical" and m["precomputed"] is True
    assert not list(DATA.glob("daily-*.json"))
    for net in ("lowcost", "reference"):
        r = results(net)
        assert r["selections"] and [1, 12] in r["ranges"]
        for k, sel in r["selections"].items():
            for e in [*sel["stations"].values(), *sel["districts"].values(), sel["city"]]:
                assert set(e) <= SUMMARY_KEYS and not any(isinstance(v, list) for v in e.values()), k
            assert set(sel["areas"]) <= {"city", *sel["districts"]}
            for name, a in sel["areas"].items():
                assert set(a) == {"monthly", "hist", "top", "eps"} and len(a["top"]) <= 10
                # dated values: only the city's (>= 3 districts per day); districts publish none
                assert all(n >= 3 for _, _, n in a["top"]) if name == "city" else a["top"] == [], (k, name)
            assert not any("max" in e for e in sel["stations"].values())
            if "cseries" in sel:
                assert net == "lowcost" and sel["city"]["districts"] >= 3, k
    # station metadata: coverage counts only (valid days, readings per month), no concentration values
    for s in m["stations"]:
        assert all(isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) for x in v) for v in s["months"].values())


def test_results_twin_of_the_daily_rules():
    """results.py gives what metrics.evaluate + the calc.js twins (monthly, histogram, episodes) give on daily data."""
    from src.almaty_air import results as RS
    days = [D(2024, 1, 1) + dt.timedelta(days=i) for i in range(60)]
    daily = {"a": {d: 10.0 + (i % 7) * 10 for i, d in enumerate(days)}, "b": {d: 40.0 for d in days[:50]},
             "c": {d: 5.0 + i for i, d in enumerate(days) if i % 9}}
    st = {"a": {"district": "x"}, "b": {"district": "x"}, "c": {"district": "y"}}
    sel = M.selection(days[0], days[-1], "2024")
    ev = M.evaluate(daily, st, sel)
    r = RS.evaluate(daily, {k: {**v, "provider": "clarity"} for k, v in st.items()}, sel, days[0], "year", city_daily=True)
    assert r["city"]["mean"] == pytest.approx(ev["city"]["mean"], abs=1e-3)
    assert {k: v["comparable"] for k, v in r["stations"].items()} == {k: v["comparable"] for k, v in ev["stations"].items()}
    x = r["areas"]["x"]
    # "y" rests on one station: its monthly series is not published, and neither is that of "x" (the only other
    # district), so that city minus the other districts cannot give "y"
    assert r["areas"]["y"]["monthly"] is None and x["monthly"] is None
    c = r["areas"]["city"]
    jan = [v for d, (v, _) in ev["city_series"].items() if d.month == 1]
    assert c["monthly"][0][0] == "2024-01" and c["monthly"][0][1] == pytest.approx(sum(jan) / len(jan), abs=0.01)
    assert sum(x["hist"]) == len(ev["district_series"]["x"])
    assert x["top"] == []                                  # districts publish no dated values
    assert len(x["eps"]["37.5"]) == len(M.episodes({d: v for d, (v, _) in ev["district_series"]["x"].items()}, sel, 37.5))
    # the city daily series is published only when it combines >= 3 districts (here: 2 -> not published)
    assert ("cseries" in r) is (ev["city"]["districts"] >= RS.MIN_CITY_DISTRICTS) and "cseries" not in r


def test_local_copies_are_outside_git():
    """The full and licensed-only builds are written under data/ (ignored by the allowlist .gitignore), never under web/."""
    for p in ("full", "licensed"):
        assert B.report_dir(p).relative_to(ROOT).parts[0] == "data"
    assert B.report_dir(B.PUBLISHED) == REPORT
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "\n/*\n" in gi and "!/data" not in gi


def test_published_files_and_manifest():
    man = json.loads((DATA / "manifest.json").read_text(encoding="utf-8"))
    total = 0
    for f, e in man["files"].items():
        b = (DATA / f).read_bytes()
        assert hashlib.sha256(b).hexdigest() == e["sha256"], f
        total += len(b)
    assert total < 5_000_000                                           # aggregates only, no hourly observations
    assert set(man["files"]) == {"meta.json", "districts.json", "results-lowcost.json", "results-reference.json",
                                 "profiles-lowcost.json", "profiles-reference.json"}


def test_meta_consistency():
    m = meta()
    ids = {d["id"] for d in m["districts"]}
    assert ids == {"alatau", "almaly", "auezov", "bostandyk", "zhetysu", "medeu", "nauryzbay", "turksib"}
    for s in m["stations"]:
        assert s["district"] in ids and s["net"] in ("lowcost", "reference")
        assert 43.0 < s["lat"] < 43.5 and 76.6 < s["lon"] < 77.3
    for net in ("lowcost", "reference"):
        keys = {s["key"] for s in m["stations"] if s["net"] == net}
        for sel in results(net)["selections"].values():
            assert set(sel["stations"]) <= keys
            assert all(0 <= (e.get("mean") or 0) < 1000 for e in sel["stations"].values())
    # no network mixing: a station belongs to exactly one network, providers match networks
    prov = {"lowcost": {"clarity", "airgradient"}, "reference": {"us_embassy"}}     # public build: no AirKaz, no Kazhydromet
    assert all(s["provider"] in prov[s["net"]] for s in m["stations"])
    assert not any(s["key"].startswith(tuple(f"kgm-{n}" for n in etl.KGMT_UNCONFIRMED)) for s in m["stations"])
    dp = m["networks"]["lowcost"]["default"]
    assert m["default"] == {"net": "lowcost", **dp}
    first, last = D.fromisoformat(m["networks"]["lowcost"]["first"]), D.fromisoformat(m["networks"]["lowcost"]["last"])
    assert B.window_complete(dp["year"], dp["m1"], dp["m2"], first, last)


def test_precomputed_selections_match_the_year_tables():
    """The year tables of meta.json and the precomputed selections come from the same evaluation."""
    m = meta()
    for net in ("lowcost", "reference"):
        r = results(net)
        for y, pub in m["years"][net].items():
            sel = r["selections"][f"{y}|all|1-12"]
            assert sel["city"]["comparable"] == pub["city"]["comparable"]
            if pub["city"]["mean"] is not None:
                assert sel["city"]["mean"] == pytest.approx(pub["city"]["mean"], abs=1e-3)
            assert sorted(k for k, v in sel["stations"].items() if v["comparable"]) == pub["comparable_stations"]
    f = m["findings"]["lowcost"]
    d = m["default"]
    assert results("lowcost")["selections"][f"{d['year']}|all|{d['m1']}-{d['m2']}"]["city"]["mean"] == pytest.approx(f["city"]["mean"], abs=1e-3)


def test_yearly_findings_use_one_window():
    """Answers compare years on the same months; years whose window is not covered are flagged (complete = false)."""
    m = meta()
    for net, f in m["findings"].items():
        w1, w2 = f["window"]
        n = m["networks"][net]
        first, last = D.fromisoformat(n["first"]), D.fromisoformat(n["last"])
        assert [w1, w2] == n["year_window"] and (w1, w2) == B.year_window(first, last)
        assert [w1, w2] in results(net)["ranges"]
        for y, v in f["yearly"].items():
            assert v["complete"] is B.window_complete(int(y), w1, w2, first, last)
            if v["complete"]:
                assert v["from"] == f"{y}-{w1:02d}-01" and v["to"] == B.month_end(int(y), w2).isoformat()


def test_incomplete_year_is_flagged():
    m = meta()
    for net, n in m["networks"].items():
        last = D.fromisoformat(n["last"])
        first = D.fromisoformat(n["first"])
        assert (last.year in n["full_years"]) is (last == D(last.year, 12, 31))
        assert (first.year in n["full_years"]) is (first == D(first.year, 1, 1) and last >= D(first.year, 12, 31))
        assert 2026 not in n["full_years"]


def test_aai_comparison_is_separate_from_charts():
    m = meta()
    a = m["aai2025"]
    assert a["districts"]["turksib"] == 46.8 and a["districts"]["bostandyk"] == 22.1 and a["city"] == 31.2
    # the published numbers never appear as chart values: the 2025 results hold Q-Stat's own values
    sel = results("lowcost")["selections"]["2025|all|1-12"]
    assert sel["districts"].get("turksib", {}).get("mean") != 46.8
    assert a["spearman_indicative"] is None or -1 <= a["spearman_indicative"] <= 1 and a["spearman_indicative"] > 0.5


def test_study_card_numbers_match_data():
    s = tomllib.loads((ROOT / "site" / "content" / "studies" / "almaty-air.toml").read_text(encoding="utf-8"))
    m = meta()
    low = sum(1 for x in m["stations"] if x["net"] == "lowcost")
    ref = sum(1 for x in m["stations"] if x["net"] == "reference")
    k = s["kpis"]["ru"]
    assert k[0].startswith(f"{low + ref} станции") and f"{low} недорогих" in k[0] and f"{ref} эталонная" in k[0]
    f = m["findings"]["lowcost"]
    rk = dict(f["districts_ranked"])
    assert f"Бостандыкский {rk['bostandyk']:.1f}".replace(".", ",") in k[1] and f"Турксибского {rk['turksib']:.1f}".replace(".", ",") in k[1]
    st = f["season_stability"]
    assert f"{st['winter_city'] / st['summer_city']:.1f}".replace(".", ",") in k[2] and str(f["year"]) in k[1]


# ------------------------------------------------------------------------------------------------ texts and code
def test_i18n_parity_and_used_keys():
    ru = json.loads((REPORT / "i18n" / "ru.json").read_text(encoding="utf-8"))
    en = json.loads((REPORT / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert set(ru) == set(en)
    for k in ru:
        assert set(re.findall(r"\{(\w+)\}", ru[k])) == set(re.findall(r"\{(\w+)\}", en[k])), k
    code = "".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    # keys of the report code (prefixes such as 'tab_' + id are checked below) + those of the shared shell it uses
    used = {k for k in re.findall(r"i18n\.t\('([a-z0-9_]+)'", code) if not k.endswith("_")} | {"language", "theme", "sections"}
    dynamic_prefixes = ("tab_", "net_", "src_", "season_", "prov_", "reason_", "stage_", "origin_", "m_")
    missing = {k for k in used if k not in ru}
    assert not missing, missing
    for p in dynamic_prefixes:
        assert any(k.startswith(p) for k in ru), p
    assert "µg/m³" not in "".join(ru.values()).replace("мкг/м³", "")   # Russian texts use мкг/м³


def test_report_makes_no_external_requests_and_has_csp():
    html = (REPORT / "index.html").read_text(encoding="utf-8")
    assert "script-src 'self'" in html and "<script>" not in html
    code = "".join(p.read_text(encoding="utf-8") for p in REPORT.rglob("*.js"))
    assert not re.search(r"fetch\(['`\"]https?://", code)
    assert "http://" not in code.replace("http://localhost", "")


@pytest.mark.skipif(not (ROOT / "data" / "raw" / "almaty-air" / "airdata_pm25").exists(), reason="raw cache data/raw/almaty-air not present")
def test_build_is_deterministic(tmp_path):
    B.build(out=tmp_path, log=lambda *a: None)
    for f in ("meta.json", "results-lowcost.json", "results-reference.json", "profiles-lowcost.json", "districts.json"):
        assert (tmp_path / f).read_bytes() == (DATA / f).read_bytes(), f


def test_site_integration():
    from src.site import config as C
    pub = tomllib.loads((ROOT / "site" / "publish.toml").read_text(encoding="utf-8"))
    assert "almaty-air" in C.REPORT_IDS and pub["reports"]["almaty-air"] == "full"
    sm = C.PROFILES["production"] / "sitemap.xml"
    if sm.exists():
        assert "https://q-stat.ru/reports/almaty-air/" in sm.read_text(encoding="utf-8")
