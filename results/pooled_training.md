# Pooled cross-year training (candidate direction, I-019)

> Test day **never seen in training**: `Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv`. IN-DOMAIN evaluation, NOT transfer, NOT promotion.

| model | thr | FPR (Benign) | ADR (DDoS) |
|---|---:|---:|---:|
| frozen 2017 (transfer) | 0.056477 | 0.0001 [0.0000, 0.0001] (n=360,833) | 0.0001 [0.0001, 0.0001] (n=687,742) |
| pooled 2017+2018 | 0.179282 | 0.9942 [0.9939, 0.9944] (n=360,833) | 0.9975 [0.9974, 0.9976] (n=687,742) |
| 2018-only | 0.339741 | 0.0003 [0.0002, 0.0003] (n=360,833) | 0.7618 [0.7608, 0.7628] (n=687,742) |

Retention — pooled model on 2017 holdout: ADR 0.9997 [0.9996, 0.9998] (n=259,013), FPR 0.8205 [0.8191, 0.8219] (n=288,544)

## Caveats

- IN-DOMAIN result: the test day shares the capture pipeline with training days — this does NOT contradict the transfer failure (C28/C33); it quantifies what in-domain retraining buys.
- Single test day (Wednesday-21-02): DDoS-rich but no Bot/PortScan; Excel-truncation caveats apply.
- Candidates are UNPROMOTED: I-019 memo conditions + human sign-off required; 2017 holdout retention reported honestly alongside.
- 2018 labels used as published (verbatim); invalid rows dropped and counted by the shared validation rules.

promotion: **not_performed**.
