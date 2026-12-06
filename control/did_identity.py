"""Decentralized identifier (DID) binding for grid devices (research track).

Lightweight DID document + verifiable-credential structure inspired by
QuanFraud's DID/AnonCreds identity layer (Majumder et al., IEEE TSC 2026).
Devices are bound to DIDs before their telemetry is scored; the DID is
recorded alongside each safety-gate command so every control action is
traceable to an enrolled identity.

SAFETY / CLAIMS NOTE
--------------------
Simulation-only: no blockchain, no AnonCreds VDR, no real DID method
(``did:grid`` is a local method prefix). Deterministic HMAC-based "proofs"
stand in for digital signatures. This is an identity-governance sketch,
not a production identity system. See docs/quantum_track.md.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from typing import Any

from .protocol import hmac_hex

DID_METHOD = "grid"
DID_PREFIX = f"did:{DID_METHOD}"


def _sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _did(device_id: str) -> str:
    return f"{DID_PREFIX}:{device_id}"


@dataclass(frozen=True)
class VerificationMethod:
    id: str
    controller: str
    type: str = "Ed25519VerificationKey2020"
    public_key_hex: str = ""


@dataclass(frozen=True)
class DIDDocument:
    """A DID document: binds a did:grid identifier to verification methods."""

    id: str
    controller: str
    created: float
    verification_method: tuple[VerificationMethod, ...] = ()
    service: tuple[dict[str, Any], ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "controller": self.controller,
            "created": self.created,
            "verification_method": [
                {
                    "id": vm.id,
                    "controller": vm.controller,
                    "type": vm.type,
                    "public_key_hex": vm.public_key_hex,
                }
                for vm in self.verification_method
            ],
            "service": list(self.service),
        }

    @classmethod
    def for_device(
        cls,
        device_id: str,
        bus: int,
        public_key_hex: str,
        created: float | None = None,
    ) -> DIDDocument:
        did = _did(device_id)
        now = created if created is not None else time.time()
        return cls(
            id=did,
            controller=did,
            created=now,
            verification_method=(
                VerificationMethod(
                    id=f"{did}#key-1",
                    controller=did,
                    public_key_hex=public_key_hex,
                ),
            ),
            service=(
                {
                    "id": f"{did}#bus-binding",
                    "type": "GridDeviceBinding",
                    "serviceEndpoint": {
                        "device_id": device_id,
                        "bus": bus,
                        "method": DID_METHOD,
                    },
                },
            ),
        )


@dataclass(frozen=True)
class VerifiableCredential:
    """A verifiable credential binding a subject to claims (simulation-only)."""

    context: tuple[str, ...]
    id: str
    type: tuple[str, ...]
    issuer: str
    issuance_date: float
    expiration_date: float | None
    credential_subject: dict[str, Any]
    proof: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "@context": list(self.context),
            "id": self.id,
            "type": list(self.type),
            "issuer": self.issuer,
            "issuanceDate": self.issuance_date,
            "expirationDate": self.expiration_date,
            "credentialSubject": self.credential_subject,
            "proof": self.proof,
        }


def _proof_value(key: bytes, message: bytes) -> str:
    """Deterministic simulation-only 'signature' (HMAC stands in for Ed25519)."""
    return hmac_hex(key, message)


def issue_device_credential(
    device_id: str,
    bus: int,
    issuer_did: str,
    key: bytes,
    valid_for_s: float = 30 * 86400.0,
    now: float | None = None,
) -> tuple[DIDDocument, VerifiableCredential]:
    """Issue a verifiable credential binding a device DID to its grid role.

    Returns (DIDDocument, VerifiableCredential). The credential's
    ``credentialSubject`` asserts the device's bus assignment; the proof
    binds it to the issuer DID.
    """
    now = now if now is not None else time.time()
    did = _did(device_id)
    public_key_hex = _sha256_hex(f"{did}-{bus}".encode())  # simulation-only key

    doc = DIDDocument.for_device(device_id, bus, public_key_hex, created=now)

    vc_id = f"{did}/credential/{int(now * 1000)}"
    subject = {
        "id": did,
        "device_id": device_id,
        "bus": bus,
        "role": "grid-device",
        "method": DID_METHOD,
    }
    credential_raw = json.dumps(
        {
            "id": vc_id,
            "issuer": issuer_did,
            "credentialSubject": subject,
            "issuanceDate": now,
            "expirationDate": now + valid_for_s,
        },
        sort_keys=True,
    ).encode()
    proof = {
        "type": "Ed25519Signature2020",  # simulation-only label
        "created": now,
        "verificationMethod": f"{did}#key-1",
        "proofValue": _proof_value(key, credential_raw),
    }

    vc = VerifiableCredential(
        context=("https://www.w3.org/2018/credentials/v1",),
        id=vc_id,
        type=("VerifiableCredential", "GridDeviceCredential"),
        issuer=issuer_did,
        issuance_date=now,
        expiration_date=now + valid_for_s,
        credential_subject=subject,
        proof=proof,
    )
    return doc, vc


def verify_credential(
    vc: VerifiableCredential, key: bytes, now: float | None = None
) -> tuple[bool, str]:
    """Verify a credential's proof and expiration (simulation-only)."""
    now = now if now is not None else time.time()
    if vc.expiration_date is not None and now > vc.expiration_date:
        return False, "credential_expired"

    subject = vc.credential_subject
    did = subject.get("id", "")
    expected_did_prefix = f"{DID_PREFIX}:"
    if not did.startswith(expected_did_prefix):
        return False, "malformed_subject_did"

    # Recompute the proof over the canonical credential payload (minus proof).
    payload = {
        "id": vc.id,
        "issuer": vc.issuer,
        "credentialSubject": vc.credential_subject,
        "issuanceDate": vc.issuance_date,
        "expirationDate": vc.expiration_date,
    }
    credential_raw = json.dumps(payload, sort_keys=True).encode()
    expected_proof = _proof_value(key, credential_raw)
    if vc.proof.get("proofValue") != expected_proof:
        return False, "proof_invalid"

    return True, "ok"


