"""Stage 10b: browser data for the extended panoramas report → web/reports/panoramas/data/catalog.json.

Input (local, outside Git): data/raw/panoramas/catalog/catalog_<date>.csv + manifest.json (snapshot 27.11.2026),
Natural Earth admin-0/admin-1 (country, region), GeoNames cities1000 (CC BY 4.0) + Natural Earth populated places
(Russian city names), src/panoramas/profile_impact.csv (Maps Impact, separate source), the historical counters.

Privacy rules enforced here (tests: tests/test_panoramas_catalog.py):
- only aggregates; no photo ids, links, coordinates or dates of individual panoramas;
- GEOGRAPHY and TIME are separate aggregate sets: geographic tables carry no years/months, time tables carry no places;
  statuses are tabulated by country and by year separately, never by both;
- groups with fewer than K = 3 panoramas are merged into «other»; grid cells ≥ 1 km, small cells are merged upward
  (1 → 5 → 25 km) or hidden; the home region (Primorsky Krai) starts at 5 km;
- capture dates are used only for the capture→upload delay (whole days), never published per place or per panorama.

Local-only outputs (data/private/panoramas/, outside Git): status_check.html/.csv (sample of shareLinks for a manual
check WITHOUT signing in), top_candidates.html (candidates for selected public links; nothing is published).

    python -m src.panoramas.catalog_build
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import html
import io
import json
import math
import random
import statistics
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from src.panoramas import catalog as C
from src.panoramas import history as H
from src.panoramas import impact as I

ROOT = C.ROOT
OUT = ROOT / "web" / "reports" / "panoramas" / "data" / "catalog.json"
PRIVATE = ROOT / "data" / "private" / "panoramas"
GEONAMES = ROOT / "data" / "raw" / "geo" / "geonames" / "cities1000.zip"
NE_PLACES = ROOT / "data" / "raw" / "geo" / "ne_populated" / "ne_10m_populated_places.geojson"
SOURCE_SHA = {
    "geonames/cities1000.zip": "56228ae2856f7e2b68491aea7cc8c0112561649dc999e7f8a18a055109c91299",
    "ne_populated/ne_10m_populated_places.geojson": "9b8e3de09048ef00dfc70357dbb9fa324493f214b5e0ae4daf1aa79a8d10116b",
}
K = 3                                                        # minimum published group size
HOME_ADMIN1 = ("RUS", "Приморский край")                     # coarser grid (conservative default, documented)
K_HOME = 10                                                  # home region: settlements with < 10 panoramas are merged
GRID_STEPS_KM = (1, 5, 25)
COHORTS = [("2013", 2013, 2013), ("2014", 2014, 2014), ("2015–2017", 2015, 2017), ("2018", 2018, 2018), ("2019", 2019, 2019),
           ("2020", 2020, 2020), ("2021", 2021, 2021), ("2022–2025", 2022, 2025)]
MIN_COHORT = 20
EXCLUDED_FCODES = {"PPLX", "PPLH", "PPLQ", "PPLW", "PPLCH"}  # sections of places, historical, abandoned, destroyed
LAG_BUCKETS = [("0", 0, 0), ("1", 1, 1), ("2–7", 2, 7), ("8–30", 8, 30), ("31–365", 31, 365), (">365", 366, 10 ** 6)]


def city_limit_km(pop: int) -> float:
    """distance limit from a GeoNames place point, by population (rough urban extent)"""
    return 30.0 if pop >= 1_000_000 else 15.0 if pop >= 100_000 else 8.0 if pop >= 10_000 else 4.0


def _km(lat1, lon1, lat2, lon2):
    kx = 111.32 * math.cos(math.radians((lat1 + lat2) / 2))
    return math.hypot((lon2 - lon1) * kx, (lat2 - lat1) * 111.32)


def _cyr(s):
    return any("\u0400" <= ch <= "\u04ff" for ch in s) and not any(ch in "іїєґІЇЄҐўЎ" for ch in s) and all(
        ("\u0400" <= ch <= "\u04ff") or ch in " -" for ch in s)


_TR = dict(zip("абвгдеёжзийклмнопрстуфхцчшщъыьэюя", ["a", "b", "v", "g", "d", "e", "e", "zh", "z", "i", "y", "k", "l", "m", "n", "o", "p",
                                                      "r", "s", "t", "u", "f", "kh", "ts", "ch", "sh", "shch", "", "y", "", "e", "yu", "ya"]))


def translit(s):
    return "".join(_TR.get(ch, ch) for ch in s.lower())


def best_cyrillic(alts, ascii_name):
    """the Cyrillic alternate name whose transliteration is closest to the GeoNames ASCII name (≥ 0.6), else None"""
    import difflib
    best, score = None, 0.0
    for a in alts:
        if a and _cyr(a):
            sc = difflib.SequenceMatcher(None, translit(a), ascii_name.lower()).ratio()
            if sc > score or (sc == score and best and len(a) < len(best)):   # tie → the shorter spelling
                best, score = a, sc
    return best if score >= 0.6 else None


def admin1_codes(path: Path = GEONAMES.with_name("admin1CodesASCII.txt")) -> dict:
    """GeoNames admin-1 geonameid → «CC.code» (to check that a city lies in the same region as the point)"""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        x = line.split("\t")
        if len(x) >= 4 and x[3].isdigit():
            out[int(x[3])] = x[0]
    return out


# ------------------------------------------------------------------ cities (GeoNames + NE Russian names)
class Cities:
    def __init__(self, gz: Path = GEONAMES, ne: Path = NE_PLACES, countries: set | None = None):
        self.cell = defaultdict(list)
        with zipfile.ZipFile(gz) as z, z.open("cities1000.txt") as f:
            for line in io.TextIOWrapper(f, encoding="utf-8"):
                x = line.rstrip("\n").split("\t")
                if x[6] != "P" or x[7] in EXCLUDED_FCODES or (countries and x[8] not in countries):
                    continue
                lat, lon, pop = float(x[4]), float(x[5]), int(x[14] or 0)
                cyr = best_cyrillic(x[3].split(","), x[2]) if x[8] == "RU" else None
                self.cell[(math.floor(lat), math.floor(lon))].append((int(x[0]), x[1], cyr, lat, lon, x[8], pop, f"{x[8]}.{x[10]}", x[2]))
        self.ne = defaultdict(list)
        for ft in json.loads(ne.read_text(encoding="utf-8"))["features"]:
            p = ft["properties"]
            lon, lat = ft["geometry"]["coordinates"][:2]
            if p.get("NAME_RU"):
                self.ne[p.get("ISO_A2")].append((lat, lon, p["NAME_RU"], {(p.get("NAME_EN") or "").casefold(), (p.get("NAME") or "").casefold()}))

    def ru_name(self, c):
        """Russian name: Natural Earth NAME_RU when the NE place is the same place (same name within 30 km);
        for Russia a Cyrillic GeoNames alternate name matched by transliteration; otherwise the GeoNames name."""
        gid, name, cyr, lat, lon, cc, pop, a1, ascii_ = c
        names = {name.casefold(), ascii_.casefold()}
        for a, b, r, ne_names in self.ne.get(cc, []):
            d = _km(lat, lon, a, b)
            if d <= 30 and names & ne_names:
                return r
        return cyr or name

    def assign(self, lat, lon, iso2, admin1_code=None):
        """→ (city tuple or None, at_edge: bool, distance_km).
        Candidates: GeoNames populated places of the SAME country (and the same admin-1 region when the Natural Earth
        region maps to a GeoNames admin-1 code), within a population-dependent radius. The largest candidate wins
        (a district or suburb of a city inside the city's radius and region is counted as the city)."""
        cand = []
        for gy in (-1, 0, 1):
            for gx in (-1, 0, 1):
                for c in self.cell.get((math.floor(lat) + gy, math.floor(lon) + gx), ()):
                    if c[5] != iso2 or (admin1_code and c[7] != admin1_code):
                        continue
                    d = _km(lat, lon, c[3], c[4])
                    lim = city_limit_km(c[6])
                    if d <= lim:
                        cand.append((-c[6], d / lim, d, c))
        if not cand:
            return None, False, None
        cand.sort(key=lambda t: (t[0], t[1]))
        best = cand[0]
        return best[3], best[1] > 0.7, best[2]


def assign_cities(rows, cities: Cities, a1codes: dict | None = None):
    a1codes = a1codes or {}
    for r in rows:
        r["city"] = r["city_en"] = None
        r["city_ambiguous"] = False
        if r["lat"] is None or not r.get("iso2"):
            continue
        code = a1codes.get(r.get("admin1_gn"))
        c, edge, d = cities.assign(r["lat"], r["lon"], r["iso2"], code if code and code.startswith(r["iso2"] + ".") else None)
        if c:
            r["city_gid"], r["city"], r["city_en"], r["city_ambiguous"], r["city_km"] = c[0], cities.ru_name(c), c[1], edge, d


# ------------------------------------------------------------------ statistics helpers
def quantiles(v):
    s = sorted(v)
    if not s:
        return {}
    q = lambda p: s[min(len(s) - 1, max(0, math.ceil(p * len(s)) - 1))]  # noqa: E731  (nearest-rank)
    return {"p01": q(0.01), "p05": q(0.05), "p10": q(0.10), "p25": q(0.25), "p50": statistics.median(s), "p75": q(0.75),
            "p90": q(0.90), "p95": q(0.95), "p99": q(0.99), "max": s[-1], "min": s[0]}


def concentration(v):
    if not v or not sum(v):
        return None
    s = sorted(v, reverse=True)
    tot = sum(s)
    top = lambda f: round(sum(s[:max(1, math.ceil(len(s) * f))]) / tot, 4)  # noqa: E731
    p = C.pareto(v)
    return {"top1": top(0.01), "top5": top(0.05), "top10": top(0.10), "gini": p["gini"],
            "pareto": {k: p[k]["share_of_panoramas"] for k in ("50%", "80%", "90%")},
            "pareto_n": {k: p[k]["panoramas"] for k in ("50%", "80%", "90%")}}


def lorenz(v, points=200):
    s = sorted(v, reverse=True)
    tot, n = sum(s), len(s)
    out, acc, j = [[0.0, 0.0]], 0, 0
    for k in range(1, points + 1):
        target = math.ceil(n * k / points)
        while j < target:
            acc += s[j]
            j += 1
        out.append([round(j / n, 4), round(acc / tot, 4)])
    return out


def log_bins(v):
    """histogram on a 1-2-5 logarithmic grid: [1,2), [2,5), [5,10), [10,20) … up to the maximum"""
    edges, e = [], 1
    top = max(v)
    while e <= top:
        edges.extend(x for x in (e, 2 * e, 5 * e) if x <= top)
        e *= 10
    nxt = [x for x in (2 * edges[-1], int(2.5 * edges[-1])) if x > top]
    edges.append(nxt[0] if nxt else edges[-1] * 10)
    return [{"from": a, "to_excl": b, "n": sum(1 for x in v if a <= x < b)} for a, b in zip(edges, edges[1:])]


def popularity(rows):
    v = [r["views"] for r in rows]
    return {"n": len(v), "views": sum(v), "mean": round(statistics.mean(v), 1), "quantiles": quantiles(v),
            "zero": sum(1 for x in v if x == 0), "hist": log_bins(v), "concentration": concentration(v), "lorenz": lorenz(v)}


def _suppress_rows(items, key_fn, k=K):
    keep, other = [], []
    for it in items:
        (keep if key_fn(it) >= k else other).append(it)
    return keep, other


def geo_group(rows, key, names, k_fn=lambda item: K):
    g = defaultdict(list)
    for r in rows:
        if r.get(key[0]):
            g[tuple(r[x] for x in key)].append(r)
    items = []
    for k_, rs in g.items():
        v = [r["views"] for r in rs]
        items.append({**names(k_, rs[0]), "n": len(v), "views": sum(v), "per": round(sum(v) / len(v), 1), "median": statistics.median(v),
                      "coastal": sum(1 for r in rs if r.get("geo_method") == "nearest")})
    keep = [x for x in items if x["n"] >= k_fn(x)]
    other = [x for x in items if x["n"] < k_fn(x)]
    keep.sort(key=lambda x: -x["n"])
    return keep, {"n": sum(x["n"] for x in other), "views": sum(x["views"] for x in other), "groups": len(other)}


def geography(rows):
    countries, c_other = geo_group(rows, ("adm0",), lambda k, r: {"iso3": k[0], "ru": r["country"], "en": r["country_en"]})
    admin1, a_other = geo_group(rows, ("adm0", "admin1"), lambda k, r: {"iso3": k[0], "ru": r["admin1"], "en": r["admin1_en"]})
    city_rows = [r for r in rows if r.get("city")]
    cities, ci_other = geo_group(city_rows, ("adm0", "city_gid"),
                                 lambda k, r: {"iso3": k[0], "gid": k[1], "ru": r["city"], "en": r["city_en"], "home": (r["adm0"], r["admin1"]) == HOME_ADMIN1},
                                 k_fn=lambda x: K_HOME if x["home"] else K)
    for c in cities:
        c.pop("home", None)
    return {"countries": countries, "countries_other": c_other, "admin1": admin1, "admin1_other": a_other,
            "cities": cities, "cities_other": ci_other,
            "unassigned": sum(1 for r in rows if not r.get("adm0")),
            "coastal_total": sum(1 for r in rows if r.get("geo_method") == "nearest"),
            "city_assigned": len(city_rows), "city_ambiguous": sum(1 for r in city_rows if r["city_ambiguous"])}


def _cell(lat, lon, km):
    dlat = km / 111.32
    row = math.floor(lat / dlat)
    latc = (row + 0.5) * dlat
    dlon = km / (111.32 * max(0.05, math.cos(math.radians(latc))))
    col = math.floor(lon / dlon)
    return (km, row, col), (round(latc, 4), round((col + 0.5) * dlon, 4))


def grid(rows):
    """hierarchical grid: start at 1 km (5 km in the home region); cells with < K panoramas move up 1 → 5 → 25 km;
    what is still < K at 25 km is hidden (counted per country only)."""
    pending = [(r, 5 if (r.get("adm0"), r.get("admin1")) == HOME_ADMIN1 else 1) for r in rows if r["lat"] is not None]
    cells, hidden = [], Counter()
    for step in GRID_STEPS_KM:
        g = defaultdict(list)
        nxt = []
        for r, start in pending:
            if start > step:
                nxt.append((r, start))
                continue
            key, center = _cell(r["lat"], r["lon"], step)
            g[key].append((r, center))
        for key, items in g.items():
            if len(items) >= K:
                iso3 = Counter(x[0].get("adm0") for x in items).most_common(1)[0][0]
                city = Counter(x[0].get("city_gid") for x in items).most_common(1)[0][0]
                cells.append({"km": step, "lat": items[0][1][0], "lon": items[0][1][1], "n": len(items),
                              "views": sum(x[0]["views"] for x in items), "iso3": iso3, "city": city})
            elif step == GRID_STEPS_KM[-1]:
                for r, _ in items:
                    hidden[r.get("adm0") or "?"] += 1
            else:
                nxt.extend((r, step * 5) for r, _ in items)
        pending = nxt
    cells.sort(key=lambda c: (-c["n"], c["lat"], c["lon"]))
    return {"cells": cells, "hidden": dict(hidden), "steps_km": list(GRID_STEPS_KM), "k": K, "home_start_km": 5}


def cohort_of(year):
    return next((name for name, a, b in COHORTS if a <= year <= b), None)


def generations(rows, export_date):
    out = []
    for name, a, b in COHORTS:
        rs = [r for r in rows if a <= r["upload"].year <= b]
        if not rs:
            continue
        v = [r["views"] for r in rs]
        age = [(export_date - r["upload"].date()).days for r in rs]
        item = {"cohort": name, "n": len(rs), "small": len(rs) < MIN_COHORT}
        if len(rs) >= MIN_COHORT:
            vpd = [r["views"] / max(1, (export_date - r["upload"].date()).days) for r in rs]
            item.update({"views": sum(v), "mean": round(statistics.mean(v), 1), "quantiles": {k: x for k, x in quantiles(v).items() if k in ("p10", "p25", "p50", "p75", "p90")},
                         "concentration": concentration(v), "age_days_median": statistics.median(age),
                         "views_per_day_median": round(statistics.median(vpd), 3), "views_per_day_pooled": round(sum(v) / sum(age), 2)})
        out.append(item)
    return out


def publications(rows):
    by_year = Counter(r["upload"].year for r in rows)
    by_month = Counter(r["upload"].strftime("%Y-%m") for r in rows)
    months, acc, cum = sorted(by_month), 0, []
    for m in months:
        acc += by_month[m]
        cum.append([m, acc])
    lag = [(r["upload"].date() - r["capture"].date()).days for r in rows if r["capture"] and r["upload"]]
    lag_year = defaultdict(list)
    for r in rows:
        lag_year[r["upload"].year].append((r["upload"].date() - r["capture"].date()).days)
    return {"by_year": dict(sorted(by_year.items())), "by_month": [[m, by_month[m]] for m in months], "cumulative": cum,
            "lag": {"n": len(lag), "negative": sum(1 for x in lag if x < 0), "quantiles": quantiles(lag), "mean": round(statistics.mean(lag), 2),
                    "buckets": [{"label": lab, "n": sum(1 for x in lag if a <= x <= b)} for lab, a, b in LAG_BUCKETS]},
            "lag_by_year": {y: {"n": len(v), "median": statistics.median(v)} for y, v in sorted(lag_year.items()) if len(v) >= MIN_COHORT}}


def statuses(rows, coord_groups):
    def tab(keyf):
        g = defaultdict(Counter)
        for r in rows:
            g[keyf(r)][r["status"]] += 1
        return g
    by_c = tab(lambda r: (r.get("adm0"), r.get("country"), r.get("country_en")))
    countries = [{"iso3": k[0], "ru": k[1], "en": k[2], **dict(v), "n": sum(v.values())} for k, v in by_c.items() if k[0]]
    keep, other = _suppress_rows(countries, lambda x: x["n"])
    keep.sort(key=lambda x: -x["n"])
    by_y = tab(lambda r: cohort_of(r["upload"].year))
    years = [{"cohort": name, **dict(by_y[name]), "n": sum(by_y[name].values())} for name, _, _ in COHORTS if name in by_y]
    bands = [("1–99", 1, 99), ("100–999", 100, 999), ("1 000–9 999", 1000, 9999), ("10 000+", 10000, 10 ** 12)]
    by_b = [{"band": lab, **dict(Counter(r["status"] for r in rows if a <= r["views"] <= b))} for lab, a, b in bands]
    in_group = lambda r: coord_groups[(round(r["lat"], 6), round(r["lon"], 6))] > 1  # noqa: E731
    dup = {s: {"n": sum(1 for r in rows if r["status"] == s), "in_shared_coords": sum(1 for r in rows if r["status"] == s and in_group(r))}
           for s in ("PUBLISHED", "REJECTED_UNKNOWN")}
    return {"total": dict(Counter(r["status"] for r in rows)),
            "views": {s: sum(r["views"] for r in rows if r["status"] == s) for s in ("PUBLISHED", "REJECTED_UNKNOWN")},
            "by_country": keep, "by_country_other": {"n": sum(x["n"] for x in other), "groups": len(other)},
            "by_cohort": years, "by_views_band": by_b, "shared_coordinates": dup,
            "shared_coordinates_groups": sum(1 for v in coord_groups.values() if v > 1),
            "shared_coordinates_panoramas": sum(v for v in coord_groups.values() if v > 1)}


def history_vs_catalogue(rows):
    hist = H.load()
    pan = H.last_value(hist["Panoramas"])
    pv = H.last_value(hist["Panoramas_views"])
    pan_d = dt.date.fromisoformat(pan["date"])
    series = []
    for s in H.detect_series(hist["Panoramas"]):
        f, t = dt.date.fromisoformat(s["from"]), dt.date.fromisoformat(s["to"])
        series.append({"id": s["id"], "from": s["from"], "to": s["to"], "bracket_days": s["bracket_days"], "counter_added": s["added"],
                       "catalogue_in_bracket": sum(1 for r in rows if f < r["upload"].date() <= t),
                       "catalogue_within_3d": sum(1 for r in rows if f - dt.timedelta(days=3) < r["upload"].date() <= t + dt.timedelta(days=3))})
    return {"counter": {"value": pan["value"], "date": pan["date"], "rounded_to": pan["rounded_to"]},
            "counter_views": {"value": pv["value"], "date": pv["date"], "rounded_to": pv["rounded_to"]},
            "catalogue_n": len(rows), "counter_minus_catalogue": pan["value"] - len(rows),
            "catalogue_uploaded_by_counter_date": sum(1 for r in rows if r["upload"].date() <= pan_d),
            "catalogue_uploaded_after_counter_date": sum(1 for r in rows if r["upload"].date() > pan_d),
            "series": series}


def build_set(rows, export_date, coord_groups, with_grid=False):
    d = {"n": len(rows), "views": sum(r["views"] for r in rows), "popularity": popularity(rows), "geography": geography(rows),
         "generations": generations(rows, export_date), "publications": publications(rows)}
    if with_grid:
        d["grid"] = grid(rows)
        shown = {c["gid"] for c in d["geography"]["cities"]}
        for c in d["grid"]["cells"]:                       # only cities that are published themselves are referenced
            if c["city"] not in shown:
                c["city"] = None
    return d


# ------------------------------------------------------------------ local-only files for the owner (never published)
def status_sample(rows, n_rej=9, n_pub=5, seed=20261127):
    """Stratified sample for a manual public-visibility check: different countries, upload years and popularity
    bands; REJECTED_UNKNOWN plus a PUBLISHED control group. Deterministic (fixed seed)."""
    rnd = random.Random(seed)
    band = lambda r: 0 if r["views"] < 100 else 1 if r["views"] < 5000 else 2  # noqa: E731
    out = []
    for status, k in (("REJECTED_UNKNOWN", n_rej), ("PUBLISHED", n_pub)):
        pool = sorted((r for r in rows if r["status"] == status), key=lambda r: r["id"])
        rnd.shuffle(pool)
        chosen, seen_c, seen_y, seen_b = [], Counter(), Counter(), Counter()
        while len(chosen) < k and pool:
            # prefer the least-represented country, then year, then popularity band
            r = min(pool, key=lambda x: (seen_c[x.get("adm0")], seen_y[x["upload"].year], seen_b[band(x)]))
            pool.remove(r)
            chosen.append(r)
            seen_c[r.get("adm0")] += 1
            seen_y[r["upload"].year] += 1
            seen_b[band(r)] += 1
        out.extend(chosen)
    return out


def write_private(rows, raw_links, sample, top):
    PRIVATE.mkdir(parents=True, exist_ok=True)
    def table(rs, extra_cols=True):
        tr = []
        for i, r in enumerate(rs, 1):
            link = raw_links.get(r["id"], "")
            tr.append(f"<tr><td>{i}</td><td>{html.escape(r['status'])}</td><td>{html.escape(r.get('country') or '?')}</td>"
                      f"<td>{html.escape(r.get('city') or '—')}</td><td>{r['upload'].year}</td><td>{r['views']:,}</td>"
                      f"<td><a href=\"{html.escape(link)}\" target=\"_blank\" rel=\"noopener noreferrer\">открыть</a></td>"
                      + ("<td>☐ видна&nbsp;&nbsp;☐ не видна&nbsp;&nbsp;☐ ошибка</td><td></td>" if extra_cols else "") + "</tr>")
        return "\n".join(tr)
    head = ("<!doctype html><meta charset=utf-8><title>{t}</title><style>body{{font:14px system-ui;margin:24px}}table{{border-collapse:collapse}}"
            "td,th{{border:1px solid #999;padding:4px 8px}}</style><h1>{t}</h1>")
    (PRIVATE / "status_check.html").write_text(
        head.format(t="Проверка публичной доступности (локально, не публиковать)")
        + "<p>Откройте каждую ссылку в <b>приватном окне браузера без входа в Google</b> (Ctrl+Shift+N). Отметьте: панорама "
          "открывается и видна / не видна (ошибка, «нет изображения», перенаправление на карту без панорамы). Статус API не меняется "
          "этой проверкой; результат записывается отдельно в status_check.csv (колонка public_check).</p>"
        + "<table><tr><th>#</th><th>Статус API</th><th>Страна</th><th>Город</th><th>Год загрузки</th><th>Просмотры</th><th>Ссылка</th>"
          "<th>Результат</th><th>Комментарий</th></tr>" + table(sample) + "</table>", encoding="utf-8")
    with (PRIVATE / "status_check.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["n", "photo_id", "api_status", "country", "city", "upload_year", "views", "share_link", "public_check", "comment", "checked_on"])
        for i, r in enumerate(sample, 1):
            w.writerow([i, r["id"], r["status"], r.get("country"), r.get("city"), r["upload"].year, r["views"], raw_links.get(r["id"], ""), "", "", ""])
    (PRIVATE / "top_candidates.html").write_text(
        head.format(t="Кандидаты для публичных ссылок (локально, не публиковать)")
        + "<p>Топ по накопленным просмотрам на 27.11.2026, только статус API PUBLISHED. В публичный отчёт ссылки попадут только после "
          "проверки доступности без входа в Google и согласования владельцем (место — город/страна, время — год).</p>"
        + "<table><tr><th>#</th><th>Статус API</th><th>Страна</th><th>Город</th><th>Год загрузки</th><th>Просмотры</th><th>Ссылка</th></tr>"
        + table(top, extra_cols=False) + "</table>", encoding="utf-8")


def main():
    path = C.latest_csv()
    rows = C.load(path)
    for rel, sha in SOURCE_SHA.items():
        p = ROOT / "data" / "raw" / "geo" / rel
        if hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            raise RuntimeError(f"reference file changed: {rel}")
    export_date = dt.date.fromisoformat(rows[0]["export_date"])
    C.geo_assign(rows)
    assign_cities(rows, Cities(countries={r["iso2"] for r in rows if r.get("iso2")}), admin1_codes())
    coord_groups = Counter((round(r["lat"], 6), round(r["lon"], 6)) for r in rows)
    man = json.loads((C.CAT_DIR / "manifest.json").read_text(encoding="utf-8"))
    imp = {o.metric: {"value": o.value, "date": o.date, "approx": o.approx, "origin": o.origin} for o in I.load()}
    published = [r for r in rows if r["status"] == "PUBLISHED"]
    data = {
        "meta": {"export_date": export_date.isoformat(), "source": "Street View Publish API photos.list (view=BASIC)",
                 "n": len(rows), "views": sum(r["views"] for r in rows), "n_published": len(published),
                 "views_published": sum(r["views"] for r in published),
                 "n_countries": len({r["adm0"] for r in rows if r.get("adm0")}),
                 "n_admin1": len({(r["adm0"], r["admin1"]) for r in rows if r.get("admin1")}),
                 "export_checks": man["checks"], "k": K, "cohort_min": MIN_COHORT, "impact": imp,
                 "time_precision": {"capture": "day (API returns 00:00:00Z)", "upload": "hour"},
                 "references": {"admin": "Natural Earth 1:10m admin-1, 1:50m admin-0 (public domain)",
                                "cities": "GeoNames cities1000 (CC BY 4.0) + Natural Earth populated places (RU names)"},
                 "city_rule": {"limits_km": {"pop>=1e6": 30, "pop>=1e5": 15, "pop>=1e4": 8, "other": 4}, "same_country": True,
                               "excluded_feature_codes": sorted(EXCLUDED_FCODES)}},
        "sets": {"all": build_set(rows, export_date, coord_groups, with_grid=True), "published": build_set(published, export_date, coord_groups)},
        "statuses": statuses(rows, coord_groups),
        "history": history_vs_catalogue(rows),
    }
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str), encoding="utf-8")
    links = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            links[r["photo_id"]] = r["share_link"]
    sample = status_sample(rows)
    top = sorted(published, key=lambda r: -r["views"])[:15]
    write_private(rows, links, sample, top)
    print(f"[catalog] {OUT.relative_to(ROOT)}: {OUT.stat().st_size // 1024} KB; status sample {len(sample)}; candidates {len(top)} (local only)")
    return data


if __name__ == "__main__":
    main()
