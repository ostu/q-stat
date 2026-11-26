"""Compact JSON export for browser datasets (Q-Stat common)."""
from __future__ import annotations

import json
import math
from pathlib import Path


def _clean(o, nd):
    if isinstance(o, float):
        if math.isnan(o) or math.isinf(o):
            return None
        r = round(o, nd)
        return int(r) if r == int(r) and abs(r) < 1e15 else r
    if isinstance(o, dict):
        return {k: _clean(v, nd) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v, nd) for v in o]
    return o


def write_json(path: Path, obj, decimals: int = 4) -> int:
    """Write compact UTF-8 JSON; NaN/inf become null; floats rounded. Returns size in bytes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(_clean(obj, decimals), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    path.write_text(data, encoding="utf-8")
    return path.stat().st_size
