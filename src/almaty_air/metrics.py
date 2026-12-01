"""Almaty air quality — step 2b: the calculation rules (pure functions, no I/O).

The same rules are implemented in web/reports/almaty-air/sections/calc.js for the interactive filters; tests check
that both give the same numbers (tests/test_almaty_air.py, tests/e2e/test_almaty_air_ui.py).

Rules (ALMATY_AIR_METHODOLOGY §4):
  * day      — a station-day is valid with >= 75 % of the readings expected for the station's native interval
               (24 per day for hourly sensors, 12 for the two-hourly AirKaz schedule; 25 / 13 on the 25-hour local day
               29 Feb 2024). Daily value = mean of the readings of the local civil day. Missing hours are never zero.
  * station in a selection S (a set of local days) — "comparable" when its valid days cover >= 75 % of S and
               >= 50 % of every calendar month in S (a summer-only station cannot pass a full-year selection).
  * district — daily value = mean of the valid daily values of the comparable stations located in it (equal weight
               per station); district metrics are taken over its days. A district with one comparable station is
               flagged "single station".
  * city     — daily value = mean of the district daily values (equal weight per district, so a dense cluster of
               sensors does not dominate); valid when at least half of the districts with comparable stations report.
  * shares   — "days above X" = days with a daily value > X divided by the valid days of the same entity in S.
  * percentiles — linear interpolation between order statistics (type 7, as numpy / Excel PERCENTILE.INC).
"""
from __future__ import annotations

import datetime as dt
import math
from collections import defaultdict

DAY_SHARE = 0.75
SEL_SHARE = 0.75
MONTH_SHARE = 0.50
DAILY_THRESHOLDS = (15, 25, 37.5, 50, 75)     # WHO 2021 24-hour AQG and interim targets 4..1 (µg/m³)
ANNUAL_THRESHOLDS = (5, 10, 15, 25, 35)       # WHO 2021 annual AQG and interim targets 4..1 (µg/m³)
EPISODE_MIN_DAYS = 3
SEASONS = {"winter": (12, 1, 2), "spring": (3, 4, 5), "summer": (6, 7, 8), "autumn": (9, 10, 11),
           "heating": (11, 12, 1, 2, 3), "nonheating": (5, 6, 7, 8, 9)}


def expected_readings(day: dt.date, interval: int) -> int:
    hours = 25 if day == dt.date(2024, 2, 29) else 24
    return math.ceil(hours / interval)


def day_valid(n_readings: int, day: dt.date, interval: int) -> bool:
    return n_readings >= math.ceil(DAY_SHARE * expected_readings(day, interval))


def percentile(values: list[float], p: float) -> float | None:
    """Linear interpolation between order statistics (numpy default, PERCENTILE.INC); p in [0, 100]."""
    if not values:
        return None
    s = sorted(values)
    if len(s) == 1:
        return s[0]
    k = (len(s) - 1) * p / 100
    lo = math.floor(k)
    hi = min(lo + 1, len(s) - 1)
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def mean(values) -> float | None:
    values = list(values)
    return sum(values) / len(values) if values else None


# ---------------------------------------------------------------------------------------------- selections
def season_months(season: str) -> tuple:
    return SEASONS.get(season, tuple(range(1, 13)))


def selection(first: dt.date, last: dt.date, year: str = "all", season: str = "all", m1: int = 1, m2: int = 12) -> list[dt.date]:
    """Local days of a selection, clipped to the data window [first, last].

    year = 'all' or 'YYYY'. Seasons that cross the new year belong to the year of their January: winter 2025 =
    December 2024 + January–February 2025, heating season 2025 = November 2024 – March 2025. Without a season the
    month range m1..m2 (m1 <= m2) of the calendar year is used."""
    if season != "all":
        months = set(season_months(season))
    else:
        months = set(range(m1, m2 + 1))
    out = []
    d = first
    while d <= last:
        if d.month in months:
            label = d.year + (1 if (season in ("winter", "heating") and d.month >= 11 and d.month in months) else 0)
            if year == "all" or int(year) == label:
                out.append(d)
        d += dt.timedelta(days=1)
    return out


