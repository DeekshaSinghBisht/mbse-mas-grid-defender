# Matched controller comparison (SIMULATED)

> **Simulation only.** All numbers below were produced by this run of the research prototype on the IEEE 33-bus case. They are not physical measurements, not independently validated, and must not be compared against historical numbers from any other project. Scenarios are selected illustrative cases.

- Simulation duration per run: 20.0 s
- Rust gate binary present: True
- Timestamps/wall-times intentionally omitted so reruns are byte-for-byte reproducible


## voltage_nadir_pu

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| all_three_shared_bias | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |
| bad_witness | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| comms_outage | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| fault_with_cyber_alert | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| fault_without_cyber_alert | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| healthy | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |
| medium_fault | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| missing_witness | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| protection_failure | 0.77599 | 0.77599 | 0.77599 | 0.77599 | 0.77599 | 0.77599 |
| sensor_bias_0005 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |
| sensor_bias_0007 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |
| sensor_bias_0010 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |
| severe_fault | 0.77599 | 0.77599 | 0.77599 | 0.77599 | 0.77599 | 0.77599 |
| slow_device | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| slow_sampling | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| stale_witness | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 | 0.88698 |
| two_readings_shared_bias | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 | 0.92690 |

## integrated_voltage_deficit_pu_s

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0.688561 | 0.688561 | 0.688561 | 0.688561 | 0.688561 | 0.688561 |
| all_three_shared_bias | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| bad_witness | 0.578482 | 0.479686 | 0.479686 | 0.552081 | 0.479686 | 0.552081 |
| comms_outage | 0.578482 | 0.511597 | 0.511597 | 0.511597 | 0.511597 | 0.511597 |
| fault_with_cyber_alert | 0.578482 | 0.479686 | 0.479686 | 0.479686 | 0.578482 | 0.578482 |
| fault_without_cyber_alert | 0.578482 | 0.479686 | 0.479686 | 0.479686 | 0.479686 | 0.479686 |
| healthy | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| medium_fault | 0.578482 | 0.479686 | 0.479686 | 0.479686 | 0.479686 | 0.479686 |
| missing_witness | 0.578482 | 0.479686 | 0.479686 | 0.552081 | 0.479686 | 0.552081 |
| protection_failure | 2.130627 | 2.115027 | 2.115027 | 2.115027 | 2.115027 | 2.115027 |
| sensor_bias_0005 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| sensor_bias_0007 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| sensor_bias_0010 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |
| severe_fault | 0.936094 | 0.936094 | 0.936094 | 0.936094 | 0.936094 | 0.936094 |
| slow_device | 0.578482 | 0.491685 | 0.491685 | 0.491685 | 0.491685 | 0.491685 |
| slow_sampling | 0.578482 | 0.531282 | 0.531282 | 0.531282 | 0.531282 | 0.531282 |
| stale_witness | 0.578482 | 0.479686 | 0.479686 | 0.552081 | 0.479686 | 0.552081 |
| two_readings_shared_bias | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 | 0.000000 |

## actions

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| all_three_shared_bias | 0 | 4 | 4 | 4 | 0 | 0 |
| bad_witness | 0 | 5 | 5 | 1 | 5 | 1 |
| comms_outage | 0 | 5 | 5 | 5 | 5 | 5 |
| fault_with_cyber_alert | 0 | 5 | 5 | 5 | 0 | 0 |
| fault_without_cyber_alert | 0 | 5 | 5 | 5 | 5 | 5 |
| healthy | 0 | 0 | 0 | 0 | 0 | 0 |
| medium_fault | 0 | 5 | 5 | 5 | 5 | 5 |
| missing_witness | 0 | 5 | 5 | 1 | 5 | 1 |
| protection_failure | 0 | 5 | 5 | 5 | 5 | 5 |
| sensor_bias_0005 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | 0 | 0 | 0 | 0 | 0 | 0 |
| severe_fault | 0 | 5 | 5 | 5 | 5 | 5 |
| slow_device | 0 | 5 | 5 | 5 | 5 | 5 |
| slow_sampling | 0 | 4 | 4 | 4 | 4 | 4 |
| stale_witness | 0 | 5 | 5 | 1 | 5 | 1 |
| two_readings_shared_bias | 0 | 4 | 4 | 0 | 0 | 0 |

