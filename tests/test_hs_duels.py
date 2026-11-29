"""hs-duels: deck-code parser, record statuses, statistics, the theoretical run model, the build and privacy.

Tests that need the local snapshot (data/raw/hs-duels, outside Git) are skipped when it is absent.
"""
import csv
import json
import math
import re
from pathlib import Path

import pytest

from src.hs_duels import codes as C
from src.hs_duels import metrics as M
from src.hs_duels.data import Run, classify, SNAPSHOT

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "web" / "reports" / "hs-duels" / "data"
PRIVATE = ROOT / "data" / "private" / "hs-duels" / "recorders.csv"
ENT = {"WR", "PR", "HN", "PL", "SH", "DR", "MG", "WL", "RG", "DH", "DB"}
needs_snapshot = pytest.mark.skipif(not (SNAPSHOT / "google_main.xlsx").exists(), reason="local snapshot not available")


# ------------------------------------------------------------------ model
@pytest.mark.parametrize("p", [0.3, 0.45, 0.5, 0.6, 0.692, 0.8])
def test_model_dp_equals_closed_form(p):
    m = M.run_model(p)
    for a, b in zip(m["dist"], M.closed_form_dist(p)):
        assert math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-15)
    assert math.isclose(sum(m["dist"]), 1.0, abs_tol=1e-12)
    assert m["reach_fight"][0] == 1.0 and len(m["reach_fight"]) == 14
    assert all(x >= y for x, y in zip(m["reach_fight"], m["reach_fight"][1:]))
    assert math.isclose(m["expected_fights"], sum(m["reach_fight"]), rel_tol=1e-12)   # E[N] = sum P(N >= n)
    assert math.isclose(m["reach_wins"][12], m["p12"])


def test_model_historical_rule_check():
    m = M.run_model(0.5)
    assert round(m["expected_wins"], 2) == 2.99          # owner's check: ~2.99 wins at 50 %
    assert math.isclose(m["dist"][0], 0.125)              # three straight losses
    assert m["expected_losses"] < 3


def test_wilson_and_bootstrap():
    k, n, p, lo, hi = M.wilson(50, 100)
    assert (k, n, p) == (50, 100, 0.5) and math.isclose(lo, 0.4038, abs_tol=1e-3) and math.isclose(hi, 0.5962, abs_tol=1e-3)
    assert M.wilson(0, 0) is None
    a = M.bootstrap_mean([1, 2, 3, 4, 5, 6])
    assert a == M.bootstrap_mean([1, 2, 3, 4, 5, 6]) and a[2] <= a[1] <= a[3]
    assert M.quartiles([1, 2, 3, 4, 5]) == [5, 2, 3, 4]


# ------------------------------------------------------------------ deck codes (grammar from the original post)
def test_parse_documented_examples():
    d = C.parse_player("PR24#sp_DVI_ROM_QD", ENT | {"QD"})
    assert d.status == "ok" and (d.cls, d.hero_power, d.treasure, d.feature) == ("PR", "PR2", "PR4", "PR#sp")
    assert d.passives == ["DVI", "ROM"] and d.super_treasure == "QD"
    w = C.parse_fight("WR23_CRG_SPD(9)", ENT)
    assert w.status == "ok" and w.win and w.turns == 9 and w.passives == ["CRG", "SPD"]
    l = C.parse_fight("!HN24#dr_ATN_RTT_QD(8)", ENT)
    assert l.status == "ok" and not l.win and l.super_treasure == "QD" and l.turns == 8


@pytest.mark.parametrize("code,kind", [("WR2__SPD(5)", "empty_component"), ("!WR2", "no_turns"), ("!WR21#lg_CRG()", "empty_turns"),
                                       ("!PL11-ds(5)", "wrong_separator"), ("!MG1_ARF#qu_(9)", "empty_component")])
def test_malformed_codes_keep_only_the_result(code, kind):
    d = C.parse_fight(code, ENT)
    assert d.status == "malformed:" + kind
    assert d.win == (not code.startswith("!"))
    assert d.cls is None and d.turns is None and d.passives == []      # nothing is guessed


def test_unknown_entity_is_flagged():
    assert C.parse_fight("ZZ1(5)", ENT).status == "unknown_entity"


# ------------------------------------------------------------------ record statuses and metric subsets
def _run(declared, results, mode="heroic", rewards=(100.0, 10.0, 40.0)):
    fights = [C.Deck(status="ok", win=w, cls="WR", turns=7) for w in results]
    r = Run(idx=0, source="main", is_author=True, date="2021-08-01", mode=mode, declared=declared,
            deck=C.parse_player("WR11", ENT), fights=fights, gold=rewards[0], dust=rewards[1], pack_dust=rewards[2])
    classify(r)
    return r


