"""Source fetching with version pinning and SHA-256 verification (Q-Stat common).

Every external input is described by a `Source` (id, URL, license, attribution). `fetch_all` downloads
missing files into a local cache (never tracked by Git) and verifies them against a lock file that
stores the SHA-256 of the exact bytes used for the published build. A mismatch stops the build unless
the caller explicitly asks to update the lock.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import os
import shutil
import urllib.request
from pathlib import Path

USER_AGENT = "q-stat-revival-pipeline/1.0 (+static report build)"


@dataclasses.dataclass(frozen=True)
class Source:
    id: str
    title: str
    url: str
    filename: str
    license: str
    attribution: str
    version: str               # commit SHA, release tag or "snapshot"
    publish_raw: bool = False  # may the raw file be redistributed in published artifacts?
    note: str = ""


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f)
    os.replace(tmp, dest)


class LockError(RuntimeError):
    pass


def fetch_all(sources: list[Source], cache_dir: Path, lock_path: Path, update_lock: bool = False,
              log=print) -> dict[str, dict]:
    """Ensure every source is present in cache and matches the lock. Returns provenance records."""
    lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}
    records: dict[str, dict] = {}
    changed = False
    for s in sources:
        path = cache_dir / s.id / s.filename
        if not path.exists():
            log(f"[fetch] {s.id}: downloading")
            _download(s.url, path)
        digest = sha256_file(path)
        entry = lock.get(s.id)
        if entry is None or update_lock:
            lock[s.id] = {"sha256": digest, "url": s.url, "version": s.version,
                          "retrieved": dt.date.fromtimestamp(path.stat().st_mtime).isoformat(),
                          "bytes": path.stat().st_size}
            changed = True
        elif entry["sha256"] != digest or entry["url"] != s.url:
            raise LockError(f"{s.id}: cached file does not match sources.lock.json "
                            f"(expected {entry['sha256'][:12]}…, got {digest[:12]}…). "
                            f"Delete the cache entry to re-download, or rebuild with --update-lock "
                            f"after reviewing the upstream change.")
        records[s.id] = {**dataclasses.asdict(s), **lock[s.id], "path": str(path)}
        log(f"[fetch] {s.id}: ok sha256={digest[:12]}…")
    if changed:
        lock_path.write_text(json.dumps(lock, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return records


def public_record(rec: dict) -> dict:
    """Provenance fields safe to publish (no local paths)."""
    keep = ("id", "title", "url", "version", "sha256", "retrieved", "bytes", "license", "attribution",
            "publish_raw", "note")
    return {k: rec[k] for k in keep if k in rec}
