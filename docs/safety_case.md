# Safety Case (Simulation-Only)

**Status: ARGUMENT STRUCTURE ONLY — not an approved safety case.**
No independent assessor, manufacturer, utility, or standards body has
reviewed anything in this repository. HIL testing has NOT been performed.
This document states *what would be required* and *what the repository
currently provides* as evidence, with honest labeling.

## 1. Claim being argued (and its limits)

> **C0.** *Within the stated simulation model and assumptions*, the
> controller chain rejects forged, replayed, expired, out-of-envelope,
> session-mismatched, and corrupt-state commands; refuses to issue a new
> command while a previous action is unresolved; and reports actuation
> status honestly (never claiming physical effects from simulated acks).

C0 is a **software-behavior claim about this repository**. It is NOT a claim
about grid safety, equipment protection, or deployment readiness.

## 2. Argument structure

```
C0  Software-behavior claim (simulation only)
├── E1  Ordered fail-closed gate (10 rules) implemented TWICE
│       (Python mirror + Rust) with identical verdicts
│       └── tests/test_safety_gate_python.py
│           grid_defender_core/tests (unit)
│           grid_defender_core/tests/cross_language.rs
│           tests/test_cross_language.py (Python-signed → Rust binary)
├── E2  Persist-before-accept replay protection, fail-closed corrupt state
│       └── replay state tests (both languages), corrupt-state tests
├── E3  Domain-separated command/ack MACs; ack binding (action/seq/device/target)
│       └── test_protocol.py, test_journal.py (forged ack, wrong target/seq)
├── E4  Journal state machine blocks unresolved actions; explicit reconcile
│       └── test_journal.py (restart-after-intent/binding, uncertain outcome)
├── E5  Honest status semantics (delivery/physical = unknown; tool cannot
│       authorize) ── test_journal.py + inspect_action_journal.py
├── E6  Matched comparison (identical pre-fault traces, seeds, thresholds)
│       └── test_runner.py::test_matched_baseline_is_identical_across_variants
├── E7  Fail-closed experiment bookkeeping (unscored, null denominators,
│       hash-locked models, frozen features/thresholds)
│       └── test_data_tools.py, test_ddos_detector.py, test_fdia_detector.py
├── E8  Prerequisite checker + study-freeze verification tooling
│       └── check_reproduction_prerequisites.py, verify_study_freeze.py
└── E9  CI wiring (fmt, clippy -D warnings, cargo test --locked, pytest)
        └── .github/workflows/ci.yml
```

## 3. Evidence inventory (what exists in this repository)

| Evidence | Location | Strength | Honest limit |
|---|---|---|---|
| Unit tests (Python) | `tests/` (180 tests, see `results/pytest_output.txt`) | Direct assertions on invariants P1–P10 | Simulation only |
| Rust tests (locked deps) | `grid_defender_core` (20 tests) | Independent implementation | Same simulation assumptions |
| Cross-language vector battery | `tests/fixtures/gate_vectors.json` (12 vectors) + 3 Rust tests + Python-side test | Detects canonicalization drift | Vectors are test-authored, not from any external suite |
| End-to-end experiment matrix | `results/controller_comparison.*` (90 runs) | Reproducible, matched | Hand-built scenarios, NOT population evidence |
| Common-bias experiment | `results/common_bias_experiment.*` | Shows witness value + documented failure modes | Shared-bias failure is by construction |
| Locked detector path (synthetic) | `results/locked_holdout_fixture_report.json` | Proves tooling works (hash lock, nulls, unscored) | SYNTHETIC data — zero performance probative value |
| Split audit (synthetic) | `results/curator_split_audit_report.json` | Overlap/duplicate detection works | Does NOT prove real-data independence |
| Prerequisite checker | `results/reproduction_prerequisites.txt` | All required items present | Checks presence, not correctness of external inputs |

## 4. What is NOT provided (must be supplied by external parties)

1. **HIL testing** — no controller-hardware-in-the-loop evidence of any kind.
2. **Independent validation** — no third-party review of code, model, or docs.
3. **Manufacturer calibration** — STATCOM config is fictional
   (`config/hypothetical_statcom.json`); no vendor data, no parameter
   verification.
4. **Engineering approval** — no utility, operator, or PE sign-off.
5. **Standards compliance** — no IEC 61850-90-x, IEC 62443, NERC CIP, or
   SIL claim is made or evidenced.
