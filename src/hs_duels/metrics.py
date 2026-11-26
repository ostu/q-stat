"""Statistics for the hs-duels report: Wilson intervals, seeded bootstrap, and the theoretical run model.

Run model (historical Duels rules, confirmed by the data: no run exceeds 12 wins or 3 losses): a run ends at
12 wins or 3 losses; every fight is won with the same probability p, independently of the others. Under these
assumptions the distribution of final wins is a truncated negative binomial; it is computed here by dynamic
programming over (wins, losses) states and cross-checked against the closed form in the tests.
The same DP is implemented in web/reports/hs-duels/sections/model.js (tested for equality in the UI tests).
"""
from __future__ import annotations

import math
import random
from statistics import mean

MAX_WINS, MAX_LOSSES = 12, 3
Z = 1.959963984540054


def wilson(k: int, n: int, z: float = Z) -> list | None:
    """[k, n, p, lo, hi] or None for n == 0."""
    if n <= 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [k, n, round(p, 4), round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def bootstrap_mean(values: list[float], reps: int = 2000, seed: int = 20211, alpha: float = 0.05) -> list | None:
    """[n, mean, lo, hi] with a percentile bootstrap (fixed seed: reproducible build)."""
    n = len(values)
    if n == 0:
        return None
    rng = random.Random(seed)
    ms = sorted(mean(rng.choices(values, k=n)) for _ in range(reps))
    lo, hi = ms[int(alpha / 2 * reps)], ms[int((1 - alpha / 2) * reps) - 1]
    return [n, round(mean(values), 3), round(lo, 3), round(hi, 3)]


def cluster_bootstrap_rate(clusters: list[tuple[int, int]], reps: int = 2000, seed: int = 20212,
                           alpha: float = 0.05) -> list | None:
    """Win rate with a bootstrap over runs (clusters = [(wins, fights)] per run): [lo, hi]."""
    if not clusters:
        return None
    rng = random.Random(seed)
    rates = []
    for _ in range(reps):
        s = rng.choices(clusters, k=len(clusters))
        n = sum(c[1] for c in s)
        rates.append(sum(c[0] for c in s) / n if n else 0.0)
    rates.sort()
    return [round(rates[int(alpha / 2 * reps)], 4), round(rates[int((1 - alpha / 2) * reps) - 1], 4)]


def quartiles(values: list[float]) -> list | None:
    """[n, q1, median, q3] with linear interpolation; None if empty."""
    v = sorted(values)
    n = len(v)
    if n == 0:
        return None

    def q(p):
        x = (n - 1) * p
        lo = math.floor(x)
        hi = min(lo + 1, n - 1)
        return v[lo] + (v[hi] - v[lo]) * (x - lo)
    return [n, round(q(.25), 2), round(q(.5), 2), round(q(.75), 2)]


def run_model(p: float) -> dict:
    """Theoretical run under constant win probability p.

    Returns dist[k] = P(final wins = k), k = 0..12; expected wins / losses / fights; p12;
    reach_wins[k] = P(final wins >= k); reach_fight[n] = P(run has at least n fights), n = 1..14.
    """
    q = 1 - p
    state = {(0, 0): 1.0}
    dist = [0.0] * (MAX_WINS + 1)
    reach_fight = []
    e_losses = 0.0
    for _ in range(MAX_WINS + MAX_LOSSES - 1):
        reach_fight.append(sum(state.values()))
        nxt: dict[tuple[int, int], float] = {}
        for (w, l), pr in state.items():
            for (w2, l2), pp in (((w + 1, l), pr * p), ((w, l + 1), pr * q)):
                if w2 == MAX_WINS or l2 == MAX_LOSSES:
                    dist[w2] += pp
                    e_losses += l2 * pp
                else:
                    nxt[(w2, l2)] = nxt.get((w2, l2), 0.0) + pp
        state = nxt
        if not state:
            break
    e_wins = sum(k * v for k, v in enumerate(dist))
    reach_wins = [sum(dist[k:]) for k in range(MAX_WINS + 1)]
    return {"p": p, "dist": dist, "expected_wins": e_wins, "expected_losses": e_losses,
            "expected_fights": e_wins + e_losses, "p12": dist[MAX_WINS], "reach_wins": reach_wins,
            "reach_fight": reach_fight}


def closed_form_dist(p: float) -> list[float]:
    q = 1 - p
    d = [math.comb(k + 2, 2) * p ** k * q ** 3 for k in range(MAX_WINS)]
    d.append(sum(math.comb(11 + l, l) * p ** 12 * q ** l for l in range(MAX_LOSSES)))
    return d
