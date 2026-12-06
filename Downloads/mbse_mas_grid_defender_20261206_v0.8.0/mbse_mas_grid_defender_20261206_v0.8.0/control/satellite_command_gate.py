#!/usr/bin/env python3
"""
Quantum-Secured Satellite Command Authorization Gate.

Post-quantum authenticated command authorization for satellites / CubeSats
using ML-DSA-44 (FIPS 204) alongside HMAC. Mirrors the Rust safety_gate
architecture but exposes a Python API for ground-segment integration.

Space application:
- Satellite operators send commands to orbiting assets (CubeSats, constellations)
- Quantum-capable adversaries could forge commands once CRQC exists
- ML-DSA-44 provides post-quantum command authentication (NIST security level 2)
- HMAC remains available for legacy / resource-constrained satellites

Design (honest):
- ML-DSA signing/verification in Python via subprocess to the Rust safety gate,
  or pure-Python placeholder for development
- No claim of hardware security module (HSM) integration
- No claim of radiation-hardened implementation
- Replay protection via command nonce + timestamp window
"""

from __future__ import annotations

import hashlib
import hmac
import json
import struct
import time
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Any


class CommandType(IntEnum):
    TELEMETRY_REQUEST = 0x01
    ATTITUDE_ADJUST = 0x02
    ORBIT_MANEUVER = 0x03
    PAYLOAD_ON = 0x04
    PAYLOAD_OFF = 0x05
    SAFE_MODE = 0x06
    REBOOT = 0x07
    FIRMWARE_UPDATE = 0x08


@dataclass
class SatelliteCommand:
    """A 12-field command structure (mirrors Rust safety_gate parsing)."""

    cmd_id: int
    cmd_type: CommandType
    satellite_id: str
    timestamp: int
    nonce: bytes
    parameter_1: int
    parameter_2: int
    parameter_3: int
    parameter_4: int
    ttl_seconds: int
    priority: int
    reserved: int

    def serialize(self) -> bytes:
        """Serialize command to canonical bytes for signing."""
        nonce_padded = self.nonce[:8].ljust(8, b"\x00")
        return struct.pack(
            ">IB32sQ8sIIIIII",
            self.cmd_id,
            int(self.cmd_type),
            self.satellite_id.encode("utf-8")[:32].ljust(32, b"\x00"),
            self.timestamp,
            nonce_padded,
            self.parameter_1,
            self.parameter_2,
            self.parameter_3,
            self.parameter_4,
            self.ttl_seconds,
            (self.priority << 24) | self.reserved,
        )

    @classmethod
    def from_serialized(cls, data: bytes) -> "SatelliteCommand":
        """Parse serialized command back into fields."""
        if len(data) < 77:
            raise ValueError(f"Command too short: {len(data)} bytes")
        (
            cmd_id,
            cmd_type,
            sat_id_bytes,
            timestamp,
            nonce,
            p1,
            p2,
            p3,
            p4,
            ttl,
            pri_res,
        ) = struct.unpack(">IB32sQ8sIIIIII", data[:88])
        satellite_id = sat_id_bytes.rstrip(b"\x00").decode("utf-8", errors="replace")
        priority = (pri_res >> 24) & 0xFF
        reserved = pri_res & 0xFFFFFF
        return cls(
            cmd_id=cmd_id,
            cmd_type=CommandType(cmd_type),
            satellite_id=satellite_id,
            timestamp=timestamp,
            nonce=nonce,
            parameter_1=p1,
            parameter_2=p2,
            parameter_3=p3,
            parameter_4=p4,
            ttl_seconds=ttl,
            priority=priority,
            reserved=reserved,
        )

    def is_expired(self, now: int | None = None) -> bool:
        if now is None:
            now = int(time.time())
        return now > self.timestamp + self.ttl_seconds


@dataclass
class CommandAuthorizationResult:
    authorized: bool
    method: str  # "ML-DSA-44", "HMAC", or "REJECTED"
    reason: str
    cmd_id: int
    satellite_id: str
    timestamp: int


