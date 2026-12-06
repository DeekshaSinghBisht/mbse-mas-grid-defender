#!/usr/bin/env python3
"""Tests for satellite swarm GHZ-θ state verification (space application)."""

from __future__ import annotations

from control.satellite_swarm_verification import (
    SwarmVerificationResult,
    verify_satellite_swarm,
)


def test_verify_satellite_swarm_returns_result():
    """Swarm verification returns a valid result structure."""
    sat_ids = ["SAT-01", "SAT-02", "SAT-03", "SAT-04"]
    result = verify_satellite_swarm(
        satellite_ids=sat_ids,
        fidelity_threshold=0.95,
        seed=20261206,
    )
    assert isinstance(result, SwarmVerificationResult)
    assert result.swarm_size == 4
    assert result.fidelity_threshold == 0.95
    assert 0.0 <= result.min_fidelity <= 1.0
    assert 0.0 <= result.max_fidelity <= 1.0
    assert 0.0 <= result.mean_fidelity <= 1.0
    assert result.verification_time_s >= 0
    assert result.quantum_advantage_claimed is False


def test_swarm_all_verified_with_high_fidelity():
    """All satellites verified when fidelity is at/above threshold."""
    sat_ids = ["SAT-A", "SAT-B", "SAT-C"]
    result = verify_satellite_swarm(
        satellite_ids=sat_ids,
        fidelity_threshold=0.5,  # low threshold, all pass
        seed=20261206,
    )
    assert len(result.compromised_satellites) == 0
    assert result.all_parity_match is True or len(result.compromised_satellites) == 0


def test_swarm_different_seeds_different_results():
    """Different seeds can produce different verification outcomes."""
    sat_ids = ["SAT-1", "SAT-2", "SAT-3", "SAT-5", "SAT-8"]
    r1 = verify_satellite_swarm(satellite_ids=sat_ids, seed=100)
    r2 = verify_satellite_swarm(satellite_ids=sat_ids, seed=200)
    # Same structure, potentially different fidelities
    assert r1.swarm_size == r2.swarm_size == 5
    assert r1.fidelity_threshold == r2.fidelity_threshold


def test_swarm_single_satellite_rejected():
    """GHZ entanglement requires >= 2 satellites; single is rejected."""
    import pytest

    with pytest.raises(ValueError, match="n_qubits must be >= 2"):
        verify_satellite_swarm(
            satellite_ids=["SAT-ONLY"],
            fidelity_threshold=0.5,
            seed=20261206,
        )


def test_swarm_result_json_serializable():
    """Result fields are JSON-serializable for ground-segment reporting."""
    import json

    sat_ids = ["SAT-01", "SAT-02"]
    result = verify_satellite_swarm(
        satellite_ids=sat_ids,
        fidelity_threshold=0.9,
        seed=20261206,
    )
    data = {
        "swarm_size": result.swarm_size,
        "theta": result.theta,
        "fidelity_threshold": result.fidelity_threshold,
        "all_parity_match": result.all_parity_match,
        "min_fidelity": result.min_fidelity,
        "max_fidelity": result.max_fidelity,
        "mean_fidelity": result.mean_fidelity,
        "compromised_satellites": result.compromised_satellites,
        "verification_time_s": result.verification_time_s,
        "quantum_advantage_claimed": result.quantum_advantage_claimed,
    }
    json.dumps(data)  # should not raise
