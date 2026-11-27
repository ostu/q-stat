"""voting2018: profile of the local historical data (read-only), stdlib only.

Usage:
    python -I -X utf8 _diagnostics/voting2018/data_profile.py voting2018 > _diagnostics/voting2018/data_profile.json

Reads the per-ТИК «Сводная таблица результатов выборов» exports (voting20180909/*.xls, voting20180916/*.xls), the
summary files (Voting20180909.csv/.xls, Voting20181216.xlsx) and the address lists. Output: aggregates and checks only
(counts, sums, control-ratio violations, distributions). Protocol numbers are official public data; no personal data
is read (the address lists contain commission premises, not people).
"""
import csv
import io
import json
import math
import os
import random
import re
import statistics
import sys
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import read_xls, read_xlsx  # noqa: E402

LINES = {1: "registered", 2: "received", 3: "early", 4: "in_room", 5: "outside", 6: "cancelled", 7: "portable", 8: "stationary",
         9: "invalid", 10: "valid", 11: "lost", 12: "unaccounted"}


def num(v):
    if v is None or v == "":
        return None
    return int(round(float(str(v).replace(",", "."))))


def parse_tik(path):
    """→ (meta, {uik: {field: value}}, {field: sum_column_value}) from one per-ТИК export"""
    _, cells = read_xls(path)
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    meta = {"title": rows[0].get(0), "date": rows[1].get(0), "commission": rows[3].get(0)}
    head_r = next(r for r in sorted(rows) if any(str(v).startswith("УИК") for v in rows[r].values()))
    uik_cols = {c: v.strip() for c, v in rows[head_r].items() if str(v).startswith("УИК")}
    sum_col = next((c for c, v in rows[head_r].items() if str(v).strip() == "Сумма"), None)
    data, sums = defaultdict(dict), {}
    for r in sorted(rows):
        if r <= head_r:
            continue
        label = str(rows[r].get(1, "")).strip()
        line = rows[r].get(0)
        if line and str(line).strip().isdigit() and int(line) in LINES and not re.match(r"^\d+\.", label):
            key = LINES[int(line)]
        elif re.match(r"^\d+\.", label):
            key = "cand:" + label.split(".", 1)[1].strip()
        else:
            continue                                            # percentage rows and section titles
        for c, u in uik_cols.items():
            data[u][key] = num(rows[r].get(c))
        if sum_col is not None:
            sums[key] = num(rows[r].get(sum_col))
    return meta, data, sums


def checks(rec):
    """official control ratios of the protocol (Federal law 67-FZ, protocol lines 1–12)"""
    out = {}
    g = rec.get
    if None in (g("valid"), g("invalid"), g("portable"), g("stationary")):
        return {"incomplete": True}
    issued = g("early") + g("in_room") + g("outside")
    out["boxes_eq_valid_invalid"] = g("portable") + g("stationary") == g("valid") + g("invalid")
    out["received_balance"] = g("received") == issued + g("cancelled") + g("lost") - g("unaccounted")
    cands = sum(v for k, v in rec.items() if k.startswith("cand:"))
    out["candidates_eq_valid"] = cands == g("valid")
    out["issued_le_registered"] = issued <= g("registered")
    out["boxes_le_issued"] = g("portable") + g("stationary") <= issued
    return out


def integer_pct_test(pairs, trials=200, seed=1):
    """share of precincts with an exactly integer percentage (100·v/n ∈ ℤ) vs a binomial baseline with the same n
    and each precinct's own observed rate (Kobak et al. 2016 idea, simplified; diagnostic only)."""
    def is_int(v, n):
        return n > 0 and (100 * v) % n == 0 and 0 < v < n
    obs = sum(is_int(v, n) for v, n in pairs)
    rnd = random.Random(seed)
    sims = []
    for _ in range(trials):
        k = 0
        for v, n in pairs:
            p = v / n if n else 0
            x = sum(1 for _ in range(n) if rnd.random() < p) if n <= 300 else max(0, min(n, round(rnd.gauss(n * p, math.sqrt(n * p * (1 - p)) or 0.0))))
            k += is_int(x, n)
        sims.append(k)
    mu = statistics.mean(sims)
    sd = statistics.pstdev(sims) or 1
    return {"n_precincts": len(pairs), "observed": obs, "baseline_mean": round(mu, 1), "baseline_sd": round(sd, 1), "z": round((obs - mu) / sd, 2)}


