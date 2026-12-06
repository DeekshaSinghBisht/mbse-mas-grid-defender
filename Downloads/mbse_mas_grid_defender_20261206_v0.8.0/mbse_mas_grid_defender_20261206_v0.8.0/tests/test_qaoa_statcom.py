"""Tests for QAOA STATCOM dispatch (I-026 quantum track).

Tool-validation tests on the IEEE 33-bus case. No quantum advantage claimed;
CPU-simulated QAOA on 3 qubits. Verifies the QAOA pipeline runs and that
the QAOA-selected cost is no worse than the classical droop baseline.
"""

import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from control.qaoa_statcom import run_qaoa_statcom  # noqa: E402


def test_qaoa_runs_and_matches_droop():
    res = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=20, seed=0)
    # Structure checks.
    assert res.n_qubits == 3
    assert res.p_layers == 1
    assert len(res.v_ref_levels) == 8
    assert len(res.costs) == 8
    assert all(math.isfinite(c) for c in res.costs)
    assert res.v_ref_levels[0] == 1.00
    assert res.v_ref_levels[-1] == 1.05
    # QAOA cost should be <= droop cost (both sweep same levels;
    # QAOA samples from the distribution, may not always hit the min).
    assert res.best_cost_qaoa <= res.best_cost_droop + 1e-6
    assert res.best_v_ref_droop in res.v_ref_levels
    assert res.qaoa_counts
    assert sum(res.qaoa_counts.values()) > 0


def test_qaoa_costs_monotone_in_vref():
    """Higher v_ref injects more Q (droop), raising voltage, lowering
    deviation below baseline — so costs should be non-increasing."""
    res = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=1)
    for i in range(len(res.costs) - 1):
        assert res.costs[i] >= res.costs[i + 1] - 1e-9, (
            f"costs not monotone: {res.costs}"
        )


def test_qaoa_deterministic_given_seed():
    r1 = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=42)
    r2 = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=42)
    assert r1.best_v_ref_qaoa == r2.best_v_ref_qaoa
    assert r1.best_cost_qaoa == r2.best_cost_qaoa
    assert r1.qaoa_counts == r2.qaoa_counts


def test_qaoa_different_seeds_can_differ():
    r1 = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=1)
    r2 = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=2)
    # Seeds may or may not differ (small problem), just check they run.
    assert r1.best_cost_qaoa <= r1.best_cost_droop + 1e-6
    assert r2.best_cost_qaoa <= r2.best_cost_droop + 1e-6


def test_qaoa_increases_qubits():
    res2 = run_qaoa_statcom(n_qubits=2, p_layers=1, steps=10, seed=0)
    res3 = run_qaoa_statcom(n_qubits=3, p_layers=1, steps=10, seed=0)
    assert len(res2.v_ref_levels) == 4
    assert len(res3.v_ref_levels) == 8
    # More qubits -> finer resolution -> cost <= coarser (coarser levels
    # are a subset of finer levels when 2^2 divides 2^3).
    assert res3.best_cost_qaoa <= res2.best_cost_qaoa + 1e-6
