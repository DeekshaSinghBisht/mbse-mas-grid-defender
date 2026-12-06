# Label-Ambiguity Sensitivity Bounds — holdout (frozen threshold)

- ambiguous rows: **102,332** / 547,557 (0.1869)
- cross-split tuples: 107 (rows 39,895); within-holdout conflicts: 70 tuples (rows 83,090)

| scenario | ADR | FPR | precision | F1 |
|---|---:|---:|---:|---:|
| recorded labels (baseline) | 0.8877 | 0.2185 | 0.7848 | 0.8331 |
| pessimistic (worst case) | 0.8292 | 0.4020 | 0.4826 | 0.6101 |
| optimistic (best case) | 0.9354 | 0.2074 | 0.7869 | 0.8547 |

- ADR interval (pess→opt): **[0.8292, 0.9354]**
- FPR interval (opt→pess): **[0.2074, 0.4020]** (pessimistic 0.4020, optimistic 0.2074)
- rows flipped (pess/opt): 88,549 / 13,783

## Error mass inside the ambiguity set

- baseline FP in A: 620 / 63,051
- baseline FN in A: 13,163 / 29,096

## Interpretation

- Bounds are worst/best cases over the ambiguity set ONLY; all other rows keep recorded labels.
- This does NOT assert recorded labels are wrong — it quantifies metric sensitivity to indeterminate rows (I-017).
- The adversary is unrestricted within A (label flips only, no feature changes; scores/decisions fixed).

## Caveats

- Schedule-derived labels; coincidences are expected for quantized flow stats.
- Cross-split coincidence does not imply label error — it implies the model cannot distinguish those rows by features alone.
- Bounds computed at the frozen threshold on the holdout only.

promotion: **not_performed**.
