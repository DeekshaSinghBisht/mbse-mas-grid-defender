"""Perception agent tests: validity classification and fail-closed behavior."""

from control.perception import PerceptionAgent
from grid_sim.sensors import SensorSample


def _sample(v, t, malformed=False):
    return SensorSample("s", 18, v, t, fresh=True, malformed=malformed)


def test_all_ok():
    pa = PerceptionAgent(max_age_s=1.0)
    v = pa.evaluate(now=10.0, samples={"a": _sample(0.92, 10.0)})
    assert v.ok
    assert v.statuses["a"] == "ok"
    assert v.require("a") == 0.92


def test_stale_missing_malformed_nonfinite():
    pa = PerceptionAgent(max_age_s=1.0)
    v = pa.evaluate(now=10.0, samples={
        "stale": _sample(0.92, 5.0),
        "missing": SensorSample("missing", 18, None, 10.0, fresh=True),
        "malformed": _sample(0.92, 10.0, malformed=True),
        "nonfinite": _sample(float("inf"), 10.0),
    })
    assert not v.ok
    assert v.statuses["stale"] == "stale"
    assert v.statuses["missing"] == "missing"
    assert v.statuses["malformed"] == "malformed"
    assert v.statuses["nonfinite"] == "non_finite"
    # Rejected channels never surface a value.
    assert v.require("stale") is None
    assert v.require("nonfinite") is None


def test_boundary_age_is_ok():
    pa = PerceptionAgent(max_age_s=1.0)
    v = pa.evaluate(now=10.0, samples={"a": _sample(0.92, 9.0)})
    assert v.statuses["a"] == "ok"  # age exactly max_age


def test_require_returns_none_for_unknown():
    pa = PerceptionAgent()
    v = pa.evaluate(now=0.0, samples={})
    assert v.require("nope") is None
