#!/usr/bin/env python3
"""Conformal risk-control deployment threshold for the frozen detector.

Replaces the unusable frozen Youden point (FPR 0.2185, issue I-015) with a
PRINCIPLED candidate: a split-conformal quantile of DEV BENIGN scores.

Finite-sample guarantee (no distributional assumptions, exchangeability
only): with n calibration (dev-benign) scores and
    k = ceil((n + 1) * (1 - alpha)),
the threshold t = k-th smallest calibration score satisfies
    P(new benign score >= t) <= (n + 1 - k) / (n + 1) <= alpha
for a benign score exchangeable with the calibration set.

Protocol:
  - threshold selection uses DEV benign scores ONLY (never holdout);
  - the locked holdout is used once, for VERIFICATION (FPR/ADR with
    Wilson + bootstrap CIs, false alerts per documented 8 h exposure);
  - a ROC table and dev-selected cost curve are reported for review;
    nothing is promoted (promotion is a governance act).

Caveat: the guarantee requires exchangeability; dev (mon-thu) vs holdout
(fri) benign-score drift is small but nonzero (KS D = 0.026, see
perday_drift_report) — the empirical holdout verification is the honest
check on that assumption.

Usage:
  python scripts/conformal_threshold.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --manifest data/real/cicids2017_manifest.json \
      --out results/conformal_threshold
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
from scripts.evaluate_real_holdout import bootstrap_cis


def conformal_threshold(scores: np.ndarray, alpha: float
                        ) -> tuple:
    """Split-conformal upper-tail threshold from calibration scores.

    Returns (k, t): k = ceil((n+1)*(1-alpha)) clamped to n, t = k-th
    smallest score. Guarantee for a new exchangeable benign score:
    P(score >= t) <= (n+1-k)/(n+1) <= alpha.
    """
    s = np.asarray(scores, dtype=np.float64)
    n = s.size
    if n == 0:
        raise ValueError("empty calibration set")
    if not (0.0 < alpha < 1.0):
        raise ValueError("alpha must be in (0, 1)")
    if not np.all(np.isfinite(s)):
        raise ValueError("non-finite calibration scores")
    k = int(np.ceil((n + 1) * (1.0 - alpha)))
    k = max(1, min(k, n))
    t = float(np.sort(s)[k - 1])
    return k, t


def roc_points(y: np.ndarray, scores: np.ndarray, n_points: int = 15
               ) -> list:
    """Holdout ROC points (report-only; never used for selection)."""
    y = np.asarray(y, dtype=np.int8)
    s = np.asarray(scores, dtype=np.float64)
    n_atk = int((y == 1).sum())
    n_ben = int((y == 0).sum())
    qs = np.linspace(0, 1, n_points + 2)[1:-1]
    thr_list = np.unique(np.quantile(s, qs))
    pts = []
    for thr in thr_list:
        d = (s >= thr).astype(np.int8)
        tp = int(((y == 1) & (d == 1)).sum())
        fp = int(((y == 0) & (d == 1)).sum())
        pts.append({
            "threshold": float(thr),
            "adr": (tp / n_atk) if n_atk else None,
            "fpr": (fp / n_ben) if n_ben else None,
        })
    return pts


def cost(t: float, y: np.ndarray, scores: np.ndarray,
         fp_weight: float) -> float:
    """Normalized expected cost: w_fp * FPR + w_fn * FNR (w_fn = 1)."""
    d = (scores >= t).astype(np.int8)
    c = t1.confusion(y, d)
    n_atk = c["tp"] + c["fn"]
    n_ben = c["fp"] + c["tn"]
    fpr = c["fp"] / n_ben if n_ben else 0.0
    fnr = c["fn"] / n_atk if n_atk else 0.0
    return fp_weight * fpr + fnr


def best_cost_threshold(y: np.ndarray, scores: np.ndarray,
                        fp_weight: float) -> float:
    """Dev-only cost-optimal threshold (candidate scores = observed).

    Vectorized: thresholds are the distinct observed scores (ascending);
    first strict minimum wins ties (deterministic). Cost =
    fp_weight * FPR + 1 * FNR.
    """
    s = np.asarray(scores, dtype=np.float64)
    y = np.asarray(y, dtype=np.int8)
    if s.size == 0:
        raise ValueError("empty scores")
    if not np.all(np.isfinite(s)):
        raise ValueError("non-finite scores")
    order = np.argsort(s, kind="mergesort")
    s_sorted = s[order]
    y_sorted = y[order]
    pos = (y_sorted == 1).astype(np.int64)
    neg = 1 - pos
    P = int(pos.sum())
    N = int(neg.sum())
    if P == 0 or N == 0:
        # degenerate: pick the min score (alerts everywhere or nowhere)
        return float(s_sorted[0])
    tp_suf = np.cumsum(pos[::-1])[::-1]
    fp_suf = np.cumsum(neg[::-1])[::-1]
    first = np.empty(s_sorted.size, dtype=bool)
    first[0] = True
    np.not_equal(s_sorted[1:], s_sorted[:-1], out=first[1:])
    idx = np.flatnonzero(first)
    fpr = fp_suf[idx] / N
    fnr = (P - tp_suf[idx]) / P
    c = fp_weight * fpr + fnr
    best = int(np.argmin(c))          # first strict minimum
    return float(s_sorted[idx[best]])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--manifest", default="data/real/cicids2017_manifest.json")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "conformal_threshold"))
    ap.add_argument("--alphas", default="0.05,0.02,0.01,0.005,0.001")
    ap.add_argument("--bootstrap", type=int, default=500)
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()

    t0 = time.time()
    manifest = json.loads(Path(args.manifest).read_text())
    exposure = float(manifest["holdout_benign_exposure_hours"])

    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)
    s_dev = t1.frozen_scores(args.model, dev["X"])
    s_ho = t1.frozen_scores(args.model, holdout["X"])
    del dev["X"], holdout["X"]
    y_dev, y_ho = dev["y"], holdout["y"]

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)

    # --- conformal thresholds: DEV BENIGN scores only
    benign_dev = s_dev[y_dev == 0]
    alpha_rows = []
    for alpha in [float(a) for a in args.alphas.split(",")]:
        k, t = conformal_threshold(benign_dev, alpha)
        alpha_rows.append({
            "alpha": alpha,
            "k": k,
            "n_cal": int(benign_dev.size),
            "guarantee_bound": (benign_dev.size + 1 - k)
                               / (benign_dev.size + 1),
            "threshold": t,
        })

    headline_alpha = 0.01
    head = next((r for r in alpha_rows
                 if abs(r["alpha"] - headline_alpha) < 1e-12), None)
    if head is None:
        head = alpha_rows[0]
    t_star = head["threshold"]

    # --- locked-holdout verification at the conformal candidate
    d_ho = t1.decisions_at(s_ho, t_star)
    c = t1.confusion(y_ho, d_ho)
    r = t1.rates(c)
    adr_lo, adr_hi = t1.wilson_ci(c["tp"], c["tp"] + c["fn"])
    fpr_lo, fpr_hi = t1.wilson_ci(c["fp"], c["fp"] + c["tn"])
    cis = bootstrap_cis(y_ho.tolist(), d_ho.tolist(), B=args.bootstrap,
                        seed=args.seed)
    ddos_mask = (holdout["campaign"] == "DDoS") & (y_ho == 1)
    n_ddos = int(ddos_mask.sum())
    ddos_detected = int(d_ho[ddos_mask].sum()) if n_ddos else 0
    fp = c["fp"]

    # --- ROC (report-only) + dev-selected cost curve
    roc = roc_points(y_ho, s_ho)
    cost_rows = []
    for w in (0.1, 0.25, 0.5, 1.0, 2.0, 5.0):
        t_c = best_cost_threshold(y_dev, s_dev, fp_weight=w)
        d_c = t1.decisions_at(s_ho, t_c)
        cc = t1.confusion(y_ho, d_c)
        rr = t1.rates(cc)
        cost_rows.append({
            "fp_weight": w,
            "fn_weight": 1.0,
            "dev_selected_threshold": t_c,
            "holdout_fpr": rr["fpr"],
            "holdout_adr": rr["adr"],
            "holdout_cost_at_w": cost(t_c, y_ho, s_ho, fp_weight=w),
        })

    report = {
        "analysis": "split-conformal deployment-threshold candidate + "
                    "locked-holdout verification (fixes I-015 method)",
        "model_id": model.model_id,
        "frozen_youden_threshold": model.threshold,
        "model_sha256": t1.sha256_file(args.model),
        "dev_sha256": t1.sha256_file(args.dev),
        "holdout_sha256": t1.sha256_file(args.holdout),
        "method": {
            "calibration": "dev BENIGN scores only (mon-thu); holdout "
                           "never used for selection",
            "formula": "k = ceil((n+1)*(1-alpha)); t = k-th smallest "
                       "calibration score",
            "guarantee": "under exchangeability, P(benign >= t) <= "
                         "(n+1-k)/(n+1) <= alpha (finite-sample, "
                         "distribution-free)",
        },
        "alpha_grid": alpha_rows,
        "headline": {
            "alpha": head["alpha"],
            "threshold": t_star,
            "guarantee_bound": head["guarantee_bound"],
            "k": head["k"],
            "n_cal": head["n_cal"],
        },
        "holdout_verification": {
            "n": int(y_ho.size),
            "confusion": c,
            "fpr": r["fpr"],
            "fpr_wilson95": [fpr_lo, fpr_hi],
            "adr": r["adr"],
            "adr_wilson95": [adr_lo, adr_hi],
            "precision": r["precision"],
            "f1": r["f1"],
            "bootstrap_95ci": cis,
            "false_alerts_count": fp,
            "false_alerts_per_hour": fp / exposure,
            "exposure_hours": exposure,
            "ddos_subset": {"n": n_ddos, "detected": ddos_detected,
                            "adr": (ddos_detected / n_ddos) if n_ddos
                                   else None},
            "meets_alpha_on_holdout": (r["fpr"] is not None
                                       and r["fpr"] <= head["alpha"]),
        },
        "roc_holdout_report_only": roc,
        "cost_curve_dev_selected": cost_rows,
        "exchangeability_caveat": (
            "Guarantee assumes dev-benign and holdout-benign are "
            "exchangeable; measured benign-score drift KS D = 0.026 "
            "(perday_drift_report). The holdout verification above is the "
            "empirical check; single week, single benchmark."
        ),
        "caveats": [
            "Candidate threshold for REVIEW; promotion is a governance "
            "act, not a script output.",
            "Schedule-derived labels; real testbed capture.",
            "ROC/cost tables on the holdout are report-only (no "
            "selection from them).",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    hv = report["holdout_verification"]
    md = ["# Conformal Deployment Threshold — frozen logistic\n",
          f"- calibration: dev benign scores only (n={head['n_cal']:,}); "
          f"holdout untouched until verification",
          f"- headline alpha = {head['alpha']}: threshold "
          f"**{t_star:.6f}** (frozen Youden was {model.threshold:.6f})",
          f"- finite-sample guarantee bound: **{head['guarantee_bound']:.6f}** "
          f"(≤ alpha under exchangeability)\n",
          "## Alpha grid (dev-only)\n",
          "| alpha | k | guarantee bound | threshold |",
          "|---:|---:|---:|---:|"]
    for a in alpha_rows:
        md.append(f"| {a['alpha']} | {a['k']:,} | "
                  f"{a['guarantee_bound']:.6f} | {a['threshold']:.6f} |")
    md.append("\n## Locked-holdout verification at the headline threshold\n")
    md.append(f"- FPR: **{hv['fpr']:.4f}** Wilson95 "
              f"[{hv['fpr_wilson95'][0]:.4f}, {hv['fpr_wilson95'][1]:.4f}] "
              f"(alpha target {head['alpha']}; meets: "
              f"{hv['meets_alpha_on_holdout']})")
    md.append(f"- ADR: **{hv['adr']:.4f}** Wilson95 "
              f"[{hv['adr_wilson95'][0]:.4f}, {hv['adr_wilson95'][1]:.4f}]")
    md.append(f"- false alerts: {hv['false_alerts_count']:,} "
              f"({hv['false_alerts_per_hour']:.1f}/h over "
              f"{hv['exposure_hours']} h; was 7,881/h at Youden)")
    dd = hv["ddos_subset"]
    md.append(f"- DDoS subset ADR: {dd['adr']} (n={dd['n']:,})")
    md.append(f"- bootstrap 95% CI ADR {hv['bootstrap_95ci']['adr']} "
              f"FPR {hv['bootstrap_95ci']['fpr']}")
    md.append("\n## ROC (holdout, report-only — no selection)\n")
    md.append("| threshold | ADR | FPR |")
    md.append("|---:|---:|---:|")
    for p in roc:
        md.append(f"| {p['threshold']:.6f} | {p['adr']:.4f} | "
                  f"{p['fpr']:.4f} |")
    md.append("\n## Cost curve (thresholds selected on DEV only)\n")
    md.append("| fp_weight | fn_weight | dev threshold | holdout FPR | "
              "holdout ADR | holdout cost |")
    md.append("|---:|---:|---:|---:|---:|---:|")
    for cr_ in cost_rows:
        md.append(f"| {cr_['fp_weight']} | {cr_['fn_weight']} | "
                  f"{cr_['dev_selected_threshold']:.6f} | "
                  f"{cr_['holdout_fpr']:.4f} | {cr_['holdout_adr']:.4f} | "
                  f"{cr_['holdout_cost_at_w']:.4f} |")
    md.append("\n## Caveats\n")
    md.append(f"- {report['exchangeability_caveat']}")
    for cc_ in report["caveats"]:
        md.append(f"- {cc_}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  alpha={head['alpha']}: threshold={t_star:.6f} "
          f"guarantee<={head['guarantee_bound']:.6f}")
    print(f"  holdout: FPR={hv['fpr']:.4f} (target {head['alpha']}) "
          f"ADR={hv['adr']:.4f} false_alerts/h="
          f"{hv['false_alerts_per_hour']:.1f} "
          f"meets={hv['meets_alpha_on_holdout']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
