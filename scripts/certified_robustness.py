#!/usr/bin/env python3
"""Certified detection robustness of the FROZEN linear detector (exact).

Threat model (stated, bounded): an adversary may tamper the six input
FEATURES of a scored flow within an l-infinity ball of radius eps measured
in units of the FROZEN standardization scales (i.e. per-feature budget
|dx_i| <= eps * scale_i), subject to feature validity (x_i + dx_i >= 0,
matching the fail-closed loader).

Because the decision logit is LINEAR in the standardized features,

    z(x) = bias + sum_i w_i * (x_i - mean_i) / scale_i,

the worst-case logit over the ball is EXACT (no relaxation):

    z_min(x) = z(x) - sum_i |w_i| * min(eps, x_i / scale_i)   (push down)
    z_max(x) = z(x) + sum_i |w_i| * eps                        (push up)

(the push-down term clamps at x_i so features cannot go negative; the
push-up term has no upper bound constraint).

Reported per flow:
  - certified radius eps*_up   : smallest eps at which the flow COULD be
    flipped to alert   (undetected flows; = (z_thr - z)/sum|w| clamped)
  - certified radius eps*_down : smallest eps at which the flow COULD be
    flipped to non-alert (detected flows)
and headline curves over an eps grid:
  - certified ADR lower bound  : fraction of attacks GUARANTEED to stay
    detected at budget eps (their eps*_down > eps),
  - certified FPR upper bound  : worst-case false-positive rate at budget
    eps (benign alerts + benign flows with eps*_up <= eps).

Scope limits (documented): feature-space bounded tampering only; exact
for THIS frozen linear model; says nothing about feature-extraction
manipulation upstream, model replacement, or unbounded attacks.

Usage:
  python scripts/certified_robustness.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --data data/real/cicids2017_holdout.csv \
      --out results/certified_robustness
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

from scripts import tier1_lib as t1


def certified_bounds(X: np.ndarray, Z: np.ndarray, z: np.ndarray,
                     w: np.ndarray, scales: np.ndarray, eps: float,
                     z_thr: float) -> dict:
    """Exact per-row worst/best logit and flip radii.

    Returns dict of arrays: z_min, z_max, eps_up (to reach z_thr from
    below), eps_down (to drop below z_thr from above).
    """
    # push-down: dx_i in raw units limited by [-eps*s_i, ...] and >= -x_i
    # contribution to logit of feature i: w_i * (dx_i / s_i)
    # worst (most negative) per feature: -|w_i| * min(eps, x_i / s_i)
    down = np.minimum(eps * scales, X)            # raw magnitude allowed
    delta_down = -np.sum(np.abs(w) * (down / scales))
    up = eps * scales
    delta_up = np.sum(np.abs(w) * (up / scales))  # = eps * sum|w|
    z_min = z + delta_down
    z_max = z + delta_up

    # radii: smallest eps where z_min <= z_thr (detected can be flipped)
    #   sum|w_i| * min(eps, x_i/s_i) >= z - z_thr
    #   per-feature slope sum|w_i| until eps >= x_i/s_i for all i.
    # Solve exactly: g(eps) = sum_i |w_i| * min(eps, a_i), a_i = x_i/s_i
    # g is piecewise-linear increasing; invert g(eps) = margin.
    margin_down = z - z_thr                     # >=0 if currently detected
    margin_up = z_thr - z                       # >=0 if currently undetected
    a = X / scales                              # per-feature saturation eps
    eps_down = _invert_g(np.abs(w), a, np.maximum(margin_down, 0.0))
    # push-UP is NOT clamped (features may grow without bound):
    #   max push-up = eps * sum|w|  =>  eps_up = margin_up / sum|w|
    sum_abs_w = float(np.sum(np.abs(w)))
    if sum_abs_w > 0.0:
        eps_up = np.where(margin_up > 0.0, margin_up / sum_abs_w, 0.0)
    else:
        eps_up = np.where(margin_up > 0.0, np.inf, 0.0)
    return {"z_min": z_min, "z_max": z_max,
            "eps_down": eps_down, "eps_up": eps_up}


def _invert_g(abs_w: np.ndarray, a: np.ndarray, margins: np.ndarray
              ) -> np.ndarray:
    """Invert g(e) = sum_i |w_i| * min(e, a_i) = m for each row (vectorized).

    g is continuous, piecewise-linear, increasing from 0 to sum|w|*a-ish.
    If m >= g(max possible)... g is unbounded? No: min(e, a_i) <= a_i so
    g is bounded by sum|w_i| a_i — beyond that margin is unreachable
    (cannot push further because features hit 0). Return +inf (np.inf)
    when unreachable (already at the clamp limit: margin larger than the
    maximum achievable push).
    """
    abs_w = np.asarray(abs_w, dtype=np.float64)
    a = np.asarray(a, dtype=np.float64)
    m = np.asarray(margins, dtype=np.float64)
    m = np.atleast_1d(m)
    if a.ndim == 1:                      # one feature vector, many margins
        a = np.broadcast_to(a, (m.size, a.shape[0])).copy()
    if a.shape[0] != m.shape[0]:
        raise ValueError("margins must have one entry per row")
    n, d = a.shape
    # sort features by saturation a_i ascending
    order = np.argsort(a, axis=1)
    a_sorted = np.take_along_axis(a, order, axis=1)
    w_sorted = np.take_along_axis(np.broadcast_to(abs_w, (n, d)), order,
                                  axis=1)
    wa = w_sorted * a_sorted
    prefix_wa = np.cumsum(wa, axis=1) - wa        # sum_{j<k} w_j a_j
    prefix_w = np.cumsum(w_sorted, axis=1) - w_sorted  # sum_{j<k} w_j
    total_w = np.sum(w_sorted, axis=1, keepdims=True)
    suffix_w = total_w - prefix_w                 # sum_{j>=k} w_j
    # g(a_k) = prefix_wa[k] + a_k * suffix_w[k]   (features j>k also
    # contribute a_k * w_j at e = a_k)
    g_at = prefix_wa + a_sorted * suffix_w
    out = np.empty(n, dtype=np.float64)
    for r in range(n):
        mr = float(m[r])
        g_max = float(g_at[r, -1]) if d else 0.0
        if mr <= 0.0:
            out[r] = 0.0
            continue
        if mr >= g_max - 1e-15:
            out[r] = np.inf
            continue
        # first breakpoint k with g(a_k) >= m  =>  e in [a_{k-1}, a_k]
        k = int(np.searchsorted(g_at[r], mr, side="left"))
        base = float(prefix_wa[r, k]) if k < d else 0.0
        w_tail = float(suffix_w[r, k]) if k < d else 0.0
        if w_tail <= 0.0:
            out[r] = np.inf
        else:
            out[r] = max((mr - base) / w_tail, 0.0)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--data", default="data/real/cicids2017_holdout.csv", help="labeled holdout CSV")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "certified_robustness"))
    ap.add_argument("--eps-grid", default="0,0.1,0.25,0.5,1,2,3,5")
    args = ap.parse_args()

    t0 = time.time()
    split = t1.load_split(args.data)
    scores = t1.frozen_scores(args.model, split["X"])
    y = split["y"]

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)
    w = np.asarray(model.weights, dtype=np.float64)
    scales = np.asarray(model.scales, dtype=np.float64)
    means = np.asarray(model.means, dtype=np.float64)
    X = split["X"]
    Z = (X - means) / scales
    z = np.asarray(model.bias, dtype=np.float64) + Z @ w
    # sanity: sigmoid(z) == governed scores
    sig = 1.0 / (1.0 + np.exp(-z))
    max_diff = float(np.max(np.abs(sig - scores)))
    if max_diff > 1e-9:
        raise SystemExit(f"REFUSE: linear reimplementation diverges "
                         f"(max diff {max_diff})")
    # threshold in logit space (sigmoid monotone)
    z_thr = float(np.log(model.threshold / (1.0 - model.threshold)))

    eps_grid = [float(v) for v in args.eps_grid.split(",")]
    decisions = t1.decisions_at(scores, model.threshold)
    n_atk = int((y == 1).sum())
    n_ben = int((y == 0).sum())

    curves = []
    # radii at eps=0 needed for curves; compute per grid point exactly
    for eps in eps_grid:
        b = certified_bounds(X, Z, z, w, scales, eps, z_thr)
        detected = decisions == 1
        # guaranteed detected attacks: even worst case stays >= z_thr
        #   (z_min >= z_thr)  <=> eps < eps_down for that row (strict)
        atk = y == 1
        ben = y == 0
        guaranteed_atk = int(np.sum(atk & (b["z_min"] >= z_thr)))
        # worst-case additional FPs: undetected benign that COULD flip up
        may_flip_ben = int(np.sum(ben & (~detected) & (b["z_max"] >= z_thr)))
        fp_now = int(np.sum(ben & detected))
        curves.append({
            "eps_sd": eps,
            "certified_adr_lower": (guaranteed_atk / n_atk) if n_atk else None,
            "certified_fpr_upper": ((fp_now + may_flip_ben) / n_ben)
                                   if n_ben else None,
            "attacks_guaranteed_detected": guaranteed_atk,
            "benign_may_flip_to_alert": may_flip_ben,
            "baseline_fp": fp_now,
        })

    # per-flow radii (detected flows: eps_down; others: eps_up)
    b0 = certified_bounds(X, Z, z, w, scales, 0.0, z_thr)
    eps_down = b0["eps_down"]          # flip detected -> clean (inf = never)
    eps_up = b0["eps_up"]              # flip clean -> alert (inf = never)
    det_atk = (y == 1) & (decisions == 1)
    undet_ben = (y == 0) & (decisions == 0)

    def radii_summary(r):
        finite = r[np.isfinite(r)]
        if finite.size == 0:
            return {"n_finite": 0}
        return {
            "n_finite": int(finite.size),
            "n_infinite": int(r.size - finite.size),
            "p05": float(np.quantile(finite, 0.05)),
            "p25": float(np.quantile(finite, 0.25)),
            "p50": float(np.quantile(finite, 0.50)),
            "p75": float(np.quantile(finite, 0.75)),
            "p95": float(np.quantile(finite, 0.95)),
            "min": float(finite.min()),
            "max": float(finite.max()),
        }

    report = {
        "analysis": "certified detection robustness (exact, frozen linear "
                    "model, holdout)",
        "model_id": model.model_id,
        "model_threshold": model.threshold,
        "model_sha256": t1.sha256_file(args.model),
        "data_sha256": t1.sha256_file(args.data),
        "threat_model": {
            "space": "l-infinity on the six raw features",
            "unit": "eps in units of the frozen standardization scales "
                    "(per-feature budget eps * scale_i)",
            "validity": "perturbed features remain >= 0 (fail-closed "
                        "loader constraint) — push-down term clamps",
            "exactness": "worst-case logit is EXACT for a linear logit "
                         "(no relaxation, no sampling)",
            "out_of_scope": ["upstream feature-extraction manipulation",
                             "model/replacement attacks",
                             "unbounded or adaptive-beyond-budget attacks",
                             "packet-level forgery semantics"],
        },
        "sum_abs_w": float(np.sum(np.abs(w))),
        "effective_weights_per_sd": {
            name: float(wi) for name, wi in
            zip(("flow_duration", "tot_fwd_pkts", "tot_bwd_pkts",
                 "flow_pkts_s", "pkt_len_mean", "syn_flag_cnt"), w)},
        "n_holdout": int(y.size),
        "n_attack": n_atk,
        "n_benign": n_ben,
        "linear_reimplementation_max_diff": max_diff,
        "curves": curves,
        "radii": {
            "detected_attacks_eps_down": radii_summary(eps_down[det_atk]),
            "undetected_benign_eps_up": radii_summary(eps_up[undet_ben]),
            "interpretation": [
                "eps_down = budget at which a detected attack is NO "
                "longer guaranteed detected (its certified radius).",
                "eps_up = budget at which an undetected benign flow could "
                "be forced to alert.",
                "infinite radius = the clamp (features at 0) makes that "
                "flip impossible in the push direction.",
            ],
        },
        "caveats": [
            "Bounded feature-space threat model only (see threat_model).",
            "Certified bounds are with respect to the FROZEN model and "
            "FROZEN scales; any re-fit voids them.",
            "Holdout labels used for reporting curves only; nothing was "
            "selected or tuned on the holdout.",
            "Real testbed capture, schedule-derived labels; single "
            "benchmark (no cross-dataset claim).",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Certified Detection Robustness — frozen logistic (exact)\n",
          "- threat model: l-infinity on features, budget unit = frozen "
          "sd (scale_i); features kept >= 0",
          f"- sum|w| = {report['sum_abs_w']:.4f} (logit slope per 1 sd "
          f"of uniform tampering)",
          f"- n={y.size:,} (attacks {n_atk:,}, benign {n_ben:,}); "
          f"linear reimplementation max diff {max_diff:.2e}\n",
          "| eps (sd units) | certified ADR ≥ | certified FPR ≤ | "
          "attacks guaranteed | benign may flip |",
          "|---:|---:|---:|---:|---:|"]
    for c in curves:
        md.append(f"| {c['eps_sd']} | {c['certified_adr_lower']:.4f} | "
                  f"{c['certified_fpr_upper']:.4f} | "
                  f"{c['attacks_guaranteed_detected']:,} | "
                  f"{c['benign_may_flip_to_alert']:,} |")
    md.append("\n## Certified radii (at eps = 0)\n")
    da = report["radii"]["detected_attacks_eps_down"]
    ub = report["radii"]["undetected_benign_eps_up"]
    if da.get("n_finite"):
        md.append(f"- detected attacks (n={da['n_finite']:,} finite, "
                  f"{da['n_infinite']:,} never-flippable): eps_down "
                  f"p05={da['p05']:.3f} p50={da['p50']:.3f} "
                  f"p95={da['p95']:.3f} sd")
    if ub.get("n_finite"):
        md.append(f"- undetected benign (n={ub['n_finite']:,} finite, "
                  f"{ub['n_infinite']:,} never-flippable): eps_up "
                  f"p05={ub['p05']:.3f} p50={ub['p50']:.3f} "
                  f"p95={ub['p95']:.3f} sd")
    md.append("\n## Scope\n")
    for s in report["threat_model"]["out_of_scope"]:
        md.append(f"- out of scope: {s}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    for c in curves:
        print(f"  eps={c['eps_sd']}: ADR>={c['certified_adr_lower']:.4f} "
              f"FPR<={c['certified_fpr_upper']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
