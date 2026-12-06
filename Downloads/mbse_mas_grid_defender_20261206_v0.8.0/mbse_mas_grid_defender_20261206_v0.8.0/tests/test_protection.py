"""Protection tests: trip, latch, delay, failure injection, no auto-reclose."""

import pytest

from grid_sim.protection import BusProtection, ProtectionConfig


def test_no_trip_above_threshold():
    p = BusProtection()
    for i in range(20):
        assert not p.update(0.90, 0.25 * i)
    assert not p.tripped


def test_trip_after_persistent_undervoltage():
    p = BusProtection()
    # V < 0.87 for 0.5 s at dt=0.25 -> trips on the 3rd sample (t=0.5).
    fired = [p.update(0.86, 0.25 * i) for i in range(4)]
    assert fired == [False, False, True, True] or fired[2] is True
    assert p.tripped
    assert p.trip_time == pytest.approx(0.5)
    assert not p.load_connected


def test_momentary_dip_does_not_trip():
    p = BusProtection()
    assert not p.update(0.86, 0.0)
    assert not p.update(0.90, 0.25)  # recovers before delay elapses
    assert not p.update(0.86, 0.50)
    assert not p.update(0.86, 0.75)
    assert not p.tripped


def test_latch_requires_explicit_restore():
    p = BusProtection()
    p.update(0.80, 0.0)
    p.update(0.80, 0.25)
    p.update(0.80, 0.5)
    assert p.tripped
    # Voltage recovers but relay stays latched (no auto-reclose).
    for i in range(10):
        assert not p.update(0.99, 1.0 + 0.25 * i)
    assert p.tripped
    p.restore()
    assert not p.tripped
    assert p.load_connected


def test_protection_failure_injection_blocks_trip():
    p = BusProtection()
    p.failed = True
    for i in range(40):
        assert not p.update(0.50, 0.25 * i)
    assert not p.tripped


def test_nonfinite_measurement_does_not_trip():
    p = BusProtection()
    for i in range(10):
        assert not p.update(float("nan"), 0.25 * i)
    assert not p.tripped


def test_config_validation():
    with pytest.raises(ValueError):
        BusProtection(ProtectionConfig(threshold_pu=float("nan")))
    with pytest.raises(ValueError):
        BusProtection(ProtectionConfig(delay_s=-1.0))


def test_custom_threshold_and_delay():
    cfg = ProtectionConfig(threshold_pu=0.95, delay_s=1.0)
    p = BusProtection(cfg)
    for i in range(4):
        assert not p.update(0.94, 0.25 * i)  # 0.75 s < 1.0 s
    assert p.update(0.94, 1.0)
    assert p.tripped
