# Model card — frozen 6-feature logistic (governed reference)

Version: v0.6.x card (2026-12-05) · Status: **GOVERNED REFERENCE — no
promotion/replacement has occurred** · Sign-off: **APPROVED 2026-12-05
(owner)** — reference acknowledged via governance memo approvals
(I-015 §5, I-019 §6); §7 re-sign rule applies to any model change.

## 1. Model details

- **Type:** logistic regression, 6 features, L2 (1e-3), full-batch GD
  (lr 0.5, 300 epochs, deterministic), standardized inputs.
- **File:** `results/frozen_models/ddos_logistic_cicids2017.json`
  (format v1; contains weights, bias, means, scales, threshold,
  training-data SHA-256).
- **Weights** (feature order frozen): flow_duration −1.0213,
  tot_fwd_pkts −0.1896, tot_bwd_pkts −0.1999, flow_pkts_s +0.8158,
  pkt_len_mean +0.9592, syn_flag_cnt +1.289; bias −2.6931.
- **Threshold:** 0.056477 (Youden J on the validation split of
  CIC-IDS2017 dev; frozen at training time; NEVER re-tuned since).
- **Registered alternative (not promoted):** split-conformal threshold
  0.777959 at α=0.01 — low-FPR mode candidate, see
  `docs/governance_memo_i015.md`.

## 2. Intended use

- Research evaluation of detection/robustness/governance claims on
  CIC-IDS2017-style flow features, under the locked protocol in
  `docs/experimental_methods.md`.
- NOT a production IDS. NOT validated on live traffic, encrypted-flow
  semantics, or non-CIC corpora.

## 3. Out-of-scope / known failures (all measured, not hypothesized)

- **Cross-dataset transfer FAILS** (claim C28): on CSE-CIC-IDS2018 —
  ADR 0.0001 (DDoS, n=687,742), FPR 0.0282 (n=6,077,131).
- **Supervised candidates fail to transfer too** (C33): RF ADR
  0.0001 / FPR 0.0662; MLP ADR 0.0027 / FPR 0.0852.
- Default-threshold FPR on the 2017 holdout is **0.2185** (7,881
  false alerts/h) — an operations decision, memo i015.
- 2018 PortScan cannot be evaluated (files truncated, documented).

## 4. Training data

- CIC-IDS2017, environment split: dev = Mon–Thu (1,552,414 rows;
  258,397 attack), holdout = Fri (547,557 rows) — locked, curator
  audit clean (`results/real_split_audit_report.json`), provenance +
  SHA-256 in `data/real/cicids2017_manifest.json`.
- Source: public HF mirror bvk/CICIDS-2017 (LSF SHA-256 pinned);
  raw day CSVs re-downloadable via `realdata/dl2.sh`.

## 5. Evaluation (all locked, CIs = Wilson 95% / bootstrap as noted)

| item | value |
|---|---|
| Holdout ADR / FPR | 0.8877 [0.8865, 0.8888] / 0.2185 [0.2171, 0.2199] |
| DDoS subset ADR | 1.0000 (n = 95,144) |
| Per-day FPR (holdout week) | 0.2242–0.2732 (benign drift KS D ≤ 0.063) |
| Calibration | Brier 0.2862, ECE 0.3121, AUC 0.8613 |
| Label-ambiguity bounds | ADR [0.8292, 0.9354], FPR [0.2074, 0.4020] |
| Certified radii (detected) | p05/p50/p95 = 0.012/0.204/1.835 sd; ε=0 guarantees exact |
| Transfer (2018) | FAIL — see §3 |

## 6. Limitations & fairness-relevant notes

- Single topology/capture family (CIC); class prior in benchmarks is
  not a deployment prior — FPR will differ on real traffic.
- 18.7% of holdout rows sit in cross-split feature-ambiguity sets
  (I-017) — bounds reported, not resolved.
- Feature semantics are CICFlowMeter's; other exporters break the
  column contract (prepare REFUSES rather than guessing).
- No demographic attributes are used; "fairness" here means
  error-rate transparency across days/classes, which is reported.

## 7. Maintenance & governance

- **Any** change to weights, features, means/scales, or threshold
  requires: re-run Tier-1 + cross-dataset protocol, drift-baseline
  regeneration (`docs/drift_monitoring_plan.md`), updated card
  version, and human sign-off (ISSUES I-015/I-019 process).
- Monitoring: `scripts/monitor_drift.py` (OK/WARN/FAIL heuristics);
  two WARNs or one FAIL without re-approval voids quoting any rate.
- Promotions to date: **none.**

## 8. In-domain operating model — RF (I-019 amendment, SIGNED 2026-12-05)

- **Scope:** CIC-IDS2017 **in-domain alerting only**. Transfer/general
  promotion: REJECTED (claim C33). Bounded/certified claims: the frozen
  logistic (§1–7) remains the certified reference — RF has **no**
  certified-robustness bounds.
- **Recipe (deterministic):** RandomForestClassifier
  (n_estimators=200, min_samples_leaf=2, max_features="sqrt",
  random_state=20261204), trained on 2017 dev only; threshold =
  Youden-J on full-dev scores = **0.2483629050513753** (frozen before
  any holdout read).
- **Measured (locked 2017 holdout):** FPR **0.005140**
  [0.004885, 0.005407] · ADR **0.994290** [0.993992, 0.994573];
  calibration ECE 0.0198, Brier 0.0079, CITL gap −0.0197.
- **Re-entry conditions re-run for RF** (`results/rf_in_domain_promotion.{json,md}`):
  ambiguity re-check 102,332 rows (pessimistic FPR 0.264 / optimistic
  0.0029 bracket — label noise, not model error); calibration reported;
  threshold procedure = §7; cross-dataset N/A (explicitly out of scope).
- **Reproduce:** `python3 scripts/evaluate_rf_in_domain.py` — REFUSES
  if the threshold or holdout confusion drifts from
  `results/baseline_comparison.json`.
- **Freeze sidecar:** `results/frozen_models/rf_in_domain_cicids2017.json`.
- **Promotion record:** `docs/governance_memo_i019.md` §6a (owner,
  2026-12-05). §7 re-sign rule applies to ANY recipe/data change.
