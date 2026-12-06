#!/usr/bin/env python3
"""Tests for NOAA SWPC space-weather data feed."""

from __future__ import annotations

from control.space_weather_feed import (
    SpaceWeatherObservation,
    _kp_to_g_scale,
    _parse_ace_swepam,
    _parse_dst_index,
    _parse_goes_xray,
    _parse_k_index,
    _proton_flux_to_s_scale,
    _xray_to_r_scale,
    fetch_space_weather,
    observation_to_space_weather_input,
)


def test_parse_k_index():
    """K-index parser extracts numeric values from NOAA text."""
    text = """# Planetary K-index
# Source: NOAA SWPC
2026 12 06 00 3 3 2 3
2026 12 06 03 4 4 3 4"""
    result = _parse_k_index(text)
    assert "kp_index" in result
    assert "k_index_last_3h" in result
    assert result["k_index_last_3h"] >= 0


def test_parse_k_index_empty():
    """Empty input returns defaults."""
    result = _parse_k_index("")
    assert result["kp_index"] == 0.0
    assert result["k_index_last_3h"] == 0.0


def test_parse_dst_index():
    """DST index parser extracts latest value."""
    text = """# DST index
2026 12 06 00 -10
2026 12 06 03 -25"""
    result = _parse_dst_index(text)
    assert result == -25.0


def test_parse_dst_index_empty():
    """Empty input returns 0."""
    assert _parse_dst_index("") == 0.0


def test_parse_goes_xray():
    """GOES X-ray parser extracts latest flux."""
    text = """# GOES X-ray
2026 12 06 00 1.0e-6
2026 12 06 03 5.0e-6"""
    result = _parse_goes_xray(text)
    assert result == 5.0e-6


def test_parse_ace_swepam():
    """ACE SWEPAM parser extracts density and speed."""
    text = """# ACE SWEPAM
2026 12 06 00 5.0 400.0 100000.0"""
    result = _parse_ace_swepam(text)
    assert "solar_wind_speed" in result
    assert "solar_wind_density" in result


def test_kp_to_g_scale():
    """Kp to G-scale conversion."""
    assert _kp_to_g_scale(2.0) == 0   # quiet
    assert _kp_to_g_scale(5.0) == 1   # G1 minor
    assert _kp_to_g_scale(6.67) == 2  # G2 moderate
    assert _kp_to_g_scale(7.67) == 3  # G3 strong
    assert _kp_to_g_scale(8.67) == 4  # G4 severe
    assert _kp_to_g_scale(9.0) == 5   # G5 extreme


def test_proton_flux_to_s_scale():
    """Proton flux to S-scale conversion."""
    assert _proton_flux_to_s_scale(1.0) == 0     # quiet
    assert _proton_flux_to_s_scale(10.0) == 1    # S1
    assert _proton_flux_to_s_scale(43.0) == 2    # S2
    assert _proton_flux_to_s_scale(430.0) == 3   # S3
    assert _proton_flux_to_s_scale(4300.0) == 4  # S4
    assert _proton_flux_to_s_scale(43000.0) == 5 # S5 extreme


def test_xray_to_r_scale():
    """X-ray flux to R-scale conversion."""
    assert _xray_to_r_scale(1e-7) == 0   # quiet
    assert _xray_to_r_scale(1e-6) == 1   # R1
    assert _xray_to_r_scale(1e-5) == 2   # R2
    assert _xray_to_r_scale(1e-4) == 3   # R3
    assert _xray_to_r_scale(1e-3) == 4   # R4
    assert _xray_to_r_scale(2e-3) == 5   # R5 extreme


def test_space_weather_observation_properties():
    """SpaceWeatherObservation derived properties."""
    obs = SpaceWeatherObservation(
        timestamp_utc=1000.0,
        source="TEST",
        kp_index=8.0,
        k_index_last_3h=8.0,
        dst_index=-200.0,
        proton_flux=1000.0,
        xray_flux=1e-4,
        solar_wind_speed=500.0,
        solar_wind_density=10.0,
        interplanetary_magnetic_field=15.0,
        geomagnetic_storm_level=3,
        solar_radiation_storm_level=2,
        radio_blackout_level=3,
    )
    assert obs.grid_stress_multiplier > 1.0
    assert obs.storm_active is True


def test_space_weather_observation_quiet():
    """Quiet conditions have stress multiplier 1.0 and no storm."""
    obs = SpaceWeatherObservation(
        timestamp_utc=1000.0,
        source="TEST",
        kp_index=2.0,
        k_index_last_3h=2.0,
        dst_index=-10.0,
        proton_flux=1.0,
        xray_flux=1e-7,
        solar_wind_speed=300.0,
        solar_wind_density=5.0,
        interplanetary_magnetic_field=5.0,
        geomagnetic_storm_level=0,
        solar_radiation_storm_level=0,
        radio_blackout_level=0,
    )
    assert obs.grid_stress_multiplier == 1.0
    assert obs.storm_active is False


def test_observation_to_space_weather_input():
    """Conversion to SpaceWeatherInput-compatible dict."""
    obs = SpaceWeatherObservation(
        timestamp_utc=1000.0,
        source="TEST",
        kp_index=5.0,
        k_index_last_3h=5.0,
        dst_index=-60.0,
        proton_flux=10.0,
        xray_flux=1e-6,
        solar_wind_speed=400.0,
        solar_wind_density=8.0,
        interplanetary_magnetic_field=10.0,
        geomagnetic_storm_level=1,
        solar_radiation_storm_level=0,
        radio_blackout_level=0,
    )
    d = observation_to_space_weather_input(obs)
    assert d["geomagnetic_storm_level"] == 1
    assert d["kp_index"] == 5.0
    assert d["dst_index"] == -60.0
    assert "proton_flux" in d
    assert "xray_flux" in d


def test_fetch_space_weather_returns_observation():
    """fetch_space_weather returns a valid observation (real or fallback)."""
    obs = fetch_space_weather(use_cache=False)
    assert isinstance(obs, SpaceWeatherObservation)
    assert obs.source in ("NOAA_SWPC", "SYNTHETIC_FALLBACK")
    assert obs.kp_index >= 0
    assert obs.grid_stress_multiplier >= 1.0
    assert isinstance(obs.storm_active, bool)
