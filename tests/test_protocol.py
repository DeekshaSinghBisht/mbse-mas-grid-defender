"""Protocol tests: canonicalization, domain separation, sign/verify, strictness."""

import json

import pytest

from control.protocol import (
    ACK_FIELDS,
    COMMAND_FIELDS,
    ProtocolError,
    canonical_ack_bytes,
    canonical_command_bytes,
    command_digest,
    hmac_hex,
    parse_command_obj,
    sign_ack,
    sign_command,
    verify_mac,
)

KEY = bytes.fromhex(
    "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"
)


def _cmd(**over):
    c = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": 3,
        "session_id": "sess-1",
        "action_id": "act-1",
        "simulation_only": True,
    }
    c.update(over)
    return c


def _ack(**over):
    a = {
        "type": "SimStatcomAckV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "action_id": "act-1",
        "command_seq": 3,
        "target_pu_milli": 1030,
        "ack_time_ms": 10500,
        "accepted": True,
        "failure_code": None,
        "simulation_only": True,
    }
    a.update(over)
    return a


def test_sign_and_verify_roundtrip():
    signed = sign_command(KEY, _cmd())
    assert verify_mac(KEY, signed, "command")


def test_tampered_field_fails_verify():
    signed = sign_command(KEY, _cmd())
    signed["v_ref_pu_milli"] = 1040
    assert not verify_mac(KEY, signed, "command")


def test_wrong_key_fails():
    signed = sign_command(KEY, _cmd())
    assert not verify_mac(b"other-key", signed, "command")


def test_domain_separation_command_vs_ack():
    cmd = sign_command(KEY, _cmd())
    ack = sign_ack(KEY, _ack())
    assert not verify_mac(KEY, cmd, "ack")
    assert not verify_mac(KEY, ack, "command")
    # Even with identical seq/target the MACs differ.
    assert cmd["mac"] != ack["mac"]


def test_field_set_strictness():
    signed = sign_command(KEY, _cmd())
    extra = dict(signed)
    extra["extra"] = 1
    with pytest.raises(ProtocolError):
        canonical_command_bytes(extra)
    missing = dict(signed)
    del missing["seq"]
    with pytest.raises(ProtocolError):
        canonical_command_bytes(missing)


def test_integer_only_and_bounds():
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(v_ref_pu_milli=1.03))  # float
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(v_ref_pu_milli=True))   # bool
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(v_ref_pu_milli=1060))   # out of envelope
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(v_ref_pu_milli=999))
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(bus=0))
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(expires_at_ms=9999))     # expires < issued
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(simulation_only=False))
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(type="SomethingElse"))


def test_empty_or_long_strings_rejected():
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(device_id=""))
    with pytest.raises(ProtocolError):
        canonical_command_bytes(_cmd(action_id="x" * 200))


def test_parse_command_obj_strict():
    signed = sign_command(KEY, _cmd())
    parsed = parse_command_obj(json.loads(json.dumps(signed)))
    assert parsed["seq"] == 3
    with pytest.raises(ProtocolError):
        parse_command_obj(json.loads(json.dumps({**signed, "v_ref_pu_milli": 1030.0})))
    with pytest.raises(ProtocolError):
        parse_command_obj(["not", "an", "object"])


def test_command_digest_changes_with_content():
    a = command_digest(sign_command(KEY, _cmd()))
    b = command_digest(sign_command(KEY, _cmd(seq=4)))
    assert a != b
    assert len(a) == 64


def test_ack_strictness_and_canonical():
    signed = sign_ack(KEY, _ack())
    assert verify_mac(KEY, signed, "ack")
    with pytest.raises(ProtocolError):
        canonical_ack_bytes({k: v for k, v in signed.items() if k != "mac"} | {"mac": signed["mac"], "zz": 1})
    # failure_code "" and None canonicalize identically ("none").
    a1 = canonical_ack_bytes(_ack(failure_code=None))
    a2 = canonical_ack_bytes(_ack(failure_code=""))
    assert a1 == a2
    # But a real failure code changes the message.
    a3 = canonical_ack_bytes(_ack(failure_code="device_failed", accepted=False))
    assert a1 != a3


def test_mac_hex_is_lowercase_sha256():
    signed = sign_command(KEY, _cmd())
    mac = signed["mac"]
    assert len(mac) == 64
    assert mac == mac.lower()
    assert all(c in "0123456789abcdef" for c in mac)
    assert mac == hmac_hex(KEY, canonical_command_bytes({k: v for k, v in signed.items() if k != "mac"}))


def test_field_constants_match():
    assert "mac" in COMMAND_FIELDS and "mac" in ACK_FIELDS
    assert len(COMMAND_FIELDS) == 11
    assert len(ACK_FIELDS) == 11
