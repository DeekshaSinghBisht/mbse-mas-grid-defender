# Changelog

All notable changes to the MBSE MAS Grid Defender research prototype.
Simulation-only project; see README safety notice.

## [0.7.0] - 2026-12-05

Four-track execution package (user directive: run all recommended
follow-ups together).

### Added

- **Track A — transfer v2 (pre-registered):**
  `docs/transfer_v2_protocol.md` (locked before any 2018 read:
  8-dim transform-v2, T1-T4, LODO 2017-only CV, Youden-frozen
  selection, ADR>=0.50 @ FPR<=0.10 bar, `promotion: not_performed`,
  single locked Wednesday-2018 read plan);
  `scripts/train_transfer_v2.py` (cv + eval2018). Monday fold is
  all-benign (ADR undefined) — nanmean clarification recorded in the
  protocol during CV, before any 2018 access. `eval2018` executes the
  protocol's single read and runs only after CV freezes.
- **Track B — paper:** `paper/manuscript.md` (+ generated
  `paper/manuscript.tex` via `scripts/md2tex.py`), `paper/figures/`
  fig1-fig8 (Okabe-Ito, PDF+PNG), `paper/figure_captions.md`,
  `docs/simulated_review.md` (SIMULATED red-team, not peer review).
- **Track C — S1 networked gate:** `grid_defender_core/src/bin/gate_daemon.rs`,
  `scripts/s1_networked_gate.py`, `tests/test_s1_loopback.py`
  (daemon startup, valid commands, 8 attack classes, verdict
  equality, teardown), `scripts/s2_netem.sh` (tc/netem recipe, needs
  sudo + second machine), `make s1`.
- **Track D — gate verification:** `gate_bench` (authorize-path
  latency -> `results/gate_latency_benchmark.json`), `gate_fuzz`
  (deterministic mutation fuzzing — NOT cargo-fuzz/libFuzzer —
  byte + structured tiers, catch_unwind panic counting ->
  `results/gate_fuzz_report.json`), `make bench`, `make fuzz`.
- **Claim C37** — composition lemma (gate monotonicity: gated accept
  set is a subset of the ungated accept set, so FPR cannot increase;
  attribution; liveness explicitly not implied), proof in
  `docs/safety_case.md` section 7.
- `_youden_threshold` guards non-finite inputs (int-cast fix for
  int8 overflow during CV).

### Changed

- `ruff.toml` per-file rule exceptions documented as intentional
  (test suite) or true-negative skips (CICFlowMeter features that are
  identical across benign/attack by construction).

### Notes

- The 2018 Wednesday evaluation (`eval2018`) was **EXECUTED** as a
  single locked read (2026-12-06, sha256 a5f4a1c2689e0aa6…, 1,048,575
  valid rows, one execution): selected `T4_rf_quantile_v2` achieved
  ADR **0.000000** @ FPR **0.000094** (AUC 0.8438) — success bar
  **NOT MET**, `promotion: not_performed`, negative-transfer record
  extended (claim C38). All four candidates reported in
  `results/transfer_v2_2018.{json,md}`.
- Governance: RF in-domain promotion signed (I-019 s6a); transfer
  promotion signed as *rejected* pending the 2018 read.

## [0.6.3] — 2026-12-06 (post-wipe recovery + quality/CI/HIL audit)

