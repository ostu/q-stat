"""hs-duels, decision H1 (S1 + S2): one-off snapshot of the historical sources, stdlib only.

S2 — downloads the two published Google spreadsheets used by the original model. Their URLs are
read from hs-duels.pbit at run time, so no document ID is stored in Git.
S1 — copies hs-duels.pbix next to the snapshot (byte copy, the original is not touched) so that
the cache extraction works on a fixed file.

Usage:
    python -I -X utf8 _diagnostics/hs-duels/snapshot_sources.py <hs-duels dir> <out dir>

<out dir> must be outside Git (data/raw/hs-duels/...). Writes snapshot.lock.json with SHA-256,
size and retrieval time. Prints only file names, sizes and hashes.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _readers import joined, read_pbi_json, redact_ids  # noqa: E402


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def source_urls(pbit):
    model = read_pbi_json(pbit, "DataModelSchema")["model"]
    texts = [joined(p["source"].get("expression")) for t in model["tables"] for p in t["partitions"]]
    texts += [joined(e["expression"]) for e in model.get("expressions", [])]
    found = {}
    for t in texts:
        for u in re.findall(r'Web\.Contents\("([^"]+)"\)', t):
            sheets = set(re.findall(r'Item="([^"]+)",Kind="Sheet"', t))
            found.setdefault(u, set()).update(sheets)
    # the main workbook holds the dictionaries; the "free" one only fights + players
    return sorted(found.items(), key=lambda kv: -len(kv[1]))


def main(src, out):
    os.makedirs(out, exist_ok=True)
    lock = {"created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
            "decision": "H1 = S1 + S2 (owner, 2026-11-26)", "files": {}}
    for (url, sheets), name in zip(source_urls(os.path.join(src, "hs-duels.pbit")), ("google_main.xlsx", "google_free.xlsx")):
        dst = os.path.join(out, name)
        req = urllib.request.Request(url, headers={"User-Agent": "q-stat-snapshot/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r, open(dst, "wb") as f:
            ctype = r.headers.get("Content-Type", "")
            shutil.copyfileobj(r, f)
        lock["files"][name] = {"kind": "S2", "url": url, "url_redacted": redact_ids(url),
                               "sheets_used_by_model": sorted(sheets), "content_type": ctype,
                               "bytes": os.path.getsize(dst), "sha256": sha256(dst)}
    pbix = os.path.join(src, "hs-duels.pbix")
    dst = os.path.join(out, "hs-duels_2022-05-01.pbix")
    shutil.copyfile(pbix, dst)
    lock["files"]["hs-duels_2022-05-01.pbix"] = {"kind": "S1", "source": "hs-duels/hs-duels.pbix",
                                                 "bytes": os.path.getsize(dst), "sha256": sha256(dst),
                                                 "source_sha256": sha256(pbix)}
    with open(os.path.join(out, "snapshot.lock.json"), "w", encoding="utf-8") as f:
        json.dump(lock, f, ensure_ascii=False, indent=1)
    for name, meta in lock["files"].items():
        print(name, meta["kind"], meta["bytes"], meta["sha256"], meta.get("url_redacted", ""), meta.get("content_type", ""))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
