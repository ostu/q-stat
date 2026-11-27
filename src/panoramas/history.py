"""Historical profile counters: observations only — no interpolation, no daily series, no extension past the last
observation (fixes P1, P2, P9 of PANORAMAS_AUDIT).

Inputs
- Panoramas/data.csv (historical, read-only, SHA-256 pinned): manual snapshots of cumulative counters of the author's
  Google Maps contributor profile.
- src/panoramas/snapshots_new.csv (optional, versioned): NEW snapshots provided by the owner (P-L6). Empty by default;
  nothing is ever generated for dates without a real observation.
Personal trips (Panoramas/comments.csv) are never read (owner decision P-L1).

Definitions
- observation      = (date, value) of one counter as written down; blank and non-numeric cells («#VALUE!») are not observations.
- interval         = two consecutive observations of the same counter; delta = v2 − v1, days = t2 − t1,
                     average per day = delta / days («средний прирост за интервал» — not a factual daily value).
- precision        = for each value: exact, or «rounded» when the source shows rounded numbers (views from a fixed date
                     are multiples of 100 000, counts multiples of 100): the rounding unit is stored with the value.
- correction       = an interval with delta < 0 (kept as is; cause unknown: removals, platform recounts, typos …).
- upload series    = see detect_series().
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HIST_CSV = ROOT / "Panoramas" / "data.csv"
HIST_SHA256 = "d6b74aa6c53787e03553f33c6700d1cf6887d12780286c3cd553f365d857eabb"   # verified 2026-11-27 (= C:\Synx\PowerBI\Panoramas\data.csv)
NEW_CSV = ROOT / "src" / "panoramas" / "snapshots_new.csv"
METRICS = ["Panoramas", "Panoramas_views", "Photos", "Photos_views", "Reviews_views", "Reviews_views_yandex"]
COUNT_METRICS = {"Panoramas", "Photos"}
VIEW_METRICS = {"Panoramas_views", "Photos_views", "Reviews_views", "Reviews_views_yandex"}
LONG_GAP_DAYS = 30


@dataclass
class Obs:
    date: dt.date
    value: int
    source: str                 # "hist" | "owner_new"
    rounded_to: int = 1         # 1 = exact; 100 / 100000 = shown rounded by the platform


@dataclass
class Series:
    metric: str
    obs: list[Obs] = field(default_factory=list)
    bad_cells: list[str] = field(default_factory=list)   # dates with non-numeric values (e.g. «#VALUE!»)


def file_sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _rows(path: Path):
    with path.open(encoding="ascii" if path == HIST_CSV else "utf-8", newline="") as f:
        return list(csv.DictReader(f))


def load(hist: Path = HIST_CSV, new: Path = NEW_CSV, expected_sha: str | None = None) -> dict[str, Series]:
    if expected_sha and file_sha256(hist) != expected_sha:
        raise RuntimeError("historical data.csv changed: SHA-256 mismatch")
    out = {m: Series(m) for m in METRICS}
    seen = {}
    for src, path in (("hist", hist), ("owner_new", new)):
        if not path.exists():
            continue
        for r in _rows(path):
            d = dt.datetime.strptime(r["StatDate"].strip(), "%d.%m.%Y").date()   # explicit dd.mm.yyyy (fix P11)
            if d in seen:
                raise ValueError(f"duplicate observation date {d} ({seen[d]} and {src})")
            seen[d] = src
            for m in METRICS:
                s = (r.get(m) or "").strip()
                if not s:
                    continue
                try:
                    v = int(s)
                except ValueError:
                    out[m].bad_cells.append(d.isoformat())          # P10: recorded, never turned into a value
                    continue
                out[m].obs.append(Obs(d, v, src))
    for s in out.values():
        s.obs.sort(key=lambda o: o.date)
        _mark_precision(s)
    return out


def _mark_precision(s: Series):
    """A platform rounding regime = the longest suffix of observations whose values are all multiples of the unit
    (views: 100 000, counts: 100), with at least 3 values. Values inside the regime are marked rounded."""
    unit = 100_000 if s.metric in VIEW_METRICS else 100
    if s.metric in ("Reviews_views", "Reviews_views_yandex"):
        return                                                   # small exact numbers
    k = len(s.obs)
    while k > 0 and s.obs[k - 1].value % unit == 0 and s.obs[k - 1].value > 0:
        k -= 1
    if len(s.obs) - k >= 3:
        for o in s.obs[k:]:
            o.rounded_to = unit


def precision_regime(s: Series):
    r = [o for o in s.obs if o.rounded_to > 1]
    return {"unit": r[0].rounded_to, "since": r[0].date.isoformat(), "n": len(r)} if r else None


def intervals(s: Series) -> list[dict]:
    out = []
    for a, b in zip(s.obs, s.obs[1:]):
        days = (b.date - a.date).days
        delta = b.value - a.value
        unc = (a.rounded_to + b.rounded_to) / 2 if (a.rounded_to > 1 or b.rounded_to > 1) else 0
        out.append({
            "from": a.date.isoformat(), "to": b.date.isoformat(), "days": days, "v0": a.value, "v1": b.value,
            "delta": delta, "per_day": round(delta / days, 1),
            "rounded": unc > 0, "per_day_uncertainty": round(unc / days, 1) if unc else 0,
            "long_gap": days > LONG_GAP_DAYS, "negative": delta < 0,
        })
    return out


def last_value(s: Series):
    if not s.obs:
        return None
    o = s.obs[-1]
    return {"date": o.date.isoformat(), "value": o.value, "rounded_to": o.rounded_to, "source": o.source}


def value_near(s: Series, d: dt.date, tol_days: int):
    """The observation closest to date d within ±tol_days (no interpolation), or None."""
    best = min(s.obs, key=lambda o: abs((o.date - d).days), default=None)
    return best if best and abs((best.date - d).days) <= tol_days else None


def yearly(s: Series, tol_days: int = 31) -> list[dict]:
    """Year-over-year change only where an observation exists within ±tol_days of both 1 January boundaries.
    The change is attributed to the exact observed span, which is stated alongside (≈ calendar year)."""
    if not s.obs:
        return []
    out = []
    for y in range(s.obs[0].date.year, s.obs[-1].date.year + 1):
        a, b = value_near(s, dt.date(y, 1, 1), tol_days), value_near(s, dt.date(y + 1, 1, 1), tol_days)
        last_in_year = [o for o in s.obs if o.date.year == y]
        row = {"year": y, "obs_in_year": len(last_in_year),
               "end_value": last_in_year[-1].value if last_in_year else None,
               "end_date": last_in_year[-1].date.isoformat() if last_in_year else None}
        if a and b and b.date > a.date:
            row.update({"change": b.value - a.value, "span_from": a.date.isoformat(), "span_to": b.date.isoformat(),
                        "span_days": (b.date - a.date).days, "rounded": a.rounded_to > 1 or b.rounded_to > 1})
        else:
            row.update({"change": None, "reason": "no observation within ±%d days of a 1 January boundary" % tol_days})
        out.append(row)
    return out


def detect_series(s: Series, min_abs: int = 100, min_rel: float = 0.05, merge_days: int = 14) -> list[dict]:
    """Upload series from the panorama counter.
    1. An interval is a «growth step» when delta ≥ max(min_abs, min_rel × value at its start).
    2. Growth steps separated by at most merge_days (between the end of one and the start of the next) form one series.
    3. A series is dated by the observed bracket (last observation before it … first observation after it): the actual
       upload moment(s) lie somewhere inside; the bracket length is the dating uncertainty.
    Negative intervals never join a series (they are corrections)."""
    steps = [iv for iv in intervals(s) if iv["delta"] >= max(min_abs, min_rel * iv["v0"])]
    out = []
    for iv in steps:
        if out and (dt.date.fromisoformat(iv["from"]) - dt.date.fromisoformat(out[-1]["to"])).days <= merge_days:
            cur = out[-1]
            cur["to"], cur["v1"], cur["steps"] = iv["to"], iv["v1"], cur["steps"] + 1
            cur["added"] = cur["v1"] - cur["v0"]
        else:
            out.append({"from": iv["from"], "to": iv["to"], "v0": iv["v0"], "v1": iv["v1"], "added": iv["delta"], "steps": 1})
    for i, x in enumerate(out, 1):
        x["id"] = f"S{i:02d}"
        x["bracket_days"] = (dt.date.fromisoformat(x["to"]) - dt.date.fromisoformat(x["from"])).days
        x["rel"] = round(x["added"] / x["v0"], 3) if x["v0"] else None
    return out


def views_around(views: Series, ser: dict, window: int = 60, tol: int = 15) -> dict:
    """Average daily growth of a views counter over ~window days before the series bracket and after it, using
    observations only (closest observation to each window edge within ±tol days). Returns None values when the
    observation density does not allow it. Association only — not a causal effect."""
    t0, t1 = dt.date.fromisoformat(ser["from"]), dt.date.fromisoformat(ser["to"])
    b0, b1 = value_near(views, t0 - dt.timedelta(days=window), tol), value_near(views, t0, tol)
    a0, a1 = value_near(views, t1, tol), value_near(views, t1 + dt.timedelta(days=window), tol)

    def rate(p, q):
        if not p or not q or q.date <= p.date:
            return None
        return {"from": p.date.isoformat(), "to": q.date.isoformat(), "days": (q.date - p.date).days,
                "per_day": round((q.value - p.value) / (q.date - p.date).days, 1), "rounded": p.rounded_to > 1 or q.rounded_to > 1}
    before, after = rate(b0, b1), rate(a0, a1)
    ok = before is not None and after is not None and not before["rounded"] and not after["rounded"]
    return {"before": before, "after": after,
            "ratio": round(after["per_day"] / before["per_day"], 2) if ok and before["per_day"] > 0 else None,
            "comparable": ok}


def density(s: Series) -> list[dict]:
    yrs = {}
    for o in s.obs:
        yrs.setdefault(o.date.year, 0)
        yrs[o.date.year] += 1
    return [{"year": y, "n": n} for y, n in sorted(yrs.items())]

