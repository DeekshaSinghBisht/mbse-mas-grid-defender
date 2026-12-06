#!/bin/bash
# One-shot reproduction orchestrator (v0.6.0).
#
#   scripts/reproduce_all.sh           # quick: gates + deterministic
#                                      #   analyses (no raw data needed)
#   scripts/reproduce_all.sh --full    # + locked data analyses
#                                      #   (needs data/real + raw dirs)
#
# Deterministic seeds everywhere: scientific fields reproduce exactly;
# `wall_time_s` fields legitimately differ run-to-run. Outputs go to
# results/repro/ so release evidence in results/ is never clobbered.
# Exit: 0 = all green, 1 = at least one failure.
set -u
cd "$(dirname "$0")/.."
export PATH="$HOME/.cargo/bin:$PATH"

MODE="${1:---quick}"
FAIL=0
run() {
  echo ">>> $*"
  if ! "$@"; then
    echo "FAILED: $*"
    FAIL=1
  fi
}
mkdir -p results/repro

echo "== gates =="
run make -s fmt
run bash -c 'cd grid_defender_core && cargo clippy -p grid_defender_core --all-targets -- -D warnings'
run python3 -m pytest -q tests/

echo "== deterministic analyses (seeded, no raw data) =="
run python3 scripts/gate_model_check.py --out results/repro/gate_model_check
run python3 scripts/byzantine_quorum.py --out results/repro/byzantine_quorum
run python3 scripts/evaluate_fdia_nullspace.py --out results/repro/fdia_nullspace
run python3 scripts/evaluate_liveness_rescue.py --out results/repro/liveness_rescue
run python3 scripts/evaluate_quorum_physics_gate.py --out results/repro/quorum_physics_gate

if [ "$MODE" = "--full" ]; then
  echo "== locked data analyses (raw data required) =="
  run python3 scripts/certified_robustness.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --data data/real/cicids2017_holdout.csv \
      --out results/repro/certified_robustness
  run python3 scripts/conformal_threshold.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --manifest data/real/cicids2017_manifest.json \
      --out results/repro/conformal_threshold
  run python3 scripts/evaluate_fusion.py --out results/repro/fusion_experiment
  run python3 scripts/evaluate_cross_dataset.py \
      --raw-dir /home/user/realdata2018 \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --out results/repro/cross_dataset_2018
  run python3 scripts/evaluate_candidates_cross_dataset.py \
      --dev data/real/cicids2017_dev.csv \
      --raw-dir /home/user/realdata2018 \
      --reference results/cross_dataset_2018.json \
      --out results/repro/candidate_cross_dataset \
      --model-cache /home/user/candidate_models_cache.pkl
  run python3 scripts/evaluate_pooled_training.py \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --raw-dir /home/user/realdata2018 \
      --test-file Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv \
      --out results/repro/pooled_training
  run python3 scripts/monitor_drift.py \
      --baseline data/real/cicids2017_dev.csv \
      --incoming data/real/cicids2017_holdout.csv \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --out results/repro/drift_check
fi

if [ "$FAIL" -eq 0 ]; then
  echo "REPRODUCE_ALL ($MODE): ALL GREEN"
else
  echo "REPRODUCE_ALL ($MODE): FAILURES — see above"
  exit 1
fi
