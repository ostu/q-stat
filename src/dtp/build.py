"""Reproducible build of the DTP report datasets.

    python -m src.dtp.build            # uses the verified card cache + pinned МВД/Natural Earth sources

Inputs: МВД open-data 3.1 annual versions + Natural Earth Admin-1 (pinned, SHA-256 lock), the card cache of
src.dtp.load_cards (state.json with per-cell SHA-256, verified on read), the GIBDD region dictionary.
Outputs (web/reports/dtp/data/*.json, web/assets/geo/ru-regions-ne10m.json): aggregates only — no card-level
records, addresses, exact coordinates or participant attributes.
"""
from __future__ import annotations

import collections
import datetime as dt
import gzip
import hashlib
import json
import math
import sys
from pathlib import Path

from src.common import jsonio, provenance
from src.common.geo import simplify_geometry
from . import cards as C
from . import mvd as M
from . import privacy as P
from . import regions as R
from .load_cards import CACHE as CARD_CACHE, FINAL, PERIOD, months
from .sources import SOURCES, GIBDD_ATTR

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "dtp" / "data"
GEO_OUT = ROOT / "web" / "assets" / "geo" / "ru-regions-ne10m.json"
LOCK = Path(__file__).with_name("sources.lock.json")
YEARS = list(range(2015, 2026))
MVD_YEARS = list(range(2014, 2026))
GRID_KM = 5.0
VEH_PER_1000 = (120, 900)   # plausible vehicles per 1,000 population for a Russian region (all vehicle types)
LAT0, LON0, R_EARTH = 60.0, 100.0, 6371.0088
TOP_VIOLATIONS = 12


def laea(lat, lon):
    """Lambert azimuthal equal-area (sphere), centre 60N 100E → km."""
    p, l = math.radians(lat), math.radians(lon - LON0)
    p0 = math.radians(LAT0)
    k = math.sqrt(2.0 / (1.0 + math.sin(p0) * math.sin(p) + math.cos(p0) * math.cos(p) * math.cos(l)))
    return (R_EARTH * k * math.cos(p) * math.sin(l),
            R_EARTH * k * (math.cos(p0) * math.sin(p) - math.sin(p0) * math.cos(p) * math.cos(l)))


def nz(d, k):
    return d.get(k) or 0


