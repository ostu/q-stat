"""Approved static resources of the PUBLIC builds (production, staging) — deny by default (Stage 20a, S20-01).

site/release_assets.toml lists, with SHA-256, every source file the public build may copy:
  [static]          site/static/<name>             -> assets/site/<name>
  [shared]          web/<path> needed by every page -> <path>
  [interactive]     web/<path> needed only when an interactive report is published (ECharts, licences)
  [reports.<id>]    web/reports/<id>/... and the shared files that report needs — only for mode = "full"
A source file that is not listed is NOT copied (reported in build.json -> excluded_unapproved);
a listed file whose content changed stops the build. The local build is not affected.

    python -m src.site.assets --status                 # what is approved / changed / unapproved
    python -m src.site.assets --approve static site.css
    python -m src.site.assets --approve shared assets/css/qstat.css
    python -m src.site.assets --approve-report coronavirus   # owner decision: lists the report's files
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tomllib
from pathlib import Path

from . import config as C
from .tomlw import dumps

FILE = C.SITE / "release_assets.toml"


class AssetError(SystemExit):
    pass


TEXT_SUFFIXES = {".css", ".js", ".mjs", ".json", ".html", ".svg", ".txt", ".xml"}


def read_norm(p: Path) -> bytes:
    """File bytes with LF line endings for text files (approval must not depend on git's autocrlf);
    binary and vendored files are taken exactly (web/assets/vendor is -text in .gitattributes)."""
    data = p.read_bytes()
    if (p.suffix.lower() in TEXT_SUFFIXES or p.name in ("LICENSE", "NOTICE")) and "vendor" not in p.parts:
        data = data.replace(bytes([13, 10]), bytes([10]))
    return data


def sha(p: Path) -> str:
    return hashlib.sha256(read_norm(p)).hexdigest()


def load() -> dict:
    d = tomllib.loads(FILE.read_text(encoding="utf-8")) if FILE.exists() else {}
    for k in ("static", "shared", "interactive", "reports"):
        d.setdefault(k, {})
    return d


def source(section: str, rel: str) -> Path:
    return (C.STATIC / rel) if section == "static" else (C.WEB / rel)


def approved_files(section: str, rel_paths, approved: dict | None = None) -> dict[str, bytes]:
    """Read the approved files of a section, verifying each hash. Missing approval or a changed hash -> AssetError."""
    approved = approved if approved is not None else load()
    table = approved[section] if section != "reports" else approved["reports"]
    out = {}
    for rel in rel_paths:
        if rel not in table:
            raise AssetError(f"public build: {section}/{rel} is not approved in site/release_assets.toml")
        p = source(section, rel)
        if not p.is_file():
            raise AssetError(f"public build: approved file {section}/{rel} is missing")
        data = read_norm(p)
        if hashlib.sha256(data).hexdigest() != table[rel]:
            raise AssetError(f"public build: {section}/{rel} changed since approval — review and re-approve "
                             f"(python -m src.site.assets --approve {section} {rel})")
        out[rel] = data
    return out


def static_for_public(approved: dict | None = None) -> tuple[dict[str, bytes], list[str]]:
    """Approved site/static files (verified) and the list of unapproved files that were left out."""
    approved = approved if approved is not None else load()
    present = sorted(f.relative_to(C.STATIC).as_posix() for f in C.STATIC.rglob("*") if f.is_file())
    listed = [r for r in present if r in approved["static"]]
    excluded = [r for r in present if r not in approved["static"]]
    missing = [r for r in approved["static"] if r not in present]
    if missing:
        raise AssetError(f"public build: approved static file(s) missing: {missing}")
    return approved_files("static", listed, approved), excluded


def report_files(rid: str, approved: dict | None = None) -> dict[str, bytes]:
    """All files of an interactive report approved for publication (web-relative path -> bytes)."""
    approved = approved if approved is not None else load()
    table = approved["reports"].get(rid)
    if not table:
        raise AssetError(f"public build: interactive report '{rid}' has mode=full but no approved file list "
                         f"(python -m src.site.assets --approve-report {rid})")
    out = {}
    for rel, h in table.items():
        p = C.WEB / rel
        if not p.is_file() or sha(p) != h:
            raise AssetError(f"public build: approved file of report '{rid}' missing or changed: {rel}")
        out[rel] = read_norm(p)
    for f in (C.WEB / "reports" / rid).rglob("*"):   # a new file in the report folder is never published silently
        rel = f.relative_to(C.WEB).as_posix()
        if f.is_file() and rel not in table:
            raise AssetError(f"public build: unapproved file in report '{rid}': {rel}")
    return out


def _write(d: dict):
    head = FILE.read_text(encoding="utf-8").split("\n[", 1)[0] if FILE.exists() else ""
    body = dumps({k: d[k] for k in ("static", "shared", "interactive") if k in d} | {"reports": d.get("reports", {})})
    FILE.write_text((head.rstrip() + "\n\n" if head.strip().startswith("#") else "") + body, encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--approve", nargs=2, metavar=("SECTION", "PATH"))
    ap.add_argument("--approve-report", metavar="REPORT_ID")
    a = ap.parse_args(argv)
    d = load()
    if a.approve:
        section, rel = a.approve
        if section not in ("static", "shared", "interactive"):
            raise SystemExit("section: static | shared | interactive")
        d[section][rel] = sha(source(section, rel))
        _write(d)
        print(f"approved {section}/{rel}")
    elif a.approve_report:
        rid = a.approve_report
        files = {f.relative_to(C.WEB).as_posix(): sha(f) for f in sorted((C.WEB / "reports" / rid).rglob("*")) if f.is_file()}
        for sub in ("assets", "components"):
            files.update({f.relative_to(C.WEB).as_posix(): sha(f) for f in sorted((C.WEB / sub).rglob("*")) if f.is_file()})
        d["reports"][rid] = files
        _write(d)
        print(f"approved {len(files)} files for report {rid}")
    else:
        for section in ("static", "shared", "interactive"):
            for rel, h in sorted(d[section].items()):
                p = source(section, rel)
                state = "ok" if p.is_file() and sha(p) == h else ("missing" if not p.is_file() else "CHANGED")
                print(f"{section:12} {state:8} {rel}")
        _, excluded = (lambda: static_for_public(d))() if all(
            source("static", r).is_file() for r in d["static"]) else ({}, [])
        for rel in excluded:
            print(f"{'static':12} {'UNAPPROVED':8} {rel}")
        for rid, files in d["reports"].items():
            print(f"{'report':12} {len(files):<8} {rid}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
