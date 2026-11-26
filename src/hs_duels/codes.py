"""Deck-code grammar of the original study (q-stat.ru post, 2021) and a strict parser.

    [!]CC H T [#feat] [_P1] [_P2] [_ST] (turns)

CC = class or special hero id, H = hero power digit, T = signature treasure digit, feat = starting-deck
feature, P1/P2 = passive ids (3 capital letters), ST = super-treasure id (2 capital letters),
"!" = loss of the recorder, "(n)" = number of turns. Unknown parts of an opponent's deck are left out.

Nothing is repaired: a code that does not match the grammar is classified (`status`) and only the result
("!") is kept; no attribute of a malformed code is guessed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

FIGHT = re.compile(
    r"^(?P<loss>!?)(?P<cls>[A-Z]{2})(?P<hp>\d?)(?P<tr>\d?)(?:#(?P<feat>[a-z]+))?"
    r"(?P<p>(?:_[A-Z]{3}){0,2})(?:_(?P<st>[A-Z]{2}))?\((?P<turns>\d+)\)$"
)
PLAYER = re.compile(
    r"^(?P<cls>[A-Z]{2})(?P<hp>\d?)(?P<tr>\d?)(?:#(?P<feat>[a-z]+))?(?P<p>(?:_[A-Z]{3}){0,2})(?:_(?P<st>[A-Z]{2}))?$"
)


@dataclass
class Deck:
    status: str                      # ok | malformed:<kind>
    cls: str | None = None           # entity id (class or special hero), None if not recoverable
    hero_power: str | None = None    # cls + digit
    treasure: str | None = None      # cls + digit
    feature: str | None = None       # cls + "#" + feat
    passives: list[str] = field(default_factory=list)
    super_treasure: str | None = None
    turns: int | None = None
    win: bool | None = None          # fights only (recorder's perspective)


def _malformed_kind(code: str) -> str:
    if "(" not in code:
        return "no_turns"
    if code.endswith("()"):
        return "empty_turns"
    if "__" in code or "_(" in code or code.endswith("_"):
        return "empty_component"
    if "-" in code:
        return "wrong_separator"
    return "other"


def _fill(m: re.Match, deck: Deck) -> Deck:
    c = m.group("cls")
    deck.cls = c
    deck.hero_power = c + m.group("hp") if m.group("hp") else None
    deck.treasure = c + m.group("tr") if m.group("tr") else None
    deck.feature = c + "#" + m.group("feat") if m.group("feat") else None
    deck.passives = [x for x in m.group("p").split("_") if x]
    deck.super_treasure = m.group("st") or None
    return deck


def parse_fight(raw: str, known_entities: set[str]) -> Deck:
    code = raw.strip()
    win = not code.startswith("!")
    m = FIGHT.match(code)
    if m:
        d = _fill(m, Deck(status="ok", win=win))
        d.turns = int(m.group("turns"))
        if d.cls not in known_entities:
            d.status = "unknown_entity"
        return d
    # only the result ("!") is unambiguous in a malformed code; attributes are not guessed
    return Deck(status="malformed:" + _malformed_kind(code), win=win)


def parse_player(raw: str, known_entities: set[str]) -> Deck:
    code = raw.strip()
    m = PLAYER.match(code)
    if not m:
        return Deck(status="malformed:" + _malformed_kind(code))
    d = _fill(m, Deck(status="ok"))
    if d.cls not in known_entities:
        d.status = "unknown_entity"
    return d
