"""Arithmetic and coverage checks of the parsed 2-ТП tables. Every check returns plain data (no exceptions), so the
build can record results and tests can assert them.
"""
from __future__ import annotations

from src.common.rpn import forms as F, parse as P, subjects as S

TOL = 1e-6           # relative tolerance for «total = sum of rows»


def rel(a, b):
    if a is None or b is None:
        return None
    return 0.0 if a == b else (a - b) / b if b else None


def section1_total_vs_sum(y):
    d = P.section1(y)
    out = {}
    for k in F.LAYOUTS[d["layout"]].values():
        vals = [s[k] for s in d["subjects"].values() if s.get(k) is not None]
        out[k] = rel(sum(vals) if vals else None, (d["total"] or {}).get(k))
    return out


def section1_identity(y):
    """per subject: residual of the section I balance identity, tonnes"""
    d = P.section1(y)
    return {u: F.balance_residual(s) for u, s in d["subjects"].items()}


def section1_continuity(y):
    """stock_end(y) vs stock_start(y+1) by subject (gaps are a feature of the reporting; never smoothed)"""
    a, b = P.section1(y)["subjects"], P.section1(y + 1)["subjects"]
    return {u: (b[u]["stock_start"] or 0) - (a[u]["stock_end"] or 0) for u in a if u in b}


def section2_total_vs_sum(y):
    d = P.section2(y)
    out = {}
    for k in d["columns"]:
        vals = [s[k] for s in d["subjects"].values() if s.get(k) is not None]
        out[k] = rel(sum(vals) if vals else None, (d["total_source"] or {}).get(k))
    return out


def section2_identity(y):
    """stock_end − (stock_start + generated − burial − utilisation − neutralisation); section II is not a closed balance
    (inter-regional movement, waste after processing), so the residual is descriptive only"""
    out = {}
    for u, s in P.section2(y)["subjects"].items():
        if all(s.get(k) is not None for k in ("stock_start", "generated", "burial", "utilisation", "neutralisation", "stock_end")):
            out[u] = s["stock_end"] - (s["stock_start"] + s["generated"] - s["burial"] - s["utilisation"] - s["neutralisation"])
    return out


def fkko_total_vs_sum(y):
    d = P.fkko(y)
    return {k: rel(sum(r[k] or 0 for r in d["rows"]), (d["total"] or {}).get(k)) for k in ("stock_start", "generated", "utilised", "stock_end")}


def coverage(y):
    s1, s2 = set(P.section1(y)["subjects"]), set(P.section2(y)["subjects"])
    ref = set(S.comparable_ids())
    return {"section1": len(s1), "section2": len(s2), "same_set": s1 == s2, "equals_reference_85": s1 == ref,
            "not_in_reference": sorted(s1 - ref), "reference_not_in_source": sorted(ref - s1)}
