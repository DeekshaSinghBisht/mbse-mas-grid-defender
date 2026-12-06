#!/usr/bin/env python3
"""Tests for quantum-secured satellite command gate (space application)."""

from __future__ import annotations

import time

from control.satellite_command_gate import (
    CommandType,
    SatelliteCommand,
    SatelliteCommandGate,
    build_command,
)


def test_build_command():
    """Command builder produces a valid SatelliteCommand."""
    cmd = build_command(
        cmd_id=1,
        cmd_type=CommandType.ORBIT_MANEUVER,
        satellite_id="SAT-01",
        parameter_1=100,
        ttl_seconds=3600,
    )
    assert cmd.cmd_id == 1
    assert cmd.cmd_type == CommandType.ORBIT_MANEUVER
    assert cmd.satellite_id == "SAT-01"
    assert cmd.parameter_1 == 100
    assert cmd.ttl_seconds == 3600
    assert len(cmd.nonce) == 8
    assert cmd.timestamp <= int(time.time()) + 1  # approximately now


def test_command_serialize_roundtrip():
    """Serialized command can be deserialized back to same fields."""
    cmd = build_command(
        cmd_id=42,
        cmd_type=CommandType.FIRMWARE_UPDATE,
        satellite_id="CUBESAT-XYZ",
        parameter_1=1,
        parameter_2=2,
        parameter_3=3,
        parameter_4=4,
        ttl_seconds=7200,
        priority=2,
    )
    data = cmd.serialize()
    parsed = SatelliteCommand.from_serialized(data)
    assert parsed.cmd_id == cmd.cmd_id
    assert parsed.cmd_type == cmd.cmd_type
    assert parsed.satellite_id == cmd.satellite_id
    assert parsed.timestamp == cmd.timestamp
    assert parsed.nonce == cmd.nonce
    assert parsed.parameter_1 == cmd.parameter_1
    assert parsed.parameter_2 == cmd.parameter_2
    assert parsed.parameter_3 == cmd.parameter_3
    assert parsed.parameter_4 == cmd.parameter_4
    assert parsed.ttl_seconds == cmd.ttl_seconds
    assert parsed.priority == cmd.priority


def test_authorize_ml_dsa_accept():
    """Valid ML-DSA signature authorizes command."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    cmd = build_command(
        cmd_id=1,
        cmd_type=CommandType.SAFE_MODE,
        satellite_id="SAT-01",
    )
    mldsa_sig, hmac_tag = gate.sign_command(cmd)
    result = gate.authorize_command(cmd, mldsa_sig, hmac_tag)
    assert result.authorized is True
    assert result.method == "ML-DSA-44"


def test_authorize_hmac_only_accept():
    """HMAC-only authorization works when ML-DSA key is absent."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=None,
        mldsa_private_key=None,
    )
    cmd = build_command(
        cmd_id=2,
        cmd_type=CommandType.TELEMETRY_REQUEST,
        satellite_id="SAT-02",
    )
    mldsa_sig, hmac_tag = gate.sign_command(cmd)
    result = gate.authorize_command(cmd, None, hmac_tag)
    assert result.authorized is True
    assert result.method == "HMAC"


def test_authorize_rejects_no_valid_sig():
    """Command with no valid signature/MAC is rejected."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    cmd = build_command(
        cmd_id=3,
        cmd_type=CommandType.REBOOT,
        satellite_id="SAT-03",
    )
    result = gate.authorize_command(cmd, None, None)
    assert result.authorized is False
    assert result.method == "REJECTED"


def test_authorize_rejects_replay():
    """Replaying the same nonce is rejected."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    cmd = build_command(
        cmd_id=4,
        cmd_type=CommandType.PAYLOAD_ON,
        satellite_id="SAT-04",
    )
    mldsa_sig, hmac_tag = gate.sign_command(cmd)
    r1 = gate.authorize_command(cmd, mldsa_sig, hmac_tag)
    assert r1.authorized is True
    r2 = gate.authorize_command(cmd, mldsa_sig, hmac_tag)
    assert r2.authorized is False
    assert r2.reason == "replay: nonce already used"


def test_authorize_rejects_expired():
    """Expired command is rejected."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    old_cmd = SatelliteCommand(
        cmd_id=5,
        cmd_type=CommandType.SAFE_MODE,
        satellite_id="SAT-05",
        timestamp=int(time.time()) - 7200,  # 2 hours ago
        nonce=b"\x01" * 8,
        parameter_1=0,
        parameter_2=0,
        parameter_3=0,
        parameter_4=0,
        ttl_seconds=3600,
        priority=1,
        reserved=0,
    )
    _, old_hmac = gate.sign_command(old_cmd)
    result = gate.authorize_command(old_cmd, None, old_hmac)
    assert result.authorized is False
    assert result.reason == "expired"


def test_get_stats():
    """Stats track authorized/rejected and method breakdown."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    cmd = build_command(cmd_id=6, cmd_type=CommandType.ATTITUDE_ADJUST, satellite_id="SAT-06")
    mldsa_sig, hmac_tag = gate.sign_command(cmd)
    gate.authorize_command(cmd, mldsa_sig, hmac_tag)

    # Rejected: no sig
    bad_cmd = build_command(cmd_id=7, cmd_type=CommandType.REBOOT, satellite_id="SAT-07")
    gate.authorize_command(bad_cmd, None, None)

    stats = gate.get_stats()
    assert stats["total"] == 2
    assert stats["authorized"] == 1
    assert stats["rejected"] == 1
    assert stats["mldsa"] == 1
    assert stats["hmac"] == 0


def test_quantum_advantage_not_claimed():
    """No quantum advantage claim in any result."""
    gate = SatelliteCommandGate(
        hmac_key=b"k" * 32,
        mldsa_public_key=b"pk" * 16,
        mldsa_private_key=b"sk" * 16,
    )
    cmd = build_command(cmd_id=8, cmd_type=CommandType.PAYLOAD_OFF, satellite_id="SAT-08")
    mldsa_sig, _ = gate.sign_command(cmd)
    result = gate.authorize_command(cmd, mldsa_sig, None)
    # method field is either ML-DSA-44 or HMAC — never "quantum advantage"
    assert result.method in ("ML-DSA-44", "HMAC")