**Incident:** a workspace snapshot restore dropped `.git`, `data/real/`,
`target/`, the Rust toolchain, four of five raw CICIDS2017 day CSVs,
and the RF freeze sidecar (second occurrence; first was strike #5).
Recovered: raw days re-downloaded from the HF mirror (SHA-verified by
`prepare_real_dataset.py`), `data/real` rebuilt BYTE-IDENTICAL (dev
`9a42dc0e…`, holdout `7b2a15e2…`), frozen logistic retrained to the
exact recorded hash `1ffd2a3be8d0cb3c…`, RF re-run reproduced
threshold/FPR/ADR/ECE exactly (third consecutive exact reproduction),
toolchain reinstalled (cargo 1.100.1 + rustfmt + clippy), git history
re-created. **Redundancy:** release zip + `data/real` tarball + git
bundle now uploaded to Drive so future wipes cost nothing.

**Quality gates:**
- `ruff` adopted with a curated, documented rule set (`ruff.toml`:
  E/W/F/I/UP/B; E501/B006/B905/UP042 ignored with reasons);435 safe
  auto-fixes + manual fixes (ambiguous names, multi-statement lines,
  raise-from, unused vars); `make lint` is now a real gate.
- Fixed `evaluate_pooled_training.eval_test` closure capture so
  `del Xt` actually releases the test matrix (was a ruff F821 trigger
  and a silent no-op free).
- Coverage measured: core packages 92–98% (`control`, `detection`,
  `grid_sim`), suite total 57% (CLI entry scripts are exercised by
  direct runs, not imports) — `results/coverage_report.txt`.

- Makefile: `prereq` now depends on `gate`, so `make all-checks`
  and `make demo` work on a fresh extract (found by fresh-extract
  validation of v0.6.3; ordering bug, not a science change).

**CI honesty:** `docs/ci_local_execution.md` records every workflow
step executed locally with results (262 pytest / 20 cargo / fmt /
clippy -D warnings / ruff all green). No hosted badge until the
owner pushes to GitHub (exact commands in `docs/owner_checklist.md` §5).

**HIL path:** `docs/external_review_and_hil.md` §3a adds a staged
reality ladder (S1 networked UDP gate → S2 netem impairment →
S3 two-host deployment → S4 real-feed replay → S5 true HIL) —
PLAN ONLY, each stage honestly labelled, never called "HIL" before S5.

**Drift-monitor audit (new finding):** the monitor's thresholds are
referenced to BENIGN-population KS (dev↔holdout benign D=0.0262) but
the tool computes ALL-ROW feature KS — on the project's own split it
measures D up to 0.2404 (all six features) and returns FAIL
(`results/repro/drift_check_full.{json,md}` + scored variant).
Calibration wording corrected in tool/plan/claims; registered as
**I-024** (benign-stratified mode needed before ops cadence).
No thresholds changed; manuscript §7 now states the split-shift fact.

**Paper:** `paper/tier2_manuscript.md` updated — RF in-domain result
(C36) in abstract + results table, limitations5–6 refreshed (signed
memos, I-024), reproducibility section rewritten for v0.6.2+ tooling,
claims range C23–C36.

## [0.6.2] — 2026-12-05 (review-response batch: 12 verified fixes + RF in-domain amendment)

**Fix first (review items 1–3):**
- `SHA256SUMS.txt` now lists per-file hashes OF THE RELEASE, generated
  at package time (verifiable: `sha256sum -c SHA256SUMS.txt`); stale
  zip-hash accumulation eliminated.
- `STATUS.txt` generated with counts MEASURED at package time (pytest,
  `cargo test`, `cargo fmt` all run during packaging; the package
  REFUSES to build if any fail).
- Every script now has safe bare-run defaults: outputs go to
  `results/repro/<name>` (never over shipped evidence), inputs default
  to canonical repo paths, `verify_study_freeze` defaults to a demo
  fixture manifest (62 replacements across 23 scripts).

**Smoother to run (items 4–7):**
- `make demo` — one entry point: build + tests + simulation + gate
  model check, ending in a PASS line.
- `make setup` — creates `.venv`, installs pinned deps, writes
  `requirements.lock.txt`; `hypothesis==6.148.2` pinned in
  `requirements.txt`.
- `compare_controllers`, `evaluate_common_bias`, `statistical_analysis`
  default to `results/repro/` — reruns can no longer overwrite
  shipped evidence (explicit `--out-dir results/` restores that).
- Result writers drop run-volatile fields (timestamps, wall times,
  absolute binary paths); new `scripts/diff_results.py` compares two
  result JSONs ignoring those keys for byte-for-byte rerun checks.

**Stronger as a project (items 8–11):**
- CI honesty: workflow documented as authored-but-NOT-executed (no
  remote in sandbox, I-010); badge stub ready for first push.
- **RF in-domain promotion (signed I-019 amendment, owner 2026-12-05):**
  `scripts/evaluate_rf_in_domain.py` re-runs the re-entry conditions —
  exact threshold/confusion reproduction vs `baseline_comparison`,
  ambiguity re-check (102,332 rows), calibration (ECE/Brier/CITL) —
  and writes the freeze sidecar. Scope: CIC-IDS2017 in-domain only;
  transfer stays REJECTED (C33); frozen logistic stays the certified
  reference. FPR 0.2185 → **0.0051**, ADR **0.9943**.
- **stale-witness trade-off investigated** (review item): preference
  guidance documented in `docs/limitations.md` (L3 detail); fix
  registered as **I-022** (freshness-aware fallback, future work).
- **Property-based + longer/noisier tests** (item 11): 7 Hypothesis
  properties over protocol/gate invariants + 45 s severe-fault run +
  σ=0.005 repeated-trial pass — 9 new tests, suite now 251+.

**Presentation (item 12):** `docs/ONE_PAGE_SUMMARY.md` — pipeline
diagram, headline results table, main limitations, entry points.

Also: GC strike #5 re-recovered during the batch (raw data,
`data/real` byte-identical, frozen model exact, rustup, git re-init).

