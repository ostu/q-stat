"""Separate observation source: Google Maps «Impact» indicators reported by the owner (Stage 10b).

These are NOT rows of the historical counter series (Panoramas/data.csv): «All-time media views» is a different
Google indicator whose scope (photos? videos? 360° photos?) is not documented together with the historical
«Photos_views» / «Panoramas_views» counters. They are kept in their own file with date and origin and are never
merged into, appended to, or interpolated with the historical series.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

IMPACT_CSV = Path(__file__).with_name("profile_impact.csv")
ORIGINS = {"owner_screenshot_google_maps_impact"}


@dataclass(frozen=True)
class ImpactObs:
    date: str
    metric: str
    value: int
    approx: bool
    unit: str
    origin: str
    note: str


def load(path: Path = IMPACT_CSV) -> list[ImpactObs]:
    out, seen = [], set()
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            key = (r["date"], r["metric"])
            if key in seen:
                raise ValueError(f"duplicate impact observation {key}")
            if r["origin"] not in ORIGINS:
                raise ValueError(f"unknown origin {r['origin']!r}")
            seen.add(key)
            out.append(ImpactObs(r["date"], r["metric"], int(r["value"]), r["approx"] == "true", r["unit"], r["origin"], r["note"]))
    return out


def compare_with_history(impact: list[ImpactObs], last_photos_views: tuple[str, int], last_panorama_views: tuple[str, int]) -> dict:
    """Plausibility of «All-time media views» against the last historical counters — no merging, no interpolation.
    Returns arithmetic facts only; the interpretation stays with the reader (scope of the indicator is undocumented)."""
    import datetime as dt
    mv = next(o for o in impact if o.metric == "all_time_media_views")
    d = lambda s: dt.date.fromisoformat(s)  # noqa: E731
    pv_date, pv = last_photos_views
    pan_date, pan = last_panorama_views
    days = (d(mv.date) - d(pv_date)).days
    week = next((o for o in impact if o.metric == "media_views_last_7_days"), None)
    return {"media_views": mv.value, "media_views_date": mv.date,
            "photos_views_last": pv, "photos_views_date": pv_date, "days_between": days,
            "diff_vs_photos_views": mv.value - pv, "avg_per_day_if_same_scope": round((mv.value - pv) / days, 1) if days > 0 else None,
            "last_7_days_per_day": round(week.value / 7, 1) if week else None,
            "panorama_views_last": pan, "panorama_views_date": pan_date,
            "media_views_below_photos_plus_panoramas": mv.value < pv + pan}
