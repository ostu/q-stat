"""Reproducible build of the hs-duels report datasets.

    python -m src.hs_duels.build                 # verifies the snapshot against src/hs_duels/sources.lock.json
    python -m src.hs_duels.build --update-lock   # only after a reviewed re-snapshot

Input: the H1 snapshot in data/raw/hs-duels/snapshot_2026-11-26 (outside Git) and hs-duels/hs-duels.pbit (read-only,
to identify the author's runs). Output: web/reports/hs-duels/data/*.json — aggregates only. No nicknames, recorder
ids, deck codes of individual runs or exact run dates are written.

Analytical set (owner decisions H2–H4, privacy check in HS_DUELS_IMPLEMENTATION_REPORT §4): the author's heroic runs
from the main sheet (S2). Each metric then uses its own eligible subset (Run.sets): final result, fight-level,
sequence, economy — see data.classify().
"""
from __future__ import annotations

import collections
import datetime as dt
import hashlib
import sys
from pathlib import Path
from statistics import mean

from src.common import jsonio
from . import metrics as M
from .data import STANDARD_CLASSES, Snapshot, load

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "web" / "reports" / "hs-duels" / "data"
MIN_SHOW, MIN_SOLID = 20, 50          # owner decision H7 (fights; runs for run-level metrics)
ENTRY_GOLD = 150                      # heroic entry fee, as documented by the author in 2021
CLUSTER_REPS = 1000


def analytic_runs(snap: Snapshot) -> list:
    return [r for r in snap.runs if r.source == "main" and r.is_author and r.mode == "heroic"]


def funnel(snap: Snapshot) -> list[dict]:
    rows = snap.runs
    main = [r for r in rows if r.source == "main"]
    author = [r for r in main if r.is_author]
    heroic = [r for r in author if r.mode == "heroic"]
    return [
        {"step": "s2_rows", "runs": len(rows)},
        {"step": "excluded_free_sheet", "runs": -(len(rows) - len(main))},
        {"step": "excluded_other_recorders", "runs": -(len(main) - len(author))},
        {"step": "excluded_casual", "runs": -(len(author) - len(heroic))},
        {"step": "excluded_duplicates", "runs": 0},
        {"step": "analytic_runs", "runs": len(heroic)},
    ]


def _wr_cells(pairs) -> dict:
    """pairs: iterable of (key, win) -> {key: wilson} for every key (thresholds are applied by the UI and tests)."""
    acc = collections.defaultdict(lambda: [0, 0])
    for k, w in pairs:
        acc[k][0] += int(w)
        acc[k][1] += 1
    return {k: M.wilson(*v) for k, v in sorted(acc.items())}


def _runlevel(groups: dict) -> dict:
    """{key: [final wins]} -> {key: [n, mean, lo, hi]}; bootstrap only where the cell can be shown."""
    out = {}
    for k, vals in sorted(groups.items()):
        out[k] = M.bootstrap_mean(vals) if len(vals) >= MIN_SHOW else [len(vals), round(mean(vals), 3), None, None]
    return out