def bind_command_to_did(
    command: dict[str, Any], device_id: str, bus: int, key: bytes
) -> dict[str, Any]:
    """Add DID binding fields to a safety-gate command (simulation-only).

    The command carries the device DID and a credential proof so the gate can
    attest that the command originated from an enrolled device identity.
    """
    did = _did(device_id)
    public_key_hex = _sha256_hex(f"{did}-{bus}".encode())
    binding_raw = json.dumps(
        {
            "device_id": device_id,
            "bus": bus,
            "did": did,
            "public_key_hex": public_key_hex,
        },
        sort_keys=True,
    ).encode()
    bound = dict(command)
    bound["did"] = did
    bound["did_method"] = DID_METHOD
    bound["did_proof"] = _proof_value(key, binding_raw)
    return bound


def verify_command_did_binding(command: dict[str, Any], key: bytes) -> tuple[bool, str]:
    """Verify the DID binding on a command (simulation-only)."""
    did = command.get("did")
    device_id = command.get("device_id")
    bus = command.get("bus")
    did_proof = command.get("did_proof")
    if not did or not device_id or bus is None or not did_proof:
        return False, "missing_did_binding"
    expected_did = _did(str(device_id))
    if did != expected_did:
        return False, "did_device_mismatch"
    public_key_hex = _sha256_hex(f"{did}-{int(bus)}".encode())
    binding_raw = json.dumps(
        {
            "device_id": str(device_id),
            "bus": int(bus),
            "did": did,
            "public_key_hex": public_key_hex,
        },
        sort_keys=True,
    ).encode()
    expected_proof = _proof_value(key, binding_raw)
    if did_proof != expected_proof:
        return False, "did_proof_invalid"
    return True, "ok"
