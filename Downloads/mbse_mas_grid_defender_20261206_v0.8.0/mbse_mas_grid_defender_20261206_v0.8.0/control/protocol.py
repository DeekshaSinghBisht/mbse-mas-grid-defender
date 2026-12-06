"""Command/acknowledgment wire protocol shared by Python and (mirrored in) Rust.

DESIGN NOTES
------------
- All numeric fields that are part of the signed payload are INTEGERS to make
  canonical serialization unambiguous across languages (no float-formatting
  ambiguity between Python and Rust).
- ``v_ref_pu_milli`` is the voltage reference in thousandths of pu
  (1000 = 1.000 pu, 1050 = 1.050 pu).
- Time fields are integer milliseconds of SIMULATION time (not wall clock).
- Domain separation: the HMAC message starts with
  ``griddefender/v1|<MessageType>|`` so a command MAC can never validate as
  an ack MAC (or vice versa), and future message types cannot collide.
- SECURITY CAVEAT: HMAC authenticates origin/integrity ONLY under the
  assumption the key is uncompromised. Signing a false sensor measurement
  does not make it true. Compromised keys authenticate malicious data.

This is a research prototype using a single shared test key. It is NOT a
production key-management design (no rotation, no per-device keys, no HSM).
"""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from typing import Any

COMMAND_TYPE = "SimStatcomReferenceV1"
ACK_TYPE = "SimStatcomAckV1"
DOMAIN_PREFIX = "griddefender/v1"

V_REF_MILLI_MIN = 1000
V_REF_MILLI_MAX = 1050

# Required fields per message type (exact set; unknown fields are rejected).
COMMAND_FIELDS = frozenset({
    "type", "device_id", "bus", "v_ref_pu_milli", "issued_at_ms", "expires_at_ms",
    "seq", "session_id", "action_id", "simulation_only", "mac",
})
ACK_FIELDS = frozenset({
    "type", "device_id", "bus", "action_id", "command_seq", "target_pu_milli",
    "ack_time_ms", "accepted", "failure_code", "simulation_only", "mac",
})


class ProtocolError(ValueError):
    """Malformed message."""


def _require_int(msg: Mapping[str, Any], name: str) -> int:
    v = msg.get(name)
    if isinstance(v, bool) or not isinstance(v, int):
        raise ProtocolError(f"{name} must be an integer, got {v!r}")
    return v


def _require_str(msg: Mapping[str, Any], name: str) -> str:
    v = msg.get(name)
    if not isinstance(v, str) or not v or len(v) > 128:
        raise ProtocolError(f"{name} must be a non-empty string (<=128), got {v!r}")
    return v


def canonical_command_bytes(cmd: Mapping[str, Any]) -> bytes:
    """Deterministic byte string for HMAC over a SimStatcomReferenceV1 command.

    The MAC covers the unsigned payload: all command fields except ``mac``.
    """
    unsigned = set(cmd.keys()) - {"mac"}
    expected = COMMAND_FIELDS - {"mac"}
    if unsigned != expected:
        raise ProtocolError(
            f"command field set mismatch: {sorted(unsigned ^ expected)}"
        )
    if cmd.get("type") != COMMAND_TYPE:
        raise ProtocolError(f"unexpected type {cmd.get('type')!r}")
    device_id = _require_str(cmd, "device_id")
    session_id = _require_str(cmd, "session_id")
    action_id = _require_str(cmd, "action_id")
    bus = _require_int(cmd, "bus")
    v = _require_int(cmd, "v_ref_pu_milli")
    issued = _require_int(cmd, "issued_at_ms")
    expires = _require_int(cmd, "expires_at_ms")
    seq = _require_int(cmd, "seq")
    if cmd.get("simulation_only") is not True:
        raise ProtocolError("simulation_only must be exactly true")
    if bus <= 0:
        raise ProtocolError("bus must be > 0")
    if not (V_REF_MILLI_MIN <= v <= V_REF_MILLI_MAX):
        raise ProtocolError(f"v_ref_pu_milli {v} outside [{V_REF_MILLI_MIN}, {V_REF_MILLI_MAX}]")
    if expires < issued:
        raise ProtocolError("expires_at_ms < issued_at_ms")
    if seq < 0:
        raise ProtocolError("seq must be >= 0")
    text = (
        f"{DOMAIN_PREFIX}|{COMMAND_TYPE}"
        f"|action={action_id}"
        f"|bus={bus}"
        f"|device={device_id}"
        f"|expires_at_ms={expires}"
        f"|issued_at_ms={issued}"
        f"|seq={seq}"
        f"|session={session_id}"
        f"|sim=true"
        f"|v_ref_pu_milli={v}"
    )
    return text.encode("utf-8")


