# Architecture

**MBSE MAS Grid Defender — simulation-only research prototype.**
This document describes the implemented Python/Rust system as it exists in this
repository. Nothing described here has been validated against physical
equipment.

## 1. System overview

```
                 ┌──────────────────────────────────────────────────────┐
                 │                    control.runner                    │
                 │  (matched evaluation harness: variants × scenarios)  │
                 └──────┬───────────────────────────────────┬───────────┘
                        │ steps                             │ reads
        ┌───────────────▼────────────────┐      ┌───────────▼──────────────┐
        │           grid_sim             │      │   control (Python)       │
        │  ieee33 ── power_flow (BFS)    │      │  perception → witness →  │
        │  sensors ─ disturbances        │      │  decision → safety_gate  │
        │  simulated_statcom (delay,     │      │  → journal → actuator    │
        │   ramp, droop, limits)         │      └───────────┬──────────────┘
        │  protection (relay trip/latch) │                  │ authorize
        └───────────────▲────────────────┘                  │
                        │ plant state (V, loads)    ┌───────▼──────────────────┐
                                                │ Rust safety gate          │
                                                │ grid_defender_core        │
                                                │ authorize_command /       │
                                                │ verify_ack / full_mock    │
                                                │ + sequence-state file     │
                                                └───────────────────────────┘
```

Two independent layers gate every simulated actuation:

1. **Python `control.safety_gate`** — reference implementation of the 10-rule
   gate (used by `local`, `corroborated`, `witness` variants).
2. **Rust `grid_defender_core`** — separate implementation used by
   `rust_gated` / `rust_gated_witness` variants; the Python runner invokes it
   as a subprocess per command (`mode=authorize_command`), fails closed if the
   binary is missing/timeout/bad output, and mirrors `verify_ack` locally.

## 2. grid_sim (plant + devices)

| Module | Responsibility |
|---|---|
| `ieee33.py` | 33-bus branch/load tables (documented provenance), nominal loads, `S_base=10 MVA`, `V_base=12.66 kV`, slack `1.0∠0°`. |
| `power_flow.py` | Backward-forward sweep (flat-start, `S/V*` model) primary solver; independent Newton–Raphson with dense complex Jacobian as cross-check. `PowerFlowResult.solver_max_abs_diff` must be `< tol` or the run is invalid. |
| `sensors.py` | Bus V measurement with configurable noise/stuck/missing/extra readings; each reading carries its own observation timestamp (used for staleness). |
| `disturbances.py` | Event schedule (JSON round-trip): `load_step`, `load_change`, `line_outage`, `bus_fault`, `voltage_sag`, `sensor_bias`, `sensor_stuck`, `sensor_freeze`, `comms_outage`, `witness_dropout`, `cyber_alert`, `device_slowdown`. |
| `simulated_statcom.py` | Device model from `config/hypothetical_statcom.json` (FICTIONAL): bounded Vref 1.00–1.05 pu, command delay, first-order lag, MVAr/s ramp, 3 MVAr/pu droop, reactive limits; `accept_failure()` for actuator-failure simulation; `device_slowdown()` for delay×N. |
| `protection.py` | Idealized, unreviewed relay model: bus-18 load trips when `V < 0.87 pu` sustained `0.5 s`; latched; no automatic reconnection (explicit restoration only, off by default). |

## 3. detection (independent detector-evaluation workflow)

| Module | Responsibility |
|---|---|
| `features.py` | Frozen `FEATURE_ORDER` (6 features), NaN-safe `validate_row` with per-field diagnostics; `validate_record` for `flow_id`, `label`, `feature_time`. |
| `fdia_detector.py` | Chi-square FDIA check on primary vs reference + cross-check against witness; frozen thresholds (chi² 25.0, ref tol 0.01 pu, max age 1.0 s); stale → `unscored` reason, never coerced. |
| `ddos_detector.py` | `FrozenModel` loads JSON, checks `schema_version`, `feature_order`, `model_hash`; scoring re-validates rows; `score_record` returns scored/unscored. |
| `train.py` | Optional **synthetic** training (seed 20261204) to produce a frozen-model artifact; Youden-J threshold. Not used by locked evaluation of real data. |
| `evaluate.py` | Locked evaluation: model hash, dataset hash, frozen threshold, null-not-zero denominators (ADR null when no attack events; FPR/h null when no exposure), promotion = `not_performed`. |

**Private tooling:** `scripts/curator_split_audit.py` (split overlap/freshness
audit; `--split name=path`), `scripts/locked_logistic_holdout.py` (locked-path
scoring; `--data`). The private curator input script is NOT part of this
release (see limitations).

## 4. control (multi-agent command path)

Pipeline executed per decision opportunity (warm-up `t ∈ [−8,0)` excluded):

