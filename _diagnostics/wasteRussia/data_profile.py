"""wasteRussia: profile of the local data files (read-only, stdlib). Names of companies are not printed except partner
brand labels that are column values of the catalogue (Вкусвилл, Шоколадница, Муниципалитет); street addresses are not
printed; author metadata of documents — presence only.

Usage:
    python -X utf8 _diagnostics/wasteRussia/data_profile.py > _diagnostics/wasteRussia/data_profile.json

Output: per file — rows, columns, duplicates, coverage of the 85 subjects, coordinate validity (inside Russia,
lat/long swapped, distance of «Москва» rows from Moscow), categories, contacts, simulation signs; relation to waste/.
"""
import csv
import hashlib
import io
import json
import math
import re
import statistics
import sys
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "wasteRussia"
REF = ROOT / "src" / "common" / "reference" / "regions_ru_v2026-11.csv"
MOSCOW = (55.7558, 37.6173)


def f(x):
    try:
        return float(str(x).replace(",", ".").replace(" ", "").strip())
    except (TypeError, ValueError):
        return None


def rows(name, header=True):
    with (SRC / name).open(encoding="utf-8-sig", errors="replace", newline="") as fh:
        r = list(csv.reader(fh))
    return (r[0], r[1:]) if header else (None, r)


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def in_russia(lat, lon):
    return lat is not None and lon is not None and 41 <= lat <= 82 and (19 <= lon <= 180 or -180 <= lon <= -168)


def subjects():
    with REF.open(encoding="utf-8") as fh:
        return [r["name_ru"] for r in csv.DictReader(fh)]


def norm(s):
    return re.sub(r"[^а-яёa-z0-9]", "", str(s).lower().replace("ё", "е"))


def region_match(names, ref):
    nref = {norm(x): x for x in ref}
    got = set()
    for n in names:
        k = norm(n)
        if k in nref:
            got.add(nref[k])
            continue
        hit = [v for kk, v in nref.items() if kk[:8] and (kk[:8] in k or k[:8] in kk)]
        if len(hit) == 1:
            got.add(hit[0])
    return got


def points_profile(name, ref):
    hdr, data = rows(name)
    ix = {h: i for i, h in enumerate(hdr)}
    g = lambda r, k: r[ix[k]] if k in ix and ix[k] < len(r) else ""  # noqa: E731
    lat = [f(g(r, "Lat")) for r in data]
    lon = [f(g(r, "Long")) for r in data]
    ok = [in_russia(a, b) for a, b in zip(lat, lon)]
    swapped = [in_russia(b, a) and not in_russia(a, b) for a, b in zip(lat, lon)]
    keys = Counter((g(r, "City").strip(), g(r, "Street").strip()) for r in data)
    coords = Counter((a, b) for a, b in zip(lat, lon))
    msk = [km((a, b), MOSCOW) for a, b, r in zip(lat, lon, data) if g(r, "City").strip() == "Москва" and a and b]
    mats = Counter(m.strip() for r in data for m in g(r, "Materials").split(";") if m.strip())
    reg = [g(r, "Region") for r in data if g(r, "Region")]
    txt = " ".join(" ".join(r) for r in data)
    return {
        "rows": len(data), "columns": hdr,
        "duplicate_city_street": sum(c - 1 for c in keys.values() if c > 1),
        "duplicate_coordinates": sum(c - 1 for c in coords.values() if c > 1),
        "coords_parsed": sum(1 for a, b in zip(lat, lon) if a is not None and b is not None),
        "coords_inside_russia_bbox": sum(ok), "coords_swapped_lat_lon": sum(swapped),
        "moscow_rows": len(msk), "moscow_rows_within_30km": sum(1 for d in msk if d <= 30),
        "moscow_median_km_from_centre": round(statistics.median(msk), 1) if msk else None,
        "cities": len({g(r, "City") for r in data}), "regions_column_present": "Region" in ix,
        "regions_matched_of_85": len(region_match(set(reg), ref)) if reg else None,
        "partner": dict(Counter(g(r, "Partner") for r in data)) if "Partner" in ix else None,
        "bonus": dict(Counter(g(r, "Bonus") for r in data).most_common(5)) if "Bonus" in ix else None,
        "materials": dict(mats.most_common()),
        "notes_examples_kinds": dict(Counter(re.sub(r"\d+", "#", g(r, "Note1"))[:30] for r in data).most_common(6)) if "Note1" in ix else None,
        "contacts": {"phones": len(re.findall(r"\+?7[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}", txt)),
                     "emails": len(re.findall(r"[\w.-]+@[\w-]+\.\w+", txt)), "urls": len(re.findall(r"https?://", txt))},
    }


