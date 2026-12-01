"""Own, generated illustrations: SVG covers for cards/articles and PNG images for Open Graph.

No third-party imagery: abstract data-like motifs (bars, lines, dots) seeded deterministically by the item key.
PNG is written with zlib (stdlib) — no imaging library is needed.
"""
from __future__ import annotations

import hashlib
import html
import math
import struct
import zlib

PALETTE = {  # theme -> (background, accent)
    "health": ("#0f5257", "#5fd3c4"), "roads": ("#7a3b0a", "#ffb35c"), "elections": ("#3f2a7a", "#b9a2ff"),
    "city": ("#0b4a6f", "#7cc7f2"), "waste": ("#35530f", "#b5e06a"), "games": ("#6b1430", "#ff8fab"),
    "personal": ("#1c3f8f", "#93b5ff"), "environment": ("#5a3416", "#ffc07a"), "powerbi": ("#5c4300", "#ffd25c"), "open-data": ("#173f7a", "#8fb8ff"),
    "default": ("#25313f", "#a9b8cb"),
}


class _Rng:
    def __init__(self, key: str):
        self.state = int(hashlib.sha256(key.encode()).hexdigest()[:12], 16)

    def __call__(self) -> float:
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) % (1 << 64)
        return (self.state >> 11) / float(1 << 53)


def _hex(c: str) -> tuple:
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _series(rng: _Rng, n: int, motif: str) -> list:
    if motif == "waves":
        return [0.25 + 0.55 * abs(math.sin(i / n * math.pi * 2.6 + 0.4)) * (0.6 + 0.4 * rng()) for i in range(n)]
    if motif == "ladder":
        v, out = 0.2, []
        for _ in range(n):
            v = min(0.95, max(0.12, v + (rng() - 0.35) * 0.18))
            out.append(v)
        return out
    return [0.18 + 0.72 * rng() for _ in range(n)]


def svg_cover(key: str, theme: str, motif: str, label: str, sub: str = "") -> str:
    bg, ac = PALETTE.get(theme, PALETTE["default"])
    rng = _Rng(key)
    w, h = 800, 450
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{html.escape(label)}">',
             f'<rect width="{w}" height="{h}" fill="{bg}"/>']
    base, left, right = 400, 60, 740
    if motif in ("map", "dots"):
        for _ in range(140 if motif == "map" else 70):
            x, y = left + rng() * (right - left), 120 + rng() * 280
            r = 2 + rng() * (5 if motif == "map" else 12)
            parts.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" fill="{ac}" fill-opacity="{0.25 + rng() * 0.6:.2f}"/>')
    elif motif == "grid":
        for gx in range(12):
            for gy in range(5):
                parts.append(f'<rect x="{left + gx * 56}" y="{150 + gy * 50}" width="50" height="44" rx="4" fill="{ac}" fill-opacity="{0.1 + rng() * 0.8:.2f}"/>')
    elif motif in ("waves", "ladder", "lines"):
        vals = _series(rng, 40, motif)
        pts = " ".join(f"{left + i * (right - left) / 39:.1f},{base - v * 260:.1f}" for i, v in enumerate(vals))
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{ac}" stroke-width="5" stroke-linejoin="round"/>')
        parts.append(f'<polygon points="{left},{base} {pts} {right},{base}" fill="{ac}" fill-opacity="0.18"/>')
    else:  # bars, columns, blocks, stack
        n = {"columns": 7, "blocks": 12, "stack": 10}.get(motif, 18)
        vals = _series(rng, n, motif)
        bw = (right - left) / n
        for i, v in enumerate(vals):
            x, top = left + i * bw + bw * 0.15, base - v * 270
            if motif == "stack":
                split = top + (base - top) * (0.3 + rng() * 0.4)
                parts.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw * 0.7:.1f}" height="{split - top:.1f}" fill="{ac}"/>')
                parts.append(f'<rect x="{x:.1f}" y="{split:.1f}" width="{bw * 0.7:.1f}" height="{base - split:.1f}" fill="{ac}" fill-opacity="0.45"/>')
            else:
                op = 0.85 if motif != "blocks" else 0.35 + 0.5 * rng()
                parts.append(f'<rect x="{x:.1f}" y="{top:.1f}" width="{bw * 0.7:.1f}" height="{base - top:.1f}" rx="2" fill="{ac}" fill-opacity="{op:.2f}"/>')
    parts.append(f'<line x1="{left}" y1="{base}" x2="{right}" y2="{base}" stroke="{ac}" stroke-opacity="0.5" stroke-width="2"/>')
    parts.append('<g font-family="Segoe UI, system-ui, -apple-system, Roboto, Arial, sans-serif" fill="#ffffff">')
    parts.append(f'<circle cx="84" cy="70" r="24" fill="none" stroke="#ffffff" stroke-width="7"/><line x1="96" y1="83" x2="110" y2="97" stroke="#ffffff" stroke-width="7" stroke-linecap="round"/>')
    parts.append(f'<text x="128" y="80" font-size="30" font-weight="600">{html.escape(label)}</text>')
    if sub:
        parts.append(f'<text x="128" y="112" font-size="22" fill-opacity="0.8">{html.escape(sub)}</text>')
    parts.append("</g></svg>\n")
    return "".join(parts)


