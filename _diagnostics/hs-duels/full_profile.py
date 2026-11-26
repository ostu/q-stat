"""hs-duels, decision H1 (S1 + S2): profile of the full historical dataset, S1 <-> S2 reconciliation,
reproduction of the original measures. Uses pandas from the pbixray target dir (read-only).

Usage:
    python -I -X utf8 _diagnostics/hs-duels/full_profile.py <pkgs dir> <snapshot dir> <hs-duels dir> \
        > _diagnostics/hs-duels/full_profile.json

Side effect (outside Git): writes <repo>/data/private/hs-duels/recorders.csv — the only place where a
nickname is linked to its pseudonym. Recorder ids are assigned by order of the first run (R01, R02, ...),
never derived from the nickname. Output to stdout contains no nicknames and no recorder ids
in combination with dates or decks; per-category figures other than counts are given only for the author.
"""
import collections
import csv
import datetime
import json
import math
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from _readers import read_xlsx  # noqa: E402
from profile_local import CODE, PLAYER_CODE, classify_bad  # noqa: E402

FIGHT_COLS = ["f%d" % k for k in range(1, 15)]
KEY_COLS = ["player", "duelDate", "deck", "wins"] + FIGHT_COLS + ["mode", "gold", "dust", "packsDust"]


def norm(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    s = str(v).strip()
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def norm_date(v):
    s = norm(v)
    if not s:
        return ""
    if re.fullmatch(r"\d+(\.\d+)?", s) and float(s) > 30000:  # Excel serial
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(float(s)))).isoformat()
    m = re.match(r"(\d{4})[.\-/](\d{2})[.\-/](\d{2})", s)
    return "-".join(m.groups()) if m else s


def sheet_rows(rows):
    header = rows[0][1]
    out = []
    for _, r in rows[1:]:
        rec = {header[k]: v for k, v in r.items() if k in header}
        if rec.get("player"):
            out.append(rec)
    return out


def run_key(r):
    return tuple(norm_date(r.get(c)) if c == "duelDate" else norm(r.get(c)) for c in KEY_COLS)


def wilson(k, n, z=1.96):
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(p, 4), round(c - h, 4), round(c + h, 4)]


def saved_slicer_player(pbit):
    layout = json.loads(zipfile.ZipFile(pbit).read("Report/Layout").decode("utf-16-le"))
    for s in layout["sections"]:
        for v in s["visualContainers"]:
            sv = json.loads(v["config"]).get("singleVisual", {})
            refs = [p["queryRef"] for p in sv.get("projections", {}).get("Values", [])]
            if sv.get("visualType") == "slicer" and "fights.player" in refs:
                # only the saved selection (general.filter), not formatting literals such as 'Dropdown'
                for g in sv.get("objects", {}).get("general", []):
                    flt = g.get("properties", {}).get("filter", {}).get("filter", {})
                    for w in flt.get("Where", []):
                        vals = w.get("Condition", {}).get("In", {}).get("Values", [])
                        if vals:
                            return vals[0][0]["Literal"]["Value"].strip("'")
    return None