def stats(runs: list, dicts: dict) -> dict:
    final = [r for r in runs if "final" in r.sets]
    flog = [r for r in runs if "fights" in r.sets]
    seq = [r for r in runs if "sequence" in r.sets]
    fights = [(r, i, f) for r in flog for i, f in enumerate(r.fights, start=1)]
    pdeck_ok = lambda r: r.deck.status == "ok"  # noqa: E731
    wins_dist = [0] * 13
    for r in final:
        wins_dist[r.declared] += 1
    k = sum(1 for _, _, f in fights if f.win)
    n = len(fights)
    clusters = [(sum(1 for f in r.fights if f.win), len(r.fights)) for r in flog if r.fights]
    finals = [r.declared for r in final]
    out = {
        "n": {"runs": len(runs), "final": len(final), "fight_runs": len(flog), "sequence": len(seq), "fights": n,
              "fights_opponent_ok": sum(1 for _, _, f in fights if f.status == "ok")},
        "kpi": {
            "winrate": M.wilson(k, n),
            "winrate_cluster_ci": M.cluster_bootstrap_rate(clusters, reps=CLUSTER_REPS) if n else None,
            "mean_wins": M.bootstrap_mean(finals) if finals else None,
            "p12": M.wilson(wins_dist[12], len(final)) if final else None,
        },
        "wins_dist": wins_dist,
        # recorder's entity (class or special hero) — fights from consistent logs with a valid own deck code
        "class_wr": _wr_cells((r.deck.cls, f.win) for r, _, f in fights if pdeck_ok(r)),
        "matchups": _wr_cells((f"{r.deck.cls}|{f.cls}", f.win) for r, _, f in fights if pdeck_ok(r) and f.status == "ok"),
        "opponents": dict(collections.Counter(f.cls for _, _, f in fights if f.status == "ok").most_common()),
        "player_runs": dict(collections.Counter(r.deck.cls for r in runs if pdeck_ok(r)).most_common()),
    }
    # pre-run choices: valid for every fight of the run (chosen before fight 1)
    choices = {}
    for cls in sorted({r.deck.cls for r in flog if pdeck_ok(r)}):
        sub = [(r, f) for r, _, f in fights if pdeck_ok(r) and r.deck.cls == cls]
        choices[cls] = {
            "hp": _wr_cells((r.deck.hero_power, f.win) for r, f in sub if r.deck.hero_power in dicts["hero_power"]),
            "tr": _wr_cells((r.deck.treasure, f.win) for r, f in sub if r.deck.treasure in dicts["treasure"]),
            "feat": _wr_cells((r.deck.feature, f.win) for r, f in sub if r.deck.feature in dicts["feature"]),
        }
    # passives (E17): the deck code is the end state of the run and the moment of acquisition is not documented
    # reliably -> run level only, completed runs; passive 2 is compared among runs with >= 1 win (0-3 runs have one)
    def passives(sel):
        p1, p2 = collections.defaultdict(list), collections.defaultdict(list)
        for r in sel:
            ps = r.deck.passives
            if ps and ps[0] in dicts["passive1"]:
                p1[ps[0]].append(r.declared)
            if r.declared >= 1 and len(ps) == 2 and ps[1] in dicts["passive2"]:
                p2[ps[1]].append(r.declared)
        return {"p1": _runlevel(p1), "p2": _runlevel(p2),
                "n_p1": sum(len(v) for v in p1.values()), "n_p2": sum(len(v) for v in p2.values())}
    fin_ok = [r for r in final if pdeck_ok(r)]
    pas = {"_all": passives(fin_ok)}
    for cls in sorted({r.deck.cls for r in fin_ok}):
        pas[cls] = passives([r for r in fin_ok if r.deck.cls == cls])
    out["choices"] = choices
    out["passives"] = pas
    # sequence: complete logs only (survivorship is shown, not hidden)
    by_k = collections.defaultdict(lambda: [0, 0])
    for r in seq:
        for i, f in enumerate(r.fights, start=1):
            by_k[i][0] += int(f.win)
            by_k[i][1] += 1
    out["by_fight"] = [M.wilson(*by_k[i]) for i in range(1, 15)]
    out["reach"] = [sum(1 for r in seq if len(r.fights) >= i) for i in range(1, 15)]
    seq_fights = sum(len(r.fights) for r in seq)
    out["sequence_winrate"] = M.wilson(sum(by_k[i][0] for i in by_k), seq_fights) if seq_fights else None
    # duration
    turns_w = [f.turns for _, _, f in fights if f.status == "ok" and f.win]
    turns_l = [f.turns for _, _, f in fights if f.status == "ok" and not f.win]
    out["turns"] = {"win": dict(sorted(collections.Counter(turns_w).items())), "loss": dict(sorted(collections.Counter(turns_l).items())),
                    "q_win": M.quartiles(turns_w), "q_loss": M.quartiles(turns_l)}
    tb = collections.defaultdict(lambda: ([], []))
    for r, _, f in fights:
        if f.status == "ok" and pdeck_ok(r):
            tb[r.deck.cls][0 if f.win else 1].append(f.turns)
    out["turns_by_class"] = {c: {"win": M.quartiles(w), "loss": M.quartiles(l)} for c, (w, l) in sorted(tb.items())}
    return out


