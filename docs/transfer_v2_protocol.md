# Transfer-v2 retraining campaign — pre-registered protocol

**Status: PROTOCOL LOCKED before any 2018 read for these candidates.**
Commissioned by governance: I-015 §5b (transfer-capable retraining) +
I-019 §6 (transfer remains rejected until evidence exists).
Written 2026-12-06, before `train_transfer_v2.py eval2018` was ever
executed. The 2017-only phase (`cv`) may run before or after this
file; the 2018 phase REFUSES to run without a freeze artifact produced
by `cv`.

## 1. Data discipline

- **Development data only:** `data/real/cicids2017_dev.csv`
  (monday–thursday, 1,552,414 rows, sha256 pinned in
  `data/real/cicids2017_manifest.json`).
- **2018 is never used for:** feature design, model selection,
  hyperparameters, thresholding, or early stopping. The single 2018
  file (`Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv`) is read
  ONCE, by `eval2018`, after all four candidates are frozen.
- The file was previously scored for OTHER, earlier candidates
  (C33/C35); those results played no role in this design.

## 2. Candidates (all four are reported; none is silently dropped)

| ID | Features | Model |
|---|---|---|
| T1 | raw 6 (production feature set) | logistic (lr=0.5, epochs=300, l2=1e-3) |
| T2 | transform-v2 (8 dims, below) | logistic (same recipe) |
| T3 | transform-v2 | RF (n=200, min_leaf=2, max_features=sqrt, seed 20261204) |
| T4 | transform-v2 + 1025-knot quantile map to normal scores | RF (same recipe) |

**transform-v2** (fixed, deterministic, no fitted parameters):
`[log1p(fd), log1p(fwd), log1p(bwd), log1p(pkts_s), log1p(plm), syn,
log1p(bwd/(fwd+1)), log1p(fwd/(bwd+1))]`
where fd/fwd/bwd/pkts_s/plm/syn are the six production features.

**Quantile map (T4 only):** per-feature knots at 1025 equally spaced
quantiles fit on the model-train portion ONLY; piecewise-linear
interpolation to the empirical value, then `norm.ppf` clipped to
[0.5/n, 1−0.5/n] (normal scores). Knots ship in the freeze artifact.

## 3. Selection phase — leave-one-day-out on 2017 dev (mode `cv`)

- Folds: hold out each `environment` day (monday, tuesday, wednesday,
  thursday) in turn; train on the other three.
- Per fold: seeded 80/20 train/val split of the training days
  (seed 20261204 + fold); **standardization / quantile knots fit on the
  80% train portion only**; threshold = Youden J on the 20% val;
  evaluation = held-out day at that frozen threshold.
- **Training subsample: at most 400,000 rows per fold** (seeded,
  identical for every candidate) — compute-bounded, applies to all
  candidates equally.
- Metrics per fold: FPR, ADR, Youden J on the held-out day.

**Clarification (recorded during CV, before any 2018 read):** the monday fold is all-benign (no attack samples), so its ADR and Youden J are mathematically undefined; such folds contribute FPR only, and mean-ADR/mean-J are taken over defined folds (nanmean). The selection rule itself is unchanged.

**Selection rule (pre-registered):** among candidates whose MEAN
held-out FPR ≤ 0.10, choose the highest MEAN ADR; if no candidate
qualifies, choose the highest MEAN Youden J. Ties break toward lower
mean FPR, then lower candidate ID. The rule is applied once, in
software, to the CV table.

## 4. Freeze phase (end of `cv`)

All four candidates are final-fit on FULL 2017 dev (seeded 80/20
train/val; transforms fit on train only; Youden threshold on val) and
written to `results/frozen_models/transfer_v2_candidates.json`
(weights/thresholds/recipes/knots/data hashes) — a single artifact
that `eval2018` requires.

## 5. Single 2018 read (mode `eval2018`)

- Scores every frozen candidate at its FROZEN threshold (no 2018
  tuning of any kind) plus threshold-free AUC (reporting only).
- **Pre-registered success bar (primary):** winner achieves
  **ADR ≥ 0.50 at FPR ≤ 0.10** on the locked test at its frozen
  threshold. Secondary reporting: per-class breakdown, AUC, Wilson
  CIs — reported regardless of outcome.
- **Governance:** output always carries
  `promotion: not_performed`. Meeting the bar produces a PROPOSAL for
  an I-015 §5b amendment; only the project owner's signature can
  promote. Missing the bar extends the negative-transfer record (still
  a result).

## 6. Reporting

`results/transfer_v2_cv.{json,md}` (selection table, rule applied) and
`results/transfer_v2_2018.{json,md}` (single read) + a CHANGELOG
entry. Every candidate appears in both tables.
