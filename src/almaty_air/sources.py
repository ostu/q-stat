"""Almaty air quality — pinned source files (step 1 of 3: download).

    python -m src.almaty_air.sources            # download missing files, verify src/almaty_air/sources.lock.json
    python -m src.almaty_air.sources --update   # re-write the lock after a deliberate refresh (new commits below)

Every file is taken from a fixed Git commit of its repository, cached outside Git in data/raw/almaty-air/<source id>/
and checked against the SHA-256 in sources.lock.json (src/common/provenance.py). Raw files are never published:
only derived aggregates go to web/reports/almaty-air/data/.

Sources (ALMATY_AIR_DATA_SOURCES.md):
  * AirData.kz open data (CC BY-NC 4.0): cleaned hourly Kazhydromet (kgmt, kgmt_auto) and the US Embassy reference
    monitor (through OpenAQ); used for the reference ("official") network.
  * Almaty Air Initiative open sensors (crowdsourced low-cost sensors, "open for research and educational use"):
    the low-cost network, hourly, 2019 onwards.
  * OpenStreetMap (ODbL): administrative district boundaries of Almaty (src/almaty_air/boundaries.py, Overpass).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.common.provenance import Source, fetch_all

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "almaty-air"
LOCK = Path(__file__).with_name("sources.lock.json")

AIRDATA_REPO = "qazybekb/AirDatakz-OpenData"
AIRDATA_COMMIT = "693f7464545fd6c6b5c29dfe3dc71df5ea773cf6"     # 2026-11-29T22:05:28Z
AAI_REPO = "Almaty-Air-Initiative/kz-open-air-quality-data"
AAI_COMMIT = "06304b5d08d491a6d9336b5acd64247eef1ac13b"         # 2026-10-20T07:43:37Z

AIRDATA_LICENCE = "CC BY-NC 4.0 (AirData.kz / Global Shapers Almaty Hub); upstream terms: Kazhydromet, OpenAQ"
AIRDATA_ATTR = "AirData.kz, Open Air Quality Dataset for Kazakhstan (https://airdata.kz), CC BY-NC 4.0"
AAI_LICENCE = "No licence file; README: 'Open for research and educational use' (Almaty Air Initiative)"
AAI_ATTR = "Almaty Air Initiative, kz-open-air-quality-data (https://air.org.kz)"


def _raw(repo: str, commit: str, path: str) -> str:
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"


def _airdata(sid: str, path: str, note: str = "") -> Source:
    return Source(id=sid, title=f"AirData.kz {path}", url=_raw(AIRDATA_REPO, AIRDATA_COMMIT, path),
                  filename=path.replace("/", "_"), license=AIRDATA_LICENCE, attribution=AIRDATA_ATTR,
                  version=AIRDATA_COMMIT, note=note)


def _aai(path: str) -> Source:
    sid = "aai_" + Path(path).stem.lower().replace("aai_", "")
    return Source(id=sid, title=f"Almaty Air Initiative {path}", url=_raw(AAI_REPO, AAI_COMMIT, path),
                  filename=Path(path).name, license=AAI_LICENCE, attribution=AAI_ATTR, version=AAI_COMMIT)


AAI_FILES = ([f"open_sensors/{y}.csv" for y in (2019, 2020, 2021, 2022)]
             + [f"open_sensors/{y}_data/AAI_{y}_{m:02d}.csv" for y in (2023, 2024, 2025) for m in range(1, 13)]
             + [f"open_sensors/2026_data/AAI_2026_{m:02d}.csv" for m in range(1, 11)])

SOURCES = [
    _airdata("airdata_pm25", "almaty/pm25.csv.gz", "hourly PM2.5, all Almaty sources, cleaned (README: Data Quality)"),
    _airdata("airdata_stations", "stations.csv"),
    _airdata("airdata_license", "LICENSE"),
    _airdata("airdata_readme", "README.md"),
    Source(id="aai_readme_2025", title="AAI open_sensors 2025 README", url=_raw(AAI_REPO, AAI_COMMIT, "open_sensors/2025_data/README.md"),
           filename="README.md", license=AAI_LICENCE, attribution=AAI_ATTR, version=AAI_COMMIT),
    *[_aai(p) for p in AAI_FILES],
]


def fetch(update: bool = False, log=print) -> dict:
    return fetch_all(SOURCES, RAW, LOCK, update_lock=update, log=log)


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--update", action="store_true", help="re-write the lock (after changing the pinned commits)")
    a = ap.parse_args(argv)
    recs = fetch(a.update)
    print(f"{len(recs)} files ok; total {sum(r['bytes'] for r in recs.values()) / 1e6:.1f} MB in {RAW}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