## [0.6.1] — 2026-12-05 (governance sign-off — owner decisions recorded)

- **I-015 memo SIGNED (owner approval recorded via session,
  2026-12-05):** frozen Youden 0.056477 KEPT as governed default;
  split-conformal 0.777959 REGISTERED as the low-FPR operating mode
  (activation trigger per memo §5); retraining COMMISSIONED as the
  backlog fix for the FPR/ADR tension. Issue stays open — default
  FPR 0.2185 unresolved until retraining lands.
- **I-019 memo SIGNED (same date):** RF and MLP REJECTED (fail
  cross-dataset validation, C33); I-019 KEEP OPEN; claims explicitly
  scoped to single-benchmark use; revisit path = new data/approach
  (C35 pooled/in-domain lead) + all five conditions re-run.
- Model card owner-acknowledged (sign-off line updated; §7 re-sign
  rule on any model change); owner checklist items 1–2 marked DONE;
  ISSUES I-015/I-019 decision rows updated. Nothing promoted; both
  issues remain open by decision.

## [0.6.0] — 2026-12-05 (improvement batch: governance tooling + pooled-training experiment)

- **Pooled cross-year training experiment** (claims C35, I-019
  candidate direction): test day Wednesday-21-02-2018 never seen in
  training/calibration. Results: frozen-transfer reference ADR
  0.0001 / FPR 0.0001 (collapse, C28-consistent); pooled 2017+2018
  ADR 0.9975 / FPR 0.9942 (Youden point over-flags — I-015 tension);
  2018-only ADR 0.7618 / FPR 0.0003; pooled-on-2017-holdout retention
  ADR 0.9997 / FPR 0.8205. Evidence only, promotion `not_performed`.
  (`results/pooled_training.{json,md}`, rewritten memory-safe
  orchestrator for the 2-CPU/2-GB sandbox).
- **Drift monitoring plan + tool** (claim C34, I-015 cond 2 / I-020
  cond 2): `docs/drift_monitoring_plan.md` (cadence, actions,
  ownership; two WARNs or one FAIL without re-approval voids quoting
  any rate) + `scripts/monitor_drift.py` (per-feature + score KS,
  OK/WARN/FAIL at D 0.05/0.10, CI exit codes, smoke-checked).
- **Model card** (claim C34, I-019 cond 4): `docs/model_card.md` —
  governed reference, weights/thresholds, measured failures,
  maintenance rules; pending owner signature.
- **One-shot reproduction** `scripts/reproduce_all.sh`
  (--quick/--full → results/repro/); quick mode all-green in-repo.
- Memo addenda (I-015 §4a condition-2 executed, I-019 §5 condition
  status), ISSUES updates (I-015/I-019/I-020), claims C34+C35,
  PROJECT_STATUS §7, README quickstart, two new tests.

## [0.5.1] — 2026-12-05 (docs-only: manuscript consistency audit)

- Manuscript synced to the v0.5.0 evidence base: test count 246 → 249,
  claims register path corrected (`docs/claims_and_evidence.md`,
  C23–C33), liveness-hole language updated to the C32 rescue, shared-
  bias/gate language updated to C30, abstract notes the C33 candidate
  transfer failure and the device-Q rescue.
- No code or result changes; no re-tuning; promotion: not_performed.

## [0.5.0] — 2026-12-05 (elevation batch: liveness rescue, shared-bias gate, candidate transfer test, owner checklist)

Internal elevation items only; no promotion of any model/threshold;
all results honest (two more negatives recorded).

