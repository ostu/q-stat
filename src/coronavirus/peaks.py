"""Transparent, reproducible peak detection for weekly series (CORONAVIRUS_METRIC_SPEC §6).

Algorithm (all parameters are constants below and documented in the methodology page):
1. Input: weekly deaths per 1 million (or any weekly rate). None → 0 for detection only.
2. Negative weeks (net corrections) are set to 0 for detection only — displayed data keep them.
3. Smoothing: centred 5-week moving average (window shrinks at the edges). This absorbs lumping
   caused by weekly / bi-weekly reporting. Parameter choice (3/5/7 weeks, prominence 0.2/0.3) was
   tested on all units with population >= 1 million: see CORONAVIRUS_VALIDATION_REPORT.md.
4. Candidates: local maxima of the smoothed series (plateaus → first week of the plateau).
5. Prominence (topographic, as in scipy.signal.find_peaks): height above the higher of the two
   minima separating the peak from a higher point (or the series end) on each side.
6. Keep candidates with smoothed value ≥ MIN_REL_HEIGHT × series max, prominence ≥
   MIN_REL_PROMINENCE × series max and value ≥ MIN_ABS.
7. Enforce MIN_DISTANCE weeks between peaks, keeping the higher peak.
Peaks are hints ("automatic marking"), not a definition of epidemiological waves.
"""
from __future__ import annotations

SMOOTH = 5
MIN_REL_HEIGHT = 0.25
MIN_REL_PROMINENCE = 0.30
MIN_ABS = 0.5          # e.g. 0.5 deaths per million per week
MIN_DISTANCE = 8       # weeks


def smooth(xs, k=None):
    k = k or SMOOTH
    h = k // 2
    out = []
    for i in range(len(xs)):
        win = xs[max(0, i - h): i + h + 1]
        out.append(sum(win) / len(win))
    return out


def prominence(s, i):
    v = s[i]
    left_min = v
    j = i - 1
    while j >= 0 and s[j] <= v:
        left_min = min(left_min, s[j])
        j -= 1
    right_min = v
    j = i + 1
    while j < len(s) and s[j] <= v:
        right_min = min(right_min, s[j])
        j += 1
    return v - max(left_min, right_min)


def find_peaks(series, min_abs=None):
    min_abs = MIN_ABS if min_abs is None else min_abs
    xs = [max(0.0, x) if x is not None else 0.0 for x in series]
    if not xs:
        return []
    s = smooth(xs)
    top = max(s)
    if top <= 0:
        return []
    cands = []
    i = 1
    n = len(s)
    while i < n - 1:
        if s[i] > s[i - 1]:
            j = i
            while j + 1 < n and s[j + 1] == s[i]:
                j += 1
            if j + 1 >= n or s[j + 1] < s[i]:
                cands.append(i)
            i = j + 1
        else:
            i += 1
    if n >= 2 and s[-1] > s[-2]:
        cands.append(n - 1)
    keep = []
    for i in cands:
        p = prominence(s, i)
        if s[i] >= MIN_REL_HEIGHT * top and p >= MIN_REL_PROMINENCE * top and s[i] >= min_abs:
            keep.append((s[i], i, p))
    keep.sort(reverse=True)
    chosen = []
    for v, i, p in keep:
        if all(abs(i - j) >= MIN_DISTANCE for _, j, _ in chosen):
            chosen.append((v, i, p))
    return sorted(i for _, i, _ in chosen)
