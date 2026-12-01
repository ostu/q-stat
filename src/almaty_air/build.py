"""Almaty air quality — step 2c: aggregates for the static report (web/reports/almaty-air/data/*.json).

    python -m src.almaty_air.build                        # analytical (public) -> web/reports/almaty-air/data (Git, site)
    python -m src.almaty_air.build --profile licensed     # licensed-only copy  -> data/derived/almaty-air/licensed (not in Git)
    python -m src.almaty_air.build --profile full         # full research copy  -> data/derived/almaty-air/local-full (not in Git)

Needs the cached raw files (python -m src.almaty_air.update fetches them). Profiles: etl.PROFILES. The analytical
profile computes from all sources but writes only the study's own statistical results (results.py) — no station x day
series; licensed and full write daily station series and are kept outside the repository's tracked folders, each with
a self-contained copy of the report (local_site) that can be opened with a local web server.

Deterministic: the same raw files give byte-identical JSON (no wall-clock time in the outputs; the data version is the
SHA-256 of the source locks). Only aggregates leave this module: daily station means, hourly profiles of areas and
summary tables. Hourly observations are not published.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from src.common.jsonio import write_json

from . import boundaries, etl
from . import metrics as M
from .sources import AAI_COMMIT, AAI_REPO, AIRDATA_COMMIT, AIRDATA_REPO

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "almaty-air" / "data"
PUBLISHED = "analytical"                                                     # the profile written to web/ (Git, site)
LOCAL = {"full": ROOT / "data" / "derived" / "almaty-air" / "local-full",     # ignored by Git (allowlist .gitignore)
         "licensed": ROOT / "data" / "derived" / "almaty-air" / "licensed"}
LOCAL_FULL = LOCAL["full"]
LOCAL_FULL_REPORT = LOCAL_FULL / "web" / "reports" / "almaty-air"


def report_dir(profile: str) -> Path:
    """Where a profile's report data and texts go: web/ for the published profile, data/derived/... otherwise."""
    return OUT.parent if profile == PUBLISHED else LOCAL[profile] / "web" / "reports" / "almaty-air"
NETS = ("lowcost", "reference")
PROVIDER_ORDER = ("airgradient", "clarity", "airkaz", "kazhydromet", "us_embassy")
SIMPLIFY_DEG = 0.0004            # ≈ 35 m: district outlines for the map
COLLOCATION_M = 1000
# Published by Almaty Air Initiative, «Каким был воздух в Алматы в 2025 году?» (air.org.kz, 27–28 Jan 2026):
# annual mean PM2.5 by district, µg/m³; Auezov and Medeu are published as one joint value. Used ONLY for comparison.
AAI_2025 = {"source": "https://air.org.kz/en/26-packs-of-cigarettes-a-year-unintentionally-almaty-air-initiative-publishes-an-air-quality-report-on-almaty-for-2025/",
            "report": "https://air.org.kz/wp-content/uploads/2026/01/Каким-был-воздух-в-Алматы.pdf",
            "published": "2026-01-28", "city": 31.2,
            "districts": {"turksib": 46.8, "zhetysu": 37.9, "alatau": 37.7, "almaly": 30.9, "nauryzbay": 27.1,
                          "auezov": 25.8, "medeu": 25.8, "bostandyk": 22.1},
            "joint": [["auezov", "medeu"]]}


def iso(d: dt.date) -> str:
    return d.isoformat()


# ---------------------------------------------------------------------------------------------- daily
def daily_values(s: etl.Station) -> tuple[dict, dict, dict]:
    """(valid daily means {date: value}, readings per valid day {date: n}, counts of days by status)."""
    by_day = defaultdict(list)
    for h, v in s.hours.items():
        by_day[etl.local_day(h)].append(v)
    vals, nread, status = {}, {}, {"valid": 0, "incomplete": 0}
    for d, vs in sorted(by_day.items()):
        iv = s.interval.get((d.year, d.month), 1)
        if M.day_valid(len(vs), d, iv):
            vals[d] = sum(vs) / len(vs)
            nread[d] = len(vs)
            status["valid"] += 1
        else:
            status["incomplete"] += 1
    return vals, nread, status


def evaluate_net(daily, stations, sel):
    meta = {k: {"district": s["district"]} for k, s in stations.items()}
    return M.evaluate(daily, meta, sel)


def pick(ev: dict) -> dict:
    """Public part of an evaluation: city and districts (stations are recomputed in the browser from daily data)."""
    return {"city": ev["city"], "districts": ev["districts"],
            "comparable_stations": sorted(k for k, v in ev["stations"].items() if v["comparable"])}


# ---------------------------------------------------------------------------------------------- profiles
def season_of(d: dt.date) -> tuple[str, int]:
    for name in ("winter", "spring", "summer", "autumn"):
        if d.month in M.SEASONS[name]:
            return name, d.year + (1 if name == "winter" and d.month == 12 else 0)
    raise ValueError(d)


