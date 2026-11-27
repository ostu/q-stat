"""Loading and checking the historical protocol exports of the 2018 Primorsky Krai gubernatorial elections.

Read-only: voting2018/ (historical directory, never modified, SHA-256 pinned in sources.json via build.py).

Three electoral events:
- 2018-09-09 first round  — 38 per-ТИК exports «Сводная таблица результатов выборов» (voting20180909/*.xls);
- 2018-09-16 runoff       — 38 per-ТИК exports (voting20180916/*.xls); results later declared invalid;
- 2018-12-16 repeat election — one summary workbook without ТИК (voting20181216/Voting20181216.xlsx).
Protocol lines (federal law 67-FZ form): 1 registered … 12 unaccounted; then one line per candidate.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from src.common.xls import read_xls
from src.common.xlsx import read_xlsx

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "voting2018"
REF = Path(__file__).with_name("tik_reference.csv")

LINES = ["registered", "received", "early", "in_room", "outside", "cancelled", "portable", "stationary", "invalid", "valid",
         "lost", "unaccounted"]
LABELS = {  # protocol line text (normalised) → key
    "число избирателей, внесенных в список на момент окончания голосования": "registered",
    "число избирательных бюллетеней, полученных участковой избирательной комиссией": "received",
    "число избирательных бюллетеней, выданных избирателям, проголосовавшим досрочно": "early",
    "число избирательных бюллетеней, выданных избирателям в помещении для голосования в день голосования": "in_room",
    "число избирательных бюллетеней, выданных избирателям, проголосовавшим вне помещения для голосования в день голосования": "outside",
    "число погашенных избирательных бюллетеней": "cancelled",
    "число избирательных бюллетеней, содержащихся в переносных ящиках для голосования": "portable",
    "число избирательных бюллетеней, содержащихся в стационарных ящиках для голосования": "stationary",
    "число недействительных избирательных бюллетеней": "invalid",
    "число действительных избирательных бюллетеней": "valid",
    "число утраченных избирательных бюллетеней": "lost",
    "число избирательных бюллетеней, не учтенных при получении": "unaccounted",
}
DAYS = {
    "2018-09-09": {"kind": "first", "folder": "voting20180909", "title": "Досрочные выборы Губернатора Приморского края"},
    "2018-09-16": {"kind": "runoff", "folder": "voting20180916", "title": "Повторное голосование на досрочных выборах Губернатора Приморского края"},
    "2018-12-16": {"kind": "repeat", "folder": "voting20181216", "title": None},
}


def norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "")).strip().lower()


def to_int(v):
    if v is None or str(v).strip() == "":
        return None
    return int(round(float(str(v).replace(",", ".").replace("%", ""))))


def uik_number(label: str) -> int:
    m = re.search(r"№\s*(\d+)", str(label))
    if not m:
        raise ValueError(f"not a УИК label: {label!r}")
    return int(m.group(1))


@dataclass
class Protocol:
    day: str
    uik: int
    tik: str | None
    tik_source: str                        # file | hierarchy | block | unknown
    values: dict = field(default_factory=dict)
    candidates: dict = field(default_factory=dict)

    def get(self, k):
        return self.values.get(k)

    @property
    def issued(self):
        v = self.values
        return None if None in (v.get("early"), v.get("in_room"), v.get("outside")) else v["early"] + v["in_room"] + v["outside"]

    @property
    def boxes(self):
        v = self.values
        return None if None in (v.get("portable"), v.get("stationary")) else v["portable"] + v["stationary"]


def tik_reference() -> list[dict]:
    with REF.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ September: per-ТИК exports
def parse_tik_export(path: Path):
    """→ meta, {uik_number: {key: int}}, {uik_number: {candidate: int}}, {key: sum column}"""
    _, cells = read_xls(path)
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    meta = {"title": str(rows[0].get(0, "")).strip(), "date": str(rows[1].get(0, "")).replace("Дата голосования:", "").strip(),
            "commission": str(rows[3].get(0, "")).split(":", 1)[-1].strip()}
    head_r = next(r for r in sorted(rows) if any(str(v).startswith("УИК") for v in rows[r].values()))
    cols = {c: uik_number(v) for c, v in rows[head_r].items() if str(v).startswith("УИК")}
    sum_col = next((c for c, v in rows[head_r].items() if str(v).strip() == "Сумма"), None)
    if len(set(cols.values())) != len(cols):
        raise ValueError(f"{path.name}: duplicate УИК columns")
    vals, cands, sums = defaultdict(dict), defaultdict(dict), {}
    for r in sorted(rows):
        if r <= head_r:
            continue
        label = str(rows[r].get(1, "")).strip()
        m = re.match(r"^(\d+)\.\s*(.+)$", label)
        key = LABELS.get(norm(label))
        if key is None and not m:
            continue                                               # percentages, section titles
        for c, u in cols.items():
            if key:
                vals[u][key] = to_int(rows[r].get(c))
            else:
                cands[u][m.group(2).strip()] = to_int(rows[r].get(c))
        if sum_col is not None:
            sums[key or "cand:" + m.group(2).strip()] = to_int(rows[r].get(sum_col))
    return meta, vals, cands, sums


def load_september(day: str):
    ref = {r["file_stem"]: r["tik_id"] for r in tik_reference()}
    folder = SRC / DAYS[day]["folder"]
    out, metas, sum_checks = [], {}, []
    for p in sorted(folder.glob("*.xls")):
        if p.stem.startswith("Voting"):
            continue
        meta, vals, cands, sums = parse_tik_export(p)
        tik = ref[p.stem]
        metas[tik] = meta
        for u in vals:
            out.append(Protocol(day, u, tik, "file", vals[u], cands[u]))
        for k, s in sums.items():
            tot = sum((vals[u].get(k) if not k.startswith("cand:") else cands[u].get(k[5:])) or 0 for u in vals)
            sum_checks.append((tik, k, s, tot))
    return out, metas, sum_checks


# ------------------------------------------------------------------ hierarchy (ТИК → УИК) snapshot of 18.09.2018
def hierarchy() -> dict[int, str]:
    official = {r["official_name"]: r["tik_id"] for r in tik_reference()}
    _, cells = read_xls(SRC / "_ТИК.xls")
    rows = defaultdict(dict)
    for (s, r, c), v in cells.items():
        if s == 0:
            rows[r][c] = v
    cur, out = None, {}
    for r in sorted(rows):
        name = str(rows[r].get(0, "")).strip()
        if name.startswith("ТИК"):
            cur = official[name]
        elif name.startswith("Участковая"):
            out[uik_number(name)] = cur
    return out


# ------------------------------------------------------------------ December: summary workbook without ТИК
def load_december(known_tik: dict[int, tuple[str, str]], blocks: dict[int, set]):
    """ТИК of a December precinct: from the September files or the 18.09 hierarchy when the number is known there;
    otherwise inferred from the hundreds block of the number if every known number of that block belongs to one ТИК
    («block», treated as uncertain); otherwise unknown. Never by the number alone across different ТИК."""
    sheets = read_xlsx(SRC / "voting20181216" / "Voting20181216.xlsx")
    rows = next(iter(sheets.values()))
    head = rows[0][1]
    colkey = {}
    for col, text in head.items():
        k = LABELS.get(norm(text))
        colkey[col] = k if k else ("cand:" + str(text).strip() if text and not norm(text).startswith("число") else None)
    out = []
    for _, cells in rows[1:]:
        if not str(cells.get("A", "")).startswith("УИК"):
            continue
        u = uik_number(cells["A"])
        vals, cands = {}, {}
        for col, k in colkey.items():
            if not k:
                continue
            if k.startswith("cand:"):
                cands[k[5:]] = to_int(cells.get(col))
            else:
                vals[k] = to_int(cells.get(col))
        if u in known_tik:
            tik, src = known_tik[u]
        else:
            hits = blocks.get(u // 100, set())
            tik, src = (next(iter(hits)), "block") if len(hits) == 1 else (None, "unknown")
        out.append(Protocol("2018-12-16", u, tik, src, vals, cands))
    return out


# ------------------------------------------------------------------ protocol checks (control ratios of the 67-FZ protocol)
def control_checks(p: Protocol) -> dict[str, bool | None]:
    v, g = p.values, p.values.get
    res = {}
    if p.issued is None or p.boxes is None or None in (g("valid"), g("invalid"), g("registered")):
        return {"complete": False}
    res["complete"] = all(g(k) is not None for k in LINES if k in v) and all(x is not None for x in p.candidates.values())
    res["boxes_eq_valid_plus_invalid"] = p.boxes == g("valid") + g("invalid")              # 7 + 8 = 9 + 10
    res["candidates_eq_valid"] = sum(p.candidates.values()) == g("valid")                  # Σ13… = 10
    res["issued_le_registered"] = p.issued <= g("registered")                              # 3 + 4 + 5 ≤ 1
    res["boxes_le_issued"] = p.boxes <= p.issued                                            # 7 + 8 ≤ 3 + 4 + 5
    if None not in (g("received"), g("cancelled")):
        lost, unacc = g("lost") or 0, g("unaccounted") or 0
        res["received_balance"] = g("received") == p.issued + g("cancelled") + lost - unacc  # 2 = 3 + 4 + 5 + 6 + 11 − 12
    return res
