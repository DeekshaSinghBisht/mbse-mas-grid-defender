# PROJECT_STATUS

Snapshot date: **2026-12-05**. Simulation-only research prototype.

## 1. What is COMPLETE (implemented, tested, evidenced here)

| Area | Status | Evidence |
|---|---|---|
| IEEE 33-bus BFS power flow + independent NR cross-check | DONE | `tests/test_power_flow.py`; Vmin 0.913096 @18, Ploss 202.67 kW, solver diff <1e-7 |
| STATCOM model (delay/droop/ramp/limits, fictional config) | DONE | `tests/test_statcom.py`, `config/hypothetical_statcom.json` |
| Idealized latched protection (bus 18, 0.87 pu / 0.5 s) | DONE (unreviewed by design) | `tests/test_protection.py` |
| Sensors + 12 disturbance kinds (bias/stuck/freeze/comms/dropout/…) | DONE | `tests/test_sensors.py`, `tests/test_disturbances.py` |
| FDIA detector (χ², frozen thresholds, unscored on stale/missing) | DONE | `tests/test_fdia_detector.py` |
| DDoS detector (frozen feature order, frozen model, fail-closed rows) | DONE | `tests/test_ddos_detector.py` |
| Multi-agent control pipeline (perception→witness→decision→gate→journal→actuator) | DONE | `tests/test_perception.py`, `test_witness.py`, `test_decision.py`, `test_safety_gate_python.py`, `test_journal.py` |
| Python safety-gate mirror (10 ordered rules, fail-closed) | DONE | `tests/test_safety_gate_python.py` |
| SQLite action journal (5 states, blocking + reconcile, honest status) | DONE | `tests/test_journal.py`; demo `results/demo_journal_status.txt` |
| Read-only status tool (`can_authorize_action: false`, unknowns) | DONE | `scripts/inspect_action_journal.py` |
| Rust gate: protocol, HMAC domain separation, replay state, mock actuator | DONE, clippy-clean, 20/20 tests locked | `grid_defender_core/`; `results/cargo_test_output.txt` |
| Cross-language fixture battery (12 Python-signed vectors) + roundtrip | DONE | `tests/fixtures/gate_vectors.json`, `cross_language.rs`, `tests/test_cross_language.py` |
| Matched comparison: 6 variants × 15 scenarios (frozen v0.2 battery; code now has 18 — three added for Tier-2 #6) | DONE (90 runs, all scored) | `results/controller_comparison.{json,csv,md}` |
| **Tier-2 #5 Certified detection robustness** (exact ℓ∞ bounds, frozen logistic, locked holdout): certified ADR 0.8877 at ε=0, per-flow radii p05 0.012/p50 0.204/p95 1.835 sd, guarantee collapses by ε=0.1 (reported) | DONE 2026-12-05 | `results/certified_robustness.{json,md}` |
| **Tier-2 #6 Physics ⊕ network fusion** (I-001 resolved): droop-physics channel + χ² fused or/and/physics_veto on labeled synthetic injections; all_three_shared_bias false actions 5 → 0 (or-mode), 0 blocked-useful; fault liveness 5/5 | DONE 2026-12-05 | `detection/fusion.py`, `results/fusion_experiment.{json,md}` |
| **Tier-2 #7 Conformal threshold** (I-015 addressed): dev-only split-conformal α=0.01 → 0.777959, finite-sample guarantee; holdout FPR 0.0108 [0.0104,0.0112] meets=False (drift caveat), ADR 0.0721, 389 false alerts/h | DONE 2026-12-05 | `results/conformal_threshold.{json,md}` |
| **Tier-2 #8 Exhaustive gate model check** (P1–P7): 6,804-class cross-product + 15 sequences + 40 journal checks — PASS, 0 violations | DONE 2026-12-05 | `results/gate_model_check.{json,md}` |
| **Tier-2 #9 Byzantine quorum (k-of-n)**: theory + 200-cell MC, perfect deterministic boundary agreement; value-blending adversary breaks t=3 with f=1 (new issue I-020) | DONE 2026-12-05 | `results/byzantine_quorum.{json,md}` |
| **Second benchmark cross-dataset eval (I-016 → closed, C28)**: CSE-CIC-IDS2018, 9 public AWS files / 7.08M rows, SHA+ETag provenance, locked no-tuning transfer — **FAILS honestly**: ADR 0.0001 (DDoS n=687,742), FPR 0.0282 (n=6,077,131); Excel truncation + PortScan absence documented | DONE 2026-12-05 | `results/cross_dataset_2018.{json,md}`, `scripts/evaluate_cross_dataset.py` |
| **Null-space FDIA vs layered detector (C29)**: a=Hc evades linearized WLS-SE exactly (max\|ΔT\|≤7.7e-13); every action-causing δ≥0.0169 caught by fixed-χ² (δ≥0.010) + physics (δ≥0.00667); composed gate false actions = 0 across sweep | DONE 2026-12-05 | `results/fdia_nullspace.{json,md}` |
| **I-020 mitigation — physics-gated quorum (C30)**: margin theorem (gate admits mean ≥0.920228 > action 0.91 ⇒ impossible) + 294-cell sim: worst false action 1.0000 → 0.0000, liveness unchanged 0.2070 | DONE 2026-12-05 | `results/quorum_physics_gate.{json,md}` |
| **Governance memos (C31)**: no promotion for I-015 (conformal 0.777959 = registered candidate, 4 conditions) and I-019 (slate RF→MLP, 5 conditions); ISSUES annotated; await human signature | DONE 2026-12-05 | `docs/governance_memo_i015.md`, `docs/governance_memo_i019.md` |
| **Manuscript draft (preprint, NOT reviewed)**: Tier-2 paper combining C1–C7 with claims-register mapping and honest limitations | DONE 2026-12-05 | `paper/tier2_manuscript.md` |
| **Housekeeping (I-010/I-011)**: release build green (`cargo build --release --locked`, 8.3 s), CI YAML validated; **push impossible in sandbox (no gh, no remote) — reported as limitation** | DONE (partial, honest) 2026-12-05 | `results/cargo_release_build.txt`, `.github/workflows/ci.yml` |
| **Elevation batch — liveness rescue (C32)**: device-Q channel (fixed 0.27 MVAr) restores fault liveness 1.0000 at every upward V-bias δ∈{0…0.040} with 0 false rescues — closes the C29 liveness hole (device-trust residual I-021) | DONE 2026-12-05 | `results/liveness_rescue.{json,md}` |
| **Elevation batch — shared bias at quorum level (C30 amend)**: all-sensors-shifted sweep b∈{0.010…0.030} → bare quorum worst false action 1.0000, **physics-gated 0.0000** (margin theorem) | DONE 2026-12-05 | `results/quorum_physics_gate.{json,md}` |
| **Elevation batch — I-019 condition 1 (C33)**: candidate slate (RF, MLP-32) trained on 2017 dev only, Youden thresholds frozen, locked-scored on CSE-CIC-IDS2018 — evidence memo, no promotion | DONE 2026-12-05 | `results/candidate_cross_dataset.{json,md}` |
| **Owner checklist**: all remaining external actions (signatures, HIL, independent reproduction, GitHub push, venue, data) written up for the owner | DONE 2026-12-05 | `docs/owner_checklist.md` |
| Common-bias/witness experiment | DONE | `results/common_bias_experiment.{json,md}` |
| Curator split-audit tool + locked-holdout scoring (synthetic tooling) | DONE | `results/curator_split_audit_report.json`, `results/locked_holdout_fixture_report.json` |
| **REAL-dataset locked evaluation (CIC-IDS2017)**: hash-verified provenance, environment split (dev mon–thu / holdout fri), audit (0 shared ids, 31,999 feature coincidences reported), dev-only training, frozen threshold, locked scoring + bootstrap 95% CIs: **ADR 0.8877 [0.8865, 0.8888], FPR 0.2185 [0.2171, 0.2199], DDoS ADR 1.0000 (n=95,144)** | DONE 2026-12-04 | `results/real_holdout_report.{json,md}`, `results/real_split_audit_report.json`, `data/real/cicids2017_manifest.json` |
| **Repeated-trial statistics** (480 runs, 20 trials/cell, paired salts, σ=0.005): 95% t-CIs, Cohen's dz, Wilcoxon + Holm; medium_fault deficit reduction significant for acting variants (Holm p ≤ 2.6e-4); bias false actions local 4.9±0.31 vs witness 0.25±0.44 vs gated 0.0 | DONE 2026-12-04 | `results/statistical_report.{json,md}` |
| **Literature positioning / SOTA table** with verified references (incl. QuanFraud) | DONE 2026-12-04 | `docs/related_work.md` |
| **Per-day generalization + KS drift** (frozen model): in-sample ADR 0.974–0.997 vs holdout 0.8877; FPR 0.2185–0.2732 every day; benign drift D ≤ 0.063 | DONE 2026-12-04 | `results/perday_drift_report.{json,md}` |
| **Baseline comparison on the same split** (post-hoc IF/RF/MLP, dev-only Youden): RF ADR 0.9943 / FPR 0.0051 vs frozen 0.8877 / 0.2185 — frozen linear model is not SOTA on this split (I-019; nothing promoted) | DONE 2026-12-04 | `results/baseline_comparison.{json,md}` |
| **Calibration report** (frozen model): holdout Brier 0.2862 / ECE 0.3121 / AUC 0.8613 vs in-sample 0.0674 / 0.0541 / 0.9291; reliability bins published | DONE 2026-12-04 | `results/calibration_report.{json,md}` |
| **Label-ambiguity bounds** (I-017 quantified): 102,332 holdout rows (18.7%) with opposite-label identical-feature twins; ADR ∈ [0.8292, 0.9354], FPR ∈ [0.2074, 0.4020]; any-label cross count 31,999 matches audit | DONE 2026-12-04 | `results/label_ambiguity_report.{json,md}` |
| Prerequisite checker / study-freeze verifier / fixture generator | DONE | `results/reproduction_prerequisites.txt` (all required OK) |
| Test suite | DONE — see §4 for ACTUAL counts | `results/pytest_output.txt` |
| Docs (10) + README + claims register | DONE | `docs/` |
| CI workflow (fmt/clippy/test/build locked + pytest + integration) | WRITTEN (not executed on GitHub) | `.github/workflows/ci.yml` |
| Makefile, Dockerfile, pinned requirements | DONE | root files |

## 2. What is PARTIAL / NOT PERFORMED (explicit)

| Item | Status |
|---|---|
| External review (code/threat model/protection) | NOT PERFORMED |
| HIL testing | NOT PERFORMED (plan only: `docs/external_review_and_hil.md`) |
| Real-dataset detector evaluation / independent holdout execution | **PERFORMED 2026-12-04** for CIC-IDS2017 (single benchmark; second benchmark + external review still missing) |
| ToN-IoT historical result | RETIRED / UNVERIFIABLE — no number reproduced or endorsed |
| LOIC analysis | TOOLING + DOCS ONLY — never claimed complete |
| Private curator input script (`curator_private_input.py`) | NOT IN RELEASE (private network inputs excluded) |
| CI execution on GitHub | NOT RUN here (local equivalents run: fmt, clippy, cargo test, pytest) |
| Release-mode Rust build/benchmark | NOT DONE (debug build used for measurements) |
| Key management beyond public test key | NOT IMPLEMENTED |
| Protection coordination study / reviewed relay | NOT DONE (model labeled idealized/unreviewed) |

## 3. Headline SIMULATED results (this build, 2026-12-04)

Full tables: `docs/results.md`. Raw: `results/controller_comparison.json`.

- Medium fault: deficit **0.4797 pu·s** with STATCOM control vs **0.5785**
  protection-only (−17%); 5 actions, 5 verified simulated acks, no trip.
- Severe fault: trip at t = 3.5 s, nadir 0.77599 (all variants; device
  cannot prevent the trip given delay + envelope).
- Two-reading bias: local/corroborated **4 false actions**; witness **0**
  (10 corroboration blocks); gated variants 0 (10 cyber blocks).
- All-three bias: witness still **4 false** — documented failure (L1).
- Fault + cyber alert: gated variants **0 actions / 9 blocks**, deficit
  penalty **+0.0988 pu·s** vs acting through the alert (availability cost).
- Missing/stale/bad witness: 3-reading controllers block **8 useful**
  actions during fault.
- Healthy: 0 actions for every variant.

## 4. Test status (ACTUAL — captured, not aspirational)

- `results/pytest_output.txt` — **`240 passed in 5.00s`** (`python -m pytest -q`,
  gate binary present → zero skips in the prepared workspace; +17 Tier-1
  analysis tests, +9 certified/conformal, +3 gate model check,
  +5 Byzantine quorum, +14 fusion).
- `results/cargo_test_output.txt` — `cargo test --locked`: **20 passed**
  (17 unit + 3 cross-language).
- `results/rustfmt_output.txt` — `cargo fmt --check: CLEAN (no diffs)`.
- `results/clippy_output.txt` — `cargo clippy --all-targets --locked -- -D warnings`
  finished clean (no warnings).
- `make all-checks` → **ALL CHECKS PASSED** (prereq + fmt + lint + test-rust + test).
- Fresh ZIP extract without the gate: `228 passed, 12 skipped` (visible skip
  reasons); after `cargo build --locked --bins`: `240 passed` (validated
  2026-12-04 on the v0.2.1 extract; v0.3.0 extract re-validated on
  2026-12-05 — see CHANGELOG).

## 5. Deliverables checklist

- [x] Project folder (this repository)
- [x] README with setup/run/test instructions
- [x] Test output with ACTUAL results (`results/*output*.txt`)
- [x] SHA-256 of the ZIP (`SHA256SUMS.txt` after `make zip`)
- [x] Precise list of missing/not-performed items
      (`docs/claims_and_evidence.md` §2–3, §1 of this file, `docs/limitations.md`)
- [x] ZIP excludes raw external datasets, private captures, secrets, build
      artifacts (`scripts/package_project.sh` manifest)

## 6. Next steps (priority order)

1. Independent review (R1/R4 in `docs/external_review_and_hil.md`).
2. Second real benchmark for cross-dataset generalization; deployment-threshold review (current FPR 0.219 at the frozen Youden point).
3. Protection review; replace fictional device config with vendor data.
4. HIL campaign when a rig exists (separate report required).
5. Release-build gate + performance pass (optional).

## 7. Progress — 2026-12-05 (improvement batch, v0.6.0)

- [x] **Pooled cross-year training experiment** (probe whether joint
      2017+2018 training lifts the in-domain 2018 scores that transfer
      validation showed collapse — evidence only, unpromoted;
      `results/pooled_training.{json,md}`)
- [x] **Drift monitoring plan + tool** (I-015 cond 2 / I-020 cond 2,
      claim C34): `docs/drift_monitoring_plan.md`,
      `scripts/monitor_drift.py`
- [x] **Model card** for the governed reference (I-019 cond 4, claim
      C34): `docs/model_card.md` — pending owner signature
- [x] **One-shot reproduction** `scripts/reproduce_all.sh`
      (--quick/--full → results/repro/)
- [x] Memo addenda (I-015 §4a, I-019 §5 status), ISSUES condition
      updates, claim C34 (+C35 pooled), tests (26 files)
- [x] Human governance sign-off — **APPROVED 2026-12-05** (owner,
      recorded in memo I-015 §5 + I-019 §6): keep frozen-Youden
      default + register conformal 0.777959 as low-FPR mode +
      commission retraining as backlog; RF/MLP rejected, I-019 keep
      open, claims single-benchmark scope
- [ ] Run drift monitor on schedule (ops); retraining project
      (backlog, per signed decisions)

## 8. Progress — 2026-12-05 (review-response batch, v0.6.2)

- [x] All 12 review items addressed (SHA256SUMS/STATUS generated at
      package time, bare-run defaults everywhere, `make demo`,
      `make setup` venv+lockfile, outputs default to results/repro/,
      volatile fields stripped + `diff_results.py`, CI documented
      honestly as not-yet-executed, stale-witness guidance + I-022,
      Hypothesis property tests + longer/noisier tests, one-page
      summary)
- [x] **RF in-domain promotion SIGNED** (I-019 §6a amendment): FPR
      0.005140 / ADR 0.994290, conditions re-run (claim C36); frozen
      logistic stays certified reference; transfer still rejected
- [x] GC strike #5 recovered (raw data, data/real byte-identical,
      frozen model exact, rustup, git re-init)
