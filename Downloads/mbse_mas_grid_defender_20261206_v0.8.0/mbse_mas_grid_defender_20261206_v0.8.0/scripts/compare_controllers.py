#!/usr/bin/env python3
"""Matched controller comparison: 6 variants x the fixed scenario battery.

Runs every (variant, scenario) pair with matched sampling, dwell, increment,
actuator limits, plant, protection, duration and disturbance schedule, then
writes:

    results/controller_comparison.json   (full records)
    results/controller_comparison.csv    (flat metrics)
    results/controller_comparison.md     (tables + caveats)

SIMULATION ONLY - these are simulated outcomes, not field measurements.
Selected hand-built scenarios are illustrative cases, NOT population-level
evidence. Historical numbers from a prior project are NOT copied here; this
script reports only what this run produced.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.runner import (
    VARIANTS,
    RunConfig,
    build_scenarios,
    run_simulation,
)

METRIC_KEYS = [
    "voltage_nadir_pu",
    "integrated_voltage_deficit_pu_s",
    "actions",
    "dispatch_attempts",
    "false_actions",
    "trips",
    "trip_time_s",
    "disconnected_energy_kwh",
    "blocked_useful_actions",
    "gate_rejections",
    "corroboration_blocks",
    "cyber_blocks",
    "perception_blocks",
    "journal_failures",
    "acks_verified",
    "fdia_alerts",
    "unscored",
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gate-bin", default=str(
        ROOT / "grid_defender_core" / "target" / "debug" / "guarded_simulation"))
    ap.add_argument("--out-dir", default=str(ROOT / "results" / "repro"))
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--variants", nargs="*", default=list(VARIANTS))
    ap.add_argument("--scenarios", nargs="*", default=None)
    args = ap.parse_args()

    scenarios = build_scenarios()
    scenario_names = args.scenarios or sorted(scenarios)
    gate_bin = Path(args.gate_bin)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    records = []
    for scen in scenario_names:
        if scen not in scenarios:
            print(f"unknown scenario: {scen}", file=sys.stderr)
            return 2
        for variant in args.variants:
            with tempfile.TemporaryDirectory(prefix="cmp-") as td:
                cfg = RunConfig(
                    variant=variant,
                    scenario=scen,
                    schedule=scenarios[scen],
                    duration_s=args.duration,
                    journal_path=Path(td) / "journal.db",
                    gate_state_path=Path(td) / "gate-state.json",
                    gate_bin=gate_bin,
                    keep_trace=False,
                )
                result = run_simulation(cfg)
            records.append(result)
            m = result["metrics"]
            flag = " UNSCORED" if m["unscored"] else ""
            print(f"{scen:26s} {variant:18s} nadir={m['voltage_nadir_pu']:.5f} "
                  f"deficit={m['integrated_voltage_deficit_pu_s']:.6f} "
                  f"act={m['actions']} false={m['false_actions']} "
                  f"trips={m['trips']} blocked={m['blocked_useful_actions']}{flag}")

    try:
        gate_bin_rel = str(gate_bin.relative_to(ROOT))
    except ValueError:
        gate_bin_rel = gate_bin.name
    payload = {
        "title": "MBSE MAS Grid Defender - matched controller comparison",
        "simulation_only": True,
        "duration_s": args.duration,
        "gate_binary": gate_bin_rel,
        "gate_binary_present": gate_bin.exists(),
        "notes": [
            "All values are SIMULATED outcomes of a research prototype.",
            "Scenarios are selected illustrative cases, not a population sample.",
            "Do not compare these numbers with any prior project's results.",
        ],
        "records": records,
    }
    json_path = out_dir / "controller_comparison.json"
    json_path.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str),
                         encoding="utf-8")

    csv_path = out_dir / "controller_comparison.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["scenario", "variant"] + METRIC_KEYS +
                   ["journal_state", "can_authorize_action"])
        for r in records:
            m = r["metrics"]
            js = r.get("journal_status") or {}
            w.writerow(
                [r["scenario"], r["variant"]]
                + [m.get(k) for k in METRIC_KEYS]
                + [js.get("journal_state"), js.get("can_authorize_action")]
            )

    # Markdown report
    md = []
    md.append("# Matched controller comparison (SIMULATED)\n")
    md.append("> **Simulation only.** All numbers below were produced by this "
              "run of the research prototype on the IEEE 33-bus case. They are "
              "not physical measurements, not independently validated, and must "
              "not be compared against historical numbers from any other "
              "project. Scenarios are selected illustrative cases.\n")
    md.append(f"- Simulation duration per run: {args.duration} s")
    md.append(f"- Rust gate binary present: {payload['gate_binary_present']}")
    md.append("- Timestamps/wall-times intentionally omitted so reruns are "
              "byte-for-byte reproducible\n")

    # Pivot: scenario rows, variant columns per metric
    for metric, fmt in (
        ("voltage_nadir_pu", "{:.5f}"),
        ("integrated_voltage_deficit_pu_s", "{:.6f}"),
        ("actions", "{}"),
        ("false_actions", "{}"),
        ("trips", "{}"),
        ("disconnected_energy_kwh", "{:.4f}"),
        ("blocked_useful_actions", "{}"),
    ):
        md.append(f"\n## {metric}\n")
        md.append("| scenario | " + " | ".join(args.variants) + " |")
        md.append("|---" * (len(args.variants) + 1) + "|")
        for scen in scenario_names:
            row = [scen]
            for variant in args.variants:
                rec = next((r for r in records
                            if r["scenario"] == scen and r["variant"] == variant),
                           None)
                if rec is None:
                    row.append("n/a")
                    continue
                m = rec["metrics"]
                if m["unscored"]:
                    row.append("UNSCORED")
                else:
                    v = m[metric]
                    row.append(fmt.format(v) if isinstance(v, float) else str(v))
            md.append("| " + " | ".join(row) + " |")

    md.append("\n## Fairness statement\n")
    md.append("All variants share: sampling schedule, dwell/cooldown, action "
              "increment, actuator envelope, plant model, device delay/lag/ramp, "
              "protection model, simulation duration, disturbance schedule and "
              "per-scenario sensor noise seeds. Intentional differences: the "
              "Rust-gated variants add authentication/replay/session checks and "
              "withhold authorization during a cyber alert; corroboration "
              "variants differ in the number of readings required (that is the "
              "treatment under study).\n")
    md.append("## Metrics definitions\n")
    md.append("- `voltage_nadir_pu`: minimum true V18 during the scored window.")
    md.append("- `integrated_voltage_deficit_pu_s`: "
              "sum max(0, v_pre - V18_true) * dt over the scored window, "
              "v_pre = settled pre-fault V18.")
    md.append("- `actions`: gate-accepted dispatches applied to the simulated device.")
    md.append("- `false_actions`: applied actions in no-fault scenarios "
              "(healthy / bias-only).")
    md.append("- `blocked_useful_actions`: proposals rejected by "
              "corroboration/cyber policy while true V18 was below the action "
              "threshold in a fault scenario.")
    md.append("- `trips` / `disconnected_energy_kwh`: idealized relay operation "
              "on the modeled bus-18 load.")
    md.append("")
    (out_dir / "controller_comparison.md").write_text("\n".join(md), encoding="utf-8")

    print(f"\nwrote {json_path}\nwrote {csv_path}\n"
          f"wrote {out_dir / 'controller_comparison.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
