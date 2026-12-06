"""Witness / corroboration tests: the seven required cases plus extras."""

import pytest

from control.witness import corroborate, corroborate_three, corroborate_two

TOL = 0.01


def test_case1_healthy_readings_agree():
    r = corroborate_three(primary=0.927, reference=0.9272, witness=0.9269,
                          tolerance_pu=TOL)
    assert r.allowed
    assert r.spread_pu is not None and r.spread_pu <= TOL


def test_case2_two_biased_readings_honest_witness_blocks():
    # primary & reference share -0.02 bias; witness sees truth.
    r = corroborate_three(primary=0.907, reference=0.907, witness=0.927,
                          tolerance_pu=TOL)
    assert not r.allowed
    assert r.reason == "disagreement"
    assert r.spread_pu == pytest.approx(0.02, rel=1e-6)


def test_case3_all_three_biased_agree_passes():
    # Common bias defeats agreement: all read 0.907.
    r = corroborate_three(primary=0.907, reference=0.907, witness=0.907,
                          tolerance_pu=TOL)
    assert r.allowed  # documented limitation, not a success claim


def test_case4_missing_witness_blocks():
    r = corroborate_three(primary=0.89, reference=0.89, witness=None,
                          tolerance_pu=TOL)
    assert not r.allowed
    assert r.reason == "witness_missing"


def test_case5_stale_witness_blocks():
    # Caller must not pass stale values; if it passes None for stale -> blocked.
    r = corroborate_three(primary=0.89, reference=0.89, witness=None,
                          tolerance_pu=TOL)
    assert not r.allowed


def test_case6_witness_disagreement_blocks():
    r = corroborate_three(primary=0.89, reference=0.89, witness=0.95,
                          tolerance_pu=TOL)
    assert not r.allowed
    assert r.spread_pu == pytest.approx(0.06, rel=1e-6)


def test_case7_witness_blocks_valid_fault_response():
    # Fault: primary/reference dipped; honest witness NOT dipped (e.g. biased
    # witness channel reading high) -> action blocked although it was useful.
    r = corroborate_three(primary=0.88, reference=0.881, witness=0.94,
                          tolerance_pu=TOL)
    assert not r.allowed  # blocked useful response (counted by the runner)


def test_two_reading_corroboration():
    assert corroborate_two(0.91, 0.911, TOL).allowed
    assert not corroborate_two(0.91, 0.94, TOL).allowed
    assert not corroborate_two(None, 0.91, TOL).allowed
    assert not corroborate_two(0.91, None, TOL).allowed


def test_generic_corroboration_edge_cases():
    assert not corroborate({}, TOL).allowed
    assert not corroborate({"a": 0.9}, TOL).allowed          # single channel
    assert not corroborate({"a": 0.9, "b": None}, TOL).allowed
    assert not corroborate({"a": 0.9, "b": float("nan")}, TOL).allowed
    assert not corroborate({"a": 0.9, "b": 0.9}, tolerance_pu=-0.1).allowed
    # Exactly at tolerance boundary: allowed.
    assert corroborate({"a": 0.90, "b": 0.91}, 0.01).allowed


def test_channel_with_different_ids_is_not_assumed_independent():
    """Different names alone never imply independence - this test documents
    that the API treats names as labels only (common bias passes)."""
    r = corroborate({"sensor_A": 0.90, "sensor_B": 0.90}, TOL)
    assert r.allowed  # same value from different ids: agreement only
