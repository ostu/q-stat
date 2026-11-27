"""Official population of the subjects of the RF (Rosstat / ЕМИСС) for per-capita indicators — import and validation.

Rosstat and ЕМИСС could not be reached automatically from the build environment (TLS certificate issuer not trusted,
HTTP 403), so the figures are imported from a file the owner downloads (WASTERUSSIA_IMPLEMENTATION_REPORT §Population):

    python -m src.wasteRussia.population template            # data/raw/rosstat/population/population_subjects.csv (85 × years)
    python -m src.wasteRussia.population import <file.csv>   # validate → data/derived/wasteRussia/population.json + lock

CSV columns: unit_id, name_ru, year, avg_annual (среднегодовая численность, чел.), jan1 (на 1 января года, чел.), source.
Per-capita indicators are enabled only when validation passes; the preferred denominator for annual flows is the average
annual population of the same year (jan1 only → the methodology is labelled explicitly). The 2018 population of the 2019
prototype is never used.
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

from src.common.rpn import subjects as S

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "data" / "raw" / "rosstat" / "population" / "population_subjects.csv"
OUT = ROOT / "data" / "derived" / "wasteRussia" / "population.json"
LOCK = Path(__file__).with_name("population_lock.json")
YEARS = range(2019, 2026)
FIELDS = ["unit_id", "name_ru", "year", "avg_annual", "jan1", "source"]


def template():
    TEMPLATE.parent.mkdir(parents=True, exist_ok=True)
    ref = S.reference()
    with TEMPLATE.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(FIELDS)
        for y in YEARS:
            for u in S.comparable_ids():
                w.writerow([u, ref[u]["name_ru"], y, "", "", ""])
    print("[population] template:", TEMPLATE)


def validate(rows: list[dict]) -> dict:
    """returns {"ok": bool, "errors": [...], "warnings": [...], "basis": "avg_annual"|"jan1", "values": {year: {unit_id: n}}}"""
    errors, warnings, vals = [], [], {"avg_annual": {}, "jan1": {}}
    ids = set(S.comparable_ids())
    for r in rows:
        u = r["unit_id"].strip() or S.unit_id(r["name_ru"])
        if u not in ids:
            errors.append(f"unknown or non-comparable unit {r['unit_id']!r} / {r['name_ru']!r}")
            continue
        y = int(r["year"])
        for f in ("avg_annual", "jan1"):
            v = r.get(f, "").strip().replace(" ", "").replace(" ", "")
            if v:
                try:
                    vals[f].setdefault(y, {})[u] = int(float(v))
                except ValueError:
                    errors.append(f"{u} {y} {f}: not a number")
    basis = "avg_annual" if all(len(vals["avg_annual"].get(y, {})) == 85 for y in YEARS) else \
        "jan1" if all(len(vals["jan1"].get(y, {})) == 85 for y in YEARS) else None
    if basis is None:
        errors.append("neither avg_annual nor jan1 is complete for 85 subjects × 2019–2025")
        return {"ok": False, "errors": errors, "warnings": warnings, "basis": None, "values": {}}
    v = vals[basis]
    for y in YEARS:
        tot = sum(v[y].values())
        if not 140e6 <= tot <= 150e6:
            errors.append(f"{y}: total {tot} outside 140–150 million (85 subjects incl. Crimea and Sevastopol)")
        if any(n <= 0 for n in v[y].values()):
            errors.append(f"{y}: non-positive values")
        if y > min(YEARS):
            jumps = [u for u in v[y] if abs(v[y][u] / v[y - 1][u] - 1) > 0.10]
            if jumps:
                warnings.append(f"{y}: change > 10 % vs {y - 1}: {', '.join(jumps)}")
    if basis == "avg_annual":
        for y in YEARS:
            a, b = vals["jan1"].get(y, {}), vals["jan1"].get(y + 1, {})
            off = [u for u in v[y] if u in a and u in b and not min(a[u], b[u]) * 0.995 <= v[y][u] <= max(a[u], b[u]) * 1.005]
            if off:
                warnings.append(f"{y}: average outside [1 Jan {y}; 1 Jan {y + 1}] for {', '.join(off)}")
    return {"ok": not errors, "errors": errors, "warnings": warnings, "basis": basis, "values": {str(y): v[y] for y in YEARS}}


def import_file(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    res = validate(rows)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    src = sorted({r.get("source", "").strip() for r in rows if r.get("source", "").strip()})
    LOCK.write_text(json.dumps({"file": path.name, "sha256": sha, "rows": len(rows), "ok": res["ok"], "basis": res["basis"],
                                "errors": res["errors"][:50], "warnings": res["warnings"][:50], "sources": src}, ensure_ascii=False, indent=1) + "\n",
                    encoding="utf-8")
    if res["ok"]:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps({"basis": res["basis"], "sha256": sha, "sources": src, "values": res["values"]}, ensure_ascii=False), encoding="utf-8")
    print("[population]", "ok" if res["ok"] else "REJECTED", res["basis"], *res["errors"][:10], sep="\n  ")


def load() -> dict | None:
    """validated population or None (per-capita indicators stay disabled)"""
    if not OUT.exists() or not LOCK.exists():
        return None
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    d = json.loads(OUT.read_text(encoding="utf-8"))
    return d if lock.get("ok") and lock.get("sha256") == d.get("sha256") else None


if __name__ == "__main__":
    if sys.argv[1:2] == ["template"]:
        template()
    elif sys.argv[1:2] == ["import"] and len(sys.argv) == 3:
        import_file(Path(sys.argv[2]))
    else:
        sys.exit(__doc__)
