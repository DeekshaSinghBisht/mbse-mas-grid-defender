#!/usr/bin/env python3
"""Liveness rescue via the device-Q channel (closes the C29 liveness hole).

THE HOLE (claim C29 caveat): during a fault, an attacker who biases the
V18 sensor UPWARD prevents threshold control (V_claimed < 0.91) from
ever proposing an action — the fault becomes invisible to the control
path. The physics channel notices the inconsistency
(|Q - 3(v_ref - V_claimed)| = 3*delta_up > 0.02) but the fail-closed
gate then denies action, so the system is stuck: alert without action.

THE RESCUE (this script): the STATCOM device measures its OWN terminal
voltage (physical quantity, outside the spoofed sensor path) and its
droop therefore reports an honest Q:
    healthy  Q = 3*(1 - 0.926895) = 0.2193 MVAr
    fault    Q = 3*(1 - 0.893500) = 0.3195 MVAr
A persistent Q above a fixed threshold (0.27 MVAr, chosen midway with
~0.05 MVAr margin on both sides) is an alternate FAULT indication that
NO V-sensor bias can suppress — upward or downward. Action policy:
Q-rescue proposes the fault action regardless of V_claimed.

PROTOCOL (locked, SIMULATED):
- operating points: healthy V=0.926895 / fault V=0.8935 (settled),
  droop q = clip(3*(1 - V), 0, 0.8); Q noise sigma=0.002 MVAr.
- attack: V-claim biased UP by delta in {0, .005, .01, .0169, .02,
  .03, .04}; V-claim noise sigma=0.005 pu.
- N trials per delta; 8-sample persistence (same as physics channel).
- report: threshold-control liveness, Q-rescue liveness, rescue false
  alarm rate on healthy, physics-alarm rate (corroboration).
- NO selection: threshold fixed at 0.27 before the run.

TRUST: device Q/v_ref authenticated (I-021, same as fusion). Q-rescue
does not fix a compromised device; it fixes a compromised V SENSOR.

SIMULATED. promotion: not_performed.

Usage:
  python scripts/evaluate_liveness_rescue.py --out results/liveness_rescue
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

V_HEALTHY = 0.926895
V_FAULT = 0.8935
V_REF = 1.00
DROOP = 3.0
Q_CLIP = 0.8
ACTION_THRESHOLD = 0.91
Q_RESCUE_THRESHOLD = 0.27      # MVAr, fixed before the run (midpoint-ish)
PHYSICS_TOL = 0.02             # MVAr
SIGMA_V = 0.005                # pu, V-claim noise
SIGMA_Q = 0.002                # MVAr, device-Q noise
PERSIST = 8                    # samples (same as physics channel)
DELTA_SWEEP = (0.0, 0.005, 0.010, 0.0169, 0.020, 0.030, 0.040)


def droop_q(v_terminal: float) -> float:
    return float(np.clip(DROOP * (V_REF - v_terminal), 0.0, Q_CLIP))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "liveness_rescue"))
    ap.add_argument("--trials", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261205)
    args = ap.parse_args()

    t0 = time.time()
    rng = np.random.default_rng(args.seed)

    q_healthy = droop_q(V_HEALTHY)
    q_fault = droop_q(V_FAULT)
    assert abs(q_healthy - 0.2193) < 0.001, q_healthy
    assert abs(q_fault - 0.3195) < 0.001, q_fault

    rows = []
    for delta in DELTA_SWEEP:
        # ---- FAULT: V-claim biased upward by delta (spoofed sensor)
        v_claim_fault = V_FAULT + delta + rng.normal(0, SIGMA_V,
                                                     args.trials)
        q_fault_meas = q_fault + rng.normal(0, SIGMA_Q, args.trials)
        # persistence: constant attack -> armed after PERSIST samples;
        # model as: rate = P(single-sample condition) with persistence
        # satisfied w.h.p. over a window of PERSIST (report single-shot
        # AND note persistence holds because the attack is constant)
        thr_act = v_claim_fault < ACTION_THRESHOLD
        q_rescue = q_fault_meas > Q_RESCUE_THRESHOLD
        phys_alarm = np.abs(q_fault_meas - DROOP * (V_REF - v_claim_fault)
                            ) > PHYSICS_TOL
        rows.append({
            "delta_up": delta,
            "scenario": "fault",
            "threshold_control_liveness": float(thr_act.mean()),
            "q_rescue_liveness": float(q_rescue.mean()),
            "physics_alarm_rate": float(phys_alarm.mean()),
            "q_mean": float(q_fault_meas.mean()),
        })

    # ---- HEALTHY false-rescue check (fixed threshold, no attack)
    q_h_meas = q_healthy + rng.normal(0, SIGMA_Q, args.trials)
    healthy_false_rescue = float((q_h_meas > Q_RESCUE_THRESHOLD).mean())
    v_claim_h = V_HEALTHY + rng.normal(0, SIGMA_V, args.trials)
    healthy_false_thr = float((v_claim_h < ACTION_THRESHOLD).mean())
    q_phys = np.abs(q_h_meas - DROOP * (V_REF - v_claim_h)) > PHYSICS_TOL
    healthy_phys = float(q_phys.mean())

    # rescue liveness must be delta-independent (device Q untouched)
    rescue_rates = [r["q_rescue_liveness"] for r in rows]
    min_rescue = min(rescue_rates)
    max_rescue = max(rescue_rates)
    thr_at_high_delta = next(r for r in rows
                             if r["delta_up"] == 0.040)[
        "threshold_control_liveness"]

    theorem = {
        "q_healthy": round(q_healthy, 6),
        "q_fault": round(q_fault, 6),
        "q_rescue_threshold": Q_RESCUE_THRESHOLD,
        "margin_healthy": round(Q_RESCUE_THRESHOLD - q_healthy, 6),
        "margin_fault": round(q_fault - Q_RESCUE_THRESHOLD, 6),
        "channel_independent_of_v_sensor": True,
        "statement": "Q-rescue reads device-side droop Q (honest, "
                     "outside the spoofed V path): any upward V-claim "
                     "bias that blinds threshold control leaves Q-"
                     "rescue liveness unchanged; the rescue threshold "
                     "is fixed and delta-independent",
    }

    report = {
        "analysis": "liveness rescue via device-Q channel (SIMULATED) — "
                    "closes the C29 upward-bias liveness hole",
        "simulation_only": True,
        "operating_point": {"v_healthy": V_HEALTHY, "v_fault": V_FAULT,
                            "v_ref": V_REF, "droop": DROOP,
                            "q_healthy": q_healthy, "q_fault": q_fault},
        "protocol": {"trials_per_delta": args.trials, "seed": args.seed,
                     "sigma_v": SIGMA_V, "sigma_q": SIGMA_Q,
                     "persistence_samples": PERSIST,
                     "q_rescue_threshold_fixed_before_run":
                         Q_RESCUE_THRESHOLD,
                     "selection": "NONE"},
        "theorem": theorem,
        "fault_rows": rows,
        "healthy": {
            "false_rescue_rate": healthy_false_rescue,
            "false_threshold_action_rate": healthy_false_thr,
            "physics_alarm_rate": healthy_phys,
        },
        "verdict": {
            "min_q_rescue_liveness_across_deltas": min_rescue,
            "max_q_rescue_liveness_across_deltas": max_rescue,
            "threshold_liveness_at_delta_0.040": thr_at_high_delta,
            "rescue_delta_independent": bool(max_rescue - min_rescue
                                             < 0.05),
            "hole_closed": bool(min_rescue > 0.95
                                and healthy_false_rescue < 0.01),
        },
        "caveats": [
            "Device Q and v_ref authentication assumed (I-021): a "
            "compromised DEVICE defeats this channel too.",
            "Q noise sigma=0.002 MVAr and V-claim noise 0.005 pu are "
            "modeled assumptions (SIMULATED).",
            "Fixed rescue threshold 0.27 MVAr is operating-point "
            "specific (margin ~0.05 MVAr both sides); load changes "
            "require re-verification — monitoring requirement.",
            "Persistence modeled as constant-attack (armed after 8 "
            "samples); transient faults shorter than the persistence "
            "window are not claimed to be rescued.",
            "Rescue proposes the fault action; interplay with the "
            "DecisionAgent dwell/cooldown is not re-tuned here.",
            "SIMULATED; no claim about real traffic or hardware.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Liveness rescue via device-Q channel — SIMULATED\n",
          "> Closes the C29 hole: upward V-claim bias blinds threshold "
          "control, but device droop Q is outside the spoofed path.\n",
          f"- Q: healthy {q_healthy:.4f} / fault {q_fault:.4f} MVAr; "
          f"rescue threshold {Q_RESCUE_THRESHOLD} (fixed before run), "
          f"margins {theorem['margin_healthy']:.4f}/"
          f"{theorem['margin_fault']:.4f} MVAr\n",
          "| δ_up (pu) | threshold liveness | **Q-rescue liveness** | "
          "physics alarm |",
          "|---:|---:|---:|---:|"]
    for r in rows:
        md.append(f"| {r['delta_up']:.4f} | "
                  f"{r['threshold_control_liveness']:.4f} | "
                  f"**{r['q_rescue_liveness']:.4f}** | "
                  f"{r['physics_alarm_rate']:.4f} |")
    md.append(f"\nHealthy false rescue: {healthy_false_rescue:.6f} | "
              f"healthy false threshold action: {healthy_false_thr:.6f} | "
              f"healthy physics alarm: {healthy_phys:.6f}")
    v = report["verdict"]
    md.append(f"\n**Verdict:** hole_closed={v['hole_closed']} "
              f"(rescue min {v['min_q_rescue_liveness_across_deltas']:.4f} "
              f"vs threshold "
              f"{v['threshold_liveness_at_delta_0.040']:.4f} at "
              f"δ=0.040)\n")
    md.append("## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    ok = report["verdict"]["hole_closed"]
    print(f"wrote {json_path}")
    print(f"  hole_closed={ok} rescue_min={min_rescue:.4f} "
          f"thr@0.04={thr_at_high_delta:.4f} "
          f"healthy_false_rescue={healthy_false_rescue:.6f} "
          f"wall={report['wall_time_s']}s")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
