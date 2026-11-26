"""Weekly aggregation and indicators (CORONAVIRUS_METRIC_SPEC §3–§5, §8).

Conventions:
- new values are differences of cumulative totals and MAY be negative (corrections are kept);
- ISO weeks (Monday–Sunday) by JHU publication date; the first (2020-01-20) and last (2023-03-06)
  weeks are partial and flagged;
- weekly rates use the 1 July population of the calendar year that contains the week's Thursday;
  cumulative rates use the 1 July 2020 population;
- None means "no data", never 0.
"""
from __future__ import annotations

import datetime as dt

CFR_MIN_CUM_CASES = 1000
CFR_LAG_MIN_DENOM = 500
CFR_WINDOW_WEEKS = 4
CFR_LAG_WEEKS = 2            # 14 days; sensitivity: 0, 1, 2, 3 weeks
CUM_POP_YEAR = 2020


def week_start(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


def build_weeks(dates: list[dt.date]):
    """Return (week_starts, last_index_per_week, partial_flags)."""
    weeks, last_idx, partial = [], [], []
    for i, d in enumerate(dates):
        ws = week_start(d)
        if not weeks or weeks[-1] != ws:
            weeks.append(ws)
            last_idx.append(i)
        else:
            last_idx[-1] = i
    first = dates[0]
    for k, ws in enumerate(weeks):
        days = sum(1 for d in dates if week_start(d) == ws) if k in (0, len(weeks) - 1) else 7
        partial.append(days < 7)
    assert first >= weeks[0]
    return weeks, last_idx, partial


def daily_new(cum: list[int]) -> list[int]:
    return [cum[0]] + [cum[i] - cum[i - 1] for i in range(1, len(cum))]


def weekly_new(cum: list[int], last_idx: list[int]) -> list[int]:
    out, prev = [], 0
    for i in last_idx:
        out.append(cum[i] - prev)
        prev = cum[i]
    return out


def weekly_cum(cum: list[int], last_idx: list[int]) -> list[int]:
    return [cum[i] for i in last_idx]


def week_year(ws: dt.date) -> int:
    return (ws + dt.timedelta(days=3)).year


def per_capita(values, weeks, pop: dict[int, float], scale: float):
    if not pop:
        return [None] * len(values)
    out = []
    for v, ws in zip(values, weeks):
        p = pop.get(week_year(ws))
        out.append(None if not p or v is None else v / p * scale)
    return out


def cfr_naive(cum_d, cum_c):
    return [d / c if c >= CFR_MIN_CUM_CASES else None for d, c in zip(cum_d, cum_c)]


def cfr_lagged(new_d, new_c, lag=CFR_LAG_WEEKS, window=CFR_WINDOW_WEEKS):
    """Deaths in weeks [w-window+1 .. w] / cases in weeks [w-window+1-lag .. w-lag].
    None if the denominator is < CFR_LAG_MIN_DENOM or either sum is negative (net corrections)."""
    out = []
    for w in range(len(new_d)):
        a, b = w - window + 1, w - window + 1 - lag
        if b < 0:
            out.append(None)
            continue
        num = sum(new_d[a:w + 1])
        den = sum(new_c[b:w - lag + 1])
        out.append(num / den if den >= CFR_LAG_MIN_DENOM and num >= 0 else None)
    return out


def stale_since(cum: list[int], dates, min_gap_days=28):
    last = None
    for i in range(1, len(cum)):
        if cum[i] != cum[i - 1]:
            last = dates[i]
    if last is None:
        return dates[0].isoformat() if cum[-1] == 0 else None
    return last.isoformat() if (dates[-1] - last).days > min_gap_days else None


def negative_days(new: list[int], dates):
    neg = [(v, dates[i]) for i, v in enumerate(new) if v < 0]
    worst = min(neg) if neg else None
    return len(neg), ({"value": worst[0], "date": worst[1].isoformat()} if worst else None)


def irregular_share(cum: list[int], dates, year=2022):
    idx = [i for i in range(1, len(dates)) if dates[i].year == year]
    if not idx or cum[idx[0] - 1] == 0:
        return None
    return sum(1 for i in idx if cum[i] == cum[i - 1]) / len(idx)
