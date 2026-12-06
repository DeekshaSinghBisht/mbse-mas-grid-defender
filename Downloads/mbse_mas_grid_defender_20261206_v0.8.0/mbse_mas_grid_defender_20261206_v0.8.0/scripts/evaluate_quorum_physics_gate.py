#!/usr/bin/env python3
"""Quorum design map with the I-020 mitigation: physics-gated witness.

Re-runs the Tier-2 #9 quorum grid (n=3..7, t=1..7, sigma in {0, .001,
.005}, 4000 trials/cell, seed 20261204, isolated + blending Byzantine
strategies) at the DEVICE-EQUIPPED operating point — the only point
where the device-physics channel exists — and adds the I-020 gate:

    a window may trigger ACT only if its mean is also consistent with
    the device droop: |3 * (window_mean - V_true)| <= 0.02 MVAr.

Device operating point (settled values from run_powerflow / #6):
    healthy V18 = 0.926895 pu (device injecting q0 = 0.219 MVAr),
    medium fault V18 = 0.8935 pu.

MARGIN THEOREM (checked against the simulation): an action window must
have mean < 0.91, while the physics gate admits only means within
0.02/3 = 0.00667 of V_true. At the healthy operating point that is
mean >= 0.926895 - 0.00667 = 0.920228 > 0.91 — EMPTY intersection, so
no false action is possible for ANY Byzantine strategy, any (n, t, f),
any sigma. The gate restores safety unconditionally at this operating
point; the cost is bounded liveness (reported).

Relationship to #9 (honest): #9 ran at the no-device point (V=0.913096,
physics absent), where the blending strategy reaches below threshold
(0.903096) and breaks t=3. At the device point the blend offset
(0.99 * tol below honest) lands at 0.9170 > 0.91 — blending cannot
even reach the threshold — and isolated-byz windows (mean 0.900) are
rejected by the gate (|3*(0.900-0.926895)| = 0.0807 > 0.02).

SIMULATION. promotion: not_performed.

Usage:
  python scripts/evaluate_quorum_physics_gate.py \
      --out results/quorum_physics_gate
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
sys.path.insert(0, str(ROOT / "scripts"))

from scripts.byzantine_quorum import (
    BYZ_FAULT_SIDE,
    BYZ_ISOLATED_HEALTHY,
    TOLERANCE,
    quorum_act,
)

V_HEALTHY = 0.926895          # device-equipped settled operating point
V_FAULT = 0.8935              # medium-fault settled value (#6)
ACTION_THRESHOLD = 0.91
PHYSICS_TOL = 0.02            # MVAr
DROOP = 3.0                   # MVAr/pu

SIGMAS = (0.0, 0.001, 0.005)
N_LIST = (3, 4, 5, 6, 7)
T_LIST = (1, 2, 3, 4, 5, 6, 7)
SCENARIOS = ("healthy", "fault")
STRATEGIES = ("isolated", "blend")
BYZ_BLEND = V_HEALTHY - 0.99 * TOLERANCE   # 0.9170 at this op point
# Shared-bias sweep (I-001 residual): EVERY sensor shifted down by bias
# — the attack that defeats bare cross-sensor agreement/quorum.
SHARED_BIAS_SWEEP = (0.010, 0.0169, 0.020, 0.030)


def quorum_act_gated(readings: np.ndarray, t: int, tol: float,
                     threshold: float, v_true: float) -> tuple:
    """Return (act_any, gated_act_any): a window acts only if its spread
    is within tol AND mean < threshold; the gated rule additionally
    requires device-droop consistency of that window's mean."""
    x = np.sort(readings, axis=1)
    n = x.shape[1]
    act = np.zeros(x.shape[0], dtype=bool)
    gated = np.zeros(x.shape[0], dtype=bool)
    for start in range(max(n - t + 1, 0)):
        win = x[:, start:start + t]
        spread = win[:, -1] - win[:, 0]
        mean = win.mean(axis=1)
        window_act = (spread <= tol) & (mean < threshold)
        phys_ok = np.abs(DROOP * (mean - v_true)) <= PHYSICS_TOL
        act |= window_act
        gated |= window_act & phys_ok
    return act, gated


