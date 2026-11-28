"""Reproducibility policy for the report pipelines (Stage 20a, S20-10).

The report builders (src/<report>/build.py) write the analytical data deterministically, but record the moment
of the run in `meta.json` ("built") and in `manifest.json` ("built" and the SHA-256 of meta.json, which therefore
changes too). The policy is:
  * the "built" timestamp is informational — it says when the files were produced, not which data they hold;
  * two runs on the same inputs are equivalent when their files are byte-identical after normalisation:
    drop "built" from meta.json and manifest.json, and drop manifest entries for meta.json / manifest.json;
  * the static site (src/site) and the CS2 export use fixed dates (content dates / commit date) and are
    byte-identical without normalisation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

VOLATILE_FILES = ("meta.json", "manifest.json")


def normalized_bytes(path: Path) -> bytes:
    data = path.read_bytes()
    if path.name not in VOLATILE_FILES:
        return data
    obj = json.loads(data)
    if isinstance(obj, dict):
        obj.pop("built", None)
        files = obj.get("files")
        if isinstance(files, dict):
            for name in VOLATILE_FILES:
                files.pop(name, None)
    return json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")


def normalized_digest(directory: Path) -> dict[str, str]:
    """{relative path: SHA-256 of the normalised content} for every file of a report output folder."""
    return {p.relative_to(directory).as_posix(): hashlib.sha256(normalized_bytes(p)).hexdigest()
            for p in sorted(directory.rglob("*")) if p.is_file()}


def equivalent(a: Path, b: Path) -> list[str]:
    """Files that differ between two runs after normalisation (empty list = reproducible)."""
    da, db = normalized_digest(a), normalized_digest(b)
    return sorted(k for k in da.keys() | db.keys() if da.get(k) != db.get(k))
