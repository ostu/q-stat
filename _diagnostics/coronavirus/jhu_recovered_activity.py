"""Q-Stat Revival / Stage 1 — diagnostic: how many countries were *actively* updating recovered.

A country counts as actively reporting recovered on date D if its cumulative recovered value
changed at least once within the 30 days before D (zero and frozen series are NOT treated as data).
Python stdlib only. Usage: python -I -X utf8 jhu_recovered_activity.py <cache_dir>
"""
import csv, sys, os, datetime as dt, collections, json
C = sys.argv[1]


def load(k):
    r = list(csv.reader(open(os.path.join(C, "jhu", f"global_{k}.csv"), encoding="utf-8")))
    ds = [dt.date(2000 + int(x.split('/')[2]), int(x.split('/')[0]), int(x.split('/')[1])) for x in r[0][4:]]
    agg = collections.defaultdict(lambda: [0] * len(ds)); rows = {}
    for row in r[1:]:
        v = [int(float(x)) for x in row[4:]]
        rows[(row[0], row[1])] = v
        for i, x in enumerate(v): agg[row[1]][i] += x
    return ds, agg, rows


ds, conf, _ = load("confirmed"); _, rec, rrows = load("recovered")
D = {d: i for i, d in enumerate(ds)}
res = {}
for s in ["2020-04-24", "2020-07-31", "2020-12-31", "2021-03-31", "2021-06-30", "2021-08-04"]:
    i = D[dt.date.fromisoformat(s)]
    active = [c for c, v in rec.items() if v[i] > 0 and v[i] != v[max(0, i - 30)]]
    tot = sum(v[i] for v in conf.values())
    res[s] = {"countries_actively_updating": len(active),
              "share_of_global_confirmed": round(sum(conf[c][i] for c in active) / tot, 4),
              "global_recovered_from_active_countries_share": round(sum(rec[c][i] for c in active) / max(1, sum(v[i] for v in rec.values())), 4)}
mainland = {k: max(v) for k, v in rrows.items() if k[0] == "" and k[1] in ("Netherlands", "United Kingdom", "France", "Denmark", "Sweden", "Belgium", "Serbia", "US", "Spain")}
print(json.dumps({"activity": res, "max_recovered_mainland_rows": {f"{k[1]}": v for k, v in mainland.items()}}, ensure_ascii=False, indent=1))