def main(pkgs, snap, src):
    sys.path.insert(0, os.path.abspath(pkgs))
    import pandas as pd  # noqa: E402

    cache = os.path.join(snap, "pbix_cache")
    game = pd.read_csv(os.path.join(cache, "game.csv"), dtype=str)
    patches = pd.read_csv(os.path.join(cache, "patches.csv"), dtype=str)
    dicts = {n: pd.read_csv(os.path.join(cache, n + ".csv"), dtype=str)
             for n in ("classes", "hero-power", "treasure", "decks", "passive1", "passive2", "super-treasure")}
    empty_rows = int(game["player"].isna().sum())
    runs = [r for r in game.to_dict("records") if isinstance(r.get("player"), str)]

    main_wb, _ = read_xlsx(os.path.join(snap, "google_main.xlsx"))
    free_wb, _ = read_xlsx(os.path.join(snap, "google_free.xlsx"))
    s2_main = sheet_rows(main_wb["figths"])
    s2_free = sheet_rows(free_wb["fights"])
    free_players = {r.get("A") for _, r in free_wb["players"][1:] if r.get("A")}
    author = saved_slicer_player(os.path.join(src, "hs-duels.pbit"))

    # ---------------------------------------------------------------- pseudonyms (private, outside Git)
    first = {}
    for r in runs + s2_main + s2_free:
        p, d = norm(r["player"]), norm_date(r.get("duelDate"))
        if d and (p not in first or d < first[p]):
            first[p] = d
    order = sorted(first, key=lambda p: (first[p], p))
    rid = {p: "R%02d" % (i + 1) for i, p in enumerate(order)}
    cat = {p: ("author" if p == author else "community" if p in free_players else "other_main_sheet") for p in order}
    priv = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(snap))), "..", "private", "hs-duels")
    priv = os.path.normpath(priv)
    os.makedirs(priv, exist_ok=True)
    with open(os.path.join(priv, "recorders.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["recorder_id", "category", "nickname"])
        for p in order:
            w.writerow([rid[p], cat[p], p])

    # ---------------------------------------------------------------- run / fight level parsing (S1)
    pnum = {norm_date(d): n for d, n in zip(patches["patchDate"], patches["num"]) if isinstance(d, str)}
    known = {
        "class": set(dicts["classes"]["id"]), "hp": set(dicts["hero-power"]["id"]),
        "tr": set(dicts["treasure"]["id"]), "feat": set(dicts["decks"]["id"]),
        "p1p2": set(dicts["passive1"]["id"]) | set(dicts["passive2"]["id"]),
        "st": set(dicts["super-treasure"]["id"]),
    }

    def unknown_ids(m, side):
        c = m.group("cls")
        res = []
        if c not in known["class"]:
            res.append("class")
        if m.group("hp") and c + m.group("hp") not in known["hp"]:
            res.append("hero_power")
        if m.group("tr") and c + m.group("tr") not in known["tr"]:
            res.append("treasure")
        if m.group("feat") and c + "#" + m.group("feat") not in known["feat"]:
            res.append("deck_feature")
        for x in [x for x in m.group("p").split("_") if x]:
            if x not in known["p1p2"]:
                res.append("passive")
        if m.group("st") and m.group("st") not in known["st"]:
            res.append("super_treasure")
        return [side + ":" + u for u in res]

    stats = collections.Counter()
    bad_kinds = collections.Counter()
    unk = collections.Counter()
    comp = collections.Counter()
    by_cat = collections.defaultdict(lambda: collections.Counter())
    by_month = collections.Counter()
    by_patch = collections.Counter()
    ends = collections.Counter()
    fight_at = collections.Counter()
    wins_at = collections.Counter()
    turns_all = []
    class_fights = collections.Counter()
    matchup = collections.Counter()
    p1_by_class = collections.Counter()
    pair_by_class = collections.Counter()
    hp_by_class = collections.Counter()
    for r in runs:
        p = norm(r["player"])
        c = cat[p]
        d = norm_date(r["duelDate"])
        by_month[d[:7]] += 1
        by_patch[pnum.get(d, "none")] += 1
        by_cat[c]["runs"] += 1
        pm = PLAYER_CODE.match(norm(r["deck"]))
        if not pm:
            stats["player_code_malformed"] += 1
        else:
            unk.update(unknown_ids(pm, "player"))
        fs = [norm(r[k]) for k in FIGHT_COLS if norm(r[k])]
        w = sum(not f.startswith("!") for f in fs)
        lost = len(fs) - w
        ends["%d-%d" % (w, lost)] += 1
        if norm(r["wins"]) != str(w):
            stats["wins_field_mismatch"] += 1
        if w < 12 and lost < 3:
            stats["incomplete_recording"] += 1
        if w > 12 or lost > 3:
            stats["impossible_record"] += 1
        pcls = norm(r["deck"])[:2]
        passives = [x for x in pm.group("p").split("_") if x] if pm else []
        for i, f in enumerate(fs, start=1):
            stats["fights"] += 1
            by_cat[c]["fights"] += 1
            win = not f.startswith("!")
            fight_at[i] += 1
            wins_at[i] += win
            m = CODE.match(f)
            if not m or not m.group("turns"):
                stats["fight_code_malformed"] += 1
                bad_kinds[classify_bad(f)] += 1
            if m:
                if m.group("turns"):
                    turns_all.append(int(m.group("turns")))
                unk.update(unknown_ids(m, "opponent"))
                comp["hero_power"] += bool(m.group("hp"))
                comp["treasure"] += bool(m.group("tr"))
                comp["deck_feature"] += bool(m.group("feat"))
                comp["passives_%d" % len([x for x in m.group("p").split("_") if x])] += 1
                matchup[(pcls, m.group("cls"))] += 1
            class_fights[pcls] += 1
            if i > 1 and passives:
                p1_by_class[(pcls, passives[0])] += 1
            if i > 3 and len(passives) == 2:
                pair_by_class[(pcls, tuple(passives))] += 1
            if pm and pm.group("hp"):
                hp_by_class[(pcls, pm.group("hp"))] += 1

    def thresholds(counter):
        vals = list(counter.values())
        return {"cells": len(vals), "n_ge_20": sum(v >= 20 for v in vals), "n_ge_50": sum(v >= 50 for v in vals),
                "max_n": max(vals) if vals else 0}

    # ---------------------------------------------------------------- original measures (reproduction)
    def money(rows):
        n = len(rows)
        g = sum(float(norm(r["gold"]) or 0) for r in rows)
        d = sum(float(norm(r["dust"]) or 0) for r in rows)
        pk = sum(float(norm(r["packsDust"]) or 0) for r in rows)
        return {"runs": n, "goldDustPackDust_total": g + d + pk - 150 * n,
                "goldDustPackDust_avg": round((g + d + pk - 150 * n) / n, 1) if n else None,
                "goldDustPackGold_total": g + d - 50 * n,
                "goldDustPackGold_avg": round((g + d - 50 * n) / n, 1) if n else None}

    fights_tbl = pd.read_csv(os.path.join(cache, "fights.csv"), dtype={"win": "Int64"})
    ft = pd.read_csv(os.path.join(cache, "_fTable.csv"))
    ru = ft[ft["language"] == "ru"]
    pf = fights_tbl[fights_tbl["deck"] == "playerDeck"]
    author_runs = [r for r in runs if norm(r["player"]) == author]
    a_g = {norm(r["gIndex"]) for r in author_runs}
    pf_a = pf[pf["gIndex"].astype(str).isin(a_g)]
    heroic = [r for r in runs if norm(r["mode"]) == "heroic"]
    repro = {
        "fTable_ru_rows": int(len(ru)), "fTable_rows_total": int(len(ft)),
        "winrate_both_perspectives_all": round(float(ru["win"].mean()), 4),
        "winrate_player_perspective_all": wilson(int(pf["win"].sum()), int(len(pf))),
        "avg_wins_per_run_all": round(sum(float(r["wins"]) for r in runs) / len(runs), 3),
        "saved_state_author_playerDeck": {
            "runs": len(author_runs), "fights": int(len(pf_a)),
            "winrate": wilson(int(pf_a["win"].sum()), int(len(pf_a))),
            "avg_wins_per_run": round(sum(float(r["wins"]) for r in author_runs) / len(author_runs), 3),
        },
        "economy_original_all_runs": money(runs),
        "economy_heroic_only": money(heroic),
        "economy_heroic_author_only": money([r for r in heroic if norm(r["player"]) == author]),
        "mirror_check_matrix_both_perspectives": "symmetric by construction",
    }

    # ---------------------------------------------------------------- S1 <-> S2
    max_s1 = max(norm_date(r["duelDate"]) for r in runs)
    s1_keys = collections.Counter(run_key(r) for r in runs)
    s2_all = s2_main + s2_free
    s2_upto = [r for r in s2_all if norm_date(r.get("duelDate")) <= max_s1]
    s2_after = [r for r in s2_all if norm_date(r.get("duelDate")) > max_s1]
    s2_keys = collections.Counter(run_key(r) for r in s2_upto)
    only_s1 = sum((s1_keys - s2_keys).values())
    only_s2 = sum((s2_keys - s1_keys).values())
    loose = lambda r: (norm(r["player"]), norm_date(r.get("duelDate")), norm(r.get("deck")))  # noqa: E731
    l1 = collections.Counter(loose(r) for r in runs)
    l2 = collections.Counter(loose(r) for r in s2_upto)
    changed_fields = collections.Counter()
    s2_by_loose = {loose(r): r for r in s2_upto}
    for r in runs:
        if s1_keys[run_key(r)] and not s2_keys[run_key(r)] and loose(r) in s2_by_loose:
            o = s2_by_loose[loose(r)]
            for c in KEY_COLS:
                a = norm_date(r.get(c)) if c == "duelDate" else norm(r.get(c))
                b = norm_date(o.get(c)) if c == "duelDate" else norm(o.get(c))
                if a != b:
                    changed_fields[c] += 1
    dict_sizes = {}
    for n, sheet in (("classes", "classes"), ("hero-power", "hero-power"), ("treasure", "treasure"), ("decks", "decks"),
                     ("passive1", "passive1"), ("passive2", "passive2"), ("super-treasure", "super-treasure"),
                     ("patches", "patches")):
        s2n = len([r for _, r in main_wb[sheet][1:] if r.get("A")]) if sheet in main_wb else None
        s1n = len(dicts[n]) if n in dicts else int(patches["ruNote"].notna().sum())
        dict_sizes[n] = {"s1_pbix_cache": s1n, "s2_google_2026": s2n}
    dup_runs = sum(c - 1 for c in s1_keys.values() if c > 1)
    cross_dup = len({run_key(r)[1:] for r in s2_free} & {run_key(r)[1:] for r in s2_main})

    out = {
        "sources": {"S1": "hs-duels.pbix cache, last save 2022-05-01", "S2": "two published Google sheets, 2026-11-26"},
        "s1_inventory": {
            "game_rows_total": int(len(game)), "game_empty_rows": empty_rows, "runs": len(runs),
            "fights_player_perspective": stats["fights"], "fights_table_rows": int(len(fights_tbl)),
            "date_min": min(norm_date(r["duelDate"]) for r in runs), "date_max": max_s1,
            "modes": dict(collections.Counter(norm(r["mode"]) for r in runs)),
            "recorders_total": len({norm(r["player"]) for r in runs}),
            "recorders_by_category": dict(collections.Counter(cat[p] for p in {norm(r["player"]) for r in runs})),
            "runs_fights_by_category": {k: dict(v) for k, v in by_cat.items()},
            "author_identified_by": "saved selection of the 'Player' slicer in Report/Layout",
            "runs_by_month": dict(sorted(by_month.items())),
            "runs_by_patch": dict(sorted(by_patch.items(), key=lambda kv: kv[0])),
            "patches_covered": len([k for k in by_patch if k != "none"]),
        },
        "s1_quality": {
            "player_code_malformed": stats["player_code_malformed"],
            "fight_code_malformed": stats["fight_code_malformed"],
            "fight_code_malformed_share": round(stats["fight_code_malformed"] / stats["fights"], 4),
            "fight_code_malformed_kinds": dict(bad_kinds),
            "unknown_dictionary_ids": dict(unk),
            "wins_field_mismatch": stats["wins_field_mismatch"],
            "incomplete_recording": stats["incomplete_recording"],
            "impossible_record": stats["impossible_record"],
            "exact_duplicate_runs": dup_runs,
            "free_vs_main_duplicates_in_s2": cross_dup,
            "run_end_states": dict(sorted(ends.items(), key=lambda kv: [int(x) for x in kv[0].split("-")])),
            "opponent_components_present": dict(comp),
            "turns": {"n": len(turns_all), "missing": stats["fights"] - len(turns_all),
                      "min": min(turns_all), "max": max(turns_all),
                      "median": sorted(turns_all)[len(turns_all) // 2]},
        },
        "s1_sample_size_feasibility": {
            "fights_by_player_class": dict(class_fights.most_common()),
            "matchup_cells_player_x_opponent_class": thresholds(matchup),
            "passive1_by_class_fights_after_1": thresholds(p1_by_class),
            "passive_pair_by_class_fights_after_3": thresholds(pair_by_class),
            "hero_power_by_class": thresholds(hp_by_class),
            "fights_reaching_k": {k: fight_at[k] for k in sorted(fight_at)},
            "winrate_by_fight_number": {k: wilson(wins_at[k], fight_at[k]) for k in sorted(fight_at)},
        },
        "reproduction_original_measures": repro,
        "s1_vs_s2": {
            "s2_runs_main": len(s2_main), "s2_runs_free": len(s2_free),
            "s2_runs_upto_s1_max_date": len(s2_upto), "s2_runs_after_s1_max_date": len(s2_after),
            "s2_after_date_range": [min(norm_date(r["duelDate"]) for r in s2_after),
                                    max(norm_date(r["duelDate"]) for r in s2_after)] if s2_after else None,
            "exact_match_runs": sum((s1_keys & s2_keys).values()),
            "only_in_s1": only_s1, "only_in_s2_upto_date": only_s2,
            "loose_match_player_date_deck": sum((l1 & l2).values()),
            "changed_fields_in_loose_matches": dict(changed_fields),
            "dictionary_sizes": dict_sizes,
        },
    }
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main(*sys.argv[1:4])
