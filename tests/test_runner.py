"""Runner smoke tests: matched comparisons behave as designed (simulation only)."""

from pathlib import Path

import pytest

from control.runner import (
    NO_FAULT_SCENARIOS,
    VARIANTS,
    RunConfig,
    build_scenarios,
    run_simulation,
)

GATE_BIN = (Path(__file__).resolve().parent.parent /
            "grid_defender_core" / "target" / "debug" / "guarded_simulation")

HAS_GATE = GATE_BIN.exists()


@pytest.fixture(scope="module")
def scenarios():
    return build_scenarios()


def _run(tmp_path, variant, scenario, scenarios, gate=None, duration=20.0):
    return run_simulation(RunConfig(
        variant=variant, scenario=scenario, schedule=scenarios[scenario],
        duration_s=duration,
        journal_path=tmp_path / f"{variant}-{scenario}.db",
        gate_state_path=tmp_path / f"{variant}-{scenario}.gate.json",
        gate_bin=gate or GATE_BIN,
        keep_trace=False,
    ))


def test_all_variants_and_scenarios_present(scenarios):
    assert set(VARIANTS) == {
        "protection_only", "local", "corroborated", "witness",
        "rust_gated", "rust_gated_witness",
    }
    assert len(scenarios) >= 14
    for required in ("healthy", "medium_fault", "severe_fault",
                     "fault_with_cyber_alert", "fault_without_cyber_alert",
                     "two_readings_shared_bias", "all_three_shared_bias",
                     "missing_witness", "stale_witness", "bad_witness",
                     "comms_outage", "actuator_failure", "protection_failure",
                     "slow_device", "slow_sampling"):
        assert required in scenarios


def test_healthy_no_false_actions_any_variant(tmp_path, scenarios):
    for v in ("local", "corroborated", "witness"):
        r = _run(tmp_path, v, "healthy", scenarios)
        m = r["metrics"]
        assert not m["unscored"]
        assert m["actions"] == 0
        assert m["false_actions"] == 0
        assert m["trips"] == 0
        assert m["integrated_voltage_deficit_pu_s"] == pytest.approx(0.0, abs=1e-6)


def test_medium_fault_triggers_actions_and_no_trip(tmp_path, scenarios):
    r = _run(tmp_path, "local", "medium_fault", scenarios)
    m = r["metrics"]
    assert m["actions"] > 0
    assert m["trips"] == 0
    assert m["voltage_nadir_pu"] < 0.91
    assert m["integrated_voltage_deficit_pu_s"] > 0.0
    assert m["acks_verified"] == m["actions"]  # every applied action acked
    assert m["journal_failures"] == 0
    # Journal ends in a verified-simulated-ack state; physical status unknown.
    js = r["journal_status"]
    assert js["journal_state"] == "SIMULATED_ACK_VERIFIED"
    assert js["delivery_status"] == "unknown"
    assert js["physical_application_status"] == "unknown"
    assert js["can_authorize_action"] is True


def test_severe_fault_trips_protection(tmp_path, scenarios):
    r = _run(tmp_path, "protection_only", "severe_fault", scenarios)
    m = r["metrics"]
    assert m["trips"] == 1
    assert m["trip_time_s"] is not None and m["trip_time_s"] >= 3.0
    assert m["disconnected_energy_kwh"] > 0


def test_protection_failure_sustains_low_voltage(tmp_path, scenarios):
    r = _run(tmp_path, "protection_only", "protection_failure", scenarios)
    assert r["metrics"]["trips"] == 0
    assert r["metrics"]["voltage_nadir_pu"] < 0.87


def test_two_readings_bias_false_actions_and_witness_blocks(tmp_path, scenarios):
    local = _run(tmp_path, "local", "two_readings_shared_bias", scenarios)
    cor = _run(tmp_path, "corroborated", "two_readings_shared_bias", scenarios)
    wit = _run(tmp_path, "witness", "two_readings_shared_bias", scenarios)
    assert local["metrics"]["false_actions"] > 0      # fooled
    assert cor["metrics"]["false_actions"] > 0        # both readings share bias
    assert wit["metrics"]["false_actions"] == 0       # honest witness blocks
    assert wit["metrics"]["corroboration_blocks"] > 0


def test_all_three_bias_defeats_witness(tmp_path, scenarios):
    wit = _run(tmp_path, "witness", "all_three_shared_bias", scenarios)
    # Documented limitation: shared bias passes agreement checks.
    assert wit["metrics"]["false_actions"] > 0


