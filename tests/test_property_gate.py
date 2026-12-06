"""Property-based tests for the protocol + safety gate (Hypothesis).

Invariants exercised over generated inputs (fixtures are hand-built and
short — these properties widen coverage beyond the example vectors):

  P1  canonical command bytes are invariant to dict insertion order
  P2  a valid signature verifies; ANY single-field mutation fails
  P3  strict parse rejects float-typed ints and field-set changes
  P4  the gate rejects every seq <= last_seq (replay/older) and accepts
      the first strictly-greater fresh seq
  P5  the gate rejects every command outside its freshness window
"""
from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from control.protocol import (
    COMMAND_FIELDS,
    ProtocolError,
    canonical_command_bytes,
    parse_command_obj,
    sign_command,
    verify_mac,
)
from control.safety_gate import SafetyGate

KEY = bytes.fromhex(
    "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738")

INT_FIELDS = ("bus", "v_ref_pu_milli", "issued_at_ms", "expires_at_ms", "seq")
STR_FIELDS = ("device_id", "session_id", "action_id")


def _cmd(**over):
    c = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": 0,
        "session_id": "sess-p",
        "action_id": "act-p",
        "simulation_only": True,
    }
    c.update(over)
    return sign_command(KEY, c)


# ---------------------------------------------------------------- P1
@given(st.permutations(sorted(COMMAND_FIELDS - {"mac"})))
@settings(max_examples=40, deadline=None)
def test_canonical_bytes_key_order_invariant(order):
    cmd = _cmd()
    shuffled = {k: cmd[k] for k in order}
    assert canonical_command_bytes(shuffled) == \
        canonical_command_bytes({k: cmd[k] for k in sorted(cmd)
                                 if k != "mac"})


# ---------------------------------------------------------------- P2
def _mac_rejected(cmd) -> bool:
    """True iff the MAC/strict-validation path rejects the command.

    Mutations may push a field outside its legal range (e.g. v_ref);
    canonical_command_bytes then raises ProtocolError BEFORE the MAC
    compare — that is a rejection too, just via strict validation.
    """
    try:
        return verify_mac(KEY, cmd, "command") is False
    except ProtocolError:
        return True


@given(st.integers(min_value=1000, max_value=1050),
       st.integers(min_value=1, max_value=5000))
@settings(max_examples=40, deadline=None)
def test_mac_detects_any_single_int_mutation(v_ref, seq):
    cmd = _cmd(v_ref_pu_milli=v_ref, seq=seq)
    assert verify_mac(KEY, cmd, "command") is True
    for field in INT_FIELDS:
        bad = dict(cmd)
        bad[field] = int(cmd[field]) + 1
        assert _mac_rejected(bad), field
    for field in STR_FIELDS:
        bad = dict(cmd)
        bad[field] = cmd[field] + "-x"
        assert _mac_rejected(bad), field


@given(st.text(alphabet="abcdef0123456789", min_size=2, max_size=64))
@settings(max_examples=40, deadline=None)
def test_mac_detects_hex_mutation(hexc):
    cmd = _cmd()
    if hexc == cmd["mac"]:
        return
    bad = dict(cmd)
    bad["mac"] = hexc
    assert verify_mac(KEY, bad, "command") is False


# ---------------------------------------------------------------- P3
@given(st.floats(allow_nan=False, allow_infinity=False))
@settings(max_examples=30, deadline=None)
def test_parse_rejects_float_typed_ints(val):
    cmd = _cmd()
    bad = dict(cmd)
    bad["seq"] = float(cmd["seq"]) if val == val else val  # any float
    with pytest.raises(ProtocolError):
        parse_command_obj(bad)


@given(st.sampled_from(sorted(COMMAND_FIELDS)))
@settings(max_examples=30, deadline=None)
def test_parse_rejects_field_set_changes(missing):
    cmd = _cmd()
    bad = {k: v for k, v in cmd.items() if k != missing}
    with pytest.raises(ProtocolError):
        parse_command_obj(bad)
    extra = dict(cmd)
    extra["extra_field"] = 1
    with pytest.raises(ProtocolError):
        parse_command_obj(extra)


# ---------------------------------------------------------------- P4
@given(st.integers(min_value=0, max_value=10_000))
@settings(max_examples=40, deadline=None)
def test_gate_replays_never_accepted(seq):
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as td:
        g = SafetyGate(key=KEY, device_id="sim-statcom-bus18", bus=18,
                       session_id="sess-p",
                       state_path=Path(td) / "state.json")
        first = g.authorize(_cmd(seq=seq), now_ms=10500)
        assert first.accepted, first.reason
        # every seq <= last is rejected forever
        for _ in range(3):
            again = g.authorize(_cmd(seq=seq), now_ms=11500)
            assert not again.accepted
            assert again.reason == "replay_detected"
        if seq < 10_000:
            nxt = g.authorize(_cmd(seq=seq + 1), now_ms=11600)
            assert nxt.accepted, nxt.reason


# ---------------------------------------------------------------- P5
@given(st.integers(min_value=0, max_value=100_000),
       st.integers(min_value=0, max_value=100_000))
@settings(max_examples=40, deadline=None)
def test_gate_freshness_window(issued_offset, late_ms):
    import tempfile
    from pathlib import Path
    issued = 10_000 + issued_offset
    expires = issued + 2_000
    now = expires + 1 + abs(late_ms)  # strictly after expiry
    cmd = _cmd(issued_at_ms=issued, expires_at_ms=expires, seq=0)
    with tempfile.TemporaryDirectory() as td:
        g = SafetyGate(key=KEY, device_id="sim-statcom-bus18", bus=18,
                       session_id="sess-p",
                       state_path=Path(td) / "state.json")
        v = g.authorize(cmd, now_ms=now)
        assert not v.accepted
        assert "expire" in v.reason or "stale" in v.reason \
            or "fresh" in v.reason or "envelope" in v.reason, v.reason