### Added
- **Liveness rescue via device-Q channel (claim C32)**
  (`scripts/evaluate_liveness_rescue.py` → `results/liveness_rescue.{json,md}`):
  closes the C29 upward-bias liveness hole — device droop Q (honest,
  outside the spoofed V path) with a pre-fixed 0.27 MVAr threshold
  restores fault liveness 1.0000 at every bias δ ∈ {0…0.040},
  zero false rescues on healthy (4,000 trials/delta).
- **Shared-bias sweep in the physics-gated quorum (C30 amendment):**
  all sensors shifted b ∈ {0.010…0.030} → bare quorum worst false
  action 1.0000, **gated 0.0000** (margin theorem) — the I-001
  quorum-level residual is defeated under the device-trust assumption.
- **Candidate slate cross-dataset validation (I-019 condition 1,
  claim C33)** (`scripts/evaluate_candidates_cross_dataset.py` →
  `results/candidate_cross_dataset.{json,md}`): RF + MLP-32 trained
  on 2017 dev only, Youden thresholds frozen before any 2018 read,
  locked-scored on CSE-CIC-IDS2018 — **both collapse** (RF
  ADR 0.0001/FPR 0.0662; MLP ADR 0.0027/FPR 0.0852); governed
  logistic reproduced exactly as a pipeline cross-check; promotion
  gate stays closed.
- **Owner checklist** `docs/owner_checklist.md`: every remaining
  external action (memo signatures, ops threshold call, HIL,
  independent reproduction, GitHub push/CI, venue, data preservation).

### Changed
- Tests 246 → **249** (liveness rescue, candidate fixture, shared-bias
  quorum rows; FDIA/cross-dataset already covered).
- Quorum-gate report now embeds full cell rows; claims C30 amended,
  C32–C33 added; ISSUES I-019 condition-1 addendum; memo I-019 §5
  addendum; limitations §3c updated (liveness rescued, shared bias
  gated); HIL doc points to the owner checklist.

## [0.4.0] — 2026-12-05 (second benchmark, adversary upgrade, governance, paper)

Five commissioned follow-ups. No promotion of any model/threshold;
cross-dataset result reported as an honest negative; simulation-only
items labeled.

### Added
- **Cross-dataset locked evaluation (I-016 → closed, claim C28)**
  (`scripts/evaluate_cross_dataset.py` → `results/cross_dataset_2018.{json,md}`):
  frozen 2017 model applied UNCHANGED to CSE-CIC-IDS2018 (9 public AWS
  files, 7.08M rows, SHA-256 + S3 ETag provenance; Excel truncation at
  1,048,575 rows and PortScan absence documented). Result: **transfer
  fails** — FPR 0.0282 [0.0281,0.0283] (n=6,077,131), ADR 0.0001 on
  DDoS (n=687,742), 0.0000 on Bot; OOD families fire unpredictably.
  All in-benchmark numbers are now explicitly benchmark-specific.
- **Null-space FDIA vs layered detector (claim C29)**
  (`scripts/evaluate_fdia_nullspace.py` → `results/fdia_nullspace.{json,md}`):
  classic a=Hc attack against a linearized WLS SE (97 meas/65 states)
  leaves the residual invariant (max|ΔT| ≤ 7.7e-13) — SE evaded at
  every δ — while every action-causing δ ≥ 0.0169 is caught by the
  deployed fixed-χ² (δ ≥ 0.010) and the device-physics channel
  (δ ≥ 0.00667); composed gate false actions = 0 across the sweep.
- **I-020 mitigation: physics-gated quorum (claim C30)**
  (`scripts/evaluate_quorum_physics_gate.py` → `results/quorum_physics_gate.{json,md}`):
  margin theorem (gate admits mean ≥ 0.920228 > action 0.91 ⇒ empty
  intersection) + 294-cell simulation: worst healthy false action
  1.0000 → 0.0000, fault liveness unchanged (0.2070 → 0.2070).
- **Governance memos (claim C31)**: `docs/governance_memo_i015.md`
  (no threshold promotion; conformal 0.777959 registered as low-FPR
  candidate with 4 re-entry conditions) and
  `docs/governance_memo_i019.md` (no model promotion; slate RF→MLP
  with 5 re-entry conditions); ISSUES annotated; both await human
  signature.
