# Real Holdout Evaluation — CIC-IDS2017 (LOCKED)

- dataset: REAL (CIC-IDS2017 testbed capture, hash-verified mirror)
- holdout: friday (sha256 `7b2a15e23916f216…`)
- model: `ddos-logistic-cicids2017-dev-v1` threshold=0.056477 (frozen; sha256 `1ffd2a3be8d0cb3c…`)
- n_scored=547557 n_unscored=0 exposure=8.0 h

## Headline metrics (with bootstrap 95% CI)

- **ADR**: 0.8876658700528545 95% CI [0.886451, 0.888849]
- **FPR/h**: 7881.375
- **FPR**: 0.21851433403571033 95% CI [0.217093, 0.219943]
- F1: 95% CI [0.832043, 0.83421]

## DDoS subset
- n=95144 detected=95144 ADR=1.0

## Per-campaign

| campaign | n | detected | rate |
|---|---:|---:|---:|
| BENIGN | 288544 | 63051 | 0.218514 |
| Botnet | 736 | 736 | 1.0 |
| Botnet - Attempted | 4067 | 161 | 0.039587 |
| DDoS | 95144 | 95144 | 1.0 |
| Portscan | 159066 | 133876 | 0.841638 |

## Caveats

- Traffic is real testbed capture; labels derive from the dataset authors' attack schedule, not production ground truth.
- Single holdout environment (friday); no cross-dataset generalization claim.
- Bootstrap CIs quantify sampling variability on this holdout only.
- Metrics are detection-performance evidence for the FROZEN model on this dataset; grid-control claims remain simulation-only (docs/results.md).
- documented daily capture window 09:00-17:00 (8 h) for the holdout day, from the CIC-IDS2017 schedule (Sharafaldin et al., ICISSP 2018)
- Per-flow timestamps in this export are MM:SS.s without an hour component and are NOT time-ordered, so per-flow onset times and per-flow exposure are NOT derivable from the data. Exposure uses the documented daily capture window instead; no onset times are fabricated.

promotion: **not_performed** (governance act, not code).
