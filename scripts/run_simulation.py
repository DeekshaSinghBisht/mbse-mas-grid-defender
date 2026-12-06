#!/usr/bin/env python3
"""Run one simulation (variant x scenario) and print JSON to stdout.

SIMULATION ONLY. Example:

    python scripts/run_simulation.py --variant local --scenario medium_fault

Use --list to enumerate variants/scenarios. Results are simulation outputs,
not physical measurements.
"""

from __future__ import annotations

import argparse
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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--variant", choices=VARIANTS, default="local")
    ap.add_argument("--scenario", default="medium_fault")
    ap.add_argument("--duration", type=float, default=20.0)
    ap.add_argument("--gate-bin", default=str(
        ROOT / "grid_defender_core" / "target" / "debug" / "guarded_simulation"))
    ap.add_argument("--journal-path", default=None,
                    help="persist the action journal (default: temp file)")
    ap.add_argument("--gate-state-path", default=None,
                    help="persist the Rust gate sequence state (default: temp)")
    ap.add_argument("--keep-trace", action="store_true")
    ap.add_argument("--list", action="store_true", help="list variants and scenarios")
    args = ap.parse_args()

    scenarios = build_scenarios()
    if args.list:
        print(json.dumps({"variants": list(VARIANTS),
                          "scenarios": sorted(scenarios)}, indent=2))
        return 0
    if args.scenario not in scenarios:
        print(json.dumps({"error": f"unknown scenario {args.scenario!r}",
                          "available": sorted(scenarios)}), file=sys.stderr)
        return 2

    if args.journal_path or args.gate_state_path:
        result = run_simulation(RunConfig(
            variant=args.variant,
            scenario=args.scenario,
            schedule=scenarios[args.scenario],
            duration_s=args.duration,
            journal_path=Path(args.journal_path) if args.journal_path else None,
            gate_state_path=(Path(args.gate_state_path)
                             if args.gate_state_path else None),
            gate_bin=Path(args.gate_bin),
            keep_trace=args.keep_trace,
        ))
        print(json.dumps(result, indent=2, sort_keys=True, default=str))
        return 0

    with tempfile.TemporaryDirectory(prefix="grid-sim-") as td:
        cfg = RunConfig(
            variant=args.variant,
            scenario=args.scenario,
            schedule=scenarios[args.scenario],
            duration_s=args.duration,
            journal_path=Path(td) / "journal.db",
            gate_state_path=Path(td) / "gate-state.json",
            gate_bin=Path(args.gate_bin),
            keep_trace=args.keep_trace,
        )
        result = run_simulation(cfg)
    print(json.dumps(result, indent=2, sort_keys=True, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
