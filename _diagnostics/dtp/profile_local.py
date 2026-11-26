"""Q-Stat Revival / DTP — diagnostic profile of the local data.gov.ru ДТП files (read-only, stdlib only).

Usage: python -I -X utf8 _diagnostics/dtp/profile_local.py <dtp dir> > _diagnostics/dtp/profile_local.json
Outputs aggregated statistics only (no addresses or other record-level values beyond category labels).
"""
import collections
import csv
import datetime as dt
import glob
import json
import os
import sys

ROOT = sys.argv[1]
files = sorted(glob.glob(os.path.join(ROOT, "data-*.csv")))
out = {"files": {}, "overall": {}}
key_counter = collections.Counter()
full_counter = collections.Counter()
by_year = collections.Counter()
by_month = collections.Counter()
by_region = collections.Counter()
region_names = collections.defaultdict(set)
by_year_region = collections.Counter()
types = collections.Counter()
road_types = collections.Counter()
reasons_raw = collections.Counter()
reasons_split = collections.Counter()
reason_parts = collections.Counter()
hours = collections.Counter()
wd = collections.Counter()
sev = collections.Counter()
num_stats = {k: collections.Counter() for k in ("fatalities_amount", "victims_amount", "vehicles_amount", "participants_amount")}
coord = collections.Counter()
empty = collections.Counter()
addr_level = collections.Counter()
oktmo_len = collections.Counter()
road_code_empty_by_type = collections.Counter()
dates_min, dates_max = None, None
n_total = 0
fields = None
time_bad = 0
date_bad = 0
for f in files:
    with open(f, encoding="utf-8", newline="") as fh:
        r = csv.DictReader(fh)
        fields = r.fieldnames
        n = 0
        fmin, fmax = None, None
        fyears = collections.Counter()
        for row in r:
            n += 1
            for k, v in row.items():
                if v is None or v.strip() == "":
                    empty[k] += 1
            try:
                d = dt.datetime.strptime(row["crash_date"], "%Y%m%d").date()
            except ValueError:
                date_bad += 1
                continue
            fmin = d if fmin is None or d < fmin else fmin
            fmax = d if fmax is None or d > fmax else fmax
            fyears[d.year] += 1
            by_year[d.year] += 1
            by_month[d.month] += 1
            wd[d.isoweekday()] += 1
            by_region[row["reg_code"]] += 1
            region_names[row["reg_code"]].add(row["reg_name"])
            by_year_region[(d.year, row["reg_code"])] += 1
            types[row["crash_type_name"]] += 1
            road_types[row["road_type"]] += 1
            if not row["road_code"].strip():
                road_code_empty_by_type[row["road_type"]] += 1
            rr = row["crash_reason"]
            reasons_raw[rr] += 1
            parts = [p for p in rr.split(", ") if p] if rr else []
            reason_parts[len(parts)] += 1
            try:
                hh = int(row["crash_time"].split(":")[0])
                hours[hh] += 1
            except (ValueError, IndexError):
                time_bad += 1
            fa = int(row["fatalities_amount"] or 0)
            vi = int(row["victims_amount"] or 0)
            sev["fatal" if fa > 0 else ("injury" if vi > 0 else "no_casualties")] += 1
            for k in num_stats:
                try:
                    num_stats[k][min(int(row[k] or 0), 10)] += 1
                except ValueError:
                    num_stats[k]["bad"] += 1
            la, lo = row["latitude"], row["longitude"]
            try:
                la, lo = float(la), float(lo)
                if la == 0 or lo == 0:
                    coord["zero"] += 1
                elif 41 <= la <= 82 and (19 <= lo <= 180 or -180 <= lo <= -168):
                    coord["in_russia_bbox"] += 1
                elif 41 <= lo <= 82 and 19 <= la <= 180:
                    coord["swapped_lat_lon"] += 1
                else:
                    coord["outside_bbox"] += 1
            except ValueError:
                coord["missing_or_bad"] += 1
            addr_level[len([p for p in row["address"].split(",") if p.strip()])] += 1
            oktmo_len[len(row["oktmo"].strip())] += 1
            full_counter[tuple(row.values())] += 1
            key_counter[(row["reg_code"], row["crash_date"], row["crash_time"], row["latitude"], row["longitude"],
                         row["crash_type_name"], row["participants_amount"])] += 1
        n_total += n
        dates_min = fmin if dates_min is None or fmin < dates_min else dates_min
        dates_max = fmax if dates_max is None or fmax > dates_max else dates_max
        out["files"][os.path.basename(f)] = {"rows": n, "bytes": os.path.getsize(f), "date_min": str(fmin),
                                             "date_max": str(fmax), "years": dict(sorted(fyears.items()))}
out["overall"] = {
    "fields": fields, "rows": n_total, "date_min": str(dates_min), "date_max": str(dates_max),
    "bad_dates": date_bad, "bad_times": time_bad,
    "by_year": dict(sorted(by_year.items())), "by_month": dict(sorted(by_month.items())),
    "by_isoweekday": dict(sorted(wd.items())), "by_hour": dict(sorted(hours.items())),
    "regions": len(by_region),
    "region_codes_with_multiple_names": {k: sorted(v) for k, v in region_names.items() if len(v) > 1},
    "region_rows_min_max": [min(by_region.values()), max(by_region.values())],
    "regions_list": {k: sorted(region_names[k])[0] for k in sorted(by_region, key=lambda x: int(x) if x.isdigit() else 0)},
    "region_year_cells_missing": sorted(
        [(y, rc) for y in by_year for rc in by_region if (y, rc) not in by_year_region])[:50],
    "crash_types": types.most_common(), "road_types": road_types.most_common(),
    "road_code_empty_by_road_type": road_code_empty_by_type.most_common(),
    "distinct_reason_strings": len(reasons_raw), "reasons_per_record": dict(sorted(reason_parts.items())),
    "top_reasons": reasons_raw.most_common(15),
    "severity": dict(sev), "numeric_distributions_capped10": {k: dict(sorted(v.items(), key=lambda x: str(x[0]))) for k, v in num_stats.items()},
    "coordinates": dict(coord), "empty_values_by_field": dict(empty),
    "address_components": dict(sorted(addr_level.items())), "oktmo_length": dict(sorted(oktmo_len.items())),
    "exact_duplicate_rows": sum(c - 1 for c in full_counter.values() if c > 1),
    "probable_duplicates_same_key": sum(c - 1 for c in key_counter.values() if c > 1),
}
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
