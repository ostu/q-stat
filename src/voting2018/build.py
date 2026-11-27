"""Build the browser data of «Выборы губернатора Приморья 2018: три дня голосования в цифрах» (Stage 12).

    python -m src.voting2018.build

Outputs web/reports/voting2018/data/{meta,uik,stats,manifest}.json. Read-only on voting2018/ (SHA-256 pinned).
Principles (VOTING2018_REPORT_DESIGN): official protocol numbers only; aggregates are ratios of sums; three explicit
denominators; precincts matched between days by (ТИК, УИК number) with list-size tolerance, never by number alone;
missing protocols are never zeros; annulled runoff precincts are a separate category; heuristics are labelled as such.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import random
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from src.common.jsonio import write_json
from src.common.xls import read_xls
from src.voting2018 import protocols as P

ROOT = P.ROOT
OUT = ROOT / "web" / "reports" / "voting2018" / "data"
DAYS = list(P.DAYS)
FIRST, RUNOFF, REPEAT = DAYS
SEED = 20180916
TRIALS = 400
LIST_TOL_REL, LIST_TOL_ABS = 0.25, 50          # list-size change beyond both → «uncertain correspondence»
SPECIAL_MAX_SIZE, SPECIAL_MIN_TURNOUT = 300, 0.99
SIZE_CLASSES = [("<100", 0, 99), ("100–499", 100, 499), ("500–1499", 500, 1499), ("≥1500", 1500, 10 ** 9)]
ROBUST_Z = 3.5
MIN_TIK_FOR_Z = 8
PRIMORYE_BBOX = (42.2, 129.9, 48.6, 139.1)     # lat_min, lon_min, lat_max, lon_max

CANDIDATES = {  # surname → (RU short, EN short, colour)
    "Андрейченко Андрей Валерьевич": ("Андрейченко", "Andreychenko", "#8c564b"),
    "Ищенко Андрей Сергеевич": ("Ищенко", "Ishchenko", "#d62728"),
    "Козицкий Алексей Анатольевич": ("Козицкий", "Kozitsky", "#9467bd"),
    "Тарасенко Андрей Владимирович": ("Тарасенко", "Tarasenko", "#1f77b4"),
    "Толмачева Юлия Валерьевна": ("Толмачёва", "Tolmacheva", "#e377c2"),
    "Кожемяко Олег Николаевич": ("Кожемяко", "Kozhemyako", "#1f77b4"),
    "Тимченко Алексей Павлович": ("Тимченко", "Timchenko", "#17becf"),
    "Чемерис Роза Басировна": ("Чемерис", "Chemeris", "#bcbd22"),
}
# Published totals (secondary: ru.wikipedia with references to the GAS «Vybory» pages; official site unreachable 2026-11-27)
PUBLISHED = {
    FIRST: {"registered": 1465538, "turnout": 0.3024, "invalid": 17306,
            "votes": {"Тарасенко Андрей Владимирович": 206300, "Ищенко Андрей Сергеевич": 109129, "Толмачева Юлия Валерьевна": 47832,
                      "Андрейченко Андрей Валерьевич": 41066, "Козицкий Алексей Анатольевич": 21416}},
    RUNOFF: {"registered": 1442328, "turnout": 0.3543, "uik_counted": 1537, "uik_total": 1550,
             "votes": {"Тарасенко Андрей Владимирович": 253200, "Ищенко Андрей Сергеевич": 245550}},
    REPEAT: {"registered": 1467211, "turnout": 0.4635,
             "share_of_cast": {"Кожемяко Олег Николаевич": 0.6188, "Андрейченко Андрей Валерьевич": 0.2516,
                               "Тимченко Алексей Павлович": 0.0517, "Чемерис Роза Басировна": 0.0380}},
}
STAGE11 = {FIRST: {"uik": 1549, "registered": 1465538, "issued": 443199}, RUNOFF: {"uik": 1537, "registered": 1442328, "issued": 511024},
           REPEAT: {"uik": 1569, "registered": 1467211, "issued": 680098}}


# ------------------------------------------------------------------ sources
def source_files():
    files = sorted(p for p in P.SRC.rglob("*") if p.is_file() and p.suffix in (".xls", ".xlsx", ".csv"))
    out = []
    for p in files:
        st = p.stat()
        out.append({"path": p.relative_to(ROOT).as_posix(), "bytes": st.st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                    "modified": dt.datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M")})
    return out


# ------------------------------------------------------------------ loading + ТИК attribution
def load_all():
    first, meta1, sums1 = P.load_september(FIRST)
    runoff, meta2, sums2 = P.load_september(RUNOFF)
    hier = P.hierarchy()
    known = {}
    for p in first + runoff:
        known[p.uik] = (p.tik, "file")
    conflicts = sorted({p.uik for p in first + runoff if known[p.uik][0] != p.tik})
    for u, t in hier.items():
        known.setdefault(u, (t, "hierarchy"))
    hier_conflicts = sorted(u for u, t in hier.items() if known[u][0] != t)
    blocks = defaultdict(set)
    for u, (t, _) in known.items():
        blocks[u // 100].add(t)
    repeat = P.load_december(known, blocks)
    return {FIRST: first, RUNOFF: runoff, REPEAT: repeat}, {"first": meta1, "runoff": meta2}, {"first": sums1, "runoff": sums2}, \
        {"tik_conflicts_between_september_files": conflicts, "hierarchy_conflicts": hier_conflicts, "hierarchy_size": len(hier)}


# ------------------------------------------------------------------ precinct correspondence between days
def correspond(a: list, b: list, annulled: set = frozenset()):
    """Category of every precinct of day b relative to day a and of every precinct of a missing in b.
    Key = (ТИК, number). Same key + list size within tolerance → matched; same key but large list change, or ТИК only
    inferred from number ranges → uncertain; key only in b → new; key only in a → absent (or annulled)."""
    ka = {(p.tik, p.uik): p for p in a}
    kb = {(p.tik, p.uik): p for p in b}
    by_num_a = defaultdict(list)
    for p in a:
        by_num_a[p.uik].append(p.tik)
    cat_b, cat_a = {}, {}
    for k, p in kb.items():
        if k in ka:
            q = ka[k]
            d = p.values["registered"] - q.values["registered"]
            rel = abs(d) / max(1, q.values["registered"])
            if p.tik_source in ("block", "unknown"):
                cat_b[k] = "uncertain"
            elif abs(d) > LIST_TOL_ABS and rel > LIST_TOL_REL:
                cat_b[k] = "uncertain"
            else:
                cat_b[k] = "matched"
        elif p.uik in by_num_a:
            cat_b[k] = "uncertain"                                 # same number in another ТИК: not matched by number alone
        else:
            cat_b[k] = "new"
    for k in ka:
        if k not in kb:
            cat_a[k] = "annulled" if k in annulled else "absent"
    return cat_b, cat_a


# ------------------------------------------------------------------ metrics
def totals(ps):
    t = Counter()
    for p in ps:
        for k in P.LINES:
            t[k] += p.values.get(k) or 0
        for c, v in p.candidates.items():
            t["cand:" + c] += v or 0
        t["issued"] += p.issued or 0
        t["boxes"] += p.boxes or 0
        t["uik"] += 1
    return t


def shares(t, cands):
    return {c: {"votes": t["cand:" + c], "of_boxes": t["cand:" + c] / t["boxes"] if t["boxes"] else None,
                "of_valid": t["cand:" + c] / t["valid"] if t["valid"] else None,
                "of_registered": t["cand:" + c] / t["registered"] if t["registered"] else None} for c in cands}


def summary(ps, cands):
    t = totals(ps)
    return {"uik": t["uik"], "registered": t["registered"], "received": t["received"], "issued": t["issued"], "cancelled": t["cancelled"],
            "boxes": t["boxes"], "valid": t["valid"], "invalid": t["invalid"], "early": t["early"], "outside": t["outside"],
            "turnout": t["issued"] / t["registered"] if t["registered"] else None,
            "turnout_boxes": t["boxes"] / t["registered"] if t["registered"] else None,
            "invalid_share": t["invalid"] / t["boxes"] if t["boxes"] else None,
            "candidates": shares(t, cands)}


def size_class(n):
    return next(lab for lab, a, b in SIZE_CLASSES if a <= n <= b)


def is_special(p):
    r = p.values["registered"]
    return r > 0 and r < SPECIAL_MAX_SIZE and (p.issued or 0) / r >= SPECIAL_MIN_TURNOUT


# ------------------------------------------------------------------ statistics
def robust_z(values_by_group):
    """{group: [(key, x)]} → {key: z}; z = (x − median) / (1.4826·MAD) within the group (≥ MIN_TIK_FOR_Z values, MAD > 0)"""
    out = {}
    for g, items in values_by_group.items():
        xs = [x for _, x in items if x is not None]
        if len(xs) < MIN_TIK_FOR_Z:
            continue
        med = statistics.median(xs)
        mad = statistics.median(abs(x - med) for x in xs)
        if mad == 0:
            continue
        for k, x in items:
            if x is not None:
                out[k] = (x - med) / (1.4826 * mad)
    return out


def _is_int_pct(v, n):
    return n > 0 and 0 < v < n and (100 * v) % n == 0


def integer_pct(pairs, groups, model, rnd, trials=TRIALS):
    """Observed number of precincts with an exactly integer percentage vs a reproducible baseline.
    Models (all keep each precinct's size n):
      own      — Binomial(n, p_i), p_i = the precinct's observed rate;
      smoothed — Binomial(n, p_i + ε), ε ~ N(0, 0.02), clipped to (0, 1) (removes dependence on the exact observed p_i);
      tik      — Binomial(n, p_j), p_j = rate of a random precinct of the same ТИК (keeps territorial heterogeneity)."""
    obs = sum(_is_int_pct(v, n) for v, n in pairs)
    rates = [v / n for v, n in pairs]
    by_g = defaultdict(list)
    for r, g in zip(rates, groups):
        by_g[g].append(r)
    sims = []
    for _ in range(trials):
        k = 0
        for (v, n), r, g in zip(pairs, rates, groups):
            if model == "own":
                p = r
            elif model == "smoothed":
                p = min(0.999, max(0.001, r + rnd.gauss(0, 0.02)))
            else:
                p = rnd.choice(by_g[g])
            k += _is_int_pct(rnd.binomialvariate(n, p), n)
        sims.append(k)
    mu, sd = statistics.mean(sims), statistics.pstdev(sims)
    return {"model": model, "n_precincts": len(pairs), "observed": obs, "expected_mean": round(mu, 2), "expected_sd": round(sd, 2),
            "z": round((obs - mu) / sd, 2) if sd else None, "p_upper": round(sum(1 for s in sims if s >= obs) / len(sims), 3),
            "trials": trials}


def integer_pct_suite(days_data, cands_by_day):
    rnd = random.Random(SEED)
    out = []
    for day, ps in days_data.items():
        leader = max(cands_by_day[day], key=lambda c: sum(p.candidates.get(c) or 0 for p in ps))
        for min_size in (50, 100, 200):
            sel = [p for p in ps if p.values["registered"] >= min_size and not is_special(p)]
            for what in ("turnout", "leader"):
                pairs = [((p.issued, p.values["registered"]) if what == "turnout" else (p.candidates[leader], p.boxes)) for p in sel]
                keep = [i for i, (v, n) in enumerate(pairs) if n and n >= (min_size if what == "turnout" else 1)]
                pairs = [pairs[i] for i in keep]
                groups = [sel[i].tik for i in keep]
                for model in (("own", "smoothed", "tik") if min_size == 100 else ("own",)):
                    r = integer_pct(pairs, groups, model, rnd)
                    out.append({"day": day, "measure": what, "leader": leader if what == "leader" else None, "min_size": min_size, **r})
    return out


# ------------------------------------------------------------------ sensitivity to precinct selection criteria (runoff)
def sensitivity(first, runoff, cat_runoff, cands):
    f = {(p.tik, p.uik): p for p in first}
    base = summary(runoff, cands)
    scenarios = [
        {"id": "baseline", "rule": None},
        {"id": "hist2018", "rule": "valid_ratio", "k": 2, "new": "flag_as_2018", "min_size": 0},
        {"id": "k1.5", "rule": "valid_ratio", "k": 1.5, "new": "keep", "min_size": 0},
        {"id": "k2", "rule": "valid_ratio", "k": 2, "new": "keep", "min_size": 0},
        {"id": "k3", "rule": "valid_ratio", "k": 3, "new": "keep", "min_size": 0},
        {"id": "k4", "rule": "valid_ratio", "k": 4, "new": "keep", "min_size": 0},
        {"id": "k2_new_excluded", "rule": "valid_ratio", "k": 2, "new": "exclude", "min_size": 0},
        {"id": "k2_size100", "rule": "valid_ratio", "k": 2, "new": "keep", "min_size": 100},
    ]
    out = []
    for sc in scenarios:
        excluded = []
        for p in runoff:
            key = (p.tik, p.uik)
            cat = cat_runoff[key]
            if sc["rule"] is None:
                continue
            if cat != "matched":
                if sc["new"] == "exclude" or (sc["new"] == "flag_as_2018" and cat in ("new", "uncertain") and key not in f):
                    excluded.append(p)
                    continue
                if sc["new"] == "flag_as_2018" and key in f:        # 2018 compared any equal number; keep that behaviour
                    pass
                else:
                    continue
            if sc["min_size"] and p.values["registered"] < sc["min_size"]:
                continue
            q = f.get(key)
            v1 = q.values["valid"] if q else 0
            if sc["id"] == "hist2018":
                flag = p.values["valid"] > 0 and (p.values["valid"] - v1) / p.values["valid"] > 0.5
            else:
                flag = v1 > 0 and p.values["valid"] > sc["k"] * v1
            if flag:
                excluded.append(p)
        ex_keys = {(p.tik, p.uik) for p in excluded}
        rest = [p for p in runoff if (p.tik, p.uik) not in ex_keys]
        s_rest, s_ex = summary(rest, cands), summary(excluded, cands) if excluded else None
        item = {"id": sc["id"], "params": {k: v for k, v in sc.items() if k != "id"}, "excluded_uik": len(excluded),
                "excluded_new_or_uncertain": sum(1 for p in excluded if cat_runoff[(p.tik, p.uik)] != "matched"),
                "excluded_registered": s_ex["registered"] if s_ex else 0, "excluded_boxes": s_ex["boxes"] if s_ex else 0,
                "excluded_votes": {c: s_ex["candidates"][c]["votes"] for c in cands} if s_ex else {c: 0 for c in cands},
                "excluded_by_tik": dict(Counter(p.tik for p in excluded).most_common()),
                "remaining": {"uik": s_rest["uik"], "registered": s_rest["registered"], "boxes": s_rest["boxes"], "turnout": s_rest["turnout"],
                              "candidates": s_rest["candidates"]},
                "delta_pp_of_boxes": {c: (s_rest["candidates"][c]["of_boxes"] - base["candidates"][c]["of_boxes"]) * 100 for c in cands}}
        if sc["id"] == "hist2018":   # how the 2018 report displayed it (V-E3): remaining votes over ALL ballots in boxes
            item["display_2018_inconsistent"] = {c: s_rest["candidates"][c]["votes"] / base["boxes"] for c in cands}
        out.append(item)
    return out


# ------------------------------------------------------------------ coordinates
def coordinates(ref):
    _, cells = read_xls(P.SRC / "_Адреса УИК.xls")
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    kw = {r["tik_id"]: [k for k in r["address_keywords"].split("|") if k] for r in ref}
    out = {}
    for r in sorted(rows):
        if r == 0 or not str(rows[r].get(0, "")).startswith("УИК"):
            continue
        u = P.uik_number(rows[r][0])
        try:
            lat, lon = float(str(rows[r].get(2)).replace(",", ".")), float(str(rows[r].get(3)).replace(",", "."))
        except (TypeError, ValueError):
            continue
        out[u] = {"lat": lat, "lon": lon, "address": str(rows[r].get(1, ""))}
    return out, kw


def coord_status(p, coords, kw):
    c = coords.get(p.uik)
    if not c:
        return None, "none"
    a, b, cc, d = PRIMORYE_BBOX
    if not (a <= c["lat"] <= cc and b <= c["lon"] <= d):
        return None, "outside_region"
    if p.tik and any(k.lower() in c["address"].lower() for k in kw.get(p.tik, [])):
        return c, "verified"
    return None, "tik_unconfirmed"


def tik_points():
    _, cells = read_xls(P.SRC / "_Адреса ТИК.xls")
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    official = {r["official_name"]: r["tik_id"] for r in P.tik_reference()}
    out = {}
    for r in sorted(rows):
        name = str(rows[r].get(0, "")).strip()
        if name in official:
            out[official[name]] = [round(float(rows[r][5]), 5), round(float(rows[r][4]), 5)]
    return out


# ------------------------------------------------------------------ build
def build(log=print):
    ref = P.tik_reference()
    tik_ids = [r["tik_id"] for r in ref]
    data, metas, sums, attrib = load_all()
    cands_by_day = {d: [c for c in CANDIDATES if any(c in p.candidates for p in ps)] for d, ps in data.items()}
    for d, ps in data.items():
        nums = Counter((p.tik, p.uik) for p in ps)
        assert max(nums.values()) == 1, f"duplicate protocol on {d}"
        assert len({p.uik for p in ps}) == len(ps), f"duplicate УИК number on {d}"
    # annulled runoff precincts: Sovetsky ТИК, present on 09.09, absent on 16.09 (ТИК decision of 18.09.2018: 13 УИК)
    first_keys = {(p.tik, p.uik) for p in data[FIRST]}
    run_keys = {(p.tik, p.uik) for p in data[RUNOFF]}
    annulled = {k for k in first_keys - run_keys if k[0] == "vl-sov"}
    assert len(annulled) == 13, len(annulled)
    cat_run, cat_first_vs_run = correspond(data[FIRST], data[RUNOFF], annulled)
    cat_rep, cat_first_vs_rep = correspond(data[FIRST], data[REPEAT])
    checks = {d: Counter() for d in DAYS}
    failed = {d: defaultdict(list) for d in DAYS}
    missing = {d: 0 for d in DAYS}
    for d, ps in data.items():
        for p in ps:
            for k, ok in P.control_checks(p).items():
                checks[d][f"{k}:{ok}"] += 1
                if ok is False:
                    failed[d][k].append(p.uik)
            missing[d] += sum(1 for k in P.LINES if k in p.values and p.values[k] is None) + sum(1 for v in p.candidates.values() if v is None)
    sum_ok = {k: sum(1 for t, key, s, tot in v if s == tot) for k, v in sums.items()}
    sum_n = {k: len(v) for k, v in sums.items()}

    coords, kw = coordinates(ref)
    # list comparability (first vs runoff, matched precincts)
    f = {(p.tik, p.uik): p for p in data[FIRST]}
    matched = [(f[(p.tik, p.uik)], p) for p in data[RUNOFF] if cat_run[(p.tik, p.uik)] == "matched"]
    reg_change = [b.values["registered"] - a.values["registered"] for a, b in matched]
    dturn = {(b.tik, b.uik): (b.issued / b.values["registered"] - a.issued / a.values["registered"])
             for a, b in matched if a.values["registered"] and b.values["registered"]}
    z_turn = {}
    for d, ps in data.items():
        by = defaultdict(list)
        for p in ps:
            if p.values["registered"]:
                by[p.tik].append(((d, p.tik, p.uik), p.issued / p.values["registered"]))
        z_turn.update(robust_z(by))
    by = defaultdict(list)
    for k, x in dturn.items():
        by[k[0]].append((k, x))
    z_dturn = robust_z(by)

    # browser rows
    cand_index = {d: cands_by_day[d] for d in DAYS}
    rows, coord_counts = [], {d: Counter() for d in DAYS}
    for di, d in enumerate(DAYS):
        cat = {FIRST: {k: "base" for k in first_keys}, RUNOFF: cat_run, REPEAT: cat_rep}[d]
        for p in sorted(data[d], key=lambda p: (tik_ids.index(p.tik) if p.tik in tik_ids else 99, p.uik)):
            c, cs = coord_status(p, coords, kw)
            coord_counts[d][cs] += 1
            key = (p.tik, p.uik)
            v = p.values
            rows.append([di, tik_ids.index(p.tik) if p.tik in tik_ids else -1, p.uik, v["registered"], v.get("received"), v["early"],
                         v["in_room"], v["outside"], v.get("cancelled"), p.boxes, v["invalid"], v["valid"],
                         [p.candidates.get(c) for c in cand_index[d]], int(is_special(p)), cat[key],
                         round(c["lat"], 5) if c else None, round(c["lon"], 5) if c else None, cs,
                         round(z_turn.get((d, p.tik, p.uik)), 2) if (d, p.tik, p.uik) in z_turn else None,
                         round(z_dturn[key], 2) if d == RUNOFF and key in z_dturn else None, p.tik_source])
    absent_rows = [[DAYS.index(RUNOFF), tik_ids.index(k[0]), k[1], st] for k, st in cat_first_vs_run.items()] + \
                  [[DAYS.index(REPEAT), tik_ids.index(k[0]), k[1], st] for k, st in cat_first_vs_rep.items()]

    # aggregates
    days_meta = []
    for d in DAYS:
        ps = data[d]
        by_tik = defaultdict(list)
        for p in ps:
            by_tik[p.tik].append(p)
        groups = defaultdict(list)
        gmap = {r["tik_id"]: r["group"] for r in ref}
        for p in ps:
            groups[gmap.get(p.tik, "unknown")].append(p)
        by_size = defaultdict(list)
        for p in ps:
            by_size[size_class(p.values["registered"])].append(p)
        days_meta.append({
            "date": d, "kind": P.DAYS[d]["kind"], "candidates": [{"id": c, "ru": CANDIDATES[c][0], "en": CANDIDATES[c][1], "color": CANDIDATES[c][2]}
                                                                    for c in cands_by_day[d]],
            "total": summary(ps, cands_by_day[d]),
            "by_tik": {t: summary(v, cands_by_day[d]) for t, v in by_tik.items()},
            "by_group": {g: summary(v, cands_by_day[d]) for g, v in groups.items()},
            "by_size": {s: summary(by_size[s], cands_by_day[d]) for s, _, _ in SIZE_CLASSES if by_size[s]},
            "special": {"uik": sum(1 for p in ps if is_special(p)), "registered": sum(p.values["registered"] for p in ps if is_special(p)),
                        "issued": sum(p.issued for p in ps if is_special(p))},
            "checks": dict(checks[d]), "failed_examples": {k: v[:10] for k, v in failed[d].items()}, "missing_values": missing[d],
            "tik_source": dict(Counter(p.tik_source for p in ps)), "coordinates": dict(coord_counts[d]),
        })
    corr = {"runoff_vs_first": {"runoff": dict(Counter(cat_run.values())), "first_only": dict(Counter(cat_first_vs_run.values()))},
            "repeat_vs_first": {"repeat": dict(Counter(cat_rep.values())), "first_only": dict(Counter(cat_first_vs_rep.values()))},
            "list_change_matched": {"n": len(reg_change), "median": statistics.median(reg_change), "sum_first": sum(a.values["registered"] for a, _ in matched),
                                    "sum_runoff": sum(b.values["registered"] for _, b in matched),
                                    "abs_gt_50": sum(1 for x in reg_change if abs(x) > 50),
                                    "quantiles": [statistics.quantiles(reg_change, n=20)[i] for i in (0, 4, 9, 14, 18)]},
            "tolerance": {"relative": LIST_TOL_REL, "absolute": LIST_TOL_ABS}}
    recon = []
    for d in DAYS:
        tot = days_meta[DAYS.index(d)]["total"]
        recon.append({"day": d, "check": "stage11_uik", "local": tot["uik"], "reference": STAGE11[d]["uik"], "ok": tot["uik"] == STAGE11[d]["uik"]})
        recon.append({"day": d, "check": "stage11_issued", "local": tot["issued"], "reference": STAGE11[d]["issued"], "ok": tot["issued"] == STAGE11[d]["issued"]})
        recon.append({"day": d, "check": "published_registered", "local": tot["registered"], "reference": PUBLISHED[d]["registered"],
                      "ok": tot["registered"] == PUBLISHED[d]["registered"]})
        recon.append({"day": d, "check": "published_turnout", "local": round(tot["turnout"], 4), "reference": PUBLISHED[d]["turnout"],
                      "ok": round(tot["turnout"], 4) == PUBLISHED[d]["turnout"]})
        for c, v in PUBLISHED[d].get("votes", {}).items():
            recon.append({"day": d, "check": f"published_votes:{c}", "local": tot["candidates"][c]["votes"], "reference": v,
                          "ok": tot["candidates"][c]["votes"] == v})
        for c, v in PUBLISHED[d].get("share_of_cast", {}).items():
            recon.append({"day": d, "check": f"published_share:{c}", "local": round(tot["candidates"][c]["of_boxes"], 4), "reference": v,
                          "ok": round(tot["candidates"][c]["of_boxes"], 4) == v})
        if "invalid" in PUBLISHED[d]:
            recon.append({"day": d, "check": "published_invalid", "local": tot["invalid"], "reference": PUBLISHED[d]["invalid"],
                          "ok": tot["invalid"] == PUBLISHED[d]["invalid"]})

    log("[voting2018] integer-percent models …")
    stats = {
        "integer_percent": integer_pct_suite(data, cands_by_day),
        "outliers": {"threshold": ROBUST_Z, "min_tik": MIN_TIK_FOR_Z,
                     "turnout": {d: sum(1 for k, z in z_turn.items() if k[0] == d and abs(z) > ROBUST_Z) for d in DAYS},
                     "turnout_change_runoff": sum(1 for z in z_dturn.values() if abs(z) > ROBUST_Z)},
        "sensitivity": sensitivity(data[FIRST], data[RUNOFF], cat_run, cands_by_day[RUNOFF]),
        "seed": SEED, "trials": TRIALS,
    }
    meta = {
        "title": {"ru": "Выборы губернатора Приморья 2018: три дня голосования в цифрах",
                  "en": "Primorsky Krai Gubernatorial Elections 2018: Three Voting Days in Numbers"},
        "days": days_meta, "tiks": [{"id": r["tik_id"], "ru": r["name_ru"], "en": r["name_en"], "group": r["group"], "official": r["official_name"]}
                                    for r in ref],
        "tik_points": tik_points(), "correspondence": corr, "reconciliation": recon,
        "sum_columns": {"ok": sum_ok, "n": sum_n}, "attribution": attrib,
        "file_meta": metas, "sources": source_files(),
        "params": {"special": {"max_size": SPECIAL_MAX_SIZE, "min_turnout": SPECIAL_MIN_TURNOUT}, "size_classes": [s for s, _, _ in SIZE_CLASSES],
                   "list_tolerance": corr["tolerance"], "robust_z": ROBUST_Z},
        "annulled_runoff": sorted(k[1] for k in annulled),
        "built": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
    }
    uik = {"columns": ["day", "tik", "uik", "registered", "received", "early", "in_room", "outside", "cancelled", "boxes", "invalid", "valid",
                       "votes", "special", "match", "lat", "lon", "coord", "z_turnout", "z_dturnout", "tik_source"],
           "candidates": {d: cand_index[d] for d in DAYS}, "rows": rows,
           "missing": {"columns": ["day", "tik", "uik", "status"], "rows": absent_rows}}
    OUT.mkdir(parents=True, exist_ok=True)
    man = {}
    for name, obj in (("meta.json", meta), ("uik.json", uik), ("stats.json", stats)):
        write_json(OUT / name, obj, decimals=6)
        man[name] = {"bytes": (OUT / name).stat().st_size, "sha256": hashlib.sha256((OUT / name).read_bytes()).hexdigest()}
    (OUT / "manifest.json").write_text(json.dumps({"built": meta["built"], "files": man}, indent=1), encoding="utf-8")
    bad = [r for r in recon if not r["ok"]]
    log(f"[voting2018] rows {len(rows)}, reconciliation {len(recon) - len(bad)}/{len(recon)} ok, annulled {len(annulled)}")
    return meta, uik, stats


if __name__ == "__main__":
    build()
