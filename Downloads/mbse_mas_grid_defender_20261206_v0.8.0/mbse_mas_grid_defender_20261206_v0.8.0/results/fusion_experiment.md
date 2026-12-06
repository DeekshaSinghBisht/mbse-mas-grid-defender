# Cross-layer Physics ⊕ Network Fusion — SIMULATED (#6)

> Simulation only; labels from the disturbance schedule. Implements I-001's missing independent device-physics channel.

- channels: chi2 state-estimate ⊕ droop-physics (tol 0.02 MVAr, persistence 8 samples = 2.0 s)
- modes: or, and, physics_veto; battery: healthy, sensor_bias_0005, sensor_bias_0007, sensor_bias_0010, all_three_shared_bias, medium_fault

## Detection rates (alert rate in labeled window)

| scenario | window | network | physics | or | and | physics_veto |
|---|---|---:|---:|---:|---:|---:|
| healthy | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sensor_bias_0005 | attack_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sensor_bias_0005 | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sensor_bias_0007 | attack_window | 0.000 | 0.013 | 0.013 | 0.000 | 0.013 |
| sensor_bias_0007 | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sensor_bias_0010 | attack_window | 0.545 | 0.909 | 0.948 | 0.506 | 0.948 |
| sensor_bias_0010 | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| all_three_shared_bias | attack_window | 1.000 | 0.909 | 1.000 | 0.909 | 1.000 |
| all_three_shared_bias | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| medium_fault | fault_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| medium_fault | clean_window | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

## Action gating (real DecisionAgent replay)

| scenario | mode | actions | false | useful | blocked | blocked_useful | blocked_false | unscored_blocks |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| healthy | baseline_ungated | 0 | 0 | 0 | – | – | – | – |
| healthy | or | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| healthy | and | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| healthy | physics_veto | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | baseline_ungated | 0 | 0 | 0 | – | – | – | – |
| sensor_bias_0005 | or | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | and | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | physics_veto | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | baseline_ungated | 0 | 0 | 0 | – | – | – | – |
| sensor_bias_0007 | or | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | and | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | physics_veto | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | baseline_ungated | 0 | 0 | 0 | – | – | – | – |
| sensor_bias_0010 | or | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | and | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | physics_veto | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| all_three_shared_bias | baseline_ungated | 5 | 5 | 0 | – | – | – | – |
| all_three_shared_bias | or | 0 | 0 | 0 | 10 | 0 | 10 | 0 |
| all_three_shared_bias | and | 1 | 1 | 0 | 9 | 0 | 9 | 0 |
| all_three_shared_bias | physics_veto | 0 | 0 | 0 | 10 | 0 | 10 | 0 |
| medium_fault | baseline_ungated | 5 | 0 | 5 | – | – | – | – |
| medium_fault | or | 5 | 0 | 5 | 0 | 0 | 0 | 0 |
| medium_fault | and | 5 | 0 | 5 | 0 | 0 | 0 | 0 |
| medium_fault | physics_veto | 5 | 0 | 5 | 0 | 0 | 0 | 0 |

## Expected coverage (from first principles, checked against the tables above)

- **settled_values**: healthy V18 = 0.926895 pu (device at v_ref=1.00 injecting q~0.219 MVAr; the no-device power-flow value is 0.913096); medium-fault V18 ~ 0.8935
- **action_threshold_margin**: false action needs claimed V < 0.91 => delta < -0.0169 pu
- **physics_floor**: noiseless raw-alert floor |delta| >= 0.02/3 = 0.0067 pu; with sigma=0.001 noise and 8-sample persistence the EFFECTIVE reliable floor is ~0.010 (delta=-0.007 arms only marginally, reported as measured)
- **chi2_floor**: noiseless |delta| >= 5*0.002 = 0.010 pu (chi2 > 25); with noise: ~0.5 rate at -0.010, reliable from ~-0.012
- **delta_0.005**: stealth: no false action (0.9219 > 0.91); both channels blind (physics 0.015 < 0.02, chi2 6.25 < 25) — documented residual evasion for control-irrelevant bias
- **delta_0.007**: no false action (0.9199 > 0.91); chi2 blind (12.25 < 25); physics marginal (raw residual 0.0218 vs tol 0.02, noise-limited) — measured arm rate reported
- **delta_0.010**: no false action (0.9169 > 0.91); physics reliable (0.909); chi2 borderline (exactly 25 at delta=-0.010, noise flap)
- **delta_0.020**: false actions occur (0.9069 < 0.91); chi2 = 100 and physics both catch immediately; or-mode blocks from the first proposal
- **fault_liveness**: device-q-aware chi2 sees only noise during the fault (no model-gap false alarms); physics ramp transient (~1.5 s) is shorter than persistence (2.0 s) -> does not arm

## Caveats

- SIMULATED only; labels come from the disturbance schedule.
- Device Q and v_ref are assumed authenticated device-side telemetry; an attacker who compromises device telemetry defeats the physics channel (out of scope, stated).
- The physics channel assumes the device droop model and parameters are known and trusted (fictional baseline parameters, see config/hypothetical_statcom.json).
- Network channel on grid_sim is the chi2 state-estimate detector; the CICIDS logistic is NOT fabricated onto grid sim flows — it plugs into the same fusion interface on real data (verdict_from_score).
- Gating is an offline replay of the real DecisionAgent against fused verdicts (no runner modification).

promotion: **not_performed**.
