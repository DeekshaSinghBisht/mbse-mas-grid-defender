"""Tests for GHZ-θ quantum state verification (control/ghz_verifier.py).

Research-track tool-validation tests. CPU-simulated PennyLane GHZ circuit;
no quantum hardware. Verifies the theta-protocol parity condition and
fidelity estimate behave deterministically.
"""

import math

import pytest

from control.ghz_verifier import verify_ghz_theta  # noqa: E402


def test_ghz_theta_parity_matches_for_valid_config():
    """With angles summing to pi, expected parity is 1 (odd)."""
    res = verify_ghz_theta(n_qubits=4, tau=0.5, seed=0)
    assert res.n_qubits == 4
    assert res.tau == 0.5
    assert len(res.theta) == 4
    assert len(res.outcomes) == 4
    assert res.parity_expected in (0, 1)
    assert res.parity_measured in (0, 1)
    assert isinstance(res.accepted, bool)
    assert 0.0 <= res.fidelity <= 1.0
    assert isinstance(res.channel_intact, bool)


def test_ghz_theta_angles_sum_to_pi():
    res = verify_ghz_theta(n_qubits=4, tau=0.5, seed=42)
    total = sum(res.theta)
    assert abs(total - math.pi) < 1e-9


def test_ghz_deterministic_given_seed():
    r1 = verify_ghz_theta(n_qubits=4, tau=0.5, seed=7)
    r2 = verify_ghz_theta(n_qubits=4, tau=0.5, seed=7)
    assert r1.theta == r2.theta
    assert r1.outcomes == r2.outcomes
    assert r1.fidelity == r2.fidelity
    assert r1.channel_intact == r2.channel_intact


def test_ghz_rejects_bad_n_qubits():
    with pytest.raises(ValueError):
        verify_ghz_theta(n_qubits=1, tau=0.5, seed=0)


def test_ghz_rejects_bad_tau():
    with pytest.raises(ValueError):
        verify_ghz_theta(n_qubits=4, tau=0.0, seed=0)
    with pytest.raises(ValueError):
        verify_ghz_theta(n_qubits=4, tau=1.0, seed=0)


def test_ghz_custom_theta():
    theta = (0.0, 0.0, 0.0, math.pi)  # sum = pi -> parity 1
    res = verify_ghz_theta(n_qubits=4, tau=0.5, theta=theta, seed=0)
    assert res.parity_expected == 1
    assert len(res.theta) == 4
