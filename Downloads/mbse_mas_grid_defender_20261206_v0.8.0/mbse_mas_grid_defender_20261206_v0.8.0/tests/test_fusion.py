"""Tests for cross-layer physics + network fusion (Tier-2 item #6)."""

import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import evaluate_fusion as ef

from control.runner import RunConfig, build_scenarios, run_simulation
from detection.fusion import (
    DevicePhysicsCheck,
    PhysicsConfig,
    alert,
    fuse,
    ok,
    unscored,
    verdict_from_fdia,
    verdict_from_score,
)


# ------------------------------------------------------------------ physics
def test_physics_alert_after_persistence():
    cfg = PhysicsConfig(persistence_samples=3)
    chk = DevicePhysicsCheck(cfg)
    # residual = q - 3*(v_ref - v_claimed): pick inputs giving -0.03
    v = [chk.evaluate(0.20, 1.00, 0.91, now=0.0 + i * 0.25,
                      sample_time=0.0 + i * 0.25) for i in range(3)]
    # expected = 3*(1.0-0.91)=0.27 -> residual = -0.03 -> raw every time
    assert [x.status for x in v] == ["ok", "ok", "alert"]
    # a clean sample resets the streak
    v = chk.evaluate(0.27, 1.00, 0.91, now=1.0, sample_time=1.0)
    assert v.status == "ok"
    v = [chk.evaluate(0.20, 1.00, 0.91, now=1.25 + i * 0.25,
                      sample_time=1.25 + i * 0.25) for i in range(2)]
    assert [x.status for x in v] == ["ok", "ok"]  # streak restarted


def test_physics_within_tolerance_ok():
    chk = DevicePhysicsCheck(PhysicsConfig(persistence_samples=2))
    # residual exactly 0.02 is NOT > tol
    v = chk.evaluate(0.25, 1.00, 0.91, now=0.0, sample_time=0.0)
    assert v.status == "ok"
    assert abs(v.detail["residual_mv_ar"] + 0.02) < 1e-9


def test_physics_fail_closed_inputs():
    chk = DevicePhysicsCheck()
    assert chk.evaluate(None, 1.0, 0.91, 0.0, 0.0).status == "unscored"
    assert chk.evaluate(0.2, None, 0.91, 0.0, 0.0).status == "unscored"
    assert chk.evaluate(0.2, 1.0, float("nan"), 0.0, 0.0).status == \
        "unscored"
    assert chk.evaluate(0.2, 1.0, 0.91, 5.0, 0.0).status == "unscored" \
        # stale (age 5 > 1.0)
    assert chk.evaluate(0.2, 1.0, 0.91, 0.0, None).status == "unscored"


def test_physics_clip_limits_expected():
    cfg = PhysicsConfig(persistence_samples=1, q_max_mv_ar=0.6)
    chk = DevicePhysicsCheck(cfg)
    # v_claimed far below v_ref: expected clips at 0.6; q=0.6 -> resid 0
    v = chk.evaluate(0.6, 1.00, 0.50, now=0.0, sample_time=0.0)
    assert v.status == "ok"
    assert v.detail["expected_mv_ar"] == 0.6


# -------------------------------------------------------------------- fuse
def test_fuse_or_mode():
    assert fuse(ok(), ok(), "or").status == "ok"
    assert fuse(alert("n"), ok(), "or").status == "alert"
    assert fuse(ok(), alert("p"), "or").status == "alert"
    assert fuse(alert("n"), alert("p"), "or").status == "alert"
    # unscored propagates (never silently healthy)
    assert fuse(unscored("n"), ok(), "or").status == "unscored"
    assert fuse(ok(), unscored("p"), "or").status == "unscored"
    # but a real alert outranks unscored
    assert fuse(alert("n"), unscored("p"), "or").status == "alert"


def test_fuse_and_mode():
    assert fuse(ok(), ok(), "and").status == "ok"
    assert fuse(alert("n"), ok(), "and").status == "ok"   # agreement needed
    assert fuse(ok(), alert("p"), "and").status == "ok"
    assert fuse(alert("n"), alert("p"), "and").status == "alert"
    assert fuse(unscored("n"), alert("p"), "and").status == "unscored"
    assert fuse(alert("n"), unscored("p"), "and").status == "unscored"


