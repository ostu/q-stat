"""Read-only parser for a mysqldump file of the old q-stat.ru WordPress (Stage 17 audit).

The dump is treated as data: nothing is executed, no database is created, no value is
sent anywhere. Callers must never print values of secret-bearing tables/columns
(wp_users.user_pass / user_email / user_activation_key, wp_options values outside an
allowlist, wp_usermeta session tokens, comment author e-mail / IP).

Usage from another script:  rows = read_tables(path, {"wp_posts"})  -> {table: [tuple, ...]}
Columns: columns(path) -> {table: [col, ...]} (from CREATE TABLE).
"""
from __future__ import annotations

import re
from pathlib import Path

_CREATE = re.compile(r"CREATE TABLE `([^`]+)` \((.*?)\n\)", re.S)
_COL = re.compile(r"^\s*`([^`]+)`", re.M)
_ESC = {"0": "\0", "n": "\n", "r": "\r", "t": "\t", "Z": "\x1a", "b": "\b"}


def columns(path: Path) -> dict[str, list[str]]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    return {m.group(1): _COL.findall(m.group(2)) for m in _CREATE.finditer(text)}


def _parse_values(s: str, i: int):
    """Parse `(v,v,...),(...)...;` starting at s[i]; yield tuples."""
    n = len(s)
    while i < n:
        c = s[i]
        if c == "(":
            row, i = _parse_row(s, i + 1)
            yield row
        elif c == ";":
            return
        else:
            i += 1


def _parse_row(s: str, i: int):
    row = []
    n = len(s)
    while i < n:
        c = s[i]
        if c == "'":
            buf = []
            i += 1
            while True:
                c = s[i]
                if c == "\\":
                    nxt = s[i + 1]
                    buf.append(_ESC.get(nxt, nxt))
                    i += 2
                elif c == "'":
                    if i + 1 < n and s[i + 1] == "'":
                        buf.append("'")
                        i += 2
                    else:
                        i += 1
                        break
                else:
                    buf.append(c)
                    i += 1
            row.append("".join(buf))
        elif c in ",\n ":
            i += 1
        elif c == ")":
            return tuple(row), i + 1
        else:
            j = i
            while s[j] not in ",)":
                j += 1
            tok = s[i:j].strip()
            if tok == "NULL":
                row.append(None)
            else:
                try:
                    row.append(int(tok))
                except ValueError:
                    try:
                        row.append(float(tok))
                    except ValueError:
                        row.append(tok)
            i = j
    raise ValueError("unterminated row")


def read_tables(path: Path, tables: set[str] | None = None) -> dict[str, list[tuple]]:
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    out: dict[str, list[tuple]] = {}
    for m in re.finditer(r"INSERT INTO `([^`]+)` (?:\([^)]*\) )?VALUES ", text):
        t = m.group(1)
        if tables is not None and t not in tables:
            continue
        out.setdefault(t, []).extend(_parse_values(text, m.end()))
    return out


def as_dicts(path: Path, table: str) -> list[dict]:
    cols = columns(path)[table]
    return [dict(zip(cols, r)) for r in read_tables(path, {table}).get(table, [])]