## false_actions

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| all_three_shared_bias | 0 | 4 | 4 | 4 | 0 | 0 |
| bad_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| comms_outage | 0 | 0 | 0 | 0 | 0 | 0 |
| fault_with_cyber_alert | 0 | 0 | 0 | 0 | 0 | 0 |
| fault_without_cyber_alert | 0 | 0 | 0 | 0 | 0 | 0 |
| healthy | 0 | 0 | 0 | 0 | 0 | 0 |
| medium_fault | 0 | 0 | 0 | 0 | 0 | 0 |
| missing_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| protection_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | 0 | 0 | 0 | 0 | 0 | 0 |
| severe_fault | 0 | 0 | 0 | 0 | 0 | 0 |
| slow_device | 0 | 0 | 0 | 0 | 0 | 0 |
| slow_sampling | 0 | 0 | 0 | 0 | 0 | 0 |
| stale_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| two_readings_shared_bias | 0 | 4 | 4 | 0 | 0 | 0 |

## trips

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| all_three_shared_bias | 0 | 0 | 0 | 0 | 0 | 0 |
| bad_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| comms_outage | 0 | 0 | 0 | 0 | 0 | 0 |
| fault_with_cyber_alert | 0 | 0 | 0 | 0 | 0 | 0 |
| fault_without_cyber_alert | 0 | 0 | 0 | 0 | 0 | 0 |
| healthy | 0 | 0 | 0 | 0 | 0 | 0 |
| medium_fault | 0 | 0 | 0 | 0 | 0 | 0 |
| missing_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| protection_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | 0 | 0 | 0 | 0 | 0 | 0 |
| severe_fault | 1 | 1 | 1 | 1 | 1 | 1 |
| slow_device | 0 | 0 | 0 | 0 | 0 | 0 |
| slow_sampling | 0 | 0 | 0 | 0 | 0 | 0 |
| stale_witness | 0 | 0 | 0 | 0 | 0 | 0 |
| two_readings_shared_bias | 0 | 0 | 0 | 0 | 0 | 0 |

## disconnected_energy_kwh

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| all_three_shared_bias | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| bad_witness | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| comms_outage | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| fault_with_cyber_alert | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| fault_without_cyber_alert | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| healthy | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| medium_fault | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| missing_witness | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| protection_failure | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| sensor_bias_0005 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| sensor_bias_0007 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| sensor_bias_0010 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| severe_fault | 14.8500 | 14.8500 | 14.8500 | 14.8500 | 14.8500 | 14.8500 |
| slow_device | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| slow_sampling | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| stale_witness | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| two_readings_shared_bias | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

## blocked_useful_actions

| scenario | protection_only | local | corroborated | witness | rust_gated | rust_gated_witness |
|---|---|---|---|---|---|---|
| actuator_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| all_three_shared_bias | 0 | 0 | 0 | 0 | 0 | 0 |
| bad_witness | 0 | 0 | 0 | 8 | 0 | 8 |
| comms_outage | 0 | 0 | 0 | 0 | 0 | 0 |
| fault_with_cyber_alert | 0 | 0 | 0 | 0 | 9 | 9 |
| fault_without_cyber_alert | 0 | 0 | 0 | 0 | 0 | 0 |
| healthy | 0 | 0 | 0 | 0 | 0 | 0 |
| medium_fault | 0 | 0 | 0 | 0 | 0 | 0 |
| missing_witness | 0 | 0 | 0 | 8 | 0 | 8 |
| protection_failure | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0005 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0007 | 0 | 0 | 0 | 0 | 0 | 0 |
| sensor_bias_0010 | 0 | 0 | 0 | 0 | 0 | 0 |
| severe_fault | 0 | 0 | 0 | 0 | 0 | 0 |
| slow_device | 0 | 0 | 0 | 0 | 0 | 0 |
| slow_sampling | 0 | 0 | 0 | 0 | 0 | 0 |
| stale_witness | 0 | 0 | 0 | 8 | 0 | 8 |
| two_readings_shared_bias | 0 | 0 | 0 | 0 | 0 | 0 |

## Fairness statement

All variants share: sampling schedule, dwell/cooldown, action increment, actuator envelope, plant model, device delay/lag/ramp, protection model, simulation duration, disturbance schedule and per-scenario sensor noise seeds. Intentional differences: the Rust-gated variants add authentication/replay/session checks and withhold authorization during a cyber alert; corroboration variants differ in the number of readings required (that is the treatment under study).

## Metrics definitions

- `voltage_nadir_pu`: minimum true V18 during the scored window.
- `integrated_voltage_deficit_pu_s`: sum max(0, v_pre - V18_true) * dt over the scored window, v_pre = settled pre-fault V18.
- `actions`: gate-accepted dispatches applied to the simulated device.
- `false_actions`: applied actions in no-fault scenarios (healthy / bias-only).
- `blocked_useful_actions`: proposals rejected by corroboration/cyber policy while true V18 was below the action threshold in a fault scenario.
- `trips` / `disconnected_energy_kwh`: idealized relay operation on the modeled bus-18 load.
