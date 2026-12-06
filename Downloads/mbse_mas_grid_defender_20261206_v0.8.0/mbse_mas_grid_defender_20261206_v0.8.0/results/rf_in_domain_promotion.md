# RF in-domain promotion package (I-019 amendment)

- threshold (dev Youden, frozen): `0.2483629050513753` — reproduces baseline_comparison exactly: **True**
- cross-check vs baseline_comparison: **True**
- holdout: FPR 0.005140 [0.004885, 0.005407] · ADR 0.994290 [0.993992, 0.994573] (n=547557)
- calibration: ECE(holdout)=0.0198 Brier=0.0079 CITL gap=-0.0197
- ambiguity re-check: 102332 ambiguous holdout rows; pessimistic/optimistic bounds in JSON
- promotion: in-domain **APPROVED** (owner 2026-12-05); transfer **REJECTED** (C33); certified reference = frozen logistic

## Caveats

- IN-DOMAIN single-benchmark scope (CIC-IDS2017) only.
- RF has NO certified-robustness bounds; the frozen logistic remains the certified reference for bounded claims.
- Transfer to CSE-CIC-IDS2018 fails (C33) — out of scope.
- Single training corpus; Excel-truncation caveats do not apply (2017 source is the HF mirror).
- Ambiguity bounds bracket label noise, not model error.

wall time excluded for byte-for-byte reproducibility (fit 281.6s at run time)