- **Manuscript draft** `paper/tier2_manuscript.md` (preprint stage,
  NOT peer reviewed): Tier-2 contributions C1–C7 with claims-register
  mapping, threat model, and the honest limitation set.
- **Housekeeping**: release build documented
  (`cargo build --release --locked`, 8.3 s), CI workflow YAML
  validated (`.github/workflows/ci.yml`); push/CI execution impossible
  in this sandbox (no `gh`, no git remote) — reported, not skipped.

### Changed
- Tests 240 → **246** (cross-dataset fixture + refusal path, FDIA
  roundtrip/separation, quorum-gate theorem + grid).
- `README.md` run commands for the three new scripts; PROJECT_STATUS
  Phase 7; limitations §3c (transfer failure, liveness-side bias,
  gate margin requirement); claims C28–C31.

## [0.3.0] — 2026-12-05 (Tier-2: certified robustness, fusion, conformal threshold, model check, quorum)

Five commissioned analyses. No promotion of any model/threshold;
holdout labels used for reporting only; simulation-only items labeled.

### Added
- **Certified detection robustness** (`scripts/certified_robustness.py` →
  `results/certified_robustness.{json,md}`): exact worst-case ℓ∞ score
  bounds for the frozen 6-feature logistic (budget in frozen-sd units,
  features kept ≥ 0). Certified ADR/FPR curves + per-flow certified
  radii on the locked holdout: certified ADR 0.8877 at ε=0, collapsing
  by ε=0.1 (detected-attack radius p05 0.012 / p50 0.204 / p95 1.835 sd).
  Mathematically exact (linear reimplementation max diff 3.3e-16),
  not approximate; upstream feature extraction out of scope.
- **Cross-layer physics ⊕ network fusion** (`detection/fusion.py`,
  `scripts/evaluate_fusion.py` → `results/fusion_experiment.{json,md}`):
  the independent device-physics channel I-001 called for —
  |Q − clip(3·(v_ref − V_claimed))| > 0.02 MVAr with 8-sample
  persistence — fused (or / and / physics_veto) with the χ²
  state-estimate channel on labeled synthetic bad-data injections.
  On `all_three_shared_bias` (−0.02, defeats agreement checking):
  baseline 5 false actions → or-mode 0 false actions, 0 blocked-useful;
  medium_fault liveness preserved (5/5 useful). Stealth gradient
  measured: δ=−0.005 blind to both channels (no control impact
  either); δ=−0.010 physics 0.909 vs χ² 0.545. Three new scenarios
  (`sensor_bias_0005/0007/0010`).
- **Conformal risk-control threshold** (`scripts/conformal_threshold.py`
  → `results/conformal_threshold.{json,md}`): split-conformal on
  dev-benign scores only (k = ⌈(n+1)(1−α)⌉ order statistic), finite-sample
  guarantee P ≤ α under exchangeability. α=0.01 → threshold 0.777959
  (frozen Youden was 0.056477). Locked-holdout verification: FPR 0.0108
  Wilson95 [0.0104, 0.0112] — marginally above α (meets=False, reported;
  consistent with measured benign drift KS D=0.026); ADR 0.0721; false
  alerts 389/h vs 7,881/h at Youden. ROC/cost report-only. Addresses
  I-015 with a reviewable candidate; promotion remains a governance act.
- **Exhaustive gate model-checker** (`scripts/gate_model_check.py` →
  `results/gate_model_check.{json,md}`): full cross-product of 6,804
  abstract input classes over the REAL `SafetyGate.authorize` (real HMAC,
  real state file) + 15 stateful sequences + 40 journal checks
  (P1–P7): **PASS, 0 violations** — envelope enforced, state persisted
  before accept, replay/expiry/binding/mac ordering machine-checked,
  blocking states block, ack binding fail-closed. Limits stated:
  exhaustive over abstract classes, not all byte strings.
- **Byzantine witness quorum (k-of-n)** (`scripts/byzantine_quorum.py` →
  `results/byzantine_quorum.{json,md}`): theory + Monte Carlo (200 cells,
  σ ∈ {0, 0.001, 0.005}): safety violation possible iff f ≥ t (isolated
  adversary) / f ≥ ⌊0.3127·t⌋+1 (value-BLENDING adversary — one blending
  witness breaks t=3); liveness block iff t > n−f; safe+live exists iff
  n > 2f. Deterministic boundary agreement: 0 safety + 0 liveness
  mismatches. SIMULATED; quorum does NOT fix shared bias (I-001).
