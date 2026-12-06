# Experimental Methods

Reproducible, matched, simulation-only experiments. Every number quoted in
`docs/results.md` comes from the commands below on this repository.

## 1. Environment (as executed 2026-12-04)

- Python 3.13.18; numpy 2.3.5; pandas 2.2.3; scikit-learn 1.6.1;
  scipy 1.17.1; pytest 9.0.3; `OPENBLAS_NUM_THREADS=1`.
- Rust 1.100.1 (rustup stable); `Cargo.lock` committed; all cargo commands
  use `--locked`.
- OS: Linux x86-64 (sandbox). No network needed for tests after install.

## 2. Fixed experiment configuration

| Parameter | Value | Where |
|---|---|---|
| Integration step `dt` | 0.25 s | `RunConfig.dt` |
| Scored duration | 20 s (faults at t = 3.0 s) | `RunConfig.duration_s` |
| Warm-up | `warmup_until_s = 0` (plant-only, `t ∈ [−8,0)`), NO decisions/metrics/trace | `RunConfig` |
| Decision threshold / hysteresis | 0.91 / 0.90 pu (on primary V18) | `DecisionPolicy` |
| Vref increment / bounds | 0.01 pu / [1.00, 1.05] | `DecisionPolicy` + protocol envelope |
| Dwell / cooldown | 2.0 s / 2.0 s | `DecisionPolicy` |
| Corroboration tolerance | 0.01 pu (pairwise spread; 2-reading: abs diff) | `control/witness.py` |
| FDIA thresholds | χ² > 25.0; ref tol 0.01 pu; max age 1.0 s | `detection/fdia_detector.py` |
| Seeds | scenario seed = first 4 hex of sha256("griddefender:<name>") → xor 20261204; fixture seed 20261204 | `runner.py`, `make_fixture_data.py` |
| Variants | protection_only, local, corroborated, witness, rust_gated, rust_gated_witness | `VARIANTS` |
| Scenarios | 18 (see `build_scenarios()`; frozen v0.2 battery was 15 — `sensor_bias_0005/0007/0010` added for Tier-2 #6) | `runner.py` |
| Gate binary | `grid_defender_core/target/debug/guarded_simulation` (debug build) | `RunConfig.gate_bin` |

**Matched-comparison guarantees** (enforced by tests):

- identical scenario schedules, seeds, warm-up, dt, duration, thresholds;
- pre-fault trace (t ≤ 2.5 s) byte-identical across variants
  (`test_matched_baseline_is_identical_across_variants`);
- same metric code path for every variant.

## 3. Metrics (defined once, used everywhere)

| Metric | Definition |
|---|---|
| `voltage_nadir_pu` | min true V18 over scored window |
| `integrated_voltage_deficit_pu_s` | Σ max(0, v_pre − V18_true)·dt, v_pre = V18 at warm-up end; 0 if never below |
| `actions` | controller setpoint changes actually applied to the device |
| `acks_verified` | simulated acks that passed binding + MAC checks |
| `false_actions` | `actions` in `NO_FAULT_SCENARIOS` (healthy, all bias scenarios) |
| `blocked_useful_actions` | proposals blocked (perception/corroboration/cyber) **while true V18 < threshold in a fault scenario** |
| `cyber_blocks` | decision opportunities blocked by FDIA/cyber policy |
| `perception_blocks` | stale/missing reading blocks |
| `trips`, `trip_time_s` | protection operation count/time |
| `disconnected_energy_kwh` | bus-18 nominal load × trip duration (0.1 MW base) |
| `journal_failures` | failed intent/bind/ack operations (includes ack rejections) |
| `gate_rejections` | gate denials (gated variants) |
| `unscored` | infrastructure failure flag (gate binary/journal/power flow) — see below |

**Unscored policy:** infrastructure failures set `unscored=true` (metrics not
interpretable). Ack/actuator rejections are *experiment outcomes*: counted in
`journal_failures` and `unscored_reasons`, but the run's voltage metrics
remain scored (the plant response is still measured). Detection records with
invalid inputs are `unscored` at row level and never enter denominators.

## 4. Commands executed (reproduce exactly)

```bash
# 0. one-time
pip install -r requirements.txt
cd grid_defender_core && cargo build --locked --bins && cargo test --locked && cd ..

# 1. tests (ACTUAL output captured in results/pytest_output.txt)
OPENBLAS_NUM_THREADS=1 python -m pytest -q

# 2. single run (optional inspection)
python scripts/run_simulation.py --variant rust_gated_witness \
    --scenario medium_fault --journal-path results/demo_journal.db \
    --gate-state-path results/demo_gate_state.json
python scripts/inspect_action_journal.py results/demo_journal.db

# 3. matched controller comparison (6 x 18 = 108 runs today;
#    the frozen v0.2 results in results/ were 6 x 15 = 90 runs)
OPENBLAS_NUM_THREADS=1 python scripts/compare_controllers.py
#   -> results/controller_comparison.{json,csv,md}

# 4. common-bias / witness experiment
OPENBLAS_NUM_THREADS=1 python scripts/evaluate_common_bias.py
#   -> results/common_bias_experiment.{json,md}

# 5. detector tooling on SYNTHETIC fixtures (NOT performance evidence)
python scripts/make_fixture_data.py                      # regenerate fixtures
python scripts/curator_split_audit.py \
    --split dev=data/fixtures/synthetic_dev.csv \
    --split holdout=data/fixtures/synthetic_holdout.csv \
    --out results/curator_split_audit_report.json
python scripts/locked_logistic_holdout.py \
    --model results/frozen_models/ddos_logistic_fixture.json \
    --expected-model-sha256 <sha256 of that file> \
    --data data/fixtures/synthetic_holdout.csv \
    --benign-exposure-hours 2.0 \
    --out results/locked_holdout_fixture_report.json

# 6. reproduction prerequisites
python scripts/check_reproduction_prerequisites.py
```

Equivalent `make` targets: `make test`, `make test-rust`, `make compare`,
`make common-bias`, `make prereq`, `make all-checks`.

## 4a. REAL-dataset pipeline (executed 2026-12-04)

```bash
# 0. acquire raw day-CSVs (external; NOT shipped in the ZIP)
#    https://huggingface.co/datasets/bvk/CICIDS-2017  (monday..friday.csv)
#    verify: sha256 must equal the mirror LFS oids (script refuses otherwise)

# 1. curator preparation (provenance check, mapping, environment split)
python scripts/prepare_real_dataset.py --raw-dir /path/to/raw
#    -> data/real/cicids2017_{dev,holdout}.csv + cicids2017_manifest.json

# 2. split audit (BEFORE training)
python scripts/curator_split_audit.py \
    --split dev=data/real/cicids2017_dev.csv \
    --split holdout=data/real/cicids2017_holdout.csv \
    --out results/real_split_audit_report.json

# 3. train + freeze on DEV ONLY (numpy full-batch logistic, Youden-J on
#    dev validation, holdout never read)
python scripts/train_frozen_real.py \
    --dev data/real/cicids2017_dev.csv \
    --out results/frozen_models/ddos_logistic_cicids2017.json

# 4. locked holdout scoring + bootstrap CIs
python scripts/evaluate_real_holdout.py \
    --model results/frozen_models/ddos_logistic_cicids2017.json \
    --data data/real/cicids2017_holdout.csv \
    --manifest data/real/cicids2017_manifest.json \
    --out results/real_holdout_report
```

## 4b. Repeated-trial statistics (executed 2026-12-04)

```bash
python scripts/statistical_analysis.py --trials 20 --noise-std 0.005
#    -> results/statistical_report.{json,md}   (480 runs, paired design)
```

- Trials differ ONLY by a per-trial noise salt; all six variants within a
  trial share the identical noise stream (paired).
- σ = 0.005 pu chosen to elicit decision-level variability near the 0.91
  threshold (the baseline single-run experiments use σ = 0.001 pu).
- Reported: mean/SD/95% t-CI per cell; paired Δ vs protection-only with CI,
  Cohen's dz, Wilcoxon signed-rank + Holm across variants per scenario.

## 5. Statistical honesty

- **No population claims.** The 18 scenarios (15 in the frozen v0.2
  battery) are a hand-built stress set (selected demonstrations),
  not a random sample of operating conditions.
- The §1 matched-comparison table cells are single deterministic runs
  (seeded); repeated-trial variance for the four-scenario subset is
  reported separately in §4 (`results/statistical_report`, C16) with
  95% t-CIs, Cohen's dz, and Wilcoxon + Holm.
- Comparisons are paired by construction (matched traces); differences quoted
  are exact outputs of this build on this date.
- Synthetic detector metrics validate tooling only (see data protocol).

## 6. Threats to validity (summary)

Construct: voltage deficit is a proxy for service quality, not a safety
metric. Internal: idealized relay, simplified device. External: simulation
gap to real feeders/devices/communication is unquantified (no HIL — see
`external_review_and_hil.md`). Reproducibility: all seeds/commands pinned;
environment pinned in `requirements.txt` + `Cargo.lock`.
