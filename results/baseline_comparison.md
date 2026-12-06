# Baseline Comparison — CIC-IDS2017 locked split

Same six features, same dev/holdout split, dev-only thresholds.

| model | threshold | ADR [95% CI] | FPR [95% CI] | F1 | DDoS ADR | fit s |
|---|---:|---|---|---:|---:|---:|
| frozen_logistic_reference | 0.056477 | 0.8877 [0.8865, 0.8888] | 0.2185 [0.2171, 0.2199] | 0.8331 | 1.0000 | — |
| isolation_forest | 0.390323 | 0.9971 [0.9969, 0.9973] | 0.3065 [0.3048, 0.3081] | 0.8528 | 0.9998 | 15.0 |
| random_forest | 0.248363 | 0.9943 [0.9940, 0.9946] | 0.0051 [0.0049, 0.0054] | 0.9943 | 0.9991 | 294.9 |
| mlp_32 | 0.205388 | 0.9775 [0.9769, 0.9781] | 0.0087 [0.0084, 0.0091] | 0.9838 | 0.9997 | 61.0 |

## Protocol

- **split**: dev=mon-thu, holdout=fri (identical to frozen eval)
- **features**: same six frozen features, same order
- **preprocessing**: frozen model means/scales reused for all baselines (no re-fit)
- **thresholds**: Youden-J on dev scores only for baselines; frozen threshold for the reference row; holdout labels never used for selection
- **seed**: 20261204
- **post_hoc**: True

## Caveats

- Baselines are POST-HOC comparison models, not governance-frozen; nothing here is promoted.
- Full-dev Youden is a documented simplification vs the frozen protocol's train/val split (favors baselines slightly; never touches holdout).
- Single benchmark, schedule-derived labels; metrics are comparative evidence only.
- Bootstrap CIs quantify sampling variability on this holdout only.

promotion: **not_performed**.