def build(log=print):
    recs = provenance.fetch_all(SOURCES, ROOT / "data" / "raw" / "dtp_src", LOCK, log=lambda *a: None)
    gib_dict = CARD_CACHE / "regions_dictionary.json"
    units = R.build_reference(gib_dict, Path(recs["ne_admin1_10m"]["path"]))
    resolve = R.mvd_unit_lookup(units)

    # ------------------------------------------------------------ МВД official aggregates
    official, totals, fd = {}, {}, {}
    for y in MVD_YEARS:
        data, total, fdu, period = M.parse_file(Path(recs[f"mvd31_{y}"]["path"]), y, resolve)
        if y == 2025:
            fd = fdu
        for uid, v in data.items():
            official.setdefault(uid, {})[y] = v
        totals[y] = {k: total.get(k) for k in M.IND.values()}
        totals[y]["label"] = total.get("_label", "").strip()
        s = {k: sum(nz(v, k) for v in data.values()) for k in ("crashes", "killed", "injured")}
        assert all(abs(s[k] - (total.get(k) or 0)) < 0.5 for k in s), f"МВД {y}: units do not sum to total"
    R.set_federal_districts(units, fd)
    R.write_reference(units)
    by_id = {u["unit_id"]: u for u in units}
    by_gibdd = {u["gibdd_code"]: u for u in units}
    comparable_ids = [u["unit_id"] for u in units if u["comparable"] == "1"]

    def implied(v, rate_key, scale):
        k, r = v.get("killed"), v.get(rate_key)
        return (k / r * scale) if (k and r) else None

    off_out = {}
    for uid, ys in official.items():
        off_out[uid] = {}
        for y, v in ys.items():
            pop = implied(v, "killed_per_100k", 1e5)
            veh = implied(v, "killed_per_10k_vehicles", 1e4)
            off_out[uid][y] = {**{k: v.get(k) for k in M.IND.values()}, "pop_implied": pop, "veh_implied": veh,
                               "severity_check": (v["killed"] / (v["killed"] + v["injured"]) * 100) if (v.get("killed") is not None and (v.get("killed") or 0) + (v.get("injured") or 0) > 0) else None}
    # plausibility of the vehicle denominator: the МВД «killed per 10k vehicles» implies a fleet; values outside
    # VEH_PER_1000 are source anomalies (e.g. Tyumen 2016 = 161.9) — the МВД value is kept as *_raw, the
    # transport-risk value is withheld (None) and listed in quality.json; nothing is replaced by an estimate.
    mvd_anomalies = []
    for uid, ys in off_out.items():
        for y, v in ys.items():
            if v.get("veh_implied") and v.get("pop_implied"):
                vpk = v["veh_implied"] / v["pop_implied"] * 1000
                if not (VEH_PER_1000[0] <= vpk <= VEH_PER_1000[1]):
                    mvd_anomalies.append({"unit": uid, "year": str(y), "indicator": "killed_per_10k_vehicles",
                                          "value": v["killed_per_10k_vehicles"], "implied_veh_per_1000": round(vpk, 1)})
                    v["killed_per_10k_vehicles_raw"] = v["killed_per_10k_vehicles"]
                    v["killed_per_10k_vehicles"] = None
                    v["veh_implied"] = None
                    v["flags"] = ["veh_denominator_implausible"]
    log(f"[mvd] vehicle-denominator anomalies withheld: {[(a['unit'], a['year']) for a in mvd_anomalies]}")
    # comparable unit Krasnodar Krai = Krasnodar + Sirius (Sirius reported separately from 2021)
    comp = {uid: dict(off_out.get(uid, {})) for uid in comparable_ids}
    for y, v in off_out.get("QS-SIRIUS", {}).items():
        base = dict(comp["RU-KDA"].get(y, {}))
        for k in ("crashes", "killed", "injured"):
            base[k] = (base.get(k) or 0) + (v.get(k) or 0)
        pops = [p for p in (off_out["RU-KDA"][y]["pop_implied"], v["pop_implied"]) if p]
        vehs = [p for p in (off_out["RU-KDA"][y]["veh_implied"], v["veh_implied"]) if p]
        base["pop_implied"] = sum(pops) if pops else None
        base["veh_implied"] = sum(vehs) if vehs else None
        base["killed_per_100k"] = base["killed"] / base["pop_implied"] * 1e5 if base["pop_implied"] else None
        base["killed_per_10k_vehicles"] = base["killed"] / base["veh_implied"] * 1e4 if base["veh_implied"] else None
        base["killed_per_100_victims"] = base["killed"] / (base["killed"] + base["injured"]) * 100
        base["merged_with"] = "QS-SIRIUS"
        comp["RU-KDA"][y] = base

    # ------------------------------------------------------------ cards
    state = json.loads((CARD_CACHE / "state.json").read_text(encoding="utf-8"))
    month_list = list(months(*PERIOD))
    matrix = {}
    seen = set()
    dup = 0
    unit_year = collections.defaultdict(lambda: collections.defaultdict(collections.Counter))
    checks = collections.Counter()
    nat = {k: collections.defaultdict(collections.Counter) for k in
           ("dowhour", "hour_k", "hour_i", "month", "ctype", "ctype_k", "ctype_i", "light", "light_k", "surface",
            "surface_k", "weather", "weather_k", "settle", "settle_k", "road", "road_k", "role", "defic", "viol")}
    reg = {k: collections.defaultdict(collections.Counter) for k in
           ("hour", "dow", "month", "ctype", "ctype_k", "light", "settle", "role")}
    grid = {}
    coord_by_unit = collections.defaultdict(collections.Counter)
    integrity_fail = []
    for g in by_gibdd:
        for ym in month_list:
            st = state.get(f"{g}|{ym}", {"status": "not_requested"})
            matrix[f"{g}|{ym}"] = st["status"]
            if st["status"] not in FINAL:
                continue
            path = CARD_CACHE / g / f"{ym}.json.gz"
            raw = gzip.open(path).read()
            if hashlib.sha256(raw).hexdigest() != st["sha256"]:
                integrity_fail.append(f"{g}|{ym}")
                continue
            u = by_gibdd[g]
            full_id = u["unit_id"]
            comp_id = u["comparable_unit"] if u["comparable"] != "1" else u["unit_id"]
            is_comp = u["comparable"] == "1" or full_id == "QS-SIRIUS"
            for c in C.iter_cell(path, g, ym):
                key = C.card_key(g, c)
                if key in seen:
                    dup += 1
                    continue
                seen.add(key)
                y = c.date.year
                if y not in YEARS:
                    checks["outside_period"] += 1
                    continue
                checks["cards"] += 1
                checks["month_mismatch"] += c.month_mismatch
                killed_roles = sum(1 for r in c.roles if r[1] == "killed")
                inj_roles = sum(1 for r in c.roles if r[1] == "injured")
                checks["killed_matches_participants"] += killed_roles == c.killed
                checks["injured_matches_participants"] += inj_roles == c.injured
                checks["participants_match_k_uch"] += len(c.roles) == c.n_participants
                checks["no_victims"] += (c.killed + c.injured) == 0
                uy = unit_year[full_id][y]
                uy["crashes"] += 1; uy["killed"] += c.killed; uy["injured"] += c.injured
                coord_by_unit[full_id]["ok" if c.coord_ok else "bad"] += 1
                if not is_comp:
                    continue          # detailed breakdowns: comparable geography only (see methodology)
                fatal = 1 if c.killed > 0 else 0
                yk = str(y)
                dow = c.date.isoweekday()
                if c.hour is not None:
                    nat["dowhour"][yk][f"{dow}-{c.hour}"] += 1
                    nat["hour_k"][yk][c.hour] += c.killed
                    nat["hour_i"][yk][c.hour] += c.injured
                    reg["hour"][full_id][c.hour] += 1
                nat["month"][yk][c.date.month] += 1
                nat["ctype"][yk][c.ctype] += 1; nat["ctype_k"][yk][c.ctype] += c.killed; nat["ctype_i"][yk][c.ctype] += c.injured
                nat["light"][yk][c.light] += 1; nat["light_k"][yk][c.light] += c.killed
                nat["surface"][yk][c.surface] += 1; nat["surface_k"][yk][c.surface] += c.killed
                for w in c.weather:
                    nat["weather"][yk][w] += 1; nat["weather_k"][yk][w] += c.killed
                nat["settle"][yk][c.in_settlement] += 1; nat["settle_k"][yk][c.in_settlement] += c.killed
                nat["road"][yk][c.road] += 1; nat["road_k"][yk][c.road] += c.killed
                nat["defic"][yk]["any" if c.deficiencies else "none"] += 1
                for dname in c.deficiencies:
                    nat["defic"][yk][dname] += 1
                for ro, oc in c.roles:
                    nat["role"][yk][f"{ro}|{oc}"] += 1
                for ro, v in c.violations:
                    nat["viol"][yk][f"{ro}|{v}"] += 1
                reg["dow"][full_id][dow] += 1
                reg["month"][full_id][c.date.month] += 1
                reg["ctype"][full_id][c.ctype] += 1
                reg["ctype_k"][full_id][c.ctype] += c.killed
                reg["light"][full_id][c.light] += 1
                reg["settle"][full_id][c.in_settlement] += 1
                for ro, oc in c.roles:
                    if oc in ("killed", "injured"):
                        reg["role"][full_id][f"{ro}|{oc}"] += 1
                if c.coord_ok:
                    x, yy = laea(c.lat, c.lon)
                    cid = (int(math.floor(x / GRID_KM)), int(math.floor(yy / GRID_KM)))
                    cell = grid.get(cid)
                    if cell is None:
                        cell = grid[cid] = {"n": 0, "fatal": 0, "years": [0] * len(YEARS), "votes": collections.Counter()}
                    cell["n"] += 1; cell["fatal"] += fatal; cell["years"][y - YEARS[0]] += 1
                    cell["votes"][comp_id] += 1
    if integrity_fail:
        raise RuntimeError(f"cached cells failed SHA-256 verification: {integrity_fail[:5]}")
    log(f"[cards] {checks['cards']} cards, {dup} duplicates removed")

    # ------------------------------------------------------------ completeness matrix
    status_count = collections.Counter(matrix.values())
    comp_matrix = {u["unit_id"]: [matrix[f"{u['gibdd_code']}|{ym}"] for ym in month_list] for u in units}

    # ------------------------------------------------------------ reconciliation cards vs МВД (same units, same year)
    recon = {}
    for uid in list(by_id):
        rows = {}
        for y in YEARS:
            cy = unit_year.get(uid, {}).get(y)
            oy = off_out.get(uid, {}).get(y)
            # card counts for a unit-year are published only when the unit-year has ≥ K accidents (rule T7)
            rows[y] = {"cards": (dict(cy) if cy.get("crashes", 0) >= P.K else {"lt_k": True}) if cy else None,
                       "mvd": {k: oy.get(k) for k in ("crashes", "killed", "injured")} if oy else None}
        recon[uid] = rows
    nat_recon = {}
    for y in YEARS:
        cs = collections.Counter()
        for uid in by_id:
            cy = unit_year.get(uid, {}).get(y)
            if cy and (by_id[uid]["comparable"] == "1" or uid == "QS-SIRIUS"):
                cs.update(cy)
        full = collections.Counter()
        for uid in by_id:
            cy = unit_year.get(uid, {}).get(y)
            if cy:
                full.update(cy)
        nat_recon[y] = {"cards_comparable": (dict(cs) if cs.get("crashes", 0) >= P.K or not cs else {"lt_k": True}), "cards_full": (dict(full) if full.get("crashes", 0) >= P.K or not full else {"lt_k": True}),
                        "mvd_total": {k: totals[y].get(k) for k in ("crashes", "killed", "injured")}}

    # ------------------------------------------------------------ protected tables
    sup_stats = {}

    def protect_years(table, name, cols=None):
        m = {y: dict(table.get(str(y), {})) for y in YEARS}
        out, p, s = P.protect_matrix(m)
        sup_stats[name] = {"primary": p, "secondary": s}
        return {str(y): {str(k): v for k, v in row.items()} for y, row in out.items()}

    def protect_regions(table, name):
        ids = [u["unit_id"] for u in units if (u["comparable"] == "1" or u["unit_id"] == "QS-SIRIUS")]
        m = {uid: dict(table.get(uid, {})) for uid in ids}
        out, p, s = P.protect_matrix(m)
        sup_stats[name] = {"primary": p, "secondary": s}
        return {uid: {str(k): v for k, v in row.items()} for uid, row in out.items()}

    national = {}
    # day-of-week × hour: protect each year as a 7×24 matrix (row/column margins derivable)
    dh = {}
    dh_sup = [0, 0]
    for y in YEARS:
        mat = {d: {h: nat["dowhour"][str(y)].get(f"{d}-{h}", 0) for h in range(24)} for d in range(1, 8)}
        out, p, s = P.protect_matrix(mat)
        dh_sup[0] += p; dh_sup[1] += s
        dh[str(y)] = [[out[d][h] for h in range(24)] for d in range(1, 8)]
    sup_stats["dowhour"] = {"primary": dh_sup[0], "secondary": dh_sup[1]}
    national["dowhour"] = dh
    for name in ("hour_k", "hour_i", "month", "ctype", "ctype_k", "ctype_i", "light", "light_k", "surface",
                 "surface_k", "weather", "weather_k", "settle", "settle_k", "road", "road_k", "role", "defic"):
        national[name] = protect_years(nat[name], f"nat_{name}")
    # violations: top N per role over the whole period, then per year protected
    viol_tot = collections.Counter()
    for y in YEARS:
        viol_tot.update(nat["viol"][str(y)])
    top = {}
    for key, n in viol_tot.most_common():
        ro = key.split("|", 1)[0]
        if ro in ("driver", "pedestrian") and len(top.setdefault(ro, [])) < TOP_VIOLATIONS:
            top[ro].append(key)
    keep = {k for v in top.values() for k in v}
    vt = {str(y): {k: n for k, n in nat["viol"][str(y)].items() if k in keep} for y in YEARS}
    national["viol"] = protect_years(vt, "nat_viol")
    regional = {name: protect_regions(reg[name], f"reg_{name}") for name in reg}

    # ------------------------------------------------------------ grid
    gcells = {f"{i}_{j}": {"n": c["n"], "fatal": c["fatal"], "years": c["years"], "region": c["votes"].most_common(1)[0][0]}
              for (i, j), c in grid.items()}
    gprot, gstats = P.protect_grid(gcells, YEARS)
    grid_out = []
    for cid, v in gprot.items():
        if v["n"] is None and v["fatal"] is None:
            continue
        i, j = map(int, cid.split("_"))
        grid_out.append([i, j, v["n"], v["fatal"], v["years"]])
    # concentration curve over all populated cells (aggregate statistic)
    counts = sorted((c["n"] for c in grid.values()), reverse=True)
    tot = sum(counts)
    conc = []
    acc = 0
    for idx, n in enumerate(counts, 1):
        acc += n
        if idx in (1, 10, 50, 100) or idx % max(1, len(counts) // 200) == 0 or idx == len(counts):
            conc.append([idx, round(idx / len(counts), 5), round(acc / tot, 5)])
    # exact number of (largest) cells holding 25 / 50 / 75 % of crashes — from the full ranking, not the sampled curve
    area_share, acc, targets, tot_n = {}, 0, [25, 50, 75], sum(counts)
    for idx, n in enumerate(counts, 1):
        acc += n
        while targets and acc >= targets[0] / 100 * tot_n:
            area_share[str(targets.pop(0))] = idx

    # ------------------------------------------------------------ geo: Natural Earth units (comparable set)
    ne = json.loads(Path(recs["ne_admin1_10m"]["path"]).read_text(encoding="utf-8"))
    ne_to_unit = {u["ne_iso"]: u["unit_id"] for u in units if u["ne_iso"]}
    ne_to_unit.update(R.NE_EXTRA_PIECES)
    feats, mapped = [], set()
    for f in ne["features"]:
        iso = f["properties"].get("iso_3166_2")
        if f["properties"].get("adm0_a3") != "RUS" or iso not in ne_to_unit:
            continue
        geom = simplify_geometry(f["geometry"], 0.02, 3)
        if geom is None:
            continue
        uid = ne_to_unit[iso]
        mapped.add(uid)
        feats.append({"type": "Feature", "properties": {"name": f"{uid}#{iso}", "unit": uid}, "geometry": geom})
    geo = {"type": "FeatureCollection", "features": feats}
    unmapped_units = [u["unit_id"] for u in units if u["unit_id"] not in mapped]

    # ------------------------------------------------------------ coordinate quality
    # counts below K are not published (only the fact «fewer than K»)
    coord_q = {uid: ({"ok": c["ok"], "bad": c["bad"]} if all(v == 0 or v >= P.K for v in (c["ok"], c["bad"]))
                     else {"ok": None, "bad": None, "lt_k": True}) for uid, c in coord_by_unit.items()}

    # ------------------------------------------------------------ export
    meta = {
        "period": {"cards": [str(YEARS[0]), str(YEARS[-1])], "mvd": [str(MVD_YEARS[0]), str(MVD_YEARS[-1])],
                   "card_months": [month_list[0], month_list[-1]]},
        "years": YEARS, "mvd_years": MVD_YEARS,
        "units": [{k: u[k] for k in ("unit_id", "name_ru", "name_en", "okato", "gibdd_code", "federal_district",
                                     "federal_district_en", "comparable", "comparable_unit", "ne_iso")} for u in units],
        "comparable_units": comparable_ids, "unmapped_units": unmapped_units,
        "sources": [provenance.public_record(r) for r in recs.values()] + [{
            "id": "gibdd_kartdtp", "title": "Госавтоинспекция — Открытые данные (API) «Карточки ДТП»",
            "url": "http://stat.gibdd.ru/opendataapi/v1/kartdtp/rows", "version": "загрузка 2026-11",
            "license": "Материалы МВД: воспроизведение со ссылкой на источник", "attribution": GIBDD_ATTR,
            "publish_raw": False, "note": "HTTP without transport protection; per-cell SHA-256 + internal totals checks; only aggregates are published."}],
        "privacy": {"k": P.K, "grid_km": GRID_KM, "projection": {"type": "laea", "lat0": LAT0, "lon0": LON0, "R": R_EARTH}},
        "card_checks": dict(checks), "duplicates_removed": dup, "status_count": dict(status_count),
        "suppression": sup_stats, "grid_stats": gstats,
        "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    sizes = {}
    sizes["meta.json"] = jsonio.write_json(OUT / "meta.json", meta, decimals=4)
    sizes["official.json"] = jsonio.write_json(OUT / "official.json", {"units": off_out, "comparable": comp, "totals": totals}, decimals=4)
    sizes["national.json"] = jsonio.write_json(OUT / "national.json", national)
    sizes["regional.json"] = jsonio.write_json(OUT / "regional.json", regional)
    sizes["grid.json"] = jsonio.write_json(OUT / "grid.json", {"cell_km": GRID_KM, "cells": grid_out,
                                                              "concentration": conc, "cells_for_share": area_share})
    # historical 2016–2018 data.gov.ru export: completeness vs МВД (Stage 3 diagnostics, tracked in Git)
    hist_path = ROOT / "_diagnostics" / "dtp" / "reconcile_official.json"
    sem_path = ROOT / "_diagnostics" / "dtp" / "check_semantics.json"
    historical = {"reconciliation": json.loads(hist_path.read_text(encoding="utf-8")) if hist_path.exists() else None,
                  "by_month": {ym: {k: v.get(k) for k in ("rows", "unique_rows", "dup_rows")}
                               for ym, v in json.loads(sem_path.read_text(encoding="utf-8"))["by_month"].items()}
                  if sem_path.exists() else None}
    sizes["quality.json"] = jsonio.write_json(OUT / "quality.json", {
        "completeness": {"months": month_list, "units": comp_matrix}, "reconciliation": recon,
        "national_reconciliation": nat_recon, "coordinates": coord_q, "historical": historical,
        "mvd_anomalies": mvd_anomalies, "veh_per_1000_bounds": list(VEH_PER_1000)}, decimals=4)
    sizes["ru-regions (assets)"] = jsonio.write_json(GEO_OUT, geo, decimals=3)
    manifest = {"built": meta["built"], "files": {}}
    for f in sorted(OUT.glob("*.json")):
        if f.name != "manifest.json":
            manifest["files"][f.name] = {"bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
    jsonio.write_json(OUT / "manifest.json", manifest)
    for k, v in sizes.items():
        log(f"[export] {k}: {v / 1024:.0f} KB")
    return {"units": units, "official": off_out, "comparable": comp, "totals": totals, "unit_year": unit_year,
            "checks": checks, "dup": dup, "matrix": matrix, "grid": grid, "gprot": gprot, "national_raw": nat,
            "national": national, "regional": regional, "geo": geo, "meta": meta}


def main():
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
