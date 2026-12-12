"""Tests for the CI helpers in experiments/common.py."""

import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))
from common import bootstrap_ci_mean, wilson_ci  # noqa: E402


def test_wilson_hand_value():
    # Wilson 7/10, z=1.96: centre=(0.7+0.19208)/1.38416=0.64452,
    # half=1.96*sqrt(0.021+0.0096037)/1.38415=0.24773 -> [0.3968, 0.8922]
    lo, hi = wilson_ci(7, 10)
    assert lo == pytest.approx(0.3968, abs=5e-4)
    assert hi == pytest.approx(0.8922, abs=5e-4)


def test_wilson_edges_and_bounds():
    lo, hi = wilson_ci(0, 10)
    assert lo == pytest.approx(0.0, abs=1e-12) and 0 < hi < 1
    lo, hi = wilson_ci(10, 10)
    assert hi == pytest.approx(1.0, abs=1e-12) and 0 < lo < 1
    lo, hi = wilson_ci(5, 10)
    assert lo == pytest.approx(1 - hi)  # symmetric around 0.5
    lo, hi = wilson_ci(0, 0)
    assert math.isnan(lo) and math.isnan(hi)


def test_bootstrap_constant_input():
    lo, hi = bootstrap_ci_mean([5.0] * 20)
    assert lo == hi == 5.0


def test_bootstrap_arange_hand_range():
    lo, hi = bootstrap_ci_mean(np.arange(100))
    # mean 49.5 +- 1.96 * 2.89
    assert 43 < lo < 45 and 54 < hi < 56.5


def test_bootstrap_reproducible_and_seed_dependent():
    a = bootstrap_ci_mean(np.arange(100))
    assert bootstrap_ci_mean(np.arange(100)) == a
    assert bootstrap_ci_mean(np.arange(100), seed=12345) != a
