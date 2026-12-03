"""Prepare the approved study covers for the site (owner-approved set v2, 2026-12-03).

    python tools/prepare_covers.py [source_dir]      # default: _incoming/covers (local, outside Git)
    python tools/prepare_covers.py --check           # verify web/assets/covers against site/content/covers_lock.json

For every study in site/content/studies/*.toml the source `<id>.webp` is converted with ffmpeg (libwebp, mjpeg) into
web/assets/covers/:
  <id>.webp       1600x900   full cover (report header on wide / high-density screens, study pages)
  <id>-card.webp   960x540   light version for cards and the report header (target 80-180 KB)
  <id>-og.jpg     1200x630   social preview (Open Graph / Twitter); centre crop of 16:9, JPEG for compatibility
Metadata is removed (-map_metadata -1); nothing is drawn on the images (no text, no credit). The source and output
hashes and sizes go to site/content/covers_lock.json (provenance; read by tests, not by the site build).

ffmpeg is a preparation tool only (like tools/vendor_*.py): the site build stays stdlib-only and copies the files.
The sources are decorative AI illustrations approved by the owner; they are never generated or edited here.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STUDIES = ROOT / "site" / "content" / "studies"
DEST = ROOT / "web" / "assets" / "covers"
LOCK = ROOT / "site" / "content" / "covers_lock.json"
CARD_RANGE = (80_000, 180_000)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def probe(p: Path) -> tuple[int, int, str]:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,codec_name",
                          "-of", "csv=p=0", str(p)], capture_output=True, text=True, check=True).stdout.strip()
    codec, w, h = out.split(",")
    return int(w), int(h), codec


def ffmpeg(src: Path, dst: Path, vf: str, codec: list[str]) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf, "-map_metadata", "-1", *codec, str(dst)], check=True)


def webp(q: int) -> list[str]:
    return ["-c:v", "libwebp", "-quality", str(q), "-compression_level", "6", "-preset", "picture"]


def study_ids() -> list[str]:
    return sorted(tomllib.loads(f.read_text(encoding="utf-8"))["id"] for f in STUDIES.glob("*.toml"))


def prepare(src_dir: Path) -> dict:
    ids = study_ids()
    missing = [i for i in ids if not (src_dir / f"{i}.webp").is_file()]
    if missing:
        raise SystemExit(f"covers: source files missing in {src_dir}: {', '.join(missing)} — nothing written")
    DEST.mkdir(parents=True, exist_ok=True)
    lock = {"note": "Approved study covers (set v2). Sources: decorative AI illustrations approved by the owner; "
                    "outputs made by tools/prepare_covers.py. Provenance only — the site build does not read this file.",
            "covers": {}}
    for i in ids:
        src = src_dir / f"{i}.webp"
        w, h, codec = probe(src)
        if codec != "webp" or abs(w / h - 16 / 9) > 0.005:
            raise SystemExit(f"covers: {src.name} is {codec} {w}x{h}, expected WebP 16:9")
        full, card, og = DEST / f"{i}.webp", DEST / f"{i}-card.webp", DEST / f"{i}-og.jpg"
        # 1672x941 -> 1600x900 / 960x540: uniform scaling (aspect change < 0.1 %), no crop
        ffmpeg(src, full, "scale=1600:900:flags=lanczos", webp(82))
        q = 86
        while True:
            ffmpeg(src, card, "scale=960:540:flags=lanczos", webp(q))
            size = card.stat().st_size
            if size > CARD_RANGE[1] and q > 70:
                q -= 3
            elif size < CARD_RANGE[0] and q < 92:
                q += 2
            else:
                break
        # OG: width 1200 keeps 16:9 (675 px high), then the centre 630 px (22-23 px trimmed top and bottom)
        ffmpeg(src, og, "scale=1200:675:flags=lanczos,crop=1200:630:0:22", ["-c:v", "mjpeg", "-q:v", "3", "-pix_fmt", "yuvj420p"])
        lock["covers"][i] = {
            "source": {"name": src.name, "sha256": sha(src), "bytes": src.stat().st_size, "width": w, "height": h},
            "outputs": {p.name: {"sha256": sha(p), "bytes": p.stat().st_size, "width": pw, "height": ph}
                        for p, pw, ph in ((full, 1600, 900), (card, 960, 540), (og, 1200, 630))},
            "card_quality": q,
        }
        print(f"{i:16} source {src.stat().st_size / 1024:6.0f} KB -> full {full.stat().st_size / 1024:5.0f} KB, "
              f"card {card.stat().st_size / 1024:4.0f} KB (q{q}), og {og.stat().st_size / 1024:4.0f} KB")
    LOCK.write_text(json.dumps(lock, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    return lock


def check() -> int:
    lock = json.loads(LOCK.read_text(encoding="utf-8"))["covers"]
    bad = [f"{i}: {name}" for i, c in lock.items() for name, o in c["outputs"].items()
           if not (DEST / name).is_file() or sha(DEST / name) != o["sha256"]]
    bad += [f"{i}: not in lock" for i in study_ids() if i not in lock]
    print("covers: OK" if not bad else "covers: mismatch\n  " + "\n  ".join(bad))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--check" in sys.argv:
        raise SystemExit(check())
    if not shutil.which("ffmpeg"):
        raise SystemExit("ffmpeg is required for preparing covers (not for building the site)")
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    prepare(Path(args[0]) if args else ROOT / "_incoming" / "covers")
