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

Descriptive view ("desc", version 1.4): a selection without a strict city value (an incomplete year such as 2025, the
whole period) also carries the descriptive evaluation (metrics.evaluate(descriptive=True): every valid station-day, no
coverage requirement), under the same disclosure rules; a single station's descriptive value is published only for a
calendar year or the whole period and only when the station has data in >= 2 months of it. Descriptive values are shown
marked as such and never feed rankings, comparisons of years or the WHO annual guideline.
"""
from __future__ import annotations

import datetime as dt
import math

from . import metrics as M

SEASONS = ("winter", "spring", "summer", "autumn", "heating", "nonheating")
MET_SEASONS = ("winter", "spring", "summer", "autumn")
MONTH_VALID = 0.75          # calc.js MONTH_VALID: a COMPLETE month has valid values on >= 75 % of its days
MONTH_MIN_DAYS = 7          # calc.js MONTH_MIN_DAYS: an INCOMPLETE month (< 75 %) still gets a descriptive value from >= 7 days
GEO_MIN_DAYS = 30           # calc.js GEO_MIN_DAYS: a station's descriptive map value needs >= 30 valid days ...
GEO_MIN_OPERATING = 0.5     # calc.js GEO_MIN_OPERATING: ... on >= 50 % of the selected days inside its operating period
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
    """[[YYYY-MM, mean | None, valid days, days in the selection]] — the twin of calc.js monthly(). A month has a mean
    when it is complete (>= MONTH_VALID of its days) or, as an incomplete descriptive value, has >= MONTH_MIN_DAYS valid
    days; with fewer days it stays a gap. Whether a month is complete is n / days >= MONTH_VALID."""
    acc: dict = {}
    for d in sel:
        ym = f"{d.year}-{d.month:02d}"
        a = acc.setdefault(ym, [0.0, 0, 0])
        a[2] += 1
        v = series.get(d)
        if v is not None:
            a[0] += v[0] if isinstance(v, tuple) else v
            a[1] += 1
    return [[ym, _r(s / n, 2) if n and (n / tot >= MONTH_VALID or n >= MONTH_MIN_DAYS) else None, n, tot]
            for ym, (s, n, tot) in acc.items()]


def season_label(d: dt.date, season: str):
    """the season (or year) a day belongs to: winter / heating months from November belong to the next year"""
    return d.year + (1 if season in ("winter", "heating") and d.month >= 11 else 0)


def geo_values(daily: dict, stations: dict, sel: list[dt.date], season: str, first: dt.date) -> dict:
    """Descriptive values of the map (version 1.5; the twin of calc.js geoDescriptive): every station's mean over its
    valid days in the selection, published when it has >= GEO_MIN_DAYS valid days on >= GEO_MIN_OPERATING of the
    selection's days inside its operating period (its first .. last valid day of the whole data).
    key -> [mean, valid days, share of the operating days, share of the selection, first day, last day, seasons]"""
    out = {}
    for k in stations:
        vd = daily.get(k)
        if not vd:
            continue
        a, b = min(vd), max(vd)
        op = [d for d in sel if a <= d <= b]
        days = [d for d in op if d in vd]
        if len(days) < GEO_MIN_DAYS or len(days) / len(op) < GEO_MIN_OPERATING:
            continue
        out[k] = [_r(sum(vd[d] for d in days) / len(days)), len(days), _r(len(days) / len(op)), _r(len(days) / len(sel)),
                  (days[0] - first).days, (days[-1] - first).days, len({season_label(d, season) for d in days})]
    return out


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


def evaluate(daily: dict, stations: dict, sel: list[dt.date], first: dt.date, k: str, city_daily: bool,
             descriptive: bool = False) -> dict:
    ev = M.evaluate(daily, {s: {"district": v["district"]} for s, v in stations.items()}, sel, descriptive=descriptive)
    prot = lambda s: stations[s]["provider"] not in UNPROTECTED  # noqa: E731
    allowed = k in ("year", "season") if not descriptive else k == "year"   # rule 1: the station-level partition
    sel_set = set(sel)
    months = lambda s: len({(d.year, d.month) for d in daily.get(s, {}) if d in sel_set})  # noqa: E731
    ok_one = lambda s: allowed and (not descriptive or months(s) >= 2)  # noqa: E731  (a single station's value)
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
        ok = v["comparable"] and (ok_one(s) or not prot(s))
        st_out[s] = _summary(v, drop_max=True) if ok else _hidden(v)
    d_out, areas = {}, {}
    for d, v in ev["districts"].items():
        one = d in withheld
        pub = not one or (ok_one(by_d[d][0]) if d in single else allowed)
        d_out[d] = _summary(v) if pub else _hidden(v)
        if pub:
            areas[d] = area_results(ev["district_series"][d], sel, first, with_monthly=not one)   # rule 2
    city_one = len(comp) == 1 and prot(next(iter(comp)))
    city_ok = (allowed or len(withheld) != 1) if not city_one else ok_one(next(iter(comp)))      # rules 1-2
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
            cd = net == "lowcost" and y != "all"
            r = evaluate(daily, stations, sel, first, k, city_daily=cd)
            if not (r["city"].get("comparable") or r["city"].get("hidden_comparable")):
                # no strict city value: the descriptive view (one city value per day at most: no daily series twice)
                d = evaluate(daily, stations, sel, first, k, city_daily=cd and "cseries" not in r, descriptive=True)
                if d["city"].get("n_days"):
                    r["desc"] = d
            r["geo"] = geo_values(daily, stations, sel, s, first)
            sels[key(y, s, m1, m2)] = r
    guard_descriptive(sels, daily, stations, first, last)
    ranges = sorted({(m1, m2) for _, s, m1, m2 in grid(years, window, default) if s == "all"})
    return {"first": first.isoformat(), "last": last.isoformat(), "ranges": [list(r) for r in ranges], "selections": sels}


# ---------------------------------------------------------------------------------------------- descriptive guard
def _echelon(rows: list[list]) -> list[list]:
    from fractions import Fraction
    rows = [[Fraction(x) for x in r] for r in rows if any(r)]
    out, col = [], 0
    ncol = len(rows[0]) if rows else 0
    while rows and col < ncol:
        piv = next((r for r in rows if r[col] != 0), None)
        if piv is None:
            col += 1
            continue
        rows.remove(piv)
        piv = [x / piv[col] for x in piv]
        rows = [r for r in ([a - r[col] * b for a, b in zip(r, piv)] for r in rows) if any(r)]
        out.append(piv)
        col += 1
    return out


def _isolable(sets: list[set], months: list[str]) -> bool:
    """Is any single month in the row space of the published month sets (exact)?"""
    if not sets:
        return False
    ech = _echelon([[1 if m in s else 0 for m in months] for s in sets])
    for i in range(len(months)):
        v = [0] * len(months)
        v[i] = 1
        for r in ech:
            c = next(j for j, x in enumerate(r) if x != 0)
            if v[c] != 0:
                v = [a - v[c] * b for a, b in zip(v, r)]
        if not any(v):
            return True
    return False


def _geo_priority(k: str) -> tuple:
    """removal order of the map's descriptive values (lower = withheld first)"""
    y, s, mm = k.split("|")
    if k == "all|heating|1-12":
        rank = 7                                            # the main scenario: cold months of all years
    elif k == "all|all|1-12":
        rank = 6
    elif y != "all" and s == "all" and mm == "1-12":
        rank = 5                                            # calendar years
    elif y == "all" and s != "all":
        rank = 4                                            # all-years seasons
    elif y != "all" and s in MET_SEASONS:
        rank = 3                                            # seasons of single years
    elif y == "all":
        rank = 2                                            # all-years month windows
    elif s == "all":
        rank = 1                                            # month windows of single years
    else:
        rank = 0                                            # heating / warm months of single years
    return rank, k


