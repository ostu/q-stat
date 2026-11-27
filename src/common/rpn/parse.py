"""Parsers of Rosprirodnadzor 2-ТП (отходы) files into normalised records (tonnes, subject unit_id, provenance).

    section1(year) → {"year", "layout", "unit", "total": {metric: t}, "subjects": {unit_id: {...}}, "source": {...}}
    section2(year) → {"year", "columns", "total_source": {...}, "total_source_raw": {...}, "subjects": {...}, "notes", "missing"}
    fkko(year)     → {"year", "layout", "total": {...}, "rows": [{"code", "name", "hazard_class", ...metrics}], "source"}

Rules: blank cell → None (not reported), never 0; a footnote «**» on a subject with all zeros → None with a «missing» note;
the source's own total row is kept apart from sums of rows; columns are mapped by graph number and checked by header text.
"""
from __future__ import annotations

import re
from functools import lru_cache

from src.common.rpn import forms as F, registry as R, subjects as S
from src.common.xlsx import read_xlsx

FD = set(S.FD_EN)


def num(v):
    if v is None:
        return None
    s = re.sub(r"[\s *]", "", str(v)).replace(",", ".")
    if s == "":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _rows(dataset, year):
    p = R.require(dataset, year)
    rec = R.load_lock()["files"][R.key(dataset, year)]
    return next(iter(read_xlsx(p).values())), {"dataset": dataset, "year": year, "url": rec["url"], "sha256": rec["sha256"],
                                                "retrieved": rec["retrieved"], "path": rec["path"]}


def _layout(rows):
    """index of the «А Б В 1 2 …» row, graph → column letter, layout dict, header texts by column"""
    i0 = next(i for i, (_, c) in enumerate(rows) if str(c.get("A", "")).strip() == "А")
    codes = rows[i0][1]
    col_of = {int(v): k for k, v in codes.items() if str(v).strip().isdigit()}
    n = max(col_of)
    if n not in F.LAYOUTS:
        raise ValueError(f"unknown layout with {n} graphs")
    header = {}
    for _, c in rows[:i0]:
        for k, v in c.items():
            header.setdefault(k, []).append(re.sub(r"\s+", " ", str(v)).lower())
    for key, pat in F.HEADER_CHECK.items():
        g = next(g for g, k in F.LAYOUTS[n].items() if k == key)
        if not re.search(pat, " ".join(header.get(col_of[g], []))):
            raise ValueError(f"graph {g} ({key}) header does not match")
    unit = next((str(v) for _, c in rows[:i0] for v in c.values() if "ОКЕИ" in str(v)), "")
    return i0, col_of, F.LAYOUTS[n], n, unit


@lru_cache(maxsize=None)
def section1(year: int) -> dict:
    rows, src = _rows("section1", year)
    i0, col_of, lay, n, unit = _layout(rows)
    rec = lambda c: {k: num(c.get(col_of[g])) for g, k in lay.items()}  # noqa: E731
    total, subj = None, {}
    for _, c in rows[i0 + 1:]:
        nm = str(c.get("C", "")).strip()
        if nm and str(c.get("B", "")).strip() in FD:                      # row number may be absent (Amur 2023)
            uid = S.unit_id(nm)
            if uid in subj:
                raise ValueError(f"{year}: duplicate subject {nm}")
            subj[uid] = {"name_source": nm, "fd": str(c["B"]).strip(), **rec(c)}
        elif total is None and not nm and num(c.get(col_of[1])) is not None:
            total = rec(c)
    if "ОКЕИ" not in unit or "тонна" not in unit:
        raise ValueError(f"{year}: unit row not found")
    return {"year": year, "layout": n, "unit": F.UNIT, "unit_source": unit.strip(), "total": total, "subjects": subj, "source": src}


