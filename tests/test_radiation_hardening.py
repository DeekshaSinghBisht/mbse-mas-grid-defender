#!/usr/bin/env python3
"""Tests for radiation hardening analysis."""

from __future__ import annotations

from control.radiation_hardening import (
    assess_component,
    assess_full_system,
    generate_radiation_report,
    CLASSICAL_COTS,
    CLASSICAL_RAD_HARD,
    LEO_ISS,
    GEO,
    DEEP_SPACE,
    QUANTUM_PROCESSOR,
    RadiationEffectAssessment,
)


def test_assess_component_returns_assessment():
    """assess_component returns a RadiationEffectAssessment."""
    result = assess_component(CLASSICAL_COTS, LEO_ISS, mission_years=3.0)
    assert isinstance(result, RadiationEffectAssessment)
    assert result.component == "Classical_COTS"
    assert result.environment == "LEO_ISS"
    assert result.mission_years == 3.0
    assert result.estimated_tid_krad >= 0
    assert result.tid_failure_risk in ("LOW", "MODERATE", "HIGH", "CRITICAL")
    assert result.see_risk in ("LOW", "MODERATE", "HIGH", "CRITICAL")
    assert result.see_events_per_mission >= 0
    assert isinstance(result.recommended_hardening, list)
    assert len(result.recommended_hardening) > 0


def test_tid_risk_increases_with_mission_time():
    """Longer mission = higher TID risk."""
    r1 = assess_component(CLASSICAL_COTS, LEO_ISS, mission_years=1.0)
    r2 = assess_component(CLASSICAL_COTS, LEO_ISS, mission_years=10.0)
    assert r2.estimated_tid_krad >= r1.estimated_tid_krad


def test_tid_risk_increases_with_harsher_environment():
    """Harsher environment = higher TID risk."""
    r_leo = assess_component(CLASSICAL_COTS, LEO_ISS, mission_years=3.0)
    r_geo = assess_component(CLASSICAL_COTS, GEO, mission_years=3.0)
    assert r_geo.estimated_tid_krad >= r_leo.estimated_tid_krad


def test_rad_hard_tolerates_more_tid():
    """Rad-hard component tolerates more TID than COTS."""
    r_cots = assess_component(CLASSICAL_COTS, LEO_ISS, mission_years=3.0)
    r_hard = assess_component(CLASSICAL_RAD_HARD, LEO_ISS, mission_years=3.0)
    assert r_hard.tid_failure_risk in ("LOW", "MODERATE")
    assert r_cots.tid_failure_risk in ("MODERATE", "HIGH", "CRITICAL")


def test_quantum_processor_high_risk():
    """Quantum processor should show high radiation sensitivity."""
    result = assess_component(QUANTUM_PROCESSOR, LEO_ISS, mission_years=3.0)
    assert "Quantum" in result.component
    assert len(result.quantum_specific) > 0
    assert any("qubit" in q.lower() or "quantum" in q.lower()
               for q in result.quantum_specific)


def test_assess_full_system_returns_all_components():
    """assess_full_system returns assessments for all 4 components."""
    results = assess_full_system(LEO_ISS, mission_years=3.0)
    assert len(results) == 4
    names = {r.component for r in results}
    assert "Classical_COTS" in names
    assert "Classical_RadHard" in names
    assert "Quantum_Control_Classical" in names
    assert "Quantum_Processor" in names


def test_deep_space_highest_risk():
    """Deep space environment should show highest radiation risk."""
    results_leo = assess_full_system(LEO_ISS, mission_years=3.0)
    results_ds = assess_full_system(DEEP_SPACE, mission_years=3.0)

    # Find quantum processor in each
    qp_leo = next(r for r in results_leo if r.component == "Quantum_Processor")
    qp_ds = next(r for r in results_ds if r.component == "Quantum_Processor")

    assert qp_ds.estimated_tid_krad >= qp_leo.estimated_tid_krad


def test_generate_radiation_report():
    """Report generation produces non-empty string."""
    assessments = assess_full_system(LEO_ISS, mission_years=3.0)
    report = generate_radiation_report(assessments)
    assert isinstance(report, str)
    assert len(report) > 0
    assert "RADIATION HARDENING ANALYSIS" in report
    assert "Honest limitations" in report


def test_shielding_reduces_tid():
    """More shielding = lower estimated TID."""
    r_thin = assess_component(CLASSICAL_COTS, LEO_ISS, 3.0,
                              shielding_mm_al=1.0)
    r_thick = assess_component(CLASSICAL_COTS, LEO_ISS, 3.0,
                               shielding_mm_al=10.0)
    assert r_thick.estimated_tid_krad <= r_thin.estimated_tid_krad
