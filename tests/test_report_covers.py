"""Approved study covers and the authorship line on study cards (Report Covers & Authorship v1.2, REPORT_DESIGN_STANDARD §1.12).
Build level; browser checks in tests/e2e/test_report_covers_ui.py."""
from __future__ import annotations

import hashlib
import json
import re
import struct
import tomllib

import pytest

from src.site import config as C
from src.site import cs2
from src.site import study_covers
from src.site.build import build
from src.site.check import check

STUDIES = {s["id"]: s for s in (tomllib.loads(f.read_text(encoding="utf-8")) for f in C.STUDIES.glob("*.toml"))}
AUTHOR = tomllib.loads((C.CONTENT / "site.toml").read_text(encoding="utf-8"))["author"]
LOCK = json.loads((C.CONTENT / "covers_lock.json").read_text(encoding="utf-8"))["covers"]
COVERS = C.WEB / "assets" / "covers"
TEAM = {"waste", "wasteRussia"}           # hackathon team studies: neutral project credit
HAS_CS2 = cs2.available("aggregated")
REPORTS = list(C.REPORT_IDS) + (["cs2-tournament"] if HAS_CS2 else [])


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def image_size(b: bytes) -> tuple[int, int, str]:
    """(width, height, format) from the file header: WebP (VP8 / VP8L / VP8X) or baseline/progressive JPEG."""
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        kind = b[12:16]
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", b[26:30])
            return w & 0x3FFF, h & 0x3FFF, "webp"
        if kind == b"VP8L":
            v = int.from_bytes(b[21:25], "little")
            return (v & 0x3FFF) + 1, ((v >> 14) & 0x3FFF) + 1, "webp"
        if kind == b"VP8X":
            return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1, "webp"
    if b[:2] == b"\xff\xd8":
        i = 2
        while i < len(b):
            marker, size = b[i + 1], struct.unpack(">H", b[i + 2:i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2):
                h, w = struct.unpack(">HH", b[i + 5:i + 9])
                return w, h, "jpeg"
            i += 2 + size
    raise ValueError("unknown image")


@pytest.fixture(scope="module")
def site():
    build("production")
    return C.PROFILES["production"]


# ------------------------------------------------------------------ metadata and files
def test_every_study_has_a_cover():
    assert set(STUDIES) == set(LOCK) and len(STUDIES) == 10
    for sid, s in STUDIES.items():
        c = s["cover"]
        assert c["credit"] in ("author", "project"), sid
        assert c["repo"].startswith("https://github.com/ostu/"), sid
        for lang in C.LANGS:
            assert len(c["alt"][lang]) > 20, (sid, lang)
        assert c["alt"]["ru"] != c["alt"]["en"]
    assert {sid for sid, s in STUDIES.items() if s["cover"]["credit"] == "project"} == TEAM
    assert STUDIES["cs2-tournament"]["cover"]["repo"] == "https://github.com/ostu/cs2-tournament-analytics"
    assert AUTHOR == {"ru": "Алексей Федорищев", "en": "Aleksei Fedorishchev", "repo": "https://github.com/ostu/q-stat",
                      "project_ru": "Проект Q-Stat", "project_en": "Q-Stat project"}


@pytest.mark.parametrize("sid", sorted(STUDIES))
def test_cover_files(sid):
    expect = {f"{sid}.webp": (1600, 900, "webp"), f"{sid}-card.webp": (960, 540, "webp"), f"{sid}-og.jpg": (1200, 630, "jpeg")}
    for name, dims in expect.items():
        b = (COVERS / name).read_bytes()
        assert image_size(b) == dims, name
        assert _sha(b) == LOCK[sid]["outputs"][name]["sha256"], f"{name} differs from covers_lock.json"
        assert b"Exif" not in b[:4096] and b"XMP " not in b[:4096], name    # metadata removed
    assert 80_000 <= (COVERS / f"{sid}-card.webp").stat().st_size <= 180_000
    assert set(p.name for p in COVERS.glob(f"{sid}*")) >= set(expect)


def test_covers_folder_holds_only_prepared_files():
    want = {n for c in LOCK.values() for n in c["outputs"]}
    assert {p.name for p in COVERS.iterdir()} == want


# ------------------------------------------------------------------ the built site
CREDIT = {"author": {"ru": "Алексей Федорищев · GitHub", "en": "Aleksei Fedorishchev · GitHub"},
          "project": {"ru": "Проект Q-Stat · GitHub", "en": "Q-Stat project · GitHub"}}


@pytest.mark.parametrize("rid", REPORTS)
def test_reports_show_no_cover_but_keep_open_graph(site, rid):
    """v1.2 (owner): the analytical reports have no cover block; the page is the report's own compact layout.
    The individual social preview of the study stays."""
    s = STUDIES[rid]
    t = (site / "reports" / rid / "index.html").read_text(encoding="utf-8")
    body = t[t.index("<body"):]
    for gone in ("qs-cover", "report-cover", "/assets/covers/", "card-credit", "github.com/ostu"):
        assert gone not in body, (rid, gone)                              # no block, no image load, no credit
    assert "report-cover.css" not in t
    if rid != "cs2-tournament":
        assert '<body>\n  <div id="app">' in t                             # #app is again the first element
    for need in (f'<meta property="og:image" content="https://q-stat.ru/assets/covers/{rid}-og.jpg">',
                 '<meta property="og:image:width" content="1200">', '<meta property="og:image:height" content="630">',
                 '<meta property="og:image:type" content="image/jpeg">', '<meta name="twitter:card" content="summary_large_image">',
                 f'<meta property="og:title" content="{s["title"]["ru"]}">', 'property="og:description"',
                 f'<meta property="og:image:alt" content="{study_covers.alt(s, "ru")}">'):
        assert need in t, need
    assert (site / "assets" / "covers" / f"{rid}-og.jpg").is_file()
    assert not (site / "assets" / "css" / "report-cover.css").exists()


def test_report_sources_unchanged_by_covers(site):
    """The web/ sources and the CS2 integration are back to what they were before the covers (only OG tags differ)."""
    for rid in C.REPORT_IDS:
        src = (C.WEB / "reports" / rid / "index.html").read_text(encoding="utf-8")
        assert "cover" not in src.lower()


def test_cs2_integrity(site):
    if not HAS_CS2:
        pytest.skip("CS2 pinned build not available")
    assert cs2.verify_integrated(site / "reports" / "cs2-tournament", site, "aggregated") == []


@pytest.mark.parametrize("lang", C.LANGS)
def test_cards_use_approved_covers_and_credit(site, lang):
    for page in ("index.html", "reports/index.html"):
        t = (site / C.lang_path("/", lang).lstrip("/") / page).read_text(encoding="utf-8")
        for sid, s in STUDIES.items():
            m = re.search(rf'<article class="study-card[^"]*"[^>]*data-study="{re.escape(sid)}">(.*?)</article>', t, re.S)
            assert m, (page, sid)
            card = m.group(1)
            assert f'src="/assets/covers/{sid}-card.webp"' in card and 'width="960" height="540"' in card
            # the card link (cover + title) closes before the credit starts: two sibling links, never nested
            link_end = card.index("</a>")
            assert card.index('<a class="study-card__link"') < link_end < card.index('class="study-card__credit-box"')
            assert card[:link_end].count("<a ") == 1
            credits = re.findall(r'<a class="study-card__credit" data-testid="card-credit" href="([^"]+)" rel="noopener">([^<]+)'
                                 r'<span aria-hidden="true"> ↗</span></a>', card)
            assert credits == [(s["cover"]["repo"], CREDIT[s["cover"]["credit"]][lang])], (page, sid, credits)
            if sid in TEAM:
                assert AUTHOR["ru"] not in card and AUTHOR["en"] not in card
        assert "/assets/covers/study-" not in t                               # generated study covers are gone


def test_study_pages_og(site):
    """Other pages keep their own previews; every og:image of the build exists (check.py) and points to production."""
    for p in site.rglob("*.html"):
        for u in re.findall(r'property="og:image" content="([^"]+)"', p.read_text(encoding="utf-8")):
            assert u.startswith("https://q-stat.ru/assets/"), (p, u)
    assert check("production")["errors"] == []


def test_incoming_sources_not_published(site):
    sources = {c["source"]["sha256"] for c in LOCK.values()}
    for p in site.rglob("*"):
        if p.is_file():
            assert "_incoming" not in p.as_posix()
            if p.suffix in (".webp", ".jpg"):
                assert _sha(p.read_bytes()) not in sources, p
    for p in site.rglob("*"):
        if p.is_file() and p.suffix in (".html", ".js", ".css", ".json", ".xml", ".txt"):
            assert "_incoming" not in p.read_text(encoding="utf-8", errors="replace"), p
    assert not list(site.rglob("covers_lock.json")) and not list(site.rglob("prepare_covers.py"))
