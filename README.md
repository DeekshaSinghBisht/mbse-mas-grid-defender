# MBSE MAS Grid Defender

**Status: v0.7.0** — four-track package: transfer-v2 pre-registration and its executed 2018 single read (bar NOT met, C38), IEEE manuscript + 8 figures, S1 networked gate, gate latency/fuzz evidence, composition lemma (C37). Claims C1–C38. See `CHANGELOG.md`.

**Simulation-only research prototype** combining an IEEE 33-bus distribution
grid simulation, cyber detection (FDIA + DDoS-style flow features), a
multi-agent control path with audit/recovery journaling, and a Rust safety-gate
prototype — with matched controller comparisons and an independent
detector-evaluation workflow.

> **Safety and evidence notice (read first).**
> - Nothing in this repository connects to real equipment. **No HIL testing,
>   independent validation, manufacturer calibration, engineering approval,
>   or standards compliance** has been performed or is claimed.
> - A verified acknowledgment here is a **simulated** ack — never physical
>   proof of delivery or application.
> - Experimental numbers are **simulated outputs of hand-built scenarios**;
>   they are not population-level evidence.
> - The device configuration is **fictional** (`config/hypothetical_statcom.json`).
> - The historical **ToN-IoT result is retired/unverifiable**; **LOIC work is
>   tooling + docs only**, never claimed complete.

## Repository layout

```
grid_sim/            IEEE 33-bus plant: BFS power flow (+ NR cross-check),
                     STATCOM (delay/droop/ramp/limits), idealized protection,
                     sensors, disturbances
detection/           Frozen feature order, FDIA detector, DDoS flow detector,
                     training helpers, LOCKED evaluation (null-not-zero)
control/             perception → witness corroboration → decision (dwell/
                     cooldown/envelope) → safety gate → simulated actuator →
                     SQLite journal (intent/bind/ack, 5 states, fail-closed)
grid_defender_core/  Rust safety gate: canonical protocol, HMAC domain
                     separation, replay-protected persisted sequence state,
                     mocked actuator, cross-language fixture tests
scripts/             run_simulation, compare_controllers, evaluate_common_bias,
                     curator_split_audit, locked_logistic_holdout,
                     inspect_action_journal, check_reproduction_prerequisites,
                     verify_study_freeze, make_fixture_data, package_project,
                     certified_robustness, conformal_threshold,
                     gate_model_check, byzantine_quorum, evaluate_fusion,
                     evaluate_cross_dataset, evaluate_fdia_nullspace,
                     evaluate_quorum_physics_gate, evaluate_liveness_rescue,
                     evaluate_candidates_cross_dataset, evaluate_pooled_training,
                     evaluate_rf_in_domain, monitor_drift, reproduce_all,
                     diff_results, train_frozen_real, train_baselines
tests/               pytest suite (unit + integration + cross-language)
config/              FICTIONAL STATCOM parameters (explicitly labeled)
data/fixtures/       SYNTHETIC tool-testing CSVs (seed 20261204) — not evidence
results/             Experiment outputs + captured test logs
docs/                architecture, threat_model, safety_case,
                     claims_and_evidence, data_protocol,
                     independent_holdout_protocol, device_model,
                     experimental_methods, results, limitations,
                     external_review_and_hil
```

## Setup

Requirements: Python ≥ 3.10 (tested 3.13) and Rust stable with `cargo`
(tested 1.100.1). ~2 GB RAM; no network needed after dependency install.

```bash
# Python dependencies — use the venv target (avoids global-site
# dependency conflicts; also writes requirements.lock.txt)
make setup
source .venv/bin/activate       # optional; system python also works if deps present

# Rust safety-gate binaries (locked to Cargo.lock)
cd grid_defender_core
cargo build --locked --bins        # -> target/debug/guarded_simulation, grid_defender
cargo test --locked                # 20 tests incl. cross-language battery
cd ..

# Or the ONE-SHOT entry point (build + tests + simulation + gate check):
make demo
```

Optional one-time: `python3 scripts/make_fixture_data.py` regenerates the
SYNTHETIC tool-testing fixtures (already committed).

## Run

