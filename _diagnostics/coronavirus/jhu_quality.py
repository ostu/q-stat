"""Q-Stat Revival / Stage 1 — diagnostic: quality profile of the frozen JHU CSSE global archive.

Isolated, read-only diagnostic. Python 3.12 standard library only (no environment needed).
Inputs live OUTSIDE the q-stat source tree (a cache directory passed as argument):
  <cache>/jhu/global_{confirmed,deaths,recovered}.csv      final files (master, frozen 2023-03-10)
  <cache>/jhu/UID_ISO_FIPS_LookUp_Table.csv
  <cache>/jhu/snap/{2020-04-24,2021-08-09}_{kind}.csv      historical versions (git commits)
Output: JSON summary on stdout (aggregated numbers only, no raw data).

Usage: python -I -X utf8 jhu_quality.py <cache_dir> > jhu_quality.json
"""
import csv, json, os, sys, collections, datetime as dt

CACHE = sys.argv[1]
KINDS = ("confirmed", "deaths", "recovered")


def pdate(s):
    m, d, y = s.split("/")
    return dt.date(2000 + int(y), int(m), int(d))


def load(path):
    with open(path, encoding="utf-8") as f:
        r = list(csv.reader(f))
    hdr = r[0]
    dates = [pdate(x) for x in hdr[4:]]
    rows = {}
    raw_empty = 0
    for row in r[1:]:
        key = (row[0].strip(), row[1].strip())
        vals = []
        for x in row[4:]:
            if x.strip() == "":
                vals.append(None); raw_empty += 1
            else:
                vals.append(int(float(x)))
        rows[key] = {"lat": row[2], "lon": row[3], "v": vals}
    return hdr[:4], dates, rows, raw_empty


out = {}
data = {}
for k in KINDS:
    h, dates, rows, empty = load(os.path.join(CACHE, "jhu", f"global_{k}.csv"))
    data[k] = (dates, rows)
    gaps = [str(dates[i]) for i in range(1, len(dates)) if (dates[i] - dates[i - 1]).days != 1]
    out.setdefault("files", {})[k] = {
        "header_first4": h, "rows": len(rows), "first_date": str(dates[0]), "last_date": str(dates[-1]),
        "n_dates": len(dates), "date_gaps": gaps, "empty_cells": empty,
        "rows_without_latlon": sorted(f"{p}|{c}" for (p, c), v in rows.items() if not v["lat"] or not v["lon"]),
        "countries": len({c for _, c in rows}),
        "rows_with_province": sum(1 for (p, _) in rows if p),
    }

dates = data["confirmed"][0]
D = {d: i for i, d in enumerate(dates)}
conf, dea, rec = (data[k][1] for k in KINDS)

# --- row set differences
ks = {k: set(data[k][1]) for k in KINDS}
out["rowset"] = {
    "confirmed_not_in_deaths": sorted("|".join(x) for x in ks["confirmed"] - ks["deaths"]),
    "deaths_not_in_confirmed": sorted("|".join(x) for x in ks["deaths"] - ks["confirmed"]),
    "confirmed_not_in_recovered": sorted("|".join(x) for x in ks["confirmed"] - ks["recovered"]),
    "recovered_not_in_confirmed": sorted("|".join(x) for x in ks["recovered"] - ks["confirmed"]),
}

# --- province structure
prov = collections.defaultdict(list)
for (p, c) in conf:
    prov[c].append(p)
out["province_structure"] = {
    c: {"n_rows": len(ps), "has_country_row": "" in ps, "provinces": sorted(x for x in ps if x)[:60]}
    for c, ps in sorted(prov.items()) if len(ps) > 1
}

