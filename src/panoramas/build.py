"""Build the browser data of «Google Street View: история моего вклада» (Stage 10a, historical profile).

    python -m src.panoramas.build

Outputs web/reports/panoramas/data/{meta,history,manifest}.json. Only observations and values derived from pairs of
observations are exported: no interpolated or daily rows, no values after the last observation, no trips (P-L1).
Stage 10b adds data/catalog.json (src.panoramas.catalog_build; run it first); the report shows catalogue sections only when
that file exists, so the historical sections need no change.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from src.panoramas import history as H

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "panoramas" / "data"
PUBLISHED = "2020-08-09"
PROFILE_START = "2013-03-31"


def build(log=print) -> dict:
    S = H.load(expected_sha=H.HIST_SHA256)
    obs = {m: [[o.date.isoformat(), o.value, o.rounded_to, o.source] for o in s.obs] for m, s in S.items()}
    ivs = {m: H.intervals(S[m]) for m in ("Panoramas", "Panoramas_views", "Photos", "Photos_views")}
    series = H.detect_series(S["Panoramas"])
    for x in series:
        x["views"] = H.views_around(S["Panoramas_views"], x)
    corrections = [{"metric": m, **iv} for m in ivs for iv in ivs[m] if iv["negative"]]
    all_dates = sorted({o.date for s in S.values() for o in s.obs})
    gaps = [{"from": a.isoformat(), "to": b.isoformat(), "days": (b - a).days} for a, b in zip(all_dates, all_dates[1:]) if (b - a).days > H.LONG_GAP_DAYS]
    meta = {
        "title": {"ru": "Google Street View: история моего вклада", "en": "Google Street View: My Contribution in Numbers"},
        "profile_start": PROFILE_START, "published": PUBLISHED,
        "first_obs": all_dates[0].isoformat(), "last_obs": all_dates[-1].isoformat(),
        "n_snapshots": len(all_dates),
        "n_obs": {m: len(s.obs) for m, s in S.items()},
        "last": {m: H.last_value(s) for m, s in S.items()},
        "precision": {m: H.precision_regime(s) for m, s in S.items()},
        "bad_cells": {m: s.bad_cells for m, s in S.items() if s.bad_cells},
        "density": H.density(S["Panoramas_views"]),
        "snapshot_density": [{"year": y, "n": sum(1 for d in all_dates if d.year == y)} for y in range(all_dates[0].year, all_dates[-1].year + 1)],
        "long_gaps": gaps,
        "new_snapshots": sum(1 for s in S.values() for o in s.obs if o.source == "owner_new"),
        "series_rule": {"min_abs": 100, "min_rel": 0.05, "merge_days": 14, "window_days": 60, "tolerance_days": 15},
        "catalog": (OUT / "catalog.json").exists(),
        "historical_csv_sha256": H.HIST_SHA256,
        "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    hist = {"obs": obs, "intervals": ivs, "series": series, "corrections": corrections,
            "yearly": {m: H.yearly(S[m]) for m in ("Panoramas_views", "Photos_views")}}
    OUT.mkdir(parents=True, exist_ok=True)
    man = {}
    for name, obj in (("meta.json", meta), ("history.json", hist)):
        p = OUT / name
        p.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        man[name] = {"bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
    cat = OUT / "catalog.json"                       # Stage 10b aggregates (built by src.panoramas.catalog_build)
    if cat.exists():
        man["catalog.json"] = {"bytes": cat.stat().st_size, "sha256": hashlib.sha256(cat.read_bytes()).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps({"built": meta["built"], "files": man}, indent=1), encoding="utf-8")
    log(f"[panoramas] snapshots {len(all_dates)}, series {len(series)}, corrections {len(corrections)}, long gaps {len(gaps)}")
    return {"meta": meta, "history": hist}


if __name__ == "__main__":
    build()