def canonical_ack_bytes(ack: Mapping[str, Any]) -> bytes:
    """Deterministic byte string for HMAC over a SimStatcomAckV1 acknowledgment.

    The MAC covers the unsigned payload: all ack fields except ``mac``.
    """
    unsigned = set(ack.keys()) - {"mac"}
    expected = ACK_FIELDS - {"mac"}
    if unsigned != expected:
        raise ProtocolError(
            f"ack field set mismatch: {sorted(unsigned ^ expected)}"
        )
    if ack.get("type") != ACK_TYPE:
        raise ProtocolError(f"unexpected type {ack.get('type')!r}")
    device_id = _require_str(ack, "device_id")
    action_id = _require_str(ack, "action_id")
    failure_code = ack.get("failure_code")
    if failure_code is not None and not isinstance(failure_code, str):
        raise ProtocolError("failure_code must be a string or null")
    bus = _require_int(ack, "bus")
    seq = _require_int(ack, "command_seq")
    target = _require_int(ack, "target_pu_milli")
    t = _require_int(ack, "ack_time_ms")
    if ack.get("accepted") not in (True, False):
        raise ProtocolError("accepted must be boolean")
    if ack.get("simulation_only") is not True:
        raise ProtocolError("simulation_only must be exactly true")
    if bus <= 0 or seq < 0:
        raise ProtocolError("bus/seq out of range")
    if not (V_REF_MILLI_MIN <= target <= V_REF_MILLI_MAX):
        raise ProtocolError("target_pu_milli out of range")
    text = (
        f"{DOMAIN_PREFIX}|{ACK_TYPE}"
        f"|accepted={'true' if ack['accepted'] else 'false'}"
        f"|action={action_id}"
        f"|bus={bus}"
        f"|device={device_id}"
        f"|failure={failure_code or 'none'}"
        f"|seq={seq}"
        f"|sim=true"
        f"|target_pu_milli={target}"
        f"|t_ack={t}"
    )
    return text.encode("utf-8")


def hmac_hex(key: bytes, message: bytes) -> str:
    return hmac.new(key, message, hashlib.sha256).hexdigest()


def sign_command(key: bytes, cmd: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of cmd with a valid ``mac`` field."""
    body = dict(cmd)
    body.pop("mac", None)
    body["mac"] = hmac_hex(key, canonical_command_bytes(body))
    return body


def sign_ack(key: bytes, ack: dict[str, Any]) -> dict[str, Any]:
    body = dict(ack)
    body.pop("mac", None)
    body["mac"] = hmac_hex(key, canonical_ack_bytes(body))
    return body


def verify_mac(key: bytes, message: Mapping[str, Any], kind: str) -> bool:
    """Constant-time MAC verification for 'command' or 'ack' messages."""
    try:
        if kind == "command":
            expected = hmac_hex(key, canonical_command_bytes(message))
        elif kind == "ack":
            expected = hmac_hex(key, canonical_ack_bytes(message))
        else:
            raise ProtocolError(f"unknown kind {kind!r}")
    except ProtocolError:
        return False
    got = message.get("mac")
    if not isinstance(got, str):
        return False
    return hmac.compare_digest(expected, got)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def command_digest(cmd: Mapping[str, Any]) -> str:
    """Digest of the canonical signed command (binds action to exact bytes)."""
    return sha256_hex(canonical_command_bytes(cmd))


def parse_command_obj(obj: Any) -> dict[str, Any]:
    """Strict parse: must be a dict with exactly the command fields."""
    if not isinstance(obj, dict):
        raise ProtocolError("command must be a JSON object")
    if set(obj.keys()) != COMMAND_FIELDS:
        raise ProtocolError(
            f"command field set mismatch: {sorted(set(obj.keys()) ^ COMMAND_FIELDS)}"
        )
    # Force int-typed validation early (JSON floats like 1.0 must be rejected).
    for name in ("bus", "v_ref_pu_milli", "issued_at_ms", "expires_at_ms", "seq"):
        _require_int(obj, name)
    for name in ("device_id", "session_id", "action_id"):
        _require_str(obj, name)
    if obj["type"] != COMMAND_TYPE:
        raise ProtocolError("wrong message type")
    if obj["simulation_only"] is not True:
        raise ProtocolError("simulation_only must be true")
    if not isinstance(obj.get("mac"), str):
        raise ProtocolError("mac must be a string")
    return dict(obj)
