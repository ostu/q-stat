"""Q-Stat Revival / Stage 1 — diagnostic: reporting cadence in JHU (zero-increment days, weekday effects).

Supports the choice of 7-day / ISO-week aggregation. stdlib only.
Usage: python -I -X utf8 jhu_reporting_cadence.py <cache_dir>
"""
import csv, os, sys, json, collections, datetime as dt
C = sys.argv[1]


def load(k):
    r = list(csv.reader(open(os.path.join(C, "jhu", f"global_{k}.csv"), encoding="utf-8")))
    ds = [dt.date(2000 + int(x.split('/')[2]), int(x.split('/')[0]), int(x.split('/')[1])) for x in r[0][4:]]
    agg = collections.defaultdict(lambda: [0] * len(ds))
    for row in r[1:]:
        for i, x in enumerate(row[4:]):
            agg[row[1]][i] += int(float(x))
    return ds, agg


ds, conf = load("confirmed")
_, dea = load("deaths")
big = [c for c, v in dea.items() if v[-1] >= 1000]
res = {"n_countries_ge_1000_deaths": len(big), "zero_new_cases_share_by_year": {}, "zero_new_deaths_share_by_year": {},
       "countries_mostly_weekly_2022": [], "weekday_share_of_global_new_cases_2021": {}}
for name, A in (("cases", conf), ("deaths", dea)):
    for y in (2020, 2021, 2022, 2023):
        tot = zero = 0
        for c in big:
            v = A[c]
            for i in range(1, len(ds)):
                if ds[i].year == y and v[i - 1] > 0:
                    tot += 1
                    zero += (v[i] - v[i - 1] == 0)
        res[f"zero_new_{name}_share_by_year"][y] = round(zero / tot, 3)
for c in big:
    v = conf[c]
    days = [i for i in range(1, len(ds)) if ds[i].year == 2022]
    z = sum(1 for i in days if v[i] == v[i - 1])
    if z / len(days) > 0.6:
        res["countries_mostly_weekly_2022"].append((c, round(z / len(days), 2)))
wd = collections.Counter()
for c, v in conf.items():
    for i in range(1, len(ds)):
        if ds[i].year == 2021:
            wd[ds[i].strftime("%a")] += v[i] - v[i - 1]
tot = sum(wd.values())
res["weekday_share_of_global_new_cases_2021"] = {k: round(x / tot, 3) for k, x in wd.items()}
res["countries_mostly_weekly_2022"].sort(key=lambda x: -x[1])
print(json.dumps(res, ensure_ascii=False, indent=1))
