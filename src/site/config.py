"""Paths and constants of the Q-Stat site generator."""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
CONTENT = SITE / "content"
POSTS = CONTENT / "posts"
STUDIES = CONTENT / "studies"
STATIC = SITE / "static"
WEB = ROOT / "web"
DIST = ROOT / "dist"
MEDIA = SITE / "media"          # prepared copies of the published old-site images (python -m src.site.media)
# One public build (Stage 21b). "production" is the site itself (also the local preview); "staging" is the same
# content with the test-subdomain settings (noindex, robots Disallow, X-Robots-Tag, Basic Auth in .htaccess).
PROFILES = {"production": DIST / "site", "staging": DIST / "staging"}
PUBLIC_PROFILES = ("production", "staging")
# Folders the site generator may read (AC-2): public content, generator code and its tables. Everything else —
# data/ (archive, raw and private data), the historical folders, _docs, tests — is never read by a build.
PUBLIC_ROOTS = ("site", "web", "src/site", "_diagnostics/website/url_map.json")

# read-only historical sources (never written to; absent on a fresh clone)
ARCHIVE = ROOT / "data" / "q-stat.ru"
DUMP = ARCHIVE / "u946446_q-stat.sql"
UPLOADS = ARCHIVE / "wp-content" / "uploads"
URL_MAP = ROOT / "_diagnostics" / "website" / "url_map.json"
REGISTRY = ROOT / "_diagnostics" / "website" / "content_registry.json"
MEDIA_INVENTORY = ROOT / "_diagnostics" / "website" / "media_inventory.json"

BASE_URL = "https://q-stat.ru"
LANGS = ("ru", "en")
GMT_OFFSET = 10  # wp_options.gmt_offset of the old site

REPORT_IDS = ("coronavirus", "dtp", "hs-duels", "long-term", "panoramas", "voting2018", "waste", "wasteRussia", "almaty-air")


def url_quote(path: str) -> str:
    """Percent-encode a site path the way WordPress did (lower-case hex), keeping / and ASCII safe chars."""
    q = quote(path, safe="/-_.~")
    return re.sub(r"%[0-9A-F]{2}", lambda m: m.group(0).lower(), q)


def abs_url(path: str) -> str:
    return BASE_URL + url_quote(path)


def lang_path(path: str, lang: str) -> str:
    """'/about/' -> '/en/about/' for English."""
    return path if lang == "ru" else "/en" + path
