# Issue Register

Open and closed issues for the MBSE MAS Grid Defender prototype.
Severity: **H**igh (blocks a claim or risks wrong results), **M**edium
(design debt / limitation), **L**ow (polish). Simulation-only project.

## Open

| ID | Sev | Title | Detail / what a fix requires |
|---|---|---|---|
| I-002 | ~~H~~ → M | No real dataset / holdout executed | **PARTIALLY RESOLVED 2026-12-04:** CIC-IDS2017 locked holdout executed (C15). Remaining: second benchmark for cross-dataset claims; per-flow onset times unavailable (not fabricated). |
| I-003 | H | ToN-IoT result retired/unverifiable | Original artifacts/provenance unavailable; cannot be un-retired from this repo. Only original analysts could supply them. |
| I-004 | M | Cyber-alert fail-safety costs availability | Gated variants add +0.0988 pu·s deficit on `fault_with_cyber_alert` (by design). Fix would require a graded response policy (e.g. restricted envelope under alert) — a safety-policy decision needing review. |
| I-005 | M | Missing/stale/bad witness blocks 8 useful actions | 3-reading controllers degrade to protection-only during witness dropout. Possible mitigation: fall back to 2-reading mode with explicit flag — requires policy review. |
| I-006 | M | Actuator-failure recovery is manual only | Journal blocks until explicit `reconcile()`; no automatic retry/backoff policy implemented (deliberate: silent retries are unsafe). Needs a reviewed recovery policy. |
| I-007 | M | Gate sequence state is a plain local JSON file | No integrity protection (HMAC/atomic rename/fsync guarantees tested only for corruption-fail-closed). Fix: signed state + write-ahead pattern + threat-model update. |
| I-008 | M | Relay model idealized & unreviewed | Coordination with STATCOM not studied (trip can preempt support at 0.87 pu). Requires protection engineer review (safety_case S2). |
| I-009 | M | Test HMAC key public in source | Fine for fixtures; zero production value. Requires key provisioning design (safety_case S7) — out of scope for simulation release. |
| I-010 | L | CI not executed on GitHub | Workflow written (`.github/workflows/ci.yml`) but never run remotely; local equivalents (fmt/clippy/cargo test/pytest) were executed here. Fix: push and observe first run. |
| I-011 | L | Rust measurements use debug build | Performance numbers (if ever quoted) need `--release` build + benchmark. |
| I-012 | L | Private curator tooling excluded | `curator_private_input.py` not in release (by design). The private path cannot be exercised end-to-end from this repo alone. |
| I-014 | L | Journal crash window narrowed, not eliminated | Intent-before-dispatch ordering minimizes the unrecorded-action window; a crash *between* gate acceptance and intent write is still theoretically possible in the runner's ordering — would need journaling inside the gate acceptance path (design change). |

