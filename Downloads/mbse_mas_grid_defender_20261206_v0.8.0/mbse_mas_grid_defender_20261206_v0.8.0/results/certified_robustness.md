# Certified Detection Robustness — frozen logistic (exact)

- threat model: l-infinity on features, budget unit = frozen sd (scale_i); features kept >= 0
- sum|w| = 4.4749 (logit slope per 1 sd of uniform tampering)
- n=547,557 (attacks 259,013, benign 288,544); linear reimplementation max diff 3.33e-16

| eps (sd units) | certified ADR ≥ | certified FPR ≤ | attacks guaranteed | benign may flip |
|---:|---:|---:|---:|---:|
| 0.0 | 0.8877 | 0.2185 | 229,917 | 0 |
| 0.1 | 0.0000 | 0.2378 | 0 | 5,562 |
| 0.25 | 0.0000 | 0.7159 | 0 | 143,508 |
| 0.5 | 0.0000 | 0.9412 | 0 | 208,539 |
| 1.0 | 0.0000 | 0.9936 | 0 | 223,646 |
| 2.0 | 0.0000 | 1.0000 | 0 | 225,486 |
| 3.0 | 0.0000 | 1.0000 | 0 | 225,486 |
| 5.0 | 0.0000 | 1.0000 | 0 | 225,486 |

## Certified radii (at eps = 0)

- detected attacks (n=229,917 finite, 0 never-flippable): eps_down p05=0.012 p50=0.204 p95=1.835 sd
- undetected benign (n=225,493 finite, 0 never-flippable): eps_up p05=0.163 p50=0.239 p95=0.570 sd

## Scope

- out of scope: upstream feature-extraction manipulation
- out of scope: model/replacement attacks
- out of scope: unbounded or adaptive-beyond-budget attacks
- out of scope: packet-level forgery semantics

## Caveats

- Bounded feature-space threat model only (see threat_model).
- Certified bounds are with respect to the FROZEN model and FROZEN scales; any re-fit voids them.
- Holdout labels used for reporting curves only; nothing was selected or tuned on the holdout.
- Real testbed capture, schedule-derived labels; single benchmark (no cross-dataset claim).

promotion: **not_performed**.