```bash
# Check every reproduction prerequisite (prints a report)
python3 scripts/check_reproduction_prerequisites.py

# Single matched run (JSON to stdout)
python3 scripts/run_simulation.py --variant local --scenario medium_fault
python3 scripts/run_simulation.py --list

# Persist a journal + gate state, then inspect them read-only
python3 scripts/run_simulation.py --variant rust_gated_witness \
    --scenario medium_fault --journal-path results/demo_journal.db \
    --gate-state-path results/demo_gate_state.json
python3 scripts/inspect_action_journal.py results/demo_journal.db
#    -> read-only status; can_authorize_action is hard-coded false;
#       delivery/physical application always reported "unknown"

# Matched comparison: 6 variants x scenarios (frozen v0.2 results were
# the 15-scenario battery; build_scenarios() now has 18 — three added
# for Tier-2 #6) -> results/controller_comparison.*
python3 scripts/compare_controllers.py

# Common-bias / witness experiment -> results/common_bias_experiment.*
python3 scripts/evaluate_common_bias.py

# ---- REAL-dataset locked evaluation (CIC-IDS2017; raw data NOT shipped) ----
#   acquire monday..friday.csv from https://huggingface.co/datasets/bvk/CICIDS-2017
python3 scripts/prepare_real_dataset.py --raw-dir /path/to/raw
python3 scripts/curator_split_audit.py \
    --split dev=data/real/cicids2017_dev.csv \
    --split holdout=data/real/cicids2017_holdout.csv \
    --out results/real_split_audit_report.json
python3 scripts/train_frozen_real.py \
    --dev data/real/cicids2017_dev.csv \
    --out results/frozen_models/ddos_logistic_cicids2017.json
python3 scripts/evaluate_real_holdout.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --data data/real/cicids2017_holdout.csv \
    --manifest data/real/cicids2017_manifest.json \
    --out results/real_holdout_report

# Repeated-trial statistics for the controller comparison (paired, 20 trials)
python3 scripts/statistical_analysis.py --trials 20 --noise-std 0.005

# ---- Tier-1 analyses on the real split (all dev-only thresholds; no promotion)
python3 scripts/evaluate_real_perday.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --dev data/real/cicids2017_dev.csv \
    --holdout data/real/cicids2017_holdout.csv \
    --out results/perday_drift_report
python3 scripts/train_baselines.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --dev data/real/cicids2017_dev.csv \
    --holdout data/real/cicids2017_holdout.csv \
    --out results/baseline_comparison
python3 scripts/calibration_report.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --dev data/real/cicids2017_dev.csv \
    --holdout data/real/cicids2017_holdout.csv \
    --out results/calibration_report
python3 scripts/label_ambiguity_bounds.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --dev data/real/cicids2017_dev.csv \
    --holdout data/real/cicids2017_holdout.csv \
    --out results/label_ambiguity_report

# ---- Tier-2 analyses (real-data: #5/#7 on the locked split; #6/#8/#9
#      SIMULATED or machine-checked; no promotion of anything)
python3 scripts/certified_robustness.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --data data/real/cicids2017_holdout.csv \
    --out results/certified_robustness
python3 scripts/conformal_threshold.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --dev data/real/cicids2017_dev.csv \
    --holdout data/real/cicids2017_holdout.csv \
    --manifest data/real/cicids2017_manifest.json \
    --out results/conformal_threshold
python3 scripts/evaluate_fusion.py --out results/fusion_experiment
python3 scripts/gate_model_check.py --out results/gate_model_check
python3 scripts/byzantine_quorum.py --out results/byzantine_quorum
# Second benchmark (I-016): frozen 2017 model on CSE-CIC-IDS2018,
# locked/no-tuning; needs the downloaded day-CSVs in --raw-dir
python3 scripts/evaluate_cross_dataset.py \
    --raw-dir /home/user/realdata2018 \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --out results/cross_dataset_2018
# Adversary upgrade: null-space FDIA vs layered detector; I-020
# physics-gated quorum (both SIMULATED)
python3 scripts/evaluate_fdia_nullspace.py --out results/fdia_nullspace
python3 scripts/evaluate_quorum_physics_gate.py \
    --out results/quorum_physics_gate
# Elevation batch: liveness rescue (device-Q) + I-019 candidate
# slate cross-dataset validation (evidence only, no promotion)
python3 scripts/evaluate_liveness_rescue.py --out results/liveness_rescue
python3 scripts/evaluate_candidates_cross_dataset.py \
    --dev data/real/cicids2017_dev.csv \
    --raw-dir /home/user/realdata2018 \
    --reference results/cross_dataset_2018.json \
    --out results/candidate_cross_dataset
# Improvement batch (0.6.0): governance tooling — drift monitor +
# plan, model card, pooled cross-year training experiment (evidence
# only, unpromoted), one-shot reproduction orchestrator
python3 scripts/monitor_drift.py \
    --reference data/real/cicids2017_dev.csv \
    --candidate data/real/cicids2017_holdout.csv \
    --out results/drift_smoke
python3 scripts/evaluate_pooled_training.py --out results/pooled_training
bash scripts/reproduce_all.sh --quick    # fmt+clippy+pytest+5 analyses

# Detector tooling on SYNTHETIC fixtures (NOT performance evidence)
python3 scripts/curator_split_audit.py \
    --split dev=data/fixtures/synthetic_dev.csv \
    --split holdout=data/fixtures/synthetic_holdout.csv \
    --out results/curator_split_audit_report.json
python3 scripts/locked_logistic_holdout.py \
    --model results/frozen_models/ddos_logistic_fixture.json \
    --expected-model-sha256 "$(python3 -c "from detection.evaluate import sha256_file;print(sha256_file('results/frozen_models/ddos_logistic_fixture.json'))")" \
    --data data/fixtures/synthetic_holdout.csv \
    --benign-exposure-hours 2.0 \
    --out results/locked_holdout_fixture_report.json

# Verify a study-freeze manifest (tamper/missing detection + custody caveat)
python3 scripts/verify_study_freeze.py          # demo manifest (fixtures)
python3 scripts/verify_study_freeze.py path/to/freeze_manifest.json
```