| I-015 | M | Real-holdout FPR 0.2185 at frozen Youden threshold | ~7,881 false alerts/h on the documented window — unusable for deployment. Threshold is frozen (protocol); a reviewed deployment threshold (cost-sensitive) is future work. Context 2026-12-04: calibration (ECE 0.312) and the baseline comparison (RF FPR 0.0051 on the same split) show the FPR is largely model+threshold specific; a reviewed decision remains required. **ADDRESSED 2026-12-05 (Tier-2 #7):** split-conformal dev-only threshold α=0.01 → 0.777959 with finite-sample guarantee (P ≤ α under exchangeability); locked-holdout verification FPR 0.0108 [0.0104, 0.0112] (meets=False, drift KS D=0.026 caveat) at ADR 0.0721, 389 false alerts/h (`results/conformal_threshold.{json,md}`) — a reviewable candidate; promotion still a governance act; the honest ADR/FPR tradeoff of the frozen model is now explicit. **GOVERNANCE DECISION 2026-12-05:** no promotion (memo `docs/governance_memo_i015.md`): frozen Youden stays reference; conformal 0.777959 registered as low-FPR candidate with re-entry conditions (second benchmark, drift monitoring, operational ADR accept/reject, re-run after any model change). Issue stays open — default FPR still 0.2185. **CONDITION 2 EXECUTED 2026-12-05 (claim C34):** drift monitoring plan (`docs/drift_monitoring_plan.md`) + monitor (`scripts/monitor_drift.py`, KS OK/WARN/FAIL, smoke-checked) delivered; production cadence is an ops action. Remaining: ops accept/reject of the ADR≈0.07 candidate (condition 3). **DECISION SIGNED 2026-12-05 (memo §5, owner approval recorded):** frozen Youden KEPT as default; conformal 0.777959 REGISTERED as low-FPR mode (activation per memo trigger); retraining commissioned as backlog fix. Issue stays OPEN — default FPR still 0.2185 until retraining lands. **ADDENDUM 2026-12-05 (memo §5b):** second in-domain remedy registered — RF operating model (FPR 0.0051) approved via I-019 §6a; issue stays open for transfer-capable retraining. |
| I-017 | L | 31,999 exact feature-vector coincidences across real splits | **QUANTIFIED 2026-12-04:** label-disagreement subset = 107 cross-split tuples + 70 within-holdout conflict tuples = 102,332 holdout rows (18.7%); sensitivity bounds ADR ∈ [0.8292, 0.9354], FPR ∈ [0.2074, 0.4020]; only 620/63,051 baseline FPs are ambiguity-set rows (`results/label_ambiguity_report.{json,md}`). Expected for quantized flow stats; mitigation (split redesign or richer features) still open. |
| I-018 | L | Statistical trials use σ=0.005 (vs 0.001 baseline) | Chosen to elicit decision-level variance; both noise levels documented. Deficit cells can be degenerate at low σ (reported honestly as point-CIs). |
| I-019 | M | Frozen logistic underperforms supervised baselines on the same split | Post-hoc comparison (`results/baseline_comparison.{json,md}`): RF ADR 0.9943 / FPR 0.0051, MLP 0.9775 / 0.0087 vs frozen 0.8877 / 0.2185. Frozen model stays the governed reference; promoting a stronger model is a governance act (model card + threshold review), not a code change. **GOVERNANCE DECISION 2026-12-05:** no promotion (memo `docs/governance_memo_i019.md`): candidate slate recorded (1. RF, 2. MLP) with re-entry conditions — cross-dataset validation (I-016), ambiguity re-check (I-017), calibration report, model card + reviewed threshold procedure, human sign-off. Issue stays open. **CONDITION 1 EXECUTED 2026-12-05 (claim C33):** RF and MLP trained on 2017 dev only, thresholds frozen on dev, locked-scored on CSE-CIC-IDS2018 — BOTH FAIL to transfer (RF ADR 0.0001/FPR 0.0662; MLP ADR 0.0027/FPR 0.0852; logistic reproduced exactly). The promotion gate stays closed: no candidate satisfies the conditions; a transferable detector needs new training data/approach. **CONDITIONS 2–4 STATUS 2026-12-05:** ambiguity re-check (I-017) and calibration report exist as artifacts (must be re-run for any promoted model); model card + reviewed-threshold procedure DRAFTED at `docs/model_card.md` (claim C34) pending signature; only human sign-off remains — and no candidate currently satisfies condition 1. **DECISION SIGNED 2026-12-05 (memo §6, owner approval recorded):** RF REJECTED, MLP REJECTED, I-019 KEEP OPEN, claims explicitly single-benchmark, revisit via new data/approach (C35 lead) + all conditions. Nothing promoted. **AMENDMENT SIGNED 2026-12-05 (memo §6a):** RF APPROVED for CIC-IDS2017 in-domain use only (FPR 0.0051/ADR 0.9943, conditions re-run — claim C36); transfer rejection + MLP rejection STAND; I-019 stays open for transfer. — **2018 OUTCOME (2026-12-06, pre-registered single read EXECUTED):** bar NOT met (selected T4 ADR 0.000000 @ FPR 0.000094, AUC 0.8438); `promotion: not_performed`; negative-transfer record extended (C38; `results/transfer_v2_2018.{json,md}`; sha a5f4a1c2689e0aa6…).
| I-020 | M | k-of-n quorum defeated by value-BLENDING Byzantine witnesses | Tier-2 #9 (`results/byzantine_quorum.{json,md}`): the classical safety boundary f ≥ t holds only for ADVERSARIES ISOLATED outside the tolerance. A Byzantine witness placing its value inside tolerance, just below threshold, forms mixed windows: safety violated iff f ≥ ⌊0.3127·t⌋+1 — ONE blending witness breaks t=3. **ADDRESSED 2026-12-05 (claim C30):** physics-gated witness implemented (`scripts/evaluate_quorum_physics_gate.py`): at the device operating point the gate admits only means ≥ 0.920228 while action needs mean < 0.91 → empty intersection; 294-cell sim worst false action 1.0000 → 0.0000, liveness unchanged. Residual (why still open): margin condition must be monitored under load changes, and the no-device operating point has no physics channel. **CONDITION 2 (drift monitoring plan) EXECUTED 2026-12-05 (claim C34):** `docs/drift_monitoring_plan.md` + `scripts/monitor_drift.py` cover the margin's runtime watch; production cadence is an ops action. |
| I-021 | L | χ² FDIA detector's expected model depends on device-injection accounting | Tier-2 #6: the state-estimate residual must include the STATCOM's known Q injection as reduced bus-18 Q load (exactly as the runner's plant model does); omitting it shifts the healthy residual by ~0.0138 pu (> 5σ) and false-alarms continuously (`scripts/evaluate_fusion.py` does this correctly; a standalone deployment of `FdiaDetector` against a device-supported plant must be fed the same device telemetry). Physics channel unaffected (uses device-side Q directly). |
| I-022 | L | Witness gating has no freshness check (stale-benign witness costs liveness) | Measured in `stale_witness` (2026-12-05 review): witness/rust_gated_witness deficit 0.5521 vs local 0.4797 — 8 useful actions blocked, 0 false actions. The gate fails toward safety because it cannot tell stale-benign from stale-adversarial values. Preference guidance documented in `docs/limitations.md` (L3 detail). Mitigation (future work): freshness-aware fallback — drop a witness older than an age bound and degrade to local/corroborated readings; requires re-validating claim C30 under the new rule. |
| I-024 | M | Drift-monitor calibration mismatch: thresholds are referenced to BENIGN-population KS (dev↔holdout benign D=0.0262) but the tool computes ALL-ROW feature KS — on the project's own dev↔holdout split it measures D up to 0.2404 and returns FAIL (results/repro/drift_check_full.json, scored variant too). Not a data problem (splits are byte-pinned); a measurement-baseline mismatch. Fix before ops cadence: add benign-stratified (or label-mix-adjusted) KS mode, or document all-row baselines per batch type. Registered 2026-12-06 after the v0.6.3 audit; no thresholds were changed. **FIXED 2026-12-06 (v0.8.0):** `scripts/monitor_drift.py --benign-only` restricts both sides to label==0 rows before KS, matching the benign calibration reference; mode recorded in the report (`stratification` field); thresholds unchanged (always benign-referenced). Regression test `test_drift_monitor_benign_only_isolates_label_mix` proves the I-024 scenario (identical benign + shifted attack mix: all-rows FAIL, benign-only OK). Ops cadence unblocked pending governance sign-off on the mode. |
| I-023 | L | Post-wipe provenance note (strike #6, 2026-12-06): the third sandbox wipe destroyed scratch state; recovery was complete (workspace rebuild from backups + git bundle; data/real byte-identical hashes re-verified dev 9a42dc0e… / holdout 7b2a15e2…). No claims, results, or governance records were lost. This row exists so the incident is visible in the issue tracker rather than only in session history. |
| I-025 | M | Four-track execution (2026-12-06, v0.7.0): Track A transfer-v2 protocol locked → 2017 LODO CV → **2018 single read EXECUTED, bar NOT met** (C38; negative-transfer record extended). Track B manuscript + 8 figures + simulated review done; real external review still open (R1–R5). Track C S1 loopback DONE (match=True, p50 0.043 ms); tc/netem + second machine still need the user (s2). Track D gate bench +2M-case deterministic fuzz DONE (C37 lemma). Remaining: GitHub push/CI (user), independent reproducer (user), HIL ladder S1+ execution on real network (user), I-024 drift-mode fix before any ops cadence. |

## Closed (selected)
| I-016 | M | Single real benchmark (CIC-IDS2017 only) | **Closed as claim C28 (2026-12-05):** second benchmark executed — CSE-CIC-IDS2018, 9 public files / 7.08M rows, locked cross-dataset evaluation (`results/cross_dataset_2018.{json,md}`). Result: transfer FAILS (ADR 0.0001 on DDoS, FPR 0.0282); Excel truncation + PortScan absence documented; all in-benchmark numbers now explicitly benchmark-specific. The test exists and is repeatable for future models (re-entry condition for I-019). |

| ID | Title | Resolution |
|---|---|---|
| C-1 | Power-flow convergence/residual failures (wrong data + Jacobian) | Corrected IEEE 33-bus variant + NR formulas; validated: BFS 9 iters, NR 5 iters, max\|dV\| 7.81e-12 |
| C-2 | STATCOM MVAr-vs-pu unit bug in runner (10× over-injection) | Divide by `s_base_mva`; all earlier tuning numbers discarded |
| C-3 | Protocol "field set mismatch: mac" | Canonical = sorted(fields − mac); mirrored in Rust |
| C-4 | Cross-language fixture for out-of-envelope vector | Envelope checked before MAC in both gates; manual-MAC fixture verifies rejection parity |
| C-5 | Curator audit: placeholder rows + empty shared-id check | Removed no-op rows; `shared_record_ids` now computed |
| C-6 | Ack failures voiding whole runs as `unscored` | Policy split: infrastructure failures → unscored; ack/actuator rejections → outcomes (counted, run still scored) |
| C-7 | Journal auto-created DB masked "missing journal" fail-closed case | Lazy schema creation; `status()` on missing/unreadable file → STATE_UNKNOWN |
| C-8 | No repeated trials / variance (was I-013) | RESOLVED 2026-12-04 (v0.2.0): 480-run repeated-trial study (4 scenarios × 6 variants × 20 trials, paired salts), 95% t-CIs, Cohen's dz, Wilcoxon + Holm — `results/statistical_report.{json,md}`; σ choice documented as I-018 |
| C-9 | All-three shared bias defeats corroboration (was I-001) | RESOLVED 2026-12-05 (v0.3.0, Tier-2 #6): the independent device-physics channel is now implemented (`detection/fusion.py`) and evaluated (`results/fusion_experiment.{json,md}`): on `all_three_shared_bias` (−0.02) the or-mode fusion blocks all baseline false actions (5 → 0) with 0 blocked-useful; χ² + physics are physically independent checks (not agreement-based). Residual scope: device-telemetry trust assumption (stated) and control-irrelevant stealth bias δ ∈ (−0.01, 0) (measured, no false action possible below −0.0169) |

## Quantum track — done (2026-12-06)

| ID | Sev | Title | Detail |
|---|---|---|---|
| QM-01 | - | QML DDoS detector | `detection/qml_detector.py`: PennyLane VQC on 6 flow features (angle encoding, Rot+CNOT ring, Youden threshold frozen on val split). CPU-simulated, training rows capped at 200, defaults n_layers=2/steps=20. Honest locked-split/transfer evaluation. Module + `tests/test_qml_detector.py` (5 tests, all pass). Verified end-to-end on synthetic fixtures (ADR=0.965, FPR=0.033 on holdout). See docs/quantum_track.md. |
| QM-02 | - | ML-DSA (Dilithium) in Rust safety gate | `grid_defender_core/src/safety_gate.rs`: HMAC + optional ML-DSA-44 signature. `GateConfig.dilithium_public_key: Option<Vec<u8>>`; when Some, commands require valid `dilithium_signature`; when None, HMAC-only (backward compatible). Deterministic key gen for tests. 4 new tests, cargo test 21 passed, clippy 0 warnings, fmt clean. |
| QM-03 | - | QAOA STATCOM dispatch | `control/qaoa_statcom.py`: PennyLane QAOA for STATCOM voltage-reference
selection on the IEEE 33-bus feeder, compared against classical droop control.
CPU-simulated, 3 qubits = 8 v_ref levels, cost precomputed per level via
power flow + droop fixed-point, COBYLA optimizer over QAOA parameters.
`tests/test_qaoa_statcom.py` (5 tests, all pass). Verified: QAOA cost <= droop
cost, monotone costs in v_ref, deterministic given seed. See docs/quantum_track.md. |

| QM-04 | - | GHZ-θ quantum state verification | `control/ghz_verifier.py`: PennyLane-simulated n-qubit GHZ state with θ-protocol measurement and parity check. Channel integrity attested when parity matches and estimated GHZ fidelity >= tau (default 0.5, matching QuanFraud). `tests/test_ghz_verifier.py` (6 tests, all pass). Addresses the "quantum state verification" gap relative to QuanFraud's assurance-first model. |
| QM-05 | - | DID identity binding for grid devices | `control/did_identity.py`: Lightweight did:grid DID documents + verifiable credentials binding devices to bus assignments. Simulation-only (no blockchain/AnonCreds VDR); HMAC-based proofs stand in for Ed25519 signatures. `tests/test_did_identity.py` (6 tests, all pass). Addresses the "decentralized identity" gap. |
| QM-06 | - | Immutable hash-chained audit log | `control/immutable_audit.py`: Append-only JSONL audit log where every entry carries SHA-256(hash of previous entry). Tamper-evident chain; any historical modification breaks verification. Local-file analogue of QuanFraud's on-chain audit trail. `tests/test_immutable_audit.py` (6 tests, all pass). Addresses the "audit trail" gap. |

## New quantum-track components added (2026-12-06)

All three gap-closing primitives (QM-04, QM-05, QM-06) are implemented, tested, ruff-clean, and integrated into `control/`. A draft paper abstract is at `docs/paper_abstract.md`. See `docs/quantum_track.md` for the updated evaluation plan.

### Genuine novel contributions of MBSE MAS Grid Defender

1. **Honest QML evaluation protocol** — locked dev/holdout/transfer splits with frozen thresholds; explicit rejection of random-split optimism and quantum-advantage claims.
2. **ML-DSA + HMAC hybrid in a Rust safety gate** — FIPS 204 Dilithium-44 signatures layered alongside HMAC for grid control commands, with fail-closed verification and HMAC-only backward compatibility.
3. **QAOA vs classical droop for STATCOM dispatch** — side-by-side quantum optimization vs classical control on IEEE 33-bus, same snapshot and disturbance.
4. **MAS perception/decision/actuator split with fail-closed gating** — freshness-aware perception, replay-protected command authorization, actuation with journal-backed state machine.
5. **Benign-stratified drift monitoring (I-024)** — separates genuine benign drift from label-mix changes that confound all-row KS tests.
6. **Simulation-only, fail-closed, safety-first design** — explicit about not being production-ready; fails closed on corruption, persistence-before-accept, unknown outcomes.

## Publication roadmap — journal-ready (target: IEEE TSC / TII / TSG)

### Gap: synthetic-only evaluation
**Status:** NOT DONE — blocks journal submission
**Fix:** `scripts/evaluate_qml_real.py` — QML VQC on real CIC-IDS2017 data
(dev Mon-Thu → holdout Fri), bootstrap 95% CIs, vs classical logistic
regression. Requires downloading CIC-IDS2017 CSVs from Hugging Face mirror
(https://huggingface.co/datasets/bvk/CICIDS-2017) and staging with
`scripts/prepare_real_dataset.py`. Real CSVs are NOT in the release ZIP
(too large; package_project.sh refuses them).

### Gap: statistical rigor for quantum components
**Status:** NOT DONE — blocks journal submission
**Fix:** `scripts/qml_ablation.py` (n_layers × steps × train rows) and
`scripts/qaoa_ablation.py` (n_qubits × p_layers). All results on synthetic
fixtures / IEEE 33-bus case; tool-validation only.

### Gap: formal threat model / security analysis
**Status:** DONE — `docs/threat_model.md`
6 threat scenarios (T-1 through T-6), claimed vs not-claimed security
properties, residual risks.

### Gap: related work
**Status:** DONE — `docs/related_work.md`
Draft related work section covering QML-for-security, PQC-for-control,
quantum optimization for power systems, quantum state verification/blockchain,
MAS for grid defense, honest evaluation in QML.

### Gap: paper outline
**Status:** DONE — `docs/paper_outline.md`
Full 10-section outline for IEEE TSC/TII/TSG submission, with figures,
tables, and immediate next steps checklist.

### Gap: LaTeX paper draft
**Status:** NOT DONE — requires co-author with power systems domain expertise
Write LaTeX from docs/paper_outline.md, fill Section 8 with real data from
`scripts/evaluate_qml_real.py`, generate figures with
`scripts/make_paper_figures.py`.

### Immediate next steps checklist
1. Download CIC-IDS2017 CSVs from Hugging Face mirror
2. Run scripts/prepare_real_dataset.py to stage dev/holdout CSVs
3. Run scripts/evaluate_qml_real.py for real-data QML metrics
4. Run scripts/qml_ablation.py and scripts/qaoa_ablation.py
5. Fill Section 8 of paper outline with real numbers
6. Generate figures with scripts/make_paper_figures.py
7. Write LaTeX paper from docs/paper_outline.md
8. Recruit co-author with power systems domain expertise
9. Submit to target venue (IEEE TSC / TII / TSG)

### Honest assessment for journal submission
- NOT yet journal-ready for a top venue (no real-data results, no co-author,
  no LaTeX draft, no formal security proofs)
- Workshop / short paper ready now (system description + honest evaluation)
- Preprint (arXiv) recommended to establish priority before journal submission
- 6–12 months of additional work for full journal submission
