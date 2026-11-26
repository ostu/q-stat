"""Data-quality analyses and source reconciliation (CORONAVIRUS_DATA_QUALITY.md, METRIC_SPEC §7–§8)."""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

from . import jhu
from .metrics import daily_new

RECOVERED_LAST_DATE = dt.date(2021, 8, 4)
ACTIVE_WINDOW_DAYS = 30
WHO_CHECK_DATES = [dt.date(2020, 12, 27), dt.date(2021, 8, 1), dt.date(2022, 12, 25), dt.date(2023, 3, 5)]
WHO_GLOBAL_DEATHS_TOLERANCE = 0.02


def negative_corrections(cum_by_unit, dates, units, top=20):
    items = []
    for uid, cum in cum_by_unit.items():
        new = daily_new(cum)
        for i, v in enumerate(new):
            if v < 0:
                items.append({"unit": uid, "date": dates[i].isoformat(), "value": v,
                              "share_of_cum": round(-v / cum[i - 1], 5) if i and cum[i - 1] else None})
    items.sort(key=lambda x: x["value"])
    counts = {}
    for it in items:
        counts[it["unit"]] = counts.get(it["unit"], 0) + 1
    return {"total_negative_days": len(items), "units_affected": len(counts), "largest": items[:top],
            "most_frequent": sorted(counts.items(), key=lambda x: -x[1])[:top]}


def revisions(final_cum, final_dates, snap_path: Path, units):
    dates, rows = jhu.load_series(snap_path)
    # snapshot rows may contain units that were later removed / renamed: aggregate by country name
    by_name = {u.name_en: u.id for u in units.values()}
    agg = {}
    dropped = set()
    for (p, c), vals in rows.items():
        uid = by_name.get(c)
        if uid is None:
            dropped.add(c)
            continue
        acc = agg.setdefault(uid, [0] * len(dates))
        for i, v in enumerate(vals):
            acc[i] += v
    fidx = {d: i for i, d in enumerate(final_dates)}
    cells = changed = 0
    diffs = []
    for uid, vals in agg.items():
        f = final_cum[uid]
        for j, d in enumerate(dates):
            cells += 1
            changed += vals[j] != f[fidx[d]]
        diffs.append((f[fidx[dates[-1]]] - vals[-1], uid))
    last = fidx[dates[-1]]
    then = sum(v[-1] for v in agg.values())
    final = sum(v[last] for v in final_cum.values())
    diffs.sort()
    return {"last_date": dates[-1].isoformat(), "cells": cells, "changed": changed,
            "share_changed": changed / cells, "global_then": then, "global_final": final,
            "rel_diff": (final - then) / then, "largest_up": diffs[-5:][::-1], "largest_down": diffs[:5],
            "units_dropped_later": sorted(dropped)}


def recovered_coverage(rec_cum, conf_cum, dates, week_last_idx, weeks):
    """Weekly share of global confirmed cases in units that were actively updating recovered."""
    out = []
    for ws, i in zip(weeks, week_last_idx):
        d = dates[i]
        if d > RECOVERED_LAST_DATE:
            out.append(None)
            continue
        j = max(0, i - ACTIVE_WINDOW_DAYS)
        tot = sum(v[i] for v in conf_cum.values())
        act = sum(conf_cum[u][i] for u, r in rec_cum.items() if r[i] > 0 and r[i] != r[j])
        out.append(act / tot if tot else None)
    return out


def load_who(path: Path):
    data = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f):
            d = dt.date.fromisoformat(r["Date_reported"])
            data.setdefault(r["Country_code"], {})[d] = (int(r["Cumulative_cases"] or 0),
                                                         int(r["Cumulative_deaths"] or 0))
    return data


def who_reconciliation(who, conf_cum, death_cum, dates, units, iso3_to_iso2):
    didx = {d: i for i, d in enumerate(dates)}
    checks = []
    for d in WHO_CHECK_DATES:
        i = didx[d]
        w_c = sum(v.get(d, (0, 0))[0] for v in who.values())
        w_d = sum(v.get(d, (0, 0))[1] for v in who.values())
        j_c = sum(v[i] for v in conf_cum.values())
        j_d = sum(v[i] for v in death_cum.values())
        checks.append({"date": d.isoformat(), "who_cases": w_c, "jhu_cases": j_c, "cases_ratio": w_c / j_c,
                       "who_deaths": w_d, "jhu_deaths": j_d, "deaths_ratio": w_d / j_d,
                       "deaths_within_tolerance": abs(w_d / j_d - 1) <= WHO_GLOBAL_DEATHS_TOLERANCE})
    d = WHO_CHECK_DATES[-1]
    i = didx[d]
    per_unit = {}
    for u in units.values():
        if u.type != "country":
            continue
        codes = {iso3_to_iso2.get(m) for m in u.members} - {None, ""}
        w = sum(who.get(c, {}).get(d, (0, 0))[1] for c in codes)
        j = death_cum[u.id][i]
        per_unit[u.id] = {"who_deaths": w, "jhu_deaths": j, "ratio": (w / j) if j else None}
    big = {k: v for k, v in per_unit.items() if v["jhu_deaths"] >= 1000}
    outliers = sorted(((k, v["ratio"]) for k, v in big.items() if v["ratio"] is None or abs(v["ratio"] - 1) > 0.05),
                      key=lambda x: (x[1] is None, x[1]))
    return {"checks": checks, "date_per_unit": d.isoformat(), "n_units_ge_1000_deaths": len(big),
            "outliers_gt_5pct": outliers, "per_unit": per_unit}
