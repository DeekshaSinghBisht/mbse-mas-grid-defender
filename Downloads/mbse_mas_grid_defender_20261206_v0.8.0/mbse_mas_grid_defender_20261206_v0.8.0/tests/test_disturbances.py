"""Disturbance schedule tests: validation, queries, serialization."""

import pytest

from grid_sim.disturbances import DisturbanceEvent, DisturbanceSchedule


def test_load_step_scale():
    s = DisturbanceSchedule([
        DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
    ])
    assert s.active_load_scale(2.0) == {}
    assert s.active_load_scale(3.0) == {18: 5.0}
    # multiplicative stacking
    s.add(DisturbanceEvent(kind="load_step", t=4.0, buses=(18,), factor=2.0))
    assert s.active_load_scale(5.0) == {18: 10.0}


def test_source_sag_window():
    s = DisturbanceSchedule([
        DisturbanceEvent(kind="source_voltage_sag", t=2.0, duration_s=1.0,
                         magnitude=0.93),
    ])
    assert s.slack_voltage(1.0) == 1.0
    assert s.slack_voltage(2.5) == pytest.approx(0.93)
    assert s.slack_voltage(3.5) == 1.0


def test_flags_and_windows():
    s = DisturbanceSchedule([
        DisturbanceEvent(kind="cyber_alert", t=1.0),
        DisturbanceEvent(kind="comms_outage", t=5.0, duration_s=2.0),
        DisturbanceEvent(kind="actuator_failure", t=9.0),
        DisturbanceEvent(kind="protection_failure", t=9.0),
        DisturbanceEvent(kind="device_slowdown", t=3.0, factor=4.0),
        DisturbanceEvent(kind="sampling_slowdown", t=3.0, factor=4.0),
    ])
    assert not s.cyber_alert_active(0.5)
    assert s.cyber_alert_active(1.5)
    assert s.comms_outage_active(5.5)
    assert not s.comms_outage_active(7.5)
    assert not s.actuator_failed(8.9)
    assert s.actuator_failed(9.0)
    assert s.protection_failed(10.0)
    assert s.device_delay_factor(2.0) == 1.0
    assert s.device_delay_factor(4.0) == 4.0
    assert s.sampling_interval(4.0, base=1.0) == 4.0


def test_sensor_ops_bias_dropout_malformed_freeze():
    s = DisturbanceSchedule([
        DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                         bias_pu=-0.02),
        DisturbanceEvent(kind="sensor_dropout", t=2.0, duration_s=3.0,
                         sensor_id="witness"),
        DisturbanceEvent(kind="sensor_malformed", t=2.0, duration_s=3.0,
                         sensor_id="reference"),
        DisturbanceEvent(kind="sensor_freeze", t=2.0, duration_s=3.0,
                         sensor_id="witness"),
    ])
    ops = s.sensor_ops(2.5)
    assert ops["primary"]["bias"] == pytest.approx(-0.02)
    assert ops["witness"]["dropout"] is True
    assert ops["witness"]["freeze"] is True
    assert ops["reference"]["malformed"] is True
    assert "dropout" not in s.sensor_ops(6.0).get("witness", {})


def test_invalid_events_rejected():
    with pytest.raises(ValueError):
        DisturbanceEvent(kind="made_up", t=1.0)
    with pytest.raises(ValueError):
        DisturbanceEvent(kind="load_step", t=-1.0)
    with pytest.raises(ValueError):
        DisturbanceEvent(kind="load_step", t=1.0, duration_s=-1.0)
    with pytest.raises(ValueError):
        DisturbanceEvent(kind="sensor_bias", t=1.0, bias_pu=float("nan"))


def test_json_roundtrip():
    s = DisturbanceSchedule([
        DisturbanceEvent(kind="load_step", t=3.0, buses=(18, 30), factor=5.0),
        DisturbanceEvent(kind="cyber_alert", t=3.0),
    ])
    s2 = DisturbanceSchedule.from_json(s.to_json())
    assert s2.events == s.events
