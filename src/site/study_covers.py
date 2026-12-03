"""Approved study covers (owner-approved set v2, 2026-12-03) — the one component for study cards, study pages and
social previews (REPORT_DESIGN_STANDARD §1.12). The analytical reports themselves show no cover (owner, v1.2).

Single source of metadata: the [cover] table of site/content/studies/<id>.toml (alt texts RU/EN, credit kind, repository)
and the [author] table of site/content/site.toml (the authorship line). The image files are prepared once by
tools/prepare_covers.py into web/assets/covers/ (published at /assets/covers/):
  <id>.webp 1600x900, <id>-card.webp 960x540, <id>-og.jpg 1200x630.
Nothing is drawn into the images: the authorship line on a card is an HTML link laid over the cover's bottom-right
corner (card_credit), a sibling of the card's own link — never nested in it.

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


def card_credit(s: dict, author: dict, lang: str) -> str:
    """Authorship link over the bottom-right corner of a card's cover. The positioning box has the cover's size and
    lets clicks through (pointer-events: none) except on the link itself, so the card link and the credit are two
    independent targets without nesting. Placed right after the card link, it is the next Tab stop after it."""
    return (f'<div class="study-card__credit-box"><a class="study-card__credit" data-testid="card-credit" '
            f'href="{E(repo(s, author))}" rel="noopener">{E(credit(s, author, lang))} · GitHub'
            f'<span aria-hidden="true"> ↗</span></a></div>')
