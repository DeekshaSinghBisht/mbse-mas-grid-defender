# Per-day Generalization + Score Drift — CIC-IDS2017 (frozen logistic)

- model: `ddos-logistic-cicids2017-dev-v1` threshold=0.056477 (frozen)
- dev (mon–thu): **in-sample**; holdout (fri): **out-of-sample**
- invalid rows excluded: dev=0 holdout=0

## Per-day metrics (Wilson 95% CI on ADR / FPR)

| day | kind | n | n_atk | ADR [95% CI] | FPR [95% CI] | alerts | benign p50 score |
|---|---|---:|---:|---|---|---:|---:|
| monday | in-sample | 371621 | 0 | n/a (no attacks) | 0.2732 [0.2718, 0.2746] | 101531 | 0.0217 |
| tuesday | in-sample | 322078 | 6972 | 0.9968 [0.9952, 0.9979] | 0.2334 [0.2320, 0.2349] | 80505 | 0.0211 |
| wednesday | in-sample | 496640 | 177521 | 0.9737 [0.9729, 0.9744] | 0.2331 [0.2316, 0.2346] | 247234 | 0.0214 |
| thursday | in-sample | 362075 | 73904 | 0.9931 [0.9925, 0.9937] | 0.2242 [0.2227, 0.2258] | 138014 | 0.0211 |
| friday | holdout | 547557 | 259013 | 0.8877 [0.8864, 0.8889] | 0.2185 [0.2170, 0.2200] | 292968 | 0.0212 |

## KS drift on benign score distributions

| pair | D (full) | p (full) | D (capped) | p (capped) |
|---|---:|---:|---:|---:|
| monday_vs_tuesday | 0.0634 | 0 | 0.0634 | 7.35e-88 |
| tuesday_vs_wednesday | 0.0338 | 7.03e-158 | 0.0363 | 4.67e-29 |
| wednesday_vs_thursday | 0.0253 | 7.61e-85 | 0.0261 | 3.32e-15 |
| thursday_vs_friday | 0.0152 | 3.19e-29 | 0.0187 | 5.42e-08 |
| dev_benign_vs_holdout_benign | 0.0262 | 2.14e-141 | — | — |

Read D magnitude, not p (n~1e5 makes tiny D significant).

## Caveats

- monday-thursday metrics are IN-SAMPLE (model trained on dev); only friday is out-of-sample.
- Labels derive from the dataset authors' attack schedule, not production ground truth.
- Single capture week; no cross-dataset generalization claim.
- Wilson intervals quantify sampling variability per day only.

promotion: **not_performed**.
