"""Peak detection: synthetic behaviour and robustness (CORONAVIRUS_METRIC_SPEC §6)."""
import math

from src.coronavirus.peaks import find_peaks


def bumps(centres, n=120, width=4.0, heights=None):
    heights = heights or [10.0] * len(centres)
    return [sum(h * math.exp(-((i - c) / width) ** 2) for c, h in zip(centres, heights)) for i in range(n)]


def test_two_clear_peaks():
    assert find_peaks(bumps([30, 80])) == [30, 80]


def test_small_bump_ignored():
    s = bumps([30, 80], heights=[10.0, 1.0])
    assert find_peaks(s) == [30]


def test_min_distance_keeps_higher():
    s = bumps([40, 45], heights=[10.0, 8.0], width=1.5)
    assert find_peaks(s) == [40]


def test_negative_correction_does_not_create_peaks():
    s = bumps([30, 80])
    s[55] = -25.0
    s[56] = s[56] + 0.5
    assert find_peaks(s) == [30, 80]


def test_biweekly_reporting_is_tolerated():
    s = bumps([30, 80], width=6.0)
    b = [0.0 if i % 2 == 0 else s[i] + s[i - 1] for i in range(len(s))]
    p = find_peaks(b)
    assert len(p) == 2 and abs(p[0] - 30) <= 3 and abs(p[1] - 80) <= 3


def test_none_and_empty():
    assert find_peaks([]) == []
    assert find_peaks([None, None, 0, 0]) == []
    assert find_peaks([0.1, 0.2, 0.1]) == []        # below absolute threshold


def test_robustness_on_real_data(built):
    r = built["robust"]
    assert r["units_tested"] >= 150
    assert r["share_stable_negative_correction"] >= 0.95
    assert r["share_stable_biweekly"] >= 0.75
