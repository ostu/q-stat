"""Prepare the published old-site images (Stage 21b): copy the files listed in site/publish.toml [media] from the
read-only archive (data/q-stat.ru/wp-content/uploads) to site/media/uploads, removing embedded metadata.

    python -m src.site.media            # copy / refresh, remove copies that are no longer listed
    python -m src.site.media --check    # verify that site/media matches the list (no writes)

This is part of preparing public content: the site build reads site/media only, never the archive.
Metadata removed (PII-7): JPEG APP1 (EXIF, XMP), APP13 (IPTC/Photoshop) and comments; PNG text and EXIF chunks.
Pixels are copied byte for byte."""
from __future__ import annotations

import argparse
import struct
import sys
import tomllib

from . import config as C

JPEG_DROP = {0xE1, 0xED, 0xFE}          # APP1 (EXIF/XMP), APP13 (IPTC), COM
PNG_DROP = {b"tEXt", b"iTXt", b"zTXt", b"eXIf", b"tIME"}


def strip_jpeg(b: bytes) -> bytes:
    if b[:2] != b"\xff\xd8":
        raise ValueError("not a JPEG")
    out, i = bytearray(b[:2]), 2
    while i < len(b):
        if b[i] != 0xFF:
            raise ValueError("broken JPEG marker")
        marker = b[i + 1]
        if marker == 0xDA:                   # start of scan: the rest is image data
            out += b[i:]
            break
        if 0xD0 <= marker <= 0xD9 or marker == 0x01:
            out += b[i:i + 2]
            i += 2
            continue
        size = struct.unpack(">H", b[i + 2:i + 4])[0]
        if marker not in JPEG_DROP:
            out += b[i:i + 2 + size]
        i += 2 + size
    return bytes(out)


def strip_png(b: bytes) -> bytes:
    if b[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    out, i = bytearray(b[:8]), 8
    while i < len(b):
        n = struct.unpack(">I", b[i:i + 4])[0]
        kind = b[i + 4:i + 8]
        chunk = b[i:i + 12 + n]
        if kind not in PNG_DROP:
            out += chunk
        i += 12 + n
    return bytes(out)


def strip(path: str, b: bytes) -> bytes:
    low = path.lower()
    if low.endswith((".jpg", ".jpeg")):
        return strip_jpeg(b)
    if low.endswith(".png"):
        return strip_png(b)
    raise ValueError(f"unsupported image type: {path}")


def listed() -> list[str]:
    return list(tomllib.loads((C.SITE / "publish.toml").read_text(encoding="utf-8")).get("media", {}).get("files", []))


def prepare(write: bool = True) -> dict:
    target = C.MEDIA / "uploads"
    want = {}
    for rel in listed():
        src = C.UPLOADS / rel
        if not src.is_file():
            raise SystemExit(f"media: {rel} is not in the archive ({C.UPLOADS})")
        want[rel] = strip(rel, src.read_bytes())
    have = {p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file()} if target.exists() else set()
    changed = [r for r, b in want.items() if not (target / r).is_file() or (target / r).read_bytes() != b]
    extra = sorted(have - set(want))
    if write:
        for r in changed:
            (target / r).parent.mkdir(parents=True, exist_ok=True)
            (target / r).write_bytes(want[r])
        for r in extra:
            (target / r).unlink()
    return {"listed": len(want), "changed": changed, "removed": extra}


def main(argv=None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    res = prepare(write=not a.check)
    print(f"media: {res['listed']} listed, {len(res['changed'])} to update, {len(res['removed'])} not listed")
    return 1 if a.check and (res["changed"] or res["removed"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
