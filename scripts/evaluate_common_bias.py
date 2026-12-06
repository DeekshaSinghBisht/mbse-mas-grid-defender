#!/usr/bin/env python3
"""Common-bias experiment: does agreement checking survive shared sensor bias?

SIMULATION ONLY. Focused experiment answering:

1. Two readings share a bias, witness honest -> witness controller blocks the
   false action(s) that the two-reading controller would take.
2. All three readings share a bias -> agreement checks pass -> false action(s)
   occur (documented limitation).
3. Missing witness during a fault -> three-reading controller blocks
   (denial of a useful action is counted).
4. Stale witness during a fault -> blocks.
5. Bad (disagreeing) witness during a fault -> blocks (useful action denied).
6. A plain local controller is unaffected by witness problems (it does not
   consult them) - shown for contrast.

Writes results/common_bias_experiment.{json,md}.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.runner import RunConfig, build_scenarios, run_simulation

CASES = [
    # (label, scenario, variants compared, expectation text)
    ("two_biased_readings_honest_witness", "two_readings_shared_bias",
     ["corroborated", "witness", "local"],
     "corroborated takes false actions; witness (honest) blocks them; "
     "local takes false actions."),
    ("all_three_readings_biased", "all_three_shared_bias",
     ["witness", "corroborated", "local"],
     "agreement checks pass under common bias: false actions still occur "
     "(documented limitation of agreement-based defense)."),
    ("missing_witness_during_fault", "missing_witness",
     ["witness", "rust_gated_witness", "local"],
     "three-reading controllers block while the witness channel is missing; "
     "local is unaffected."),
    ("stale_witness_during_fault", "stale_witness",
     ["witness", "rust_gated_witness", "local"],
     "three-reading controllers block on a stale (frozen) witness channel."),
    ("bad_witness_during_fault", "bad_witness",
     ["witness", "rust_gated_witness", "local"],
     "a disagreeing witness blocks the fault response (bad witness can deny "
     "a useful action); local is unaffected."),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gate-bin", default=str(
        ROOT / "grid_defender_core" / "target" / "debug" / "guarded_simulation"))
    ap.add_argument("--out-dir", default=str(ROOT / "results" / "repro"))
    ap.add_argument("--duration", type=float, default=20.0)
    args = ap.parse_args()

    scenarios = build_scenarios()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    gate_bin = Path(args.gate_bin)

    results = []
    for label, scen, variants, expectation in CASES:
        entry = {"case": label, "scenario": scen, "expectation": expectation,
                 "runs": {}}
        for variant in variants:
            with tempfile.TemporaryDirectory(prefix="bias-") as td:
                cfg = RunConfig(
                    variant=variant, scenario=scen, schedule=scenarios[scen],
                    duration_s=args.duration,
                    journal_path=Path(td) / "journal.db",
                    gate_state_path=Path(td) / "gate.json",
                    gate_bin=gate_bin, keep_trace=False,
                )
                r = run_simulation(cfg)
            entry["runs"][variant] = r["metrics"]
            m = r["metrics"]
            print(f"{label:36s} {variant:18s} act={m['actions']} "
                  f"false={m['false_actions']} "
                  f"blocks(corr={m['corroboration_blocks']},"
                  f"cyber={m['cyber_blocks']}) "
                  f"blocked_useful={m['blocked_useful_actions']} "
                  f"unscored={m['unscored']}")
        results.append(entry)

    payload = {
        "title": "Common-bias / witness experiment (SIMULATED)",
        "simulation_only": True,
        "caveats": [
            "Witness and reference channels are simulated and caller-supplied; "
            "they are not authenticated or guaranteed independent.",
            "A common bias affecting all channels defeats agreement checks.",
            "A bad witness can block a useful action.",
            "These are selected illustrative scenarios, not population evidence.",
        ],
        "cases": results,
    }
    out_json = out_dir / "common_bias_experiment.json"
    out_json.write_text(json.dumps(payload, indent=2, sort_keys=True, default=str),
                        encoding="utf-8")

    md = ["# Common-bias / witness experiment (SIMULATED)\n",
          "> Simulation only; selected illustrative scenarios; not population "
          "evidence. The witness is simulated, caller-supplied, not "
          "authenticated, and not guaranteed independent.\n"]
    for entry in results:
        md.append(f"\n## {entry['case']}\n")
        md.append(f"Scenario: `{entry['scenario']}`\n")
        md.append(f"Expectation: {entry['expectation']}\n")
        md.append("| variant | actions | false_actions | corroboration_blocks | "
                  "cyber_blocks | blocked_useful | unscored |")
        md.append("|---|---|---|---|---|---|---|")
        for variant, m in entry["runs"].items():
            md.append(f"| {variant} | {m['actions']} | {m['false_actions']} | "
                      f"{m['corroboration_blocks']} | {m['cyber_blocks']} | "
                      f"{m['blocked_useful_actions']} | {m['unscored']} |")
    md.append("")
    (out_dir / "common_bias_experiment.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nwrote {out_json}\nwrote {out_dir / 'common_bias_experiment.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
