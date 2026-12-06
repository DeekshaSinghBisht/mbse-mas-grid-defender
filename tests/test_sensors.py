"""Sensor tests: freshness, bias, dropout, malformed, freeze/staleness."""

import pytest

from grid_sim.sensors import (
    SensorSample,
    VoltageSensor,
    is_fresh,
    validate_sample,
)


def test_healthy_sample_ok():
    s = VoltageSensor("primary", 18, noise_std=0.0, rng_seed=1)
    samp = s.measure(0.92, t=10.0)
    assert samp.value_pu == pytest.approx(0.92)
    assert validate_sample(samp, now=10.0, max_age_s=1.0) == "ok"
    assert is_fresh(samp, 10.0, 1.0)


def test_bias_shifts_measurement():
    s = VoltageSensor("primary", 18, noise_std=0.0, rng_seed=1)
    s.set_bias(-0.02)
    samp = s.measure(0.92, t=0.0)
    assert samp.value_pu == pytest.approx(0.90)


def test_stale_sample_rejected():
    samp = SensorSample("x", 18, 0.92, t=0.0, fresh=True)
    assert validate_sample(samp, now=5.0, max_age_s=1.0) == "stale"
    assert not is_fresh(samp, 5.0, 1.0)


def test_dropout_produces_missing():
    s = VoltageSensor("primary", 18, noise_std=0.0)
    s.set_dropout(True)
    samp = s.measure(0.92, t=1.0)
    assert samp.value_pu is None
    assert validate_sample(samp, now=1.0, max_age_s=1.0) == "missing"


def test_forced_malformed_flag():
    s = VoltageSensor("primary", 18, noise_std=0.0)
    s.forced_malformed = True
    samp = s.measure(0.92, t=1.0)
    assert samp.malformed
    assert validate_sample(samp, now=1.0, max_age_s=1.0) == "malformed"


def test_freeze_channel_goes_stale():
    s = VoltageSensor("witness", 18, noise_std=0.0)
    s.measure(0.92, t=1.0)
    s.freeze_active = True
    samp = s.measure(0.99, t=2.0)  # frozen: keeps old value AND old time
    assert samp.t == 1.0
    assert validate_sample(samp, now=3.0, max_age_s=1.0) == "stale"


def test_nonfinite_true_value_becomes_malformed():
    s = VoltageSensor("primary", 18, noise_std=0.0)
    samp = s.measure(float("nan"), t=0.0)
    assert samp.malformed
    assert samp.value_pu is None


def test_sensor_config_validation():
    import pytest
    with pytest.raises(ValueError):
        VoltageSensor("x", 18, noise_std=-1.0)
    with pytest.raises(ValueError):
        VoltageSensor("x", 18, bias_pu=float("inf"))
    with pytest.raises(ValueError):
        VoltageSensor("x", 18, max_age_s=0.0)


def test_nonfinite_sample_value_rejected_by_validator():
    samp = SensorSample("x", 18, float("inf"), t=0.0, fresh=True)
    assert validate_sample(samp, now=0.0, max_age_s=1.0) == "non_finite"


def test_noise_is_deterministic_given_seed():
    a = VoltageSensor("p", 18, noise_std=0.001, rng_seed=42)
    b = VoltageSensor("p", 18, noise_std=0.001, rng_seed=42)
    va = [a.measure(0.92, i * 0.25).value_pu for i in range(5)]
    vb = [b.measure(0.92, i * 0.25).value_pu for i in range(5)]
    assert va == vb
