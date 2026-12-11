"""Tests for the Phase 6 statistics helpers in experiments/phase6_stats.py."""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))
from phase6_stats import holm, mcnemar_exact, paired_bootstrap_ci  # noqa: E402


def test_mcnemar_hand_values():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(0, 5) == pytest.approx(0.0625)
    assert mcnemar_exact(5, 0) == pytest.approx(0.0625)
    assert mcnemar_exact(2, 8) == pytest.approx(0.109375)
    assert mcnemar_exact(8, 2) == pytest.approx(0.109375)
    assert mcnemar_exact(10, 10) == 1.0
    assert mcnemar_exact(0, 1) == 1.0


def test_mcnemar_large_matches_direct_sum():
    b, c = 3, 40
    n = b + c
    expected = 2 * sum(math.comb(n, i) for i in range(b + 1)) / 2**n
    assert mcnemar_exact(b, c) == pytest.approx(expected)
    assert 0 <= mcnemar_exact(b, c) <= 1


def test_holm_hand_values():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([]) == []
    assert holm([0.2]) == pytest.approx([0.2])


def test_holm_monotone_capped_and_order():
    p = [0.5, 0.001, 0.2, 0.04, 0.9]
    adj = holm(p)
    assert all(a >= x for a, x in zip(adj, p))
    assert all(a <= 1.0 for a in adj)
    order = sorted(range(len(p)), key=lambda i: p[i])
    sorted_adj = [adj[i] for i in order]
    assert sorted_adj == sorted(sorted_adj)
    assert adj[1] == pytest.approx(0.005)
    assert adj[4] == 1.0


def test_bootstrap_deterministic_and_seed_dependent():
    diffs = [1.0, -2.0, 3.5, 0.0, 4.0, -1.0, 2.0, 7.0]
    a = paired_bootstrap_ci(diffs, n_boot=2000)
    assert a == paired_bootstrap_ci(diffs, n_boot=2000)
    assert a != paired_bootstrap_ci(diffs, n_boot=2000, seed=1)


def test_bootstrap_constant_diffs():
    mean, low, high = paired_bootstrap_ci([3.0] * 20, n_boot=500)
    assert mean == pytest.approx(3.0)
    assert low == pytest.approx(3.0)
    assert high == pytest.approx(3.0)


def test_bootstrap_ci_contains_mean_and_width():
    diffs = [float(x) for x in range(-10, 30)]
    mean, low, high = paired_bootstrap_ci(diffs)
    assert mean == pytest.approx(sum(diffs) / len(diffs))
    assert low <= mean <= high
    assert low < high
    # Wider alpha gives a narrower interval.
    _, l2, h2 = paired_bootstrap_ci(diffs, alpha=0.5)
    assert (h2 - l2) < (high - low)
