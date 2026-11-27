"""Subject identifiers for Rosprirodnadzor tables: published name → Q-Stat unit_id (src/common/reference/regions_ru_v2026-11.csv).

Spelling variants found in 2019–2025 files are listed explicitly (ALIASES); an unknown name stops the build. Footnote marks
(«*», «**») are removed before matching and reported separately.
"""
from __future__ import annotations

import csv
import re
from functools import lru_cache
from pathlib import Path

REF = Path(__file__).resolve().parents[1] / "reference" / "regions_ru_v2026-11.csv"
ALIASES = {  # published spelling (normalised) → name in the Q-Stat reference
    "ханты-мансийский автономный округ - югра": "Ханты-Мансийский автономный округ",
    "кемеровская область - кузбасс": "Кемеровская область",
    "республика северная осетия - алания": "Республика Северная Осетия",
}
FD_EN = {"Центральный": "Central", "Северо-Западный": "Northwestern", "Южный": "Southern", "Северо-Кавказский": "North Caucasian",
         "Приволжский": "Volga", "Уральский": "Ural", "Сибирский": "Siberian", "Дальневосточный": "Far Eastern"}


def key(name: str) -> str:
    n = re.sub(r"\s+", " ", str(name).replace("*", "").replace("—", "-").replace("–", "-")).strip().lower().replace("ё", "е")
    return re.sub(r"\s*-\s*", " - ", n)


@lru_cache(maxsize=1)
def reference() -> dict:
    with REF.open(encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh)]
    return {r["unit_id"]: r for r in rows}


@lru_cache(maxsize=1)
def _by_key() -> dict:
    out = {}
    for uid, r in reference().items():
        out[key(r["name_ru"])] = uid
    return out


def unit_id(name: str) -> str:
    k = key(name)
    by = _by_key()
    if k in by:
        return by[k]
    alias = {key(x): c for x, c in ALIASES.items()}
    if k in alias and key(alias[k]) in by:
        return by[key(alias[k])]
    raise KeyError(f"unknown subject name: {name!r}")


def footnote(name: str) -> str:
    return "".join(ch for ch in str(name) if ch == "*")


def comparable_ids() -> list[str]:
    """the 85 subjects of the Q-Stat reference marked comparable (no new 2022 subjects, «Сириус» merged)"""
    return [u for u, r in reference().items() if r["comparable"] == "1"]
