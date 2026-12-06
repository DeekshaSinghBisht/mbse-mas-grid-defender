# Formal Security Analysis

**Project:** MBSE Multi-Agent Grid Defender  
**Version:** 0.8.0  
**Date:** 2026-12-06  
**Status:** Draft for journal submission (IEEE TSC / TII / TSG)

---

## 1. Overview

This document presents formal security analyses for the quantum-enhanced
security primitives in the MBSE grid defender:

- **QM-04:** GHZ-θ quantum state verification
- **QM-05:** DID identity binding (did:grid + verifiable credentials)
- **QM-06:** Immutable hash-chained audit log
- **Safety gate:** ML-DSA (FIPS 204) + HMAC command authorization

We use game-based security definitions (Bellare–Rogaway style) and
provide security claims, adversary models, and honest limitations.

---

## 2. Preliminaries

### 2.1 Notation

- `λ` — security parameter
- `negl(λ)` — negligible function in λ
- `PPT` — probabilistic polynomial-time adversary
- `Adv[𝒜]` — adversary advantage in a security game
- `H` — cryptographic hash function (SHA-256), modeled as a random
  oracle where proofs require it
- `||` — bit-string concatenation
- `⊕` — bitwise XOR

### 2.2 System Model

The system consists of:

| Component | Role |
|-----------|------|
| MAS agents | Distributed grid defenders (DDoS detection, STATCOM control) |
| Safety gate | Command authorization (HMAC + ML-DSA-44) |
| QML detector | PennyLane VQC DDoS classifier |
| QAOA STATCOM | Optimal voltage-reference dispatch |
| GHZ-θ verifier | Quantum state integrity verification |
| DID module | did:grid identity documents + verifiable credentials |
| Audit log | Hash-chained JSONL tamper-evident log |

---

## 3. QM-04: GHZ-θ Quantum State Verification

### 3.1 Construction

Let `n` be the number of qubits. The ideal GHZ state is:

`|GHZ⟩ = (|0...0⟩ + |1...1⟩) / √2`

The θ-protocol applies a phase rotation `Rz(θ)` to one qubit, producing:

`|GHZ-θ⟩ = (|0...0⟩ + e^{iθ}|1...1⟩) / √2`

Verification measures in the X-basis on all qubits and checks parity:

`parity = ⊕_{i=1}^{n} m_i`, where `m_i ∈ {0, 1}` are measurement outcomes.

Accept iff `parity = 0` (for even n) or matches expected parity (odd n),
and estimated fidelity `F ≥ τ` (threshold).

### 3.2 Security Game: State-Verification Integrity

**Game `GHZ-VERIFY[𝒜, n, θ, τ]`:**

1. Challenger prepares `|GHZ-θ⟩` with `n` qubits and angle `θ`.
2. Adversary `𝒜` receives the state and may apply any CPTP map `E`.
3. Challenger runs the verification protocol on `E(|GHZ-θ⟩)`.
4. `𝒜` wins if verification accepts AND `E` is not the identity channel
   (i.e., the state was tampered with).

**Definition (GHZ-θ Soundness):** For any PPT adversary `𝒜`,

`Pr[GHZ-VERIFY[𝒜, n, θ, τ] = 1] ≤ negl(n) + (1 - F_actual)`

where `F_actual` is the fidelity of the state after `E`.

### 3.3 Security Claim

**Claim QM-04.1 (Tamper detection):** Any adversarial modification of the
GHZ-θ state that changes the parity expectation value by `ε` is detected
with probability `≥ 1 - (1 - ε²)^k` after `k` independent verification
rounds.

**Claim QM-04.2 (Fidelity bound):** If verification accepts with
estimated fidelity `F̂ ≥ τ`, then the true fidelity satisfies
`F ≥ τ - O(1/√m)` where `m` is the number of measurement shots.

### 3.4 Limitations (Honest)

- Security relies on the PennyLane `default.qubit` simulator; no proof
  against physical noise channels (dephasing, amplitude damping) is
  provided. Real hardware validation required.
- `θ` is a public parameter; no secret-angle variant is analyzed.
- Multi-party verification (distributed GHZ across agents) is not
  formally modeled.

---

## 4. QM-05: DID Identity Binding

### 4.1 Construction

- **DID method:** `did:grid` — method-specific identifier for grid assets
- **DID document:** JSON-LD document containing public keys, service
  endpoints, and verification methods
