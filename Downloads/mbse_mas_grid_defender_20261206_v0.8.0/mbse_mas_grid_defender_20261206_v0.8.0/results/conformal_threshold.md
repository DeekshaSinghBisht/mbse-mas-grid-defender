# Conformal Deployment Threshold — frozen logistic

- calibration: dev benign scores only (n=1,294,017); holdout untouched until verification
- headline alpha = 0.01: threshold **0.777959** (frozen Youden was 0.056477)
- finite-sample guarantee bound: **0.010000** (≤ alpha under exchangeability)

## Alpha grid (dev-only)

| alpha | k | guarantee bound | threshold |
|---:|---:|---:|---:|
| 0.05 | 1,229,318 | 0.049999 | 0.340142 |
| 0.02 | 1,268,138 | 0.020000 | 0.675440 |
| 0.01 | 1,281,078 | 0.010000 | 0.777959 |
| 0.005 | 1,287,548 | 0.005000 | 0.860187 |
| 0.001 | 1,292,724 | 0.001000 | 0.949787 |

## Locked-holdout verification at the headline threshold

- FPR: **0.0108** Wilson95 [0.0104, 0.0112] (alpha target 0.01; meets: False)
- ADR: **0.0721** Wilson95 [0.0711, 0.0731]
- false alerts: 3,115 (389.4/h over 8.0 h; was 7,881/h at Youden)
- DDoS subset ADR: 0.18166148154376524 (n=95,144)
- bootstrap 95% CI ADR {'lo': 0.071107, 'hi': 0.072963, 'B': 500} FPR {'lo': 0.010381, 'hi': 0.011187, 'B': 500}

## ROC (holdout, report-only — no selection)

| threshold | ADR | FPR |
|---:|---:|---:|
| 0.015694 | 1.0000 | 0.8814 |
| 0.018733 | 0.9999 | 0.7629 |
| 0.019858 | 0.9999 | 0.6443 |
| 0.020999 | 0.9999 | 0.5257 |
| 0.022174 | 0.9999 | 0.4071 |
| 0.025019 | 0.9999 | 0.2885 |
| 0.054776 | 0.9450 | 0.2194 |
| 0.058763 | 0.8177 | 0.2176 |
| 0.062145 | 0.6844 | 0.2164 |
| 0.063869 | 0.5999 | 0.2157 |
| 0.095231 | 0.4326 | 0.2063 |
| 0.199680 | 0.3824 | 0.1324 |
| 0.589934 | 0.3641 | 0.0290 |
| 0.692521 | 0.2456 | 0.0167 |
| 0.750670 | 0.1186 | 0.0121 |

## Cost curve (thresholds selected on DEV only)

| fp_weight | fn_weight | dev threshold | holdout FPR | holdout ADR | holdout cost |
|---:|---:|---:|---:|---:|---:|
| 0.1 | 1.0 | 0.029926 | 0.2483 | 0.9999 | 0.0249 |
| 0.25 | 1.0 | 0.053772 | 0.2200 | 0.9649 | 0.0901 |
| 0.5 | 1.0 | 0.056295 | 0.2186 | 0.8929 | 0.2164 |
| 1.0 | 1.0 | 0.056473 | 0.2185 | 0.8877 | 0.3308 |
| 2.0 | 1.0 | 0.609372 | 0.0264 | 0.3540 | 0.6987 |
| 5.0 | 1.0 | 0.626237 | 0.0254 | 0.3421 | 0.7849 |

## Caveats

- Guarantee assumes dev-benign and holdout-benign are exchangeable; measured benign-score drift KS D = 0.026 (perday_drift_report). The holdout verification above is the empirical check; single week, single benchmark.
- Candidate threshold for REVIEW; promotion is a governance act, not a script output.
- Schedule-derived labels; real testbed capture.
- ROC/cost tables on the holdout are report-only (no selection from them).

promotion: **not_performed**.
