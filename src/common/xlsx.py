"""Minimal stdlib reader for .xlsx workbooks (values only; shared and inline strings, numbers).

Returns {sheet_name: [(row_number, {column_letter: str_value})]}. Formatting, formulas and dates are not
interpreted: numeric cells come back as their stored text (dates stay Excel serial numbers).
"""
from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

_NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
}


def read_xlsx(path: Path | str) -> dict[str, list[tuple[int, dict[str, str]]]]:
    with zipfile.ZipFile(path) as z:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter("{%s}t" % _NS["m"])))
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        out: dict[str, list[tuple[int, dict[str, str]]]] = {}
        for s in wb.find("m:sheets", _NS):
            target = rels[s.get("{%s}id" % _NS["r"])].lstrip("/")
            target = target if target.startswith("xl/") else "xl/" + target
            rows = []
            for row in ET.fromstring(z.read(target)).iter("{%s}row" % _NS["m"]):
                cells: dict[str, str] = {}
                for c in row.findall("m:c", _NS):
                    col = re.match(r"[A-Z]+", c.get("r")).group(0)
                    v = c.find("m:v", _NS)
                    t = c.get("t")
                    if t == "s" and v is not None:
                        val = shared[int(v.text)]
                    elif t == "inlineStr":
                        val = "".join(x.text or "" for x in c.iter("{%s}t" % _NS["m"]))
                    else:
                        val = v.text if v is not None else None
                    if val is not None:
                        cells[col] = val
                rows.append((int(row.get("r")), cells))
            out[s.get("name")] = rows
    return out


def sheet_records(rows: list[tuple[int, dict[str, str]]]) -> list[dict[str, str]]:
    """First row = header; returns one dict per non-empty data row (keys = header names)."""
    if not rows:
        return []
    header = rows[0][1]
    out = []
    for _, r in rows[1:]:
        rec = {header[k]: v for k, v in r.items() if k in header}
        if any(str(v).strip() for v in rec.values()):
            out.append(rec)
    return out