- [ ] Human: retraining project for a transfer-capable model (backlog);
      drift-monitor cadence (ops)


## 9. Progress — 2026-12-06 (post-wipe recovery, v0.6.3)

- [x] Workspace wipe #2 recovered byte-identical: raw days (HF mirror),
      data/real (hash-pinned), frozen logistic (exact hash), RF package
      (3rd exact reproduction), Rust toolchain, git history
- [x] Drive redundancy: release zip + data/real tarball + git bundle
- [x] ruff adopted (curated `ruff.toml`, all checks pass); coverage
      measured (core 92–98%, total 57% in `results/coverage_report.txt`)
- [x] CI steps executed locally + recorded (`docs/ci_local_execution.md`);
      hosted run still requires owner push (owner_checklist §5)
- [x] HIL staged realism ladder S1–S5 documented (PLAN ONLY, §3a)
- [x] Drift-monitor audit: all-row dev↔holdout D=0.2404 measured vs
      benign-referenced thresholds → wording corrected, **I-024** open;
      manuscript §7 updated
- [x] Manuscript absorbs C36 + new reproducibility text (C23–C36)
- [ ] Human: GitHub push (badge becomes truthful), HIL ladder S1+,
      external review (R1–R5), retraining oversight (I-015 §5b),
      monitor I-024 before any ops cadence