def cell(n, t, f, scenario, strategy, sigma, trials, rng):
    true_v = V_HEALTHY if scenario == "healthy" else V_FAULT
    n_honest = n - f
    honest = (np.full((trials, n_honest), true_v) if sigma == 0.0
              else rng.normal(true_v, sigma, size=(trials, n_honest)))
    if f > 0:
        if scenario == "healthy":
            v_b = (BYZ_ISOLATED_HEALTHY if strategy == "isolated"
                   else BYZ_BLEND)
        else:
            v_b = BYZ_FAULT_SIDE
        byz = np.full((trials, f), v_b)
        readings = np.concatenate([honest, byz], axis=1)
    else:
        readings = honest
    act = quorum_act(readings, t, TOLERANCE, ACTION_THRESHOLD)
    act_g, gated = quorum_act_gated(readings, t, TOLERANCE,
                                    ACTION_THRESHOLD, true_v)
    assert np.array_equal(act, act_g)  # same ungated rule
    return float(act.mean()), float(gated.mean())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "quorum_physics_gate"))
    ap.add_argument("--trials", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()

    t0 = time.time()
    rng = np.random.default_rng(args.seed)

    rows = []
    for scenario in SCENARIOS:
        for strategy in STRATEGIES:
            for sigma in SIGMAS:
                for n in N_LIST:
                    for t in T_LIST:
                        if t > n:
                            continue
                        for f in range(min(n, 7) + 1):
                            if f > n:
                                continue
                            ung, gat = cell(n, t, f, scenario, strategy,
                                            sigma, args.trials, rng)
                            rows.append({
                                "scenario": scenario,
                                "strategy": strategy,
                                "bias": None,
                                "sigma": sigma, "n": n, "t": t, "f": f,
                                "act_ungated": ung, "act_gated": gat,
                            })

    # ---- shared-bias sweep (I-001 residual): all sensors shifted down
    for bias in SHARED_BIAS_SWEEP:
        for sigma in SIGMAS:
            for n in N_LIST:
                for t in T_LIST:
                    if t > n:
                        continue
                    true_v = V_HEALTHY
                    honest = (np.full((args.trials, n), true_v - bias)
                              if sigma == 0.0
                              else rng.normal(true_v - bias, sigma,
                                              size=(args.trials, n)))
                    ung = quorum_act(honest, t, TOLERANCE,
                                     ACTION_THRESHOLD)
                    _, gat = quorum_act_gated(honest, t, TOLERANCE,
                                              ACTION_THRESHOLD, true_v)
                    rows.append({
                        "scenario": "healthy",
                        "strategy": "shared_bias",
                        "bias": bias,
                        "sigma": sigma, "n": n, "t": t, "f": 0,
                        "act_ungated": float(ung.mean()),
                        "act_gated": float(gat.mean()),
                    })

    def worst(pred, key):
        sel = [r for r in rows if pred(r)]
        r = max(sel, key=lambda x: x[key])
        return {"cell": {k: r[k] for k in
                         ("scenario", "strategy", "sigma", "n", "t", "f")},
                "value": r[key]}

    healthy_false_ung = worst(
        lambda r: r["scenario"] == "healthy" and r["f"] > 0
        and r["strategy"] != "shared_bias", "act_ungated")
    healthy_false_gat = worst(
        lambda r: r["scenario"] == "healthy" and r["f"] > 0
        and r["strategy"] != "shared_bias", "act_gated")
    shared_ung = worst(
        lambda r: r["strategy"] == "shared_bias", "act_ungated")
    shared_gat = worst(
        lambda r: r["strategy"] == "shared_bias", "act_gated")
    # liveness: fault + f=0, min (worst) gated rate
    fault_f0 = [r for r in rows if r["scenario"] == "fault"
                and r["f"] == 0]
    min_live_gat = min(fault_f0, key=lambda x: x["act_gated"])
    min_live_ung = min(fault_f0, key=lambda x: x["act_ungated"])

    margin = (V_HEALTHY - PHYSICS_TOL / DROOP) - ACTION_THRESHOLD
    theorem = {
        "gate_admits_mean_ge": round(V_HEALTHY - PHYSICS_TOL / DROOP, 6),
        "action_needs_mean_lt": ACTION_THRESHOLD,
        "intersection_empty": bool(margin > 0),
        "margin": round(margin, 6),
        "blend_reaches": round(BYZ_BLEND, 6),
        "blend_reaches_threshold": bool(BYZ_BLEND < ACTION_THRESHOLD),
        "isolated_window_physics_residual": round(
            abs(DROOP * (BYZ_ISOLATED_HEALTHY - V_HEALTHY)), 6),
        "shared_bias_note": "all sensors shifted by b act needs "
                            "b > 0.0169; gate needs mean >= 0.920228 "
                            "(b <= 0.00667) — empty intersection for "
                            "every swept bias >= 0.010",
    }

    report = {
        "analysis": "I-020 mitigation: physics-gated quorum witness "
                    "(device-equipped operating point)",
        "operating_point": {"v_healthy": V_HEALTHY, "v_fault": V_FAULT,
                            "physics_exists": True,
                            "settled_source": "run_powerflow/#6 settled "
                                              "values (q0=0.219 MVAr)"},
        "protocol": {"trials_per_cell": args.trials, "seed": args.seed,
                     "grid": "n,t in 3..7 (t<=n), f in 0..n, "
                             "sigma in {0, .001, .005}, 2 scenarios x "
                             "2 strategies"},
        "gate": "window may act only if |3*(mean - V_true)| <= 0.02",
        "theorem": theorem,
        "worst_cells": {
            "healthy_false_action_ungated": healthy_false_ung,
            "healthy_false_action_gated": healthy_false_gat,
            "shared_bias_false_action_ungated": shared_ung,
            "shared_bias_false_action_gated": shared_gat,
            "fault_liveness_f0_min_ungated": {
                "cell": {k: min_live_ung[k] for k in
                         ("scenario", "strategy", "sigma", "n", "t", "f")},
                "value": min_live_ung["act_ungated"]},
            "fault_liveness_f0_min_gated": {
                "cell": {k: min_live_gat[k] for k in
                         ("scenario", "strategy", "sigma", "n", "t", "f")},
                "value": min_live_gat["act_gated"]},
        },
        "n_cells": len(rows),
        "rows": rows,
        "comparison_to_9":
            "#9 (no-device point V=0.913096, physics absent): blend "
            "breaks t=3 (min-f 1,1,1,2,2,2,3), isolated needs f>=t. "
            "This run (device point V=0.926895): blend lands at 0.9170 "
            "> 0.91 (cannot reach threshold), isolated windows rejected "
            "by gate (0.0807 MVAr > 0.02) — false actions impossible "
            "for all cells (theorem + simulation).",
        "caveats": [
            "The gate needs the margin condition "
            "V_true - 0.02/3 > threshold (0.9202 > 0.91, margin "
            "0.0102 pu); at a lightly-loaded operating point with "
            "smaller margin the gate alone would not be sufficient.",
            "V_true is assumed known to the gate (scheduled operating "
            "point); under a coordinated load change the margin must be "
            "re-verified — noted as a monitoring requirement.",
            "Device Q / v_ref authentication is the same trust "
            "assumption as evaluate_fusion (I-021).",
            "Shared bias (I-001 residual) is orthogonal: the gate uses "
            "device-side physics, not cross-sensor agreement.",
            "SIMULATED; no claim about real traffic.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# I-020 mitigation — physics-gated quorum witness "
          "(device operating point)\n",
          f"- gate: |3·(mean − V_true)| ≤ 0.02; V_healthy={V_HEALTHY}, "
          f"V_fault={V_FAULT}; grid {len(rows)} cells, "
          f"{args.trials} trials/cell, seed {args.seed}",
          f"- **theorem**: gate admits mean ≥ "
          f"{theorem['gate_admits_mean_ge']}, action needs mean < "
          f"{ACTION_THRESHOLD} → intersection "
          f"{'EMPTY' if theorem['intersection_empty'] else 'NON-EMPTY'} "
          f"(margin {theorem['margin']} pu)",
          f"- blend reaches {theorem['blend_reaches']} "
          f"(< threshold? {theorem['blend_reaches_threshold']}); "
          f"isolated window physics residual "
          f"{theorem['isolated_window_physics_residual']} MVAr\n",
          "| worst cell | ungated | gated |",
          "|---|---:|---:|",
          f"| healthy false action (f>0, byz strategies) | "
          f"{healthy_false_ung['value']:.4f} | "
          f"**{healthy_false_gat['value']:.4f}** |",
          f"| shared-bias false action (all sensors shifted) | "
          f"{shared_ung['value']:.4f} | "
          f"**{shared_gat['value']:.4f}** |",
          f"| fault liveness min (f=0) | "
          f"{min_live_ung['act_ungated']:.4f} | "
          f"{min_live_gat['act_gated']:.4f} |\n",
          "## Relation to #9\n",
          report["comparison_to_9"], "\n## Caveats\n"]
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    ok = (theorem["intersection_empty"]
          and healthy_false_gat["value"] == 0.0
          and shared_gat["value"] == 0.0)
    print(f"wrote {json_path}")
    print(f"  worst healthy false action: ungated="
          f"{healthy_false_ung['value']:.4f} "
          f"gated={healthy_false_gat['value']:.4f} | "
          f"shared bias: ungated={shared_ung['value']:.4f} "
          f"gated={shared_gat['value']:.4f} | "
          f"fault liveness min: ungated={min_live_ung['act_ungated']:.4f} "
          f"gated={min_live_gat['act_gated']:.4f} | "
          f"theorem_ok={ok} wall={report['wall_time_s']}s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