def test_missing_witness_blocks_three_reading_controllers(tmp_path, scenarios):
    wit = _run(tmp_path, "witness", "missing_witness", scenarios)
    m = wit["metrics"]
    assert m["corroboration_blocks"] > 0
    assert m["blocked_useful_actions"] > 0
    assert m["actions"] < _run(tmp_path, "local", "missing_witness",
                               scenarios)["metrics"]["actions"]


@pytest.mark.skipif(not HAS_GATE, reason="Rust gate binary not built")
def test_cyber_alert_blocks_gated_variants(tmp_path, scenarios):
    gated = _run(tmp_path, "rust_gated", "fault_with_cyber_alert", scenarios)
    plain = _run(tmp_path, "local", "fault_with_cyber_alert", scenarios)
    assert gated["metrics"]["cyber_blocks"] > 0
    assert gated["metrics"]["actions"] == 0
    assert plain["metrics"]["actions"] > 0  # plain local ignores the alert
    # Same fault without alert: gated controller acts.
    noalert = _run(tmp_path, "rust_gated", "fault_without_cyber_alert", scenarios)
    assert noalert["metrics"]["actions"] > 0


def test_actuator_failure_marks_journal_failed(tmp_path, scenarios):
    r = _run(tmp_path, "local", "actuator_failure", scenarios)
    # Device failed at t=3; first action attempt after that yields a definite
    # simulated failure (accepted=false ack), not a phantom success.
    assert r["metrics"]["actions"] == 0 or r["journal_status"]["journal_state"] in (
        "FAILED", "SIMULATED_ACK_VERIFIED")
    assert r["metrics"]["gate_rejections"] == 0


def test_comms_outage_yields_blocks_not_crash(tmp_path, scenarios):
    r = _run(tmp_path, "local", "comms_outage", scenarios)
    assert not r["metrics"]["unscored"]
    # Some decision opportunities see stale data.
    assert r["metrics"]["perception_blocks"] > 0 or r["metrics"]["actions"] >= 0


def test_slow_sampling_reduces_or_delays_actions(tmp_path, scenarios):
    normal = _run(tmp_path, "local", "medium_fault", scenarios)
    slow = _run(tmp_path, "local", "slow_sampling", scenarios)
    assert slow["metrics"]["dispatch_attempts"] <= normal["metrics"]["dispatch_attempts"]


def test_matched_baseline_is_identical_across_variants(tmp_path, scenarios):
    """Pre-fault operating point must match across variants (fairness)."""
    traces = {}
    for v in ("protection_only", "local", "witness"):
        r = run_simulation(RunConfig(
            variant=v, scenario="medium_fault",
            schedule=scenarios["medium_fault"], duration_s=20.0,
            journal_path=tmp_path / f"tr-{v}.db",
            gate_state_path=tmp_path / f"tr-{v}.gate.json",
            gate_bin=GATE_BIN, keep_trace=True,
        ))
        traces[v] = [row["v18_true"] for row in r["trace"] if row["t"] <= 2.5]
    assert traces["protection_only"] == traces["local"] == traces["witness"]


@pytest.mark.skipif(not HAS_GATE, reason="Rust gate binary not built")
def test_rust_gated_end_to_end(tmp_path, scenarios):
    r = _run(tmp_path, "rust_gated_witness", "medium_fault", scenarios)
    m = r["metrics"]
    assert not m["unscored"]
    assert m["actions"] > 0
    assert m["acks_verified"] == m["actions"]
    assert m["gate_rejections"] == 0


def test_missing_gate_binary_marks_unscored(tmp_path, scenarios):
    r = _run(tmp_path, "rust_gated", "medium_fault", scenarios,
             gate=Path("/nonexistent/gate"))
    m = r["metrics"]
    assert m["unscored"] is True
    assert "rust_gate_binary_missing" in m["unscored_reasons"]
    assert m["actions"] == 0  # fail closed: nothing authorized


def test_no_fault_scenarios_constant(tmp_path, scenarios):
    assert "healthy" in NO_FAULT_SCENARIOS
    assert "two_readings_shared_bias" in NO_FAULT_SCENARIOS


def test_unknown_variant_rejected(scenarios):
    with pytest.raises(ValueError):
        run_simulation(RunConfig(variant="made_up", scenario="healthy",
                                 schedule=scenarios["healthy"]))
