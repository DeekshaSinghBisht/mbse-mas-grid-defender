# Device and Plant Model (Simulation-Only)

All device parameters live in **`config/hypothetical_statcom.json`**, whose
metadata explicitly labels them **FICTIONAL / HYPOTHETICAL**. They are NOT
manufacturer data, NOT calibrated, NOT validated, and MUST NOT be presented as
such. The relay model below is **idealized and unreviewed**.

## 1. Grid

- **IEEE 33-bus** radial distribution feeder, 12.66 kV base, 10 MVA base,
  slack bus 1.0∠0°.
- Branch/load tables in `grid_sim/ieee33.py` with provenance notes; this data
  variant reproduces the well-known base case: **Vmin ≈ 0.913096 pu @ bus 18,
  Ploss ≈ 202.67 kW** (validated in `tests/test_power_flow.py`).
- **Solver:** backward-forward sweep (flat start, `S/V*` current model) as
  primary; independent Newton–Raphson with dense complex Jacobian as
  cross-check; runs invalid if `solver_max_abs_diff ≥ tol` (1e-7 pu).

## 2. Simulated STATCOM (bus 18)

Source of truth: `config/hypothetical_statcom.json` → `SimulatedStatcom`.

| Parameter | Value (fictional) | Behavior implemented |
|---|---|---|
| `v_ref_min/max_pu` | 1.00 / 1.05 | `set_reference` raises outside bounds; commands outside 1000–1050 milli rejected by protocol/gate envelope |
| `command_delay_s` | 0.5 | Reference changes applied only after the delay elapses (pending queue) |
| `response_lag_s` | 0.5 | First-order lag on internal reference tracking |
| `ramp_limit_mvar_per_s` | 0.3 | Output limited in slope per step |
| `droop_mvar_per_pu` | 3.0 | `q = droop × (v_ref − v_bus)` when `v_bus < v_ref` |
| `q_max_mvar` / `q_min_mvar` | 0.6 / 0.0 | Saturation (device injects only) |
| `enabled` | true | |

Behavior notes (tests in `tests/test_statcom.py`):

- With `v_ref = 1.00` the device injects whenever `V < 1.00` — at
  V18 ≈ 0.927 this means immediate support at power-on. Runner warm-up
  (`t ∈ [−8,0)`, plant-only) settles this transient so scoring starts from a
  matched steady state.
- `accept_failure()` latches simulated failure: commands return
  `accepted=false, failure_code=simulated_device_failure`.
- `device_slowdown(factor)` multiplies `command_delay_s` (slow_device
  scenario uses ×4 → 2.0 s).
- A rejected/invalid reference never changes `pending_reference`.

**Not modeled:** inverter current limits, harmonics, protection of the device
itself, communication to the device (the "device" accepts commands in-process;
the Rust mock actuator plays this role for gated variants), temperature,
aging, fault-ride-through.

## 3. Protection (idealized, unreviewed)

Implemented in `grid_sim/protection.py` (`BusLoadProtection`):

- Watches **bus 18** voltage.
- Trip condition: `V < 0.87 pu` continuously for `0.5 s` (sampling at the
  simulation dt = 0.25 s → detected on the second consecutive sample).
- On trip: bus-18 load is **disconnected**; state latches.
- **No automatic reconnection** under any scenario; a restoration policy would
  be an explicit, separately reviewed feature (not implemented).

**Honest labels:** instantaneous sensing, perfect timing, no relay
coordination study, no dropout/inrush model, threshold not reviewed by a
protection engineer. Do not cite this as a protection design.

## 4. Disturbances (simulation events)

`grid_sim/disturbances.py` (`DisturbanceSchedule`, JSON round-trip):

| Kind | Fields | Effect |
|---|---|---|
| `load_step` | `buses`, `factor` | Multiply nominal loads on listed buses from time `t` |
| `load_change` | `buses`, `factor` | Same, but event `duration_s > 0` restores afterward |
| `line_outage` | `buses` | Force branch flows to 0 (rebuilds incidence) |
| `bus_fault` | `buses` | Multiplies listed bus loads by `factor` (severe faults use 5×) |
| `voltage_sag` | `magnitude` | Slack voltage magnitude = `magnitude` (1.0 pu default) |
| `sensor_bias` | `sensor_id`, `bias_pu` | Add bias to one reading until changed |
| `sensor_stuck` | `sensor_id`, `bias_pu` | Hold last value at `true+bias` |
| `sensor_freeze` | `sensor_id`, `bias_pu` | Stuck value AND frozen observation timestamp (staleness) |
| `comms_outage` | `duration_s` | Freeze primary/reference channels (stale readings) |
| `witness_dropout` | `duration_s` | Witness reading disappears (missing) |
| `cyber_alert` | — | Asserts cyber alert flag (gated variants fail-safe block) |
| `device_slowdown` | `factor` | Multiplies STATCOM command delay |

Invalid events raise at construction (`kind`, `t ≥ 0`, `duration ≥ 0`, finite
fields, sensor kinds require `sensor_id`).

Scenario definitions live in `control/runner.py::build_scenarios`
(18 scenarios — the frozen v0.2 battery of 15 plus `sensor_bias_0005`,
`sensor_bias_0007`, `sensor_bias_0010`, coordinated −0.005/−0.007/−0.010
pu three-sensor biases from t = 1.0 added for Tier-2 #6; faults at
t = 3.0 s; bias −0.02 pu — −0.05 for bad_witness — from t = 1.0; witness
operations at t = 3.2; comms 3.5 + 6 s).

## 5. Sensors

`sensors.SensorSuite` with configurable noise (default 0.0), per-reading
timestamps for staleness, stuck/frozen behavior, missing channels, and
`witness_dropout`. Perception in `control/perception.py` applies the
staleness threshold (`max_age = 1.0 s`) and blocks decisions when readings
are missing/stale — recorded as `perception_blocks`, never silently defaulted.

## 6. What this model is NOT

- Not a EMT/transient model; quasi-steady power flow per step.
- Not validated against field measurements or vendor data.
- Not suitable for protection setting, interconnection study, or compliance
  work without replacement by reviewed engineering models.