def patches_table(runs: list, snap: Snapshot) -> dict:
    rows = []
    for p in snap.patches:
        sub = [r for r in runs if r.patch == p["key"]]
        if not sub:
            continue
        fl = [f for r in sub if "fights" in r.sets for f in r.fights]
        fin = [r.declared for r in sub if "final" in r.sets]
        rows.append({"key": p["key"], "runs": len(sub), "final": len(fin), "fights": len(fl),
                     "winrate": M.wilson(sum(1 for f in fl if f.win), len(fl)) if fl else None,
                     "mean_wins": round(mean(fin), 3) if fin else None})
    # E18 — availability: an entity counts as available from the patch of its first observation in the analytical
    # set (lower bound, any role). Earlier patches get null ("not observed yet"), never 0.
    first = {}
    for r in sorted(runs, key=lambda r: r.date):
        ids = ([r.deck.cls] if r.deck.status == "ok" else []) + [f.cls for f in r.fights if f.status == "ok"]
        for e in ids:
            first.setdefault(e, r.date)
    keys = [row["key"] for row in rows]
    share = {}
    for e in sorted(first):
        vals = []
        for p in rows:
            pinfo = next(x for x in snap.patches if x["key"] == p["key"])
            end = pinfo["end"] or "9999-12-31"
            if end < first[e]:
                vals.append(None)
                continue
            opp = [f for r in runs if r.patch == p["key"] and "fights" in r.sets for f in r.fights if f.status == "ok"]
            vals.append([sum(1 for f in opp if f.cls == e), len(opp)])
        share[e] = vals
    # only the patch of the first observation is published (no exact run dates)
    first_patch = {e: next(p["key"] for p in rows if (next(x for x in snap.patches if x["key"] == p["key"])["end"] or "9999-12-31") >= d)
                   for e, d in first.items()}
    return {"rows": rows, "keys": keys, "first_observed_patch": first_patch, "opponent_share": share}


