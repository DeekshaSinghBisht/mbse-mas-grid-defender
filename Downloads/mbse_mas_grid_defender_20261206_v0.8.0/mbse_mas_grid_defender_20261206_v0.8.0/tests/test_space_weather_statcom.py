#!/usr/bin/env python3
"""Tests for space-weather-aware QAOA STATCOM dispatch (space application)."""

from __future__ import annotations

from control.space_weather_statcom import (
    SpaceWeatherInput,
    generate_space_weather_scenarios,
    run_space_weather_qaoa,
    space_weather_scan,
)


def test_space_weather_input_defaults():
    """Default space weather should be quiet (no stress)."""
    w = SpaceWeatherInput(
        geomagnetic_storm_level=0,
        solar_radiation_storm_level=0,
        radio_blackout_level=0,
        kp_index=2.0,
        dst_index=-10.0,
        proton_flux=1.0,
        xray_flux=1e-7,
    )
    assert w.grid_stress_multiplier == 1.0
    assert not w.storm_active


def test_space_weather_input_storm():
    """Severe storm should produce stress multiplier > 1."""
    w = SpaceWeatherInput(
        geomagnetic_storm_level=5,
        solar_radiation_storm_level=4,
        radio_blackout_level=3,
        kp_index=9.0,
        dst_index=-500.0,
        proton_flux=50000.0,
        xray_flux=1e-3,
    )
    assert w.grid_stress_multiplier > 1.0
    assert w.storm_active
    assert w.grid_stress_multiplier >= 2.0  # G5 + S4 + R3 + K9 + DST-500


def test_stress_multiplier_monotonic_with_g_scale():
    """Stress should increase with geomagnetic storm level."""
    base = SpaceWeatherInput(0, 0, 0, 2.0, -10.0, 1.0, 1e-7)
    g5 = SpaceWeatherInput(5, 0, 0, 2.0, -10.0, 1.0, 1e-7)
    assert g5.grid_stress_multiplier > base.grid_stress_multiplier


def test_run_space_weather_qaoa_returns_result():
    """QAOA under space weather returns a valid result."""
    w = SpaceWeatherInput(0, 0, 0, 2.0, -10.0, 1.0, 1e-7)
    result = run_space_weather_qaoa(
        n_qubits=2, p_layers=1, weather=w, steps=10, seed=20261206
    )
    assert result.v_ref in (1.00, 1.05)
    assert result.cost > 0
    assert result.droop_cost > 0
    assert result.stress_multiplier == 1.0
    assert result.quantum_advantage_claimed is False


def test_stress_increases_cost():
    """Storm conditions should increase cost vs quiet."""
    quiet = SpaceWeatherInput(0, 0, 0, 2.0, -10.0, 1.0, 1e-7)
    storm = SpaceWeatherInput(4, 3, 2, 8.0, -300.0, 10000.0, 1e-4)

    r_quiet = run_space_weather_qaoa(
        n_qubits=2, p_layers=1, weather=quiet, steps=10, seed=20261206
    )
    r_storm = run_space_weather_qaoa(
        n_qubits=2, p_layers=1, weather=storm, steps=10, seed=20261206
    )

    assert r_storm.stress_multiplier > r_quiet.stress_multiplier
    assert r_storm.cost > r_quiet.cost


def test_generate_space_weather_scenarios():
    """Scenario generator returns 5 scenarios from quiet to extreme."""
    scenarios = generate_space_weather_scenarios()
    assert len(scenarios) == 5
    # G-scale should be non-decreasing
    g_levels = [s.geomagnetic_storm_level for s in scenarios]
    assert g_levels == sorted(g_levels)
    assert g_levels[0] == 0  # quiet
    assert g_levels[-1] == 5  # extreme


def test_space_weather_scan_runs_all_scenarios():
    """space_weather_scan returns one result per scenario."""
    scenarios = generate_space_weather_scenarios()
    results = space_weather_scan(scenarios, n_qubits=2, p_layers=1, steps=10)
    assert len(results) == len(scenarios)
    for r in results:
        assert r.quantum_advantage_claimed is False
        assert r.v_ref in (1.00, 1.05)