MIN_PROFILE_N = 3      # analytical build: a profile cell needs >= 3 hourly values
EDGE_MONTH_DAYS = 7    # analytical build: an edge month of the data window needs observations on >= 7 days


def profiles(stations: list[etl.Station], valid: dict, protect: bool = False) -> dict:
    """Hourly profiles in local civil time from the hourly values of valid station-days.

    Area hourly value = mean of the stations reporting that hour (city: mean of the district hourly values).
    Returns {area: {"m": {"YYYY-MM": {"wd": [[sum, n] x24], "we": [...]}}, "s": {"<season>-YYYY": [[sum, n] x168]}}}
    where wd / we are working days (Mon–Fri) / weekends (Sat–Sun) and the 168 cells are weekday x hour (Mon=0).

    protect (analytical build; results.py rules): a district month / season whose values come from a single protected
    station is not published; when there is exactly one such district, the multi-station district with the fewest
    stations is withheld too (city minus the other districts must not yield one district); a cell needs >=
    MIN_PROFILE_N values."""
    per_hour = defaultdict(lambda: defaultdict(list))   # hour index -> district -> values
    members = defaultdict(set)                          # (district, "m"|"s", period) -> stations contributing
    prot = {s.key for s in stations if s.provider not in ("us_embassy",)}
    for s in stations:
        vd = valid[s.key]
        for h, v in s.hours.items():
            if etl.local_day(h) in vd:
                per_hour[h][s.district].append(v)
                if protect:
                    lt = etl.local_time(h)
                    sname, sy = season_of(lt.date())
                    members[(s.district, "m", f"{lt.year}-{lt.month:02d}")].add(s.key)
                    members[(s.district, "s", f"{sname}-{sy}")].add(s.key)
    acc_m = defaultdict(lambda: [[0.0, 0] for _ in range(48)])
    acc_s = defaultdict(lambda: [[0.0, 0] for _ in range(168)])
    for h in sorted(per_hour):
        lt = etl.local_time(h)
        d = lt.date()
        wd = lt.weekday()
        mk = f"{d.year}-{d.month:02d}"
        sname, sy = season_of(d)
        sk = f"{sname}-{sy}"
        dvals = {dd: sum(vs) / len(vs) for dd, vs in per_hour[h].items()}
        areas = dict(dvals)
        areas["city"] = sum(dvals.values()) / len(dvals)
        for a, v in areas.items():
            cell = acc_m[(a, mk)][(24 if wd >= 5 else 0) + lt.hour]
            cell[0] += v
            cell[1] += 1
            c2 = acc_s[(a, sk)][wd * 24 + lt.hour]
            c2[0] += v
            c2[1] += 1
    def single(d, kind, per):
        ks = members.get((d, kind, per), set())
        return len(ks) == 1 and next(iter(ks)) in prot

    def withheld(kind, per):
        """single-station districts of a month / season, plus (when there is exactly one) the multi-station district
        with the fewest stations — so that city minus the other districts never yields one district (results.py rule 2)"""
        ds = {d: len(ks) for (d, k2, p2), ks in members.items() if k2 == kind and p2 == per}
        w = {d for d in ds if single(d, kind, per)}
        if len(w) == 1:
            multi = sorted((n, d) for d, n in ds.items() if d not in w)
            w |= {multi[0][1]} if multi else set()
        return w

    def keep(a, kind, per):
        if not protect:
            return True
        w = withheld(kind, per)
        return a not in w if a != "city" else len(w) != 1

    cell = (lambda c: [round(c[0], 1), c[1]] if not protect or c[1] >= MIN_PROFILE_N else [0, 0])
    out = defaultdict(lambda: {"m": {}, "s": {}})
    for (a, mk), cells in sorted(acc_m.items()):
        if keep(a, "m", mk):
            out[a]["m"][mk] = [cell(c) for c in cells]
    for (a, sk), cells in sorted(acc_s.items()):
        if keep(a, "s", sk):
            out[a]["s"][sk] = [cell(c) for c in cells]
    return dict(sorted(out.items()))


# ---------------------------------------------------------------------------------------------- helpers
def window(daily: dict) -> tuple[dt.date, dt.date]:
    days = [d for v in daily.values() for d in v]
    return min(days), max(days)


def years_of(first: dt.date, last: dt.date) -> list[int]:
    return list(range(first.year, last.year + 1))


def full_year(y: int, first: dt.date, last: dt.date) -> bool:
    """The data period covers the whole calendar year (1 January .. 31 December)."""
    return first <= dt.date(y, 1, 1) and last >= dt.date(y, 12, 31)


