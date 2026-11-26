"""Q-Stat Revival / DTP — diagnostic: completeness of the local data.gov.ru card files vs official МВД totals.

Inputs: <dtp dir> with the local CSVs; <mvd dir> with МВД open-data set 7727739372-MVD_GIAC_3.1 versions
saved as mvd31_data-20170127.csv (Jan–Dec 2016), mvd31_data-20180127.csv (2017), mvd31_data-20180727.csv (H1 2018).
Usage: python -I -X utf8 _diagnostics/dtp/reconcile_official.py <dtp dir> <mvd dir>
"""
import csv, glob, io, json, os, sys
dtp_dir, mvd_dir = sys.argv[1], sys.argv[2]
seen, local = set(), {}
for f in sorted(glob.glob(os.path.join(dtp_dir, "data-*.csv"))):
    with open(f, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            k = tuple(row.values())
            if k in seen:
                continue
            seen.add(k)
            d = row["crash_date"]
            p = d[:4] if not (d[:4] == "2018") else "2018H1"
            a = local.setdefault(p, {"cards": 0, "fatalities_amount": 0, "victims_amount": 0})
            a["cards"] += 1
            a["fatalities_amount"] += int(row["fatalities_amount"] or 0)
            a["victims_amount"] += int(row["victims_amount"] or 0)
official = {}
for p, name in (("2016", "data-20170127"), ("2017", "data-20180127"), ("2018H1", "data-20180727")):
    rows = list(csv.reader(io.StringIO(open(os.path.join(mvd_dir, f"mvd31_{name}.csv"), encoding="utf-8-sig").read())))
    vals = {r[2]: r[3] for r in rows[1:] if r[0].strip() == "Всего по России"}
    official[p] = {"crashes": int(vals["Количество ДТП с пострадавшими"]),
                   "killed": int(vals["Количество лиц, погибших в результате ДТП"]),
                   "injured": int(vals["Количество лиц, получивших ранения в результате совершения ДТП"])}
res = {}
for p in official:
    o, l = official[p], local[p]
    res[p] = {"official": o, "local_unique": l, "coverage_cards": round(l["cards"] / o["crashes"], 3),
              "fatalities_amount_vs_killed": round(l["fatalities_amount"] / o["killed"], 3),
              "fatalities_amount_vs_injured": round(l["fatalities_amount"] / o["injured"], 3),
              "victims_amount_vs_killed": round(l["victims_amount"] / o["killed"], 3),
              "victims_amount_vs_injured": round(l["victims_amount"] / o["injured"], 3)}
print(json.dumps(res, ensure_ascii=False, indent=1))
