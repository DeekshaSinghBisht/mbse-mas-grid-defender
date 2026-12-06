# Drift monitoring plan (I-015 re-entry condition 2)

Status: PLAN + TOOL ready; operation belongs to the owner (ops).
Tool: `scripts/monitor_drift.py` (per-feature KS + score KS vs the
frozen baseline; verdicts OK/WARN/FAIL at D ≤ 0.05 / ≤ 0.10 / > 0.10 —
heuristics calibrated on observed project drift, NOT guarantees).

## 1. What is monitored

- **Feature drift:** the six frozen features of incoming batches vs
  the CIC-IDS2017 dev baseline (two-sample KS per feature).
- **Score drift:** the frozen model's score distribution on the
  incoming batch vs baseline (catches model-facing drift even when
  individual features move mildly).
- **Labels (when available):** FPR/ADR recomputation under the locked
  protocol (`scripts/evaluate_real_holdout.py`) — the only number
  that may be quoted after a WARN/FAIL cycle.

## 2. Cadence

| trigger | action |
|---|---|
| every new batch/day of traffic scored | run `monitor_drift.py`; log verdict |
| WARN | investigate source change; re-run locked evaluation; do NOT quote old rates |
| FAIL | STOP operational use of quoted rates; governance re-review (memo i015 condition) |
| any model/threshold change | full re-run of Tier-1 + cross-dataset protocol, new model card version |

## 3. Threshold rationale (honest)

- Observed in-benchmark drift (BENIGN population): dev↔holdout KS
  D = 0.0262; note the monitor's ALL-ROW feature KS reaches D = 0.2404
  on dev↔holdout (attack-mixture shift; I-024) — thresholds above are
  benign-referenced heuristics. Per-day up
  to 0.063 on some features in per-day analysis) — so 0.05 warns near
  the known natural variation and 0.10 flags clearly-foreign input.
- These are OPERATING HEURISTICS. They are not hypothesis tests with
  guaranteed error rates; the sample-size-limited p-values are
  reported alongside for information only.

## 4. Ownership

- Sandbox/CI: the tool runs in `scripts/reproduce_all.sh` as a smoke
  check (baseline vs holdout → expected OK/WARN).
- Production: the owner wires it to the real ingest path; FAILURE to
  run it is an ops gap, not a repo gap.
- Governance link: two consecutive WARNs or any FAIL without
  re-approval voids the right to quote any ADR/FPR figure (extends
  governance_memo_i015.md condition 2).

## 5. Known limitations

- KS on 6 features cannot detect covariate shifts inside the null
  space of the model (score KS mitigates).
- Label shift (class priors moving) is not detected without labels —
  flagged as an open monitoring gap.
- Baseline is 2017-specific; after any approved model change the
  baseline must be regenerated with it (same version as the model
  card).