@lru_cache(maxsize=None)
def section2(year: int) -> dict:
    rows, src = _rows("section2", year)
    hdr_i, hdr = next((i, c) for i, (_, c) in enumerate(rows) if any("Субъект" in str(v) for v in c.values()))
    name_col = next(k for k, v in hdr.items() if "Субъект" in str(v))
    cols = {}
    for k, v in hdr.items():
        t = re.sub(r"\s+", " ", str(v)).lower()
        for key, pat in F.S2_COLUMNS:
            if re.search(pat, t) and key not in cols.values():
                cols[k] = key
                break
    unit_in_header = all("тонн" in str(hdr[k]).lower() for k in cols)
    subj, total, total_raw, notes, missing = {}, None, None, [], {}
    for _, c in rows[hdr_i + 1:]:
        a = str(c.get("A", "")).strip()
        if a.startswith("Примечание"):
            notes.append(a)
            continue
        nm = str(c.get(name_col, "")).strip()
        if not nm or len(nm) > 80:
            continue
        vals = {key: num(c.get(k)) for k, key in cols.items()}
        if "Российская Федерация" in nm or nm.startswith("Итого"):
            total, total_raw = vals, {key: str(c.get(k)) for k, key in cols.items()}
            continue
        uid = S.unit_id(nm)
        fn = S.footnote(nm)
        if fn == "**" and all((v or 0) == 0 for v in vals.values()):
            missing[uid] = "отчётность по разделу II не представлена (сноска «**» источника)"
            vals = {k: None for k in vals}
        subj[uid] = {"name_source": nm.replace("*", "").strip(), "fd": str(c.get("B", "")).strip() if name_col == "C" else None, **vals}
    return {"year": year, "columns": sorted(set(cols.values()), key=[k for k, _ in F.S2_COLUMNS].index), "unit": F.UNIT,
            "unit_stated": "тонн" if unit_in_header else "не указана (по контексту — тонны, как в 2019 г.)",
            "total_source": total, "total_source_raw": total_raw, "subjects": subj, "notes": notes, "missing": missing, "source": src}


def fkko_code(v) -> str:
    return re.sub(r"\D", "", str(v))


@lru_cache(maxsize=None)
def fkko(year: int) -> dict:
    """Russia-wide rows by ФККО code. Rows are entries as published (group codes are reported entries, not subtotals:
    the sum of all rows equals the source total in every year); a code may repeat — repeated rows are kept and summed."""
    rows, src = _rows("fkko", year)
    i0 = next(i for i, (_, c) in enumerate(rows) if str(c.get("A", "")).strip() == "А")
    codes = rows[i0][1]
    col_of = {int(v): k for k, v in codes.items() if str(v).strip().isdigit()}
    lay = F.LAYOUTS[max(col_of)]
    cls_col = next((k for k, v in codes.items() if str(v).strip() == "Г"), None)
    total, out = None, []
    for _, c in rows[i0 + 1:]:
        a = str(c.get("A", "")).strip()
        rec = {k: num(c.get(col_of[g])) for g, k in lay.items()}
        if not a.isdigit():
            if total is None and rec["generated"] is not None:
                total = rec
            continue
        code = fkko_code(c.get("B"))
        if len(code) != 11:
            raise ValueError(f"{year}: bad ФККО code {c.get('B')!r}")
        cls = None
        if cls_col and str(c.get(cls_col, "")).strip() in "12345" and str(c.get(cls_col, "")).strip():
            cls = int(str(c[cls_col]).strip())
        elif not cls_col and code[-1] in "12345":
            cls = int(code[-1])                                            # 2019: class = last digit of a specific code
        out.append({"code": code, "name": str(c.get("C", "")).strip().strip('"'), "hazard_class": cls,
                    "group_code": code.endswith("00000"), **rec})
    return {"year": year, "layout": max(col_of), "class_source": "column «Г»" if cls_col else "last digit of the code (group codes: unknown)",
            "total": total, "rows": out, "unit": F.UNIT, "source": src}
