"""Stage 9 diagnostic (read-only): profile of Panoramas/data.csv — a manually recorded time series of the author's
cumulative Google Maps contributor statistics (panoramas, views, photos, reviews) — and of comments.csv.

Writes aggregate facts only to profile_local.json (comments.csv content is NOT copied: only counts and date spans).
Usage: python -I _diagnostics/panoramas/profile_local.py
"""
import collections
import csv
import datetime as dt
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "Panoramas"
OUT = Path(__file__).with_suffix(".json")
COLS = ["Panoramas", "Panoramas_views", "Photos", "Photos_views", "Reviews_views", "Reviews_views_yandex"]


BAD = collections.Counter()


def num(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        BAD[s] += 1          # e.g. spreadsheet error values such as «#VALUE!»
        return None


def main():
    raw = (SRC / "data.csv").read_bytes()
    rows = list(csv.DictReader(raw.decode("ascii").splitlines()))
    recs = []
    for r in rows:
        d = dt.datetime.strptime(r["StatDate"], "%d.%m.%Y").date()
        recs.append({"date": d, **{c: num(r.get(c)) for c in COLS}})
    dates = [r["date"] for r in recs]
    by_date = collections.Counter(dates)
    asc = sorted(recs, key=lambda r: r["date"])
    gaps = [(b["date"] - a["date"]).days for a, b in zip(asc, asc[1:])]
    out = {
        "file": {"bytes": len(raw), "rows": len(recs), "header": list(rows[0].keys()), "order": "descending" if dates == sorted(dates, reverse=True) else "mixed",
                 "first": min(dates).isoformat(), "last": max(dates).isoformat(), "duplicate_dates": sum(n - 1 for n in by_date.values() if n > 1)},
        "rows_per_year": dict(sorted(collections.Counter(d.year for d in dates).items())),
        "gap_days": {"median": statistics.median(gaps), "max": max(gaps), "share_1day": round(sum(g == 1 for g in gaps) / len(gaps), 3),
                     "gaps_over_30": sum(g > 30 for g in gaps), "gaps_over_90": sum(g > 90 for g in gaps)},
        "columns": {},
    }
    for c in COLS:
        vals = [(r["date"], r[c]) for r in asc if r[c] is not None]
        if not vals:
            out["columns"][c] = {"filled": 0}
            continue
        decreases = [(a[0].isoformat(), a[1], b[0].isoformat(), b[1]) for a, b in zip(vals, vals[1:]) if b[1] < a[1]]
        rounded = sum(1 for _, v in vals if v and v % 100000 == 0)
        out["columns"][c] = {
            "filled": len(vals), "first_date": vals[0][0].isoformat(), "last_date": vals[-1][0].isoformat(),
            "first": vals[0][1], "last": vals[-1][1], "decreases": len(decreases), "decrease_examples": decreases[:6],
            "rounded_to_100k_share": round(rounded / len(vals), 3),
            "distinct_values": len({v for _, v in vals}),
        }
    # step changes of the panorama count (uploads appear as jumps)
    pc = [(r["date"], r["Panoramas"]) for r in asc if r["Panoramas"] is not None]
    jumps = [(b[0].isoformat(), b[1] - a[1]) for a, b in zip(pc, pc[1:]) if b[1] != a[1]]
    out["non_numeric_cells"] = dict(BAD)
    out["panorama_count_steps"] = {"n": len(jumps), "largest": sorted(jumps, key=lambda x: -abs(x[1]))[:12]}
    # comments.csv: only structure, counts and spans — no destinations copied
    cm = list(csv.DictReader((SRC / "comments.csv").read_text(encoding="utf-8").splitlines()))
    spans = []
    for r in cm:
        a = dt.datetime.strptime(r["DateStart"], "%d.%m.%y").date()
        b = dt.datetime.strptime(r["DateEnd"], "%d.%m.%y").date()
        spans.append((a, b))
    jump_dates = [dt.date.fromisoformat(j[0]) for j in jumps]
    out["comments"] = {
        "rows": len(cm), "header": list(cm[0].keys()), "first_start_month": min(a for a, _ in spans).isoformat()[:7],
        "last_end_month": max(b for _, b in spans).isoformat()[:7], "days_total": sum((b - a).days + 1 for a, b in spans),
        "panorama_jumps_within_60d_after_trip_end": sum(1 for a, b in spans if any(b <= j <= b + dt.timedelta(days=60) for j in jump_dates)),
        "fields_present": {"exact_dates": True, "coordinates": False, "names_of_people": False, "free_text_destination": True},
    }
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
