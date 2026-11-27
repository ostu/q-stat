"""Stage 10b: profile of the owner's Street View catalogue export (local data → aggregates only).

Input: data/raw/panoramas/catalog/catalog_<date>.csv + manifest.json (outside Git, written by export_catalog.py).
Output:
- data/derived/panoramas/catalog_geo.csv — per-photo country/admin-1 (LOCAL, outside Git; no coordinates kept);
- _diagnostics/panoramas/catalog_summary.json — aggregates only (counts, distributions, shares). No photo ids, links,
  coordinates or exact capture dates; geographic groups with fewer than MIN_GROUP panoramas are merged into «other».

Geography is assigned offline from Natural Earth polygons already on disk (public domain): admin-0 1:50m and
admin-1 1:10m. No geocoding service is called.

    python -m src.panoramas.catalog
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import math
import statistics
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAT_DIR = ROOT / "data" / "raw" / "panoramas" / "catalog"
DERIVED = ROOT / "data" / "derived" / "panoramas"
SUMMARY = ROOT / "_diagnostics" / "panoramas" / "catalog_summary.json"
NE_ADMIN0 = ROOT / "data" / "raw" / "ne_admin0_50m" / "ne_50m_admin_0_countries.geojson"
NE_ADMIN1 = ROOT / "data" / "raw" / "dtp_src" / "ne_admin1_10m" / "ne_10m_admin_1_states_provinces.geojson"
MIN_GROUP = 3                         # suppression threshold for published geographic groups
NEAREST_KM = 30                       # coastal fallback radius
VIEW_BUCKETS = [0, 1, 10, 100, 1_000, 10_000, 100_000, 1_000_000]


# ------------------------------------------------------------------ input
def latest_csv(cat_dir: Path = CAT_DIR) -> Path:
    c = sorted(cat_dir.glob("catalog_*.csv"))
    if not c:
        raise FileNotFoundError("no catalog_<date>.csv — run src.panoramas.export_catalog first")
    return c[-1]


def _ts(s):
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def _f(s):
    try:
        v = float(s)
        return None if math.isnan(v) else v
    except (TypeError, ValueError):
        return None


def load(path: Path) -> list[dict]:
    out = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            out.append({"id": r["photo_id"], "capture": _ts(r["capture_time"]), "upload": _ts(r["upload_time"]),
                        "lat": _f(r["lat"]), "lon": _f(r["lon"]), "views": int(r["view_count"]) if r["view_count"] not in ("", None) else None,
                        "share": bool(r["share_link"]), "status": r["maps_publish_status"] or "", "transfer": r["transfer_status"] or "",
                        "places": [x for x in (r["place_names"] or "").split(";") if x], "export_date": r["export_date"]})
    return out


# ------------------------------------------------------------------ offline point-in-polygon (Natural Earth)
def _rings(geom):
    if geom["type"] == "Polygon":
        return [geom["coordinates"]]
    if geom["type"] == "MultiPolygon":
        return geom["coordinates"]
    return []


def _in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


class PolyIndex:
    def __init__(self, path: Path, key):
        gj = json.loads(path.read_text(encoding="utf-8"))
        self.items = []
        for ft in gj["features"]:
            polys = _rings(ft["geometry"]) if ft.get("geometry") else []
            for poly in polys:
                xs = [p[0] for p in poly[0]]
                ys = [p[1] for p in poly[0]]
                self.items.append(((min(xs), min(ys), max(xs), max(ys)), poly, key(ft["properties"])))
        self.cell = defaultdict(list)                       # 1° grid → candidate polygons
        for k, (bb, _, _) in enumerate(self.items):
            for gx in range(math.floor(bb[0]), math.floor(bb[2]) + 1):
                for gy in range(math.floor(bb[1]), math.floor(bb[3]) + 1):
                    self.cell[(gx, gy)].append(k)

    def find(self, lon, lat):
        for k in self.cell.get((math.floor(lon), math.floor(lat)), ()):
            bb, poly, val = self.items[k]
            if bb[0] <= lon <= bb[2] and bb[1] <= lat <= bb[3] and _in_ring(lon, lat, poly[0]) \
                    and not any(_in_ring(lon, lat, hole) for hole in poly[1:]):
                return val
        return None

    def nearest(self, lon, lat, max_km=NEAREST_KM):
        """nearest polygon by vertex distance within max_km (coastal points outside generalised coastlines)"""
        best, best_d = None, max_km
        kx = 111.32 * math.cos(math.radians(lat))
        for gx in (-1, 0, 1):
            for gy in (-1, 0, 1):
                for k in self.cell.get((math.floor(lon) + gx, math.floor(lat) + gy), ()):
                    bb, poly, val = self.items[k]
                    if lon < bb[0] - 0.5 or lon > bb[2] + 0.5 or lat < bb[1] - 0.5 or lat > bb[3] + 0.5:
                        continue
                    for x, y in poly[0][::1]:
                        d = math.hypot((x - lon) * kx, (y - lat) * 111.32)
                        if d < best_d:
                            best, best_d = val, d
        return best


def geo_assign(rows: list[dict]) -> None:
    a0 = PolyIndex(NE_ADMIN0, lambda p: p.get("ADM0_A3") or p.get("ISO_A3"))
    a0_names = {}
    for ft in json.loads(NE_ADMIN0.read_text(encoding="utf-8"))["features"]:
        pr = ft["properties"]
        a0_names[pr.get("ADM0_A3") or pr.get("ISO_A3")] = pr.get("NAME_RU") or pr.get("NAME")
    a1 = PolyIndex(NE_ADMIN1, lambda p: (p.get("adm0_a3"), p.get("name_ru") or p.get("name") or "?", p.get("iso_a2"), p.get("name_en") or p.get("name") or "?", p.get("gn_id")))
    a0_iso2, a0_en = {}, {}
    for ft in json.loads(NE_ADMIN0.read_text(encoding="utf-8"))["features"]:
        pr = ft["properties"]
        a0_iso2[pr.get("ADM0_A3")] = pr.get("ISO_A2_EH") if pr.get("ISO_A2") in (None, "-99") else pr.get("ISO_A2")
        a0_en[pr.get("ADM0_A3")] = pr.get("NAME_EN") or pr.get("NAME")
    for r in rows:
        r["country"] = r["admin1"] = r["geo_method"] = r["adm0"] = r["iso2"] = r["country_en"] = r["admin1_en"] = None
        if r["lat"] is None or r["lon"] is None:
            continue
        # admin-1 1:10m is the more detailed layer: its country code wins over admin-0 1:50m (border rivers, coasts)
        c1 = a1.find(r["lon"], r["lat"])
        method = "inside"
        if not c1:
            c1 = a1.nearest(r["lon"], r["lat"])
            method = "nearest" if c1 else None
        c0 = c1[0] if c1 else a0.find(r["lon"], r["lat"])
        r["country"] = a0_names.get(c0) or (c0 if c0 else None)
        r["admin1"] = c1[1] if c1 else None
        r["adm0"], r["country_en"] = c0, a0_en.get(c0) or c0
        r["iso2"] = (c1[2] if c1 and c1[2] not in (None, "-99") else a0_iso2.get(c0))
        r["admin1_en"] = c1[3] if c1 else None
        r["admin1_gn"] = int(c1[4]) if c1 and c1[4] not in (None, -1, "-1") else None
        r["geo_method"] = method if c1 else ("admin0_only" if c0 else None)


# ------------------------------------------------------------------ metrics
def pareto(views: list[int], shares=(0.5, 0.8, 0.9)) -> dict:
    v = sorted(views, reverse=True)
    tot = sum(v)
    out, acc, i = {}, 0, 0
    for s in shares:
        while i < len(v) and acc < s * tot:
            acc += v[i]
            i += 1
        out[f"{int(s * 100)}%"] = {"panoramas": i, "share_of_panoramas": round(i / len(v), 4)}
    for top in (0.01, 0.1):
        k = max(1, round(len(v) * top))
        out[f"top_{int(top * 100)}%_share_of_views"] = round(sum(v[:k]) / tot, 4)
    n = len(v)
    asc = v[::-1]
    out["gini"] = round(sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(asc)) / (n * tot), 4) if tot else None
    return out


def buckets(views: list[int]) -> list[dict]:
    res = []
    for k, lo in enumerate(VIEW_BUCKETS):
        hi = VIEW_BUCKETS[k + 1] if k + 1 < len(VIEW_BUCKETS) else None
        n = sum(1 for x in views if x >= lo and (hi is None or x < hi))
        res.append({"from": lo, "to_excl": hi, "panoramas": n})
    return res


def _q(v, p):
    s = sorted(v)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]


def suppress(counter: Counter, k=MIN_GROUP) -> dict:
    out, other = {}, 0
    for key, n in counter.most_common():
        if n >= k:
            out[key] = n
        else:
            other += n
    if other:
        out["(other, groups < %d)" % k] = other
    return out


def grid_cells(rows, km=1.0):
    """count of panoramas per ~km grid cell (equal-angle in latitude, scaled in longitude)"""
    c = Counter()
    dlat = km / 111.32
    for r in rows:
        if r["lat"] is None:
            continue
        dlon = km / (111.32 * max(0.05, math.cos(math.radians(r["lat"]))))
        c[(math.floor(r["lat"] / dlat), math.floor(r["lon"] / dlon))] += 1
    return c


def profile(rows: list[dict], manifest: dict | None = None) -> dict:
    n = len(rows)
    views = [r["views"] for r in rows if r["views"] is not None]
    published = [r for r in rows if r["status"] == "PUBLISHED"]
    pv = [r["views"] for r in published if r["views"] is not None]
    cap = [r for r in rows if r["capture"]]
    upl = [r for r in rows if r["upload"]]
    geo = [r for r in rows if r["lat"] is not None]
    lag = [(r["upload"].date() - r["capture"].date()).days for r in rows if r["capture"] and r["upload"]]   # whole days: captureTime is day-precision
    export_date = dt.date.fromisoformat(rows[0]["export_date"]) if rows else None
    age_years = [(export_date - r["upload"].date()).days / 365.25 for r in rows if r["upload"]]
    vpy = [r["views"] / max(0.25, (export_date - r["upload"].date()).days / 365.25) for r in rows if r["upload"] and r["views"] is not None]

    by_upload_year = Counter(r["upload"].year for r in upl)
    views_by_upload_year = defaultdict(int)
    for r in upl:
        views_by_upload_year[r["upload"].year] += r["views"] or 0
    cells = grid_cells(rows)
    cell_sizes = Counter(min(n_, 10) for n_ in cells.values())
    countries = Counter(r["country"] or "(unassigned)" for r in geo)
    admin1 = Counter(f"{r['country']} / {r['admin1']}" for r in geo if r["admin1"])
    # re-identification: how many panoramas are alone in their (admin-1, upload month) and (admin-1, capture day) group
    g_month = Counter((r.get("admin1"), r["upload"].strftime("%Y-%m")) for r in rows if r["upload"])
    g_day = Counter((r.get("admin1"), r["capture"].date()) for r in rows if r["capture"])
    g_cell_day = Counter((k, r["capture"].date()) for r in rows if r["capture"] and r["lat"] is not None
                         for k in [(math.floor(r["lat"] / (1 / 111.32)), math.floor(r["lon"] / (1 / (111.32 * max(0.05, math.cos(math.radians(r["lat"])))))))])
    return {
        "export": {k: (manifest or {}).get(k) for k in ("started", "finished_at", "pages", "raw_lines", "unique_photo_ids", "duplicates", "checks")},
        "n_unique": n,
        "status": dict(Counter(r["status"] or "(empty)" for r in rows)),
        "transfer_status": dict(Counter(r["transfer"] or "(empty)" for r in rows)),
        "share_link_present": sum(r["share"] for r in rows),
        "views": {"total": sum(views), "with_value": len(views), "mean": round(statistics.mean(views), 1) if views else None,
                  "median": statistics.median(views) if views else None, "p90": _q(views, 0.9) if views else None,
                  "p99": _q(views, 0.99) if views else None, "max": max(views) if views else None, "zero": sum(1 for x in views if x == 0),
                  "buckets": buckets(views), "published_total": sum(pv), "published_n": len(pv)},
        "pareto": pareto(views) if views and sum(views) else None,
        "completeness": {"coordinates": len(geo), "capture_time": len(cap), "upload_time": len(upl), "places": sum(1 for r in rows if r["places"]),
                         "capture_and_upload": len(lag)},
        "time": {"capture_first_month": min(r["capture"] for r in cap).strftime("%Y-%m") if cap else None,     # month only: no exact dates
                 "capture_last_month": max(r["capture"] for r in cap).strftime("%Y-%m") if cap else None,
                 "upload_first_month": min(r["upload"] for r in upl).strftime("%Y-%m") if upl else None,
                 "upload_last_month": max(r["upload"] for r in upl).strftime("%Y-%m") if upl else None,
                 "by_upload_year": dict(sorted(by_upload_year.items())),
                 "by_capture_year": dict(sorted(Counter(r["capture"].year for r in cap).items())),
                 "views_by_upload_year": dict(sorted(views_by_upload_year.items())),
                 "median_views_by_upload_year": {y: statistics.median([r["views"] for r in upl if r["upload"].year == y and r["views"] is not None])
                                                 for y in sorted(by_upload_year)}},
        "lag_days": {"n": len(lag), "negative": sum(1 for x in lag if x < 0), "median": round(statistics.median(lag), 1) if lag else None,
                     "p10": round(_q(lag, 0.1), 1) if lag else None, "p90": round(_q(lag, 0.9), 1) if lag else None,
                     "buckets": {"<1 day": sum(1 for x in lag if 0 <= x < 1), "1-7": sum(1 for x in lag if 1 <= x < 7),
                                 "7-30": sum(1 for x in lag if 7 <= x < 30), "30-365": sum(1 for x in lag if 30 <= x < 365),
                                 ">=365": sum(1 for x in lag if x >= 365), "negative": sum(1 for x in lag if x < 0)}},
        "age_normalised": {"median_age_years": round(statistics.median(age_years), 2) if age_years else None,
                           "median_views_per_year_since_upload": round(statistics.median(vpy), 1) if vpy else None},
        "geography": {"method": dict(Counter(r.get("geo_method") or "unassigned" for r in geo)), "countries": suppress(countries), "n_countries": len([c for c in countries if c != "(unassigned)"]),
                      "unassigned": countries.get("(unassigned)", 0), "admin1_groups": len(admin1),
                      "admin1_top": dict(list(suppress(admin1).items())[:40]),
                      "bbox_whole_degrees": [math.floor(min(r["lon"] for r in geo)), math.floor(min(r["lat"] for r in geo)),
                                             math.ceil(max(r["lon"] for r in geo)), math.ceil(max(r["lat"] for r in geo))] if geo else None},
        "grid_1km": {"cells": len(cells), "cells_by_size(10=10+)": dict(sorted(cell_sizes.items())),
                     "panoramas_in_cells_lt3": sum(v for v in cells.values() if v < 3)},
        "reidentification": {"unique_in_admin1_upload_month": sum(1 for v in g_month.values() if v == 1),
                             "unique_in_admin1_capture_day": sum(1 for v in g_day.values() if v == 1),
                             "groups_admin1_capture_day": len(g_day),
                             "unique_in_1km_cell_capture_day": sum(1 for v in g_cell_day.values() if v == 1),
                             "groups_1km_cell_capture_day": len(g_cell_day)},
    }


def compare_history(rows: list[dict]) -> dict:
    """Catalogue (current state) vs the historical counter series and the Maps Impact source — never merged.
    The catalogue only contains panoramas that still exist, so counts up to a past date are a LOWER bound of what the
    counter showed then; current viewCount includes views accumulated after the historical date."""
    from src.panoramas import history as H, impact as I
    hist = H.load()
    pan = H.last_value(hist["Panoramas"]); pan_d = dt.date.fromisoformat(pan["date"])
    pv = H.last_value(hist["Panoramas_views"]); pv_d = dt.date.fromisoformat(pv["date"])
    ph = H.last_value(hist["Photos_views"])
    up_by = lambda d: sum(1 for r in rows if r["upload"] and r["upload"].date() <= d)  # noqa: E731
    series = []
    for s in H.detect_series(hist["Panoramas"]):
        f, t = dt.date.fromisoformat(s["from"]), dt.date.fromisoformat(s["to"])
        n_in = sum(1 for r in rows if r["upload"] and f < r["upload"].date() <= t)
        series.append({"id": s["id"], "bracket_days": s["bracket_days"], "counter_added": s["added"], "catalogue_uploads_in_bracket": n_in})
    yearly_counter = {}
    for y in range(2014, 2023):
        a = H.value_near(hist["Panoramas"], dt.date(y, 1, 1), 31)
        b = H.value_near(hist["Panoramas"], dt.date(y + 1, 1, 1), 31)
        if a and b:
            yearly_counter[y] = {"counter_change": b.value - a.value,
                                 "catalogue_uploads": sum(1 for r in rows if r["upload"] and a.date < r["upload"].date() <= b.date)}
    imp = I.load()
    mv = next(o for o in imp if o.metric == "all_time_media_views")
    total = sum(r["views"] or 0 for r in rows)
    return {
        "panoramas": {"counter_last": pan["value"], "counter_date": pan["date"], "counter_rounded_to": pan["rounded_to"],
                      "catalogue_uploaded_by_counter_date": up_by(pan_d), "catalogue_now": len(rows),
                      "difference_counter_minus_catalogue": pan["value"] - up_by(pan_d)},
        "panorama_views": {"counter_last": pv["value"], "counter_date": pv["date"], "counter_rounded_to": pv["rounded_to"],
                           "catalogue_sum_now": total, "difference": total - pv["value"],
                           "avg_per_day_since_counter_if_same_scope": round((total - pv["value"]) / (dt.date.fromisoformat(rows[0]["export_date"]) - pv_d).days, 1)},
        "photos_views": {"counter_last": ph["value"], "counter_date": ph["date"]},
        "maps_impact": {"all_time_media_views": mv.value, "date": mv.date, "minus_catalogue_panorama_views": mv.value - total,
                        "compare": I.compare_with_history(imp, (ph["date"], ph["value"]), (pv["date"], pv["value"]))},
        "series_vs_catalogue": series,
        "yearly_counter_vs_catalogue": yearly_counter,
    }


def main():
    path = latest_csv()
    rows = load(path)
    geo_assign(rows)
    DERIVED.mkdir(parents=True, exist_ok=True)
    with (DERIVED / "catalog_geo.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["photo_id", "country", "admin1"])
        w.writerows([r["id"], r["country"] or "", r["admin1"] or ""] for r in rows)
    mpath = CAT_DIR / "manifest.json"
    man = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else None
    prof = profile(rows, man)
    prof["history_comparison"] = compare_history(rows)
    SUMMARY.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY.write_text(json.dumps(prof, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    print(json.dumps(prof, indent=1, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
