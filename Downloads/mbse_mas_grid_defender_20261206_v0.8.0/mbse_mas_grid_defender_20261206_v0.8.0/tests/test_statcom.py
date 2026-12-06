"""Simulated STATCOM tests: envelope, lag, ramp, delay, invalid inputs, failure."""

import math

import pytest

from grid_sim.simulated_statcom import (
    CONFIG_PATH,
    ActuatorUnavailable,
    SimulatedStatcom,
    StatcomConfig,
)


def test_config_loads_and_is_labeled_fictional():
    cfg = StatcomConfig.from_json()
    assert cfg.bus == 18
    assert cfg.q_max_mv_ar == 0.6
    assert "FICTIONAL" in cfg.labeled
    assert CONFIG_PATH.exists()


def test_config_validation_errors():
    with pytest.raises(ValueError):
        StatcomConfig(v_ref_min_pu=1.05, v_ref_max_pu=1.00).validate()
    with pytest.raises(ValueError):
        StatcomConfig(tau_lag_s=0.0).validate()
    with pytest.raises(ValueError):
        StatcomConfig(droop_mv_ar_per_pu=float("nan")).validate()
    with pytest.raises(ValueError):
        StatcomConfig(q_min_mv_ar=0.6, q_max_mv_ar=0.0).validate()


def test_reference_bounds_enforced():
    dev = SimulatedStatcom()
    with pytest.raises(ValueError):
        dev.set_reference(1.06)
    with pytest.raises(ValueError):
        dev.set_reference(0.99)
    with pytest.raises(ValueError):
        dev.set_reference(float("nan"))
    dev.set_reference(1.05)  # upper bound ok (queued, applied after delay)
    assert len(dev._pending) == 1
    dev.step(1.00)
    dev.step(1.00)  # crosses the 0.5 s actuation delay
    assert dev.v_ref == 1.05


def test_actuation_delay_queues_command():
    dev = SimulatedStatcom(dt=0.25)
    dev.set_reference(1.03)
    # Not applied yet (delay 0.5 s): first two steps.
    dev.step(0.90)
    assert dev.v_ref == 1.00
    dev.step(0.90)
    assert dev.v_ref == pytest.approx(1.03)  # due at t=0.5


def test_output_limit_and_sign():
    dev = SimulatedStatcom(dt=0.25)
    dev.set_reference(1.05)
    for _ in range(200):
        q = dev.step(0.50)  # huge error -> saturates
    assert 0.0 <= q <= 0.6 + 1e-12


def test_ramp_limit_respected():
    dev = SimulatedStatcom(dt=0.25)
    dev.set_reference(1.05)
    dev.step(0.50)
    prev = dev.q_out
    for _ in range(4):
        q = dev.step(0.50)
        assert abs(q - prev) <= 0.3 * 0.25 + 1e-9
        prev = q


def test_first_order_lag_moves_toward_target_monotonically():
    dev = SimulatedStatcom(dt=0.25)
    dev.set_reference(1.03)
    qs = []
    for _ in range(20):
        qs.append(dev.step(1.00))  # error small: target = 3*0.03 = 0.09
    # After the delay window, Q approaches ~0.09 from below without overshoot.
    tail = qs[4:]
    assert all(b >= a - 1e-9 for a, b in zip(tail, tail[1:]))
    assert tail[-1] == pytest.approx(0.09, abs=0.02)


def test_unavailable_actuator_rejects_commands():
    dev = SimulatedStatcom()
    dev.set_available(False)
    with pytest.raises(ActuatorUnavailable):
        dev.set_reference(1.02)
    # And dynamics freeze while unavailable.
    dev2 = SimulatedStatcom()
    dev2.set_reference(1.04)
    dev2.step(0.9)
    frozen = dev2.q_out
    dev2.set_available(False)
    for _ in range(10):
        dev2.step(0.5)
    assert dev2.q_out == frozen


def test_nonfinite_measurement_rejected():
    dev = SimulatedStatcom()
    with pytest.raises(ValueError):
        dev.step(float("nan"))
    with pytest.raises(ValueError):
        dev.step(float("inf"))


def test_bad_dt_rejected():
    with pytest.raises(ValueError):
        SimulatedStatcom(dt=0.0)
    with pytest.raises(ValueError):
        SimulatedStatcom(dt=float("nan"))


def test_state_dict_is_finite_and_labeled():
    dev = SimulatedStatcom()
    dev.step(0.91)
    st = dev.state
    assert math.isfinite(st["q_out_mv_ar"])
    assert "FICTIONAL" in st["labeled"]
