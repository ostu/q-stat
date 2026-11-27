"""Rosprirodnadzor 2-ТП (отходы), section 2 (ТКО: regional operators and operators handling ТКО), by federal districts
and subjects of the RF — reporting years 2019–2025 (owner approval: Stage 15).

Usage:
    python -I -X utf8 _diagnostics/wasteRussia/rpn_section2_fetch.py <repo root>

Reads the official page saved by Stage 14 (data/raw/waste/rpn/page.html; re-fetched if absent), resolves for each
reporting year the xlsx that follows the heading «…за YYYY год, представленные региональными операторами…»,
downloads missing files to data/raw/rpn/section2/ (outside Git) and writes the lock
_diagnostics/wasteRussia/rpn_section2_lock.json (url, retrieved, bytes, sha256, format). An existing file whose
SHA-256 differs from the lock is reported, never silently replaced. Section 1 files of Stage 14 are not re-downloaded.
"""
import datetime as dt
import hashlib
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

PAGE_URL = "https://rpn.gov.ru/open-service/analytic-data/statistic-reports/production-consumption-waste/"
BASE = "https://rpn.gov.ru"
UA = "Mozilla/5.0 (compatible; Q-Stat research; static report)"
YEARS = range(2019, 2026)


def resolve(page: str) -> dict:
    raw_hrefs = {re.sub(r"\s+", " ", html.unescape(h)): html.unescape(h) for h in re.findall(r'href="([^"]+\.xlsx)"', page)}
    t = html.unescape(re.sub(r"\s+", " ", page))
    out = {}
    for m in re.finditer(r'<a[^>]+href="([^"]+\.xlsx)"', t):
        ctx = re.sub(r"<[^>]+>", " ", t[max(0, m.start() - 600):m.start()])
        ctx = re.sub(r"\s+", " ", ctx)
        heads = list(re.finditer(r"за (20\d\d) год, представленные региональными операторами", ctx))
        other = list(re.finditer(r"систематизированные по|Фактические значения", ctx))
        if heads and (not other or other[-1].start() < heads[-1].start()):
            out.setdefault(int(heads[-1].group(1)), raw_hrefs.get(m.group(1), m.group(1)))   # keep the server's exact name
    return out


def fetch(url: str) -> bytes:
    p = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit((p.scheme, p.netloc, urllib.parse.quote(p.path), p.query, p.fragment))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r:
        return r.read()


def main(root: Path):
    raw = root / "data" / "raw" / "rpn" / "section2"
    raw.mkdir(parents=True, exist_ok=True)
    lock_p = Path(__file__).with_name("rpn_section2_lock.json")
    lock = json.loads(lock_p.read_text(encoding="utf-8")) if lock_p.exists() else {"source_page": PAGE_URL, "files": {}}
    page_p = root / "data" / "raw" / "waste" / "rpn" / "page.html"
    page = page_p.read_text(encoding="utf-8", errors="ignore") if page_p.exists() else fetch(PAGE_URL).decode("utf-8", "ignore")
    links = resolve(page)
    for y in YEARS:
        if y not in links:
            lock["files"][str(y)] = {"year": y, "status": "missing_on_page"}
            print(f"[s2] {y}: no link")
            continue
        url = links[y] if links[y].startswith("http") else BASE + links[y]
        dest = raw / f"2tp_section2_tko_subjects_{y}.xlsx"
        prev = lock["files"].get(str(y), {})
        if dest.exists():
            data = dest.read_bytes()
            got = prev.get("retrieved") or dt.datetime.fromtimestamp(dest.stat().st_mtime, dt.timezone.utc).replace(microsecond=0).isoformat()
        else:
            data = fetch(url)
            dest.write_bytes(data)
            got = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
        sha = hashlib.sha256(data).hexdigest()
        if prev.get("sha256") and prev["sha256"] != sha:
            print(f"[s2] {y}: SHA-256 differs from the lock — not updated")
            continue
        lock["files"][str(y)] = {"year": y, "url": url, "file": dest.name, "bytes": len(data), "sha256": sha,
                                 "format": "xlsx (Office Open XML)" if data[:2] == b"PK" else "unknown", "retrieved": got, "status": "ok"}
        print(f"[s2] {y}: {len(data)} bytes {sha[:12]}")
    lock["terms"] = ("Публикация Росприроднадзора (официальная статистическая информация по форме 2-ТП (отходы)); формальной "
                     "открытой лицензии на странице нет — использование со ссылкой на источник; публичный релиз — после проверки.")
    lock_p.write_text(json.dumps(lock, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