def comparable(valid_days: set, sel: list[dt.date]) -> tuple[bool, float]:
    """(comparable?, coverage share) of an entity with valid days `valid_days` in the selection `sel`."""
    if not sel:
        return False, 0.0
    n = sum(1 for d in sel if d in valid_days)
    cov = n / len(sel)
    by_m = defaultdict(lambda: [0, 0])
    for d in sel:
        c = by_m[(d.year, d.month)]
        c[1] += 1
        c[0] += d in valid_days
    ok = cov >= SEL_SHARE and all(a / b >= MONTH_SHARE for a, b in by_m.values())
    return ok, cov


def summary(values: list[float]) -> dict:
    """Metrics of a set of daily values (µg/m³)."""
    n = len(values)
    out = {"n_days": n, "mean": mean(values), "median": percentile(values, 50), "p90": percentile(values, 90),
           "p95": percentile(values, 95), "max": max(values) if values else None}
    for t in DAILY_THRESHOLDS:
        out[f"above_{t}"] = sum(v > t for v in values)
        out[f"share_{t}"] = (sum(v > t for v in values) / n) if n else None
    return out


def area_daily(daily: dict, members: list[str], sel: list[dt.date]) -> dict:
    """date -> (mean of the members' valid daily values, number of members reporting)."""
    out = {}
    for d in sel:
        vs = [daily[m][d] for m in members if d in daily[m]]
        if vs:
            out[d] = (sum(vs) / len(vs), len(vs))
    return out


def city_daily(district_series: dict) -> dict:
    """date -> (mean of the district daily values, districts reporting); needs >= half of the districts."""
    need = math.ceil(len(district_series) / 2) if district_series else 1
    by_d = defaultdict(list)
    for s in district_series.values():
        for d, (v, _) in s.items():
            by_d[d].append(v)
    return {d: (sum(vs) / len(vs), len(vs)) for d, vs in by_d.items() if len(vs) >= need}


def episodes(series: dict, sel: list[dt.date], threshold: float, min_days: int = EPISODE_MIN_DAYS) -> list[tuple]:
    """Runs of consecutive days with a daily value > threshold; a missing day ends a run (never assumed polluted).
    Returns [(first day, last day, length)] of runs with length >= min_days."""
    runs, cur = [], []
    for d in sel:
        v = series.get(d)
        if v is not None and v > threshold:
            if cur and (d - cur[-1]).days != 1:
                runs.append(cur)
                cur = []
            cur.append(d)
        else:
            if cur:
                runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [(r[0], r[-1], len(r)) for r in runs if len(r) >= min_days]


def evaluate(daily: dict, stations: dict, sel: list[dt.date], descriptive: bool = False) -> dict:
    """Full evaluation of a selection for one network.

    daily: station key -> {date: value} (valid days only); stations: key -> {district, ...}.
    Returns stations / districts / city with metrics and comparability flags.

    descriptive=True: the DESCRIPTIVE view of a selection that has no strict city value (an incomplete year, the whole
    period): every station with at least one valid day takes part and every area with a value is shown; the coverage
    shares are the real ones. Same daily values, same district / city averaging — only the coverage requirement
    (SEL_SHARE, MONTH_SHARE) is not applied. Descriptive values are never used for rankings, comparisons of years or the
    WHO annual guideline (ALMATY_AIR_METHODOLOGY §4.2)."""
    st_out = {}
    for k, s in stations.items():
        vd = daily.get(k, {})
        ok, cov = comparable(set(vd), sel)
        if descriptive:
            ok = any(d in vd for d in sel)
        vals = [vd[d] for d in sel if d in vd]
        st_out[k] = {"comparable": ok, "coverage": cov, **summary(vals)}
    comp = [k for k, v in st_out.items() if v["comparable"]]
    by_dist = defaultdict(list)
    for k in comp:
        by_dist[stations[k]["district"]].append(k)
    dseries = {dd: area_daily(daily, ks, sel) for dd, ks in sorted(by_dist.items())}
    d_out = {}
    for dd, series in dseries.items():
        ok, cov = comparable(set(series), sel)
        ok = ok or (descriptive and bool(series))
        d_out[dd] = {"comparable": ok, "coverage": cov, "stations": len(by_dist[dd]),
                     **summary([series[d][0] for d in sel if d in series])}
    cs = city_daily({dd: s for dd, s in dseries.items()})
    ok, cov = comparable(set(cs), sel)
    ok = ok or (descriptive and bool(cs))
    city = {"comparable": ok, "coverage": cov, "stations": len(comp), "districts": len(dseries),
            **summary([cs[d][0] for d in sel if d in cs])}
    return {"stations": st_out, "districts": d_out, "city": city, "district_series": dseries, "city_series": cs}
