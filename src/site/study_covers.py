"""Approved study covers (owner-approved set v2, 2026-12-03) — the one component for cards, study pages, report
headers and social previews (REPORT_DESIGN_STANDARD §9).

Single source of metadata: the [cover] table of site/content/studies/<id>.toml (alt texts RU/EN, credit kind, repository)
and the [author] table of site/content/site.toml (the authorship line). The image files are prepared once by
tools/prepare_covers.py into web/assets/covers/ (published at /assets/covers/):
  <id>.webp 1600x900, <id>-card.webp 960x540, <id>-og.jpg 1200x630.
Nothing is drawn into the images: the authorship line is HTML/CSS (report_cover), localised by the page language
(<html lang>, set by every report when it renders) — no script of its own, no layout shift (fixed box sizes).

Adding a study: put <id>.webp into the source folder, run tools/prepare_covers.py, add [cover] to the study TOML.
"""
from __future__ import annotations

import html

from . import config as C

E = html.escape
BASE = "/assets/covers/"
CARD_W, CARD_H = 960, 540
FULL_W, FULL_H = 1600, 900
OG_W, OG_H = 1200, 630
CSS = "/assets/css/report-cover.css"


def files(sid: str) -> dict:
    return {"full": f"{BASE}{sid}.webp", "card": f"{BASE}{sid}-card.webp", "og": f"{BASE}{sid}-og.jpg"}


def has_cover(s: dict) -> bool:
    return "cover" in s and (C.WEB / "assets" / "covers" / f"{s['id']}-card.webp").is_file()


def alt(s: dict, lang: str) -> str:
    return s["cover"]["alt"][lang]


def srcset(sid: str) -> str:
    f = files(sid)
    return f'{f["card"]} {CARD_W}w, {f["full"]} {FULL_W}w'


def card_img(s: dict, cls: str, sizes: str, lazy: bool = True) -> str:
    """Cover inside a study card. The card link already carries the title, so the image is decorative there
    (alt=""): a descriptive alt would only repeat itself before the title for screen-reader users."""
    f = files(s["id"])
    return (f'<img class="{cls}" src="{f["card"]}" srcset="{srcset(s["id"])}" sizes="{sizes}" alt="" '
            f'width="{CARD_W}" height="{CARD_H}"' + (' loading="lazy"' if lazy else "") + ' decoding="async">')


def page_img(s: dict, lang: str, cls: str) -> str:
    f = files(s["id"])
    return (f'<img class="{cls}" src="{f["card"]}" srcset="{srcset(s["id"])}" sizes="(max-width: 860px) 100vw, 800px" '
            f'alt="{E(alt(s, lang))}" width="{CARD_W}" height="{CARD_H}" decoding="async">')


def credit(s: dict, author: dict, lang: str) -> str:
    if s["cover"].get("credit") == "project":   # team studies: no impression of sole authorship
        return author[f"project_{lang}"]
    return author[lang]


def repo(s: dict, author: dict) -> str:
    return s["cover"].get("repo") or author["repo"]


def report_cover(s: dict, author: dict) -> str:
    """Compact cover band above the report header (all reports, CS2 included). Both languages are in the markup;
    report-cover.css shows the one matching <html lang>. The whole picture stays visible (16:9 frame, no crop);
    the band around it is the same picture blurred. The credit is a separate link in the frame's bottom-right corner."""
    f = files(s["id"])
    sid = E(s["id"])
    imgs = "".join(
        f'<img class="qs-cover__img" data-cover-lang="{l}" lang="{l}" src="{f["card"]}" srcset="{srcset(s["id"])}" '
        f'sizes="(max-width: 560px) 270px, 400px" alt="{E(alt(s, l))}" width="{CARD_W}" height="{CARD_H}" decoding="async">'
        for l in C.LANGS)
    names = "".join(f'<span data-cover-lang="{l}" lang="{l}">{E(credit(s, author, l))} · GitHub</span>' for l in C.LANGS)
    return (f'<figure class="qs-cover" data-testid="report-cover" data-study="{sid}">'
            f'<img class="qs-cover__backdrop" src="{f["card"]}" alt="" aria-hidden="true" width="{CARD_W}" height="{CARD_H}" decoding="async">'
            f'<div class="qs-cover__frame">{imgs}'
            f'<a class="qs-cover__credit" data-testid="cover-credit" href="{E(repo(s, author))}" rel="noopener">'
            f'{names}<span class="qs-cover__arrow" aria-hidden="true"> ↗</span></a></div></figure>')
