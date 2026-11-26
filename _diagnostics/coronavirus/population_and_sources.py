"""Q-Stat Revival / Stage 1 — diagnostic: population sources (JHU lookup, World Bank, UN WPP 2024, legacy
countries.csv) and cross-checks of JHU vs WHO; coverage of OWID excess mortality.

Read-only, stdlib only. Cache layout (outside the q-stat source tree):
  <cache>/jhu/global_confirmed.csv, global_deaths.csv, UID_ISO_FIPS_LookUp_Table.csv
  <cache>/pop/wb_pop.json (World Bank API SP.POP.TOTL 2019-2023), wpp2024_demind_medium.csv.gz
  <cache>/who/WHO-COVID-19-global-data.csv, <cache>/owid/excess_mortality.csv
The legacy countries.csv is read from the original q-stat folder (read-only).
Usage: python -I -X utf8 population_and_sources.py <cache_dir> <q-stat root>
"""
import csv, gzip, json, os, sys, collections, datetime as dt, statistics

C, ROOT = sys.argv[1], sys.argv[2]
SPECIAL = {"Diamond Princess", "MS Zaandam", "Summer Olympics 2020", "Winter Olympics 2022", "Antarctica"}

# ---------- JHU countries and their ISO3 sets
lk_rows = list(csv.DictReader(open(os.path.join(C, "jhu", "UID_ISO_FIPS_LookUp_Table.csv"), encoding="utf-8")))
lk = {(r["Province_State"], r["Country_Region"]): r for r in lk_rows if r["Admin2"] == ""}


def load(k):
    r = list(csv.reader(open(os.path.join(C, "jhu", f"global_{k}.csv"), encoding="utf-8")))
    ds = [dt.date(2000 + int(x.split('/')[2]), int(x.split('/')[0]), int(x.split('/')[1])) for x in r[0][4:]]
    agg = collections.defaultdict(lambda: [0] * len(ds))
    rows = []
    for row in r[1:]:
        rows.append((row[0], row[1]))
        for i, x in enumerate(row[4:]):
            agg[row[1]][i] += int(float(x))
    return ds, agg, rows


ds, conf, rows = load("confirmed")
_, dea, _ = load("deaths")
D = {d: i for i, d in enumerate(ds)}
countries = sorted(conf)
iso_all = collections.defaultdict(set)      # incl. dependencies listed as provinces
iso_main = {}
for (p, c) in rows:
    r = lk.get((p, c))
    if r and r["iso3"]:
        iso_all[c].add(r["iso3"])
for c in countries:
    r = lk.get(("", c))
    if r and r["iso3"]:
        iso_main[c] = r["iso3"]
        iso_all[c].add(r["iso3"])
jhu_pop = {c: int(lk[("", c)]["Population"]) for c in countries if ("", c) in lk and lk[("", c)]["Population"]}

# ---------- World Bank
wbj = json.load(open(os.path.join(C, "pop", "wb_pop.json"), encoding="utf-8"))
wb = collections.defaultdict(dict)
for x in wbj[1]:
    if x["value"] is not None:
        wb[x["countryiso3code"]][int(x["date"])] = int(x["value"])
wb_meta = {"source": wbj[0].get("sourceid"), "lastupdated": wbj[0].get("lastupdated")}

# ---------- UN WPP 2024 (thousands)
un = collections.defaultdict(dict); un_jan = collections.defaultdict(dict); un_names = {}
with gzip.open(os.path.join(C, "pop", "wpp2024_demind_medium.csv.gz"), "rt", encoding="utf-8", errors="replace") as f:
    for r in csv.DictReader(f):
        iso = r["ISO3_code"]
        if not iso: continue
        y = int(r["Time"])
        if 2019 <= y <= 2023:
            un[iso][y] = float(r["TPopulation1July"]) * 1000
            un_jan[iso][y] = float(r["TPopulation1Jan"]) * 1000
            un_names[iso] = r["Location"]

# Kosovo: JHU uses XKS, World Bank uses XKX; check UN
alias = {"XKS": ["XKS", "XKX"]}


def pop_from(src, isos, year):
    tot = 0; missing = []
    for i in isos:
        val = None
        for a in alias.get(i, [i]):
            if a in src and year in src[a]:
                val = src[a][year]; break
        if val is None: missing.append(i)
        else: tot += val
    return tot, missing


