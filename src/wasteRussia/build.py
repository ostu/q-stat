"""Build the browser data of «Отходы России: региональная статистика и инфраструктура переработки» (Stage 16).

    python -m src.common.rpn.registry        # verify the 21 Rosprirodnadzor files against src/common/rpn/lock.json
    python -m src.wasteRussia.osm_fetch      # once: OpenStreetMap snapshot (data/raw/osm, lock src/wasteRussia/osm_lock.json)
    python -m src.wasteRussia.build

Outputs web/reports/wasteRussia/data/{meta,s1,s2,fkko,osm,manifest}.json. Sources: Rosprirodnadzor 2-ТП (отходы) sections I
and II by subjects and section I by ФККО types (shared layer src/common/rpn), OpenStreetMap (ODbL), official population
only when imported and validated (src/wasteRussia/population.py). No data of the 2019 prototype (simulated statistics,
«factories», prices, partner catalogue) is read.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

from src.common.jsonio import write_json
from src.common.rpn import checks as C, forms as F, parse as P, registry as R, subjects as S
from src.wasteRussia import population as POP

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "wasteRussia" / "data"
GEO = ROOT / "web" / "assets" / "geo" / "ru-regions-ne10m.json"
OSM_LOCK = Path(__file__).with_name("osm_lock.json")
YEARS = list(R.YEARS)
S1_KEYS = ["stock_start", "generated", "received_total", "processed", "utilised", "recycled", "neutralised", "tko_to_regop",
           "transfers", "placed_storage", "placed_burial", "stock_end"]
FINAL = ["utilised", "neutralised", "placed_storage", "placed_burial"]      # final handling methods (no transfers, no processing)
NEVER_READ = ["wasteRussia/data.csv", "wasteRussia/gen_data.xlsx", "wasteRussia/facilities.csv", "wasteRussia/facilities2.ods",
              "wasteRussia/vkusvill*.csv", "wasteRussia/shoko.csv", "wasteRussia/containers*.csv", "wasteRussia/*.jpg", "wasteRussia/ЛОГО.png",
              "wasteRussia/Команда Путёвка.pdf"]
BLOCK_FALLBACK = {"6": "ОТХОДЫ ОБЕСПЕЧЕНИЯ ЭЛЕКТРОЭНЕРГИЕЙ, ГАЗОМ И ПАРОМ"}   # block name absent in the files; ФККО (приказ № 242)


def subjects_order():
    ref = S.reference()
    ids = sorted(S.comparable_ids(), key=lambda u: ref[u]["name_ru"])
    return ids, [{"id": u, "ru": ref[u]["name_ru"], "en": ref[u]["name_en"].replace(" (source unit)", ""), "fd": ref[u]["federal_district"],
                  "fd_en": ref[u]["federal_district_en"]} for u in ids]


def concentration(values: dict) -> dict:
    v = sorted(((x, u) for u, x in values.items() if x), reverse=True)
    tot = sum(x for x, _ in v)
    shares = [x / tot for x, _ in v]
    cum, acc = [], 0.0
    for s in shares:
        acc += s
        cum.append(acc)
    return {"total": tot, "order": [u for _, u in v], "shares": shares, "cum": cum, "top1": cum[0], "top5": cum[4], "top10": cum[9],
            "hhi": sum(s * s for s in shares), "n_for_half": next(i + 1 for i, c in enumerate(cum) if c >= 0.5),
            "n_for_90": next(i + 1 for i, c in enumerate(cum) if c >= 0.9)}


def section1(ids):
    out = {"metrics": {k: {} for k in S1_KEYS}, "total_source": {}, "residual": {}, "continuity": {}, "concentration": {},
           "final_methods": {}, "layout": {}, "check_total_vs_sum": {}}
    for y in YEARS:
        d = P.section1(y)
        out["layout"][y] = d["layout"]
        for k in S1_KEYS:
            if k == "transfers":
                out["metrics"][k][y] = [sum(d["subjects"][u].get(t) or 0 for t in F.TRANSFERS) for u in ids]
            else:
                out["metrics"][k][y] = [d["subjects"][u].get(k) for u in ids]
        tot = d["total"]
        out["total_source"][y] = {k: (sum(tot.get(t) or 0 for t in F.TRANSFERS) if k == "transfers" else tot.get(k)) for k in S1_KEYS}
        res = C.section1_identity(y)
        out["residual"][y] = [res[u] for u in ids]
        out["check_total_vs_sum"][y] = C.section1_total_vs_sum(y)
        out["concentration"][y] = concentration({u: d["subjects"][u]["generated"] for u in ids})
        fm = {k: sum(d["subjects"][u].get(k) or 0 for u in ids) for k in FINAL}
        out["final_methods"][y] = {"rf": fm, "by_subject": {k: [d["subjects"][u].get(k) or 0 for u in ids] for k in FINAL}}
        if y < YEARS[-1]:
            cont = C.section1_continuity(y)
            out["continuity"][y] = [cont.get(u) for u in ids]
    return out


def section2(ids):
    out = {"columns": {}, "metrics": {}, "total_source": {}, "total_source_raw": {}, "sum_subjects": {}, "rel_sum_vs_total": {},
           "missing": {}, "notes": {}, "unit_stated": {}, "identity_closes": {}, "share_burial": {}, "share_processing": {}}
    for y in YEARS:
        d = P.section2(y)
        out["columns"][y] = d["columns"]
        out["metrics"][y] = {k: [d["subjects"][u].get(k) for u in ids] for k in d["columns"]}
        out["total_source"][y], out["total_source_raw"][y] = d["total_source"], d["total_source_raw"]
        out["sum_subjects"][y] = {k: sum(x for x in out["metrics"][y][k] if x is not None) for k in d["columns"]}
        out["rel_sum_vs_total"][y] = C.section2_total_vs_sum(y)
        out["missing"][y], out["notes"][y], out["unit_stated"][y] = d["missing"], d["notes"], d["unit_stated"]
        idn = C.section2_identity(y)
        out["identity_closes"][y] = {"tested": len(idn), "within_1t": sum(1 for v in idn.values() if abs(v) <= 1)}
        g = out["metrics"][y]["generated"]
        if "burial" in d["columns"]:
            out["share_burial"][y] = [(b / x if b is not None and x else None) for b, x in zip(out["metrics"][y]["burial"], g)]
        out["share_processing"][y] = [(b / x if b is not None and x else None) for b, x in zip(out["metrics"][y]["processing"], g)]
    return out


def fkko():
    names = {}
    for y in YEARS:
        for r in P.fkko(y)["rows"]:
            c = r["code"]
            if c[1:] == "0" * 10:
                names.setdefault(c[0], r["name"])
            elif c[3:] == "0" * 8:
                names.setdefault(c[:3], r["name"])
    for b, n in BLOCK_FALLBACK.items():
        names.setdefault(b, n)
    out = {"years": {}, "names": {}, "check_total_vs_sum": {}}
    for y in YEARS:
        d = P.fkko(y)
        by_code = defaultdict(lambda: {"generated": 0.0, "stock_start": 0.0, "utilised": 0.0, "rows": 0, "name": "", "classes": set()})
        block, typ, cls = Counter(), Counter(), Counter()
        for r in d["rows"]:
            g = r["generated"] or 0
            e = by_code[r["code"]]
            e["generated"] += g
            e["stock_start"] += r["stock_start"] or 0
            e["utilised"] += r["utilised"] or 0
            e["rows"] += 1
            e["name"] = e["name"] or r["name"]
            e["classes"].add(r["hazard_class"])
            block[r["code"][0]] += g
            typ[r["code"][:3]] += g
            cls[str(r["hazard_class"]) if r["hazard_class"] else "na"] += g
        tot = d["total"]["generated"]
        codes = sorted(((v["generated"], c) for c, v in by_code.items()), reverse=True)
        specific = [(g, c) for g, c in codes if not c.endswith("00000")]
        acc, cum = 0.0, []
        for g, _ in specific[:50]:
            acc += g
            cum.append(acc / tot)
        out["years"][y] = {
            "total_source": {k: d["total"].get(k) for k in ("stock_start", "generated", "utilised", "neutralised", "placed_burial", "stock_end")},
            "rows": len(d["rows"]), "codes": len(by_code), "repeated_rows": len(d["rows"]) - len(by_code),
            "group_code_rows": sum(1 for r in d["rows"] if r["group_code"]), "class_source": d["class_source"],
            "block": dict(block), "type": dict(typ), "hazard_class": dict(cls),
            "top": [{"code": c, "name": by_code[c]["name"], "generated": g, "stock_start": by_code[c]["stock_start"],
                     "utilised": by_code[c]["utilised"], "classes": sorted(x for x in by_code[c]["classes"] if x)} for g, c in specific[:25]],
            "top_cum_share": cum, "codes_with_generation": sum(1 for g, _ in codes if g > 0)}
        out["check_total_vs_sum"][y] = C.fkko_total_vs_sum(y)
        for k in list(block) + list(typ):
            if k in names:
                out["names"][k] = names[k]
    last = out["years"][YEARS[-1]]["top"][:10]
    out["top_dynamics"] = {t["code"]: [next((x["generated"] for x in out["years"][y]["top"] if x["code"] == t["code"]), None) for y in YEARS] for t in last}
    out["top_dynamics_note"] = "None — код не входит в топ-25 года (значение не показывается, а не равно нулю)"
    return out


# ------------------------------------------------------------------ OpenStreetMap
MATERIALS = ["paper", "cardboard", "plastic", "plastic_bottles", "plastic_packaging", "glass", "glass_bottles", "cans", "metal", "scrap_metal",
             "aluminium", "batteries", "clothes", "shoes", "electrical_appliances", "small_appliances", "low_energy_bulbs", "beverage_cartons",
             "tyres", "wood", "green_waste", "organic", "pet"]


def _rings(geom):
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    return [p for p in polys]


def _inside(pt, poly):
    x, y = pt
    inside = False
    for ring in poly[:1] + poly[1:]:
        n = len(ring)
        j = n - 1
        for i in range(n):
            xi, yi = ring[i]
            xj, yj = ring[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
                inside = not inside
            j = i
    return inside


def _km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[1], a[0], b[1], b[0]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1.0, h)))


def osm(ids):
    if not OSM_LOCK.exists():
        return {"status": "absent"}
    lock = json.loads(OSM_LOCK.read_text(encoding="utf-8"))
    p = ROOT / lock.get("path", "-")
    if lock.get("status") != "ok" or not p.exists() or hashlib.sha256(p.read_bytes()).hexdigest() != lock["sha256"]:
        return {"status": "unavailable", "reason": lock.get("last_error") or "file missing or SHA-256 differs"}
    els = json.loads(p.read_text(encoding="utf-8"))["elements"]
    geo = json.loads(GEO.read_text(encoding="utf-8"))["features"]
    polys = [(f["properties"]["unit"], poly, [min(c[0] for c in poly[0]), min(c[1] for c in poly[0]), max(c[0] for c in poly[0]), max(c[1] for c in poly[0])])
             for f in geo for poly in _rings(f["geometry"])]
    seen, objs = set(), []
    for e in els:
        k = (e["type"], e["id"])
        if k in seen:
            continue
        seen.add(k)
        lat, lon = (e["lat"], e["lon"]) if e["type"] == "node" else ((e.get("center") or {}).get("lat"), (e.get("center") or {}).get("lon"))
        if lat is None:
            continue
        t = e.get("tags", {})
        rt = t.get("recycling_type", "")
        cat = "container" if rt == "container" else "centre" if rt == "centre" else "other" if rt else "unspecified"
        mats = sorted(m for m in MATERIALS if t.get(f"recycling:{m}") == "yes")
        objs.append({"el": e["type"], "lat": lat, "lon": lon, "cat": cat, "mats": mats, "name": bool(t.get("name")),
                     "operator": bool(t.get("operator")), "hours": bool(t.get("opening_hours")), "any_material": any(k.startswith("recycling:") for k in t)})
    # de-duplication: (1) a node within 25 m of a way/relation centre of the same category → one object (the area is kept);
    # (2) nodes with identical coordinates (1e-6°) and identical category and materials → one object
    dropped = Counter()
    areas = [o for o in objs if o["el"] != "node"]
    grid = defaultdict(list)
    for a in areas:
        grid[(round(a["lat"], 2), round(a["lon"], 2))].append(a)
    keep = []
    for o in objs:
        if o["el"] == "node":
            near = [a for dx in (-0.01, 0, 0.01) for dy in (-0.01, 0, 0.01) for a in grid.get((round(o["lat"] + dx, 2), round(o["lon"] + dy, 2)), [])]
            if any(a["cat"] == o["cat"] and _km((o["lon"], o["lat"]), (a["lon"], a["lat"])) <= 0.025 for a in near):
                dropped["node_inside_area"] += 1
                continue
        keep.append(o)
    uniq, sig = [], set()
    for o in keep:
        s = (round(o["lat"], 6), round(o["lon"], 6), o["cat"], tuple(o["mats"]))
        if o["el"] == "node" and s in sig:
            dropped["identical_node"] += 1
            continue
        sig.add(s)
        uniq.append(o)
    idx = {u: i for i, u in enumerate(ids)}
    assigned = Counter()
    for o in uniq:
        pt = (o["lon"], o["lat"])
        hit = next((u for u, poly, bb in polys if bb[0] <= pt[0] <= bb[2] and bb[1] <= pt[1] <= bb[3] and _inside(pt, poly)), None)
        how = "inside"
        if hit is None:                                                  # simplified coastlines: nearest vertex within 15 km
            best = min(((min(_km(pt, c) for c in poly[0][::3]), u) for u, poly, bb in polys
                        if bb[0] - 0.5 <= pt[0] <= bb[2] + 0.5 and bb[1] - 0.5 <= pt[1] <= bb[3] + 0.5), default=(None, None))
            hit, how = (best[1], "nearest_15km") if best[0] is not None and best[0] <= 15 else (None, "outside_85")
        o["subj"] = idx.get(hit)
        assigned[how] += 1
    inside = [o for o in uniq if o["subj"] is not None]
    by_subj = {c: [0] * len(ids) for c in ("container", "centre", "other", "unspecified")}
    for o in inside:
        by_subj[o["cat"]][o["subj"]] += 1
    mats = Counter(m for o in inside for m in o["mats"])
    n = len(inside)
    return {"status": "ok", "lock": {k: lock[k] for k in ("endpoint", "osm_base_timestamp", "retrieved", "sha256", "bytes", "elements", "licence", "query")},
            "elements_raw": len(els), "elements_by_type": dict(Counter(e["type"] for e in els)), "objects_after_dedup": len(uniq),
            "dropped": dict(dropped), "assignment": dict(assigned), "objects_in_85": n,
            "categories": dict(Counter(o["cat"] for o in inside)), "materials": dict(mats.most_common()),
            "completeness": {"any_material": sum(o["any_material"] for o in inside) / n, "name": sum(o["name"] for o in inside) / n,
                             "operator": sum(o["operator"] for o in inside) / n, "opening_hours": sum(o["hours"] for o in inside) / n,
                             "recycling_type": sum(o["cat"] != "unspecified" for o in inside) / n},
            "by_subject": by_subj, "materials_list": MATERIALS,
            "points": [[round(o["lat"], 4), round(o["lon"], 4), ["container", "centre", "other", "unspecified"].index(o["cat"]),
                        sum(1 << MATERIALS.index(m) for m in o["mats"]), o["subj"]] for o in inside]}


def per_capita(ids, s1, s2, osm_d):
    pop = POP.load()
    if not pop:
        lock = json.loads(POP.LOCK.read_text(encoding="utf-8")) if POP.LOCK.exists() else None
        return {"enabled": False, "reason": "official population not imported or not validated" if not lock else "rejected: " + "; ".join(lock["errors"][:3])}
    v = pop["values"]
    out = {"enabled": True, "basis": pop["basis"], "sources": pop["sources"], "s1_generated_t_per_person": {}, "s2_generated_kg_per_person": {}}
    for y in YEARS:
        p = [v[str(y)].get(u) for u in ids]
        out["s1_generated_t_per_person"][y] = [(g / q if g is not None and q else None) for g, q in zip(s1["metrics"]["generated"][y], p)]
        out["s2_generated_kg_per_person"][y] = [(g * 1000 / q if g is not None and q else None) for g, q in zip(s2["metrics"][y]["generated"], p)]
    if osm_d.get("status") == "ok":
        p = [v[str(YEARS[-1])].get(u) for u in ids]
        tot = [sum(osm_d["by_subject"][c][i] for c in osm_d["by_subject"]) for i in range(len(ids))]
        out["osm_per_100k"] = [(n * 1e5 / q if q else None) for n, q in zip(tot, p)]
    return out


def build(log=print):
    OUT.mkdir(parents=True, exist_ok=True)
    R.adopt_legacy()
    ver = R.verify()
    bad = {k: v for k, v in ver.items() if v != "ok"}
    if bad:
        raise SystemExit(f"source files differ from the lock: {bad}")
    ids, subj = subjects_order()
    s1, s2, fk, osm_d = section1(ids), section2(ids), fkko(), osm(ids)
    pc = per_capita(ids, s1, s2, osm_d)
    lock = R.load_lock()
    meta = {"title": {"ru": "Отходы России: региональная статистика и инфраструктура переработки",
                      "en": "Waste in Russia: Regional Statistics and Recycling Infrastructure"},
            "years": YEARS, "subjects": subj, "n_subjects": len(ids),
            "sources": [{"key": k, **{f: r[f] for f in ("dataset", "year", "url", "sha256", "bytes", "retrieved")}} for k, r in sorted(lock["files"].items())],
            "source_page": R.SOURCE_PAGE, "terms": R.TERMS, "datasets": {k: {f: v[f] for f in ("title_ru", "title_en", "geography")} for k, v in R.DATASETS.items()},
            "methodology": F.METHODOLOGY, "metrics": F.METRICS, "s2_metrics": F.S2_METRICS,
            "coverage": {y: C.coverage(y) for y in YEARS}, "per_capita": {k: v for k, v in pc.items() if k in ("enabled", "reason", "basis", "sources")},
            "osm_status": osm_d.get("status"), "never_read": NEVER_READ,
            "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()}
    files = {"meta.json": meta, "s1.json": {"keys": S1_KEYS, "final": FINAL, **s1}, "s2.json": s2, "fkko.json": fk,
             "osm.json": osm_d, "percapita.json": pc}
    man = {}
    for name, obj in files.items():
        write_json(OUT / name, obj, decimals=6)
        man[name] = {"bytes": (OUT / name).stat().st_size, "sha256": hashlib.sha256((OUT / name).read_bytes()).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps({"built": meta["built"], "files": man}, indent=1), encoding="utf-8")
    log(f"[wasteRussia] subjects {len(ids)}, years {YEARS[0]}–{YEARS[-1]}, fkko rows 2025 {fk['years'][2025]['rows']}, "
        f"osm {osm_d.get('status')} {osm_d.get('objects_in_85', '')}, per-capita {pc['enabled']}")
    return meta


if __name__ == "__main__":
    build()