# --- identifiers via lookup
lk = {}
with open(os.path.join(CACHE, "jhu", "UID_ISO_FIPS_LookUp_Table.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["Admin2"] == "" and not (r["Country_Region"] == "US" and r["Province_State"]):
            lk[(r["Province_State"], r["Country_Region"])] = r
unmatched = [f"{p}|{c}" for (p, c) in conf if (p, c) not in lk]
no_iso = sorted(f"{p}|{c}" for (p, c) in conf if (p, c) in lk and not lk[(p, c)]["iso3"])
iso_country = collections.defaultdict(set)
for (p, c) in conf:
    if (p, c) in lk and lk[(p, c)]["iso3"]:
        iso_country[c].add(lk[(p, c)]["iso3"])
out["identifiers"] = {
    "rows_unmatched_in_lookup": unmatched,
    "rows_without_iso3": no_iso,
    "countries_spanning_multiple_iso3": {c: sorted(s) for c, s in iso_country.items() if len(s) > 1},
    "non_iso_or_special_entities": sorted({c for (p, c) in conf if c in ("Diamond Princess", "MS Zaandam", "Summer Olympics 2020", "Winter Olympics 2022", "Antarctica", "Kosovo", "Holy See", "Taiwan*", "West Bank and Gaza", "Korea, North")} | {f"{p}|{c}" for (p, c) in conf if p in ("Unknown", "Repatriated Travellers", "Grand Princess", "Diamond Princess")}),
    "kosovo_iso3": lk.get(("", "Kosovo"), {}).get("iso3"),
}


def diffs(v):
    res = []
    prev = None
    for i, x in enumerate(v):
        if x is not None and prev is not None:
            res.append((i, x - prev))
        if x is not None:
            prev = x
    return res


# --- negative daily increments (row level)
neg = {}
for k in KINDS:
    rows = data[k][1]
    items = []
    for key, r in rows.items():
        for i, d in diffs(r["v"]):
            if d < 0:
                items.append((d, "|".join(key), str(data[k][0][i])))
    by_year = collections.Counter(x[2][:4] for x in items)
    by_row = collections.Counter(x[1] for x in items)
    items.sort()
    neg[k] = {"n_negative_days": len(items), "rows_affected": len(by_row), "by_year": dict(sorted(by_year.items())),
              "largest": items[:12], "rows_most_frequent": by_row.most_common(10)}
out["negative_increments_row_level"] = neg


# --- country aggregation (sum of all rows incl. dependencies) and mainland-only variant
def agg(rows, mainland=False, n=None):
    n = n or len(dates)
    res = collections.defaultdict(lambda: [0] * n)
    for (p, c), r in rows.items():
        if mainland and c in ("France", "United Kingdom", "Netherlands", "Denmark") and p:
            continue
        acc = res[c]
        for i, x in enumerate(r["v"]):
            if x is not None:
                acc[i] += x
    return res


A = {k: agg(data[k][1]) for k in KINDS}
negc = {}
for k in KINDS:
    items = []
    for c, v in A[k].items():
        for i in range(1, len(v)):
            d = v[i] - v[i - 1]
            if d < 0:
                items.append((d, c, str(dates[i])))
    items.sort()
    negc[k] = {"n_negative_country_days": len(items), "countries_affected": len({x[1] for x in items}), "largest": items[:10]}
out["negative_increments_country_level"] = negc

# --- global totals at key dates
key_dates = ["2020-01-22", "2020-03-11", "2020-04-24", "2020-12-31", "2021-08-04", "2021-08-05", "2021-08-09",
             "2021-12-31", "2022-12-31", "2023-03-09"]
out["global_totals"] = {}
for s in key_dates:
    d = dt.date.fromisoformat(s)
    i = D[d]
    out["global_totals"][s] = {k: sum(v[i] for v in A[k].values()) for k in KINDS}

# --- stale series: last date when cumulative confirmed / deaths changed (country level)
stale = {}
for k in ("confirmed", "deaths"):
    lst = []
    for c, v in A[k].items():
        last = None
        for i in range(1, len(v)):
            if v[i] != v[i - 1]:
                last = dates[i]
        lst.append((str(last), c, v[-1]))
    lst.sort()
    stale[k] = {"stopped_before_2022_07_01": [x for x in lst if x[0] < "2022-07-01"],
                "never_changed": [x for x in lst if x[0] == "None"]}
out["stale_series"] = stale

# --- recovered coverage
rec_c = A["recovered"]
conf_c = A["confirmed"]
dea_c = A["deaths"]
cov = []
for c, v in rec_c.items():
    nz = [i for i, x in enumerate(v) if x > 0]
    last_change = None
    for i in range(1, len(v)):
        if v[i] != v[i - 1] and v[i] > 0:
            last_change = dates[i]
    cov.append({"country": c, "first_positive": str(dates[nz[0]]) if nz else None,
                "last_positive": str(dates[nz[-1]]) if nz else None,
                "last_increase_or_change": str(last_change) if last_change else None})
never = [x["country"] for x in cov if x["first_positive"] is None]
zero_out_early = [x for x in cov if x["last_positive"] and x["last_positive"] < "2021-08-04"]
share = {}
for s in ["2020-04-24", "2020-12-31", "2021-06-30", "2021-08-04", "2021-08-05"]:
    i = D[dt.date.fromisoformat(s)]
    tot_c = sum(v[i] for v in conf_c.values())
    with_rec = [c for c, v in rec_c.items() if v[i] > 0]
    share[s] = {"countries_with_recovered_gt0": len(with_rec), "countries_total": len(conf_c),
                "share_of_global_cases_in_those_countries": round(sum(conf_c[c][i] for c in with_rec) / tot_c, 4)}
# active < 0 and recovered > confirmed anomalies (country level, until 2021-08-04)
i_end = D[dt.date(2021, 8, 4)]
anom_rec_gt_conf = set(); anom_active_neg = set()
for c in rec_c:
    for i in range(i_end + 1):
        if rec_c[c][i] > conf_c[c][i]: anom_rec_gt_conf.add(c)
        if conf_c[c][i] - dea_c[c][i] - rec_c[c][i] < 0: anom_active_neg.add(c)
# recovered stagnation: countries whose recovered did not change in the 60 days before 2021-08-04 while cases grew
stagn = []
for c in rec_c:
    a, b = rec_c[c][i_end - 60], rec_c[c][i_end]
    ca, cb = conf_c[c][i_end - 60], conf_c[c][i_end]
    if a == b and cb > ca and cb > 0:
        stagn.append((c, b, cb - ca))
out["recovered"] = {
    "countries_never_positive": never,
    "countries_last_positive_before_2021_08_04": zero_out_early,
    "coverage_by_date": share,
    "countries_recovered_gt_confirmed_any_day_upto_2021_08_04": sorted(anom_rec_gt_conf),
    "countries_active_negative_any_day_upto_2021_08_04": sorted(anom_active_neg),
    "countries_recovered_flat_60d_before_2021_08_04_while_cases_grew": sorted(stagn, key=lambda x: -x[2])[:40],
    "n_flat": len(stagn),
}

# --- revisions vs historical snapshots
rev = {}
for tag in ("2020-04-24", "2021-08-09"):
    rev[tag] = {}
    for k in ("confirmed", "deaths"):
        p = os.path.join(CACHE, "jhu", "snap", f"{tag}_{k}.csv")
        if not os.path.exists(p):
            continue
        _, sd, srows, _ = load(p)
        S = agg(srows, n=len(sd))
        n = changed = 0
        big = []
        last_i = D[sd[-1]]
        for c, v in S.items():
            if c not in A[k]:
                continue
            for j, d in enumerate(sd):
                i = D[d]
                n += 1
                if v[j] != A[k][c][i]:
                    changed += 1
            big.append((A[k][c][last_i] - v[-1], c))
        big.sort()
        gs = sum(v[-1] for v in S.values()); gf = sum(v[last_i] for v in A[k].values())
        rev[tag][k] = {"snapshot_last_date": str(sd[-1]), "country_date_cells": n, "changed_cells": changed,
                       "share_changed": round(changed / n, 4), "global_at_snapshot_date_then": gs,
                       "global_at_same_date_final": gf, "rel_diff": round((gf - gs) / gs, 5),
                       "largest_down_revisions": big[:6], "largest_up_revisions": big[-6:],
                       "countries_only_in_final": sorted(set(A[k]) - set(S))[:60]}
out["revisions"] = rev
out["n_countries_final"] = len(A["confirmed"])
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
