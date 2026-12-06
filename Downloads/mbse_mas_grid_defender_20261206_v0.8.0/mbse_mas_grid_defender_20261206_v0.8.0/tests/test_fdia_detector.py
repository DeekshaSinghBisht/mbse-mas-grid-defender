"""FDIA detector tests: healthy, biased, stale, missing, malformed inputs."""

import pytest

from detection.fdia_detector import FdiaConfig, FdiaDetector
from grid_sim.ieee33 import load_ieee33


@pytest.fixture()
def det():
    return FdiaDetector()


@pytest.fixture()
def loads():
    return load_ieee33().loads_pu()


def test_healthy_ok(det, loads):
    r = det.evaluate(
        measured={18: 0.9131}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads, primary_bus18=0.9131, primary_time=10.0,
        reference=0.9132, reference_time=10.0,
    )
    assert r["status"] == "ok"
    assert r["chi2"] < det.cfg.chi2_threshold


def test_biased_measurement_alerts(det, loads):
    r = det.evaluate(
        measured={18: 0.86}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads, primary_bus18=0.86, primary_time=10.0,
        reference=0.913, reference_time=10.0,
    )
    assert r["status"] == "alert"
    assert r["chi2_alert"] or r["consistency_alert"]


def test_primary_reference_disagreement_alerts(det, loads):
    r = det.evaluate(
        measured={18: 0.9131}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads, primary_bus18=0.9131, primary_time=10.0,
        reference=0.96, reference_time=10.0,
    )
    assert r["status"] == "alert"
    assert r["consistency_alert"]


def test_stale_measurement_unscored(det, loads):
    r = det.evaluate(
        measured={18: 0.9131}, now=10.0, sample_times={18: 5.0},
        loads_pu=loads,
    )
    assert r["status"] == "unscored"
    assert "stale" in r["reason"]


def test_missing_measurement_unscored(det, loads):
    r = det.evaluate(
        measured={18: None}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads,
    )
    assert r["status"] == "unscored"
    assert "missing" in r["reason"]


def test_nonfinite_measurement_unscored(det, loads):
    r = det.evaluate(
        measured={18: float("nan")}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads,
    )
    assert r["status"] == "unscored"
    assert "non_finite" in r["reason"]


def test_power_flow_failure_unscored(det):
    bad_loads = {18: (float("inf"), 0.0)}
    r = det.evaluate(
        measured={18: 0.9}, now=1.0, sample_times={18: 1.0},
        loads_pu=bad_loads,
    )
    assert r["status"] == "unscored"
    assert "power_flow_failed" in r["reason"]


def test_reference_missing_resid_still_runs(det, loads):
    r = det.evaluate(
        measured={18: 0.9131}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads,
    )
    assert r["status"] == "ok"
    assert r["consistency_status"] == "reference_missing"


def test_stale_reference_not_healthy_for_consistency(det, loads):
    r = det.evaluate(
        measured={18: 0.9131}, now=10.0, sample_times={18: 10.0},
        loads_pu=loads, primary_bus18=0.9131, primary_time=10.0,
        reference=0.9131, reference_time=1.0,
    )
    # Residual passed, but corroboration unavailable -> not a clean 'ok'
    # via the stale path (status is unscored with reference_stale).
    assert r["consistency_status"] == "stale"
    assert r["status"] == "unscored"


def test_config_validation():
    with pytest.raises(ValueError):
        FdiaDetector(FdiaConfig(sigma_pu=0.0))
    with pytest.raises(ValueError):
        FdiaDetector(FdiaConfig(chi2_threshold=-1.0))
    with pytest.raises(ValueError):
        FdiaDetector(FdiaConfig(ref_tolerance_pu=-0.1))


def test_coordinated_bias_on_consistent_channels_not_claimed():
    """Documented limitation: if BOTH monitored channels are biased together
    the consistency check cannot see it; the residual check still can here
    because loads are trusted in this baseline. This test documents the
    residual detection of a biased voltage - NOT a claim that coordinated
    FDIA against a fully compromised measurement set is detected."""
    det = FdiaDetector()
    loads = load_ieee33().loads_pu()
    r = det.evaluate(
        measured={18: 0.88}, now=1.0, sample_times={18: 1.0},
        loads_pu=loads, primary_bus18=0.88, primary_time=1.0,
        reference=0.88, reference_time=1.0,
    )
    # Primary and reference agree with each other but disagree with the model.
    assert r["chi2_alert"]
    assert r["status"] == "alert"
