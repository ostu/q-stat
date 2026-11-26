"""Unit and invariant tests for the coronavirus pipeline (CORONAVIRUS_METRIC_SPEC §10)."""
import datetime as dt
import json
import math

import pytest

from src.coronavirus import metrics as M
from src.coronavirus.sources import SOURCES

# Independent reference values (Stage 1 diagnostic, stdlib script, final JHU files)
GLOBAL_CHECKPOINTS = {
    "2020-04-24": (2_820_291, 217_313),
    "2021-08-04": (200_758_588, 4_283_016),
    "2021-12-31": (288_728_291, 5_469_019),
    "2022-12-31": (660_463_792, 6_693_376),
    "2023-03-09": (676_570_149, 6_881_802),
}
MULTI_ROW = ["AUS", "CAN", "CHN", "FRA", "GBR", "NLD", "DNK", "NZL"]


def test_sources_are_pinned_and_locked():
    lock = json.loads((__import__("pathlib").Path(__file__).parents[1] / "src/coronavirus/sources.lock.json").read_text())
    for s in SOURCES:
        assert s.id in lock and len(lock[s.id]["sha256"]) == 64
        assert lock[s.id]["url"] == s.url
    jhu = [s for s in SOURCES if s.id.startswith("jhu_")]
    assert all("/4360e50" in s.url or "_2020" in s.id or "_2021" in s.id for s in jhu)


def test_period_and_weeks(built):
    d = built["dates"]
    assert d[0] == dt.date(2020, 1, 22) and d[-1] == dt.date(2023, 3, 9) and len(d) == 1143
    assert all((d[i] - d[i - 1]).days == 1 for i in range(1, len(d)))
    w = built["weeks"]
    assert len(w) == 164 and w[0] == dt.date(2020, 1, 20) and w[-1] == dt.date(2023, 3, 6)
    assert all(x.weekday() == 0 for x in w)
    assert [i for i, p in enumerate(built["partial"]) if p] == [0, 163]


@pytest.mark.parametrize("date,expected", GLOBAL_CHECKPOINTS.items())
def test_global_checkpoints(built, date, expected):
    i = built["dates"].index(dt.date.fromisoformat(date))
    cases = sum(v[i] for v in built["conf"].values())
    deaths = sum(v[i] for v in built["deaths"].values())
    assert (cases, deaths) == expected


def test_weekly_sums_equal_cumulative(built):
    for uid, s in built["wk"].items():
        assert sum(s["nc"]) == s["cc"][-1] == built["conf"][uid][-1]
        assert sum(s["nd"]) == s["cd"][-1] == built["deaths"][uid][-1]
    g = built["glob"]
    assert sum(g["nc"]) == 676_570_149 and sum(g["nd"]) == 6_881_802


def test_weekly_equals_sum_of_daily(built):
    dates, weeks = built["dates"], built["weeks"]
    wk_of = [weeks.index(M.week_start(d)) for d in dates]
    for uid in ("USA", "FRA", "RUS", "PER", "AUS"):
        daily = M.daily_new(built["conf"][uid])
        acc = [0] * len(weeks)
        for i, v in enumerate(daily):
            acc[wk_of[i]] += v
        assert acc == built["wk"][uid]["nc"]


def test_negative_corrections_are_kept(built):
    fra = M.daily_new(built["conf"]["FRA"])
    i = built["dates"].index(dt.date(2021, 5, 20))
    assert fra[i] == -348_840                       # largest country-level correction in JHU
    assert built["neg_c"]["total_negative_days"] == 171 and built["neg_c"]["units_affected"] == 84
    assert built["neg_d"]["total_negative_days"] == 199 and built["neg_d"]["units_affected"] == 80
    # a week containing a net correction stays negative (not clipped)
    assert any(v < 0 for s in built["wk"].values() for v in s["nc"])


def test_province_aggregation_and_no_double_counting(built):
    rows = built["conf_rows"]
    units = built["units"]
    for uid in MULTI_ROW:
        u = units[uid]
        assert len(u.rows) > 1
        assert built["conf"][uid][-1] == sum(rows[k][-1] for k in u.rows)
    assigned = [k for u in units.values() for k in u.rows]
    assert len(assigned) == len(set(assigned)) == len(rows)
    assert sum(v[-1] for v in built["conf"].values()) == sum(v[-1] for v in rows.values())
    members = [m for u in units.values() for m in u.members]
    assert len(members) == len(set(members)), "an ISO3 territory belongs to two units"


def test_special_units_and_territories(built):
    units = built["units"]
    specials = {u.id for u in units.values() if u.type == "special"}
    assert specials == {"QS_DIAMOND_PRINCESS", "QS_MS_ZAANDAM", "QS_OLYMPICS_2020", "QS_OLYMPICS_2022", "ATA"}
    assert set(units["USA"].members) == {"USA", "PRI", "GUM", "ASM", "MNP", "VIR"}
    assert set(units["CHN"].members) == {"CHN", "HKG", "MAC"}
    assert "XKX" in units and units["XKX"].pop[2020] > 1_500_000       # Kosovo XKS -> XKX
    assert units["TWN"].pop[2020] > 20_000_000
    assert len([u for u in units.values() if u.type == "country"]) == 196