def guard_descriptive(sels: dict, daily: dict, stations: dict, first: dt.date, last: dt.date) -> None:
    """The descriptive values must not make a single station-month recoverable together with the strict ones: per
    protected station, the published values that describe that station alone form equations over its monthly sums;
    if a month becomes isolable, the station's descriptive values are withheld — the whole-period one first, then the
    annual ones (the strict values alone are already clean, tests/test_almaty_air_disclosure.py)."""
    months_of = {}

    def months(k):
        if k not in months_of:
            y, s, mm = k.split("|")
            m1, m2 = map(int, mm.split("-"))
            months_of[k] = {f"{d.year}-{d.month:02d}" for d in M.selection(first, last, y, s, m1, m2)}
        return months_of[k]

    def single_values(part: dict):
        """station -> entries (in this part) that publish that station's value alone"""
        comp = {s for s, e in part["stations"].items() if e.get("comparable") or e.get("hidden_comparable")}
        by_d: dict = {}
        for s in comp:
            by_d.setdefault(stations[s]["district"], []).append(s)
        out: dict = {}
        for s, e in part["stations"].items():
            if e.get("mean") is not None:
                out.setdefault(s, []).append(("station", s))
        for d, e in part["districts"].items():
            if e.get("mean") is not None and len(by_d.get(d, [])) == 1:
                out.setdefault(by_d[d][0], []).append(("district", d))
        if part["city"].get("mean") is not None and len(comp) == 1:
            out.setdefault(next(iter(comp)), []).append(("city", None))
        return out

    prot = [s for s in stations if stations[s]["provider"] not in UNPROTECTED]
    prot_set = set(prot)
    for s in prot:
        mons = sorted({f"{d.year}-{d.month:02d}" for d in daily.get(s, {})})
        if not mons:
            continue

        def eq_sets():
            sets = []
            for k, r in sels.items():
                for part in (r, r.get("desc")):
                    if part and s in single_values(part):
                        sets.append(months(k) & set(mons))
                if s in r.get("geo", {}):
                    sets.append(months(k) & set(mons))
            return sets

        if s in prot_set and _isolable(eq_sets(), mons):
            # the map's values are withheld least useful first (year-by-year heating / warm months and month windows,
            # then seasons of single years, then all-years seasons), the calendar years, the whole period and the cold
            # months of all years last; then every withheld value is put back if it keeps all months unrecoverable
            geo_order = sorted((k for k, r in sels.items() if s in r.get("geo", {})), key=_geo_priority)
            removed = []
            while _isolable(eq_sets(), mons) and geo_order:
                k = geo_order.pop(0)
                removed.append((k, sels[k]["geo"].pop(s)))
            for k, val in reversed(removed):
                sels[k]["geo"][s] = val
                if _isolable(eq_sets(), mons):
                    sels[k]["geo"].pop(s)
        order = sorted((k for k, r in sels.items() if r.get("desc") and s in single_values(r["desc"])),
                       key=lambda k: (not k.startswith("all|"), k))
        while _isolable(eq_sets(), mons) and order:
            k = order.pop(0)
            part = sels[k]["desc"]
            for kind_, ref in single_values(part)[s]:
                if kind_ == "station":
                    part["stations"][s] = _hidden({**part["stations"][s], "coverage": part["stations"][s].get("coverage", 0)})
                elif kind_ == "district":
                    part["districts"][ref] = _hidden(part["districts"][ref])
                    part["areas"].pop(ref, None)
                else:
                    part["city"] = _hidden(part["city"])
