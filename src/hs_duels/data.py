"""Loading, pseudonymisation and quality classification of the hs-duels snapshot (stdlib only).

Canonical source (owner decision H2): S2 — the main published Google sheet, snapshot 2026-11-26, including the
18 runs recorded after the last PBIX save. S1 (PBIX cache, 2022-05-01) is read only for reconciliation and for
reproducing the historical measures. S1 and S2 are never concatenated.

Nicknames are used in memory only: to tell the author's runs from the others (the author is the player saved
in the 'Player' slicer of the historical report) and to reconcile S1 with S2. No nickname, recorder id or
row-level date leaves this module; callers get anonymous Run objects.
"""
from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from src.common.xlsx import read_xlsx, sheet_records
from .codes import Deck, parse_fight, parse_player

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = ROOT / "data" / "raw" / "hs-duels" / "snapshot_2026-11-26"
PBIT = ROOT / "hs-duels" / "hs-duels.pbit"
LOCK = Path(__file__).with_name("sources.lock.json")
FIGHT_COLS = ["f%d" % k for k in range(1, 15)]
# The ten Hearthstone classes of 2021–2022; every other id of the 'classes' sheet is a special Duels hero.
STANDARD_CLASSES = ("DH", "DR", "HN", "MG", "PL", "PR", "RG", "SH", "WL", "WR")
LOCKED_FILES = ["google_main.xlsx", "google_free.xlsx", "hs-duels_2022-05-01.pbix",
                "pbix_cache/game.csv", "pbix_cache/fights.csv", "pbix_cache/_fTable.csv"]


class SnapshotError(RuntimeError):
    pass


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_snapshot(snapshot: Path = SNAPSHOT, lock_path: Path = LOCK, update: bool = False) -> dict:
    """Check every input against the SHA-256 lock (no URLs or document ids are stored in the lock)."""
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}
    out = {}
    for name in LOCKED_FILES:
        p = snapshot / name
        if not p.exists():
            raise SnapshotError(f"missing snapshot file {name}: run the H1 snapshot (see _diagnostics/hs-duels/README.md)")
        digest = sha256(p)
        if name in lock and not update and lock[name]["sha256"] != digest:
            raise SnapshotError(f"{name}: SHA-256 differs from src/hs_duels/sources.lock.json")
        out[name] = {"sha256": digest, "bytes": p.stat().st_size}
    if update or not lock:
        lock_path.write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def norm(v) -> str:
    s = "" if v is None else str(v).strip()
    if re.fullmatch(r"-?\d+\.0+", s):
        s = s.split(".")[0]
    return s


def norm_date(v) -> str:
    s = norm(v)
    if re.fullmatch(r"\d+(\.\d+)?", s) and float(s) > 30000:          # Excel serial date
        return (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(s)))).isoformat()
    m = re.match(r"(\d{4})[.\-/](\d{2})[.\-/](\d{2})", s)
    return "-".join(m.groups()) if m else s


def to_int(v) -> int | None:
    s = norm(v)
    return int(s) if re.fullmatch(r"-?\d+", s) else None


def to_num(v) -> float | None:
    s = norm(v)
    try:
        return float(s) if s else None
    except ValueError:
        return None


def author_nickname(pbit: Path = PBIT) -> str:
    """The player saved in the 'Player' slicer of the historical report (= the author, Stage 5 audit)."""
    layout = json.loads(zipfile.ZipFile(pbit).read("Report/Layout").decode("utf-16-le"))
    for s in layout["sections"]:
        for v in s["visualContainers"]:
            sv = json.loads(v["config"]).get("singleVisual", {})
            refs = [p["queryRef"] for p in sv.get("projections", {}).get("Values", [])]
            if sv.get("visualType") != "slicer" or "fights.player" not in refs:
                continue
            for g in sv.get("objects", {}).get("general", []):
                for w in g.get("properties", {}).get("filter", {}).get("filter", {}).get("Where", []):
                    vals = w.get("Condition", {}).get("In", {}).get("Values", [])
                    if vals:
                        return vals[0][0]["Literal"]["Value"].strip("'")
    raise SnapshotError("author slicer selection not found in hs-duels.pbit")


@dataclass
class Run:
    idx: int
    source: str                 # main | free
    is_author: bool
    date: str
    mode: str
    declared: int | None
    deck: Deck
    fights: list[Deck]
    gold: float | None
    dust: float | None
    pack_dust: float | None
    patch: str = ""             # patch key (start date)
    rec_wins: int = 0
    rec_losses: int = 0
    status: str = ""            # complete | incomplete_consistent | partial_log | contradictory | invalid_declared | impossible
    sets: set = field(default_factory=set)

    @property
    def final_wins(self) -> int | None:
        return self.declared if "final" in self.sets else None


