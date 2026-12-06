# Calibration — frozen logistic detector (CIC-IDS2017)

- model: `ddos-logistic-cicids2017-dev-v1` threshold=0.056477 (unchanged; score-level analysis only)
- friday = holdout headline; mon–thu = in-sample context

| split | kind | n | base rate | mean p | Brier | ECE(10) | ROC AUC |
|---|---|---:|---:|---:|---:|---:|---:|
| holdout (fri) | holdout | 547,557 | 0.4730 | 0.1895 | 0.2862 | 0.3121 | 0.8613 |
| dev (mon–thu) | in-sample | 1,552,414 | 0.1664 | 0.1675 | 0.0674 | 0.0541 | 0.9291 |

## Reliability bins — holdout

| bin | n | mean pred | frac pos | gap |
|---|---:|---:|---:|---:|
| [0.0, 0.1) | 378,690 | 0.0370 | 0.3943 | -0.3573 |
| [0.1, 0.2) | 32,162 | 0.1404 | 0.3457 | -0.2054 |
| [0.2, 0.3) | 21,834 | 0.2496 | 0.0424 | +0.2073 |
| [0.3, 0.4) | 5,475 | 0.3399 | 0.0712 | +0.2687 |
| [0.4, 0.5) | 2,763 | 0.4506 | 0.1665 | +0.2841 |
| [0.5, 0.6) | 4,984 | 0.5651 | 0.6724 | -0.1072 |
| [0.6, 0.7) | 37,746 | 0.6595 | 0.9074 | -0.2480 |
| [0.7, 0.8) | 49,598 | 0.7431 | 0.9607 | -0.2177 |
| [0.8, 0.9) | 12,287 | 0.8256 | 0.8651 | -0.0394 |
| [0.9, 1.0) | 2,018 | 0.9745 | 0.4559 | +0.5186 |

## Caveats

- monday-thursday split is IN-SAMPLE context only; friday is the out-of-sample headline.
- Calibration is with respect to schedule-derived labels (dataset authors), not production ground truth.
- ECE uses 10 fixed equal-width bins; other bin counts shift ECE (bin table included for re-derivation).
- Single capture week; calibration may not transfer to other datasets or periods.

promotion: **not_performed**.
