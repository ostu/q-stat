"""Almaty air quality — precomputed statistical results for the ANALYTICAL public build.

The analytical build publishes the study's own statistical results, not the detailed series they are computed from
(no hourly values, no station x day or station x month series). The browser does not recompute selections from daily
station data (as the licensed and full builds do); it reads the results of a fixed grid of selections computed here
with exactly the same rules (metrics.evaluate — methodology unchanged):

    years: every year and "all"; seasons: winter, spring, summer, autumn, heating, nonheating;
    month ranges (season "all"): January–December, the year-comparison window (build.year_window), the default period.

Disclosure rules (review of 2185a50: station x month values, dated daily values and city days with < 3 districts could
be recovered by combining overlapping selections; ALMATY_AIR_DATA_SOURCES §6):

  1. A value that describes ONE protected station — a station, or a district / city whose value rests on a single
     comparable station — is published only for a calendar year and for complete meteorological seasons (the
     partition that cannot be differenced down to single months), and only when the station is comparable there.
     Elsewhere such entries carry counts only (n_days, coverage) and "hidden": true. Stations never carry "max".
  2. District monthly series are published only for districts with >= 2 comparable stations. When exactly one district
     of the city rests on a single station, the multi-station district with the fewest stations is withheld as well
     (its monthly series, and its values outside years / complete seasons), so that "city minus the other districts"
     yields only the sum of two districts; if there is no such district, the city's monthly series and its values
     outside years / complete seasons are hidden.
  3. Dated values exist only in the city's daily series of a calendar-year selection (one value per day; the same
     values feed the city's "most polluted days"), and only for days that combine >= 3 districts. Districts carry no
     dated values (no top days); histograms and episode runs (counts / dates above thresholds) remain.
Stations whose data are in the public domain (the US Embassy monitor, AirNow) are not "protected".
"""
from __future__ import annotations

import datetime as dt
import math

from . import metrics as M

SEASONS = ("winter", "spring", "summer", "autumn", "heating", "nonheating")
MET_SEASONS = ("winter", "spring", "summer", "autumn")
MONTH_VALID = 0.75          # calc.js MONTH_VALID: a month is shown with valid values on >= 75 % of its days
HIST_STEP = 5               # µg/m³, as episodes.js
TOP_DAYS = 10
MIN_CITY_DISTRICTS = 3      # a city daily value is published only when that day combines >= 3 districts
UNPROTECTED = {"us_embassy"}  # public-domain source: no disclosure limits


def key(year, season: str = "all", m1: int = 1, m2: int = 12) -> str:
    return f"{year}|{season}|{m1}-{m2}"


def grid(years: list[int], window: tuple[int, int], default: dict | None) -> list[tuple]:
    out = []
    ranges = sorted({(1, 12), tuple(window)} | ({(default["m1"], default["m2"])} if default else set()))
    for y in ["all", *years]:
        for s in SEASONS:
            out.append((y, s, 1, 12))
        for m1, m2 in ranges:
            out.append((y, "all", m1, m2))
    return out


def kind(y, s: str, m1: int, m2: int, sel: list[dt.date]) -> str:
    """year | season (complete meteorological season of one year) | other"""
    if s == "all" and (m1, m2) == (1, 12):
        # a year clipped by the data window to a single month would be a station-month value
        return "year" if len({(d.year, d.month) for d in sel}) >= 2 else "other"
    if y != "all" and s in MET_SEASONS:
        full = M.selection(dt.date(1900, 1, 1), dt.date(2100, 12, 31), str(y), s)
        return "season" if len(sel) == len(full) else "other"
    return "other"


def _r(v, d=3):
    return None if v is None else round(v, d)


def _summary(e: dict, drop_max: bool = False) -> dict:
    return {k: (_r(v) if isinstance(v, float) else v) for k, v in e.items() if not (drop_max and k == "max")}


def _hidden(e: dict) -> dict:
    """Counts only. "comparable" is False so that nothing ranks or colours it; "hidden_comparable" keeps the coverage
    verdict for the station counts."""
    return {"comparable": False, "hidden": True, "hidden_comparable": e["comparable"], "coverage": _r(e["coverage"]), "n_days": e["n_days"]}


def monthly(series: dict, sel: list[dt.date]) -> list:
    """[[YYYY-MM, mean | None, valid days, days in the selection]] — the twin of calc.js monthly()."""
    acc: dict = {}
    for d in sel:
        ym = f"{d.year}-{d.month:02d}"
        a = acc.setdefault(ym, [0.0, 0, 0])
        a[2] += 1
        v = series.get(d)
        if v is not None:
            a[0] += v[0] if isinstance(v, tuple) else v
            a[1] += 1
    return [[ym, _r(s / n, 2) if n and n / tot >= MONTH_VALID else None, n, tot] for ym, (s, n, tot) in acc.items()]


