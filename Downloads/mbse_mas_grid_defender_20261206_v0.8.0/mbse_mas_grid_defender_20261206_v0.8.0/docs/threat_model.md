# Threat Model — MBSE MAS Grid Defender v0.8.0

**Status:** research prototype, simulation only. Not a production security assessment.

## Scope

**In scope:**
- IEEE 33-bus distribution feeder simulation (bus 18 STATCOM)
- Multi-agent system: perception, decision, actuation
- Rust safety gate for command authorization (HMAC + ML-DSA)
- QML DDoS detector on network flow features
- QAOA STATCOM dispatch vs classical droop
- GHZ-θ quantum state verification (channel integrity attestation)
- DID identity binding for grid devices
- Immutable hash-chained audit log
- Action journal with fail-closed state machine

**Out of scope:**
- Physical grid equipment (no real devices)
- Real quantum hardware (CPU simulation only)
- Blockchain / distributed ledger (local audit log only)
- Production key custody / HSM integration
- Field deployment on operational technology

## Assumptions

1. **Simulation fidelity:** The IEEE 33-bus model and SimulatedStatcom are illustrative, fictional parameters — not manufacturer data. Results do not transfer to physical grids.
2. **Trusted simulation host:** The machine running the simulation is trusted. No protection against host compromise.
3. **Quantum simulator trust:** PennyLane `default.qubit` is trusted to simulate quantum circuits correctly. No noise model beyond ideal simulation.
4. **Cryptographic primitives:** HMAC-SHA256 and ML-DSA (via dilithium-rs crate) are assumed correct implementations. No side-channel analysis.
5. **Data provenance:** CIC-IDS2017 labels derive from the testbed attack schedule — research benchmark, not production ground truth.
6. **Adversary knowledge:** The adversary knows the system architecture and code but not the HMAC key, ML-DSA keys, or journal internal state.

## Adversary Model

| Adversary | Capabilities | Goal | Mitigation |
|-----------|-------------|------|------------|
| **External network attacker** | Inject, eavesdrop, MITM on network flows | Evade DDoS detection; disrupt grid control | QML detector + HMAC authentication |
| **Compromised insider device** | Legitimate device, malicious actor | Issue unauthorized STATCOM commands | Device/bus binding + DID identity + replay protection |
| **Replay attacker** | Capture and re-transmit valid commands | Replay old voltage references | Sequence numbers + persist-before-accept |
| **Quantum-era attacker** | Future quantum computer breaks classical crypto | Forge signatures / break HMAC | ML-DSA (FIPS 204) post-quantum signatures |
| **Channel tamperer** | Modify quantum channel states | Evade detection / inject false readings | GHZ-θ quantum state verification |
| **Audit log tamperer** | Modify historical audit entries | Hide malicious actions | Immutable hash-chained audit log |
| **Model poisoning** | Corrupt training data | Degrade QML detector | Locked dev-only training; frozen threshold |

## Security Properties (Claimed)

| Property | Claim | Evidence |
|----------|-------|----------|
| Fail-closed authorization | Unauthorized commands rejected | Rust safety gate: 17 unit tests, all pass |
| Replay protection | Replayed commands rejected | Sequence state + persist-before-accept; tested |
| PQ signature verification | Invalid ML-DSA signatures rejected | 4 new Rust tests; dilithium-rs v0.4.1 |
| HMAC authentication | Forged HMAC rejected | Existing authentication.rs tests |
| Channel integrity attestation | GHZ-θ detects tampering | control/ghz_verifier.py; 6 tests |
| Identity binding | Commands bound to enrolled DID | control/did_identity.py; 6 tests |
| Audit tamper-evidence | Historical modifications detected | control/immutable_audit.py; 6 tests |
| No silent unscored runs | Missing gate binary → skip, not false actions | Test skip guard; 263→274 passing |

## Security Properties (NOT Claimed)

- Information-theoretic security (CPU simulation, not QKD)
- Physical grid security (simulation only)
- Side-channel resistance (no HSM, no constant-time ML-DSA)
- Distributed consensus fault tolerance (single-node journal)
- Real-world attack resilience (synthetic + CIC-IDS2017 benchmark only)
- Production key management (simulation-only keys)

## Threat Scenarios Analyzed

### T-1: Unauthorized STATCOM command
An external attacker sends a command to set v_ref outside [1.00, 1.05] pu.
**Result:** Rejected by voltage-reference envelope (step 5) before authentication.

### T-2: Replay of valid command
An attacker captures and re-sends a previously authorized command.
**Result:** Rejected by replay protection (step 8): seq must be strictly greater than last_seq.

### T-3: Quantum-forged signature
A future quantum attacker forges an ML-DSA signature.
**Result:** ML-DSA (FIPS 204) is designed to resist quantum attacks; HMAC provides defense-in-depth.

### T-4: Channel tampering
An attacker modifies quantum channel states between grid participants.
**Result:** GHZ-θ verification detects broken entanglement (parity mismatch or fidelity < tau).

### T-5: Audit log modification
An attacker modifies a historical journal entry to hide an action.
**Result:** Hash chain breaks; verify() returns false at the modified index.

### T-6: DID spoofing
An attacker issues commands with a forged device DID.
**Result:** verify_command_did_binding() checks did_proof against recomputed value.

## Residual Risks

1. **Simulation-to-reality gap:** All results are on simulated grid + synthetic/CIC-IDS2017 data. No claim of field performance.
2. **Key management:** HMAC and ML-DSA keys are simulation-only; no HSM or rotation.
3. **Single point of failure:** The journal and safety gate state are local files; no replication or fencing.
4. **Quantum simulator trust:** Results depend on PennyLane default.qubit correctness; no hardware validation.
5. **Label uncertainty:** CIC-IDS2017 labels derive from testbed schedule, not verified ground truth.

## Review

This threat model should be reviewed by a domain expert before any journal submission. It is a starting point, not a complete security assessment.
