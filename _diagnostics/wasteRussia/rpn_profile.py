"""Profile of Rosprirodnadzor 2-ТП (отходы) by subjects of the RF, 2019–2025: section 1 (all waste; files of Stage 14)
and section 2 (ТКО, regional operators and operators; files of Stage 15). Read-only, stdlib + project readers.

Usage:
    python -X utf8 _diagnostics/wasteRussia/rpn_profile.py > _diagnostics/wasteRussia/rpn_profile.json

Output: coverage (subjects per year, renames, federal-district changes), totals vs sums of rows, balance identities,
the 2021→2022 storage/burial shift by subject, section 1 vs section 2 comparison (no summation of the two sections),
section 2 header texts and notes. Values in tonnes unless stated; shares are ratios of sums.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.common.xlsx import read_xlsx  # noqa: E402
from src.waste.rpn import L2019, L2020  # noqa: E402

S1 = ROOT / "data" / "raw" / "waste" / "rpn"
S2 = ROOT / "data" / "raw" / "rpn" / "section2"
YEARS = range(2019, 2026)
FD = {"Центральный", "Северо-Западный", "Южный", "Северо-Кавказский", "Приволжский", "Уральский", "Сибирский", "Дальневосточный"}


def canon(name: str) -> str:
    """subject name without footnote marks; spelling variants of the same subject unified (documented in the audit)"""
    n = re.sub(r"\s+", " ", str(name).replace("*", "")).strip()
    if n.startswith("Ханты-Мансийский"):
        return "Ханты-Мансийский автономный округ - Югра"
    if n.lower() == "чувашская республика":
        return "Чувашская Республика"
    return n


def num(v):
    if v is None:
        return None
    s = re.sub(r"[\s *]", "", str(v)).replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def section1(year):
    rows = next(iter(read_xlsx(S1 / f"2tp_section1_subjects_{year}.xlsx").values()))
    codes = next(c for _, c in rows if c.get("D") == "1" and c.get("E") == "2")
    col_of = {int(v): k for k, v in codes.items() if str(v).isdigit()}
    layout = L2019 if max(col_of) == 18 else L2020
    subj, total = {}, None
    for _, c in rows:
        a = str(c.get("A", "")).strip()
        if c.get("C") and str(c.get("B", "")).strip() in FD:                     # row number may be missing (Amur 2023)
            subj[canon(c["C"])] = {"fd": str(c.get("B", "")).strip(), **{k: num(c.get(col_of[n])) for n, k in layout.items()}}
        elif (a.upper() == "ВСЕГО" or (not a and not c.get("C") and num(c.get(col_of[1])) and num(c.get(col_of[1])) > 1e9)) and total is None:
            total = {k: num(c.get(col_of[n])) for n, k in layout.items()}
    return {"layout": len(layout), "subjects": subj, "total": total}


def section2(year):
    rows = next(iter(read_xlsx(S2 / f"2tp_section2_tko_subjects_{year}.xlsx").values()))
    hdr = next(c for _, c in rows if any("Субъект" in str(v) for v in c.values()))
    name_col = next(k for k, v in hdr.items() if "Субъект" in str(v))
    cols = {k: re.sub(r"\s+", " ", str(v)).strip() for k, v in hdr.items() if k > name_col or len(k) > len(name_col)}
    key = {}
    for k, v in cols.items():
        t = v.lower()
        key[k] = ("stock_start" if "наличие на начало" in t else "generated" if "образован" in t else "processing" if "обработку" in t
                  else "neutralisation" if "обезвреживание" in t else "utilisation" if "утилизацию" in t else "burial" if "захоронение" in t
                  else "stock_end" if "на конец" in t else None)
    subj, total, notes = {}, None, []
    for _, c in rows:
        nm = str(c.get(name_col, "")).strip()
        a = str(c.get("A", "")).strip()
        if a.startswith("Примечание"):
            notes.append(a)
            continue
        if not nm or "Субъект" in nm or len(nm) > 80:                         # header and title rows
            continue
        nm = canon(nm)
        rec = {key[k]: num(c.get(k)) for k in key if key[k]}
        if "Российская Федерация" in nm or nm.startswith("Итого"):
            total = rec
            total["_raw"] = {key[k]: str(c.get(k)) for k in key if key[k]}
        else:
            rec["fd"] = str(c.get("B", "")).strip() if name_col != "B" and name_col != "A" else ""
            subj[nm] = rec
    return {"columns": {key[k]: v for k, v in cols.items() if key[k]}, "subjects": subj, "total": total, "notes": notes}


def ssum(sub, k):
    vals = [r.get(k) for r in sub.values() if r.get(k) is not None]
    return sum(vals) if vals else None


def main():
    s1 = {y: section1(y) for y in YEARS}
    s2 = {y: section2(y) for y in YEARS}
    out = {"section1": {}, "section2": {}, "coverage": {}, "shift_2022": {}, "s1_vs_s2": {}}
    names1 = {y: set(s1[y]["subjects"]) for y in YEARS}
    names2 = {y: set(s2[y]["subjects"]) for y in YEARS}
    base = names1[2019]
    out["coverage"] = {
        "section1_subjects": {y: len(names1[y]) for y in YEARS}, "section2_subjects": {y: len(names2[y]) for y in YEARS},
        "section1_added_vs_2019": {y: sorted(names1[y] - base) for y in YEARS}, "section1_dropped_vs_2019": {y: sorted(base - names1[y]) for y in YEARS},
        "section2_not_in_section1": {y: sorted(names2[y] - names1[y]) for y in YEARS},
        "section1_not_in_section2": {y: sorted(names1[y] - names2[y]) for y in YEARS},
        "new_regions_2022_present": {y: sorted(n for n in names1[y] | names2[y] if re.search(r"Донецк|Луганск|Запорож|Херсон", n)) for y in YEARS},
        "fd_changes": sorted({(n, s1[2019]["subjects"][n]["fd"], s1[y]["subjects"][n]["fd"], y) for y in YEARS for n in base & names1[y]
                              if s1[y]["subjects"][n]["fd"] != s1[2019]["subjects"][n]["fd"]}),
    }
    keys1 = ["stock_start", "generated", "processed", "utilised", "neutralised", "tko_to_regop", "placed_storage", "placed_burial", "stock_end"]
    for y in YEARS:
        sub, tot = s1[y]["subjects"], s1[y]["total"]
        out["section1"][y] = {"layout_columns": s1[y]["layout"], "n": len(sub),
                              "sum_of_subjects": {k: ssum(sub, k) for k in keys1},
                              "total_row": {k: (tot or {}).get(k) for k in keys1},
                              "rel_diff_total_vs_sum": {k: (ssum(sub, k) / tot[k] - 1) if tot and tot.get(k) else None for k in keys1}}
    for y in YEARS:
        sub, tot = s2[y]["subjects"], s2[y]["total"]
        ks = list(s2[y]["columns"])
        res = []
        for nm, r in sub.items():
            if all(r.get(k) is not None for k in ("stock_start", "generated", "burial", "stock_end", "utilisation", "neutralisation")):
                res.append(r["stock_end"] - (r["stock_start"] + r["generated"] - r["burial"] - r["utilisation"] - r["neutralisation"]))
        closes = sum(1 for x in res if abs(x) <= 1)
        out["section2"][y] = {"columns": s2[y]["columns"], "n": len(sub), "notes": s2[y]["notes"],
                              "sum_of_subjects": {k: ssum(sub, k) for k in ks}, "total_row_raw": (tot or {}).get("_raw"),
                              "total_row": {k: (tot or {}).get(k) for k in ks},
                              "identity_end_eq_start_plus_gen_minus_burial_util_neutr": {"tested": len(res), "closes_within_1t": closes},
                              "processing_gt_generated": sum(1 for r in sub.values() if (r.get("processing") or 0) > (r.get("generated") or 0) * 1.001),
                              "burial_gt_generated": sum(1 for r in sub.values() if (r.get("burial") or 0) > (r.get("generated") or 0) * 1.001)}
    # 2021 → 2022 shift of «storage» into «burial» (section 1), by subject
    a, b = s1[2021]["subjects"], s1[2022]["subjects"]
    rows = []
    for n in sorted(set(a) & set(b)):
        st21, st22 = a[n].get("placed_storage") or 0, b[n].get("placed_storage") or 0
        bu21, bu22 = a[n].get("placed_burial") or 0, b[n].get("placed_burial") or 0
        ss22, se22 = b[n].get("stock_start") or 0, b[n].get("stock_end") or 0
        rows.append({"subject": n, "storage_21": st21, "storage_22": st22, "burial_21": bu21, "burial_22": bu22,
                     "stock_start_22": ss22, "stock_end_22": se22, "burial_22_gt_stock_start_half": bu22 > 0.5 * ss22 > 0})
    big = [r for r in rows if r["burial_22_gt_stock_start_half"]]
    out["shift_2022"] = {
        "rf_storage": {y: out["section1"][y]["sum_of_subjects"]["placed_storage"] for y in YEARS},
        "rf_burial": {y: out["section1"][y]["sum_of_subjects"]["placed_burial"] for y in YEARS},
        "rf_stock_end": {y: out["section1"][y]["sum_of_subjects"]["stock_end"] for y in YEARS},
        "subjects_with_burial_22_over_half_of_stock_start": [r["subject"] for r in big],
        "top_burial_jump": sorted(rows, key=lambda r: -(r["burial_22"] - r["burial_21"]))[:12],
    }
    # section 1 vs section 2 (never summed): ТКО transferred to the regional operator (s1) vs ТКО generated (s2)
    cmp = {}
    for y in YEARS:
        x1, x2 = s1[y]["subjects"], s2[y]["subjects"]
        common = set(x1) & set(x2)
        cmp[y] = {"common_subjects": len(common),
                  "s1_tko_to_regop": sum(x1[n].get("tko_to_regop") or 0 for n in common),
                  "s2_generated": sum(x2[n].get("generated") or 0 for n in common),
                  "s1_generated_all_waste": sum(x1[n].get("generated") or 0 for n in common),
                  "primorye": {"s1_tko_to_regop": x1.get("Приморский край", {}).get("tko_to_regop"), "s2": x2.get("Приморский край")}}
    out["s1_vs_s2"] = cmp
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1, default=lambda o: list(o) if isinstance(o, (set, tuple)) else str(o))


if __name__ == "__main__":
    main()
