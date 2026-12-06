# Quantum track — pre-registered evaluation plan

Status: research track, simulation only. No quantum hardware is used.
All components are evaluated under the same locked protocol as the classical
baselines (dev-only training, frozen threshold, locked holdout +
cross-dataset transfer). Metrics from SYNTHETIC fixtures are tool-validation
only and are NOT evidence of detection/control performance on real traffic.

## Components

### 1. QML DDoS detector (`detection/qml_detector.py`)

A PennyLane variational quantum circuit (VQC) binary classifier on the six
frozen flow features:

- 6 wires, one `RY` angle encoding per standardized feature,
- `n_layers` trainable entangling layers (`Rot` + CNOT ring),
- Readout `p = (1 - <Z0>) / 2`,
- Trained with parameter-shift gradients + Adam on cross-entropy loss,
- Threshold = Youden J on a seeded validation split, then frozen.

File format: `QMLModel` JSON (`format_version=1`, kind `variational_quantum_circuit`),
same freeze/score/decide discipline as `detection.ddos_detector.FrozenModel`.

Training is CPU-simulated and slow (parameter-shift gradients scale as
params × rows × steps). Training rows are capped (default 200) and defaults
are small (n_layers=2, steps=20) so the pipeline stays usable in a sandbox.

Honest evaluation: locked split (train on dev only, threshold frozen on dev
validation, report on holdout), plus cross-dataset transfer (train on CICIDS
dev, test on a different dataset) with the same protocol as the classical
baseline. No data leakage: standardization fit on train only, threshold never
chosen at scoring time.

### 2. Post-quantum gate (`grid_defender_core/src/safety_gate.rs`)

ML-DSA (Dilithium) signatures alongside HMAC in the Rust safety gate.
HMAC authenticates intra-MAS control messages; ML-DSA provides PQ signatures
for gate commands / policy updates. Hybrid: HMAC for speed, ML-DSA for
long-term PQ security. Fallback to HMAC-only if the PQ crate is unavailable
(graceful degradation, not a security bypass).

### 3. QAOA STATCOM dispatch (`control/qaoa_statcom.py`)

QAOA (quantum approximate optimization algorithm) for optimal STATCOM
reactive-power dispatch on the IEEE 33-bus feeder, compared against
classical droop control. CPU-simulated PennyLane QAOA with a classical
droop baseline. Objective: minimize voltage deviation subject to STATCOM
capacity limits. Honest comparison: same network snapshot, same constraints,
classical droop as the baseline.

### 4. GHZ-θ quantum state verification (`control/ghz_verifier.py`)

PennyLane-simulated n-qubit GHZ state with θ-protocol measurement and
parity check, following QuanFraud's assurance-first model. A source
distributes |GHZ_n> to grid participants (sensor, gateway, validator,
auditor); each measures in a θ-rotated basis; the verifier checks the
parity condition and estimates GHZ fidelity. Channel is attested intact
when parity matches and fidelity >= tau (default 0.5). CPU-simulated;
no quantum hardware or QKD.

### 5. DID identity binding (`control/did_identity.py`)

Lightweight did:grid DID documents plus verifiable credentials that bind
grid devices to bus assignments. Simulation-only (no blockchain, no
AnonCreds VDR); HMAC-based proofs stand in for Ed25519 signatures.
Commands can carry DID binding proofs so the safety gate can attest that
a command originated from an enrolled device identity.

### 6. Immutable hash-chained audit log (`control/immutable_audit.py`)

Append-only JSONL audit log where every entry carries the SHA-256 hash of
the previous entry, forming a tamper-evident chain. Any modification to a
historical entry breaks the chain and is detected on verification. A
local-file analogue of QuanFraud's on-chain audit trail — same
tamper-evidence property, no blockchain required.

## Evaluation protocol (all three components)

1. Train/tune on dev split only.
2. Freeze all parameters/thresholds.
3. Report on locked holdout (never touched during training).
4. Cross-dataset transfer: model trained on dataset A, evaluated on dataset B
   (different source/year) — reported separately, clearly labelled as
   transfer, not as generalization.
5. All metrics include uncertainty where applicable; no cherry-picking.

## What is NOT claimed

- Quantum advantage over classical models. QML may underperform classical
  baselines; that is an acceptable outcome.
- Security against real quantum adversaries. ML-DSA integration is a
  research prototype, not a FIPS-validated implementation.
- Production readiness. All quantum components are research prototypes by
  design (project production readiness is 2/10 by design).

## Related

- `tests/test_qml_detector.py` — tool-validation tests (synthetic fixtures).
- `detection/qml_detector.py` — QML detector implementation.
- `grid_defender_core/src/safety_gate.rs` — Rust safety gate (HMAC + ML-DSA).
- `control/qaoa_statcom.py` — QAOA STATCOM dispatch.
- `control/ghz_verifier.py` — GHZ-θ quantum state verification.
- `control/did_identity.py` — DID identity binding + verifiable credentials.
- `control/immutable_audit.py` — immutable hash-chained audit log.
- `tests/test_ghz_verifier.py`, `tests/test_did_identity.py`, `tests/test_immutable_audit.py` — tool-validation tests.
- `docs/paper_abstract.md` — draft paper abstract.
- `ISSUES.md` — issue register (I-026 = quantum track).

## Statistical evaluation protocol (for journal submission)

To address the "synthetic-only" and "no statistical treatment" gaps, the
following protocol is required before any journal submission:

### QML real-data evaluation (`scripts/evaluate_qml_real.py`)
- Train QML VQC on CIC-IDS2017 dev (Mon-Thu), freeze threshold on dev val split
- Evaluate on real holdout (Friday) with bootstrap 95% CIs (ADR, FPR, F1)
- Compare against classical logistic regression baseline on same data
- Report honest comparison: QML may underperform classical

### QML ablation (`scripts/qml_ablation.py`)
- n_layers × steps × max_train_rows on synthetic fixtures
- Justifies default hyperparameters (n_layers=2, steps=20, max_train_rows=200)
- Training time vs detection quality trade-off

### QAOA ablation (`scripts/qaoa_ablation.py`)
- n_qubits × p_layers on IEEE 33-bus STATCOM dispatch
- QAOA cost vs classical droop cost, same snapshot
- Convergence and solution quality by circuit size

### Statistical reporting standard
- All metrics reported with 95% confidence intervals (bootstrap or t-CI)
- Effect sizes (Cohen's dz) for paired comparisons
- Wilcoxon signed-rank + Holm correction for multi-variant comparisons
- No population-level inference claimed (simulation variability only)
- All metrics labelled as tool-validation on benchmark data

## What is NOT claimed (updated)

- No real-world deployment evidence (simulation-only by design)
- No blockchain integration (local audit log; blockchain = future work)
- No formal security proofs (informal threat model in docs/threat_model.md)
- No hardware validation (CPU-simulated PennyLane only)
- Quantum advantage not claimed for any component