6. **Real datasets** — no bundled external data; ToN-IoT historical result is
   **retired/unverifiable** (see `claims_and_evidence.md`); LOIC analysis is
   **tooling + docs only**, never claimed complete.
7. **Private curator tooling** — `curator_private_input.py` (private-network
   inputs) is NOT included in this release.
8. **Key management** — test HMAC key only; no provisioning story.
9. **Protection coordination study** — relay is idealized and unreviewed.
10. **Population-level conclusions** — selected scenarios are demonstrations,
    not statistical evidence.

## 5. Residual risk statements (simulation-relevant)

- **R1.** Shared bias across ALL three readings defeats corroboration and the
  FDIA detector (χ² on identical offsets is masked); observed false actions in
  `all_three_shared_bias`. Mitigation would need an independent channel
  (not implemented).
- **R2.** During `fault_with_cyber_alert`, gated variants block useful actions
  (fail-safe), incurring HIGHER voltage deficit than plain local control
  (measured: 0.5785 vs 0.4797 pu·s). Availability cost of the safety gate is
  a real design trade-off, quantified in results.
- **R3.** Missing/stale/bad witness makes 3-reading controllers block useful
  actions (measured `blocked_useful=8`), degrading toward protection-only
  behavior during faults.
- **R4.** Actuator failure produces repeated ack failures → journal
  `FAILED`/`OUTCOME_UNKNOWN`; recovery requires explicit human-style
  `reconcile()` (no automatic retry policy implemented).
- **R5.** The local SQLite journal does not survive adversarial local tamper
  or demonstrate power-loss atomicity (stated in status disclaimer).
- **R6.** Relay trip threshold (0.87 pu) can preempt STATCOM support in
  severe faults (observed trip at t≈3.5 s in severe scenarios); no
  coordination tuning was performed or validated.

## 6. Conditions for upgrading this case (what a human/external party must do)

| Step | Owner | Output needed |
|---|---|---|
| S1 | Independent reviewer | Code review + threat-model challenge report |
| S2 | Protection engineer | Reviewed relay model, coordination study, trip thresholds |
| S3 | Device vendor | Actual STATCOM data sheet; replace fictional config; calibrate |
| S4 | HIL lab | Controller-HIL campaign with recorded traces (separate report) |
| S5 | Data custodian | Real dataset(s) with ground truth, campaign metadata, hash-pinned freeze manifest |
| S6 | Assessor | Safety requirements doc → systematically derived evidence map (this repo provides only the software-evidence layer) |
| S7 | Security team | Key provisioning/rotation design; state-file integrity protection |

Until S1–S7 exist, every claim in this repository remains **simulation-only,
unreviewed, and non-compliant-by-omission** (no standards claim is made).

## 7. Composition lemma — gate monotonicity (claim C37)

**Lemma.** For any detector D and input x, let A_D(x) ∈ {accept,
reject} be D's verdict and G(x) ∈ {pass, reject} the safety gate's
verdict on the command D proposes. The gated system accepts iff
A_D(x) = accept ∧ G(x) = pass. Then:

1. **Monotonicity.** false_accept_gated ⊆ false_accept_ungated, hence
   FPR_gated ≤ FPR_ungated. Adding the gate can only remove false
   actions — for any detector, any data distribution.
2. **Attributability.** blocked_useful = {x : A_D = accept ∧ G =
   reject} is bounded by the named gate rules (device/bus binding,
   envelope [1000,1050] milli, freshness ±250 ms, session, seq > last,
   HMAC, persist-before-accept): every block is explainable by a
   specific rule with a machine-readable reason code.
3. **Liveness is NOT implied.** A gate that rejects everything has
   FPR_gated = 0. The counterweight is measured blocked-useful /
   rescue behavior (claims C30, C32; I-020) — the tradeoff is a
   registered result, not a hidden assumption.

**Proof (1).** Acceptance of a conjunction implies the gated accept
set is a subset of the ungated accept set; false accepts are members
of the accept set carrying a false label, and subsets inherit
inclusions. ∎ (2) follows from the gate's rule list being exhaustive
in `authorize_command` (each rejection returns exactly one rule's
reason). (3) is exhibited by the constant-reject gate. ∎

**Empirical instances (consistent, not proofs):** claim C30 (worst
false action 1.0 → 0.0 under the physics gate), claim C32 (liveness
rescued at every δ), gate model check P1–P7 (0 violations, exhaustive
over abstract classes), S1 campaign (all attack classes rejected,
valids accepted — `results/s1_networked_gate.json`).
