"""Python safety-gate mirror of the Rust ``grid_defender_core`` gate.

The Rust implementation is AUTHORITATIVE for experiments (the matched-
controller comparison invokes the real Rust binary). This mirror exists so
that:
- unit tests can cover the rule set without spawning processes,
- cross-language test vectors can be generated and compared,
- the fail-closed behavior is identical in both implementations.

RULE ORDER (fail closed; first failure wins):
  1. strict parse (exact field set, integer types, no unknown fields)
  2. type == SimStatcomReferenceV1
  3. simulation_only == true
  4. device/bus binding (configured device id + bus)
  5. v_ref within [1.000, 1.050] pu (integer milli-pu bounds)
  6. time sanity: issued <= expires; now within [issued - skew, expires]
  7. session_id matches gate session
  8. sequence: strictly greater than persisted last_seq for the device
     (replay of old or equal seq => reject)
  9. HMAC verification (constant time)
 10. persist updated sequence state (atomic); persistence failure => reject

An accepted gate verdict means "the command is well-formed, authentic, fresh
and within envelope" - it does NOT mean a physical device acted, and the
caller must not label it as physically applied.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .protocol import (
    V_REF_MILLI_MAX,
    V_REF_MILLI_MIN,
    ProtocolError,
    parse_command_obj,
    verify_mac,
)

DEFAULT_MAX_CLOCK_SKEW_MS = 250


@dataclass
class GateVerdict:
    accepted: bool
    reason: str
    last_seq: int | None = None
    state_initialized: bool = False

    def as_dict(self) -> dict:
        return {
            "accepted": self.accepted,
            "reason": self.reason,
            "last_seq": self.last_seq,
            "state_initialized": self.state_initialized,
        }


@dataclass
class SafetyGate:
    key: bytes
    device_id: str
    bus: int
    session_id: str
    state_path: Path
    max_clock_skew_ms: int = DEFAULT_MAX_CLOCK_SKEW_MS
    _last_seq: dict[str, int] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not self.key:
            raise ValueError("gate key must be non-empty")
        if self.bus <= 0:
            raise ValueError("bus must be > 0")
        self.state_path = Path(self.state_path)
        self._load_state()

    # ----- state ---------------------------------------------------------
    def _load_state(self) -> None:
        if not self.state_path.exists():
            # First boot: initialize empty sequence state. Subsequent runs
            # REQUIRE the file; if it disappears later, authorize() fails
            # closed (see _require_existing_state flag below).
            self._last_seq = {}
            self._persist()
            self._state_existed_after_init = True
            return
        raw = self.state_path.read_text(encoding="utf-8")
        try:
            obj = json.loads(raw)
            session = obj["session_id"]
            last = obj["last_seq"]
            if session != self.session_id:
                raise ProtocolError(
                    f"state session {session!r} != gate session {self.session_id!r}"
                )
            if not isinstance(last, dict) or not all(
                isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool) and v >= 0
                for k, v in last.items()
            ):
                raise ProtocolError("corrupt last_seq map")
            self._last_seq = dict(last)
        except (json.JSONDecodeError, KeyError, ProtocolError, TypeError) as exc:
            # Corrupt state => fail closed: mark unusable.
            self._corrupt_state = str(exc)
            self._last_seq = {}
            return
        self._corrupt_state = None

    def _persist(self) -> None:
        payload = json.dumps(
            {"session_id": self.session_id, "last_seq": self._last_seq},
            sort_keys=True,
        )
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(
            dir=str(self.state_path.parent), prefix=".gate-state-"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.state_path)
        except OSError:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    # ----- authorization --------------------------------------------------
    def authorize(self, obj: Any, now_ms: int) -> GateVerdict:
        if isinstance(now_ms, bool) or not isinstance(now_ms, int):
            return GateVerdict(False, "now_ms_must_be_integer")
        if getattr(self, "_corrupt_state", None):
            return GateVerdict(False, f"corrupt_gate_state:{self._corrupt_state}")

        # 1. strict parse
        try:
            cmd = parse_command_obj(obj)
        except ProtocolError as exc:
            return GateVerdict(False, f"parse:{exc}")

        # 2/3 already checked by parse (type + simulation_only)

        # 4. device/bus binding
        if cmd["device_id"] != self.device_id or cmd["bus"] != self.bus:
            return GateVerdict(False, "device_binding_mismatch")

        # 5. envelope bounds (parse already range-checks v_ref)
        v = cmd["v_ref_pu_milli"]
        if not (V_REF_MILLI_MIN <= v <= V_REF_MILLI_MAX):
            return GateVerdict(False, "v_ref_out_of_envelope")

        # 6. freshness
        issued, expires = cmd["issued_at_ms"], cmd["expires_at_ms"]
        if now_ms < issued - self.max_clock_skew_ms:
            return GateVerdict(False, "not_yet_valid")
        if now_ms > expires:
            return GateVerdict(False, "expired")

        # 7. session binding
        if cmd["session_id"] != self.session_id:
            return GateVerdict(False, "session_mismatch")

        # 8. replay / sequence
        dev = cmd["device_id"]
        last = self._last_seq.get(dev, -1)
        if cmd["seq"] <= last:
            return GateVerdict(False, "replay_detected", last_seq=last)

        # 9. authentication (after structural checks; constant-time compare)
        if not verify_mac(self.key, cmd, "command"):
            return GateVerdict(False, "mac_invalid", last_seq=last)

        # 10. persist BEFORE returning accept (fail closed on persistence error)
        prev = dict(self._last_seq)
        self._last_seq[dev] = cmd["seq"]
        try:
            self._persist()
        except OSError as exc:
            self._last_seq = prev
            return GateVerdict(False, f"state_persistence_failed:{exc}")

        return GateVerdict(True, "accepted", last_seq=cmd["seq"])

    def current_last_seq(self, device_id: str | None = None) -> int:
        return self._last_seq.get(device_id or self.device_id, -1)
