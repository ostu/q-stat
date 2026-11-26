"""Derived excess-mortality indicators from the OWID excess mortality file (CORONAVIRUS_METRIC_SPEC §5).

Licensing (see sources.py): raw all-cause death counts are not redistributed; only derived indicators
are exported — P-scores against the WMD projected baseline and cumulative excess deaths per million
(as computed by OWID). Excess mortality is all-cause mortality above the projected baseline; it is
NOT an estimate of under-counted COVID-19 deaths.
"""
from __future__ import annotations

import csv
import datetime as dt
from pathlib import Path

WINDOW_START = dt.date(2020, 1, 1)
WINDOW_END = dt.date(2022, 12, 31)
NAME_MAP = {"Cape Verde": "Cabo Verde", "Palestine": "West Bank and Gaza", "South Korea": "Korea, South",
            "Taiwan": "Taiwan*", "United States": "US"}
# OWID lists these dependencies separately → compare with the JHU metropolitan row only
MAINLAND_UNITS = {"France", "United Kingdom", "Netherlands", "Denmark", "New Zealand"}


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def load(path: Path, unit_by_name: dict[str, str]):
    """Return ({unit_id: record}, unmatched_locations)."""
    rows: dict[str, list] = {}
    with open(path, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            rows.setdefault(r["location"], []).append(r)
    out, unmatched = {}, []
    for loc, rs in sorted(rows.items()):
        uid = unit_by_name.get(NAME_MAP.get(loc, loc))
        if uid is None:
            unmatched.append(loc)
            continue
        rs.sort(key=lambda r: r["date"])
        tu = {r["time_unit"] for r in rs}
        series = []
        last = None
        for r in rs:
            d = dt.date.fromisoformat(r["date"])
            if d < WINDOW_START or d > WINDOW_END:
                continue
            p = _f(r["p_proj_all_ages"])
            series.append([r["date"], p])
            cum = _f(r["cum_excess_per_million_proj_all_ages"])
            if cum is not None:
                last = (r["date"], cum)
        if not series or last is None:
            unmatched.append(loc)
            continue
        out[uid] = {"location": loc, "time_unit": "/".join(sorted(tu)), "p_score": series,
                    "cum_excess_per_1m": last[1], "window_end": last[0]}
    return out, unmatched