def round_profile(src, folder):
    tiks, allu, sums_ok, metas = {}, {}, [], set()
    for f in sorted(os.listdir(os.path.join(src, folder))):
        if not f.endswith(".xls") or f.startswith("Voting"):
            continue
        meta, data, sums = parse_tik(os.path.join(src, folder, f))
        metas.add((meta["title"], meta["date"]))
        tik = f[:-4]
        tiks[tik] = len(data)
        for u, rec in data.items():
            rec["tik"] = tik
            if u in allu:
                rec["duplicate_of"] = allu[u]["tik"]
            allu.setdefault(u, rec)
        for k, s in sums.items():
            sums_ok.append(s == sum(r.get(k) or 0 for r in data.values()))
    recs = list(allu.values())
    chk = Counter()
    bad = defaultdict(list)
    for u, r in allu.items():
        for k, ok in checks(r).items():
            if ok is False:
                chk[k] += 1
                bad[k].append(u)
            elif k == "incomplete":
                chk[k] += 1
    cands = sorted({k for r in recs for k in r if k.startswith("cand:")})
    tot = {k: sum(r.get(k) or 0 for r in recs) for k in list(LINES.values()) + cands}
    issued = lambda r: r["early"] + r["in_room"] + r["outside"]  # noqa: E731
    cast = tot["valid"] + tot["invalid"]
    turn = [issued(r) / r["registered"] for r in recs if r.get("registered")]
    sizes = [r["registered"] for r in recs if r.get("registered") is not None]
    leader = max(cands, key=lambda c: tot[c])
    share = [(r[leader] / (r["valid"] + r["invalid"])) for r in recs if (r["valid"] + r["invalid"]) > 0]
    weighted_turn = sum(issued(r) for r in recs) / tot["registered"]
    return {
        "title_date": sorted(metas), "tik_files": len(tiks), "uik_per_tik": tiks, "uik": len(recs),
        "duplicates_across_tik": sum(1 for r in recs if "duplicate_of" in r),
        "sum_column_matches": f"{sum(sums_ok)}/{len(sums_ok)}",
        "control_ratio_violations": dict(chk), "violating_uik_examples": {k: v[:8] for k, v in bad.items()},
        "totals": tot,
        "turnout_official_definition": round(weighted_turn, 4),
        "turnout_pbi_definition_valid_invalid_over_received": round(cast / tot["received"], 4),
        "turnout_unweighted_mean": round(statistics.mean(turn), 4),
        "turnout_quantiles": [round(statistics.quantiles(turn, n=10)[i], 3) for i in range(9)],
        "candidate_share_of_cast": {c[5:]: round(tot[c] / cast, 4) for c in cands},
        "candidate_share_of_valid": {c[5:]: round(tot[c] / tot["valid"], 4) for c in cands},
        "candidate_share_of_registered": {c[5:]: round(tot[c] / tot["registered"], 4) for c in cands},
        "leader": leader[5:], "leader_share_unweighted_mean": round(statistics.mean(share), 4),
        "precinct_size": {"min": min(sizes), "median": statistics.median(sizes), "max": max(sizes),
                          "lt100": sum(1 for s in sizes if s < 100), "lt500": sum(1 for s in sizes if s < 500)},
        "early_voting_precincts": sum(1 for r in recs if r["early"] > 0), "early_total": tot["early"],
        "outside_share_gt_20pct": sum(1 for r in recs if issued(r) and r["outside"] / issued(r) > 0.2),
        "turnout_ge_90pct": sum(1 for t in turn if t >= 0.9), "turnout_ge_100pct": sum(1 for t in turn if t >= 1.0),
        "integer_percent_turnout": integer_pct_test([(issued(r), r["registered"]) for r in recs if r["registered"] >= 100]),
        "integer_percent_leader": integer_pct_test([(r[leader], r["valid"] + r["invalid"]) for r in recs if (r["valid"] + r["invalid"]) >= 100]),
        "_records": allu,
    }


def summary_files(src):
    out = {}
    raw = open(os.path.join(src, "voting20180909", "Voting20180909.csv"), encoding="utf-8").read()
    rows = list(csv.reader(io.StringIO(raw)))
    names = [r[0] for r in rows[1:] if r]
    out["Voting20180909.csv"] = {"rows": len(rows) - 1, "columns": len(rows[0]), "unique_uik": len(set(names)),
                                 "duplicate_names": len(names) - len(set(names)), "header_first_cell_empty": rows[0][0] == "",
                                 "commas_inside_quoted_headers": any("," in h for h in rows[0]),
                                 "empty_columns": sum(1 for j in range(len(rows[0])) if all((r[j] if j < len(r) else "") == "" for r in rows[1:]))}
    sheets, _ = read_xlsx(os.path.join(src, "voting20181216", "Voting20181216.xlsx"))
    rows = next(iter(sheets.values()))
    head = rows[0][1]
    data = [r[1] for r in rows[1:] if str(r[1].get("A", "")).startswith("УИК")]
    cand_cols = {k: v for k, v in head.items() if v and not str(v).startswith("Число")}   # candidates (no «N.» prefix here)
    tot = {v: sum(num(d.get(k)) or 0 for d in data) for k, v in cand_cols.items()}
    reg = sum(num(d.get("B")) or 0 for d in data)
    valid = sum(num(d.get("K")) or 0 for d in data)
    invalid = sum(num(d.get("J")) or 0 for d in data)
    issued = sum((num(d.get("D")) or 0) + (num(d.get("E")) or 0) + (num(d.get("F")) or 0) for d in data)
    names = [d["A"] for d in data]
    out["Voting20181216.xlsx"] = {"rows": len(rows) - 1, "uik_rows": len(data), "unique_uik": len(set(names)), "columns": sorted(head.values())[:3] + ["…"],
                                  "candidates": list(cand_cols.values()), "registered": reg, "issued": issued,
                                  "turnout": round(issued / reg, 4) if reg else None,
                                  "candidate_share_of_cast": {k: round(v / (valid + invalid), 4) for k, v in tot.items()},
                                  "non_uik_rows": [str(r[1].get("A"))[:40] for r in rows[1:] if not str(r[1].get("A", "")).startswith("УИК")][:5]}
    return out


