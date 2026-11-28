"""Minimal deterministic TOML writer for generated metadata (stdlib has tomllib for reading only).

Supports str, int, float, bool, list of scalars, dict (tables) and list of dicts (arrays of tables).
"""
from __future__ import annotations


def _s(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        e = v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
        return f'"{e}"'
    if isinstance(v, list):
        return "[" + ", ".join(_s(x) for x in v) + "]"
    raise TypeError(type(v))


def _key(k: str) -> str:
    return k if k.replace("_", "").replace("-", "").isalnum() and k.isascii() else _s(k)


def dumps(data: dict, _prefix: str = "") -> str:
    lines, tables, arrays = [], [], []
    for k, v in data.items():
        if v is None:
            continue
        if isinstance(v, dict):
            tables.append((k, v))
        elif isinstance(v, list) and v and all(isinstance(x, dict) for x in v):
            arrays.append((k, v))
        else:
            lines.append(f"{_key(k)} = {_s(v)}")
    out = "\n".join(lines)
    for k, v in tables:
        name = f"{_prefix}{_key(k)}"
        out += f"\n\n[{name}]\n" + dumps(v, name + ".")
    for k, items in arrays:
        name = f"{_prefix}{_key(k)}"
        for it in items:
            out += f"\n\n[[{name}]]\n" + dumps(it, name + ".")
    return out.strip("\n") + ("\n" if not _prefix else "")