def classify(run: Run) -> None:
    w = sum(1 for f in run.fights if f.win)
    l = len(run.fights) - w
    run.rec_wins, run.rec_losses = w, l
    d = run.declared
    if d is None or not 0 <= d <= 12:
        run.status = "invalid_declared"
    elif w > 12 or l > 3:
        run.status = "impossible"
    elif w == d and (w == 12 or l == 3):
        run.status = "complete"
    elif w == d:
        run.status = "incomplete_consistent"
    elif w <= d and ((d == 12 and l <= 2) or (d < 12 and l < 3)):
        run.status = "partial_log"          # fights missing from the log, nothing contradicts the declared result
    else:
        run.status = "contradictory"
    s = set()
    # final result confirmed: complete log, or a partial log whose declared result is 12 wins (a run ends there)
    if run.status == "complete" or (run.status == "partial_log" and d == 12):
        s.add("final")
    # fight-level statistics: logs consistent with the declared result (no missing or mis-marked fights)
    if run.status in ("complete", "incomplete_consistent"):
        s.add("fights")
    # fight-order (sequence / survival) statistics: complete and consistent logs only
    if run.status == "complete":
        s.add("sequence")
    if "final" in s and run.mode == "heroic" and None not in (run.gold, run.dust, run.pack_dust):
        s.add("economy")
    run.sets = s


@dataclass
class Snapshot:
    runs: list[Run]                     # all S2 rows (main + free), anonymous
    dicts: dict                         # dictionaries from the main sheet
    patches: list[dict]
    entity_ids: set
    sync: dict                          # S1 <-> S2 reconciliation (counts only)
    s1_repro: dict                      # historical measures reproduced on S1
    recorders: dict                     # counts only: {"author": 1, "other_main": n, "free": n}
    lock: dict


def _dict(rows, key="id"):
    out = {}
    for r in sheet_records(rows):
        k = norm(r.get(key))
        if k:
            out[k] = {kk: norm(v) for kk, v in r.items()}
    return out


def _patches(rows) -> list[dict]:
    out = []
    for r in sheet_records(rows):
        d = norm_date(r.get("patchDate"))
        num = norm(r.get("num"))
        if not d or not num:
            continue
        if re.fullmatch(r"\d+", num):
            num += ".0"
        ru, en = norm(r.get("ruNote")), norm(r.get("enNote"))
        preview = "анонс" in ru.lower() or "preview" in en.lower()
        out.append({"key": d, "date": d, "num": num, "preview": preview, "note_ru": ru, "note_en": en})
    out.sort(key=lambda p: p["date"])
    for i, p in enumerate(out):
        p["end"] = (dt.date.fromisoformat(out[i + 1]["date"]) - dt.timedelta(days=1)).isoformat() if i + 1 < len(out) else None
        p["label"] = p["num"] + (" (preview)" if p["preview"] else "")
    return out


def patch_of(date: str, patches: list[dict]) -> str:
    key = ""
    for p in patches:
        if p["date"] <= date:
            key = p["key"]
    return key


def _run_key(r: dict) -> tuple:
    cols = ["player", "duelDate", "deck", "wins"] + FIGHT_COLS + ["mode", "gold", "dust", "packsDust"]
    return tuple(norm_date(r.get(c)) if c == "duelDate" else norm(r.get(c)) for c in cols)


def _read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _s1(snapshot: Path, author: str) -> tuple[list[dict], dict]:
    """S1 runs (for reconciliation) and the original measures recomputed from the cached tables."""
    cache = snapshot / "pbix_cache"
    game = [r for r in _read_csv(cache / "game.csv") if norm(r.get("player"))]
    fights = _read_csv(cache / "fights.csv")
    ft = [r for r in _read_csv(cache / "_fTable.csv") if r.get("language") == "ru"]
    pf = [r for r in fights if r.get("deck") == "playerDeck"]
    gi_author = {norm(r["gIndex"]) for r in game if norm(r["player"]) == author}
    pfa = [r for r in pf if norm(r["gIndex"]) in gi_author]
    rate = lambda rows: sum(int(norm(r["win"])) for r in rows) / len(rows)  # noqa: E731
    repro = {
        "runs": len(game), "fights_player_perspective": len(pf),
        "winrate_both_perspectives": round(rate(ft), 4),
        "winrate_player_perspective": round(rate(pf), 4),
        "avg_wins_per_run": round(sum(int(norm(r["wins"])) for r in game) / len(game), 3),
        "saved_state_author_runs": len(gi_author), "saved_state_author_winrate": round(rate(pfa), 4),
    }
    return game, repro


