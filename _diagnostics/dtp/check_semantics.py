"""Q-Stat Revival / DTP — diagnostic: field semantics, duplicates and monthly completeness (stdlib, aggregates only).
Usage: python -I -X utf8 _diagnostics/dtp/check_semantics.py <dtp dir>
"""
import collections, csv, glob, json, os, sys
ROOT = sys.argv[1]
seen = set()
agg = collections.defaultdict(lambda: collections.Counter())
dup_by_file_year = collections.Counter()
regions = {}
for f in sorted(glob.glob(os.path.join(ROOT, "data-*.csv"))):
    name = os.path.basename(f)[5:18]
    with open(f, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            key = tuple(row.values())
            ym = row["crash_date"][:6]
            y = ym[:4]
            regions[row["reg_code"]] = row["reg_name"]
            a = agg[ym]
            a["rows"] += 1
            if key in seen:
                a["dup_rows"] += 1
                dup_by_file_year[(name, y)] += 1
                continue
            seen.add(key)
            a["unique_rows"] += 1
            a["sum_fatalities_amount"] += int(row["fatalities_amount"] or 0)
            a["sum_victims_amount"] += int(row["victims_amount"] or 0)
            a["with_fatalities_gt0"] += int(row["fatalities_amount"] or 0) > 0
            a["with_victims_gt0"] += int(row["victims_amount"] or 0) > 0
years = collections.defaultdict(collections.Counter)
for ym, a in agg.items():
    years[ym[:4]].update(a)
print(json.dumps({"by_year_unique": {y: dict(c) for y, c in sorted(years.items())},
                  "by_month": {ym: dict(a) for ym, a in sorted(agg.items())},
                  "duplicates_by_file_year": {f"{k[0]}|{k[1]}": v for k, v in sorted(dup_by_file_year.items())},
                  "region_codes": dict(sorted(regions.items(), key=lambda x: int(x[0])))}, ensure_ascii=False, indent=1))