- Tests: `test_certified_and_conformal.py` (9), `test_gate_model_check.py`
  (3), `test_byzantine_quorum.py` (5), `test_fusion.py` (14) — suite
  total **240 passed** (gate binary present).

## [0.2.1] — 2026-12-04 (Tier-1 quick-win analyses)

Four dev-only/post-hoc analyses on the locked CIC-IDS2017 split. No
re-tuning of the frozen model, no promotion, holdout labels never used
for selection.

### Added
- **Per-day generalization + drift** (`scripts/evaluate_real_perday.py`
  → `results/perday_drift_report.{json,md}`): in-sample ADR 0.974–0.997
  vs holdout 0.8877 (fri); FPR high every day 0.2185–0.2732 (systematic,
  not friday-specific); benign-score KS drift small (D ≤ 0.063
  consecutive, 0.026 dev-vs-holdout) — drift does not explain the ADR
  gap. Wilson 95% CIs per day.
- **Baseline comparison** (`scripts/train_baselines.py` →
  `results/baseline_comparison.{json,md}`): IsolationForest / RandomForest
  / MLP on the SAME six features and split, thresholds = dev-only Youden,
  bootstrap 95% CIs: RF ADR 0.9943 / FPR 0.0051, MLP 0.9775 / 0.0087,
  IF 0.9971 / 0.3065 vs frozen logistic 0.8877 / 0.2185. Frozen linear
  model is not SOTA on this split → new issue I-019 (governance act to
  promote anything; nothing promoted here).
- **Calibration report** (`scripts/calibration_report.py` →
  `results/calibration_report.{json,md}`): holdout Brier 0.2862 /
  ECE(10) 0.3121 / AUC 0.8613 vs in-sample 0.0674 / 0.0541 / 0.9291;
  full reliability bin table (mean p 0.1895 vs base rate 0.4730
  out-of-sample).
- **Label-ambiguity bounds** (`scripts/label_ambiguity_bounds.py` →
  `results/label_ambiguity_report.{json,md}`, quantifies I-017): 102,332
  holdout rows (18.7%) have an opposite-label identical-feature twin
  (107 cross-split label-disagreement tuples + 70 within-holdout conflict
  tuples; any-label cross count 31,999 matches the audit exactly);
  worst/best-case bounds ADR ∈ [0.8292, 0.9354], FPR ∈ [0.2074, 0.4020];
  only 620/63,051 baseline FPs are ambiguity-set rows.
- Shared analysis library `scripts/tier1_lib.py` (fail-closed loader with
  compact buffers, Wilson CIs, dev-only Youden, Brier/ECE bins, KS wrapper,
  chunked governed scoring) + `tests/test_tier1_analysis.py` (17 tests).

### Changed
- ISSUES: I-013 → closed as C-8 (repeated trials landed in 0.2.0);
  I-015/I-017 updated with 2026-12-04 context; new I-019.
- docs: results §4c, limitations §3a (Tier-1 subsection), claims C19–C22,
  README command block, PROJECT_STATUS rows.

## [0.2.0] — 2026-12-04 (review-gap closure)

Closes the three review gaps identified against QuanFraud (IEEE TSC 2026).

### Added
- **Real-dataset locked evaluation:** CIC-IDS2017 pipeline
  (`scripts/prepare_real_dataset.py` — SHA-256 provenance refusal, frozen
  feature mapping, environment-level dev/holdout split; `train_frozen_real.py`
  — dev-only numpy training + Youden-J freeze; `evaluate_real_holdout.py` —
  locked scoring, bootstrap 95% CIs, DDoS-subset and per-campaign tables).
  Result: ADR 0.8877 [0.8865, 0.8888], FPR 0.2185 [0.2171, 0.2199],
  DDoS ADR 1.0000 (n=95,144), threshold frozen 0.056477. Raw data NOT
  bundled (regulated); manifest + reports ship.
- **Real split audit:** environment overlap 0, shared record ids 0,
  31,999 exact feature-vector coincidences reported as findings
  (`results/real_split_audit_report.json`). Audit tool rewritten to stream
  with 128-bit feature digests (was OOM on 2M rows).
