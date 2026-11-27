"""Normalisation of the Rosprirodnadzor 2-ТП (отходы) section-1 «by subjects» files (2019–2025) for Primorsky Krai.

Two layouts exist:
- 2019: 18 numbered columns;
- 2020–2025: 29 numbered columns (new lines: received from other subjects / from own objects, generated after
  processing, transfers to other subjects and to own objects).
Columns are mapped by layout AND verified against the header text; a mismatch stops the build. Units: tonnes (ОКЕИ 168).
All waste classes together; ТКО appear only as «передача ТКО региональному оператору» (section 2 files with ТКО
generation by regional operators were not downloaded — not covered by the approval of seven files).
"""
from __future__ import annotations

import json
from pathlib import Path

from src.common.xlsx import read_xlsx

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "waste" / "rpn"
LOCK = Path(__file__).with_name("rpn_lock.json")
REGION = "Приморский край"

L2019 = {1: "stock_start", 2: "generated", 3: "received_total", 4: "received_import", 5: "processed", 6: "utilised", 7: "recycled",
         8: "utilised_after_processing", 9: "neutralised", 10: "tko_to_regop", 11: "transfer_processing", 12: "transfer_utilisation",
         13: "transfer_neutralisation", 14: "transfer_storage", 15: "transfer_burial", 16: "placed_storage", 17: "placed_burial",
         18: "stock_end"}
L2020 = {1: "stock_start", 2: "generated", 3: "received_total", 4: "received_other_subjects", 5: "received_import",
         6: "received_own_objects", 7: "received_own_objects_other_subjects", 8: "generated_after_processing", 9: "processed",
         10: "utilised", 11: "recycled", 12: "utilised_after_processing", 13: "neutralised", 14: "tko_to_regop",
         15: "transfer_processing", 16: "transfer_processing_other_subjects", 17: "transfer_utilisation",
         18: "transfer_utilisation_other_subjects", 19: "transfer_neutralisation", 20: "transfer_neutralisation_other_subjects",
         21: "transfer_storage", 22: "transfer_storage_other_subjects", 23: "transfer_burial", 24: "transfer_burial_other_subjects",
         25: "transfer_own_objects", 26: "transfer_own_objects_other_subjects", 27: "placed_storage", 28: "placed_burial", 29: "stock_end"}
CHECK = {"stock_start": "наличие отходов на начало", "generated": "образование отходов за отчетный год", "processed": "обработано",
         "utilised": "утилизировано", "neutralised": "обезврежено", "tko_to_regop": "твердых коммунальных отходов|тко региональному",
         "placed_storage": "размещение", "stock_end": "наличие отходов на конец"}
COMPARABLE = ["stock_start", "generated", "received_total", "processed", "utilised", "recycled", "neutralised", "tko_to_regop",
              "placed_storage", "placed_burial", "stock_end"]


def _f(v):
    try:
        return float(str(v).replace(",", "."))
    except (TypeError, ValueError):
        return None


def parse_year(year: int) -> dict:
    import re
    rows = next(iter(read_xlsx(RAW / f"2tp_section1_subjects_{year}.xlsx").values()))
    hi = next(i for i, (_, c) in enumerate(rows) if str(c.get("A", "")).startswith("№"))
    codes = next(c for _, c in rows[hi:hi + 6] if c.get("D") == "1")                    # the «А Б В 1 2 3 …» row
    col_of = {int(v): k for k, v in codes.items() if str(v).isdigit()}
    layout = L2019 if max(col_of) == 18 else L2020 if max(col_of) == 29 else None
    if layout is None:
        raise ValueError(f"{year}: unknown layout with {max(col_of)} numbered columns")
    header = {}
    for _, c in rows[hi:hi + 4]:
        for k, v in c.items():
            header.setdefault(k, []).append(str(v).lower().replace("\n", " "))
    for key, pat in CHECK.items():
        n = next(n for n, k in layout.items() if k == key)
        col = col_of[n]
        texts = " ".join(header.get(col, []))
        if key == "placed_storage":                                          # the «Размещение» header spans storage+burial
            prev = [c for c in sorted(header) if len(c) == len(col) and c <= col]
            texts = " ".join(" ".join(header[c]) for c in prev[-2:])
        if not re.search(pat, texts):
            raise ValueError(f"{year}: column {col} ({key}) header «{texts[:80]}» does not match")
    prim = [c for _, c in rows if str(c.get("C", "")).strip() == REGION]
    if len(prim) != 1:
        raise ValueError(f"{year}: {len(prim)} rows for {REGION}")
    rec = {key: _f(prim[0].get(col_of[n])) for n, key in layout.items()}
    unit = next((str(v) for _, c in rows[:hi + 1] for v in c.values() if "ОКЕИ" in str(v)), "")
    return {"year": year, "layout": "2019 (18 граф)" if layout is L2019 else "2020+ (29 граф)", "unit": unit.strip(), "values": rec}


def balance_residual(v: dict) -> float | None:
    """stock_end − (stock_start + generated + received_total − processed? …): reported for transparency only.
    Uses the inflows and outflows that exist in both layouts; storage placement stays in the stock."""
    g = lambda k: v.get(k) or 0.0  # noqa: E731
    if v.get("stock_start") is None or v.get("stock_end") is None:
        return None
    outflows = g("utilised") + g("neutralised") + g("tko_to_regop") + g("transfer_processing") + g("transfer_utilisation") + \
        g("transfer_neutralisation") + g("transfer_storage") + g("transfer_burial") + g("transfer_own_objects") + g("placed_burial")
    inflows = g("generated") + g("received_total") + g("received_own_objects") + g("generated_after_processing")
    return v["stock_end"] - (v["stock_start"] + inflows - outflows - g("processed"))


def load_all() -> list[dict]:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    out = []
    for y in range(2019, 2026):
        rec = lock["files"].get(str(y), {})
        if rec.get("status") != "ok" or not (RAW / rec["file"]).exists():
            out.append({"year": y, "status": "missing"})
            continue
        r = parse_year(y)
        r.update({"status": "ok", "sha256": rec["sha256"], "url": rec["url"], "retrieved": rec["retrieved"],
                  "residual": balance_residual(r["values"])})
        out.append(r)
    return out
