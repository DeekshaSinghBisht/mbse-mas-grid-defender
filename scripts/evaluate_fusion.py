#!/usr/bin/env python3
"""Cross-layer fusion evaluation: grid-physics ⊕ network channel (#6).

IMPLEMENTS I-001's missing independent channel: fuse the state-estimate
(network) detector with the STATCOM device's own droop-physics residual
check, and evaluate on labeled SYNTHETIC bad-data injections plus faults.

Channels (see detection/fusion.py for semantics):
  - network: FdiaDetector (chi-square state-estimate residual +
    primary/reference consistency) — the network-side channel; on real
    traffic data the same fusion plugs in the frozen CICIDS logistic via
    verdict_from_score() (not fabricated onto grid_sim).
  - physics: DevicePhysicsCheck — Q_device vs clip(droop*(v_ref -
    V_claimed)); device-side telemetry outside the sensor path.

Battery (all SIMULATED, labels from the disturbance schedule):
  healthy                      no attack, no fault        (FPR window)
  sensor_bias_0005/7/10        coordinated 3-sensor bias  (attack label
                                 from t=1.0; chosen around the physics
                                 tolerance 0.02/3 = 0.0067 pu)
  all_three_shared_bias        -0.02 (large; network catches)
  medium_fault                 load step at t=3.0         (liveness)

Per sample: both channels -> verdicts; per mode (or / and /
physics_veto): fused verdict. Report:
  A) detection rates per channel/mode in labeled windows
  B) action gating: replay the REAL DecisionAgent over the claimed
     voltage; a proposal is allowed only if the fused status is "ok"
     at that instant (rejected proposals apply the same cooldown as the
     runner). Compared against the ungated baseline.

PERSISTENCE: physics requires 8 consecutive raw alerts (2.0 s >= droop
settling) — this both suppresses fault-transient false alerts and costs
2 s of attack-detection latency; both are reported, not hidden.

SIMULATION ONLY. promotion: not_performed.

Usage:
  python scripts/evaluate_fusion.py --out results/fusion_experiment
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.decision import DecisionAgent, DecisionConfig
from control.runner import RunConfig, build_scenarios, run_simulation
from detection.fdia_detector import FdiaDetector
from detection.fusion import (
    DevicePhysicsCheck,
    fuse,
    verdict_from_fdia,
)
from grid_sim.ieee33 import load_ieee33

SCENARIOS = (
    "healthy",
    "sensor_bias_0005",
    "sensor_bias_0007",
    "sensor_bias_0010",
    "all_three_shared_bias",
    "medium_fault",
)
MODES = ("or", "and", "physics_veto")
BIAS_T0 = 1.0
FAULT_T0 = 3.0


def scenario_labels(scenario: str, t: float) -> dict:
    """Ground truth from the schedule definition (never from outputs)."""
    if scenario.startswith("sensor_bias") or \
            scenario == "all_three_shared_bias":
        return {"attack": t >= BIAS_T0, "fault": False}
    if scenario == "medium_fault":
        return {"attack": False, "fault": t >= FAULT_T0}
    return {"attack": False, "fault": False}


def run_trace(scenario: str, scenarios: dict, duration: float,
              gate_bin: Path) -> list:
    with tempfile.TemporaryDirectory(prefix="fusion-") as td:
        cfg = RunConfig(
            variant="protection_only", scenario=scenario,
            schedule=scenarios[scenario], duration_s=duration,
            journal_path=Path(td) / "journal.db",
            gate_state_path=Path(td) / "gate.json",
            gate_bin=gate_bin, keep_trace=True,
        )
        r = run_simulation(cfg)
    trace = r.get("trace")
    if not trace:
        raise RuntimeError(f"no trace for {scenario}")
    return trace


def evaluate_channels(trace: list, schedule, scenario: str) -> dict:
    """Per-sample channel verdicts + fused verdicts per mode."""
    case = load_ieee33()
    fdia = FdiaDetector()
    physics = DevicePhysicsCheck()

    rows = []
    for row in trace:
        t = row["t"]
        p_pri = row["v18_primary"]
        p_ref = row["v18_reference"]
        # network channel: state-estimate chi2 + consistency. Loads =
        # schedule scale, with the device's known Q injection modeled as
        # reduced Q consumption at bus 18 — exactly as the runner's plant
        # model does (device Q is authenticated device-side telemetry).
        loads = case.loads_pu(schedule.active_load_scale(t))
        p18, q18 = loads.get(18, (0.0, 0.0))
        s_base = case.s_base_mva
        loads[18] = (p18, q18 - float(row["q_sc_mv_ar"]) / s_base)
        fdia_res = fdia.evaluate(
            measured={18: p_pri}, now=t, sample_times={18: t},
            loads_pu=loads,
            primary_bus18=p_pri, primary_time=t,
            reference=p_ref, reference_time=t,
        )
        net = verdict_from_fdia(fdia_res)
        # physics channel: device-side Q and v_ref from the trace
        phys = physics.evaluate(
            q_sc_mv_ar=row["q_sc_mv_ar"], v_ref=row["v_ref"],
            v_claimed=p_pri, now=t, sample_time=t,
        )
        fused = {m: fuse(net, phys, m) for m in MODES}
        labels = scenario_labels(scenario, t)
        rows.append({
            "t": t, "v18_true": row["v18_true"], "v18_primary": p_pri,
            "network": net, "physics": phys, "fused": fused,
            **labels,
        })
    return rows


def detection_metrics(rows: list) -> dict:
    """Sample-level detection rates in labeled windows."""

    def rate(verdicts, pred) -> dict:
        sel = [v for r, v in zip(rows, verdicts) if pred(r)]
        if not sel:
            return {"n": 0, "alert_rate": None, "unscored_rate": None}
        return {
            "n": len(sel),
            "alert_rate": sum(v.status == "alert" for v in sel) / len(sel),
            "unscored_rate": sum(v.status == "unscored" for v in sel)
            / len(sel),
        }

    net = [r["network"] for r in rows]
    phys = [r["physics"] for r in rows]
    out = {
        "network": {
            "attack_window": rate(net, lambda r: r["attack"]),
            "fault_window": rate(net, lambda r: r["fault"]),
            "clean_window": rate(net,
                                 lambda r: not r["attack"]
                                 and not r["fault"]),
        },
        "physics": {
            "attack_window": rate(phys, lambda r: r["attack"]),
            "fault_window": rate(phys, lambda r: r["fault"]),
            "clean_window": rate(phys,
                                 lambda r: not r["attack"]
                                 and not r["fault"]),
        },
    }
    for m in MODES:
        fv = [r["fused"][m] for r in rows]
        out[f"fuse_{m}"] = {
            "attack_window": rate(fv, lambda r: r["attack"]),
            "fault_window": rate(fv, lambda r: r["fault"]),
            "clean_window": rate(fv,
                                 lambda r: not r["attack"]
                                 and not r["fault"]),
        }
    return out


def gate_metrics(rows: list, scenario: str) -> dict:
    """Replay the real DecisionAgent; gate proposals on fused status."""
    results = {"baseline_ungated": {"actions": 0, "false_actions": 0,
                                    "useful_actions": 0}}
    # baseline: no gate
    agent = DecisionAgent(DecisionConfig())
    for r in rows:
        prop = agent.consider(r["v18_primary"], r["t"])
        if prop.accepted:
            agent.commit(prop, r["t"])
            results["baseline_ungated"]["actions"] += 1
            useful = r["v18_true"] < DecisionConfig().action_threshold_pu
            if scenario == "medium_fault" and useful:
                results["baseline_ungated"]["useful_actions"] += 1
            else:
                results["baseline_ungated"]["false_actions"] += 1

    for m in MODES:
        agent = DecisionAgent(DecisionConfig())
        st = {"actions": 0, "false_actions": 0, "useful_actions": 0,
              "blocked": 0, "blocked_useful": 0, "blocked_false": 0,
              "unscored_blocks": 0}
        for r in rows:
            prop = agent.consider(r["v18_primary"], r["t"])
            if not prop.accepted:
                continue
            v = r["fused"][m]
            if v.status == "ok":
                agent.commit(prop, r["t"])
                st["actions"] += 1
                useful = r["v18_true"] < \
                    DecisionConfig().action_threshold_pu
                if scenario == "medium_fault" and useful:
                    st["useful_actions"] += 1
                else:
                    st["false_actions"] += 1
            else:
                # same cooldown effect as a gate-rejected dispatch
                agent.note_rejected_dispatch(r["t"])
                st["blocked"] += 1
                if v.status == "unscored":
                    st["unscored_blocks"] += 1
                useful = r["v18_true"] < \
                    DecisionConfig().action_threshold_pu
                if scenario == "medium_fault" and useful:
                    st["blocked_useful"] += 1
                else:
                    st["blocked_false"] += 1
        results[f"fuse_{m}"] = st
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "fusion_experiment"))
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--gate-bin", default=str(
        ROOT / "grid_defender_core" / "target" / "debug"
        / "guarded_simulation"))
    args = ap.parse_args()

    t0 = time.time()
    scenarios = build_scenarios()
    gate_bin = Path(args.gate_bin)

    entries = []
    for scenario in SCENARIOS:
        trace = run_trace(scenario, scenarios, args.duration, gate_bin)
        rows = evaluate_channels(trace, scenarios[scenario], scenario)
        entry = {
            "scenario": scenario,
            "labels": scenario_labels(scenario, 999.0),
            "n_samples": len(rows),
            "detection": detection_metrics(rows),
            "gating": gate_metrics(rows, scenario),
        }
        entries.append(entry)
        d = entry["detection"]
        print(f"{scenario:24s} net@attack="
              f"{_fmt(d['network']['attack_window']['alert_rate'])} "
              f"phys@attack="
              f"{_fmt(d['physics']['attack_window']['alert_rate'])} "
              f"or@attack="
              f"{_fmt(d['fuse_or']['attack_window']['alert_rate'])} "
              f"gating or: "
              f"{entry['gating']['fuse_or']['actions']} act "
              f"(false {entry['gating']['fuse_or']['false_actions']}, "
              f"blocked_useful "
              f"{entry['gating']['fuse_or']['blocked_useful']}) "
              f"vs baseline "
              f"{entry['gating']['baseline_ungated']['actions']}")

    report = {
        "analysis": "cross-layer physics + network fusion (SIMULATED)",
        "simulation_only": True,
        "i001_resolution":
            "independent device-physics channel implemented and evaluated; "
            "agreement-only defeat (all_three_shared_bias) still applies to "
            "the NETWORK+agreement side, but the physics channel sees the "
            "shared bias through the device droop constraint",
        "channels": {
            "network": "FdiaDetector chi2 state-estimate + consistency "
                       "(real-data adapter: verdict_from_score for the "
                       "frozen CICIDS logistic)",
            "physics": "DevicePhysicsCheck: |Q - clip(3*(v_ref - "
                       "V_claimed))| > 0.02 MVAr, persistence 8 samples",
        },
        "modes": list(MODES),
        "battery": list(SCENARIOS),
        "parameters": {
            "duration_s": args.duration,
            "dt_s": 0.25,
            "bias_t0": BIAS_T0,
            "fault_t0": FAULT_T0,
            "physics_tol_mv_ar": 0.02,
            "physics_persistence_samples": 8,
            "chi2_sigma_pu": 0.002,
            "chi2_threshold": 25.0,
            "action_threshold_pu": 0.91,
            "decision_dwell_s": 2.0,
            "decision_cooldown_s": 2.0,
        },
        "expected_coverage": {
            "settled_values": "healthy V18 = 0.926895 pu (device at "
                              "v_ref=1.00 injecting q~0.219 MVAr; the "
                              "no-device power-flow value is 0.913096); "
                              "medium-fault V18 ~ 0.8935",
            "action_threshold_margin": "false action needs claimed V < "
                                       "0.91 => delta < -0.0169 pu",
            "physics_floor": "noiseless raw-alert floor |delta| >= "
                             "0.02/3 = 0.0067 pu; with sigma=0.001 noise "
                             "and 8-sample persistence the EFFECTIVE "
                             "reliable floor is ~0.010 (delta=-0.007 "
                             "arms only marginally, reported as measured)",
            "chi2_floor": "noiseless |delta| >= 5*0.002 = 0.010 pu "
                          "(chi2 > 25); with noise: ~0.5 rate at -0.010, "
                          "reliable from ~-0.012",
            "delta_0.005": "stealth: no false action (0.9219 > 0.91); "
                           "both channels blind (physics 0.015 < 0.02, "
                           "chi2 6.25 < 25) — documented residual evasion "
                           "for control-irrelevant bias",
            "delta_0.007": "no false action (0.9199 > 0.91); chi2 blind "
                           "(12.25 < 25); physics marginal (raw residual "
                           "0.0218 vs tol 0.02, noise-limited) — "
                           "measured arm rate reported",
            "delta_0.010": "no false action (0.9169 > 0.91); physics "
                           "reliable (0.909); chi2 borderline (exactly "
                           "25 at delta=-0.010, noise flap)",
            "delta_0.020": "false actions occur (0.9069 < 0.91); chi2 = "
                           "100 and physics both catch immediately; "
                           "or-mode blocks from the first proposal",
            "fault_liveness": "device-q-aware chi2 sees only noise during "
                              "the fault (no model-gap false alarms); "
                              "physics ramp transient (~1.5 s) is shorter "
                              "than persistence (2.0 s) -> does not arm",
        },
        "cases": entries,
        "caveats": [
            "SIMULATED only; labels come from the disturbance schedule.",
            "Device Q and v_ref are assumed authenticated device-side "
            "telemetry; an attacker who compromises device telemetry "
            "defeats the physics channel (out of scope, stated).",
            "The physics channel assumes the device droop model and "
            "parameters are known and trusted (fictional baseline "
            "parameters, see config/hypothetical_statcom.json).",
            "Network channel on grid_sim is the chi2 state-estimate "
            "detector; the CICIDS logistic is NOT fabricated onto grid "
            "sim flows — it plugs into the same fusion interface on real "
            "data (verdict_from_score).",
            "Gating is an offline replay of the real DecisionAgent "
            "against fused verdicts (no runner modification).",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Cross-layer Physics ⊕ Network Fusion — SIMULATED (#6)\n",
          "> Simulation only; labels from the disturbance schedule. "
          "Implements I-001's missing independent device-physics channel.\n",
          "- channels: chi2 state-estimate ⊕ droop-physics "
          "(tol 0.02 MVAr, persistence 8 samples = 2.0 s)",
          f"- modes: {', '.join(MODES)}; battery: "
          f"{', '.join(SCENARIOS)}\n",
          "## Detection rates (alert rate in labeled window)\n",
          "| scenario | window | network | physics | or | and | "
          "physics_veto |", "|---|---|---:|---:|---:|---:|---:|"]
    for e in entries:
        for w in ("attack_window", "fault_window", "clean_window"):
            cells = [e["detection"][k][w]["alert_rate"]
                     for k in ("network", "physics", "fuse_or", "fuse_and",
                               "fuse_physics_veto")]
            if all(c is None for c in cells):
                continue
            md.append(f"| {e['scenario']} | {w} | "
                      + " | ".join(_fmt(c) for c in cells) + " |")
    md.append("\n## Action gating (real DecisionAgent replay)\n")
    md.append("| scenario | mode | actions | false | useful | blocked | "
              "blocked_useful | blocked_false | unscored_blocks |")
    md.append("|---|---|---:|---:|---:|---:|---:|---:|---:|")
    for e in entries:
        for key in ("baseline_ungated", "fuse_or", "fuse_and",
                    "fuse_physics_veto"):
            g = e["gating"][key]
            if key == "baseline_ungated":
                md.append(f"| {e['scenario']} | {key} | {g['actions']} | "
                          f"{g['false_actions']} | "
                          f"{g['useful_actions']} | – | – | – | – |")
            else:
                mode = key.split("_", 1)[1]
                md.append(f"| {e['scenario']} | {mode} | {g['actions']} | "
                          f"{g['false_actions']} | {g['useful_actions']} | "
                          f"{g['blocked']} | {g['blocked_useful']} | "
                          f"{g['blocked_false']} | "
                          f"{g['unscored_blocks']} |")
    md.append("\n## Expected coverage (from first principles, checked "
              "against the tables above)\n")
    for k, v in report["expected_coverage"].items():
        md.append(f"- **{k}**: {v}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  wall={report['wall_time_s']}s")
    return 0


def _fmt(x) -> str:
    if x is None:
        return "–"
    return f"{x:.3f}"


if __name__ == "__main__":
    raise SystemExit(main())