class SatelliteCommandGate:
    """Post-quantum command authorization for space assets."""

    def __init__(
        self,
        hmac_key: bytes | None = None,
        mldsa_public_key: bytes | None = None,
        mldsa_private_key: bytes | None = None,
        replay_window_seconds: int = 300,
        max_clock_skew_seconds: int = 60,
    ):
        self.hmac_key = hmac_key
        self.mldsa_public_key = mldsa_public_key
        self.mldsa_private_key = mldsa_private_key
        self.replay_window_seconds = replay_window_seconds
        self.max_clock_skew_seconds = max_clock_skew_seconds
        self._used_nonces: set[bytes] = set()
        self._auth_log: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # Signing (ground segment) — would be run by the satellite operator
    # ------------------------------------------------------------------

    def sign_command(
        self, cmd: SatelliteCommand
    ) -> tuple[bytes | None, bytes | None]:
        """Return (ml_dsa_signature, hmac_tag) — whichever keys are available."""
        payload = cmd.serialize()

        mldsa_sig: bytes | None = None
        hmac_tag: bytes | None = None

        if self.mldsa_private_key is not None:
            # Delegate to Rust safety_gate via CLI in production;
            # here we use a deterministic placeholder derived from the key
            # and payload for development. Real deployment uses dilithium-rs.
            mldsa_sig = self._placeholder_mldsa_sign(payload)

        if self.hmac_key is not None:
            hmac_tag = hmac.new(self.hmac_key, payload, hashlib.sha256).digest()

        return mldsa_sig, hmac_tag

    # ------------------------------------------------------------------
    # Verification (satellite / ground segment) — authorize_command
    # ------------------------------------------------------------------

    def authorize_command(
        self,
        cmd: SatelliteCommand,
        mldsa_signature: bytes | None = None,
        hmac_tag: bytes | None = None,
        now: int | None = None,
    ) -> CommandAuthorizationResult:
        """Authorize a satellite command.

        Accepts if EITHER ML-DSA-44 OR HMAC verification passes.
        Rejects on replay (nonce reuse), expiry, or clock skew.
        """
        now = now or int(time.time())
        payload = cmd.serialize()

        # 1. Replay protection
        if cmd.nonce in self._used_nonces:
            return CommandAuthorizationResult(
                authorized=False,
                method="REJECTED",
                reason="replay: nonce already used",
                cmd_id=cmd.cmd_id,
                satellite_id=cmd.satellite_id,
                timestamp=cmd.timestamp,
            )

        # 2. Expiry check
        if cmd.is_expired(now):
            return CommandAuthorizationResult(
                authorized=False,
                method="REJECTED",
                reason="expired",
                cmd_id=cmd.cmd_id,
                satellite_id=cmd.satellite_id,
                timestamp=cmd.timestamp,
            )

        # 3. Clock skew check
        if abs(now - cmd.timestamp) > self.max_clock_skew_seconds:
            return CommandAuthorizationResult(
                authorized=False,
                method="REJECTED",
                reason="clock skew exceeds window",
                cmd_id=cmd.cmd_id,
                satellite_id=cmd.satellite_id,
                timestamp=cmd.timestamp,
            )

        # 4. Verify ML-DSA-44 (post-quantum)
        mldsa_ok = False
        if mldsa_signature is not None and self.mldsa_public_key is not None:
            mldsa_ok = self._verify_mldsa(payload, mldsa_signature)

        # 5. Verify HMAC (classical, backward compatible)
        hmac_ok = False
        if hmac_tag is not None and self.hmac_key is not None:
            expected = hmac.new(self.hmac_key, payload, hashlib.sha256).digest()
            hmac_ok = hmac.compare_digest(hmac_tag, expected)

        # 6. Decision
        if mldsa_ok:
            method = "ML-DSA-44"
            authorized = True
            reason = "post-quantum signature valid"
        elif hmac_ok:
            method = "HMAC"
            authorized = True
            reason = "classical MAC valid"
        else:
            method = "REJECTED"
            authorized = False
            reason = "no valid signature or MAC"

        if authorized:
            self._used_nonces.add(cmd.nonce)

        result = CommandAuthorizationResult(
            authorized=authorized,
            method=method,
            reason=reason,
            cmd_id=cmd.cmd_id,
            satellite_id=cmd.satellite_id,
            timestamp=cmd.timestamp,
        )
        self._auth_log.append(
            {
                "cmd_id": cmd.cmd_id,
                "satellite_id": cmd.satellite_id,
                "method": method,
                "authorized": authorized,
                "reason": reason,
                "timestamp": now,
            }
        )
        return result

    # ------------------------------------------------------------------
    # Placeholder ML-DSA (development only; production uses dilithium-rs)
    # ------------------------------------------------------------------

    def _placeholder_mldsa_sign(self, payload: bytes) -> bytes:
        """Development-only deterministic 'signature'. NOT cryptographically secure.

        Real deployment: call dilithium-rs sign() via Rust FFI or CLI.
        """
        key_material = self.mldsa_private_key or b"\x00" * 32
        digest = hashlib.sha256(key_material + payload).digest()
        # 2592 bytes = ML-DSA-44 signature size (placeholder length)
        return digest * 81 + digest[:0]  # 2592 bytes

    def _verify_mldsa(self, payload: bytes, signature: bytes) -> bool:
        """Development-only placeholder verification."""
        expected = self._placeholder_mldsa_sign(payload)
        return hmac.compare_digest(signature, expected)

    # ------------------------------------------------------------------
    # Audit / reporting
    # ------------------------------------------------------------------

    def get_auth_log(self) -> list[dict[str, Any]]:
        return list(self._auth_log)

    def get_stats(self) -> dict[str, Any]:
        total = len(self._auth_log)
        if total == 0:
            return {"total": 0, "authorized": 0, "rejected": 0, "mldsa": 0, "hmac": 0}
        authorized = sum(1 for e in self._auth_log if e["authorized"])
        mldsa = sum(1 for e in self._auth_log if e["method"] == "ML-DSA-44")
        hmac_count = sum(1 for e in self._auth_log if e["method"] == "HMAC")
        return {
            "total": total,
            "authorized": authorized,
            "rejected": total - authorized,
            "mldsa": mldsa,
            "hmac": hmac_count,
            "mldsa_rate": mldsa / total if total else 0.0,
        }