def test_population_denominators(built):
    for u in built["units"].values():
        if u.type == "country":
            assert all(u.pop[y] > 0 for y in (2020, 2021, 2022, 2023)), u.id
    fra = built["units"]["FRA"]
    assert fra.pop[2020] > 67_000_000          # metropolitan + overseas areas listed by JHU


def test_relative_metrics(built):
    weeks = built["weeks"]
    for uid in ("RUS", "USA", "BRA", "FRA"):
        u, s = built["units"][uid], built["wk"][uid]
        for k in range(1, len(weeks)):
            y = M.week_year(weeks[k])
            assert math.isclose(s["ic"][k], s["nc"][k] / u.pop[y] * 1e5, rel_tol=1e-12)
            assert math.isclose(s["id"][k], s["nd"][k] / u.pop[y] * 1e6, rel_tol=1e-12)
    for sid in ("QS_DIAMOND_PRINCESS", "ATA"):
        assert all(v is None for v in built["wk"][sid]["ic"])


def test_cfr_definitions():
    nd = [0, 0, 10, 10, 10, 10, 10, 10]
    nc = [100, 200, 300, 400, 500, 600, 700, 800]
    lag = M.cfr_lagged(nd, nc, lag=2, window=4)
    assert lag[:5] == [None] * 5
    assert math.isclose(lag[5], 40 / 1000)       # deaths w2..w5 / cases w0..w3
    assert M.cfr_lagged([5, 5, 5, 5, 5, 5], [10] * 6, lag=2, window=4)[5] is None   # denominator < 500
    assert M.cfr_lagged([0, 0, -50, 0, 0, 0], [500] * 6, lag=1, window=4)[4] is None  # negative numerator
    assert M.cfr_naive([5, 50], [999, 1000]) == [None, 0.05]


def test_missing_values_are_not_zero(built):
    weeks = built["weeks"]
    stop = dt.date(2021, 8, 4)
    for k, v in enumerate(built["rec_cov"]):
        week_end = built["dates"][built["last_idx"][k]]
        assert (v is None) == (week_end > stop)
    assert all(v is None for w, v in zip(weeks, built["us_rec"]) if w > dt.date(2020, 12, 13))
    assert any(v is not None for v in built["us_rec"])


def test_who_reconciliation(built):
    checks = {c["date"]: c for c in built["who"]["checks"]}
    for d in ("2021-08-01", "2023-03-05"):
        assert abs(checks[d]["deaths_ratio"] - 1) <= 0.02


def test_excess_is_derived_only(built, exported):
    ex = exported["excess"]
    assert 100 <= len(ex) <= 130
    for uid, e in ex.items():
        assert set(e) <= {"location", "time_unit", "p_score", "cum_excess_per_1m", "window_end",
                          "reported_deaths_per_1m", "comparison_scope"}, uid
        assert e["window_end"] <= "2022-12-31"
    assert "RUS" in ex and "USA" in ex and "CHN" not in ex and "IND" not in ex
    assert ex["FRA"]["comparison_scope"] == "metropolitan"


def test_map_mapping(built):
    geo = built["geo"]
    country_ids = {u.id for u in built["units"].values() if u.type == "country"}
    mapped = {f["properties"]["unit"] for f in geo["features"] if f["properties"]["unit"]}
    assert mapped == country_ids
    assert built["units_without_feature"] == []
    for f in geo["features"]:
        u = f["properties"]["unit"]
        if u:
            assert f["properties"]["iso3"] in built["units"][u].members
    assert {"Western Sahara", "Turkmenistan", "Antarctica"} <= set(built["unmapped_features"])


def test_exports_consistent_with_recomputation(built, exported):
    units = {u["id"]: u for u in exported["units"]}
    for uid, u in built["units"].items():
        e = units[uid]
        assert e["cum_cases"] == built["conf"][uid][-1] and e["cum_deaths"] == built["deaths"][uid][-1]
        assert exported["weekly"]["units"][uid]["nc"] == built["wk"][uid]["nc"]
        assert len(exported["weekly"]["units"][uid]["id"]) == 164
    assert exported["meta"]["kpi"]["cum_deaths"] == 6_881_802
    assert len(exported["meta"]["weeks"]) == 164


def test_manifest_hashes(exported):
    import hashlib
    from tests.conftest import DATA
    for name, info in exported["manifest"]["files"].items():
        if "sha256" in info:
            assert hashlib.sha256((DATA / name).read_bytes()).hexdigest() == info["sha256"], name
