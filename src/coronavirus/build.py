"""Reproducible build of the coronavirus retrospective datasets.

    python -m src.coronavirus.build [--update-lock] [--cache data/raw]

Steps: fetch & verify pinned sources → statistical units & ISO normalisation → aggregation of provinces
→ weekly aggregation → absolute / relative indicators → CFR → peaks → excess mortality (derived only)
→ quality analyses → WHO reconciliation → compact JSON for the browser + provenance manifest.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

from src.common import jsonio, provenance, worldmap
from src.common.population import WPP, GEO_REGIONS
from . import excess as excess_mod
from . import jhu, metrics as M, peaks as P, quality as Q
from .sources import SOURCES, SNAPSHOTS

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "coronavirus" / "data"
GEO_OUT = ROOT / "web" / "assets" / "geo" / "world-ne50m.json"
LOCK = Path(__file__).with_name("sources.lock.json")
YEARS = (2020, 2021, 2022, 2023)
RANK_MIN_POP = 1_000_000
ANNOTATIONS = [
    {"date": "2020-03-11", "key": "ann_who_pandemic"},
    {"date": "2021-08-05", "key": "ann_jhu_recovered_stop"},
    {"date": "2023-03-09", "key": "ann_jhu_end"},
]


def build(cache: Path, update_lock=False, log=print, write=True):
    recs = provenance.fetch_all(SOURCES, cache, LOCK, update_lock=update_lock, log=log)
    path = {k: Path(v["path"]) for k, v in recs.items()}

    # ---------- JHU + units
    dates, conf_rows = jhu.load_series(path["jhu_confirmed"])
    d2, death_rows = jhu.load_series(path["jhu_deaths"])
    d3, rec_rows = jhu.load_series(path["jhu_recovered"])
    assert dates == d2 == d3, "JHU files must share the same dates"
    assert set(conf_rows) == set(death_rows), "confirmed/deaths must have the same rows"
    lookup = jhu.load_lookup(path["jhu_lookup"])
    cldr_ru = jhu.load_cldr_territories(path["cldr_ru"])
    units = jhu.build_units(conf_rows, lookup, cldr_ru)
    n = len(dates)
    conf = jhu.aggregate(conf_rows, units, n)
    deaths = jhu.aggregate(death_rows, units, n)
    rec = jhu.aggregate(rec_rows, units, n)

    # ---------- population & regions (UN WPP 2024)
    wpp = WPP(path["un_wpp2024"])
    for u in units.values():
        if u.type != "country":
            continue
        u.region, u.subregion = wpp.region(u.id)
        for y in YEARS:
            vals = [wpp.population(m, y) for m in u.members]
            u.pop[y] = sum(v for v in vals if v)
        u.pop_missing_members = [m for m in u.members if wpp.population(m, 2020) is None]

    # ---------- weekly
    weeks, last_idx, partial = M.build_weeks(dates)
    W = len(weeks)
    wk = {}
    for uid, u in units.items():
        nc = M.weekly_new(conf[uid], last_idx)
        nd = M.weekly_new(deaths[uid], last_idx)
        wk[uid] = {
            "nc": nc, "nd": nd,
            "cc": M.weekly_cum(conf[uid], last_idx), "cd": M.weekly_cum(deaths[uid], last_idx),
            "ic": M.per_capita(nc, weeks, u.pop, 1e5) if u.type == "country" else [None] * W,
            "id": M.per_capita(nd, weeks, u.pop, 1e6) if u.type == "country" else [None] * W,
        }

    # ---------- per-unit summary, CFR, peaks, flags
    snap21 = None
    rev = {}
    for tag, kinds in SNAPSHOTS.items():
        rev[tag] = {k: Q.revisions(conf if k == "confirmed" else deaths, dates,
                                   path[f"jhu_{k}_{tag.replace('-', '')}"], units) for k in kinds}
    # per-unit revision share vs 2021-08-09 (deaths)
    s_dates, s_rows = jhu.load_series(path["jhu_deaths_20210809"])
    by_name = {u.name_en: u.id for u in units.values()}
    s_agg = {}
    for (p_, c), vals in s_rows.items():
        uid = by_name.get(c)
        if uid:
            acc = s_agg.setdefault(uid, [0] * len(s_dates))
            for i, v in enumerate(vals):
                acc[i] += v
    didx = {d: i for i, d in enumerate(dates)}
    end = n - 1
    unit_rows = []
    for uid, u in units.items():
        new_c, new_d = M.daily_new(conf[uid]), M.daily_new(deaths[uid])
        ndc, worst_c = M.negative_days(new_c, dates)
        ndd, worst_d = M.negative_days(new_d, dates)
        p2020 = u.pop.get(2020) or None
        pk = P.find_peaks(wk[uid]["id"]) if u.type == "country" else []
        sv = s_agg.get(uid)
        rev_share = (sum(1 for j, d in enumerate(s_dates) if sv[j] != deaths[uid][didx[d]]) / len(s_dates)) if sv else None
        unit_rows.append({
            "id": uid, "type": u.type, "en": u.name_en, "ru": u.name_ru, "iso2": u.iso2,
            "members": u.members, "rows": len(u.rows), "region": u.region, "subregion": u.subregion,
            "pop": {str(y): round(u.pop[y]) for y in YEARS} if u.type == "country" else None,
            "pop_missing_members": u.pop_missing_members,
            "rankable": bool(u.type == "country" and p2020 and p2020 >= RANK_MIN_POP),
            "cum_cases": conf[uid][end], "cum_deaths": deaths[uid][end],
            "cases_per_100k": conf[uid][end] / p2020 * 1e5 if p2020 else None,
            "deaths_per_1m": deaths[uid][end] / p2020 * 1e6 if p2020 else None,
            "cfr_naive": deaths[uid][end] / conf[uid][end] if conf[uid][end] >= M.CFR_MIN_CUM_CASES else None,
            "peaks": [weeks[i].isoformat() for i in pk],
            "flags": {
                "stale_since_cases": M.stale_since(conf[uid], dates),
                "stale_since_deaths": M.stale_since(deaths[uid], dates),
                "negative_days_cases": ndc, "negative_days_deaths": ndd,
                "largest_correction_cases": worst_c, "largest_correction_deaths": worst_d,
                "negative_weeks_cases": sum(1 for v in wk[uid]["nc"] if v < 0),
                "negative_weeks_deaths": sum(1 for v in wk[uid]["nd"] if v < 0),
                "irregular_reporting_2022": M.irregular_share(conf[uid], dates),
                "revision_share_deaths_2021_08_09": rev_share,
            },
        })
    units_by_id = {r["id"]: r for r in unit_rows}

    # ---------- global & regions
    def sumw(ids, key):
        return [sum(wk[i][key][k] for i in ids) for k in range(W)]

    all_ids = list(units)
    country_ids = [u for u in units if units[u].type == "country"]
    world_pop = {y: sum(units[u].pop[y] for u in country_ids) for y in YEARS}
    glob = {"nc": sumw(all_ids, "nc"), "nd": sumw(all_ids, "nd"), "cc": sumw(all_ids, "cc"), "cd": sumw(all_ids, "cd")}
    glob["ic"] = M.per_capita(glob["nc"], weeks, world_pop, 1e5)
    glob["id"] = M.per_capita(glob["nd"], weeks, world_pop, 1e6)
    regions = {}
    for r in GEO_REGIONS:
        ids = [u for u in country_ids if units[u].region == r]
        rp = {y: sum(units[u].pop[y] for u in ids) for y in YEARS}
        nc, nd = sumw(ids, "nc"), sumw(ids, "nd")
        regions[r] = {"units": len(ids), "pop2020": rp[2020], "nc": nc, "nd": nd,
                      "ic": M.per_capita(nc, weeks, rp, 1e5), "id": M.per_capita(nd, weeks, rp, 1e6)}
    special_ids = [u for u in units if units[u].type == "special"]
    regions["Special"] = {"units": len(special_ids), "pop2020": None, "nc": sumw(special_ids, "nc"),
                          "nd": sumw(special_ids, "nd"), "ic": None, "id": None}
    no_region = [u for u in country_ids if units[u].region is None]

    cfr = {"naive": M.cfr_naive(glob["cd"], glob["cc"]),
           **{f"lag{l}": M.cfr_lagged(glob["nd"], glob["nc"], lag=l) for l in (0, 1, 2, 3)}}
    unit_cfr = {u: M.cfr_lagged(wk[u]["nd"], wk[u]["nc"]) for u in country_ids}

    # ---------- recovered (methodology only)
    rec_cov = Q.recovered_coverage(rec, conf, dates, last_idx, weeks)
    us_rec = [rec["USA"][i] if (dates[i] <= Q.RECOVERED_LAST_DATE and rec["USA"][i] > 0) else None for i in last_idx]

    # ---------- excess mortality (derived)
    exc, exc_unmatched = excess_mod.load(path["owid_excess"], by_name)
    for uid, e in exc.items():
        u = units[uid]
        end_d = dt.date.fromisoformat(e["window_end"])
        i = didx.get(min(end_d, dates[-1]))
        if u.name_en in excess_mod.MAINLAND_UNITS:
            d_end = death_rows[("", u.name_en)][i]
            p = wpp.population(u.id, 2020)
            e["comparison_scope"] = "metropolitan"
        else:
            d_end = deaths[uid][i]
            p = u.pop.get(2020)
            e["comparison_scope"] = "unit"
        e["reported_deaths_per_1m"] = d_end / p * 1e6 if p else None
        units_by_id[uid]["has_excess"] = True

    # ---------- quality
    neg_c = Q.negative_corrections(conf, dates, units)
    neg_d = Q.negative_corrections(deaths, dates, units)
    iso3_to_iso2 = {}
    for lr in lookup.values():
        if lr["iso3"]:
            iso3_to_iso2.setdefault(jhu.ISO_FIX.get(lr["iso3"], lr["iso3"]), lr["iso2"])
    who = Q.load_who(path["who_global"])
    who_rec = Q.who_reconciliation(who, conf, deaths, dates, units, iso3_to_iso2)
    for uid, v in who_rec["per_unit"].items():
        units_by_id[uid]["flags"]["who_deaths_ratio"] = v["ratio"]

    # ---------- peak robustness (validation)
    robust = peak_robustness(units, wk)

    # ---------- map
    geo = worldmap.build(path["ne_admin0_50m"])
    member_to_unit = {}
    for u in units.values():
        for m in u.members:
            if m in member_to_unit:
                raise ValueError(f"ISO3 {m} belongs to two units: {member_to_unit[m]} and {u.id}")
            member_to_unit[m] = u.id
    feature_unit = {}
    for f in geo["features"]:
        iso = f["properties"]["iso3"]
        uid = member_to_unit.get(iso)
        f["properties"]["unit"] = uid if uid and units[uid].type == "country" else None
        feature_unit[f["properties"]["name"]] = f["properties"]["unit"]
    unmapped_features = sorted(f["properties"]["ne"] for f in geo["features"] if f["properties"]["unit"] is None)
    units_without_feature = sorted(u for u in country_ids if u not in set(feature_unit.values()))

    # ---------- export
    if write:
        period = {"start": dates[0].isoformat(), "end": dates[-1].isoformat(),
                  "collection_stopped": "2023-03-10", "excess_window": [excess_mod.WINDOW_START.isoformat(),
                                                                       excess_mod.WINDOW_END.isoformat()]}
        sizes = {}
        sizes["meta.json"] = jsonio.write_json(OUT / "meta.json", {
            "period": period, "weeks": [w.isoformat() for w in weeks], "partial_weeks": [i for i, p in enumerate(partial) if p],
            "regions": list(GEO_REGIONS), "annotations": ANNOTATIONS, "rank_min_pop": RANK_MIN_POP,
            "sources": [provenance.public_record(r) for r in recs.values()],
            "params": {"cfr_min_cum_cases": M.CFR_MIN_CUM_CASES, "cfr_lag_min_denom": M.CFR_LAG_MIN_DENOM,
                       "cfr_window_weeks": M.CFR_WINDOW_WEEKS, "cfr_lag_weeks": M.CFR_LAG_WEEKS,
                       "cum_pop_year": M.CUM_POP_YEAR, "peaks": {"smooth": P.SMOOTH, "min_rel_height": P.MIN_REL_HEIGHT,
                       "min_rel_prominence": P.MIN_REL_PROMINENCE, "min_abs": P.MIN_ABS, "min_distance": P.MIN_DISTANCE}},
            "world_pop": {str(y): round(v) for y, v in world_pop.items()},
            "kpi": {"cum_cases": glob["cc"][-1], "cum_deaths": glob["cd"][-1],
                    "deaths_per_1m": glob["cd"][-1] / world_pop[2020] * 1e6,
                    "countries": len(country_ids), "special_units": len(special_ids)},
            "map": {"unmapped_features": unmapped_features, "units_without_feature": units_without_feature},
            "excess_unmatched_locations": exc_unmatched, "units_without_region": no_region,
            "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
        })
        sizes["units.json"] = jsonio.write_json(OUT / "units.json", unit_rows, decimals=5)
        sizes["weekly.json"] = jsonio.write_json(OUT / "weekly.json", {
            "units": {u: {k: wk[u][k] for k in ("nc", "nd", "cc", "cd", "ic", "id")} for u in units},
            "cfr_lag": unit_cfr}, decimals=3)
        sizes["global.json"] = jsonio.write_json(OUT / "global.json", {
            "world": glob, "regions": regions, "cfr": cfr, "recovered_coverage": rec_cov, "us_recovered": us_rec},
            decimals=5)
        sizes["excess.json"] = jsonio.write_json(OUT / "excess.json", exc, decimals=2)
        sizes["quality.json"] = jsonio.write_json(OUT / "quality.json", {
            "negative_cases": neg_c, "negative_deaths": neg_d,
            "revisions": {t: {k: {kk: vv for kk, vv in v.items()} for k, v in r.items()} for t, r in rev.items()},
            "who": {k: v for k, v in who_rec.items() if k != "per_unit"},
            "peaks_robustness": robust}, decimals=5)
        sizes["world-ne50m.json (assets)"] = jsonio.write_json(GEO_OUT, geo, decimals=2)
        manifest = {"built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                    "files": {name: {"bytes": b} for name, b in sizes.items()}}
        for f in sorted(OUT.glob("*.json")):
            if f.name != "manifest.json":
                manifest["files"].setdefault(f.name, {})["sha256"] = hashlib.sha256(f.read_bytes()).hexdigest()
        jsonio.write_json(OUT / "manifest.json", manifest)
        for k, v in sizes.items():
            log(f"[export] {k}: {v/1024:.0f} KB")
    return {"units": units, "dates": dates, "weeks": weeks, "wk": wk, "conf": conf, "deaths": deaths,
            "rec": rec, "glob": glob, "regions": regions, "unit_rows": unit_rows, "who": who_rec,
            "excess": exc, "geo": geo, "member_to_unit": member_to_unit, "rev": rev, "robust": robust,
            "world_pop": world_pop, "conf_rows": conf_rows, "death_rows": death_rows, "partial": partial,
            "neg_c": neg_c, "neg_d": neg_d, "cfr": cfr, "unit_cfr": unit_cfr, "rec_cov": rec_cov, "us_rec": us_rec,
            "exc_unmatched": exc_unmatched, "unmapped_features": unmapped_features,
            "units_without_feature": units_without_feature, "lookup": lookup, "last_idx": last_idx}


def peak_robustness(units, wk):
    """Stability of automatic peaks under (a) an injected negative correction and (b) bi-weekly lumping."""
    total = same_a = same_b = 0
    details = []
    for uid, u in units.items():
        if u.type != "country" or not u.pop.get(2020) or u.pop[2020] < RANK_MIN_POP:
            continue
        s = wk[uid]["id"]
        base = P.find_peaks(s)
        if not base:
            continue
        total += 1
        top = max(range(len(s)), key=lambda i: s[i] or 0)
        a = list(s)
        k = min(len(a) - 1, top + 10)
        a[k] = (a[k] or 0) - 0.5 * (s[top] or 0)          # large negative correction 10 weeks after the max
        b = [0.0 if (i % 2 == 0) else (s[i] or 0) + (s[i - 1] or 0) for i in range(len(s))]  # bi-weekly reporting

        def match(p, q, tol=2):
            return len(p) == len(q) and all(abs(x - y) <= tol for x, y in zip(p, q))
        pa, pb = P.find_peaks(a), P.find_peaks(b)
        same_a += match(base, pa)
        same_b += match(base, pb, tol=3)
        if not match(base, pb, tol=3):
            details.append({"unit": uid, "base": len(base), "biweekly": len(pb)})
    return {"units_tested": total, "stable_negative_correction": same_a, "stable_biweekly": same_b,
            "share_stable_negative_correction": same_a / total if total else None,
            "share_stable_biweekly": same_b / total if total else None, "unstable_biweekly_examples": details[:15]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--update-lock", action="store_true")
    a = ap.parse_args(argv)
    build(Path(a.cache), update_lock=a.update_lock)
    return 0


if __name__ == "__main__":
    sys.exit(main())