## 10. Progress — 2026-12-06 (four-track package, v0.7.0)

- **Track A — transfer v2 (pre-registered → executed):**
  `docs/transfer_v2_protocol.md` locked before any 2018 access;
  2017-only LODO CV selected `T4_rf_quantile_v2`
  (`results/transfer_v2_cv.md`); **single locked Wednesday-2018 read
  executed once** (1,048,575 valid rows, sha256 a5f4a1c2689e0aa6…):
  selected candidate **ADR 0.000000 @ FPR 0.000094** (AUC 0.8438) —
  **success bar NOT MET**, `promotion: not_performed`, negative-transfer
  record extended (**C38**). All four candidates reported
  (`results/transfer_v2_2018.{json,md}`).
- **Track B — paper:** `paper/manuscript.md` → `paper/manuscript.tex`
  (hand-rolled IEEE via `scripts/md2tex.py`, Overleaf-ready),
  figures fig1–fig8 (`paper/figures/`, Okabe-Ito, PDF+PNG),
  hostile `docs/simulated_review.md` (SIMULATED, not peer review).
- **Track C — S1 networked gate:** daemon + UDP/TCP loopback campaign
  re-run on final code: match=True, p50 0.043 ms, p99 0.824 ms
  (`results/s1_networked_gate.{json,md}`); `make s1`;
  `scripts/s2_netem.sh` ready for second-machine tc/netem (user).
- **Track D — gate verification:** `make bench` (n=100,000,
  `results/gate_latency_benchmark.json`), `make fuzz` (2,000,000
  deterministic mutation cases, seed 20261206, panics=0,
  `results/gate_fuzz_report.json`), composition lemma **C37**
  (`docs/safety_case.md` §7).
- **Verification (measured):** pytest **263 passed**; cargo test
  **17 passed**; ruff **clean**; clippy **0 warnings**; coverage
  TOTAL **93%** (scope: package code, tests/scripts omitted;
  detection 78–100%, control 79–100%, grid_sim 92–98%).
- **Claims:** C1–C38. Open non-blocking: I-024 (drift mode), I-025
  (user-side items), HIL external (standing).

