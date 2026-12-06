"""Statistics helpers used by scripts/statistical_analysis.py."""

import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.statistical_analysis import (
    holm_correction,
    paired_stats,
    summarize,
)


def test_summarize_basic():
    s = summarize([1.0, 2.0, 3.0, 4.0])
    assert s["n"] == 4
    assert s["mean"] == pytest.approx(2.5)
    assert s["sd"] == pytest.approx(math.sqrt(5 / 3), rel=1e-5)
    lo, hi = s["ci95"]
    assert lo < 2.5 < hi


def test_summarize_degenerate():
    assert summarize([])["mean"] is None
    s = summarize([2.0, 2.0, 2.0])
    assert s["sd"] == 0.0
    assert s["ci95"] == [2.0, 2.0]


def test_paired_stats_constant_diff():
    diff = [-0.05] * 20
    p = paired_stats(diff)
    assert p["mean"] == pytest.approx(-0.05)
    assert p["cohens_dz"] is None          # zero sd -> undefined
    assert p["wilcoxon_p"] is not None and p["wilcoxon_p"] < 0.001
    lo, hi = p["ci95"]
    assert lo == pytest.approx(-0.05) and hi == pytest.approx(-0.05)


def test_paired_stats_all_zero():
    p = paired_stats([0.0] * 15)
    assert p["wilcoxon_p"] is None
    assert "zero" in p["wilcoxon_note"]


def test_holm_monotone_and_bounded():
    adj = holm_correction({"a": 0.01, "b": 0.04, "c": 0.03, "d": None})
    assert adj["d"] is None
    assert 0.0 <= adj["a"] <= adj["c"] <= adj["b"] <= 1.0
    # smallest raw p gets multiplied by the number of non-null tests (3)
    assert adj["a"] == pytest.approx(0.03)