@pytest.mark.parametrize("declared,results,status,sets", [
    (2, [1, 0, 1, 0, 0], "complete", {"final", "fights", "sequence", "economy"}),
    (12, [1] * 12, "complete", {"final", "fights", "sequence", "economy"}),
    (12, [1, 0, 0], "partial_log", {"final", "economy"}),               # declared 12: the run ended there
    (11, [1] * 10 + [0, 0], "partial_log", set()),                     # declared < 12 with < 3 losses: unconfirmed
    (3, [1, 1, 1, 0, 0], "incomplete_consistent", {"fights"}),
    (6, [1] * 5 + [0, 0, 0], "contradictory", set()),                  # log ended with 3 losses at 5 wins
    (1, [1, 1, 0, 0], "contradictory", set()),                         # more recorded wins than declared
    (None, [0, 0, 0], "invalid_declared", set()),
])
def test_status_and_subsets(declared, results, status, sets):
    r = _run(declared, [bool(x) for x in results])
    assert r.status == status
    assert r.sets == sets


def test_economy_needs_heroic_and_all_rewards():
    assert "economy" not in _run(2, [1, 0, 1, 0, 0], mode="casual").sets
    assert "economy" not in _run(2, [1, 0, 1, 0, 0], rewards=(100.0, None, 40.0)).sets


# ------------------------------------------------------------------ build (local snapshot)
@pytest.fixture(scope="module")
def built():
    if not (SNAPSHOT / "google_main.xlsx").exists():
        pytest.skip("local snapshot not available")
    from src.hs_duels.build import build
    return build(log=lambda *a: None, write=False)


@pytest.fixture(scope="module")
def pub():
    return {n: json.loads((DATA / f"{n}.json").read_text(encoding="utf-8"))
            for n in ("meta", "stats", "patches", "economy", "quality", "manifest")}


@needs_snapshot
def test_published_json_matches_rebuild(built, pub):
    """The committed browser data are exactly what the pipeline produces from the locked snapshot."""
    for name in ("stats", "patches", "economy", "quality"):
        assert _close(json.loads(json.dumps(built[name])), pub[name]), name
    meta = dict(pub["meta"]); meta.pop("built")
    rebuilt = json.loads(json.dumps(built["meta"])); rebuilt.pop("built")
    assert _close(rebuilt, meta)


def _close(a, b):
    if isinstance(a, float) or isinstance(b, float):
        return a is not None and b is not None and math.isclose(float(a), float(b), abs_tol=1e-3)
    if isinstance(a, dict):
        return isinstance(b, dict) and set(map(str, a)) == set(map(str, b)) and all(_close(v, b[str(k)]) for k, v in a.items())
    if isinstance(a, (list, tuple)):
        return isinstance(b, list) and len(a) == len(b) and all(_close(x, y) for x, y in zip(a, b))
    return a == b


@needs_snapshot
def test_counts_and_subsets(built):
    q, meta = built["quality"], built["meta"]
    f = {x["step"]: x["runs"] for x in meta["funnel"]}
    # Stage 21b (D-HSD-1): the public funnel starts from the author's own records — nothing about other recorders
    assert list(f) == ["author_rows", "excluded_casual", "excluded_duplicates", "analytic_runs"]
    assert f["author_rows"] + f["excluded_casual"] + f["excluded_duplicates"] == f["analytic_runs"] == 260
    assert f["excluded_casual"] == -4 and "recorders" not in meta and "recorders" not in q
    assert sum(q["status"].values()) == 260
    assert q["sets"] == {"final": 250, "fights": 250, "sequence": 249, "economy": 250}
    s = built["stats"]["all"]
    assert sum(s["wins_dist"]) == s["n"]["final"] == 250
    assert sum(c[1] for c in s["class_wr"].values()) == s["n"]["fights"]
    assert sum(c[1] for c in s["matchups"].values()) == s["n"]["fights_opponent_ok"] == sum(s["opponents"].values())
    assert s["by_fight"][0][1] == s["n"]["sequence"] == s["reach"][0]
    assert all(a >= b for a, b in zip(s["reach"], s["reach"][1:]))
    assert sum(c[1] for c in s["by_fight"] if c) == sum(len(r.fights) for r in built["_runs"] if "sequence" in r.sets)
    # patch subsets partition the analytical runs
    assert sum(v["n"]["runs"] for k, v in built["stats"].items() if k != "all") == 260


@needs_snapshot
def test_reconciliation_and_reproduction(built):
    q = built["quality"]
    # Stage 21b (D-HSD-1): reproduction and reconciliation on the author's runs only
    assert q["s1_reproduction"]["winrate_both_perspectives"] == 0.5          # error E1 reproduced
    assert q["s1_reproduction"]["runs"] == q["s1_s2_sync"]["s1_runs"] == 246
    assert q["s1_s2_sync"]["exact_matches"] == 245 and q["s1_s2_sync"]["changed_fields"] == {"deck": 1}
    assert q["s1_s2_sync"]["s2_runs_after"] == 18 and "s2_after_all_author" not in q["s1_s2_sync"]


