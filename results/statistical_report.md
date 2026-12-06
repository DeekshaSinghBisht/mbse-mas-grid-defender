# Repeated-Trial Statistical Analysis (SIMULATED)

- trials per cell: 20
- sensor noise σ = 0.005 pu; trial salts the RNG; variants paired within trial
- methods: 95% t-CI; Cohen's dz; Wilcoxon signed-rank + Holm vs protection-only (deficit)
- **Caveat: simulation variability only; hand-built scenarios; no population inference.**

## Deficit (pu·s) per cell: mean [95% CI]

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---:|---:|---:|---:|---:|---:|
| medium_fault | 0.578482 [0.578482, 0.578482] | 0.479765 [0.479599, 0.47993] | 0.48686 [0.482141, 0.49158] | 0.495086 [0.488312, 0.50186] | 0.489565 [0.484628, 0.494502] | 0.496678 [0.490202, 0.503155] |
| severe_fault | 0.936094 [0.936094, 0.936094] | 0.936094 [0.936094, 0.936094] | 0.936094 [0.936094, 0.936094] | 0.936094 [0.936094, 0.936094] | 0.936094 [0.936094, 0.936094] | 0.936094 [0.936094, 0.936094] |
| two_readings_shared_bias | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |
| healthy | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] |

## Paired deficit difference vs protection-only

| scenario | variant | mean diff | 95% CI | dz | p (Holm) |
|---|---|---:|---:|---:|---:|
| medium_fault | local | -0.098718 | [-0.098883, -0.098552] | -278.8644 | 6e-05 |
| medium_fault | corroborated | -0.091622 | [-0.096341, -0.086903] | -9.0859 | 0.000256 |
| medium_fault | witness | -0.083396 | [-0.09017, -0.076622] | -5.7618 | 0.000256 |
| medium_fault | rust_gated | -0.088917 | [-0.093854, -0.083981] | -8.4297 | 0.000256 |
| medium_fault | rust_gated_witness | -0.081804 | [-0.08828, -0.075328] | -5.9115 | 0.000256 |
| severe_fault | local | 0.0 | [0.0, 0.0] | None | None |
| severe_fault | corroborated | 0.0 | [0.0, 0.0] | None | None |
| severe_fault | witness | 0.0 | [0.0, 0.0] | None | None |
| severe_fault | rust_gated | 0.0 | [0.0, 0.0] | None | None |
| severe_fault | rust_gated_witness | 0.0 | [0.0, 0.0] | None | None |
| two_readings_shared_bias | local | 0.0 | [0.0, 0.0] | None | None |
| two_readings_shared_bias | corroborated | 0.0 | [0.0, 0.0] | None | None |
| two_readings_shared_bias | witness | 0.0 | [0.0, 0.0] | None | None |
| two_readings_shared_bias | rust_gated | 0.0 | [0.0, 0.0] | None | None |
| two_readings_shared_bias | rust_gated_witness | 0.0 | [0.0, 0.0] | None | None |
| healthy | local | 0.0 | [0.0, 0.0] | None | None |
| healthy | corroborated | 0.0 | [0.0, 0.0] | None | None |
| healthy | witness | 0.0 | [0.0, 0.0] | None | None |
| healthy | rust_gated | 0.0 | [0.0, 0.0] | None | None |
| healthy | rust_gated_witness | 0.0 | [0.0, 0.0] | None | None |