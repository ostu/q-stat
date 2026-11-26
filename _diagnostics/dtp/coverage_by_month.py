"""Q-Stat Revival / DTP — diagnostic: regional coverage per month (unique rows, stdlib, aggregates only).
Usage: python -I -X utf8 _diagnostics/dtp/coverage_by_month.py <dtp dir>
"""
import collections, csv, glob, json, os, sys
seen = set()
cnt = collections.Counter()
cnt_city = collections.Counter()
for f in sorted(glob.glob(os.path.join(sys.argv[1], "data-*.csv"))):
    with open(f, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            k = tuple(row.values())
            if k in seen:
                continue
            seen.add(k)
            ym = row["crash_date"][:6]
            cnt[(ym, row["reg_code"])] += 1
            addr = row["address"].lower()
            cnt_city[(ym, "road_type_empty" if not row["road_type"] else ("undefined" if "не определен" in row["road_type"] else "named"))] += 1
months = sorted({k[0] for k in cnt})
regions = sorted({k[1] for k in cnt}, key=int)
res = {}
for ym in months:
    vals = [cnt.get((ym, r), 0) for r in regions]
    res[ym] = {"regions_with_rows": sum(v > 0 for v in vals), "moscow_77_or_45": cnt.get((ym, "45"), 0),
               "spb_40": cnt.get((ym, "40"), 0), "primorye_05": cnt.get((ym, "05"), 0) or cnt.get((ym, "5"), 0),
               "road_type_mix": {t: cnt_city.get((ym, t), 0) for t in ("named", "undefined", "road_type_empty")}}
print(json.dumps(res, ensure_ascii=False, indent=1))