```
perception (stale/gate/missing → blocked)
  → witness corroboration (3-reading: |spread| ≤ 0.01; 2-reading: |Δ| ≤ 0.01)
  → decision (threshold 0.91, hysteresis 0.90, increment 0.01,
              dwell 2 s, cooldown 2 s, bounded 1.00–1.05,
              optional FDIA alert + cyber policy blocks)
  → safety gate (10 ordered rules, fail-closed)
  → simulated actuator (delay → q_out via droop)
  → journal intent → bind → ack verify
  → plant step (loads, protection, devices, sensors)
```

- **Protocol** (`protocol.py`): integer-only canonical fields
  (`v_ref_pu_milli`, timestamps, seq), domain-separated MACs
  (`griddefender/v1|SimStatcomReferenceV1|` vs `...SimStatcomAckV1|`), strict
  JSON types, exact field sets.
- **Journal** (`journal.py`): SQLite states `NO_ACTION → INTENT_RECORDED →
  COMMAND_BOUND → SIMULATED_ACK_VERIFIED | OUTCOME_UNKNOWN | FAILED`;
  blocking states refuse new actions until explicit `reconcile()`;
  `can_authorize_action` gate; read-only `status()` (delivery and physical
  application always reported `unknown`).
- **Runner** (`runner.py`): six variants, eighteen scenarios (fifteen in
  the frozen v0.2 battery + three `sensor_bias_*` added for Tier-2 #6),
  matched warm-up
  (`warmup_until_s=0` default so every variant sees an identical pre-fault
  operating point), trace recording only during the scored window, metrics
  (deficit, nadir, false actions in `NO_FAULT_SCENARIOS`, `blocked_useful`
  only when the true plant is below threshold, disconnected energy,
  `unscored` for infrastructure failures only).

## 5. grid_defender_core (Rust safety-gate prototype)

| Crate item | Purpose |
|---|---|
| `protocol.rs` | Byte-exact canonicalization matching Python (`griddefender/v1\|<type>\|` over sorted fields except `mac`), strict JSON decode, integer-only fields, envelope checks. |
| `authentication.rs` | HMAC-SHA256; ack and command verification. |
| `safety_gate.rs` | The 10 ordered rules; verdicts mirror the Python mirror (`replay_detected`, `session_mismatch`, `mac_invalid`, …). |
| `replay_protection.rs` | Persist-before-accept sequence state (`{session_id, last_seq}` JSON file); corrupt/foreign session → `corrupt_gate_state` fail-closed. |
| `simulated_actuator.rs` | Mock device: accepts `SimStatcomReferenceV1`, returns `SimStatcomAckV1` (`accepted`/`failure_code`). |
| `perception.rs`, `decision.rs` | Mirror the local policy for the standalone binary. |
| `src/bin/guarded_simulation.rs` | Job-file JSON interface used by the Python runner and cross-language tests (`authorize_command`, `verify_ack`, `full_mock_flow`); `--selftest` runs the mock flow and exits 0/1. |
| `src/main.rs` | `grid_defender` demo binary (10 s, 1 Hz decisions, 10 commands) + `--selftest`. |
| `tests/cross_language.rs` | Loads Python-signed fixture vectors (`tests/fixtures/gate_vectors.json`, generated by Python) and asserts identical verdicts; round-trips commands through `run_job`. |

Domain separation: command MAC and ack MAC use different context strings, so a
captured ack can never be replayed as a command (and vice versa).

## 6. Evaluation layout

- `scripts/compare_controllers.py` — full matrix (6 variants × all
  scenarios; frozen v0.2 results were 6 × 15 = 90 runs),
  writes `results/controller_comparison.{json,csv,md}` + matched tables
  (paired vs protection-only) + reproducibility block.
- Tier-2: `scripts/certified_robustness.py`, `scripts/conformal_threshold.py`
  (real split), `scripts/evaluate_fusion.py` + `detection/fusion.py`
  (SIMULATED), `scripts/gate_model_check.py` (exhaustive machine check),
  `scripts/byzantine_quorum.py` (SIMULATED).
- `scripts/evaluate_common_bias.py` — common-bias/witness/missing-witness
  experiment, writes `results/common_bias_experiment.{json,md}`.
- `scripts/run_simulation.py` — single-run CLI (`--list` enumerates).
- `scripts/check_reproduction_prerequisites.py`, `verify_study_freeze.py`,
  `inspect_action_journal.py`, `make_fixture_data.py`, `locked_logistic_holdout.py`,
  `curator_split_audit.py` — governance/tooling entry points.

## 7. Trust boundaries and honest labels

- **Simulated only.** Ack verification proves local verification of a
  *simulated* acknowledgment. `delivery_status` and
  `physical_application_status` are always `unknown`.
- **Test HMAC key** `TEST_KEY_HEX` (visible in source) is for fixtures/tests
  only; production use requires provisioned keys (not provided here).
- **Local SQLite journal** does not prove rollback resistance, power-loss
  safety, multi-host fencing, or exactly-once physical action (stated in the
  status tool disclaimer).
- **Fictional device config** — `config/hypothetical_statcom.json` is not
  manufacturer data and is not validated.
