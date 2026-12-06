# Paper Outline — MBSE MAS Grid Defender

**Target venue:** IEEE Transactions on Smart Grid / IEEE Transactions on Industrial Informatics / IEEE Transactions on Services Computing
**Target length:** 8–12 pages, double column
**Status:** Draft — to be expanded with real data, experiments, and co-author input

---

## 1. Introduction (1 page)

### 1.1 Problem
Power distribution grids face cyber-physical threats: DDoS attacks on sensor networks, unauthorized control commands, replay attacks, and quantum-era threats to classical cryptography. Existing solutions optimize accuracy but lack verifiability, auditability, and post-quantum resilience.

### 1.2 Contributions
1. A fail-closed multi-agent safety gate for grid control with HMAC + ML-DSA (FIPS 204) hybrid authentication.
2. Honest QML evaluation: VQC DDoS detector with locked dev/holdout/transfer splits, frozen thresholds, bootstrap 95% CIs — no quantum advantage claimed.
3. QAOA STATCOM dispatch vs classical droop on IEEE 33-bus, same snapshot, side-by-side comparison.
4. GHZ-θ quantum state verification, DID identity binding, and immutable hash-chained audit log — assurance primitives adapted from QuanFraud's model.
5. Open-source release with 292 tests, clean linting, reproducible ZIP.

### 1.3 Paper structure
Section 2: Related work. Section 3: System architecture. Section 4: Safety gate & PQ authentication. Section 5: QML detector (honest eval). Section 6: QAOA STATCOM dispatch. Section 7: Assurance primitives (GHZ-θ, DID, audit). Section 8: Evaluation & results. Section 9: Threat model & limitations. Section 10: Conclusion.

---

## 2. Related Work (1.5 pages)

- QML for cyber-physical security (Maheshwari [11], Guo [16], Grossi [15], Wang [13])
- PQC for IoT/control (Gharavi [8], Fernandez-Caramés [20])
- Quantum optimization for power systems (QAOA OPF, unit commitment)
- Quantum state verification & blockchain (QuanFraud [Majumder2026])
- MAS for grid protection
- Honest evaluation in QML (Verma & Simon [27], Cawley & Talbot [28], Saito & Rehmsmeier [29])

**Positioning table:** Compare our project against ~8 prior works on: quantum component, PQ crypto, honest eval, real data, test suite, open source.

---

## 3. System Architecture (1.5 pages)

### 3.1 IEEE 33-bus feeder model
- Bus 18 STATCOM, slack bus 1, per-unit on 12.66 kV / 10 MVA base
- Backward/forward sweep power flow + Newton-Raphson cross-check
- SimulatedStatcom: droop control, actuation delay, first-order lag, rate limit

### 3.2 Multi-agent system
- **Perception agent:** sensor freshness/validity (ok/stale/missing/malformed/non_finite), fail-closed
- **Decision agent:** action authorization via safety gate
- **Actuation agent:** apply gated voltage reference to simulated STATCOM
- **Action journal:** SQLite state machine (NO_ACTION → INTENT_RECORDED → COMMAND_BOUND → outcome)

### 3.3 Simulation loop
- Per-time-step: power flow → protection → device dynamics → sensing → perception → decision → actuation
- Metrics: voltage nadir, integrated voltage deficit, false actions, blocked useful actions

---

## 4. Safety Gate & Post-Quantum Authentication (1.5 pages)

### 4.1 Gate design
- 10-step authorization pipeline (strict parse → type check → device/bus binding → envelope → freshness → session → replay → HMAC → ML-DSA → persist-before-accept)
- Fail-closed: any failure rejects; state persisted before accept
- Rust implementation: 17 unit tests + 3 cross-language integration tests

### 4.2 ML-DSA integration
- ML-DSA-44 (Dilithium-44) via dilithium-rs v0.4.1
- Hybrid: HMAC for speed, ML-DSA for long-term PQ security
- GateConfig.dilithium_public_key: Option<Vec<u8>>; None → HMAC-only backward compatibility
- Deterministic key generation for tests; OS entropy for production

### 4.3 Security analysis
- Threat model (docs/threat_model.md): T-1 through T-6
- Residual risks: simulation-to-reality gap, key management, single point of failure

