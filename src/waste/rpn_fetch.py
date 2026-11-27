"""Download the seven annual Rosprirodnadzor 2-ТП (отходы) files «систематизированные по федеральным округам и
субъектам Российской Федерации» (section 1), reporting years 2019–2025 (owner approval: Stage 14, seven files).

    python -m src.waste.rpn_fetch            # downloads missing files, verifies the lock
    python -m src.waste.rpn_fetch --update   # re-writes the lock (only after a deliberate refresh)

Files are stored outside Git in data/raw/waste/rpn/; URL, retrieval time, SHA-256, size and format are written to
src/waste/rpn_lock.json (tracked). The source page is listed in SOURCE_PAGE. Section 2 (ТКО, regional operators) files
are NOT downloaded: they are separate files not covered by the approval (see WASTE_IMPLEMENTATION_REPORT).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw" / "waste" / "rpn"
LOCK = Path(__file__).with_name("rpn_lock.json")
SOURCE_PAGE = "https://rpn.gov.ru/open-service/analytic-data/statistic-reports/production-consumption-waste/"
BASE = "https://rpn.gov.ru"
FILES = {  # reporting year → path on rpn.gov.ru (section 1, by federal districts and subjects)
    2019: "/upload/iblock/bc3/По_федеральным_округам_и_Субъектам_РФ на сайт.xlsx",
    2020: None,  # resolved from the page (name contains «Раздел 1 - По федеральным округам и Субъектам РФ - корр»)
    2021: None, 2022: None, 2023: None, 2024: None, 2025: None,
}
UA = "Mozilla/5.0 (compatible; Q-Stat research; static report)"


def resolve(page_html: str) -> dict[int, str]:
    """Pick, for each reporting year, the section-1 «by subjects» xlsx link that follows the year's heading."""
    import html as h
    import re
    txt = h.unescape(re.sub(r"\s+", " ", page_html))
    out = {}
    for m in re.finditer(r"(20\d\d) год, систематизированные по федеральным округам и субъектам Российской Федерации.{0,600}?href=\"([^\"]+\.xlsx)\"", txt):
        out.setdefault(int(m.group(1)), m.group(2))
    for m in re.finditer(r"href=\"([^\"]+\.xlsx)\"[^>]*>[^<]*</a>[^<]{0,300}?(20\d\d) год, систематизированные по федеральным округам", txt):
        out.setdefault(int(m.group(2)), m.group(1))
    return out


def fetch(url: str) -> bytes:
    parts = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit((parts.scheme, parts.netloc, urllib.parse.quote(parts.path), parts.query, parts.fragment))
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--update", action="store_true")
    a = ap.parse_args(argv)
    RAW.mkdir(parents=True, exist_ok=True)
    lock = json.loads(LOCK.read_text(encoding="utf-8")) if LOCK.exists() else {"source_page": SOURCE_PAGE, "files": {}}
    page = (RAW / "page.html").read_text(encoding="utf-8", errors="ignore") if (RAW / "page.html").exists() else fetch(SOURCE_PAGE).decode("utf-8", "ignore")
    links = resolve(page)
    for year in sorted(FILES):
        path = links.get(year) or FILES[year]
        if not path:
            print(f"[rpn] {year}: link not found on the page — gap recorded")
            lock["files"].setdefault(str(year), {"status": "missing"})
            continue
        url = path if path.startswith("http") else BASE + path
        dest = RAW / f"2tp_section1_subjects_{year}.xlsx"
        if not dest.exists():
            data = fetch(url)
            dest.write_bytes(data)
            got = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
        else:
            data, got = dest.read_bytes(), lock["files"].get(str(year), {}).get("retrieved")
        sha = hashlib.sha256(data).hexdigest()
        rec = {"year": year, "url": url, "file": dest.name, "bytes": len(data), "sha256": sha, "format": "xlsx (Office Open XML)",
               "retrieved": got, "status": "ok"}
        old = lock["files"].get(str(year))
        if old and old.get("sha256") and old["sha256"] != sha and not a.update:
            raise SystemExit(f"[rpn] {year}: SHA-256 differs from the lock — refresh deliberately with --update")
        lock["files"][str(year)] = rec
        print(f"[rpn] {year}: {len(data)} bytes {sha[:12]}")
    lock["terms"] = ("Публикация Росприроднадзора (официальные статистические сведения формы 2-ТП (отходы)); формальной открытой "
                     "лицензии на странице нет — использование со ссылкой на источник; публичный релиз — после проверки (WASTE_DATA_SOURCES §6).")
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