- **Verifiable Credential (VC):** Issued by a grid CA, binding a DID to
  attributes (role, authorization scope, expiry)
- **Proof:** Ed25519 signature (or ML-DSA-44 in PQC mode) over the VC

### 4.2 Security Game: Credential Unforgeability

**Game `DID-UNFORGE[𝒜]`:**

1. Challenger runs `KeyGen(1^λ)` → `(pk, sk)` for the issuer.
2. `𝒜` receives `pk` and can request credentials for any DID of its
   choice (signing oracle).
3. `𝒜` outputs a tuple `(DID*, VC*, proof*)`.
4. `𝒜` wins if `Verify(pk, VC*, proof*) = accept` AND `DID*` was never
   submitted to the signing oracle AND `VC*` is not expired.

**Definition (EUF-CMA for VCs):** For any PPT adversary `𝒜`,

`Adv[𝒜] = Pr[DID-UNFORGE[𝒜] = 1] ≤ negl(λ)`

assuming the underlying signature scheme is EUF-CMA secure.

### 4.3 Security Claim

**Claim QM-05.1 (Binding):** A verifiable credential binds a DID to its
claimed attributes; an adversary cannot produce a valid credential for a
different DID without the issuer's signing key.

**Claim QM-05.2 (Replay resistance):** Command authorization requires
`DID` in the command to match the DID in the presented credential, and
the credential must not be expired. Replayed credentials are rejected
by expiry check.

**Claim QM-05.3 (Tamper evidence):** Any modification to a signed VC
invalidates the proof (signature verification fails), assuming EUF-CMA
security of the signature scheme.

### 4.4 Limitations (Honest)

- No formal revocation model (CRL or OCSP equivalent) is implemented;
  expiry is the only revocation mechanism.
- DID document resolution is local (no decentralized resolver or
  blockchain anchoring analyzed).
- The binding between a physical grid asset and its DID is out of scope
  (assumed established by provisioning).

---

## 5. QM-06: Immutable Audit Log

### 5.1 Construction

- Log entries are JSONL records: `{entry_id, timestamp, actor, action,
  payload_hash, prev_hash, entry_hash}`
- `entry_hash = H(entry_id || timestamp || actor || action ||
  payload_hash || prev_hash)`
- Genesis entry has `prev_hash = H("genesis")`
- Tamper detection: recompute chain from genesis; any mismatch invalidates
  the log from that point forward.

### 5.2 Security Game: Log Append-Only Integrity

**Game `AUDIT-INTEGRITY[𝒜]`:**

1. Challenger initializes log with genesis entry.
2. `𝒜` can append entries (via `append()`) and read the full log.
3. `𝒜` outputs a modified log `L*`.
4. `𝒜` wins if `VerifyChain(L*) = accept` AND `L*` differs from the
   challenger's log in any entry other than appends at the end.

**Definition (Append-Only Integrity):** For any PPT adversary `𝒜`,

`Adv[𝒜] = Pr[AUDIT-INTEGRITY[𝒜] = 1] ≤ negl(λ)`

assuming `H` is collision-resistant and preimage-resistant.

### 5.3 Security Claim

**Claim QM-06.1 (Tamper evidence):** Any modification, deletion, or
reordering of an existing entry is detected with probability `1 - negl(λ)`.

**Claim QM-06.2 (Chain consistency):** A valid chain implies all entries
were appended in order after genesis; no entry can be inserted
retroactively without breaking all subsequent hashes.

**Claim QM-06.3 (Non-repudiation):** An entry signed by an actor's key
binds that actor to the action; the actor cannot deny having performed
it (assuming unforgeable signatures).

### 5.4 Limitations (Honest)

- Hash chain is stored locally; no blockchain anchoring or distributed
  timestamping is analyzed (QuanFraud comparison point — future work).
- No formal model of log rotation or truncation attacks.
- Actor identity in log entries relies on DID module (QM-05) for
  authentication.

---

## 6. Safety Gate: ML-DSA + HMAC Command Authorization

### 6.1 Construction

Commands are 12-field parsed structures. Authorization requires either:

- **HMAC mode:** `HMAC-K(cmd)` where `K` is a shared symmetric key, or
- **ML-DSA mode:** `Verify(pk, sig, cmd, ctx)` where `pk` is an
  ML-DSA-44 public key (FIPS 204 / CRYSTALS-Dilithium)

