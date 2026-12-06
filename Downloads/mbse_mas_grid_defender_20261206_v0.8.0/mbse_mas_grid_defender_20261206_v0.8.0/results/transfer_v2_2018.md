# Transfer-v2 — single locked 2018 read (EXECUTED)

- Protocol: `docs/transfer_v2_protocol.md` (pre-registered; locked before read)
- Test: `Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv` sha256 `a5f4a1c2689e0aa6…`
- Valid rows: 1,048,575 (single read, one execution, 27.2s)
- Selected candidate (2017 CV rule): **T4_rf_quantile_v2**
- Success bar (ADR>=0.50 @ FPR<=0.10 frozen): **NOT MET**
- Governance: `promotion: not_performed — proposal only; owner signature required (I-015 §5b / I-019); bar not met — negative-transfer record extended`

## All candidates (thresholds frozen on 2017 dev only)

| Candidate | thr | FPR [95% CI] | ADR [95% CI] | AUC |
|---|---|---|---|---|
| T1_logistic_raw | 0.056256 | 0.000061 [0.000040, 0.000092] | 0.000097 [0.000077, 0.000124] | 0.0729 |
| T2_logistic_v2 | 0.266331 | 0.000019 [0.000009, 0.000040] | 0.000000 [0.000000, 0.000006] | 0.0291 |
| T3_rf_v2 | 0.287721 | 0.000867 [0.000777, 0.000969] | 0.000000 [0.000000, 0.000006] | 0.8151 |
| T4_rf_quantile_v2 (selected) | 0.296844 | 0.000094 [0.000067, 0.000132] | 0.000000 [0.000000, 0.000006] | 0.8438 |

## Reading (pre-registered interpretation)

- **Bar NOT met**: the selected candidate detects **0.000** of attacks
  at its frozen threshold while holding FPR at 0.000094 — the
  negative-transfer record is extended (a result, not a protocol
  failure: this is exactly what the pre-registration exists to measure).
- **Ranking survives, thresholds do not**: T4 AUC = 0.844 (T3 = 0.815)
  shows attack/benign ordering retains signal on 2018, but no threshold
  frozen on 2017 transfers — recalibrating on 2018 would violate the
  protocol (tuning on test) and is therefore NOT done.
- T1/T2 AUC < 0.5 (0.073 / 0.029): raw and v2 logistic rankings
  *invert* under the 2018 feature distribution — consistent with the
  cross-day collapse (C31) and the third-party audit (C25).
- Per-class: Wednesday-2018 attacks (Heartbleed + Web-Attack families)
  map to the DDoS group vs BENIGN.

## Artifacts

- `results/transfer_v2_2018.json` (machine-readable, all candidates)
- `results/frozen_models/transfer_v2_candidates.json` (freeze + thresholds)
- `results/transfer_v2_cv.{json,md}` (2017 LODO CV + selection)
