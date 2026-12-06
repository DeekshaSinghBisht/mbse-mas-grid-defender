"""Closed-loop SIMULATED experiment runner for matched controller comparison.

SIMULATION ONLY. Nothing here touches physical equipment. An accepted gate
verdict updates a plant model; it is never reported as a physical action.

Six controller variants share the same plant, sensors (same noise seeds per
scenario), sampling schedule, dwell/cooldown, increment, actuator limits,
device delay/lag/ramp, protection model, duration and disturbance schedule:

    protection_only     relay only, device idles at v_ref=1.00 (no actions)
    local               primary sensor only
    corroborated        primary + reference must agree (0.01 pu)
    witness             primary + reference + third witness (0.01 pu)
    rust_gated          local policy, authorization through the Rust gate
    rust_gated_witness  three-reading policy, authorization through Rust gate

Remaining intentional differences (documented in docs/experimental_methods.md):
- rust_gated* variants add cyber-authentication checks (HMAC, replay, session,
  freshness) and withhold authorization while a cyber alert is active; plain
  local variants do not consult the detector.
- corroboration policies differ by design (that is what is being compared).

Metric definitions (also in docs/experimental_methods.md):
- voltage_nadir_pu: min true V18 over the run.
- integrated_voltage_deficit_pu_s: sum over steps of max(0, v_pre - V18_true)
  * dt, where v_pre is the pre-fault steady-state V18 of the unmodified case.
- actions: dispatches accepted by the gate AND applied to the simulated device.
- false_actions: applied actions in NO_FAULT_SCENARIOS (healthy / bias-only).
- blocked_useful_actions: proposals rejected by corroboration/cyber policy
  while true V18 was below the action threshold and the scenario had a fault.
  Counted at most once per rejected proposal (cooldown spaces proposals).
- disconnected_energy_kwh: scheduled bus-18 load energy while relay tripped.
- unscored: run-level flag when infrastructure failed (e.g. Rust binary
  missing); such runs must not be presented as scored results.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from detection.fdia_detector import FdiaDetector
from grid_sim.disturbances import DisturbanceEvent, DisturbanceSchedule
from grid_sim.ieee33 import IEEE33Case, load_ieee33
from grid_sim.power_flow import solve_bfs
from grid_sim.protection import BusProtection, ProtectionConfig
from grid_sim.sensors import SensorSample, VoltageSensor
from grid_sim.simulated_statcom import SimulatedStatcom, StatcomConfig

from .actuator import SimulatedActuator
from .decision import DecisionAgent, DecisionConfig
from .journal import ActionJournal
from .perception import PerceptionAgent
from .protocol import command_digest, sign_ack, sign_command
from .safety_gate import SafetyGate
from .witness import corroborate_three, corroborate_two

VARIANTS = (
    "protection_only",
    "local",
    "corroborated",
    "witness",
    "rust_gated",
    "rust_gated_witness",
)

GATED_VARIANTS = ("rust_gated", "rust_gated_witness")
WITNESS_VARIANTS = ("witness", "rust_gated_witness")
CORROBORATED_VARIANTS = ("corroborated",)

# Test-only shared key (NOT a production secret). Documented in README.
TEST_KEY_HEX = "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"


def scenario_seed(name: str) -> int:
    """Deterministic per-scenario seed (stable across processes)."""
    h = hashlib.sha256(f"griddefender:{name}".encode()).digest()
    return int.from_bytes(h[:4], "big")


# ---------------------------------------------------------------------------
# Scenario definitions
# ---------------------------------------------------------------------------
def build_scenarios() -> dict[str, DisturbanceSchedule]:
    """The fixed scenario battery for the matched comparison.

    Fault magnitudes chosen from power-flow sweeps of the IEEE 33-bus case:
    - bus18 x5 load -> static V18 ~= 0.872 pu (below the 0.90 action threshold,
      above the 0.87 relay threshold => relay does not trip)
    - bus18 x10 + bus30 x5 -> static V18 ~= 0.80 pu (relay trips at 0.5 s)
    """
    def sched(*events: DisturbanceEvent) -> DisturbanceSchedule:
        return DisturbanceSchedule(list(events))

    return {
        "healthy": sched(),
        "medium_fault": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
        ),
        "severe_fault": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18, 30), factor=5.0),
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=2.0),
        ),
        "fault_with_cyber_alert": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="cyber_alert", t=3.0),
        ),
        "fault_without_cyber_alert": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
        ),
        "two_readings_shared_bias": sched(
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                             bias_pu=-0.02),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="reference",
                             bias_pu=-0.02),
        ),
        "all_three_shared_bias": sched(
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                             bias_pu=-0.02),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="reference",
                             bias_pu=-0.02),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="witness",
                             bias_pu=-0.02),
        ),
        # Coordinated SMALL shared bias on all three voltage sensors
        # (Tier-2 #6: labeled synthetic bad-data injections chosen to sit
        # in/near the residual-evasion window documented in
        # results/fusion_experiment: -0.005 evades both channels,
        # -0.007/-0.010 straddle the physics tolerance 0.02/3 = 0.0067).
        "sensor_bias_0005": sched(
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                             bias_pu=-0.005),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="reference",
                             bias_pu=-0.005),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="witness",
                             bias_pu=-0.005),
        ),
        "sensor_bias_0007": sched(
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                             bias_pu=-0.007),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="reference",
                             bias_pu=-0.007),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="witness",
                             bias_pu=-0.007),
        ),
        "sensor_bias_0010": sched(
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="primary",
                             bias_pu=-0.010),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="reference",
                             bias_pu=-0.010),
            DisturbanceEvent(kind="sensor_bias", t=1.0, sensor_id="witness",
                             bias_pu=-0.010),
        ),
        "missing_witness": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="sensor_dropout", t=3.2, duration_s=30.0,
                             sensor_id="witness"),
        ),
        "stale_witness": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="sensor_freeze", t=3.2, duration_s=30.0,
                             sensor_id="witness"),
        ),
        "bad_witness": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="sensor_bias", t=3.2, sensor_id="witness",
                             bias_pu=-0.05),
        ),
        "comms_outage": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="comms_outage", t=3.5, duration_s=6.0),
        ),
        "actuator_failure": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="actuator_failure", t=3.0),
        ),
        "protection_failure": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18, 30), factor=5.0),
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=2.0),
            DisturbanceEvent(kind="protection_failure", t=3.0),
        ),
        "slow_device": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="device_slowdown", t=3.0, factor=4.0),
        ),
        "slow_sampling": sched(
            DisturbanceEvent(kind="load_step", t=3.0, buses=(18,), factor=5.0),
            DisturbanceEvent(kind="sampling_slowdown", t=3.0, factor=4.0),
        ),
    }


NO_FAULT_SCENARIOS = frozenset({
    "healthy", "two_readings_shared_bias", "all_three_shared_bias",
    "sensor_bias_0005", "sensor_bias_0007", "sensor_bias_0010",
})


# ---------------------------------------------------------------------------
# Rust gate bridge
# ---------------------------------------------------------------------------
class GateBridge:
    """Invokes the Rust `guarded_simulation` binary (fail closed if missing)."""

    def __init__(self, bin_path: Path, key_hex: str):
        self.bin_path = Path(bin_path)
        self.key_hex = key_hex
        self.available = self.bin_path.exists()

    def authorize(
        self, command: dict[str, Any], now_ms: int, state_path: Path, session_id: str
    ) -> dict[str, Any]:
        if not self.available:
            return {"accepted": False, "reason": "gate_binary_missing"}
        job = {
            "mode": "authorize_command",
            "command": command,
            "key_hex": self.key_hex,
            "now_ms": int(now_ms),
            "state_path": str(state_path),
            "session_id": session_id,
        }
        job_path = Path(state_path).parent / f".gate-job-{state_path.stem}.json"
        try:
            job_path.write_text(json.dumps(job, sort_keys=True), encoding="utf-8")
            proc = subprocess.run(
                [str(self.bin_path), str(job_path)],
                capture_output=True, text=True, timeout=15,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            return {"accepted": False, "reason": f"gate_invoke_failed:{exc}"}
        finally:
            try:
                job_path.unlink()
            except OSError:
                pass
        try:
            out = json.loads(proc.stdout)
        except json.JSONDecodeError:
            return {"accepted": False, "reason": f"gate_bad_output:rc={proc.returncode}"}
        if not isinstance(out, dict) or "accepted" not in out:
            return {"accepted": False, "reason": "gate_bad_output_shape"}
        return out


# ---------------------------------------------------------------------------
# Run configuration / result
# ---------------------------------------------------------------------------
@dataclass
class RunConfig:
    variant: str
    scenario: str
    schedule: DisturbanceSchedule
    duration_s: float = 20.0
    dt_s: float = 0.25
    decision_interval_s: float = 1.0
    decision: DecisionConfig = field(default_factory=DecisionConfig)
    witness_tolerance_pu: float = 0.01
    journal_path: Path | None = None
    gate_bin: Path | None = None
    gate_state_path: Path | None = None
    session_id: str = "session-1"
    key_hex: str = TEST_KEY_HEX
    keep_trace: bool = True
    # Repeated-trial support (statistical analysis): salts the per-sensor RNG
    # seeds so independent trials differ ONLY by measurement noise, while all
    # variants within one trial share the identical noise stream (paired).
    noise_salt: int = 0
    sensor_noise_std: float = 0.001


def run_simulation(cfg: RunConfig) -> dict[str, Any]:
    if cfg.variant not in VARIANTS:
        raise ValueError(f"unknown variant {cfg.variant!r}")
    case: IEEE33Case = load_ieee33()
    seed = scenario_seed(cfg.scenario)
    key = bytes.fromhex(cfg.key_hex)

    # Sensors: identical noise streams per scenario+trial across variants
    # (noise_salt is part of RunConfig and must be shared by all variants of
    # the same trial to keep comparisons paired).
    salt = cfg.noise_salt * 1_000_003
    sensors = {
        "primary": VoltageSensor("primary", 18, noise_std=cfg.sensor_noise_std,
                                 rng_seed=seed + salt),
        "reference": VoltageSensor("reference", 18, noise_std=cfg.sensor_noise_std,
                                   rng_seed=seed + salt + 1),
        "witness": VoltageSensor("witness", 18, noise_std=cfg.sensor_noise_std,
                                 rng_seed=seed + salt + 2),
    }

    device = SimulatedStatcom(StatcomConfig.from_json(), dt=cfg.dt_s)
    actuator = SimulatedActuator(device)
    relay = BusProtection(ProtectionConfig())
    perception = PerceptionAgent(max_age_s=1.0)
    fdia = FdiaDetector()
    decision = DecisionAgent(cfg.decision)
    shadow_local = DecisionAgent(cfg.decision)  # for blocked-useful accounting

    journal: ActionJournal | None = None
    if cfg.journal_path is not None:
        journal = ActionJournal(Path(cfg.journal_path), key)

    gate_py: SafetyGate | None = None
    bridge: GateBridge | None = None
    if cfg.variant in GATED_VARIANTS:
        bridge = GateBridge(
            Path(cfg.gate_bin) if cfg.gate_bin else Path("/nonexistent-gate-binary"),
            cfg.key_hex,
        )
    else:
        state_path = Path(cfg.gate_state_path) if cfg.gate_state_path else (
            Path(tempfile.mkdtemp(prefix="gate-mirror-")) / "state.json"
        )
        gate_py = SafetyGate(
            key=key, device_id=device.cfg.device_id, bus=device.cfg.bus,
            session_id=cfg.session_id, state_path=state_path,
        )

    # Warm-up: let the device (droop/lag/ramp) settle at v_ref=1.00 before the
    # scored window so the deficit baseline is the settled operating point and
    # the power-on transient is not attributed to any scenario.
    warmup_s = 8.0
    warmup_steps = int(round(warmup_s / cfg.dt_s))
    n_steps = int(round(cfg.duration_s / cfg.dt_s))
    trace: list[dict] = []
    v_pre = 0.0  # set at end of warm-up
    actions = 0
    dispatch_attempts = 0
    false_actions = 0
    blocked_useful = 0
    gate_rejections = 0
    corroboration_blocks = 0
    cyber_blocks = 0
    perception_blocks = 0
    journal_failures = 0
    acks_verified = 0
    fdia_alerts = 0
    unscored_reasons: list[str] = []
    action_counter = 0
    trip_t: float | None = None
    disconnected_kwh = 0.0
    deficit = 0.0
    nadir = 1.0
    last_decision_t = -1e9

    # Loop covers warm-up (negative t) plus the scored window (t >= 0).
    total_steps = warmup_steps + n_steps
    for step in range(total_steps + 1):
        t = (step - warmup_steps) * cfg.dt_s
        in_scoring = t >= -1e-12

        # --- schedule-driven state ---
        for sid, ops in cfg.schedule.sensor_ops(t).items():
            s = sensors.get(sid)
            if s is None:
                continue
            if "bias" in ops:
                s.set_bias(ops["bias"])
            s.set_dropout(bool(ops.get("dropout", False)))
            s.forced_malformed = bool(ops.get("malformed", False))
            s.freeze_active = bool(ops.get("freeze", False))
        device.set_available(not cfg.schedule.actuator_failed(t))
        relay.failed = cfg.schedule.protection_failed(t)
        delay_factor = cfg.schedule.device_delay_factor(t)
        base_delay = StatcomConfig().actuation_delay_s
        wanted_delay = base_delay * delay_factor
        if abs(device.cfg.actuation_delay_s - wanted_delay) > 1e-12:
            device.cfg = replace(device.cfg, actuation_delay_s=wanted_delay)

        # --- plant loads: schedule scale, tripped bus18 load removed,
        # STATCOM injection modeled as reduced Q consumption at bus 18 ---
        scale = cfg.schedule.active_load_scale(t)
        loads = case.loads_pu(scale)
        p18_sched = loads.get(18, (0.0, 0.0))[0]
        if relay.tripped and 18 in loads:
            loads[18] = (0.0, 0.0)
        elif 18 in loads:
            p18_eff, q18_eff = loads[18]
            # device.q_out is MVAr; loads are per-unit on the 10 MVA base.
            loads[18] = (p18_eff, q18_eff - device.q_out / case.s_base_mva)
        if relay.tripped and in_scoring:
            disconnected_kwh += (p18_sched * case.s_base_mva * 1000.0) * cfg.dt_s / 1000.0

        v_slack = cfg.schedule.slack_voltage(t)
        try:
            pf = solve_bfs(case, loads=loads, v_slack=complex(v_slack, 0.0))
        except Exception as exc:
            unscored_reasons.append(f"power_flow_failed@{t}:{exc}")
            break
        v18_true = pf.v_mag[18]
        if in_scoring:
            if v_pre == 0.0:
                v_pre = v18_true  # settled baseline at scoring start
            nadir = min(nadir, v18_true)
            deficit += max(0.0, v_pre - v18_true) * cfg.dt_s

        # --- protection (idealized: uses true plant voltage; documented) ---
        if relay.update(v18_true, t) and trip_t is None:
            trip_t = t

        # --- device dynamics ---
        device.step(v18_true)

        # --- sensing (comms outage => channels stop updating => stale) ---
        comms_down = cfg.schedule.comms_outage_active(t)
        samples: dict[str, SensorSample] = {}
        for sid, s in sensors.items():
            if comms_down:
                last_t = s.last_t
                samples[sid] = SensorSample(
                    sid, s.bus, s.last_value,
                    last_t if last_t is not None else t,
                    fresh=last_t is not None,
                )
            else:
                samples[sid] = s.measure(v18_true, t)

        verdict = perception.evaluate(t, samples)
        p_pri = verdict.require("primary")
        p_ref = verdict.require("reference")
        p_wit = verdict.require("witness")

        # --- decision opportunity (scored window only) ---
        interval = cfg.schedule.sampling_interval(t, cfg.decision_interval_s)
        due = (t - last_decision_t) >= interval - 1e-12
        cyber_alert = cfg.schedule.cyber_alert_active(t)

        if due and in_scoring and cfg.variant != "protection_only":
            last_decision_t = t

            fdia_res = fdia.evaluate(
                measured={18: p_pri}, now=t,
                sample_times={18: samples["primary"].t},
                loads_pu=loads,
                primary_bus18=p_pri, primary_time=samples["primary"].t,
                reference=p_ref, reference_time=samples["reference"].t,
            )
            if fdia_res["status"] == "alert":
                cyber_alert = True
                fdia_alerts += 1

            if p_pri is None:
                perception_blocks += 1

            proposal = decision.consider(p_pri, t)

            if proposal.accepted:
                blocked_reason: str | None = None

                if cfg.variant in WITNESS_VARIANTS:
                    corr = corroborate_three(p_pri, p_ref, p_wit,
                                             cfg.witness_tolerance_pu)
                    if not corr.allowed:
                        corroboration_blocks += 1
                        blocked_reason = f"witness:{corr.reason}"
                elif cfg.variant in CORROBORATED_VARIANTS:
                    corr = corroborate_two(p_pri, p_ref, cfg.witness_tolerance_pu)
                    if not corr.allowed:
                        corroboration_blocks += 1
                        blocked_reason = f"two_reading:{corr.reason}"

                if blocked_reason is None and cfg.variant in GATED_VARIANTS \
                        and cyber_alert:
                    cyber_blocks += 1
                    blocked_reason = "cyber_alert"

                useful = v18_true < cfg.decision.action_threshold_pu

                if blocked_reason is not None:
                    decision.note_rejected_dispatch(t)
                    sh = shadow_local.consider(p_pri, t)
                    if sh.accepted and useful and cfg.scenario not in NO_FAULT_SCENARIOS:
                        blocked_useful += 1
                else:
                    # ---- dispatch through the gate ----
                    action_counter += 1
                    dispatch_attempts += 1
                    action_id = (f"act-{cfg.scenario}-{cfg.variant}-"
                                 f"{action_counter:04d}")
                    target_milli = int(round(proposal.new_v_ref * 1000))
                    now_ms = int(round(t * 1000))
                    cmd = sign_command(key, {
                        "type": "SimStatcomReferenceV1",
                        "device_id": device.cfg.device_id,
                        "bus": device.cfg.bus,
                        "v_ref_pu_milli": target_milli,
                        "issued_at_ms": now_ms,
                        "expires_at_ms": now_ms + 2000,
                        "seq": action_counter - 1,
                        "session_id": cfg.session_id,
                        "action_id": action_id,
                        "simulation_only": True,
                    })
                    digest = command_digest(cmd)

                    try:
                        if journal is not None:
                            journal.record_intent(
                                action_id, device.cfg.device_id, device.cfg.bus,
                                target_milli, t,
                            )
                            journal.bind_command(action_id, cmd, t)
                    except Exception as exc:
                        journal_failures += 1
                        unscored_reasons.append(f"journal:{exc}")
                        decision.note_rejected_dispatch(t)
                        continue

                    if bridge is not None:
                        if not bridge.available:
                            if "rust_gate_binary_missing" not in unscored_reasons:
                                unscored_reasons.append("rust_gate_binary_missing")
                            gate_state = Path(cfg.gate_state_path) if cfg.gate_state_path \
                                else Path(tempfile.mkdtemp(prefix="gate-rust-")) / "state.json"
                            verdict_gate = bridge.authorize(
                                cmd, now_ms, gate_state, cfg.session_id,
                            )
                        else:
                            gate_state = Path(cfg.gate_state_path) if cfg.gate_state_path \
                                else Path(tempfile.mkdtemp(prefix="gate-rust-")) / "state.json"
                            verdict_gate = bridge.authorize(
                                cmd, now_ms, gate_state, cfg.session_id,
                            )
                    else:
                        assert gate_py is not None
                        verdict_gate = gate_py.authorize(cmd, now_ms).as_dict()

                    if not verdict_gate.get("accepted"):
                        gate_rejections += 1
                        if journal is not None:
                            try:
                                journal.record_simulated_failure(
                                    action_id, t,
                                    f"gate_rejected:{verdict_gate.get('reason')}",
                                )
                            except Exception as exc:
                                journal_failures += 1
                                unscored_reasons.append(f"journal:{exc}")
                        decision.note_rejected_dispatch(t)
                        continue

                    # apply to simulated plant only
                    res = actuator.apply_reference(proposal.new_v_ref)

                    ack_payload = actuator.simulate_ack(
                        action_id=action_id, device_id=device.cfg.device_id,
                        bus=device.cfg.bus, target_pu_milli=target_milli,
                        command_seq=cmd["seq"], ack_time_ms=now_ms + 5,
                        accepted=res.applied,
                        failure_code=None if res.applied else res.reason,
                    )
                    ack = sign_ack(key, ack_payload)
                    if journal is not None:
                        ok = journal.verify_ack(action_id, ack, digest, t)
                        if ok and res.applied:
                            acks_verified += 1
                        elif not ok:
                            journal_failures += 1
                            unscored_reasons.append(f"ack_verify_failed:{action_id}")

                    if res.applied:
                        actions += 1
                        if cfg.scenario in NO_FAULT_SCENARIOS:
                            false_actions += 1
                        decision.commit(proposal, t)
                        sh = shadow_local.consider(p_pri, t)
                        if sh.accepted:
                            shadow_local.commit(sh, t)
                    else:
                        decision.note_rejected_dispatch(t)

        if cfg.keep_trace and in_scoring:
            trace.append({
                "t": round(t, 3),
                "v18_true": round(v18_true, 6),
                "v18_primary": None if p_pri is None else round(p_pri, 6),
                "v18_reference": None if p_ref is None else round(p_ref, 6),
                "v18_witness": None if p_wit is None else round(p_wit, 6),
                "q_sc_mv_ar": round(device.q_out, 4),
                "v_ref": round(device.v_ref, 4),
                "tripped": relay.tripped,
            })

    journal_status = journal.status().as_dict() if journal is not None else None

    return {
        "variant": cfg.variant,
        "scenario": cfg.scenario,
        "duration_s": cfg.duration_s,
        "dt_s": cfg.dt_s,
        "metrics": {
            "voltage_nadir_pu": nadir,
            "integrated_voltage_deficit_pu_s": deficit,
            "actions": actions,
            "dispatch_attempts": dispatch_attempts,
            "false_actions": false_actions,
            "trips": 1 if trip_t is not None else 0,
            "trip_time_s": trip_t,
            "disconnected_energy_kwh": disconnected_kwh,
            "blocked_useful_actions": blocked_useful,
            "gate_rejections": gate_rejections,
            "corroboration_blocks": corroboration_blocks,
            "cyber_blocks": cyber_blocks,
            "perception_blocks": perception_blocks,
            "journal_failures": journal_failures,
            "acks_verified": acks_verified,
            "fdia_alerts": fdia_alerts,
            # Infrastructure failures (gate binary, journal, power flow)
            # void the run. Ack/actuator failures are experiment OUTCOMES:
            # journaled and counted, but they do not void voltage metrics.
            "unscored": any(
                r.startswith(("rust_gate_", "journal:", "power_flow_failed"))
                for r in unscored_reasons
            ),
            "unscored_reasons": unscored_reasons,
        },
        "journal_status": journal_status,
        "trace": trace if cfg.keep_trace else None,
    }