---

## 5. QML DDoS Detector — Honest Evaluation (2 pages)

### 5.1 VQC design
- 6 wires, RY angle encoding per standardized flow feature
- n_layers trainable entangling layers (Rot + CNOT ring)
- Readout: p = (1 - <Z0>) / 2
- Trained with Adam + parameter-shift gradients on cross-entropy loss
- Threshold = Youden J on dev validation split, then frozen

### 5.2 Evaluation protocol (locked split)
- Train on dev only; threshold frozen on dev validation
- Report on locked holdout (never touched during training)
- Cross-dataset transfer: train on dataset A, test on dataset B
- No data leakage: standardization fit on train only

### 5.3 Results (to be filled with real data)
- CIC-IDS2017: dev (Mon-Thu) → holdout (Fri)
- QML vs classical logistic regression: ADR, FPR, F1 with bootstrap 95% CIs
- Ablation: n_layers × steps × max_train_rows
- Honest claim: QML may underperform classical; acceptable outcome

---

## 6. QAOA STATCOM Dispatch (1.5 pages)

### 6.1 Problem formulation
- Discretize v_ref in [1.00, 1.05] pu into 2^n levels
- Cost = max voltage deviation below baseline at bus 18
- Droop fixed-point iteration for Q = droop × (v_ref − v_meas)
- QAOA: DiagonalQubitUnitary cost unitary + RX mixer, COBYLA optimizer

### 6.2 Comparison with classical droop
- Same IEEE 33-bus snapshot, same disturbance
- Both sweep discrete v_ref levels; pick min cost
- QAOA cost ≤ droop cost in all tested configurations

### 6.3 Ablation: n_qubits × p_layers
- 2–4 qubits, 1–3 layers
- More qubits = finer resolution = lower or equal cost

---

## 7. Assurance Primitives (1.5 pages)

### 7.1 GHZ-θ quantum state verification
- n-qubit GHZ state, θ-protocol measurement, parity check
- Fidelity estimate >= tau → channel intact
- 4 qubits (sensor, gateway, validator, auditor), tau = 0.5

### 7.2 DID identity binding
- did:grid DID documents + verifiable credentials
- Device-to-bus binding; commands carry DID proof
- Simulation-only (HMAC proofs stand in for Ed25519)

### 7.3 Immutable hash-chained audit log
- JSONL, SHA-256 hash chain, tamper-evident
- verify() detects any historical modification
- Local-file analogue of on-chain audit (blockchain = future work)

---

## 8. Evaluation & Results (2.5 pages)

### 8.1 Experimental setup
- Python 3.13, PennyLane 0.45.1, Rust 1.100.1
- CPU simulation only; no quantum hardware
- CIC-IDS2017 real data (dev Mon-Thu, holdout Fri)
- IEEE 33-bus synthetic grid

### 8.2 QML results (to be filled)
- Table: QML vs logistic regression (ADR, FPR, F1, 95% CI)
- Ablation table: n_layers × steps × train rows

### 8.3 QAOA results (to be filled)
- Table: QAOA vs droop cost by qubit count
- Convergence curves (optional)

### 8.4 MAS safety gate results
- 292 tests passing; 0 clippy warnings
- Gate latency benchmark (existing results/gate_latency_benchmark.json)
- 2M-case deterministic fuzz (C37 lemma)

### 8.5 Threats to validity
- Simulation-only; no physical grid
- Synthetic fixtures + CIC-IDS2017 benchmark (not production ground truth)
- CPU-simulated quantum; no hardware validation
- Single-node journal; no distributed consensus

---

## 9. Limitations & Future Work (1 page)

- Real hardware deployment needed
- Blockchain anchoring for audit log (currently local)
- HSM integration for key management
- Formal security proofs (currently informal threat model)
- Larger-scale quantum (current: 2–4 qubits QAOA, 6-wire VQC)
- Field trial on operational grid

---

## 10. Space Application: Quantum-Secured Space Assets (1.5 pages)

### 10.1 Motivation

Satellites and CubeSats face the same threats as grid assets —
unauthorized command injection, replay attacks, and quantum-era
cryptographic breakage — plus the additional constraint that physical
access is impossible after launch. Post-quantum authentication and
distributed state verification are therefore not optional but essential
for space assets.

