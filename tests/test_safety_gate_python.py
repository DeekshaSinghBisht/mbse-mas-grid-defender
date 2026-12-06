"""Python safety-gate mirror tests: envelope, replay, session, corrupt state."""

import json

import pytest

from control.protocol import sign_command
from control.safety_gate import SafetyGate

KEY = bytes.fromhex(
    "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"
)


def _cmd(seq=0, **over):
    c = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": seq,
        "session_id": "sess-g",
        "action_id": f"act-{seq}",
        "simulation_only": True,
    }
    c.update(over)
    return sign_command(KEY, c)


def _gate(tmp_path, session="sess-g"):
    return SafetyGate(
        key=KEY, device_id="sim-statcom-bus18", bus=18, session_id=session,
        state_path=tmp_path / "state.json",
    )


def test_accept_then_replay_rejected(tmp_path):
    g = _gate(tmp_path)
    v = g.authorize(_cmd(0), now_ms=10500)
    assert v.accepted, v.reason
    assert v.last_seq == 0
    # replay same seq
    v2 = g.authorize(_cmd(0), now_ms=10600)
    assert not v2.accepted and v2.reason == "replay_detected"
    # older seq
    v3 = g.authorize(_cmd(0), now_ms=10700)
    assert not v3.accepted
    # next seq
    v4 = g.authorize(_cmd(1), now_ms=10800)
    assert v4.accepted, v4.reason


def test_state_persists_across_instances(tmp_path):
    g1 = _gate(tmp_path)
    assert g1.authorize(_cmd(5), now_ms=10500).accepted
    g2 = _gate(tmp_path)  # fresh instance, same state file
    assert not g2.authorize(_cmd(5), now_ms=10600).accepted
    assert g2.authorize(_cmd(6), now_ms=10600).accepted


def test_corrupt_state_fails_closed(tmp_path):
    (tmp_path / "state.json").write_text("{corrupt")
    g = _gate(tmp_path)
    v = g.authorize(_cmd(0), now_ms=10500)
    assert not v.accepted
    assert "corrupt_gate_state" in v.reason


def test_mac_checked_and_rejection_is_fail_closed(tmp_path):
    g = _gate(tmp_path)
    c = _cmd(3)
    c["mac"] = "00" * 32
    v = g.authorize(c, now_ms=10500)
    assert not v.accepted and v.reason == "mac_invalid"
    # state must not advance on rejection
    assert g.current_last_seq() == -1
    assert g.authorize(_cmd(3), now_ms=10500).accepted  # still usable


def test_freshness_rules(tmp_path):
    g = _gate(tmp_path)
    assert g.authorize(_cmd(0), now_ms=5000).reason == "not_yet_valid"
    assert g.authorize(_cmd(1), now_ms=99000).reason == "expired"
    # within skew before issued is allowed
    assert g.authorize(_cmd(2), now_ms=9900).accepted


def test_session_mismatch(tmp_path):
    g = _gate(tmp_path, session="sess-A")
    c = _cmd(0, session_id="sess-B")
    v = g.authorize(c, now_ms=10500)
    assert not v.accepted and v.reason == "session_mismatch"


def test_device_binding_mismatch(tmp_path):
    g = _gate(tmp_path)
    c = _cmd(0, device_id="other-device")
    v = g.authorize(c, now_ms=10500)
    assert not v.accepted and v.reason == "device_binding_mismatch"


def test_envelope_and_type_checks(tmp_path):
    g = _gate(tmp_path)
    # Tamper a valid command to an out-of-envelope target: envelope is checked
    # before the MAC, so the verdict is v_ref_out_of_envelope regardless.
    c = _cmd(0)
    c["v_ref_pu_milli"] = 1060
    assert g.authorize(c, now_ms=10500).reason == "v_ref_out_of_envelope"
    # Wrong type: parse rejects before anything else.
    bad = _cmd(1)
    bad["type"] = "Other"
    v = g.authorize(bad, now_ms=10500)
    assert not v.accepted and v.reason.startswith("parse:")


def test_strict_json_types(tmp_path):
    g = _gate(tmp_path)
    c = _cmd(0)
    c["v_ref_pu_milli"] = 1030.0  # float
    assert g.authorize(c, now_ms=10500).reason.startswith("parse:")
    c2 = _cmd(1)
    c2["simulation_only"] = "yes"
    assert g.authorize(c2, now_ms=10500).reason.startswith("parse:")
    c3 = _cmd(2)
    c3["unknown"] = 1
    assert g.authorize(c3, now_ms=10500).reason.startswith("parse:")


def test_now_must_be_integer(tmp_path):
    g = _gate(tmp_path)
    assert g.authorize(_cmd(0), now_ms=10500.5).reason == "now_ms_must_be_integer"


def test_state_session_mismatch_fails_closed(tmp_path):
    # Pre-seed state with a different session.
    (tmp_path / "state.json").write_text(json.dumps(
        {"session_id": "other-session", "last_seq": {}}
    ))
    g = _gate(tmp_path, session="sess-g")
    v = g.authorize(_cmd(0), now_ms=10500)
    assert not v.accepted
    assert "corrupt_gate_state" in v.reason or v.reason == "session_mismatch"


def test_gate_requires_key(tmp_path):
    with pytest.raises(ValueError):
        SafetyGate(key=b"", device_id="d", bus=18, session_id="s",
                   state_path=tmp_path / "x.json")
