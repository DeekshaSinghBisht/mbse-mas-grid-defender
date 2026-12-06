# Cross-dataset locked evaluation — CIC-IDS2017 → CSE-CIC-IDS2018 (I-016)

> Frozen model, frozen threshold, NO tuning; conformal candidate reported from the governance memo. Provenance: official CIC processed distribution on AWS open data.

- files: 9 of 10 (Thuesday-20-02 skipped, 4.05 GB); 7/9 Excel-truncated at 1,048,575 rows
- PortScan present: **False** (absent = truncated away — reported, not skipped)
- repeated header rows dropped: 59; invalid rows dropped: 36321

## Headline metrics

| metric | frozen Youden thr 0.056477 | conformal candidate 0.777959 |
|---|---|---|
| FPR (Benign) | 0.0282 [0.0281, 0.0283] (n=6,077,131) | 0.0148 [0.0147, 0.0149] (n=6,077,131) |
| ADR (DDoS HOIC/LOIC) | 0.0001 [0.0001, 0.0001] (n=687,742) | 0.0000 [0.0000, 0.0000] (n=687,742) |
| ADR (Bot) | 0.0000 [0.0000, 0.0000] (n=286,191) | 0.0000 [0.0000, 0.0000] (n=286,191) |
| flag rate (OOD families) | 0.1742 [0.1734, 0.1750] (n=815,867) | 0.0928 [0.0922, 0.0934] (n=815,867) |
| flag rate (OTHER) | 0.6905 [0.6890, 0.6919] (n=380,943) | 0.3982 [0.3967, 0.3998] (n=380,943) |

## Per-label (frozen threshold)

| label | group | n | flagged rate | mean score |
|---|---|---:|---:|---:|
| Benign | BENIGN | 1,042,594 | 0.0220 | 0.0281 |
| Benign | BENIGN | 1,042,301 | 0.0231 | 0.0278 |
| Benign | BENIGN | 988,050 | 0.0319 | 0.0369 |
| Benign | BENIGN | 758,334 | 0.0234 | 0.0294 |
| DDOS attack-HOIC | DDoS | 686,012 | 0.0001 | 0.0178 |
| Benign | BENIGN | 663,803 | 0.0252 | 0.0308 |
| Benign | BENIGN | 538,666 | 0.0739 | 0.0697 |
| DoS attacks-Hulk | OOD_attack | 461,912 | 0.0001 | 0.0157 |
| Benign | BENIGN | 446,772 | 0.0001 | 0.0211 |
| Benign | BENIGN | 360,833 | 0.0001 | 0.0260 |
| Bot | Botnet | 286,191 | 0.0000 | 0.0170 |
| Benign | BENIGN | 235,778 | 0.0789 | 0.0717 |
| FTP-BruteForce | OTHER | 193,354 | 0.8918 | 0.8259 |
| SSH-Bruteforce | OTHER | 187,589 | 0.4829 | 0.0834 |
| DoS attacks-SlowHTTPTest | OOD_attack | 139,890 | 0.8890 | 0.6916 |
| Infilteration | OOD_attack | 92,403 | 0.1003 | 0.0946 |
| Infilteration | OOD_attack | 68,236 | 0.1092 | 0.1005 |
| DoS attacks-GoldenEye | OOD_attack | 41,508 | 0.0000 | 0.0168 |
| DoS attacks-Slowloris | OOD_attack | 10,990 | 0.0875 | 0.0692 |
| DDOS attack-LOIC-UDP | DDoS | 1,730 | 0.0000 | 0.0001 |
| Brute Force -Web | OOD_attack | 362 | 0.0083 | 0.0136 |
| Brute Force -Web | OOD_attack | 249 | 0.0281 | 0.0214 |
| Brute Force -XSS | OOD_attack | 151 | 0.0066 | 0.0267 |
| Brute Force -XSS | OOD_attack | 79 | 0.0000 | 0.0262 |
| SQL Injection | OOD_attack | 53 | 0.0755 | 0.0283 |
| SQL Injection | OOD_attack | 34 | 0.1176 | 0.0352 |

## Per-file benign FPR (frozen threshold)

| file | benign n | FPR |
|---|---:|---:|
| Friday-02-03-2018_TrafficForML_CICFlowMeter.csv | 758,334 | 0.0234 [0.0230, 0.0237] |
| Friday-16-02-2018_TrafficForML_CICFlowMeter.csv | 446,772 | 0.0001 [0.0001, 0.0001] |
| Friday-23-02-2018_TrafficForML_CICFlowMeter.csv | 1,042,301 | 0.0231 [0.0228, 0.0234] |
| Thursday-01-03-2018_TrafficForML_CICFlowMeter.csv | 235,778 | 0.0789 [0.0778, 0.0800] |
| Thursday-15-02-2018_TrafficForML_CICFlowMeter.csv | 988,050 | 0.0319 [0.0316, 0.0323] |
| Thursday-22-02-2018_TrafficForML_CICFlowMeter.csv | 1,042,594 | 0.0220 [0.0217, 0.0223] |
| Wednesday-14-02-2018_TrafficForML_CICFlowMeter.csv | 663,803 | 0.0252 [0.0249, 0.0256] |
| Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv | 360,833 | 0.0001 [0.0000, 0.0001] |
| Wednesday-28-02-2018_TrafficForML_CICFlowMeter.csv | 538,666 | 0.0739 [0.0732, 0.0746] |

## Caveats

- One-way transfer only: 2017-frozen model, 2018 data; no calibration or adaptation.
- 2018 label families absent from the 2017 training classes (DoS, BruteForce, Web/SQL, Infiltration) are OOD: rates are observations, not detection claims.
- PortScan missing from available files (truncation) — the 2017 headline class cannot be evaluated on 2018.
- Benign here = the dataset's 'Benign' label; CIC-IDS2018 label quality caveats of the literature apply.
- Single transfer direction, single source benchmark family (both CIC) — not a diverse-corpus generalization claim.

promotion: **not_performed**.
