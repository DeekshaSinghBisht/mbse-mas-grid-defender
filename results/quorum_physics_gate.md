# I-020 mitigation — physics-gated quorum witness (device operating point)

- gate: |3·(mean − V_true)| ≤ 0.02; V_healthy=0.926895, V_fault=0.8935; grid 2220 cells, 4000 trials/cell, seed 20261204
- **theorem**: gate admits mean ≥ 0.920228, action needs mean < 0.91 → intersection EMPTY (margin 0.010228 pu)
- blend reaches 0.916995 (< threshold? False); isolated window physics residual 0.080685 MVAr

| worst cell | ungated | gated |
|---|---:|---:|
| healthy false action (f>0, byz strategies) | 1.0000 | **0.0000** |
| shared-bias false action (all sensors shifted) | 1.0000 | **0.0000** |
| fault liveness min (f=0) | 0.2070 | 0.2070 |

## Relation to #9

#9 (no-device point V=0.913096, physics absent): blend breaks t=3 (min-f 1,1,1,2,2,2,3), isolated needs f>=t. This run (device point V=0.926895): blend lands at 0.9170 > 0.91 (cannot reach threshold), isolated windows rejected by gate (0.0807 MVAr > 0.02) — false actions impossible for all cells (theorem + simulation).

## Caveats

- The gate needs the margin condition V_true - 0.02/3 > threshold (0.9202 > 0.91, margin 0.0102 pu); at a lightly-loaded operating point with smaller margin the gate alone would not be sufficient.
- V_true is assumed known to the gate (scheduled operating point); under a coordinated load change the margin must be re-verified — noted as a monitoring requirement.
- Device Q / v_ref authentication is the same trust assumption as evaluate_fusion (I-021).
- Shared bias (I-001 residual) is orthogonal: the gate uses device-side physics, not cross-sensor agreement.
- SIMULATED; no claim about real traffic.

promotion: **not_performed**.
