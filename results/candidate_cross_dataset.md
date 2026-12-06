# Candidate slate cross-dataset validation (I-019 condition 1)

> RF + MLP trained on 2017 dev only, Youden thresholds frozen on dev, then scored on CSE-CIC-IDS2018. **Evidence for the governance memo — no promotion.**

| model | thr | FPR (Benign) | ADR (DDoS) | ADR (Bot) |
|---|---:|---:|---:|---:|
| random_forest | 0.248363 | 0.0662 [0.0661, 0.0664] (n=6,077,131) | 0.0001 [0.0000, 0.0001] (n=687,742) | 0.0002 [0.0001, 0.0002] (n=286,191) |
| mlp_32 | 0.205388 | 0.0852 [0.0850, 0.0855] (n=6,077,131) | 0.0027 [0.0026, 0.0028] (n=687,742) | 0.0001 [0.0001, 0.0002] (n=286,191) |
| frozen_logistic | 0.056477 | 0.0282 [0.0281, 0.0283] (n=6,077,131) | 0.0001 [0.0001, 0.0001] (n=687,742) | 0.0000 [0.0000, 0.0000] (n=286,191) |

## Caveats

- Trained on 2017 dev only; 2018 never used for training, calibration, thresholding, or selection.
- The frozen logistic row is the GOVERNED reference at its frozen threshold (not re-tuned).
- Candidates remain UNPROMOTED: all I-019 memo conditions + human sign-off required.
- 2018 data-quality caveats (Excel truncation, no PortScan) apply as in the reference report.

promotion: **not_performed**.
