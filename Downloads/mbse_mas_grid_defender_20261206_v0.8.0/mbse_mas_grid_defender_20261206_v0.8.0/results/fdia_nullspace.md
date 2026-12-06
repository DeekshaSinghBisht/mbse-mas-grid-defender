# Null-space FDIA vs layered detector — SIMULATED

> Classic a=Hc attack against a linearized WLS state estimator; which layer stops the false action?

- measurements: 97 (33 V + 64 branch flows), states: 65, df=32, SE threshold χ²(0.99)=53.4858
- null-space projection defect (should be ~0): 1.44e-14
- analytic: action needs δ≥0.016876; fixed-χ² catches δ≥0.01; physics catches δ≥0.006667

| δ (pu) | SE alarm | fixed-χ² alarm | physics alarm | decision would act | **gated false action** | max\|ΔT\| |
|---:|---:|---:|---:|---:|---:|---:|
| 0.0000 | 0.015 | 0.000 | 0.000 | 0.000 | **0.000** | 0.00e+00 |
| 0.0050 | 0.015 | 0.010 | 0.240 | 0.000 | **0.000** | 5.19e-13 |
| 0.0080 | 0.010 | 0.115 | 0.745 | 0.000 | **0.000** | 4.90e-13 |
| 0.0100 | 0.010 | 0.525 | 0.950 | 0.000 | **0.000** | 5.33e-13 |
| 0.0130 | 0.005 | 0.920 | 1.000 | 0.010 | **0.000** | 4.80e-13 |
| 0.0169 | 0.015 | 1.000 | 1.000 | 0.435 | **0.000** | 4.62e-13 |
| 0.0200 | 0.000 | 1.000 | 1.000 | 0.920 | **0.000** | 5.40e-13 |
| 0.0300 | 0.010 | 1.000 | 1.000 | 1.000 | **0.000** | 5.68e-13 |

**Verdict:** SE evaded by construction (True); composed gate blocks ALL false actions (True).

## Caveats

- Linearized SE (the literature's own y=Hx+e model) at the healthy operating point; nonlinear re-estimation would introduce small linearization residuals (reported as max|dT|).
- Gaussian noise; attacker knows H and all sigmas.
- Device Q and v_ref trusted (same assumption as #6).
- Liveness side NOT solved: an UPWARD V18 bias during a fault prevents proposals from ever forming (threshold control reads the sensor); physics would flag the inconsistency but the fail-closed gate then denies the action — open design issue, stated.
- SIMULATED; no claim about real traffic.

promotion: **not_performed**.
