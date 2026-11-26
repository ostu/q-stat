"""Disclosure control for published DTP aggregates (owner rule T7: minimum 10 accidents per published cell).

Two mechanisms:
1. `protect_matrix` — tables whose row and column totals are published (or derivable): primary suppression of
   cells with 0 < n < K, then iterative secondary suppression so that in every row and column the suppressed
   positive cells are either absent or number ≥ 2 and sum to ≥ K (a single hidden cell could otherwise be
   recovered as «total − visible cells», and a hidden group summing to < K would disclose a small group);
   a line whose whole total is < K is hidden completely, zeros included.
2. `protect_grid` — spatial grid cells:
   * period layer: cell shown only if n ≥ K; within every region the hidden positive cells must be absent or
     number ≥ 2 and sum to ≥ K (else the smallest visible cell of that region is hidden too), so «region total −
     visible cells» never isolates a single cell or a small group;
   * yearly layer — all-or-nothing: a cell gets yearly values only if every year has n ≥ K; per region and per
     year the hidden positive cells must satisfy the same rule;
   * the same rules apply to the «crashes with killed» layer (period only).
Zero cells are published as 0 (an absence of accidents does not disclose an individual accident).
Suppressed values are not written to browser files at all (they are absent / null), so they cannot be read from JSON.
This is a heuristic statistical-disclosure-control scheme, not a formal privacy guarantee (see methodology).
"""
from __future__ import annotations

K = 10


def protect_matrix(m: dict, k: int = K):
    """m: {row: {col: count}} → (protected {row: {col: count|None}}, n_primary, n_secondary)."""
    rows = list(m)
    cols = sorted({c for r in m.values() for c in r}, key=str)
    val = {(r, c): int(m[r].get(c, 0)) for r in rows for c in cols}
    sup = {key for key, v in val.items() if 0 < v < k}
    primary = len(sup)

    def fix(lines):
        changed = False
        for line in lines:
            hidden = [x for x in line if x in sup and val[x] > 0]
            if hidden and (len(hidden) == 1 or sum(val[x] for x in hidden) < k):
                cand = sorted((val[x], str(x)) for x in line if x not in sup and val[x] > 0)
                if cand:
                    pick = next(x for x in line if str(x) == cand[0][1])
                    sup.add(pick)
                    changed = True
                else:
                    # the whole line holds fewer than K accidents: hide it completely (zeros too), so neither the
                    # cell nor the distribution inside the line can be read; its column constraints still apply
                    rest = [x for x in line if x not in sup]
                    if rest:
                        sup.update(rest)
                        changed = True
        return changed

    row_lines = [[(r, c) for c in cols] for r in rows]
    col_lines = [[(r, c) for r in rows] for c in cols]
    while fix(row_lines) | fix(col_lines):
        pass
    out = {r: {c: (None if (r, c) in sup else val[(r, c)]) for c in cols} for r in rows}
    return out, primary, sum(1 for x in sup if val[x] > 0) - primary


def check_matrix(m: dict, out: dict, k: int = K) -> list[str]:
    """Independent verifier (used by tests and by the build): violations of the published-table rules."""
    bad = []
    rows = list(out)
    cols = sorted({c for r in out.values() for c in r}, key=str)
    raw = lambda r, c: int(m.get(r, {}).get(c, 0) or 0)
    for r in rows:
        for c in cols:
            v = out[r].get(c)
            if v is not None and 0 < v < k:
                bad.append(f"visible small cell {r}/{c}={v}")
    lines = [[(r, c) for c in cols] for r in rows] + [[(r, c) for r in rows] for c in cols]
    for line in lines:
        if all(out[r].get(c) is None for r, c in line):
            continue                     # a fully hidden line (total < K) discloses nothing inside it
        hid = [raw(r, c) for r, c in line if out[r].get(c) is None and raw(r, c) > 0]
        if hid and (len(hid) == 1 or sum(hid) < k):
            bad.append(f"line at {line[0]}: hidden {hid}")
    return bad


def protect_vector(v: dict, k: int = K):
    out, p, s = protect_matrix({"_": v}, k)
    return out["_"], p, s


def protect_grid(cells: dict, years: list[int], k: int = K):
    """cells: {cell_id: {"n": int, "fatal": int, "years": [int...], "region": str}}.
    Returns {cell_id: {"n": int|None, "fatal": int|None, "years": list|None}} and statistics."""
    by_region = {}
    for cid, c in cells.items():
        by_region.setdefault(c["region"], []).append(cid)

    def layer(get):
        shown = {cid for cid, c in cells.items() if get(c) >= k}
        changed = True
        while changed:
            changed = False
            for reg, ids in by_region.items():
                hidden = [i for i in ids if i not in shown and get(cells[i]) > 0]
                if hidden and (len(hidden) == 1 or sum(get(cells[i]) for i in hidden) < k):
                    vis = sorted((get(cells[i]), i) for i in ids if i in shown)
                    if vis:
                        shown.discard(vis[0][1])
                        changed = True
        return shown

    shown_n = layer(lambda c: c["n"])
    shown_f = layer(lambda c: c["fatal"])
    eligible = {cid for cid in shown_n if all(y >= k for y in cells[cid]["years"])}
    changed = True
    while changed:
        changed = False
        for reg, ids in by_region.items():
            for yi in range(len(years)):
                hidden = [i for i in ids if i not in eligible and cells[i]["years"][yi] > 0]
                if hidden and (len(hidden) == 1 or sum(cells[i]["years"][yi] for i in hidden) < k):
                    vis = sorted((sum(cells[i]["years"]), i) for i in ids if i in eligible)
                    if vis:
                        eligible.discard(vis[0][1])
                        changed = True
    out = {cid: {"n": cells[cid]["n"] if cid in shown_n else None,
                 "fatal": cells[cid]["fatal"] if cid in shown_f else None,
                 "years": cells[cid]["years"] if cid in eligible else None} for cid in cells}
    stats = {"cells_total": len(cells), "cells_shown_period": len(shown_n), "cells_shown_fatal": len(shown_f),
             "cells_with_yearly_values": len(eligible),
             "crashes_in_shown_cells_share": sum(cells[c]["n"] for c in shown_n) / max(1, sum(c["n"] for c in cells.values()))}
    return out, stats
