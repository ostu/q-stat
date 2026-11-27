"""Registry of Rosprirodnadzor 2-ТП (отходы) source files: where each file lives, its pinned SHA-256 and provenance.

One lock (src/common/rpn/lock.json) covers every dataset × reporting year. Files already downloaded by earlier stages
are registered at their existing paths (no duplicate raw copies):

    section1  — «по федеральным округам и субъектам РФ», раздел I (all waste)       data/raw/waste/rpn/      (Stage 14)
    section2  — «представленные региональными операторами и операторами … ТКО»       data/raw/rpn/section2/   (Stage 15)
    fkko      — «по видам отходов ФККО», раздел I (Russia as a whole)              data/raw/rpn/fkko/       (Stage 16)

    python -m src.common.rpn.registry            # verify every registered file against the lock
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOCK = Path(__file__).with_name("lock.json")
SOURCE_PAGE = "https://rpn.gov.ru/open-service/analytic-data/statistic-reports/production-consumption-waste/"
YEARS = tuple(range(2019, 2026))
TERMS = ("Публикация Росприроднадзора (официальная статистическая информация по форме 2-ТП (отходы)); формальной открытой "
         "лицензии на странице нет — использование со ссылкой на источник; публичный релиз производных таблиц — после проверки (WR-10).")
DATASETS = {
    "section1": {"dir": ROOT / "data" / "raw" / "waste" / "rpn", "pattern": "2tp_section1_subjects_{y}.xlsx",
                 "heading": "систематизированные по федеральным округам и субъектам Российской Федерации",
                 "legacy_lock": ROOT / "src" / "waste" / "rpn_lock.json",
                 "title_ru": "2-ТП (отходы), раздел I, по федеральным округам и субъектам РФ",
                 "title_en": "2-TP (waste), section I, by federal districts and subjects", "geography": "85 субъектов РФ + итог РФ"},
    "section2": {"dir": ROOT / "data" / "raw" / "rpn" / "section2", "pattern": "2tp_section2_tko_subjects_{y}.xlsx",
                 "heading": "представленные региональными операторами",
                 "legacy_lock": ROOT / "_diagnostics" / "wasteRussia" / "rpn_section2_lock.json",
                 "title_ru": "2-ТП (отходы), раздел II (ТКО: региональные операторы и операторы), по субъектам РФ",
                 "title_en": "2-TP (waste), section II (MSW: regional operators and operators), by subjects", "geography": "85 субъектов РФ + итог РФ*"},
    "fkko": {"dir": ROOT / "data" / "raw" / "rpn" / "fkko", "pattern": "2tp_section1_fkko_{y}.xlsx",
             "heading": "систематизированные по видам отходов ФККО", "legacy_lock": None,
             "title_ru": "2-ТП (отходы), раздел I, по видам отходов ФККО (Российская Федерация)",
             "title_en": "2-TP (waste), section I, by waste types of the FKKO (Russian Federation)", "geography": "Российская Федерация в целом"},
}


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def load_lock() -> dict:
    return json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {"source_page": SOURCE_PAGE, "terms": TERMS, "files": {}}


def save_lock(lock: dict) -> None:
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def key(dataset: str, year: int) -> str:
    return f"{dataset}:{year}"


def path(dataset: str, year: int) -> Path:
    d = DATASETS[dataset]
    return d["dir"] / d["pattern"].format(y=year)


def adopt_legacy() -> dict:
    """Register files pinned by earlier stages (their locks stay as they are); nothing is copied or re-downloaded."""
    lock = load_lock()
    for ds, d in DATASETS.items():
        if not d["legacy_lock"] or not d["legacy_lock"].exists():
            continue
        old = json.loads(d["legacy_lock"].read_text(encoding="utf-8"))["files"]
        for y, rec in old.items():
            if rec.get("status") != "ok":
                continue
            k = key(ds, int(y))
            lock["files"].setdefault(k, {"dataset": ds, "year": int(y), "url": rec["url"], "path": str(path(ds, int(y)).relative_to(ROOT)).replace("\\", "/"),
                                         "bytes": rec["bytes"], "sha256": rec["sha256"], "retrieved": rec["retrieved"],
                                         "format": rec.get("format", "xlsx (Office Open XML)"), "status": "ok",
                                         "pinned_by": str(d["legacy_lock"].relative_to(ROOT)).replace("\\", "/")})
    save_lock(lock)
    return lock


def verify(datasets=tuple(DATASETS)) -> dict:
    """{key: 'ok' | 'missing' | 'sha_mismatch'} for every locked file of the given datasets"""
    lock = load_lock()
    out = {}
    for k, rec in sorted(lock["files"].items()):
        if rec["dataset"] not in datasets or rec.get("status") != "ok":
            continue
        p = ROOT / rec["path"]
        out[k] = "missing" if not p.exists() else ("ok" if sha256(p) == rec["sha256"] else "sha_mismatch")
    return out


def require(dataset: str, year: int) -> Path:
    """Path of a verified file; raises if the file is absent or differs from the lock (no silent use of changed data)."""
    rec = load_lock()["files"].get(key(dataset, year))
    if not rec or rec.get("status") != "ok":
        raise FileNotFoundError(f"{dataset} {year}: not in the lock")
    p = ROOT / rec["path"]
    if not p.exists():
        raise FileNotFoundError(f"{dataset} {year}: {rec['path']} missing — run python -m src.common.rpn.fetch")
    if sha256(p) != rec["sha256"]:
        raise ValueError(f"{dataset} {year}: SHA-256 differs from the lock")
    return p


if __name__ == "__main__":
    adopt_legacy()
    for k, v in verify().items():
        print(k, v)
