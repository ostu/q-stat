"""Clarity nodes from the OpenAQ open archive: the low-cost network of the LICENSED build, and the fill of the months that
the Almaty Air Initiative files do not contain in the local FULL build.

    python -m src.almaty_air.openaq_fill            # download missing day files, verify openaq_lock.json
    python -m src.almaty_air.openaq_fill --update   # re-write the lock after a deliberate refresh

Public build: OpenAQ publishes every one of these Clarity locations under CC0 1.0 (licence shown on each location page,
explore.openaq.org/locations/<id>, checked 2026-12-01), so the public report uses these files only (ARCHIVE_MONTHS: all
months the archive holds for them, April 2024 – October 2025). Full build: why the fill — the AAI open_sensors files for January–June 2025 are empty (2 bytes each), while the Clarity nodes of the same
network kept reporting to OpenAQ. The OpenAQ archive (s3://openaq-data-archive, AWS Open Data, no key) has one CSV per
location and day. Only the Clarity locations that the AAI files themselves republish under source "openaq" (2024) are
used, and only for FILL_MONTHS plus one overlap month (VALIDATION_MONTH) that checks the hourly-averaging method against
the AAI hourly values. In the analysis an OpenAQ hour is used only when the AAI files have no value for that node and
hour (no double counting).

Files are cached outside Git in data/raw/almaty-air/openaq/<location>/<YYYYMMDD>.csv.gz; a manifest with the SHA-256 of
every file is written next to them, and its digest plus per-location counts are pinned in src/almaty_air/openaq_lock.json.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import glob
import gzip
import hashlib
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "almaty-air" / "openaq"
LOCK = Path(__file__).with_name("openaq_lock.json")
BUCKET = "https://openaq-data-archive.s3.amazonaws.com"
UA = "Q-Stat research (static report; OpenAQ open archive)"
FILL_MONTHS = [(2025, m) for m in range(1, 7)]
VALIDATION_MONTH = (2024, 12)
ARCHIVE_MONTHS = [(2024, m) for m in range(4, 13)] + [(2025, m) for m in range(1, 11)]   # first / last month with files
LICENCE = "CC0 1.0 (licence of every listed Clarity location on OpenAQ, explore.openaq.org/locations/<id>, checked 2026-12-01)"


def clarity_locations() -> dict[str, dict]:
    """OpenAQ location id -> {name, lat, lon}: the 37 Clarity locations pinned in openaq_lock.json (originally found
    as the Clarity rows the AAI files republish from OpenAQ in 2024; ids and names are pointers, not data)."""
    if LOCK.exists():
        return json.loads(LOCK.read_text(encoding="utf-8"))["locations"]
    out = {}
    for fp in sorted(glob.glob(str(ROOT / "data" / "raw" / "almaty-air" / "aai_2024_*" / "*.csv"))):
        with open(fp, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r["source"] == "openaq" and r["origin"] == "Clarity":
                    out.setdefault(r["id"], {"name": r["name"], "lat": float(r["lat"]), "lon": float(r["lon"])})
    return dict(sorted(out.items()))


def _get(url: str, tries: int = 4) -> bytes:
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            time.sleep(2 ** i)
        except OSError:
            time.sleep(2 ** i)
    raise RuntimeError(url)


def list_keys(loc: str, year: int, month: int) -> list[str]:
    keys, token = [], None
    while True:
        url = f"{BUCKET}/?list-type=2&prefix=records/csv.gz/locationid={loc}/year={year}/month={month:02d}/"
        if token:
            url += "&continuation-token=" + urllib.parse.quote(token)
        body = _get(url).decode("utf-8")
        keys += re.findall(r"<Key>([^<]+)</Key>", body)
        m = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>", body)
        if not m:
            return keys
        token = m.group(1)


def download(update: bool = False) -> dict:
    locs = clarity_locations()
    jobs = []
    with cf.ThreadPoolExecutor(max_workers=24) as ex:
        listed = ex.map(lambda a: (a[0], list_keys(*a)), [(loc, y, m) for loc in locs for (y, m) in ARCHIVE_MONTHS])
        for loc, keys in listed:
            for key in keys:
                jobs.append((key, RAW / loc / key.rsplit("-", 1)[-1]))

    def one(job):
        key, dest = job
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(_get(f"{BUCKET}/{key}"))
            tmp.replace(dest)                       # atomic: an interrupted run never leaves a truncated file
        return key, hashlib.sha256(dest.read_bytes()).hexdigest()

    with cf.ThreadPoolExecutor(max_workers=24) as ex:
        manifest = dict(sorted(ex.map(one, jobs)))
    text = "".join(f"{k} {v}\n" for k, v in manifest.items())
    (RAW / "manifest.txt").write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode()).hexdigest()
    per_loc = {}
    for k in manifest:
        loc = re.search(r"locationid=(\d+)", k).group(1)
        per_loc[loc] = per_loc.get(loc, 0) + 1
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else None
    new = {"bucket": BUCKET, "months": [list(x) for x in ARCHIVE_MONTHS], "validation_month": list(VALIDATION_MONTH),
           "fill_months": [list(x) for x in FILL_MONTHS], "locations": locs,
           "files": len(manifest), "files_per_location": per_loc, "manifest_sha256": digest, "licence": LICENCE,
           "retrieved": dt.date.today().isoformat()}
    if lock and not update:
        if lock["manifest_sha256"] != digest:
            raise SystemExit("OpenAQ archive files differ from openaq_lock.json (run with --update after review)")
        return lock
    LOCK.write_text(json.dumps(new, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return new


def hourly(loc: str) -> dict[dt.datetime, tuple[float, int]]:
    """UTC hour start -> (mean of the PM2.5 readings that fall in the hour, number of readings)."""
    acc: dict[dt.datetime, list[float]] = {}
    for fp in sorted((RAW / loc).glob("*.csv.gz")):
        with gzip.open(fp, "rt", encoding="utf-8") as f:
            for r in csv.DictReader(io.StringIO(f.read())):
                if r["parameter"] != "pm25" or r["value"] in ("", None):
                    continue
                t = dt.datetime.fromisoformat(r["datetime"]).astimezone(dt.timezone.utc).replace(tzinfo=None)
                acc.setdefault(t.replace(minute=0, second=0, microsecond=0), []).append(float(r["value"]))
    return {h: (sum(v) / len(v), len(v)) for h, v in acc.items()}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args(argv)
    lock = download(a.update)
    print(f"{lock['files']} day files for {len(lock['locations'])} Clarity locations; manifest {lock['manifest_sha256'][:12]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
