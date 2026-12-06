"""Decision agent tests: threshold, dwell, cooldown, envelope, invalid inputs."""


import pytest

from control.decision import DecisionAgent, DecisionConfig


def test_no_action_above_threshold():
    d = DecisionAgent()
    p = d.consider(0.93, now=0.0)
    assert not p.accepted
    assert p.reason == "within_threshold"


def test_action_below_threshold():
    d = DecisionAgent()
    p = d.consider(0.89, now=0.0)
    assert p.accepted
    assert p.new_v_ref == pytest.approx(1.01)


def test_dwell_blocks_then_allows():
    d = DecisionAgent()
    p1 = d.consider(0.89, 0.0)
    d.commit(p1, 0.0)
    assert d.consider(0.89, 1.0).reason == "dwell_active"
    assert d.consider(0.89, 2.5).accepted


def test_cooldown_after_rejected_dispatch():
    d = DecisionAgent()
    d.note_rejected_dispatch(0.0)
    assert d.consider(0.89, 1.0).reason == "cooldown_active"
    assert d.consider(0.89, 2.5).accepted


def test_v_ref_monotonic_and_capped():
    d = DecisionAgent()
    refs = []
    t = 0.0
    for _ in range(10):
        p = d.consider(0.80, t)
        if p.accepted:
            d.commit(p, t)
            refs.append(p.new_v_ref)
        t += 2.5
    assert refs == sorted(refs)
    assert refs[-1] == pytest.approx(1.05)
    # At max: further proposals rejected.
    assert d.consider(0.80, t + 10).reason == "reference_at_max"


def test_unusable_measurement_fail_closed():
    d = DecisionAgent()
    for bad in (None, float("nan"), float("inf"), -float("inf")):
        p = d.consider(bad, 0.0)
        assert not p.accepted
        assert p.blocked_by == "perception"


def test_commit_only_accepted_proposals():
    d = DecisionAgent()
    with pytest.raises(ValueError):
        d.commit(d.consider(0.93, 0.0), 0.0)


def test_config_validation():
    with pytest.raises(ValueError):
        DecisionAgent(DecisionConfig(action_threshold_pu=float("nan")))
    with pytest.raises(ValueError):
        DecisionAgent(DecisionConfig(increment_pu=0.0))
    with pytest.raises(ValueError):
        DecisionAgent(DecisionConfig(dwell_s=-1.0))
    with pytest.raises(ValueError):
        DecisionAgent(DecisionConfig(v_ref_min_pu=1.05, v_ref_max_pu=1.00))


def test_initial_v_ref_out_of_range_rejected():
    with pytest.raises(ValueError):
        DecisionAgent(v_ref=1.5)