def test_fuse_physics_veto_mode():
    assert fuse(ok(), ok(), "physics_veto").status == "ok"
    # physics ok passes the network verdict through
    assert fuse(alert("n"), ok(), "physics_veto").status == "alert"
    assert fuse(ok(), ok(), "physics_veto").status == "ok"
    # physics alert vetoes a network ok
    assert fuse(ok(), alert("p"), "physics_veto").status == "alert"
    # physics unscored is fail-closed regardless of network
    assert fuse(alert("n"), unscored("p"), "physics_veto").status == \
        "unscored"
    assert fuse(ok(), unscored("p"), "physics_veto").status == "unscored"


def test_fuse_rejects_bad_mode():
    import pytest
    with pytest.raises(ValueError):
        fuse(ok(), ok(), "xor")


# ---------------------------------------------------------------- adapters
def test_verdict_from_score_adapter():
    assert verdict_from_score(0.9, 0.5).status == "alert"
    assert verdict_from_score(0.1, 0.5).status == "ok"
    assert verdict_from_score(None, 0.5).status == "unscored"
    assert verdict_from_score(float("inf"), 0.5).status == "unscored"


def test_verdict_from_fdia_adapter():
    assert verdict_from_fdia({"status": "alert",
                              "reason": "chi2"}).status == "alert"
    assert verdict_from_fdia({"status": "unscored",
                              "reason": "stale"}).status == "unscored"
    # unknown/missing status fails closed
    assert verdict_from_fdia({}).status == "unscored"
    assert verdict_from_fdia({"status": "weird"}).status == "unscored"


# ------------------------------------------------------------ integration
def _run(scenario: str, duration: float = 20.0) -> list:
    scenarios = build_scenarios()
    with tempfile.TemporaryDirectory(prefix="fusion-test-") as td:
        cfg = RunConfig(
            variant="protection_only", scenario=scenario,
            schedule=scenarios[scenario], duration_s=duration,
            journal_path=Path(td) / "j.db",
            gate_state_path=Path(td) / "g.json",
            keep_trace=True,
        )
        r = run_simulation(cfg)
    return ef.evaluate_channels(r["trace"], scenarios[scenario], scenario)


def test_new_scenarios_present():
    scen = build_scenarios()
    for name in ("sensor_bias_0005", "sensor_bias_0007", "sensor_bias_0010"):
        assert name in scen


def test_integration_healthy_is_quiet():
    rows = _run("healthy")
    for r in rows:
        assert r["network"].status == "ok", r
        assert r["physics"].status == "ok", r
        for m in ef.MODES:
            assert r["fused"][m].status == "ok"
    g = ef.gate_metrics(rows, "healthy")
    assert g["baseline_ungated"]["actions"] == 0


def test_integration_shared_bias_fusion_blocks_false_actions():
    # -0.02 shared bias defeats agreement checking (I-001) but BOTH
    # channels see it: or-mode must block every false action.
    rows = _run("all_three_shared_bias")
    g = ef.gate_metrics(rows, "all_three_shared_bias")
    assert g["baseline_ungated"]["actions"] >= 3      # false actions exist
    assert g["baseline_ungated"]["false_actions"] == \
        g["baseline_ungated"]["actions"]
    assert g["fuse_or"]["false_actions"] == 0
    assert g["fuse_or"]["actions"] == 0
    # network channel catches it immediately (chi2 ~ 100)
    attack = [r for r in rows if r["attack"]]
    assert sum(r["network"].status == "alert" for r in attack) == \
        len(attack)


def test_integration_fault_liveness_preserved():
    # device-q-aware chi2 does not false-alarm on the fault; physics
    # persistence does not arm on the short ramp => or-mode keeps every
    # useful action.
    rows = _run("medium_fault")
    g = ef.gate_metrics(rows, "medium_fault")
    assert g["baseline_ungated"]["useful_actions"] >= 3
    assert g["fuse_or"]["useful_actions"] == \
        g["baseline_ungated"]["useful_actions"]
    assert g["fuse_or"]["blocked_useful"] == 0
    assert g["fuse_or"]["false_actions"] == 0