def default_year(per_year: dict, first: dt.date, last: dt.date) -> int | None:
    """The last full calendar year in which the city value is comparable and >= 6 of 8 districts are comparable."""
    ok = [y for y, ev in per_year.items() if full_year(y, first, last) and supports_ranking(ev)]
    return max(ok) if ok else None


def supports_ranking(ev: dict) -> bool:
    return ev["city"]["comparable"] and sum(1 for d in ev["districts"].values() if d["comparable"]) >= 6


def month_end(y: int, m: int) -> dt.date:
    return dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)


def complete_months(y: int, first: dt.date, last: dt.date) -> tuple[int, int] | None:
    """First and last calendar month of year y that lie entirely inside the data window [first, last]."""
    m1 = next((m for m in range(1, 13) if dt.date(y, m, 1) >= first), None)
    m2 = next((m for m in range(12, 0, -1) if month_end(y, m) <= last), None)
    return (m1, m2) if m1 and m2 and m1 <= m2 else None


def year_window(first: dt.date, last: dt.date) -> tuple[int, int]:
    """Months used to compare years: January to the last month that is complete in the final year of data, the same
    calendar window in every year (review of fb6e78d, P1 'same months')."""
    cm = complete_months(last.year, dt.date(last.year, 1, 1), last)
    return 1, (cm[1] if cm else 12)


def window_complete(y: int, m1: int, m2: int, first: dt.date, last: dt.date) -> bool:
    return dt.date(y, m1, 1) >= first and month_end(y, m2) <= last


def default_period(per_year: dict, first: dt.date, last: dt.date, evaluate) -> dict | None:
    """The default selection: the last full calendar year that supports a district ranking; if there is none (the public
    build has no full year of low-cost data), the longest run of complete calendar months (>= MIN_DEFAULT_MONTHS) inside
    one year that supports one — the latest of equally long runs."""
    dy = default_year(per_year, first, last)
    if dy is not None:
        return {"year": dy, "m1": 1, "m2": 12}
    cands = []
    for y in per_year:
        cm = complete_months(y, first, last)
        if not cm:
            continue
        for m1 in range(cm[0], cm[1] + 1):
            for m2 in range(m1 + MIN_DEFAULT_MONTHS - 1, cm[1] + 1):
                cands.append((m2 - m1 + 1, y, m2, m1))
    for _, y, m2, m1 in sorted(cands, reverse=True):
        if supports_ranking(evaluate(M.selection(first, last, str(y), "all", m1, m2))):
            return {"year": y, "m1": m1, "m2": m2}
    return None


MIN_DEFAULT_MONTHS = 3


def corr(xs, ys):
    n = len(xs)
    if n < 3:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
    sy = math.sqrt(sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy) if sx and sy else None


def slope(xs, ys):
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else None


def ranks(vals: list) -> list:
    """Average ranks (ties share their mean rank, e.g. Auezov = Medeu in the AAI publication)."""
    order = sorted(range(len(vals)), key=lambda i: vals[i])
    r = [0.0] * len(vals)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
            j += 1
        for q in range(i, j + 1):
            r[order[q]] = (i + j) / 2
        i = j + 1
    return r


def collocation(stations: dict, daily: dict) -> list:
    """Low-cost sensors within COLLOCATION_M of a reference station: paired daily values (same days only)."""
    refs = [s for s in stations.values() if s["net"] == "reference"]
    lows = [s for s in stations.values() if s["net"] == "lowcost"]
    out = []
    for r in refs:
        for l in lows:
            dist = etl.metres(r["lat"], r["lon"], l["lat"], l["lon"])
            if dist > COLLOCATION_M:
                continue
            common = sorted(set(daily[r["key"]]) & set(daily[l["key"]]))
            if len(common) < 30:
                continue
            xs = [daily[r["key"]][d] for d in common]
            ys = [daily[l["key"]][d] for d in common]
            out.append({"reference": r["key"], "lowcost": l["key"], "distance_m": round(dist), "days": len(common),
                        "first": iso(common[0]), "last": iso(common[-1]),
                        "mean_reference": M.mean(xs), "mean_lowcost": M.mean(ys),
                        "ratio": (M.mean(ys) / M.mean(xs)) if M.mean(xs) else None,
                        "median_diff": M.percentile([y - x for x, y in zip(xs, ys)], 50), "r": corr(xs, ys)})
    return sorted(out, key=lambda x: (x["reference"], x["distance_m"]))