def economy(runs: list) -> dict:
    eco = [r for r in runs if "economy" in r.sets]
    by = collections.defaultdict(list)
    for r in eco:
        by[r.declared].append(r)
    per_k = []
    for kk in range(13):
        sub = by.get(kk, [])
        g = [r.gold for r in sub]
        d = [r.dust for r in sub]
        per_k.append({"wins": kk, "n": len(sub),
                      "gold": M.bootstrap_mean(g, seed=100 + kk) if g else None,
                      "gold_range": [min(g), max(g)] if g else None,
                      "dust": M.bootstrap_mean(d, seed=200 + kk) if d else None,
                      "dust_positive": M.wilson(sum(1 for x in d if x > 0), len(d)) if d else None,
                      "gold_ge_entry": M.wilson(sum(1 for x in g if x >= ENTRY_GOLD), len(g)) if g else None})
    gold = [r.gold for r in eco]
    pack = [r.pack_dust for r in eco]
    bins = collections.Counter(int(x // 25) * 25 for x in gold)
    return {
        "n": len(eco), "entry_gold": ENTRY_GOLD, "per_wins": per_k,
        "gold_hist": dict(sorted(bins.items())),
        "gold_ge_entry": M.wilson(sum(1 for x in gold if x >= ENTRY_GOLD), len(gold)) if gold else None,
        "gold_mean": M.bootstrap_mean(gold, seed=301) if gold else None,
        "dust_mean": M.bootstrap_mean([r.dust for r in eco], seed=302) if eco else None,
        "pack_dust": dict(collections.Counter(int(x) for x in pack).most_common()),
        "pack_dust_mean": M.bootstrap_mean(pack, seed=303) if pack else None,
        "pack_dust_exact_100": sum(1 for x in pack if x == 100),
        "all_wins_values_covered": all(row["n"] > 0 for row in per_k),
    }


def quality(snap: Snapshot, runs: list) -> dict:
    status_all = collections.Counter(r.status for r in runs)
    crosstab = collections.Counter()
    mismatch = collections.Counter()
    for r in runs:
        log_incomplete = r.rec_wins < 12 and r.rec_losses < 3
        crosstab[(r.status, "log_incomplete" if log_incomplete else "log_complete")] += 1
        if r.declared is not None and r.declared != r.rec_wins:
            mismatch[r.status] += 1
    fights_all = [f for r in runs for f in r.fights]
    code_status = collections.Counter(f.status for f in fights_all)
    unknown = collections.Counter()
    for r in runs:
        d = r.deck
        if d.status != "ok":
            unknown["player_deck_" + d.status] += 1
            continue
        for kind, val, dic in (("hero_power", d.hero_power, "hero_power"), ("treasure", d.treasure, "treasure"),
                               ("feature", d.feature, "feature")):
            if val and val not in snap.dicts[dic]:
                unknown["player_" + kind] += 1
        if d.passives and d.passives[0] not in snap.dicts["passive1"]:
            unknown["player_passive1"] += 1
        if len(d.passives) == 2 and d.passives[1] not in snap.dicts["passive2"]:
            unknown["player_passive2"] += 1
    passive_counts = collections.defaultdict(collections.Counter)
    for r in runs:
        if r.status == "complete" and r.deck.status == "ok":
            passive_counts[r.declared][len(r.deck.passives)] += 1
    super_t = sum(1 for r in runs if "final" in r.sets and r.deck.super_treasure)
    return {
        "status": dict(status_all),
        "status_by_log": {f"{a}|{b}": c for (a, b), c in sorted(crosstab.items())},
        "declared_vs_recorded_mismatch": dict(mismatch),
        "log_incomplete_total": sum(c for (a, b), c in crosstab.items() if b == "log_incomplete"),
        "sets": {s: sum(1 for r in runs if s in r.sets) for s in ("final", "fights", "sequence", "economy")},
        "fight_codes": {"total": len(fights_all), **dict(code_status)},
        "fight_codes_in_fight_set": dict(collections.Counter(f.status for r in runs if "fights" in r.sets for f in r.fights)),
        "unknown_ids": dict(unknown),
        "passives_by_final_wins": {str(k): dict(v) for k, v in sorted(passive_counts.items())},
        "runs_with_super_treasure": super_t,
        "turns_zero": sum(1 for r in runs if "fights" in r.sets for f in r.fights if f.status == "ok" and f.turns == 0),
        "s1_reproduction": snap.s1_repro,
        "s1_s2_sync": snap.sync,
        "recorders": snap.recorders,
    }


def build(log=print, write: bool = True) -> dict:
    snap = load()
    runs = analytic_runs(snap)
    patch_keys = [p["key"] for p in snap.patches if any(r.patch == p["key"] for r in runs)]
    st = {"all": stats(runs, snap.dicts)}
    for pk in patch_keys:
        st[pk] = stats([r for r in runs if r.patch == pk], snap.dicts)
    used = {"entities": set(), "hero_power": set(), "treasure": set(), "feature": set(), "passive1": set(), "passive2": set()}
    for r in runs:
        d = r.deck
        if d.status == "ok":
            used["entities"].add(d.cls)
            for kind, val in (("hero_power", d.hero_power), ("treasure", d.treasure), ("feature", d.feature)):
                if val in snap.dicts[kind]:
                    used[kind].add(val)
            if d.passives and d.passives[0] in snap.dicts["passive1"]:
                used["passive1"].add(d.passives[0])
            if len(d.passives) == 2 and d.passives[1] in snap.dicts["passive2"]:
                used["passive2"].add(d.passives[1])
        used["entities"].update(f.cls for f in r.fights if f.status == "ok")
    names = lambda kind, ids, ru="ruName", en="enName": {i: {"ru": snap.dicts[kind][i].get(ru) or i, "en": snap.dicts[kind][i].get(en) or snap.dicts[kind][i].get(ru) or i} for i in sorted(ids)}  # noqa: E731
    entities = {i: {**v, "kind": "class" if i in STANDARD_CLASSES else "special"} for i, v in names("classes", used["entities"]).items()}
    months = collections.Counter(r.date[:7] for r in runs)
    pt = patches_table(runs, snap)
    meta = {
        "built": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "period": [min(r.date for r in runs), max(r.date for r in runs)],
        "thresholds": {"min_show": MIN_SHOW, "min_solid": MIN_SOLID},
        "funnel": funnel(snap),
        "recorders": snap.recorders,
        "entities": entities,
        "dict": {"hero_power": names("hero_power", used["hero_power"]), "treasure": names("treasure", used["treasure"]),
                 "feature": names("feature", used["feature"], "ruDeckFeature", "enDeckFeature"),
                 "passive1": names("passive1", used["passive1"]), "passive2": names("passive2", used["passive2"])},
        "patches": [{**{k: p[k] for k in ("key", "date", "end", "num", "label", "preview", "note_ru", "note_en")},
                     "runs": sum(1 for r in runs if r.patch == p["key"])} for p in snap.patches if p["key"] in patch_keys],
        "runs_by_month": dict(sorted(months.items())),
        "sources": {name: v for name, v in snap.lock.items()},
        "entry_gold": ENTRY_GOLD,
    }
    out = {"meta": meta, "stats": st, "patches": pt, "economy": economy(runs), "quality": quality(snap, runs)}
    if write:
        OUT.mkdir(parents=True, exist_ok=True)
        sizes = {name: jsonio.write_json(OUT / f"{name}.json", obj) for name, obj in out.items()}
        manifest = {"built": meta["built"], "files": {}}
        for f in sorted(OUT.glob("*.json")):
            if f.name != "manifest.json":
                manifest["files"][f.name] = {"bytes": f.stat().st_size, "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
        jsonio.write_json(OUT / "manifest.json", manifest)
        for k, v in sizes.items():
            log(f"[export] {k}: {v / 1024:.0f} KB")
    out["_runs"] = runs
    out["_snap"] = snap
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if "--update-lock" in argv:
        from .data import verify_snapshot
        verify_snapshot(update=True)
    build()
    return 0


if __name__ == "__main__":
    sys.exit(main())