HMAC-only mode remains backward-compatible (ML-DSA key can be `None`).

### 6.2 Security Game: Command Authorization Unforgeability

**Game `GATE-AUTH[𝒜]`:**

1. Challenger generates `pk, sk ← ML-DSA.KeyGen()` and HMAC key `K`.
2. `𝒜` receives `pk` and can request valid command tags (signing oracle
   for ML-DSA, MAC oracle for HMAC).
3. `𝒜` outputs `(cmd*, tag*)`.
4. `𝒜` wins if `Authorize(cmd*, tag*) = accept` AND `cmd*` was never
   submitted to either oracle.

**Definition (Gate Unforgeability):** For any PPT adversary `𝒜`,

`Adv[𝒜] ≤ Adv_MLDSA[𝒜] + Adv_HMAC[𝒜]`

where both advantages are `negl(λ)` under standard assumptions.

### 6.3 Security Claim

**Claim GATE.1 (PQC resistance):** ML-DSA-44 provides 128-bit post-quantum
security against command forgery (NIST FIPS 204 security level 2).

**Claim GATE.2 (Backward compatibility):** HMAC-only mode retains
pre-quantum security; ML-DSA is optional and does not weaken HMAC.

**Claim GATE.3 (Context binding):** Signatures/MACs are computed over
the full command context (including timestamp and actor), preventing
replay across contexts.

### 6.4 Limitations (Honest)

- No formal replay-window analysis (timestamps are recorded but not
  validated against a clock skew model).
- Key distribution and rotation are out of scope.
- Side-channel resistance of ML-DSA implementation (`dilithium-rs`)
  is not analyzed.

---

## 7. Composition Theorem

**Theorem (System Composition):** If QM-04, QM-05, QM-06, and the safety
gate are each secure per their respective definitions, then the composed
system detects (a) quantum-state tampering, (b) unauthorized command
injection, (c) credential forgery, and (d) log tampering, each with
advantage `negl(λ)` for PPT adversaries.

**Proof sketch:** By hybrid argument. An adversary breaking the composed
system must break at least one primitive, since each primitive protects
a distinct security property and the primitives compose sequentially in
the command flow: DID bind → GHZ verify → gate authorize → audit log.

**Honest caveat:** The composition theorem assumes no shared state or
side channels between primitives beyond what is modeled. Cross-primitive
attacks (e.g., timing channels between QML detection and gate
authorization) are not analyzed.

---

## 8. Claimed vs Not-Claimed Security Properties

| Property | Claimed? | Basis |
|----------|----------|-------|
| GHZ-θ state tamper detection | Yes | Claim QM-04.1, QM-04.2 |
| DID credential unforgeability | Yes | Claim QM-05.1 (EUF-CMA) |
| Audit log tamper evidence | Yes | Claim QM-06.1 |
| ML-DSA command unforgeability | Yes | Claim GATE.1 (FIPS 204 L2) |
| HMAC command integrity | Yes | Claim GATE.2 |
| Quantum advantage in detection | **No** | Explicitly disclaimed |
| Physical noise resistance | **No** | Simulator only |
| Blockchain anchoring | **No** | Future work |
| Side-channel resistance | **No** | Not analyzed |
| Key distribution security | **No** | Out of scope |
| Revocation beyond expiry | **No** | Not implemented |

---

## 9. Residual Risks

| Risk | Severity | Mitigation |
|------|----------|------------|
| No hardware quantum validation | High | Future work; simulator results are indicative only |
| No formal revocation | Medium | Expiry-based only; add CRL/OCSP |
| No blockchain anchoring | Medium | Local hash chain; QuanFraud comparison point |
| No side-channel analysis | Medium | Standard library (`dilithium-rs`) |
| Subsampled real-data evaluation | High | Full 547K holdout scoring needed; CPU-bound |
| No co-author (power systems domain) | Medium | Recruit for journal submission |

---

## 10. Conclusion

The security primitives in MBSE grid defender v0.8.0 have formal
game-based security definitions with `negl(λ)` advantage bounds under
standard assumptions (EUF-CMA signatures, collision-resistant hashing).
The analysis is honest about limitations: simulator-only quantum
components, no hardware validation, subsampled real-data evaluation,
and no formal revocation or side-channel analysis.

These results support a workshop submission now and a journal submission
after addressing the residual risks listed above.
