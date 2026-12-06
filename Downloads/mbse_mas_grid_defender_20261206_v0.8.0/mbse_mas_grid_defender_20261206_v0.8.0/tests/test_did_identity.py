"""Tests for DID identity binding (control/did_identity.py).

Research-track tool-validation tests. Simulation-only DID documents and
verifiable credentials; no blockchain, no AnonCreds VDR.
"""

import pytest

from control.did_identity import (  # noqa: E402
    DIDDocument,
    VerifiableCredential,
    bind_command_to_did,
    issue_device_credential,
    verify_command_did_binding,
    verify_credential,
)


def test_did_document_for_device():
    doc = DIDDocument.for_device("sim-statcom-bus18", 18, "abc123")
    assert doc.id == "did:grid:sim-statcom-bus18"
    assert doc.controller == doc.id
    assert len(doc.verification_method) == 1
    assert doc.verification_method[0].public_key_hex == "abc123"
    assert doc.service[0]["type"] == "GridDeviceBinding"
    assert doc.service[0]["serviceEndpoint"]["bus"] == 18
    d = doc.to_dict()
    assert d["id"] == doc.id


def test_issue_and_verify_credential():
    key = b"test-key-0123456789abcdef"
    doc, vc = issue_device_credential("sim-statcom-bus18", 18, "did:grid:issuer", key)
    ok, reason = verify_credential(vc, key)
    assert ok is True, reason
    assert reason == "ok"
    assert vc.credential_subject["device_id"] == "sim-statcom-bus18"
    assert vc.credential_subject["bus"] == 18


def test_verify_credential_rejects_wrong_key():
    key1 = b"key-one-0123456789abcdef"
    key2 = b"key-two-0123456789abcdef"
    _, vc = issue_device_credential("sim-statcom-bus18", 18, "did:grid:issuer", key1)
    ok, reason = verify_credential(vc, key2)
    assert ok is False
    assert reason == "proof_invalid"


def test_verify_credential_rejects_expired():
    key = b"test-key-0123456789abcdef"
    _, vc = issue_device_credential(
        "sim-statcom-bus18", 18, "did:grid:issuer", key, valid_for_s=0.0, now=1000.0
    )
    ok, reason = verify_credential(vc, key, now=2000.0)
    assert ok is False
    assert reason == "credential_expired"


def test_bind_and_verify_command_did():
    key = b"test-key-0123456789abcdef"
    cmd = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": 1,
        "session_id": "sess-A",
        "action_id": "act-1",
        "simulation_only": True,
    }
    bound = bind_command_to_did(cmd, "sim-statcom-bus18", 18, key)
    assert bound["did"] == "did:grid:sim-statcom-bus18"
    assert bound["did_method"] == "grid"
    assert "did_proof" in bound
    ok, reason = verify_command_did_binding(bound, key)
    assert ok is True, reason


def test_verify_command_did_rejects_tampered():
    key = b"test-key-0123456789abcdef"
    cmd = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": 1,
        "session_id": "sess-A",
        "action_id": "act-1",
        "simulation_only": True,
        "did": "did:grid:sim-statcom-bus18",
        "did_method": "grid",
        "did_proof": "deadbeef",
    }
    ok, reason = verify_command_did_binding(cmd, key)
    assert ok is False
    assert reason == "did_proof_invalid"