def main():
    ref = subjects()
    out = {"files": {}, "same_as_waste": {}, "unused_by_model": []}
    for p in sorted(SRC.iterdir()):
        w = ROOT / "waste" / p.name
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        out["files"][p.name] = {"bytes": p.stat().st_size, "sha256": sha}
        if w.exists():
            out["same_as_waste"][p.name] = hashlib.sha256(w.read_bytes()).hexdigest() == sha
    # simulated monthly waste by region and ФККО
    hdr, data = rows("data.csv")
    ix = {h: i for i, h in enumerate(hdr)}
    reg = Counter(r[ix["NumLocality"]] for r in data)
    fk = Counter(r[ix["FKKO"]].strip() for r in data)
    dates = Counter(r[ix["StatDate"]] for r in data)
    w = [f(r[ix["Weight"]]) for r in data]
    pop = {r[ix["NumLocality"]]: f(r[ix["pop"]]) for r in data}
    dec = [len(r[ix["Weight"]].split(",")[1]) if "," in r[ix["Weight"]] else 0 for r in data]
    per_cap = {}
    for r, x in zip(data, w):
        per_cap.setdefault((r[ix["FKKO"]].strip(), r[ix["StatDate"]]), []).append(x / pop[r[ix["NumLocality"]]] if x and pop.get(r[ix["NumLocality"]]) else None)
    cv = [statistics.pstdev(v) / statistics.mean(v) for v in per_cap.values() if len(v) > 5 and all(v) and statistics.mean(v)]
    gen = zipfile.ZipFile(SRC / "gen_data.xlsx").read("xl/sharedStrings.xml").decode("utf-8")
    out["data_csv"] = {"rows": len(data), "columns": hdr, "regions": len(reg), "region_codes": sorted(reg, key=lambda x: int(x)),
                       "fkko_codes": len(fk), "months": sorted(dates), "rows_per_region": dict(Counter(reg.values())),
                       "weight_sum": round(sum(x for x in w if x), 1), "weight_decimals_median": statistics.median(dec),
                       "per_capita_cv_across_regions_median": round(statistics.median(cv), 4) if cv else None,
                       "units": "не указаны (Weight, Volume)", "generator_file": "gen_data.xlsx (коды регионов%население, коды ФККО, даты)",
                       "generator_pairs_in_shared_strings": len(re.findall(r"\d+%\d+", gen))}
    # recycling facilities (national)
    hdr, data = rows("facilities.csv")
    ix = {h: i for i, h in enumerate(hdr)}
    names = [r[ix["FactoryName"]] for r in data]
    pat = [re.fullmatch(r"Перерабатывающий завод г\.\s?.+ \(\d+\)", n.strip()) is not None for n in names]
    loc_reg = [r[ix["FactoryLoc"]].split(",")[0].strip() for r in data]
    lat = [f(r[ix["Latitude"]]) for r in data]
    lon = [f(r[ix["Longitude"]]) for r in data]
    price_cols = hdr[ix["Type"] + 1:]
    prices = {c: [f(r[ix[c]]) for r in data if f(r[ix[c]])] for c in price_cols}
    wf = {r[1].strip() for r in rows("../waste/facilities.csv")[1]}
    out["facilities_csv"] = {"rows": len(data), "columns": hdr, "generic_name_pattern": sum(pat),
                             "names_also_in_waste_facilities": len(set(n.strip() for n in names) & wf),
                             "regions_matched_of_85": len(region_match(set(loc_reg), ref)),
                             "coords_inside_russia_bbox": sum(in_russia(a, b) for a, b in zip(lat, lon)),
                             "duplicate_coordinates": sum(c - 1 for c in Counter(zip(lat, lon)).values() if c > 1),
                             "service_types": dict(Counter(t.strip() for r in data for t in r[ix["Type"]].split(";") if t.strip())),
                             "prices": {c: {"n": len(v), "min": min(v), "max": max(v), "decimals_max": max(len(str(x).split(".")[1]) if "." in str(x) else 0 for x in v)} for c, v in prices.items() if v},
                             "price_units": "не указаны"}
    # recycling collection points
    out["points"] = {n: points_profile(n, ref) for n in ("vkusvill.csv", "containers.csv", "shoko.csv")}
    for n in ("vkusvill4.csv",):
        out["points"][n] = points_profile(n, ref)
    _, c2 = rows("containers2.csv", header=False)
    out["containers2_csv"] = {"rows": len(c2), "header": False, "fields": max(len(r) for r in c2),
                              "coords_inside_russia_bbox": sum(in_russia(f(r[1]), f(r[2])) for r in c2 if len(r) > 2)}
    hdr, c4 = rows("containers4.csv")
    out["containers4_csv"] = {"rows": len(c4), "columns": hdr, "regions_matched_of_85": len(region_match({r[0] for r in c4}, ref)),
                              "distinct_regions": len({r[0] for r in c4}),
                              "coords_inside_russia_bbox": sum(in_russia(f(r[2]), f(r[3])) for r in c4),
                              "duplicate_address": sum(c - 1 for c in Counter(r[1] for r in c4).values() if c > 1),
                              "duplicate_coordinates": sum(c - 1 for c in Counter((r[2], r[3]) for r in c4).values() if c > 1),
                              "address_granularity": dict(Counter("улица/дом" if re.search(r"\b(ул|пр-кт|пер|ш|б-р|пл|д)\b", r[1]) else "населённый пункт/район" for r in c4)),
                              "source": "не указан в файлах и модели"}
    _, v2 = rows("vkusvill2.csv", header=False)
    out["vkusvill2_csv"] = {"rows": len(v2), "header": False, "note": "числовые идентификаторы и координаты без названий"}
    out["unused_by_model"] = ["containers2.csv", "containers4.csv", "vkusvill2.csv", "vkusvill4.csv", "facilities2.ods", "gen_data.xlsx (генератор)", "Pop.csv", "Norm.csv/xls"]
    meta = {}
    for n in ("gen_data.xlsx",):
        core = zipfile.ZipFile(SRC / n).read("docProps/core.xml").decode("utf-8")
        meta[n] = {"creator_present": "<dc:creator>" in core and "<dc:creator></dc:creator>" not in core,
                   "created": (re.search(r"<dcterms:created[^>]*>([^<]+)<", core) or [None, None])[1]}
    try:
        z = zipfile.ZipFile(SRC / "facilities2.ods")
        meta["facilities2.ods"] = {"meta_present": "meta.xml" in z.namelist()}
    except zipfile.BadZipFile:
        pass
    out["document_metadata"] = meta
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
