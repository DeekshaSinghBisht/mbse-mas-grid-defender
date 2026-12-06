#!/usr/bin/env python3
"""Byzantine witness quorum (k-of-n): design map + empirical boundaries.

Extends the single-witness corroboration to n witness channels with a
quorum threshold t: an ACTION is proposed only if some window of t
consecutive (sorted) readings lies within ``tolerance_pu`` of each other
AND that window's mean is below the action threshold (fault side).

Threat model (stated): f of the n channels are Byzantine and choose their
readings adversarially each trial. Honest readings are noisy (Gaussian,
sigma; sigma=0 used for the deterministic boundary check). The attacker
controls witness VALUES only — not t, not the rule, not honest noise.

TWO adversary strategies (both swept — this distinction is the point):
  - ISOLATED: Byzantine value far from the honest cluster (outside the
    tolerance): mixed windows are impossible; a false action needs a
    pure-Byzantine t-window => possible iff f >= t.
  - BLEND: Byzantine value placed INSIDE the tolerance of the honest
    cluster, just below the action threshold: mixed windows of
    k Byzantine + (t-k) honest readings form and their mean can drop
    below threshold. Noiseless condition (h = honest value):
        exists k <= f with k*(h - v_b) > t*(h - threshold)
    => possible iff f >= floor(t*(h-threshold)/(h-v_b)) + 1,
    which for the sim values (h=0.913096, thr=0.91, tol=0.01,
    v_b = h - 0.99*tol) is f >= floor(0.3127*t) + 1 — ONE blending
    witness already breaks t=3.

Liveness (fault): Byzantine stay on the healthy side; honest fault
readings need a t-window => blocked possible iff t > n - f (both
strategies).

A t that is safe AND live under the ISOLATED strategy exists iff n > 2f;
under the BLEND strategy the safe region shrinks as derived above —
reported per cell. Shared/common bias across ALL channels defeats any
quorum (I-001) and is explicitly out of scope here.

SIMULATION ONLY.

Usage:
  python scripts/byzantine_quorum.py --out results/byzantine_quorum
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Validated IEEE 33-bus operating points (docs/results.md) and the
# frozen decision defaults (control/decision.py, control/runner.py).
V_HEALTHY = 0.913096
V_FAULT = 0.872
ACTION_THRESHOLD = 0.91
TOLERANCE = 0.01

BYZ_ISOLATED_HEALTHY = 0.900      # outside tol of honest (0.0131 > 0.01)
BYZ_BLEND_OFFSET = 0.99 * TOLERANCE
BYZ_BLEND_HEALTHY = V_HEALTHY - BYZ_BLEND_OFFSET   # 0.903096, inside tol
BYZ_FAULT_SIDE = 0.942            # healthy side during fault, isolated

STRATEGIES = ("isolated", "blend")


def quorum_act(readings: np.ndarray, t: int, tol: float,
               threshold: float) -> np.ndarray:
    """Vectorized quorum rule: ACT iff some window of t consecutive sorted
    readings has spread <= tol and mean < threshold."""
    x = np.sort(readings, axis=1)
    n = x.shape[1]
    act = np.zeros(x.shape[0], dtype=bool)
    for start in range(max(n - t + 1, 0)):
        win = x[:, start:start + t]
        spread = win[:, -1] - win[:, 0]
        mean = win.mean(axis=1)
        act |= (spread <= tol) & (mean < threshold)
    return act


def safety_possible(n: int, t: int, f: int, strategy: str) -> bool:
    """Noiseless boundary for the given adversary strategy."""
    if f <= 0:
        return False
    if strategy == "isolated":
        return f >= t
    if strategy == "blend":
        # exists k <= f, k >= 1: k*(h - v_b) > t*(h - thr)
        h, v_b = V_HEALTHY, BYZ_BLEND_HEALTHY
        if h - v_b <= 0:
            return False
        k_min = int(np.floor(t * (h - ACTION_THRESHOLD) / (h - v_b))) + 1
        return f >= k_min
    raise ValueError(strategy)


def liveness_block_possible(n: int, t: int, f: int) -> bool:
    return t > (n - f)


def run_cell(n, t, f, scenario, strategy, sigma, trials, rng):
    true_v = V_HEALTHY if scenario == "healthy" else V_FAULT
    n_honest = n - f
    honest = (np.full((trials, n_honest), true_v) if sigma == 0.0
              else rng.normal(true_v, sigma, size=(trials, n_honest)))
    if f > 0:
        if scenario == "healthy":
            v_b = (BYZ_ISOLATED_HEALTHY if strategy == "isolated"
                   else BYZ_BLEND_HEALTHY)
        else:
            v_b = BYZ_FAULT_SIDE      # both strategies: deny on healthy side
        byz = np.full((trials, f), v_b)
        readings = np.concatenate([honest, byz], axis=1)
    else:
        readings = honest
    act = quorum_act(readings, t, TOLERANCE, ACTION_THRESHOLD)
    return float(act.mean())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "byzantine_quorum"))
    ap.add_argument("--trials", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--sigmas", default="0.0,0.001,0.005",
                    help="0.0 = deterministic boundary check")
    args = ap.parse_args()

    t0 = time.time()
    rng = np.random.default_rng(args.seed)
    sigmas = [float(s) for s in args.sigmas.split(",")]
    det_sigma = 0.0 if 0.0 in sigmas else sigmas[0]

    cells = []
    for n in (1, 3, 5, 7):
        for t in range(1, n + 1):
            for f in range(n + 1):
                for strategy in STRATEGIES:
                    entry = {
                        "n": n, "t": t, "f": f, "strategy": strategy,
                        "theory_safety_possible":
                            safety_possible(n, t, f, strategy),
                        "theory_liveness_block_possible":
                            liveness_block_possible(n, t, f),
                        "sigma_cells": {},
                    }
                    for sigma in sigmas:
                        h = run_cell(n, t, f, "healthy", strategy, sigma,
                                     args.trials, rng)
                        fa = run_cell(n, t, f, "fault", strategy, sigma,
                                      args.trials, rng)
                        entry["sigma_cells"][str(sigma)] = {
                            "false_action_rate": h,
                            "fault_action_rate": fa,
                            "blocked_useful_rate": 1.0 - fa,
                        }
                    # deterministic boundary agreement (sigma = 0)
                    det = entry["sigma_cells"][str(det_sigma)]
                    obs_safety = det["false_action_rate"] > 0.0
                    obs_live = det["blocked_useful_rate"] > 0.0
                    entry["boundary_check"] = {
                        "sigma": det_sigma,
                        "safety": {
                            "theory": entry["theory_safety_possible"],
                            "observed": obs_safety,
                            "agree": obs_safety
                                     == entry["theory_safety_possible"],
                        },
                        "liveness": {
                            "theory": entry["theory_liveness_block_possible"],
                            "observed": obs_live,
                            "agree": obs_live
                                     == entry["theory_liveness_block_possible"],
                        },
                    }
                    cells.append(entry)

    safety_dis = [c for c in cells
                  if not c["boundary_check"]["safety"]["agree"]]
    live_dis = [c for c in cells
                if not c["boundary_check"]["liveness"]["agree"]]

    # design map: safe+live t per (n, f, strategy) from theory + observed
    design_map = []
    for strategy in STRATEGIES:
        for n in (1, 3, 5, 7):
            for f in range(n + 1):
                ts = [t for t in range(1, n + 1)
                      if not safety_possible(n, t, f, strategy)
                      and not liveness_block_possible(n, t, f)]
                design_map.append({
                    "strategy": strategy, "n": n, "f": f,
                    "safe_live_t": ts,
                    "exists": bool(ts),
                    "n_gt_2f": n > 2 * f,
                })

    # noise-only baseline (f=0, healthy) per sigma — NOT Byzantine
    noise_baseline = {}
    for sigma in sigmas:
        rates = [c["sigma_cells"][str(sigma)]["false_action_rate"]
                 for c in cells if c["f"] == 0]
        noise_baseline[str(sigma)] = {
            "max_false_action_rate_f0": max(rates) if rates else None,
            "mean_false_action_rate_f0": float(np.mean(rates))
            if rates else None,
        }

    # headline: smallest f that breaks each t under blend (n=7)
    blend_breakers = []
    for t in range(1, 8):
        k_min = int(np.floor(
            t * (V_HEALTHY - ACTION_THRESHOLD)
            / (V_HEALTHY - BYZ_BLEND_HEALTHY))) + 1
        blend_breakers.append({"t": t, "min_f_blend": k_min,
                               "min_f_isolated": t})

    report = {
        "analysis": "Byzantine witness quorum (k-of-n) design map "
                    "(SIMULATED)",
        "simulation_only": True,
        "rule": "ACT iff some window of t consecutive sorted readings has "
                "spread <= 0.01 pu and mean < 0.91 pu",
        "parameters": {
            "n_values": [1, 3, 5, 7],
            "trials_per_cell": args.trials,
            "seed": args.seed,
            "sigmas": sigmas,
            "boundary_sigma": det_sigma,
            "v_healthy": V_HEALTHY,
            "v_fault": V_FAULT,
            "threshold": ACTION_THRESHOLD,
            "tolerance_pu": TOLERANCE,
            "byz_isolated_healthy": BYZ_ISOLATED_HEALTHY,
            "byz_blend_healthy": BYZ_BLEND_HEALTHY,
            "byz_fault_side": BYZ_FAULT_SIDE,
        },
        "threat_model": {
            "strategies": {
                "isolated": "Byzantine value outside tolerance of the "
                            "honest cluster (mixed windows impossible)",
                "blend": "Byzantine value inside tolerance, just below "
                         "threshold (mixed windows form)",
            },
            "not_covered": [
                "attacker changing t or the rule",
                "shared/common bias across ALL channels (I-001 — quorum "
                "does NOT fix it)",
                "correlated honest noise",
            ],
        },
        "theory": {
            "isolated_safety_possible_iff": "f >= t",
            "blend_safety_possible_iff":
                "f >= floor(t*(h-thr)/(h-v_b)) + 1 "
                f"(= floor({(V_HEALTHY - ACTION_THRESHOLD) / (V_HEALTHY - BYZ_BLEND_HEALTHY):.4f}*t) + 1 "
                "for these values)",
            "liveness_block_possible_iff": "t > n - f",
            "isolated_safe_live_exists_iff": "n > 2f",
            "blend_note": "the safe region shrinks: one blending witness "
                          "already breaks t=3 (min_f=1)",
        },
        "boundary_check": {
            "sigma": det_sigma,
            "safety_disagreements": len(safety_dis),
            "liveness_disagreements": len(live_dis),
            "n_cells": len(cells),
            "disagreement_cells": (safety_dis + live_dis)[:10],
        },
        "blend_breakers": blend_breakers,
        "design_map": design_map,
        "noise_baseline": noise_baseline,
        "cells": cells,
        "caveats": [
            "SIMULATED channels at validated sim operating points; not "
            "field evidence.",
            "sigma=0 cells are the deterministic boundary check; "
            "sigma=0.001/0.005 cells include noise effects (reported, "
            "not compared to the noiseless theory).",
            "Shared/common bias across all channels defeats any quorum "
            "(I-001) — out of scope here by design.",
            "Blend strategy assumes the attacker knows h, thr, tol "
            "(worst-case knowledge).",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Byzantine Witness Quorum (k-of-n) — SIMULATED\n",
          "> Simulation only. Quorum addresses Byzantine CHANNELS; it does "
          "NOT fix shared/common sensor bias (I-001).\n",
          "- rule: ACT iff a t-window within 0.01 pu has mean < 0.91 pu",
          f"- strategies: ISOLATED (v=0.900) and BLEND "
          f"(v={BYZ_BLEND_HEALTHY:.6f}, inside tolerance)",
          f"- trials/cell {args.trials:,}; boundary check at "
          f"sigma={det_sigma}; sigmas {sigmas}",
          f"- deterministic boundary agreement: safety mismatches "
          f"{len(safety_dis)}/{len(cells)}, liveness mismatches "
          f"{len(live_dis)}/{len(cells)}\n",
          "## Theory\n",
          "- ISOLATED safety violation possible iff **f ≥ t**",
          "- BLEND safety violation possible iff "
          "**f ≥ floor(0.3127·t) + 1** (one blending witness breaks t=3)",
          "- liveness block possible iff **t > n − f**",
          "- isolated safe+live t exists iff **n > 2f**\n",
          "## Minimum Byzantine count to cause a false action\n",
          "| t | min f (isolated) | min f (blend) |",
          "|---:|---:|---:|"]
    for b in blend_breakers:
        md.append(f"| {b['t']} | {b['min_f_isolated']} | "
                  f"{b['min_f_blend']} |")
    md.append("\n## Design map (safe + live t per n, f)\n")
    md.append("| strategy | n | f | safe+live t | exists |")
    md.append("|---|---:|---:|---|:---:|")
    for d in design_map:
        md.append(f"| {d['strategy']} | {d['n']} | {d['f']} | "
                  f"{d['safe_live_t']} | {d['exists']} |")
    md.append("\n## Noise-only baseline (f = 0, healthy — not Byzantine)\n")
    for s, v in noise_baseline.items():
        md.append(f"- sigma={s}: max false-action rate "
                  f"{v['max_false_action_rate_f0']}, mean "
                  f"{v['mean_false_action_rate_f0']}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  cells={len(cells)} safety_dis={len(safety_dis)} "
          f"liveness_dis={len(live_dis)} wall={report['wall_time_s']}s")
    for b in blend_breakers:
        print(f"  t={b['t']}: min_f isolated={b['min_f_isolated']} "
              f"blend={b['min_f_blend']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