## Test

```bash
# Python suite (set OPENBLAS_NUM_THREADS=1 to avoid thread oversubscription)
OPENBLAS_NUM_THREADS=1 python3 -m pytest -q
# ACTUAL captured output: results/pytest_output.txt

# Rust suite: format, lints, tests, build — all locked
cd grid_defender_core
cargo fmt --check
cargo clippy --all-targets --locked -- -D warnings
cargo test --locked
cargo build --locked --bins
# ACTUAL captured output: results/cargo_test_output.txt, results/clippy_output.txt

# Or everything:
make all-checks     # prereq + fmt-check + lint + test-rust + test
```

The cross-language tests (`tests/test_cross_language.py`,
`grid_defender_core/tests/cross_language.rs`) require the built
`guarded_simulation` binary; they **skip with a visible reason** when it is
absent (never silently pass).

## CI

`.github/workflows/ci.yml` runs three jobs: Python (compile, pytest),
Rust (`cargo fmt --check`, `clippy -D warnings`, `test`, `build`, all
`--locked`), and an integration job that builds the gate first so the Python
cross-language tests execute unskipped.

**Status: authored, NOT yet executed** — this sandbox has no GitHub
remote or `gh` CLI (ISSUES I-010), so the workflow cannot be pushed or
run from here. It activates on the first push to a GitHub remote;
until then `make all-checks` is the authoritative local gate. A badge
can be uncommented once the repository exists:

```markdown
<!-- ![CI](https://github.com/<owner>/<repo>/actions/workflows/ci.yml/badge.svg) -->
```

## Key commands cheat-sheet

| Task | Command |
|---|---|
| **One-shot demo (newcomer start)** | `make demo` |
| One-shot reproduce (quick) | `bash scripts/reproduce_all.sh --quick` |
| Diff two result JSONs (ignores run metadata) | `python3 scripts/diff_results.py A.json B.json` |
| List variants/scenarios | `python3 scripts/run_simulation.py --list` |
| Rebuild gate | `make gate` |
| S1 networked gate campaign (UDP/TCP loopback) | `make s1` |
| Gate latency benchmark | `make bench` |
| Gate deterministic fuzzing (2M cases) | `make fuzz` |
| Full check suite | `make all-checks` |
| Regenerate synthetic fixtures | `make fixtures` |
| Package release ZIP | `make zip` (uses `scripts/package_project.sh`) |

## Configuration of record

- `config/hypothetical_statcom.json` — **FICTIONAL** STATCOM parameters
  (Vref 1.00–1.05 pu, 60 Hz, 0.5 s delay, 3 MVAr/pu droop, 0–0.6 MVAr,
  0.5 s lag, 0.3 MVAr/s ramp, 0.25 s step) with metadata labels.
- Frozen DDoS feature order (in code): `flow_duration, tot_fwd_pkts,
  tot_bwd_pkts, flow_pkts_s, pkt_len_mean, syn_flag_cnt` — threshold lives in
  the frozen model JSON, never retuned at evaluation time.
- Test HMAC key `TEST_KEY_HEX` (in source) is for fixtures/tests only.

## Evidence and honesty

- **One-page summary (start here):** `docs/ONE_PAGE_SUMMARY.md`
- Claims register (what is proven, retired, or missing):
  `docs/claims_and_evidence.md` (C1–C36)
- Limitations & known issues: `docs/limitations.md`, `ISSUES.md`
- Status snapshot: `PROJECT_STATUS.md`
- Model card (governed reference + RF in-domain): `docs/model_card.md`
- Literature positioning / SOTA table (incl. QuanFraud): `docs/related_work.md`
- Reproducibility: `docs/experimental_methods.md` (exact commands + config)
- Governance decisions (no promotion; awaiting human signature):
  `docs/governance_memo_i015.md`, `docs/governance_memo_i019.md`
- Owner checklist (all remaining EXTERNAL actions):
  `docs/owner_checklist.md`
- Manuscript (hand-rolled IEEE, preprint stage, NOT peer reviewed):
  source `paper/manuscript.md` -> compile `paper/manuscript.tex` on
  Overleaf (render: `python3 scripts/md2tex.py paper/manuscript.md
  paper/manuscript.tex`); figures in `paper/figures/` (fig1-fig8);
  captions `paper/figure_captions.md`. Superseded earlier draft:
  `paper/tier2_manuscript.md`. Simulated hostile review:
  `docs/simulated_review.md` (SIMULATED, not peer review).

## License / use

Research prototype for simulation studies. Not for operational use, not for
safety-related decisions, not for compliance evidence.