def simplify_districts() -> dict:
    from src.common.geo import simplify_ring
    feats = []
    for d in boundaries.districts():
        polys = []
        for p in d["polygons"]:
            rings = [simplify_ring([list(pt) for pt in ring], SIMPLIFY_DEG, 5) for ring in p]
            rings = [r for r in rings if len(r) >= 4]
            if rings:
                polys.append(rings)
        feats.append({"type": "Feature", "properties": {"name": d["id"], "ru": d["ru"], "en": d["en"], "osm_id": d["osm_id"]},
                      "geometry": {"type": "MultiPolygon", "coordinates": polys}})
    lock = json.loads(boundaries.LOCK.read_text(encoding="utf-8"))
    return {"type": "FeatureCollection", "features": feats,
            "attribution": "© OpenStreetMap contributors (ODbL 1.0)", "osm_base": lock["osm_base"],
            "licence": "Open Database License (ODbL) 1.0: https://www.openstreetmap.org/copyright. Derived (simplified) extract."}


def data_version() -> str:
    h = hashlib.sha256()
    for p in sorted((ROOT / "src" / "almaty_air").glob("*lock.json")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------------------------------- build
def build(with_fill: bool = True, out: Path | None = None, log=print, profile: str = PUBLISHED) -> dict:
    out = out or report_dir(profile) / "data"
    stations, elog = etl.load(with_fill=with_fill, profile=profile)
    log(f"{len(stations)} stations in the city")
    smeta, daily, nread, day_status = {}, {}, {}, defaultdict(lambda: defaultdict(int))
    per_station = {s.key: daily_values(s) for s in stations}
    if profile == "analytical":
        # an edge month of a network's data window with observations on < EDGE_MONTH_DAYS days (e.g. the single day
        # 31.12.2022 of the low-cost network) is not published: any selection containing it would reveal those days
        for n in NETS:
            days_n = defaultdict(set)
            for s in stations:
                if s.network == n:
                    for d in per_station[s.key][0]:
                        days_n[(d.year, d.month)].add(d)
            drop = {ym for ym in (min(days_n, default=None), max(days_n, default=None)) if ym and len(days_n[ym]) < EDGE_MONTH_DAYS}
            for s in stations:
                if s.network == n and drop:
                    vals, nr, status = per_station[s.key]
                    cut = [d for d in vals if (d.year, d.month) in drop]
                    for d in cut:
                        vals.pop(d)
                        nr.pop(d)
                    if cut:
                        elog.add(n, "edge_month_days", len(cut))
    for s in stations:
        vals, nr, status = per_station[s.key]
        if not vals:
            elog.add(s.network, "station_without_valid_day")
            continue
        daily[s.key], nread[s.key] = vals, nr
        for k, v in status.items():
            day_status[s.network][k] += v
        months = defaultdict(lambda: [0, 0])          # "YYYY-MM" -> [valid days, readings on valid days]
        for d, n in nr.items():
            m = months[f"{d.year}-{d.month:02d}"]
            m[0] += 1
            m[1] += n
        days = sorted(vals)
        smeta[s.key] = {"key": s.key, "net": s.network, "provider": s.provider, "name": s.name, "district": s.district,
                        "lat": round(s.lat, 5), "lon": round(s.lon, 5), "origin": s.origin, "source_id": s.source_id,
                        "first": iso(days[0]), "last": iso(days[-1]), "valid_days": len(days),
                        "two_hourly_months": sorted(f"{y}-{m:02d}" for (y, m), iv in s.interval.items() if iv == 2),
                        "moved": len(s.coords) > 1,
                        "months": {k: v for k, v in sorted(months.items())}}
    st_by_net = {n: {k: v for k, v in smeta.items() if v["net"] == n} for n in NETS}
    valid_days = {k: set(v) for k, v in daily.items()}

    nets = {}
    for n in NETS:
        dn = {k: daily[k] for k in st_by_net[n]}
        first, last = window(dn)
        per_year = {}
        for y in years_of(first, last):
            sel = M.selection(first, last, str(y))
            per_year[y] = evaluate_net(dn, st_by_net[n], sel)
        seasons = {}
        for y in years_of(first, last):
            for sname in ("winter", "spring", "summer", "autumn", "heating", "nonheating"):
                sel = M.selection(first, last, str(y), sname)
                if sel:
                    seasons[f"{sname}-{y}"] = evaluate_net(dn, st_by_net[n], sel)
        all_ev = evaluate_net(dn, st_by_net[n], M.selection(first, last, "all"))
        dp = default_period(per_year, first, last, lambda sel, dn=dn, n=n: evaluate_net(dn, st_by_net[n], sel))
        w1, w2 = year_window(first, last)
        per_window = {y: evaluate_net(dn, st_by_net[n], M.selection(first, last, str(y), "all", w1, w2)) for y in years_of(first, last)}
        nets[n] = {"first": first, "last": last, "per_year": per_year, "seasons": seasons, "all": all_ev,
                   "default": dp, "default_year": dp and dp["year"], "window": (w1, w2), "per_window": per_window}
        log(f"{n}: {first} .. {last}, default period {dp}, years compared on months {w1}-{w2}")

    profs = {n: profiles([s for s in stations if s.network == n and s.key in daily], valid_days, protect=profile == "analytical")
             for n in NETS}
    # ---------------------------------------------------------------- findings (computed, never typed in)
    findings = compute_findings(nets, st_by_net, daily, profs)
    aai = compare_aai(nets["lowcost"], st_by_net["lowcost"], daily, protect=profile == "analytical")
    coll = collocation(smeta, daily)

    # ---------------------------------------------------------------- outputs
    out.mkdir(parents=True, exist_ok=True)
    sizes = {}
    published: dict = {}
    dists = boundaries.districts()
    sizes["districts.json"] = write_json(out / "districts.json", simplify_districts(), 5)
    for n in NETS:
        first = nets[n]["first"]
        sizes[f"profiles-{n}.json"] = write_json(out / f"profiles-{n}.json", profs[n], 1)
        if profile == "analytical":
            # own statistical results of a fixed grid of selections; no station x day series (results.py)
            from . import results
            res = results.build({k: daily[k] for k in st_by_net[n]}, st_by_net[n], first, nets[n]["last"],
                                list(nets[n]["per_year"]), nets[n]["window"], nets[n]["default"], n)
            published[n] = res["selections"]
            sizes[f"results-{n}.json"] = write_json(out / f"results-{n}.json", res, 3)
            (out / f"daily-{n}.json").unlink(missing_ok=True)
            continue
        (out / f"results-{n}.json").unlink(missing_ok=True)
        enc = {}
        for k in sorted(st_by_net[n]):
            ds = sorted(daily[k])
            a, b = (ds[0] - first).days, (ds[-1] - first).days
            arr = [None] * (b - a + 1)
            for d, v in daily[k].items():
                arr[(d - first).days - a] = round(v, 1)
            enc[k] = [a, arr]
        sizes[f"daily-{n}.json"] = write_json(out / f"daily-{n}.json", {"first": iso(first), "last": iso(nets[n]["last"]), "stations": enc}, 1)

    meta = {
        "data_version": data_version(),
        "profile": profile,
        "precomputed": profile == "analytical",
        "networks": {n: {"first": iso(nets[n]["first"]), "last": iso(nets[n]["last"]), "default_year": nets[n]["default_year"],
                         "default": nets[n]["default"], "year_window": list(nets[n]["window"]),
                         "years": list(nets[n]["per_year"]),
                         "full_years": [y for y in nets[n]["per_year"] if full_year(y, nets[n]["first"], nets[n]["last"])],
                         "providers": sorted({s["provider"] for s in st_by_net[n].values()}, key=PROVIDER_ORDER.index)}
                     for n in NETS},
        "default": {"net": "lowcost", **(nets["lowcost"]["default"] or {"year": nets["lowcost"]["last"].year, "m1": 1, "m2": 12})},
        "districts": [{"id": d["id"], "ru": d["ru"], "en": d["en"], "osm_id": d["osm_id"]} for d in dists],
        "stations": [smeta[k] for k in sorted(smeta)],
        "thresholds": {"daily": list(M.DAILY_THRESHOLDS), "annual": list(M.ANNUAL_THRESHOLDS), "episode_min_days": M.EPISODE_MIN_DAYS},
        "rules": {"day_share": M.DAY_SHARE, "sel_share": M.SEL_SHARE, "month_share": M.MONTH_SHARE, "hard_cap": etl.HARD_CAP,
                  "stuck_hours": etl.STUCK_HOURS, "dead_median": etl.DEAD_MEDIAN, "dead_days": etl.DEAD_DAYS,
                  "dead_window": etl.DEAD_WINDOW, "move_m": etl.MOVE_METRES, "collocation_m": COLLOCATION_M,
                  "aai_offset_h": etl.AAI_OFFSET_H, "seasons": {k: list(v) for k, v in M.SEASONS.items()}},
        "sources": {"airdata": {"repo": AIRDATA_REPO, "commit": AIRDATA_COMMIT},
                    **({"aai": {"repo": AAI_REPO, "commit": AAI_COMMIT}} if profile != "licensed" else {}),
                    "openaq": json.loads((ROOT / "src" / "almaty_air" / "openaq_lock.json").read_text(encoding="utf-8"))["manifest_sha256"][:16]
                    if (ROOT / "src" / "almaty_air" / "openaq_lock.json").exists() and (with_fill or profile == "licensed") else None,
                    "osm": json.loads(boundaries.LOCK.read_text(encoding="utf-8"))["osm_base"]},
        "years": {n: {str(y): pick_pub(published, n, f"{y}|all|1-12", ev) for y, ev in nets[n]["per_year"].items()} for n in NETS},
        "seasons": {n: {k: pick_pub(published, n, "{1}|{0}|1-12".format(*k.split("-")), ev) for k, ev in nets[n]["seasons"].items()} for n in NETS},
        "all": {n: pick_pub(published, n, "all|all|1-12", nets[n]["all"]) for n in NETS},
        "findings": findings,
        "aai2025": aai,
        "collocation": coll,
        "quality": {"log": elog.table(), "days": {n: dict(v) for n, v in day_status.items()},
                    "openaq_check": safe(etl.openaq_check) if with_fill and profile != "licensed" else None},
    }
    if published:
        protect_findings(meta["findings"], published)
    sizes["meta.json"] = write_json(out / "meta.json", meta, 3)
    man = {f: {"bytes": (out / f).stat().st_size, "sha256": hashlib.sha256((out / f).read_bytes()).hexdigest()} for f in sorted(sizes)}
    write_json(out / "manifest.json", {"data_version": meta["data_version"], "files": man})
    log("sizes: " + ", ".join(f"{k} {v / 1000:.0f} KB" for k, v in sizes.items()))
    return meta


def pick_pub(published: dict, n: str, key: str, ev: dict) -> dict:
    """Year / season tables of meta.json: in the analytical build exactly the published (disclosure-limited) result."""
    if n not in published:
        return pick(ev)
    r = published[n][key]
    return {"city": r["city"], "districts": r["districts"],
            "comparable_stations": sorted(k for k, v in r["stations"].items() if v["comparable"] or v.get("hidden_comparable"))}


def protect_findings(findings: dict, published: dict) -> None:
    """Analytical build: the answers' year-window values come from the published results (hidden where the results
    hide them); the extreme districts of every year keep their names only."""
    for n, f in findings.items():
        w1, w2 = f["window"]
        for y, v in f["yearly"].items():
            r = published[n].get(f"{y}|all|{w1}-{w2}")
            c = r["city"] if r else {"hidden": True}
            if c.get("hidden") or not r:
                v.update(city=None, comparable=False, coverage=None)
        for y, e in f["extremes"].items():
            e["lowest"] = [e["lowest"][0], None]
            e["highest"] = [e["highest"][0], None]


def safe(fn):
    try:
        return fn()
    except Exception as e:   # noqa: BLE001
        return {"error": str(e)}


def diurnal(prof_area: dict, months: list[str]) -> dict | None:
    """Hour of the lowest / highest mean of an area's hourly profile over the given months (all days)."""
    cells = [[0.0, 0] for _ in range(24)]
    for mk in months:
        c = prof_area.get("m", {}).get(mk)
        if not c:
            continue
        for hh in range(24):
            for off in (0, 24):
                cells[hh][0] += c[off + hh][0]
                cells[hh][1] += c[off + hh][1]
    vals = [c[0] / c[1] if c[1] else None for c in cells]
    ok = [v for v in vals if v is not None]
    if len(ok) < 24:
        return None
    lo, hi = vals.index(min(ok)), vals.index(max(ok))
    return {"low_hour": lo, "low": vals[lo], "high_hour": hi, "high": vals[hi]}


def compute_findings(nets: dict, st_by_net: dict, daily: dict, profs: dict) -> dict:
    """Numbers behind the answers to the study questions (texts in i18n fill them in)."""
    f = {}
    for n in NETS:
        dp = nets[n]["default"]
        if dp is None:
            continue
        dy = dp["year"]
        sel = M.selection(nets[n]["first"], nets[n]["last"], str(dy), "all", dp["m1"], dp["m2"])
        ev = evaluate_net({k: daily[k] for k in st_by_net[n]}, st_by_net[n], sel)
        rank = sorted(((k, v["mean"]) for k, v in ev["districts"].items() if v["comparable"]), key=lambda x: x[1])
        st_rank = sorted(((k, v["mean"]) for k, v in ev["stations"].items() if v["comparable"]), key=lambda x: x[1])
        # north–south: station means against latitude (comparable stations of the default year)
        pts = [(st_by_net[n][k]["lat"], v) for k, v in st_rank]
        lat_slope = slope([p[0] for p in pts], [p[1] for p in pts]) if len(pts) >= 3 else None
        pts_sorted = sorted(pts)
        t = len(pts_sorted) // 3
        south = M.mean([p[1] for p in pts_sorted[:t]]) if t else None
        north = M.mean([p[1] for p in pts_sorted[-t:]]) if t else None
        # rank stability: winter vs summer of the default year (districts comparable in both)
        w, s = nets[n]["seasons"].get(f"winter-{dy}"), nets[n]["seasons"].get(f"summer-{dy}")
        stab = None
        if w and s:
            common = [k for k in w["districts"] if w["districts"][k]["comparable"] and k in s["districts"] and s["districts"][k]["comparable"]]
            if len(common) >= 3:
                rw = {k: i for i, k in enumerate(sorted(common, key=lambda k: w["districts"][k]["mean"]))}
                rs = {k: i for i, k in enumerate(sorted(common, key=lambda k: s["districts"][k]["mean"]))}
                m = len(common)
                rho = 1 - 6 * sum((rw[k] - rs[k]) ** 2 for k in common) / (m * (m * m - 1))
                stab = {"districts": common, "spearman": rho,
                        "winter": {k: w["districts"][k]["mean"] for k in common}, "summer": {k: s["districts"][k]["mean"] for k in common},
                        "winter_city": w["city"]["mean"], "summer_city": s["city"]["mean"]}
        # episodes per district (>= 3 consecutive days above 37.5 and 50 µg/m³) in the default period
        eps = {}
        for dd, series in ev["district_series"].items():
            ser = {d: v for d, (v, _) in series.items()}
            for thr in (37.5, 50):
                runs = M.episodes(ser, sel, thr)
                eps.setdefault(dd, {})[str(thr)] = {"count": len(runs), "longest": max((r[2] for r in runs), default=0),
                                                    "days_in_runs": sum(r[2] for r in runs)}
        # years on the same calendar window (January .. last complete month of the final year); a year whose window
        # is not fully inside the data period is flagged "complete": false and shown with *
        w1, w2 = nets[n]["window"]
        first, last = nets[n]["first"], nets[n]["last"]
        yearly = {}
        for y, e in nets[n]["per_window"].items():
            days = M.selection(first, last, str(y), "all", w1, w2)
            yearly[str(y)] = {"city": e["city"]["mean"], "comparable": e["city"]["comparable"], "coverage": e["city"]["coverage"],
                              "stations": e["city"]["stations"], "complete": window_complete(y, w1, w2, first, last),
                              "from": iso(days[0]) if days else None, "to": iso(days[-1]) if days else None}
        # lowest / highest district in every year (same window) with >= 6 comparable districts
        extremes = {}
        for y, e in nets[n]["per_window"].items():
            ok = sorted(((k, v["mean"]) for k, v in e["districts"].items() if v["comparable"]), key=lambda x: x[1])
            if len(ok) >= 6:
                extremes[str(y)] = {"lowest": ok[0], "highest": ok[-1], "n": len(ok), "full": window_complete(y, w1, w2, first, last)}
        # spread of station means inside districts vs between districts (default year)
        within = {}
        for dd in ev["districts"]:
            vals = [v["mean"] for k, v in ev["stations"].items() if v["comparable"] and st_by_net[n][k]["district"] == dd]
            if len(vals) >= 2:
                within[dd] = max(vals) - min(vals)
        between = (rank[-1][1] - rank[0][1]) if len(rank) >= 2 else None
        months_y = [f"{dy}-{mm:02d}" for mm in range(dp["m1"], dp["m2"] + 1)]
        months_w = [f"{dy - 1}-12", f"{dy}-01", f"{dy}-02"]
        city_prof = profs[n].get("city", {})
        f[n] = {"extremes": extremes, "within_range": within, "between_range": between,
                "within_max": max(within.items(), key=lambda x: x[1]) if within else None, "year": dy, "period": dp, "window": [w1, w2], "diurnal": diurnal(city_prof, months_y), "diurnal_winter": diurnal(city_prof, months_w), "districts_ranked": rank, "stations_ranked": st_rank[:5], "stations_worst": st_rank[-5:][::-1],
                "n_comparable_stations": len(st_rank), "lat_slope_per_10km": (lat_slope / 11.1) if lat_slope else None,   # 1° of latitude ≈ 111 km
                "south_third": south, "north_third": north, "season_stability": stab, "episodes": eps, "yearly": yearly,
                "city": ev["city"]}
    return f


def indicative(dn: dict, stations: dict, sel: list[dt.date]) -> dict:
    """District means WITHOUT the coverage rule (every valid station-day counts) — only to compare with publications
    that do not state coverage rules. Never used for rankings or charts."""
    by = defaultdict(list)
    for k, s in stations.items():
        by[s["district"]].append(k)
    out = {}
    for d, ks in by.items():
        ser = M.area_daily(dn, ks, sel)
        if ser:
            out[d] = {"mean": M.mean(v for v, _ in ser.values()), "days": len(ser),
                      "stations": sum(1 for k in ks if any(x in dn[k] for x in sel))}
    city = M.city_daily({d: M.area_daily(dn, ks, sel) for d, ks in by.items()})
    return {"districts": out, "city": M.mean(v for v, _ in city.values()) if city else None, "city_days": len(city)}


def compare_aai(net: dict, stations: dict, daily: dict, protect: bool = False) -> dict:
    """Our low-cost 2025 district means next to the published AAI values: (a) the report's rules (comparable stations
    only), (b) January–September (AAI used the Clarity network for these months), (c) indicative means without the
    coverage rule, for the whole year and for January–September."""
    first, last = net["first"], net["last"]
    dn = {k: daily[k] for k in stations}
    s_year, s_js = M.selection(first, last, "2025"), M.selection(first, last, "2025", "all", 1, 9)
    full, jan_sep = evaluate_net(dn, stations, s_year), evaluate_net(dn, stations, s_js)
    ind_y, ind_js = indicative(dn, stations, s_year), indicative(dn, stations, s_js)
    ours = {}
    for k in AAI_2025["districts"]:
        a, b = full["districts"].get(k), jan_sep["districts"].get(k)
        ours[k] = {"year": a and {"mean": a["mean"], "comparable": a["comparable"], "stations": a["stations"]},
                   "jan_sep": b and {"mean": b["mean"], "comparable": b["comparable"], "stations": b["stations"]},
                   "indicative_year": ind_y["districts"].get(k), "indicative_jan_sep": ind_js["districts"].get(k)}
    if protect:
        # analytical build (results.py rules): a district value resting on one station is published only for the year;
        # a city value with exactly one such district is hidden outside the year
        for k, o in ours.items():
            one_js = o["jan_sep"] and o["jan_sep"]["stations"] == 1
            if one_js:
                o["jan_sep"] = None
            for key in ("indicative_year", "indicative_jan_sep"):
                if o[key] and o[key]["stations"] == 1:
                    o[key] = None
        singles_js = sum(1 for d in jan_sep["districts"].values() if d["stations"] == 1)
        singles_ind = {key: sum(1 for d in ind["districts"].values() if d["stations"] == 1) for key, ind in (("year", ind_y), ("jan_sep", ind_js))}
        if singles_js == 1:
            jan_sep = {**jan_sep, "city": {"hidden": True}}
        if singles_ind["year"] == 1:
            ind_y = {**ind_y, "city": None}
        if singles_ind["jan_sep"] == 1:
            ind_js = {**ind_js, "city": None}
    common = [k for k in AAI_2025["districts"] if ind_y["districts"].get(k) and ours[k]["indicative_year"]]
    rho = None
    if len(common) >= 4:
        ra = ranks([AAI_2025["districts"][k] for k in common])
        rb = ranks([ind_y["districts"][k]["mean"] for k in common])
        rho = corr(ra, rb)
    return {**AAI_2025, "spearman_indicative": rho, "ours": ours, "ours_city": {"year": full["city"], "jan_sep": jan_sep["city"]},
            "indicative_city": {"year": ind_y["city"], "jan_sep": ind_js["city"], "days_year": ind_y["city_days"], "days_jan_sep": ind_js["city_days"]}}


def local_site(profile: str = "full") -> Path:
    """Self-contained local copy of the report for a non-published profile (never in Git or on the site):
    data/derived/almaty-air/<local-full|licensed>/web/ = the shared assets and components + the report code, with the
    profile's data and texts. Open with any static server, e.g.
    `python -m http.server 8850 --directory data/derived/almaty-air/local-full/web`."""
    import shutil
    web = ROOT / "web"
    dst = LOCAL[profile] / "web"
    rep_dir = report_dir(profile)
    for sub in ("assets", "components"):
        shutil.rmtree(dst / sub, ignore_errors=True)
        shutil.copytree(web / sub, dst / sub)
    src = web / "reports" / "almaty-air"
    for f in src.rglob("*"):
        rel = f.relative_to(src)
        if f.is_dir() or rel.parts[0] in ("data", "i18n"):
            continue
        (rep_dir / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, rep_dir / rel)
    shutil.copy2(src / "data" / "LICENSE-ODbL.txt", rep_dir / "data" / "LICENSE-ODbL.txt")
    note = {"full": "Full build with daily station series of every source, including the Almaty Air Initiative and\n"
                    "Kazhydromet series (no confirmed right to redistribute them).",
            "licensed": "Licensed-only build of version 1.1 (Clarity from the OpenAQ archive, CC0; the US Embassy monitor):\n"
                        "kept for comparison with the analytical public build."}[profile]
    (LOCAL[profile] / "README.txt").write_text(
        "LOCAL COPY - NOT FOR PUBLICATION.\n" + note + "\nKeep it out of Git, the site and any upload. Rebuild: "
        f"python -m src.almaty_air.build --profile {profile}\n", encoding="utf-8")
    return dst


def local_full_site() -> Path:
    return local_site("full")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-fill", action="store_true", help="full profile: build without the OpenAQ fill (2025 H1 Clarity)")
    ap.add_argument("--profile", choices=etl.PROFILES, default=PUBLISHED)
    a = ap.parse_args(argv)
    build(with_fill=not a.no_fill, profile=a.profile)
    if a.profile != PUBLISHED:
        from . import i18n
        i18n.write(a.profile)
        print(f"local copy: {local_site(a.profile)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
