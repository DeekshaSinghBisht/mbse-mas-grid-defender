# Byzantine Witness Quorum (k-of-n) — SIMULATED

> Simulation only. Quorum addresses Byzantine CHANNELS; it does NOT fix shared/common sensor bias (I-001).

- rule: ACT iff a t-window within 0.01 pu has mean < 0.91 pu
- strategies: ISOLATED (v=0.900) and BLEND (v=0.903196, inside tolerance)
- trials/cell 4,000; boundary check at sigma=0.0; sigmas [0.0, 0.001, 0.005]
- deterministic boundary agreement: safety mismatches 0/200, liveness mismatches 0/200

## Theory

- ISOLATED safety violation possible iff **f ≥ t**
- BLEND safety violation possible iff **f ≥ floor(0.3127·t) + 1** (one blending witness breaks t=3)
- liveness block possible iff **t > n − f**
- isolated safe+live t exists iff **n > 2f**

## Minimum Byzantine count to cause a false action

| t | min f (isolated) | min f (blend) |
|---:|---:|---:|
| 1 | 1 | 1 |
| 2 | 2 | 1 |
| 3 | 3 | 1 |
| 4 | 4 | 2 |
| 5 | 5 | 2 |
| 6 | 6 | 2 |
| 7 | 7 | 3 |

## Design map (safe + live t per n, f)

| strategy | n | f | safe+live t | exists |
|---|---:|---:|---|:---:|
| isolated | 1 | 0 | [1] | True |
| isolated | 1 | 1 | [] | False |
| isolated | 3 | 0 | [1, 2, 3] | True |
| isolated | 3 | 1 | [2] | True |
| isolated | 3 | 2 | [] | False |
| isolated | 3 | 3 | [] | False |
| isolated | 5 | 0 | [1, 2, 3, 4, 5] | True |
| isolated | 5 | 1 | [2, 3, 4] | True |
| isolated | 5 | 2 | [3] | True |
| isolated | 5 | 3 | [] | False |
| isolated | 5 | 4 | [] | False |
| isolated | 5 | 5 | [] | False |
| isolated | 7 | 0 | [1, 2, 3, 4, 5, 6, 7] | True |
| isolated | 7 | 1 | [2, 3, 4, 5, 6] | True |
| isolated | 7 | 2 | [3, 4, 5] | True |
| isolated | 7 | 3 | [4] | True |
| isolated | 7 | 4 | [] | False |
| isolated | 7 | 5 | [] | False |
| isolated | 7 | 6 | [] | False |
| isolated | 7 | 7 | [] | False |
| blend | 1 | 0 | [1] | True |
| blend | 1 | 1 | [] | False |
| blend | 3 | 0 | [1, 2, 3] | True |
| blend | 3 | 1 | [] | False |
| blend | 3 | 2 | [] | False |
| blend | 3 | 3 | [] | False |
| blend | 5 | 0 | [1, 2, 3, 4, 5] | True |
| blend | 5 | 1 | [4] | True |
| blend | 5 | 2 | [] | False |
| blend | 5 | 3 | [] | False |
| blend | 5 | 4 | [] | False |
| blend | 5 | 5 | [] | False |
| blend | 7 | 0 | [1, 2, 3, 4, 5, 6, 7] | True |
| blend | 7 | 1 | [4, 5, 6] | True |
| blend | 7 | 2 | [] | False |
| blend | 7 | 3 | [] | False |
| blend | 7 | 4 | [] | False |
| blend | 7 | 5 | [] | False |
| blend | 7 | 6 | [] | False |
| blend | 7 | 7 | [] | False |

## Noise-only baseline (f = 0, healthy — not Byzantine)

- sigma=0.0: max false-action rate 0.0, mean 0.0
- sigma=0.001: max false-action rate 0.00825, mean 0.0009921875
- sigma=0.005: max false-action rate 0.88575, mean 0.3921171875

## Caveats

- SIMULATED channels at validated sim operating points; not field evidence.
- sigma=0 cells are the deterministic boundary check; sigma=0.001/0.005 cells include noise effects (reported, not compared to the noiseless theory).
- Shared/common bias across all channels defeats any quorum (I-001) — out of scope here by design.
- Blend strategy assumes the attacker knows h, thr, tol (worst-case knowledge).

promotion: **not_performed**.