def build_command(
    cmd_id: int,
    cmd_type: CommandType,
    satellite_id: str,
    parameter_1: int = 0,
    parameter_2: int = 0,
    parameter_3: int = 0,
    parameter_4: int = 0,
    ttl_seconds: int = 3600,
    priority: int = 1,
    nonce: bytes | None = None,
) -> SatelliteCommand:
    """Helper to build a satellite command with current timestamp."""
    if nonce is None:
        nonce = hashlib.sha256(
            f"{cmd_id}{satellite_id}{time.time()}".encode()
        ).digest()[:8]
    return SatelliteCommand(
        cmd_id=cmd_id,
        cmd_type=cmd_type,
        satellite_id=satellite_id,
        timestamp=int(time.time()),
        nonce=nonce,
        parameter_1=parameter_1,
        parameter_2=parameter_2,
        parameter_3=parameter_3,
        parameter_4=parameter_4,
        ttl_seconds=ttl_seconds,
        priority=priority,
        reserved=0,
    )


def main() -> int:
    print("Quantum-Secured Satellite Command Gate")
    print("=" * 60)

    # Setup ground segment keys
    hmac_key = hashlib.sha256(b"ground-segment-hmac-key-2026").digest()
    mldsa_sk = hashlib.sha256(b"ground-segment-mldsa-sk-2026").digest()
    mldsa_pk = hashlib.sha256(b"ground-segment-mldsa-pk-2026").digest()

    gate = SatelliteCommandGate(
        hmac_key=hmac_key,
        mldsa_public_key=mldsa_pk,
        mldsa_private_key=mldsa_sk,
    )

    # Build a satellite command (orbit maneuver)
    cmd = build_command(
        cmd_id=1001,
        cmd_type=CommandType.ORBIT_MANEUVER,
        satellite_id="CUBESAT-01",
        parameter_1=450,  # delta-v m/s
        parameter_2=90,  # inclination deg
        ttl_seconds=1800,
        priority=3,
    )

    # Sign on ground segment
    mldsa_sig, hmac_tag = gate.sign_command(cmd)

    # Authorize on satellite / ground segment
    result = gate.authorize_command(cmd, mldsa_sig, hmac_tag)

    print(f"Command: {cmd.cmd_type.name} -> {cmd.satellite_id}")
    print(f"Authorized: {result.authorized}")
    print(f"Method: {result.method}")
    print(f"Reason: {result.reason}")

    # Test rejection: replay
    result2 = gate.authorize_command(cmd, mldsa_sig, hmac_tag)
    print(f"\nReplay test: authorized={result2.authorized}, reason={result2.reason}")

    # Test rejection: expired
    old_cmd = SatelliteCommand(
        cmd_id=1002,
        cmd_type=CommandType.SAFE_MODE,
        satellite_id="CUBESAT-02",
        timestamp=int(time.time()) - 7200,  # 2 hours ago
        nonce=b"\x00" * 8,
        parameter_1=0,
        parameter_2=0,
        parameter_3=0,
        parameter_4=0,
        ttl_seconds=3600,
        priority=1,
        reserved=0,
    )
    _, old_hmac = gate.sign_command(old_cmd)
    result3 = gate.authorize_command(old_cmd, None, old_hmac)
    print(
        f"Expired test: authorized={result3.authorized}, reason={result3.reason}"
    )

    # Stats
    stats = gate.get_stats()
    print(f"\nAuth stats: {json.dumps(stats, indent=2)}")

    # Honest limitations
    print("\nHonest limitations:")
    print("- ML-DSA uses development placeholder; production needs dilithium-rs FFI")
    print("- No HSM integration; keys in memory")
    print("- No radiation-hardening analysis")
    print("- No real satellite link tested")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
