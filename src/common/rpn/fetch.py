"""Download missing Rosprirodnadzor 2-ТП (отходы) files listed in the registry (only what is absent locally).

    python -m src.common.rpn.fetch fkko          # Stage 16: «по видам отходов ФККО», 2019–2025
    python -m src.common.rpn.fetch --page-refresh fkko

The official page saved by Stage 14 (data/raw/waste/rpn/page.html) is used to resolve links; --page-refresh fetches it
again (saved next to it as page_<date>.html, the old copy is kept). Existing files are never re-downloaded; a file whose
SHA-256 differs from the lock is reported and left untouched.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import re
import urllib.parse
import urllib.request

from src.common.rpn import registry as R

UA = "Mozilla/5.0 (compatible; Q-Stat research; static report)"
PAGE = R.ROOT / "data" / "raw" / "waste" / "rpn" / "page.html"


def get(url: str) -> bytes:
    p = urllib.parse.urlsplit(url)
    url = urllib.parse.urlunsplit((p.scheme, p.netloc, urllib.parse.quote(p.path), p.query, p.fragment))
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as r:
        return r.read()


def resolve(page: str, heading: str) -> dict[int, str]:
    """reporting year → href of the xlsx that directly follows «… за YYYY год, <heading>»"""
    raw = {re.sub(r"\s+", " ", html.unescape(h)): html.unescape(h) for h in re.findall(r'href="([^"]+\.xlsx)"', page)}
    t = html.unescape(re.sub(r"\s+", " ", page))
    out = {}
    for m in re.finditer(r'<a[^>]+href="([^"]+\.xlsx)"', t):
        ctx = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", t[max(0, m.start() - 700):m.start()]))
        last = list(re.finditer(r"за (20\d\d) год,? ((?:(?!за 20\d\d год)[^.]){0,160})", ctx))   # stop before the next heading
        if last and heading in last[-1].group(2):
            out.setdefault(int(last[-1].group(1)), raw.get(m.group(1), m.group(1)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("datasets", nargs="+", choices=list(R.DATASETS))
    ap.add_argument("--page-refresh", action="store_true")
    a = ap.parse_args(argv)
    lock = R.adopt_legacy()
    if a.page_refresh:
        page = get(R.SOURCE_PAGE).decode("utf-8", "ignore")
        (PAGE.parent / f"page_{dt.date.today().isoformat()}.html").write_text(page, encoding="utf-8")
    else:
        page = PAGE.read_text(encoding="utf-8", errors="ignore")
    for ds in a.datasets:
        links = resolve(page, R.DATASETS[ds]["heading"])
        for y in R.YEARS:
            k, dest = R.key(ds, y), R.path(ds, y)
            rec = lock["files"].get(k)
            if dest.exists() and rec:
                if R.sha256(dest) != rec["sha256"]:
                    print(f"[rpn] {k}: SHA-256 differs from the lock — left untouched")
                continue
            if y not in links:
                lock["files"][k] = {"dataset": ds, "year": y, "status": "missing_on_page"}
                print(f"[rpn] {k}: no link on the page")
                continue
            url = links[y] if links[y].startswith("http") else "https://rpn.gov.ru" + links[y]
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(get(url))
            data = dest.read_bytes()
            lock["files"][k] = {"dataset": ds, "year": y, "url": url, "path": str(dest.relative_to(R.ROOT)).replace("\\", "/"),
                                "bytes": len(data), "sha256": R.sha256(dest),
                                "retrieved": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                                "format": "xlsx (Office Open XML)" if data[:2] == b"PK" else "unknown", "status": "ok", "pinned_by": "src/common/rpn/lock.json"}
            print(f"[rpn] {k}: {len(data)} bytes {lock['files'][k]['sha256'][:12]}")
    lock["source_page"], lock["terms"] = R.SOURCE_PAGE, R.TERMS
    R.save_lock(lock)


if __name__ == "__main__":
    main()
