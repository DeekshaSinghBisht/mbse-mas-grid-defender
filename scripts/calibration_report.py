#!/usr/bin/env python3
"""Calibration report for the FROZEN logistic detector (Brier / ECE / bins).

Scores come from the GOVERNED frozen-model path. Reported per split:
  - Brier score, ECE (10 equal-width bins), ROC AUC,
  - calibration-in-the-large (mean predicted p vs base rate),
  - full reliability bin table.

HONESTY: monday-thursday numbers are IN-SAMPLE (dev-trained model) and are
shown only as context; friday (holdout) is the out-of-sample headline.
Calibration is with respect to schedule-derived labels, not production
ground truth. ECE depends on bin count (10 fixed here, stated).

Usage:
  python scripts/calibration_report.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --out results/calibration_report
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


def split_calibration(split: dict, scores: np.ndarray, n_bins: int,
                      in_sample: bool) -> dict:
    y = split["y"]
    from sklearn.metrics import roc_auc_score
    auc = roc_auc_score(y, scores)
    bins = t1.calibration_bins(y, scores, n_bins=n_bins)
    return {
        "n": int(y.size),
        "base_rate": float(y.mean()),
        "mean_predicted_p": float(scores.mean()),
        "calibration_in_the_large_gap": float(scores.mean() - y.mean()),
        "brier": t1.brier_score(y, scores),
        "ece": t1.ece(y, scores, n_bins=n_bins),
        "roc_auc": float(auc),
        "n_bins": n_bins,
        "reliability_bins": bins,
        "sample_kind": "IN-SAMPLE (dev-trained model)" if in_sample
                       else "HOLDOUT (out-of-sample)",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "calibration_report"))
    ap.add_argument("--bins", type=int, default=10)
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)
    dev_scores = t1.frozen_scores(args.model, dev["X"])
    holdout_scores = t1.frozen_scores(args.model, holdout["X"])
    del dev["X"], holdout["X"]  # scores only from here (small-memory box)

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)

    dev_cal = split_calibration(dev, dev_scores, args.bins, in_sample=True)
    ho_cal = split_calibration(holdout, holdout_scores, args.bins,
                               in_sample=False)

    report = {
        "analysis": "calibration of the frozen logistic detector "
                    "(governed scorer)",
        "model_id": model.model_id,
        "model_threshold": model.threshold,
        "model_sha256": t1.sha256_file(args.model),
        "dev_sha256": t1.sha256_file(args.dev),
        "holdout_sha256": t1.sha256_file(args.holdout),
        "holdout": ho_cal,
        "dev_in_sample": dev_cal,
        "note_on_threshold": "threshold 0.056477 is the frozen decision "
                             "point; calibration is score-level and does "
                             "not change it (no re-tuning here)",
        "caveats": [
            "monday-thursday split is IN-SAMPLE context only; friday is "
            "the out-of-sample headline.",
            "Calibration is with respect to schedule-derived labels "
            "(dataset authors), not production ground truth.",
            "ECE uses 10 fixed equal-width bins; other bin counts shift "
            "ECE (bin table included for re-derivation).",
            "Single capture week; calibration may not transfer to other "
            "datasets or periods.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Calibration — frozen logistic detector (CIC-IDS2017)\n",
          f"- model: `{model.model_id}` threshold={model.threshold:.6f} "
          f"(unchanged; score-level analysis only)",
          "- friday = holdout headline; mon–thu = in-sample context\n",
          "| split | kind | n | base rate | mean p | Brier | ECE(10) | "
          "ROC AUC |",
          "|---|---|---:|---:|---:|---:|---:|---:|"]
    for name, cal in (("holdout (fri)", ho_cal), ("dev (mon–thu)", dev_cal)):
        kind = "holdout" if cal["sample_kind"].startswith("HOLD") else \
            "in-sample"
        md.append(f"| {name} | {kind} | {cal['n']:,} | "
                  f"{cal['base_rate']:.4f} | {cal['mean_predicted_p']:.4f} "
                  f"| {cal['brier']:.4f} | {cal['ece']:.4f} | "
                  f"{cal['roc_auc']:.4f} |")

    md.append("\n## Reliability bins — holdout\n")
    md.append("| bin | n | mean pred | frac pos | gap |")
    md.append("|---|---:|---:|---:|---:|")
    for b in ho_cal["reliability_bins"]:
        if b["n"] == 0:
            md.append(f"| [{b['bin_lo']:.1f}, {b['bin_hi']:.1f}) | 0 | — "
                      f"| — | — |")
        else:
            gap = b["mean_pred"] - b["frac_pos"]
            md.append(f"| [{b['bin_lo']:.1f}, {b['bin_hi']:.1f}) | {b['n']:,} "
                      f"| {b['mean_pred']:.4f} | {b['frac_pos']:.4f} | "
                      f"{gap:+.4f} |")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  holdout: Brier={ho_cal['brier']:.4f} ECE={ho_cal['ece']:.4f} "
          f"AUC={ho_cal['roc_auc']:.4f} base={ho_cal['base_rate']:.4f}")
    print(f"  dev (in-sample): Brier={dev_cal['brier']:.4f} "
          f"ECE={dev_cal['ece']:.4f} AUC={dev_cal['roc_auc']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
