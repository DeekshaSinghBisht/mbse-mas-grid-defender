# Transfer-v2 LODO CV + freeze (2017 only, pre-2018)

- Protocol: `docs/transfer_v2_protocol.md` (pre-registered)
- Selection rule: mean FPR<=0.10 -> max mean ADR
- **Selected candidate: T4_rf_quantile_v2**
- Freeze: `results/frozen_models/transfer_v2_candidates.json` (all four candidates)
- promotion: not_performed — proposal only; owner signature required (I-015 §5b / I-019)

| Candidate | mean FPR | mean ADR | mean Youden J | folds |
|---|---|---|---|---|
| T1_logistic_raw | 0.1486 | 0.3459 | 0.2376 | 4 |
| T2_logistic_v2 | 0.0418 | 0.0139 | -0.0208 | 4 |
| T3_rf_v2 | 0.0057 | 0.2099 | 0.2028 | 4 |
| T4_rf_quantile_v2 | 0.0070 | 0.3199 | 0.3110 | 4 |

## Per-fold detail

| Candidate | Held-out day | FPR | ADR | J | thr |
|---|---|---|---|---|---|
| T1_logistic_raw | monday | 0.2696 | nan | nan | 0.085108 |
| T1_logistic_raw | thursday | 0.0223 | 0.0068 | -0.0155 | 0.502567 |
| T1_logistic_raw | tuesday | 0.2330 | 0.9968 | 0.7639 | 0.066245 |
| T1_logistic_raw | wednesday | 0.0695 | 0.0340 | -0.0355 | 0.120073 |
| T2_logistic_v2 | monday | 0.0632 | nan | nan | 0.332605 |
| T2_logistic_v2 | thursday | 0.0087 | 0.0078 | -0.0009 | 0.462522 |
| T2_logistic_v2 | tuesday | 0.0424 | 0.0017 | -0.0406 | 0.308123 |
| T2_logistic_v2 | wednesday | 0.0529 | 0.0321 | -0.0208 | 0.078855 |
| T3_rf_v2 | monday | 0.0017 | nan | nan | 0.365564 |
| T3_rf_v2 | thursday | 0.0008 | 0.4993 | 0.4984 | 0.225632 |
| T3_rf_v2 | tuesday | 0.0023 | 0.0011 | -0.0011 | 0.322545 |
| T3_rf_v2 | wednesday | 0.0180 | 0.1291 | 0.1111 | 0.029447 |
| T4_rf_quantile_v2 | monday | 0.0016 | nan | nan | 0.371804 |
| T4_rf_quantile_v2 | thursday | 0.0063 | 0.8249 | 0.8186 | 0.211516 |
| T4_rf_quantile_v2 | tuesday | 0.0021 | 0.0011 | -0.0010 | 0.311944 |
| T4_rf_quantile_v2 | wednesday | 0.0181 | 0.1336 | 0.1155 | 0.030213 |

Wall: 1475.0s. Next: `python scripts/train_transfer_v2.py eval2018` (single read; requires this freeze).