@needs_snapshot
def test_e17_passive_rules(built):
    s = built["stats"]["all"]
    runs = [r for r in built["_runs"] if "final" in r.sets and r.deck.status == "ok"]
    assert s["passives"]["_all"]["n_p1"] == sum(1 for r in runs if r.deck.passives and r.deck.passives[0] in built["_snap"].dicts["passive1"])
    # passive 2 only among runs with >= 1 win (0-3 runs never have it)
    assert s["passives"]["_all"]["n_p2"] <= sum(1 for r in runs if r.declared >= 1)
    assert all(len(r.deck.passives) <= 1 for r in runs if r.declared == 0)


@needs_snapshot
def test_e18_no_zero_before_first_observation(built):
    pt = built["patches"]
    keys = pt["keys"]
    for e, vals in pt["opponent_share"].items():
        first = pt["first_observed_patch"][e]
        for k, v in zip(keys, vals):
            if k < first:
                assert v is None, (e, k)
            else:
                assert v is not None, (e, k)


# ------------------------------------------------------------------ privacy (published artefacts)
def _nicknames():
    names = set()
    if PRIVATE.exists():
        with open(PRIVATE, encoding="utf-8") as f:
            names |= {r["nickname"] for r in csv.DictReader(f)}
    if (SNAPSHOT / "google_main.xlsx").exists():
        from src.common.xlsx import read_xlsx, sheet_records
        for fn, sheet in (("google_main.xlsx", "figths"), ("google_free.xlsx", "fights")):
            names |= {str(r.get("player", "")).strip() for r in sheet_records(read_xlsx(SNAPSHOT / fn)[sheet])}
    return {n for n in names if n}


def test_no_nicknames_in_publishable_files():
    names = _nicknames()
    if not names:
        pytest.skip("no local nickname list")
    roots = ["src", "web/reports/hs-duels", "tests", "_docs", "_diagnostics", "README.md", "start-report.cmd"]
    # A10 (blocking for a public release, owner decision pending): Stage 0 documents name the historical .xls
    # files, and one file name equals a nickname. They are listed here so that any NEW occurrence fails.
    a10_known = {Path("_docs/PROJECT_INVENTORY.md"), Path("_docs/PROJECT_TIMELINE.md")}
    hits = []
    for r in roots:
        p = ROOT / r
        files = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file() and f.suffix in {".py", ".js", ".json", ".html", ".md", ".css", ".cmd", ".txt", ".csv"}]
        for f in files:
            text = f.read_text(encoding="utf-8", errors="ignore")
            for n in names:
                if re.search(r"(?<![A-Za-z0-9])" + re.escape(n) + r"(?![A-Za-z0-9])", text, re.I):
                    if f.relative_to(ROOT) not in a10_known:
                        hits.append((str(f.relative_to(ROOT)), "<nickname>"))
    assert hits == [], hits


def test_published_data_has_no_identifiers_or_run_dates(pub):
    text = json.dumps(pub, ensure_ascii=False)
    assert not re.search(r'"(player|nickname|recorder_id|deck_code|deckCode|rating)"', text)
    assert not re.search(r"\bR0\d\b", text)
    dates = set(re.findall(r"\d{4}-\d{2}-\d{2}", text))
    allowed = set(pub["meta"]["period"]) | {p["date"] for p in pub["meta"]["patches"]} | {p["end"] for p in pub["meta"]["patches"] if p["end"]}
    allowed.add(pub["quality"]["s1_s2_sync"]["s1_snapshot_date"])      # last save of the historical PBIX (public, docs)
    built_day = pub["meta"]["built"][:10]
    assert dates <= allowed | {built_day, pub["manifest"]["built"][:10]}, dates - allowed


def test_only_author_runs_are_published(pub):
    """No aggregate mixes in other recorders (no 'all observations' variant exists to difference against)."""
    f = {x["step"]: x["runs"] for x in pub["meta"]["funnel"]}
    assert pub["stats"]["all"]["n"]["runs"] == f["analytic_runs"]
    assert set(pub["stats"]) == {"all"} | {p["key"] for p in pub["meta"]["patches"]}


def test_i18n_parity():
    ru = json.loads((ROOT / "web/reports/hs-duels/i18n/ru.json").read_text(encoding="utf-8"))
    en = json.loads((ROOT / "web/reports/hs-duels/i18n/en.json").read_text(encoding="utf-8"))
    assert set(ru) == set(en)
    for k in ru:
        assert set(re.findall(r"\{(\w+)\}", ru[k])) == set(re.findall(r"\{(\w+)\}", en[k])), k
