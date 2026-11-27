"""waste: profile of the local historical data (read-only), stdlib only.

Usage:
    python -I -X utf8 _diagnostics/waste/data_profile.py waste > _diagnostics/waste/data_profile.json

Aggregates and checks only. Company names are counted, not listed; individual entrepreneurs (ИП) are only counted;
document author metadata is reported as present/absent, never printed.
"""
import csv
import io
import json
import os
import re
import statistics
import sys
import zipfile
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import read_xls, read_xlsx  # noqa: E402


def num(s):
    if s is None:
        return None
    s = str(s).strip().replace(" ", "").replace(" ", "")
    if s == "":
        return None
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def q(v):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    return {"n": len(v), "min": v[0], "p50": statistics.median(v), "max": v[-1], "sum": round(sum(v), 3)}


def decimals(s):
    s = str(s or "")
    return len(s.split(",")[1]) if "," in s else 0


def main(src):
    out = {}
    # data.csv — waste by locality × FKKO × month
    d = rows(os.path.join(src, "data.csv"))
    loc = Counter(r["NumLocality"] for r in d)
    fk = Counter(r["FKKO"].strip() for r in d)
    dates = Counter(r["StatDate"] for r in d)
    combos = Counter((r["NumLocality"], r["FKKO"].strip(), r["StatDate"]) for r in d)
    w = [num(r["Weight"]) for r in d]
    vol = [num(r["Volume"]) for r in d]
    dens = [a / b for a, b in zip(w, vol) if a and b]
    per_lf = Counter((r["NumLocality"], r["FKKO"].strip()) for r in d)
    out["data.csv"] = {
        "rows": len(d), "localities": len(loc), "fkko_codes": len(fk), "dates": sorted(dates), "n_dates": len(dates),
        "duplicate_keys": sum(1 for v in combos.values() if v > 1),
        "rows_per_locality_fkko": dict(Counter(per_lf.values())),
        "weight": q(w), "volume": q(vol), "zero_weight": sum(1 for x in w if x == 0), "missing_weight": sum(1 for x in w if x is None),
        "density_weight_over_volume": q(dens),
        "decimal_places_weight": dict(Counter(decimals(r["Weight"]) for r in d).most_common(3)),
        "fkko_with_leading_space": sum(1 for r in d if r["FKKO"] != r["FKKO"].strip()),
        "fkko_not_in_category": None,
    }
    cat = rows(os.path.join(src, "Category.csv"))
    codes = Counter(r["CodeFKKO"].strip() for r in cat)
    out["data.csv"]["fkko_not_in_category"] = sum(1 for c in fk if c not in codes)
    out["Category.csv"] = {"rows": len(cat), "unique_codes": len(codes), "duplicate_codes": sum(1 for v in codes.values() if v > 1),
                           "hazard_classes": dict(Counter(r["HazardClass"].strip() for r in cat).most_common()),
                           "code_format_ok": sum(1 for c in codes if re.fullmatch(r"\d \d{2} \d{3} \d{2} \d{2} \d", c)),
                           "codes_used_in_data": sum(1 for c in codes if c in fk)}
    # EstimatedLocalWaste.csv — municipalities
    e = rows(os.path.join(src, "EstimatedLocalWaste.csv"))
    est = []
    for r in e:
        pop, ew = num(r["pop2015"]), num(r["EstimatedWaste"])
        est.append({"pop": pop, "est": ew, "w2015": num(r["waste2015"]), "proj": num(r["ProjectPower"]), "fact": num(r["FactPower"]),
                    "defb": num(r["DeficitPowerBurial"]), "defp": num(r["DeficitPowerProcessing"])})
    ratio = [x["est"] / x["pop"] for x in est if x["pop"] and x["est"]]
    ratio2 = [x["w2015"] * 1000 / x["pop"] for x in est if x["pop"] and x["w2015"]]
    out["EstimatedLocalWaste.csv"] = {
        "rows": len(e), "columns": list(e[0].keys()), "pop2015": q([x["pop"] for x in est]), "EstimatedWaste": q([x["est"] for x in est]),
        "waste2015": q([x["w2015"] for x in est]), "EstimatedWaste_per_capita": q(ratio), "waste2015x1000_per_capita": q(ratio2),
        "ProjectPower": q([x["proj"] for x in est]), "FactPower": q([x["fact"] for x in est]),
        "deficit_burial_nonzero": sum(1 for x in est if x["defb"]), "deficit_processing_nonzero": sum(1 for x in est if x["defp"]),
        "deficit_processing_eq_estimated": sum(1 for x in est if x["defp"] is not None and x["est"] and abs(x["defp"] - x["est"]) < 0.01),
        "norm_text_examples": len({r["Norm"] for r in e}),
        "district_names": [r["LocalityName"] for r in e][:40]}
    # dumps
    du = rows(os.path.join(src, "dumps.csv"))
    coords = Counter((r["latitude"], r["longitude"]) for r in du)
    names = Counter((r["DumpName"].strip().lower(), r["DumpLocFull"].strip().lower()) for r in du)
    out["dumps.csv"] = {"rows": len(du), "unique_ids": len({r["NumDump"] for r in du}), "area_ha": q([num(r["AreaGA"]) for r in du]),
                        "regions": len({r["DumpRegion"] for r in du}), "same_coordinates_groups": sum(1 for v in coords.values() if v > 1),
                        "rows_in_same_coordinates": sum(v for v in coords.values() if v > 1),
                        "same_name_and_place_groups": sum(1 for v in names.values() if v > 1),
                        "missing_coordinates": sum(1 for r in du if not r["latitude"] or not r["longitude"]),
                        "missing_area": sum(1 for r in du if num(r["AreaGA"]) is None)}
    # facilities
    fa = rows(os.path.join(src, "facilities.csv"))
    rec_cols = ["Металлолом", "Отработанные аккумуляторы", "Полимерные отходы", "Резина", "Стеклобой и стеклотара"]
    out["facilities.csv"] = {"rows": len(fa), "with_coordinates": sum(1 for r in fa if r["Latitude"] and r["Longitude"]),
                             "service_types": dict(Counter(t.strip().lower() for r in fa for t in r["Type"].split(";") if t.strip()).most_common()),
                             "individual_entrepreneurs": sum(1 for r in fa if re.search(r"\bИП\b|индивидуальный предприниматель", r["FactoryName"], re.I)),
                             "legal_entities": sum(1 for r in fa if re.search(r"ООО|АО|ОАО|ЗАО|ПАО|МУП|ГУП|КГУП|МКУ", r["FactoryName"])),
                             "price_cells_filled": {c: sum(1 for r in fa if num(r[c]) is not None) for c in rec_cols},
                             "price_values": {c: q([num(r[c]) for r in fa]) for c in rec_cols},
                             "decimal_places_prices": dict(Counter(decimals(r[c]) for r in fa for c in rec_cols if r[c]).most_common(3))}
    # Pop
    po = rows(os.path.join(src, "Pop.csv"))
    out["Pop.csv"] = {"rows": len(po), "columns": list(po[0].keys()), "type_mo": dict(Counter(r["TypeMO"] for r in po)),
                      "districts": len({r["District"] for r in po}), "pop2010_sum": sum(num(r["pop2010"]) or 0 for r in po),
                      "missing_pop2010": sum(1 for r in po if num(r["pop2010"]) is None), "with_coordinates": sum(1 for r in po if r["latitude"] and r["longitude"])}
    no = rows(os.path.join(src, "Norm.csv"))
    out["Norm.csv"] = {"rows": len(no), "municipalities": len({r["NameLocality"] for r in no}),
                       "units_mentioned": sorted({u for r in no for u in re.findall(r"м3|кг|т\b|тонн", r["Norm"])})}
    # 305 bank xls and hackathon xlsx: structure only
    names305, cells = read_xls(os.path.join(src, "305bank_dannyh_ob_othodah.xls"))
    head = {}
    for (s, r, c), v in cells.items():
        if s == 0 and r < 6:
            head.setdefault(r, {})[c] = str(v)[:60]
    out["305bank_dannyh_ob_othodah.xls"] = {"sheets": names305, "cells": len(cells), "rows_sheet0": len({r for (s, r, c) in cells if s == 0}),
                                            "header_rows": {k: dict(sorted(v.items())[:8]) for k, v in sorted(head.items())}}
    sh = read_xlsx(os.path.join(src, "данные для загрузки ЦП 13 58 08 06 2019.xlsx"))
    sheets = sh[0] if isinstance(sh, tuple) else sh
    out["данные для загрузки ЦП.xlsx"] = {n: {"rows": len(rs), "header": dict(list(rs[0][1].items())[:10]) if rs else {}} for n, rs in sheets.items()}
    # PDF: size, pages, author field presence (value not printed)
    raw = open(os.path.join(src, "Территориальная схема по обращению с отходами  2019для публикации.pdf"), "rb").read()
    out["territorial_scheme.pdf"] = {"bytes": len(raw), "pages_approx": len(re.findall(rb"/Type\s*/Page[^s]", raw)),
                                     "has_author_field": b"/Author" in raw, "pdf_version": raw[:8].decode("latin-1")}
    out["data222.csv"] = {"note": "pivot export (HazardClass × count), not a source", "rows": len(open(os.path.join(src, "data222.csv"), encoding="utf-8-sig").read().splitlines()) - 1}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1, default=str)


if __name__ == "__main__":
    main(sys.argv[1])