def histogram(vals: list[float]) -> list[int]:
    """Counts in 5 µg/m³ bins from 0 to max(80, the largest value rounded up) — as episodes.js histogram()."""
    top = max(80, math.ceil(max([0.0, *vals]) / HIST_STEP) * HIST_STEP)
    n = int(top // HIST_STEP)
    counts = [0] * n
    for v in vals:
        counts[min(n - 1, int(v // HIST_STEP))] += 1
    return counts


def area_results(series: dict, sel: list[dt.date], first: dt.date, with_monthly: bool) -> dict:
    idx = lambda d: (d - first).days  # noqa: E731
    vals = [series[d][0] for d in sel if d in series]
    eps = {}
    ser = {d: v for d, (v, _) in series.items()}
    for t in M.DAILY_THRESHOLDS:
        eps[str(t)] = [[idx(a), idx(b), n] for a, b, n in M.episodes(ser, sel, t)]
    return {"monthly": monthly(series, sel) if with_monthly else None, "hist": histogram(vals), "top": [], "eps": eps}


def evaluate(daily: dict, stations: dict, sel: list[dt.date], first: dt.date, k: str, city_daily: bool) -> dict:
    ev = M.evaluate(daily, {s: {"district": v["district"]} for s, v in stations.items()}, sel)
    prot = lambda s: stations[s]["provider"] not in UNPROTECTED  # noqa: E731
    allowed = k in ("year", "season")                               # rule 1: the station-level partition
    comp = {s for s, v in ev["stations"].items() if v["comparable"]}
    by_d: dict = {}
    for s in comp:
        by_d.setdefault(stations[s]["district"], []).append(s)
    single = {d for d, ks in by_d.items() if len(ks) == 1 and prot(ks[0])}   # districts resting on one protected station
    extra = set()                                                            # rule 2: complementary withholding
    if len(single) == 1:
        multi = sorted((len(ks), d) for d, ks in by_d.items() if d not in single)
        extra = {multi[0][1]} if multi else set()
    withheld = single | extra

    st_out = {}
    for s, v in ev["stations"].items():
        if not v["n_days"]:
            continue
        ok = v["comparable"] and (allowed or not prot(s))
        st_out[s] = _summary(v, drop_max=True) if ok else _hidden(v)
    d_out, areas = {}, {}
    for d, v in ev["districts"].items():
        one = d in withheld
        d_out[d] = _summary(v) if (not one or allowed) else _hidden(v)
        if not one or allowed:
            areas[d] = area_results(ev["district_series"][d], sel, first, with_monthly=not one)   # rule 2
    city_one = len(comp) == 1 and prot(next(iter(comp)))
    city_ok = (allowed or len(withheld) != 1) if not city_one else allowed                       # rules 1-2
    city = _summary(ev["city"]) if city_ok else _hidden(ev["city"])
    if city_ok:
        areas["city"] = area_results(ev["city_series"], sel, first, with_monthly=not city_one and len(withheld) != 1)
    out = {"stations": st_out, "districts": d_out, "city": city, "areas": areas}
    if city_daily and k == "year" and city_ok and not city_one:                                  # rule 3
        pts = [[(d - first).days, _r(v, 1), n] for d, (v, n) in sorted(ev["city_series"].items()) if n >= MIN_CITY_DISTRICTS]
        if pts:
            out["cseries"] = pts
            areas["city"]["top"] = [p for p in sorted(pts, key=lambda p: -p[1])][:TOP_DAYS]
    return out


def build(daily: dict, stations: dict, first: dt.date, last: dt.date, years: list[int], window, default, net: str) -> dict:
    sels = {}
    for y, s, m1, m2 in grid(years, window, default):
        sel = M.selection(first, last, str(y), s, m1, m2)
        if sel:
            k = kind(y, s, m1, m2, sel) if y != "all" else ("year" if (s, m1, m2) == ("all", 1, 12) and len({(d.year, d.month) for d in sel}) >= 2 else "other")
            sels[key(y, s, m1, m2)] = evaluate(daily, stations, sel, first, k, city_daily=(net == "lowcost" and y != "all"))
    ranges = sorted({(m1, m2) for _, s, m1, m2 in grid(years, window, default) if s == "all"})
    return {"first": first.isoformat(), "last": last.isoformat(), "ranges": [list(r) for r in ranges], "selections": sels}