def load(snapshot: Path = SNAPSHOT, pbit: Path = PBIT, verify: bool = True) -> Snapshot:
    lock = verify_snapshot(snapshot) if verify else {}
    author = author_nickname(pbit)
    main = read_xlsx(snapshot / "google_main.xlsx")
    free = read_xlsx(snapshot / "google_free.xlsx")
    dicts = {
        "classes": _dict(main["classes"]), "hero_power": _dict(main["hero-power"]), "treasure": _dict(main["treasure"]),
        "feature": _dict(main["decks"]), "passive1": _dict(main["passive1"]), "passive2": _dict(main["passive2"]),
        "super_treasure": _dict(main["super-treasure"]),
    }
    patches = _patches(main["patches"])
    entity_ids = set(dicts["classes"])
    raw_main = [r for r in sheet_records(main["figths"]) if norm(r.get("player"))]
    raw_free = [r for r in sheet_records(free["fights"]) if norm(r.get("player"))]
    others = {norm(r["player"]) for r in raw_main} - {author}
    runs = []
    for source, rows in (("main", raw_main), ("free", raw_free)):
        for r in rows:
            run = Run(idx=len(runs), source=source, is_author=(source == "main" and norm(r["player"]) == author),
                      date=norm_date(r.get("duelDate")), mode=norm(r.get("mode")).lower(), declared=to_int(r.get("wins")),
                      deck=parse_player(norm(r.get("deck")), entity_ids),
                      fights=[parse_fight(norm(r[c]), entity_ids) for c in FIGHT_COLS if norm(r.get(c))],
                      gold=to_num(r.get("gold")), dust=to_num(r.get("dust")), pack_dust=to_num(r.get("packsDust")))
            run.patch = patch_of(run.date, patches)
            classify(run)
            runs.append(run)
    # S1 <-> S2 (same nickname-based keys as the Stage 5 diagnostics; only counts are kept)
    s1_game, repro = _s1(snapshot, author)
    s1_max = max(norm_date(r["duelDate"]) for r in s1_game)
    k1 = {}
    for r in s1_game:
        k1[_run_key(r)] = k1.get(_run_key(r), 0) + 1
    s2_upto = [r for r in raw_main + raw_free if norm_date(r.get("duelDate")) <= s1_max]
    k2 = {}
    for r in s2_upto:
        k2[_run_key(r)] = k2.get(_run_key(r), 0) + 1
    exact = sum(min(c, k2.get(k, 0)) for k, c in k1.items())
    after = [r for r in raw_main + raw_free if norm_date(r.get("duelDate")) > s1_max]
    loose = lambda r: (norm(r["player"]), norm_date(r.get("duelDate")))  # noqa: E731
    changed_fields = {}
    s2_unmatched = [r for r in s2_upto if k1.get(_run_key(r), 0) == 0]
    for r1 in [r for r in s1_game if k2.get(_run_key(r), 0) == 0]:
        cand = [r2 for r2 in s2_unmatched if loose(r2) == loose(r1)]
        if len(cand) == 1:
            a, b = _run_key(r1), _run_key(cand[0])
            cols = ["player", "duelDate", "deck", "wins"] + FIGHT_COLS + ["mode", "gold", "dust", "packsDust"]
            for i, c in enumerate(cols):
                if a[i] != b[i]:
                    changed_fields[c] = changed_fields.get(c, 0) + 1
    sync = {"s1_runs": len(s1_game), "s1_snapshot_date": "2022-05-01",   # PBIX last save (ZIP metadata, Stage 5 audit) "s2_runs_upto_s1_last_date": len(s2_upto),
            "exact_matches": exact, "s1_only": len(s1_game) - exact, "s2_only_upto": len(s2_upto) - exact,
            "changed_fields": changed_fields, "s2_runs_after": len(after),
            # months only: exact dates of individual runs are not published
            "s2_after_months": sorted({norm_date(r["duelDate"])[:7] for r in after}),
            "s2_after_all_author": all(norm(r["player"]) == author for r in after)}
    recorders = {"author": 1, "other_main": len(others),
                 "free": len({norm(r["player"]) for r in raw_free}),
                 "other_main_runs": sum(1 for r in raw_main if norm(r["player"]) != author)}
    del author, others
    return Snapshot(runs=runs, dicts=dicts, patches=patches, entity_ids=entity_ids, sync=sync, s1_repro=repro,
                    recorders=recorders, lock=lock)