def addresses(src, uiks):
    _, cells = read_xls(os.path.join(src, "_Адреса УИК.xls"))
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    names = [str(rows[r].get(0, "")).strip() for r in sorted(rows) if r > 0]
    coords = sum(1 for r in sorted(rows) if r > 0 and rows[r].get(2) and rows[r].get(3))
    sheets, _ = read_xlsx(os.path.join(src, "_Адреса УИК.xlsx"))
    xrows = next(iter(sheets.values()))
    return {"_Адреса УИК.xls": {"rows": len(names), "with_coordinates": coords, "unique": len(set(names)),
                                 "uik_of_round2_with_address": sum(1 for u in uiks if u in set(names)),
                                 "uik_of_round2_total": len(uiks), "columns": [rows[0].get(i) for i in range(5)]},
            "_Адреса УИК.xlsx": {"rows": len(xrows) - 1, "coordinates_column_is_html": "<span" in str(xrows[1][1].get("C", ""))},
            "personal_data_columns": "none (commission name, premises address, coordinates, URL of the commission page)"}


def compare_rounds(r1, r2):
    a, b = r1["_records"], r2["_records"]
    common = set(a) & set(b)
    flagged_pbi = []
    for u, r in b.items():
        v9 = a[u]["valid"] if u in a else 0                      # the PBI query replaced a missing round-1 value with 0
        d = (r["valid"] - v9) / r["valid"] if r["valid"] else 0
        if d > 0.5:
            flagged_pbi.append(u)
    ratios = sorted(b[u]["valid"] / a[u]["valid"] for u in common if a[u]["valid"])
    reg_change = [b[u]["registered"] - a[u]["registered"] for u in common]
    return {"uik_round1": len(a), "uik_round2": len(b), "common": len(common), "only_round1": sorted(set(a) - set(b))[:20],
            "only_round2": sorted(set(b) - set(a))[:20], "n_only_round1": len(set(a) - set(b)), "n_only_round2": len(set(b) - set(a)),
            "tik_mismatch": sum(1 for u in common if a[u]["tik"] != b[u]["tik"]),
            "valid_ratio_r2_r1_quantiles": [round(statistics.quantiles(ratios, n=20)[i], 3) for i in (0, 4, 9, 14, 18)],
            "valid_ratio_gt2": sum(1 for x in ratios if x > 2),
            "pbi_flagged_uik": len(flagged_pbi), "pbi_flagged_missing_in_round1": sum(1 for u in flagged_pbi if u not in a),
            "pbi_flagged_valid_votes": sum(b[u]["valid"] for u in flagged_pbi),
            "pbi_flagged_share_of_valid": round(sum(b[u]["valid"] for u in flagged_pbi) / sum(r["valid"] for r in b.values()), 4),
            "registered_change_median": statistics.median(reg_change),
            "registered_change_abs_gt50": sum(1 for x in reg_change if abs(x) > 50)}


def main(src):
    r1 = round_profile(src, "voting20180909")
    r2 = round_profile(src, "voting20180916")
    cmp_ = compare_rounds(r1, r2)
    addr = addresses(src, r2["_records"])
    summ = summary_files(src)
    # round-1 summary file vs per-TIK files (same numbers?)
    _, cells = read_xls(os.path.join(src, "voting20180909", "Voting20180909.xls"))
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    summ_reg = {str(rows[r][0]).strip(): num(rows[r].get(1)) for r in rows if r > 0 and rows[r].get(0)}
    same = sum(1 for u, v in summ_reg.items() if u in r1["_records"] and r1["_records"][u]["registered"] == v)
    summ["Voting20180909.xls_vs_tik_files"] = {"rows": len(summ_reg), "registered_equal": same,
                                               "missing_in_tik_files": len(set(summ_reg) - set(r1["_records"]))}
    for r in (r1, r2):
        r.pop("_records")
    json.dump({"round1_2018-09-09": r1, "round2_2018-09-16": r2, "round1_vs_round2": cmp_, "addresses": addr,
               "summary_files": summ}, sys.stdout, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main(sys.argv[1])