- **Repeated-trial statistics:** `scripts/statistical_analysis.py`
  (480 runs; 20 trials/cell; paired noise salts; 95% t-CIs, Cohen's dz,
  Wilcoxon + Holm) → `results/statistical_report.{json,md}`. Runner gained
  `noise_salt` / `sensor_noise_std` (defaults preserve prior behavior).
- **Literature positioning:** `docs/related_work.md` — verified-reference
  SOTA table (FDIA, MARL defense, QuanFraud, datasets) with honest
  weakness columns on both sides.
- **NumPy training path** with numerical parity vs pure-python fit
  (`fit_logistic_numpy`, `freeze_logistic_model`).
- Tests: `test_train_numpy.py`, `test_statistics.py`,
  `test_real_data_pipeline.py` (provenance refusal, exposure, bootstrap).

### Changed
- Exposure hours come from the documented capture window (Sharafaldin et
  al., ICISSP 2018), not from timestamps (export lacks hour component —
  documented, no onset fabricated).
- docs: results/claims/limitations/protocol/methods/status/README updated
  for the above; gap status: (1) real data DONE (single benchmark),
  (2) statistics DONE, (3) SOTA table DONE.

## [0.1.0] — 2026-12-04

Initial reconstruction release.

### Added
- **grid_sim:** IEEE 33-bus BFS power flow with independent Newton–Raphson
  cross-check (Vmin 0.913096 pu @18, Ploss 202.67 kW asserted in tests);
  fictional STATCOM model (delay/droop/ramp/limits from
  `config/hypothetical_statcom.json`); idealized latched protection
  (0.87 pu / 0.5 s, no auto-reconnect); sensors with stale/stuck/frozen
  semantics; 12 disturbance kinds with JSON round-trip.
- **detection:** frozen feature order + fail-closed row validation; FDIA χ²
  detector (frozen thresholds, unscored on stale/missing); frozen-model DDoS
  detector with hash-checked JSON; synthetic training helper (seed 20261204);
  locked evaluation with null-not-zero denominators and
  `promotion: not_performed`.
- **control:** perception → witness corroboration (2/3-reading) → decision
  (0.91/0.90, dwell/cooldown 2 s, envelope) → Python safety-gate mirror
  (10 ordered fail-closed rules) → simulated actuator → SQLite journal
  (NO_ACTION/INTENT_RECORDED/COMMAND_BOUND/OUTCOME_UNKNOWN/FAILED/
  SIMULATED_ACK_VERIFIED; blocking states + explicit reconcile; read-only
  status with `can_authorize_action: false` and physical status `unknown`).
- **control/runner:** matched evaluation harness — 6 variants × 15
  scenarios, plant-only warm-up, identical seeds/thresholds, metrics
  (deficit, nadir, false actions, blocked-useful, trips, disconnect energy,
  unscored infrastructure flags).
- **grid_defender_core (Rust):** canonical integer-only protocol with
  domain-separated HMACs; 10-rule gate; persist-before-accept replay state
  (corrupt → fail-closed); mocked actuator + ack; `guarded_simulation`
  job-file CLI and `grid_defender` demo binary; 20 locked tests including a
  12-vector Python-signed cross-language battery; clippy `-D warnings` clean.
- **scripts:** run_simulation, compare_controllers, evaluate_common_bias,
  curator_split_audit, locked_logistic_holdout, inspect_action_journal,
  check_reproduction_prerequisites, verify_study_freeze, make_fixture_data,
  package_project.
- **tests:** pytest suite covering plant, devices, detectors, protocol,
  gate, journal, runner, governance tools, cross-language (skips visibly if
  the gate binary is absent).
- **docs:** architecture, threat_model, safety_case, claims_and_evidence,
  data_protocol, independent_holdout_protocol, device_model,
  experimental_methods, results, limitations, external_review_and_hil.
- **project:** README, PROJECT_STATUS, CHANGELOG, ISSUES, pinned
  requirements.txt, Makefile, Dockerfile, GitHub Actions CI
  (fmt/clippy/test/build locked + pytest + integration), data/README.

### Evidence status (unchanged by this release)
- ToN-IoT historical result: **retired/unverifiable**.
- LOIC: **tooling + docs only**, never claimed complete.
- No independent validation, manufacturer calibration, engineering approval,
  standards compliance, or HIL testing — none performed, none claimed.
