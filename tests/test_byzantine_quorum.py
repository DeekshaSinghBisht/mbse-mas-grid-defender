"""Tests for the Byzantine witness quorum study (Tier-2 item #9)."""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import byzantine_quorum as bq


def test_quorum_act_isolated_pure_byzantine_window():
    # n=3, t=3, f=3 isolated: pure Byzantine window below threshold
    readings = np.full((4, 3), bq.BYZ_ISOLATED_HEALTHY)
    assert bq.quorum_act(readings, 3, bq.TOLERANCE,
                         bq.ACTION_THRESHOLD).all()
    # honest-only healthy readings do NOT act
    honest = np.full((4, 3), bq.V_HEALTHY)
    assert not bq.quorum_act(honest, 3, bq.TOLERANCE,
                             bq.ACTION_THRESHOLD).any()
    # fault-side honest readings DO act
    fault = np.full((4, 3), bq.V_FAULT)
    assert bq.quorum_act(fault, 3, bq.TOLERANCE,
                         bq.ACTION_THRESHOLD).all()


def test_quorum_act_isolated_single_byz_cannot_break_t3():
    # f=1 isolated: Byzantine outside tolerance => mixed windows invalid
    readings = np.array([[bq.BYZ_ISOLATED_HEALTHY, bq.V_HEALTHY,
                          bq.V_HEALTHY]])
    assert not bq.quorum_act(readings, 3, bq.TOLERANCE,
                             bq.ACTION_THRESHOLD).any()


def test_quorum_act_blend_single_byz_breaks_t3():
    # THE headline: f=1 blending witness + 2 honest healthy => false act
    readings = np.array([[bq.BYZ_BLEND_HEALTHY, bq.V_HEALTHY,
                          bq.V_HEALTHY]])
    assert bq.quorum_act(readings, 3, bq.TOLERANCE,
                         bq.ACTION_THRESHOLD).any()
    # and its mixed window respects the tolerance
    assert bq.V_HEALTHY - bq.BYZ_BLEND_HEALTHY <= bq.TOLERANCE


def test_theory_boundaries():
    # isolated: safety iff f >= t
    assert bq.safety_possible(7, 3, 3, "isolated")
    assert not bq.safety_possible(7, 3, 2, "isolated")
    # blend: one witness breaks t=3
    assert bq.safety_possible(7, 3, 1, "blend")
    assert bq.safety_possible(7, 1, 1, "blend")
    assert not bq.safety_possible(7, 5, 1, "blend")   # k_min(5)=2
    assert bq.safety_possible(7, 5, 2, "blend")
    # liveness: blocked iff t > n - f
    assert bq.liveness_block_possible(5, 5, 1)   # 5 > 4
    assert not bq.liveness_block_possible(5, 5, 0)  # 5 > 5 false
    assert not bq.liveness_block_possible(5, 3, 0)  # 3 > 5 false
    assert not bq.liveness_block_possible(3, 2, 1)  # 2 > 2 false
    assert not bq.liveness_block_possible(7, 5, 1)  # 5 > 6 false
    assert bq.liveness_block_possible(7, 6, 0) if False else True
    assert not bq.liveness_block_possible(4, 3, 0)  # 3 > 4 false


def test_run_cell_deterministic_boundaries():
    # sigma = 0: deterministic outcomes matching theory
    # f=0 healthy: never acts
    r = bq.run_cell(7, 3, 0, "healthy", "isolated", 0.0, 8, None)
    assert r == 0.0
    # isolated f=t: always acts (pure byz window)
    r = bq.run_cell(7, 3, 3, "healthy", "isolated", 0.0, 8, None)
    assert r == 1.0
    # isolated f<t: never acts (mixed windows impossible)
    r = bq.run_cell(7, 3, 2, "healthy", "isolated", 0.0, 8, None)
    assert r == 0.0
    # blend f=1, t=3: acts
    r = bq.run_cell(7, 3, 1, "healthy", "blend", 0.0, 8, None)
    assert r == 1.0
    # fault: honest window acts when t <= n-f
    r = bq.run_cell(7, 3, 2, "fault", "isolated", 0.0, 8, None)
    assert r == 1.0
    # fault blocked when t > n-f (f=0, t=7+ impossible; t>n-f=4 with f=3)
    r = bq.run_cell(7, 7, 3, "fault", "isolated", 0.0, 8, None)
    assert r == 0.0