legacy = {}
with open(os.path.join(ROOT, "coronavirus", "countries.csv"), encoding="utf-8") as f:
    for r in csv.DictReader(f):
        def n(x):
            try: return int(x.replace(" ", "").replace("\xa0", ""))
            except Exception: return None
        legacy[r["name-eng"]] = (n(r["population"]), n(r["Population2"]))

rows_out = []
for c in countries:
    if c in SPECIAL: continue
    isos = sorted(iso_all.get(c, []))
    main = [iso_main[c]] if c in iso_main else []
    wb_all, wb_miss = pop_from(wb, isos, 2020)
    un_all, un_miss = pop_from(un, isos, 2020)
    un_m, _ = pop_from(un, main, 2020)
    wb_m, wb_m_miss = pop_from(wb, main, 2020)
    rows_out.append({"country": c, "iso3": isos, "jhu": jhu_pop.get(c), "wb2020_all": wb_all or None, "wb_missing": wb_miss,
                     "un2020_all": round(un_all) or None, "un_missing": un_miss, "un2020_main": round(un_m) or None,
                     "wb2020_main": wb_m or None, "legacy_pop": legacy.get(c, (None, None))[0], "legacy_pop2": legacy.get(c, (None, None))[1]})


def ratio_stats(a, b):
    rs = [(r[a] / r[b], r["country"]) for r in rows_out if r.get(a) and r.get(b)]
    devs = sorted(((abs(x - 1), c, round(x, 3)) for x, c in rs), reverse=True)
    return {"n": len(rs), "median_abs_dev": round(statistics.median(d for d, _, _ in devs), 4),
            "n_dev_gt_2pct": sum(1 for d, _, _ in devs if d > 0.02), "n_dev_gt_10pct": sum(1 for d, _, _ in devs if d > 0.10),
            "largest": [(c, r) for _, c, r in devs[:12]]}


pop_summary = {
    "wb_meta": wb_meta,
    "n_countries_compared": len(rows_out),
    "missing_in_wb_2020": sorted({(r["country"], tuple(r["wb_missing"])) for r in rows_out if r["wb_missing"]}),
    "missing_in_un_2020": sorted({(r["country"], tuple(r["un_missing"])) for r in rows_out if r["un_missing"]}),
    "wb_vs_un_main": ratio_stats("wb2020_main", "un2020_main"),
    "jhu_vs_un_main": ratio_stats("jhu", "un2020_main"),
    "legacy_pop_vs_un_main": ratio_stats("legacy_pop", "un2020_main"),
    "legacy_pop2_vs_un_main": ratio_stats("legacy_pop2", "un2020_main"),
    "un_all_vs_un_main_gt1pct": [(r["country"], round(r["un2020_all"] / r["un2020_main"], 4)) for r in rows_out if r["un2020_all"] and r["un2020_main"] and r["un2020_all"] / r["un2020_main"] > 1.01],
    "world_un2020": round(un.get("WLD", {}).get(2020, 0)) if "WLD" in un else None,
    "sum_un2020_main_over_jhu_countries": round(sum(r["un2020_main"] or 0 for r in rows_out)),
    "kosovo": {"un": {k: v for k, v in un.items() if k in ("XKX", "XKS")} and True, "wb_has_XKX": "XKX" in wb},
    "taiwan_un": un.get("TWN", {}).get(2020), "taiwan_wb": wb.get("TWN", {}).get(2020),
    "russia": {"un2020": un["RUS"][2020], "un_jan2020": un_jan["RUS"][2020], "wb2020": wb["RUS"][2020], "jhu": jhu_pop.get("Russia"), "legacy": legacy.get("Russia")},
    "china_jhu_isos": sorted(iso_all["China"]),
}