def favicon_svg() -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#1f5fbf"/>'
            '<circle cx="30" cy="30" r="15" fill="none" stroke="#fff" stroke-width="7"/>'
            '<line x1="38" y1="38" x2="48" y2="48" stroke="#fff" stroke-width="7" stroke-linecap="round"/></svg>\n')


# ---------------------------------------------------------------- PNG (stdlib)
def _png(width: int, height: int, rows: list) -> bytes:
    raw = b"".join(b"\x00" + bytes(r) for r in rows)

    def chunk(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _ring_rows(rows, cx, cy, r_out, r_in, color, width):
    for y in range(max(0, cy - r_out), min(len(rows), cy + r_out + 1)):
        dy = y - cy
        xo = math.isqrt(max(0, r_out * r_out - dy * dy))
        xi = math.isqrt(max(0, r_in * r_in - dy * dy)) if abs(dy) < r_in else -1
        segs = [(cx - xo, cx + xo)] if xi < 0 else [(cx - xo, cx - xi), (cx + xi, cx + xo)]
        for a, b in segs:
            a, b = max(0, a), min(width - 1, b)
            if b >= a:
                rows[y][a * 3:(b + 1) * 3] = bytes(color) * (b - a + 1)


def _tail(rows, x0, y0, length, thick, color, width):
    for i in range(length):
        y = y0 + i
        a = x0 + i - thick // 2
        if 0 <= y < len(rows):
            a, b = max(0, a), min(width - 1, a + thick)
            rows[y][a * 3:(b + 1) * 3] = bytes(color) * (b - a + 1)


def og_png(key: str, theme: str, motif: str, width: int = 1200, height: int = 630) -> bytes:
    bg, ac = (_hex(c) for c in PALETTE.get(theme, PALETTE["default"]))
    rng = _Rng(key)
    rows = [bytearray(bytes(bg) * width) for _ in range(height)]
    n = 24
    vals = _series(rng, n, motif if motif in ("waves", "ladder") else "bars")
    left, right, base = 90, width - 90, height - 90
    bw = (right - left) // n
    for i, v in enumerate(vals):
        top = int(base - v * 330)
        col = _mix(bg, ac, 0.55 + 0.4 * rng())
        x0, x1 = left + i * bw + bw // 8, left + i * bw + bw - bw // 8
        for y in range(top, base):
            rows[y][x0 * 3:x1 * 3] = bytes(col) * (x1 - x0)
    white = (255, 255, 255)
    _ring_rows(rows, 140, 130, 52, 37, white, width)
    _tail(rows, 172, 162, 34, 15, white, width)
    for y in range(base, base + 4):
        rows[y][left * 3:right * 3] = bytes(_mix(bg, ac, 0.6)) * (right - left)
    return _png(width, height, rows)


def logo_png(size: int = 512) -> bytes:
    bg = _hex("#1f5fbf")
    rows = [bytearray(bytes(bg) * size) for _ in range(size)]
    c = size // 2 - size // 16
    _ring_rows(rows, c, c, int(size * 0.3), int(size * 0.2), (255, 255, 255), size)
    _tail(rows, c + int(size * 0.2), c + int(size * 0.2), int(size * 0.17), int(size * 0.11), (255, 255, 255), size)
    return _png(size, size, rows)


def image_size(data: bytes) -> tuple | None:
    """(width, height) of a PNG or JPEG file, or None."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", data[16:24])
    if data[:2] == b"\xff\xd8":
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", data[i + 5:i + 9])
                return w, h
            seg = struct.unpack(">H", data[i + 2:i + 4])[0]
            i += 2 + seg
    return None