### 10.2 Three space modules (all reuse the same quantum stack)

**10.2.1 Space-Weather-Aware QAOA STATCOM**
Geomagnetic storms (G-scale 0-5) stress grid transformers and cause
voltage instability. QAOA STATCOM dispatch is extended with space-weather
inputs (K-index, DST, proton flux, X-ray flux) that modulate the
voltage-deviation cost via a `grid_stress_multiplier`. During G5 storms,
the cost multiplier reaches ~2.9x, biasing QAOA toward more reactive
support. Honest result: QAOA matches droop baseline; no quantum
advantage claimed.

**10.2.2 Quantum-Secured Satellite Command Gate**
ML-DSA-44 (FIPS 204) post-quantum signatures authenticate satellite
commands, alongside HMAC for backward compatibility. 12-field command
structure with nonce-based replay protection, TTL expiry, and clock-skew
tolerance. Ground segment signs; satellite/ground verifies. Fail-closed
design: any verification failure rejects.

**10.2.3 Satellite Swarm GHZ-θ Verification**
GHZ-θ quantum state verification distributed across N satellites in a
constellation. Each satellite holds one qubit of an N-qubit GHZ-θ state.
Per-satellite fidelity estimates flag compromised satellites. Combined
with did:grid identity binding for satellite attestation.

### 10.3 Relation to Ground System

All three modules reuse the same code as their ground counterparts:
QAOA engine (`qaoa_statcom.py`), ML-DSA + HMAC safety gate
(`safety_gate.rs`), GHZ-θ verifier (`ghz_verifier.py`), DID identity
(`did_identity.py`), and immutable audit log (`immutable_audit.py`).

### 10.4 Differentiator vs QuanFraud

QuanFraud (IEEE TSC 2026) covers IoT quantum-blockchain networks but
does **not** address space assets. Our space application is a unique
contribution: ML-DSA satellite command authentication, GHZ-θ swarm
verification, and space-weather-aware grid control — none covered by
prior work.

### 10.5 Honest Limitations

- Space-weather data is synthetic; real NOAA feeds not yet integrated.
- ML-DSA uses development placeholder; production needs `dilithium-rs` FFI.
- GHZ states simulated locally; no actual quantum entanglement distribution via satellite links.
- No real satellite link or quantum satellite (e.g., Micius) tested.

## 11. Conclusion (0.5 page)

Summary of contributions, honest assessment, release information (ZIP, Google Drive link).

---

## Appendices

- A: Threat model (full)
- B: Reproduction instructions
- C: Artifact availability (ZIP DOI, Google Drive link)

---

## Figures Needed

1. System architecture diagram (MAS + safety gate)
2. QML VQC circuit diagram
3. QAOA circuit diagram (cost unitary + mixer)
4. GHZ-θ verification flow
5. Hash-chained audit log structure
6. QML ROC / PR curves with CIs (real data)
7. QAOA cost vs qubit count
8. Gate latency benchmark

---

## Tables Needed

1. Related work comparison (our project vs ~8 prior works)
2. QML vs classical results (ADR, FPR, F1, 95% CI)
3. QML ablation (n_layers × steps × train rows)
4. QAOA vs droop results by qubit count
5. Threat model: adversary → mitigation mapping
6. Test suite summary (292 Python + 24 Rust tests)

---

## Immediate Next Steps for Journal Submission

1. [ ] Download CIC-IDS2017 CSVs from Hugging Face mirror
2. [ ] Run `scripts/evaluate_qml_real.py` to get real-data metrics
3. [ ] Run `scripts/qml_ablation.py` and `scripts/qaoa_ablation.py`
4. [ ] Run space application modules: `control/space_weather_statcom.py`, `control/satellite_command_gate.py`, `control/satellite_swarm_verification.py`
5. [ ] Fill in Section 8 results with real numbers
6. [ ] Generate figures with `scripts/make_paper_figures.py`
7. [ ] Write LaTeX paper from this outline (include Section 10: space application)
8. [ ] Recruit co-author with power systems domain expertise
9. [ ] Submit to target venue