# ---------- WHO vs JHU
who = collections.defaultdict(dict)
who_dates = set(); who_rows = 0; who_codes = set()
with open(os.path.join(C, "who", "WHO-COVID-19-global-data.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        who_rows += 1
        d = dt.date.fromisoformat(r["Date_reported"]); who_dates.add(d)
        code = r["Country_code"]; who_codes.add(code)
        who[code][d] = (int(r["Cumulative_cases"] or 0), int(r["Cumulative_deaths"] or 0), r["New_cases"] == "", r["New_deaths"] == "")
wd = sorted(who_dates)
iso2_of = {r["iso3"]: r["iso2"] for r in lk_rows if r["Admin2"] == "" and r["iso3"]}
cmp_dates = [dt.date(2020, 4, 26), dt.date(2021, 8, 1), dt.date(2022, 12, 25), dt.date(2023, 3, 5)]
who_cmp = {}
for d in cmp_dates:
    i = D[d - dt.timedelta(days=0)] if d in D else None
    if i is None: continue
    g_who = [sum(v.get(d, (0, 0, 0, 0))[0] for v in who.values()), sum(v.get(d, (0, 0, 0, 0))[1] for v in who.values())]
    g_jhu = [sum(v[i] for v in conf.values()), sum(v[i] for v in dea.values())]
    per = []
    for c in countries:
        if c in SPECIAL: continue
        codes = [iso2_of.get(x) for x in iso_all.get(c, []) if iso2_of.get(x)]
        wc = sum(who.get(x, {}).get(d, (0, 0, 0, 0))[0] for x in codes)
        wdd = sum(who.get(x, {}).get(d, (0, 0, 0, 0))[1] for x in codes)
        if dea[c][i] > 1000:
            per.append((round(wdd / dea[c][i], 3) if dea[c][i] else None, c, dea[c][i], wdd))
    per.sort()
    who_cmp[str(d)] = {"global_cases_who": g_who[0], "global_cases_jhu": g_jhu[0], "global_deaths_who": g_who[1], "global_deaths_jhu": g_jhu[1],
                       "deaths_ratio_who_over_jhu_lowest": per[:8], "deaths_ratio_highest": per[-8:],
                       "n_countries_deaths_ratio_outside_5pct": sum(1 for x in per if x[0] is not None and abs(x[0] - 1) > 0.05), "n_compared": len(per)}
last = wd[-1]
recent = [d for d in wd if d >= dt.date(2025, 1, 1)]
who_summary = {"rows": who_rows, "first_date": str(wd[0]), "last_date": str(last), "n_dates": len(wd), "weekday": wd[-1].strftime("%A"),
               "step_days": collections.Counter((wd[i] - wd[i - 1]).days for i in range(1, len(wd))).most_common(3),
               "n_codes": len(who_codes),
               "global_new_deaths_by_year": {}, "global_new_cases_by_year": {},
               "reporting_countries_with_nonempty_new_cases_2025plus": len({c for c, v in who.items() for d, t in v.items() if d.year >= 2025 and not t[2]}),
               "comparison": who_cmp}
for c, v in who.items():
    ds_ = sorted(v)
    prev = (0, 0)
    for d in ds_:
        cur = v[d][:2]
        y = str(d.year)
        who_summary["global_new_cases_by_year"][y] = who_summary["global_new_cases_by_year"].get(y, 0) + (cur[0] - prev[0])
        who_summary["global_new_deaths_by_year"][y] = who_summary["global_new_deaths_by_year"].get(y, 0) + (cur[1] - prev[1])
        prev = cur

# ---------- OWID excess mortality coverage
ex = list(csv.DictReader(open(os.path.join(C, "owid", "excess_mortality.csv"), encoding="utf-8")))
locs = collections.defaultdict(list)
for r in ex:
    locs[r["location"]].append((r["date"], r["time_unit"]))
ex_summary = {"rows": len(ex), "locations": len(locs),
              "time_unit": dict(collections.Counter(v[0][1] for v in locs.values())),
              "first_date": min(r["date"] for r in ex), "last_date": max(r["date"] for r in ex),
              "locations_with_data_through_2022_12": sum(1 for v in locs.values() if max(d for d, _ in v) >= "2022-12-01"),
              "notable_present": {n: (n in locs) for n in ["Russia", "China", "India", "Brazil", "United States", "Indonesia", "Nigeria", "Pakistan", "Iran", "Turkey", "Ukraine", "Kazakhstan", "Germany", "Japan"]},
              "columns": list(ex[0].keys())}

print(json.dumps({"population": pop_summary, "who": who_summary, "owid_excess": ex_summary}, ensure_ascii=False, indent=1, default=str))
