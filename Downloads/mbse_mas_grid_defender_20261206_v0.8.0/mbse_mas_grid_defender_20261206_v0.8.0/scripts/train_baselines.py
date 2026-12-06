#!/usr/bin/env python3
"""Baseline comparison on the SAME locked dev/holdout split.

Trains three standard sklearn baselines on the CIC-IDS2017 dev split
(monday-thursday) using the same six frozen features:
  - IsolationForest (unsupervised anomaly detection)
  - RandomForestClassifier (supervised)
  - MLPClassifier (shallow supervised neural net)

Protocol notes (stated in the report, not hidden):
  - Preprocessing: the FROZEN model's means/scales are reused for every
    baseline (identical scaling; no re-fitting debates).
  - Threshold: Youden-J selected on DEV scores only (full-dev variant —
    simpler than the frozen protocol's train/val split; never touches
    holdout labels). Documented deviation, applied identically to all
    baselines.
  - The frozen logistic row is included for reference via the GOVERNED
    scorer at its frozen threshold (not re-tuned here).
  - These baselines are POST-HOC comparisons, not governance-frozen
    models; no promotion of any model happens in this script.

Usage:
  python scripts/train_baselines.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --out results/baseline_comparison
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


def evaluate_scores(name: str, y_ho: np.ndarray, scores_ho: np.ndarray,
                    thr: float, campaign: np.ndarray, B: int,
                    seed: int) -> dict:
    d = t1.decisions_at(scores_ho, thr)
    c = t1.confusion(y_ho, d)
    r = t1.rates(c)
    cis = bootstrap_cis(y_ho.tolist(), d.tolist(), B=B, seed=seed)
    ddos_mask = (campaign == "DDoS") & (y_ho == 1)
    n_ddos = int(ddos_mask.sum())
    ddos_detected = int(d[ddos_mask].sum()) if n_ddos else 0
    return {
        "name": name,
        "threshold": float(thr),
        "threshold_selection": "Youden-J on DEV scores only "
                               "(full-dev variant; holdout untouched)",
        "holdout": {
            "n": int(y_ho.size),
            "confusion": c,
            "adr": r["adr"],
            "fpr": r["fpr"],
            "precision": r["precision"],
            "f1": r["f1"],
            "bootstrap_95ci": cis,
            "ddos_subset": {
                "n": n_ddos,
                "detected": ddos_detected,
                "adr": (ddos_detected / n_ddos) if n_ddos else None,
            },
        },
    }


def train_baselines(X_dev, y_dev, X_ho, means, scales, seed, mlp_max_iter):
    """Fit IF / RF / MLP on dev; return {name: (scores_dev, scores_ho, fit_s, params)}."""
    from sklearn.ensemble import IsolationForest, RandomForestClassifier
    from sklearn.neural_network import MLPClassifier

    Z_dev = (X_dev - means) / scales
    Z_ho = (X_ho - means) / scales
    out = {}

    # --- IsolationForest (raw X; trees are scale-invariant per feature)
    t = time.time()
    ifc = IsolationForest(n_estimators=200, random_state=seed, n_jobs=-1,
                          contamination="auto")
    ifc.fit(X_dev)
    s_dev = -ifc.score_samples(X_dev)
    s_ho = -ifc.score_samples(X_ho)
    out["isolation_forest"] = (
        s_dev, s_ho, round(time.time() - t, 1),
        {"n_estimators": 200, "contamination": "auto",
         "score": "-score_samples (higher = more anomalous)"},
    )

    # --- RandomForest
    t = time.time()
    rfc = RandomForestClassifier(n_estimators=200, min_samples_leaf=2,
                                 max_features="sqrt", random_state=seed,
                                 n_jobs=-1)
    rfc.fit(X_dev, y_dev)
    s_dev = rfc.predict_proba(X_dev)[:, 1]
    s_ho = rfc.predict_proba(X_ho)[:, 1]
    out["random_forest"] = (
        s_dev, s_ho, round(time.time() - t, 1),
        {"n_estimators": 200, "min_samples_leaf": 2,
         "max_features": "sqrt", "score": "predict_proba[:,1]"},
    )

    # --- MLP (standardized inputs)
    t = time.time()
    mlp = MLPClassifier(hidden_layer_sizes=(32,), activation="relu",
                        solver="adam", batch_size=256, max_iter=mlp_max_iter,
                        early_stopping=True, validation_fraction=0.1,
                        n_iter_no_change=5, random_state=seed)
    mlp.fit(Z_dev, y_dev)
    s_dev = mlp.predict_proba(Z_dev)[:, 1]
    s_ho = mlp.predict_proba(Z_ho)[:, 1]
    out["mlp_32"] = (
        s_dev, s_ho, round(time.time() - t, 1),
        {"hidden_layer_sizes": [32], "solver": "adam",
         "batch_size": 256, "max_iter": mlp_max_iter,
         "early_stopping": True, "n_iter": int(mlp.n_iter_),
         "score": "predict_proba[:,1]"},
    )
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json",
                    help="frozen logistic model (reference row)")
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "baselines"))
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--bootstrap", type=int, default=500)
    ap.add_argument("--mlp-max-iter", type=int, default=60)
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)
    means = np.asarray(model.means, dtype=np.float64)
    scales = np.asarray(model.scales, dtype=np.float64)
    scales = np.where(scales == 0, 1.0, scales)

    rows = []

    # Reference: governed frozen logistic at its FROZEN threshold.
    s_dev_f = t1.frozen_scores(args.model, dev["X"])
    s_ho_f = t1.frozen_scores(args.model, holdout["X"])
    ref = evaluate_scores("frozen_logistic_reference", holdout["y"], s_ho_f,
                          model.threshold, holdout["campaign"],
                          B=args.bootstrap, seed=args.seed)
    ref["threshold_selection"] = ("FROZEN in model file (train/val Youden on "
                                  "dev; untouched here)")
    ref["fit_s"] = None
    ref["params"] = {"kind": "logistic_regression",
                     "training_note": model.training_note[:400]}
    ref["dev_youden_threshold_for_info"] = t1.youden_threshold(
        s_dev_f, dev["y"])
    rows.append(ref)

    fitted = train_baselines(dev["X"], dev["y"], holdout["X"], means, scales,
                             seed=args.seed, mlp_max_iter=args.mlp_max_iter)
    del dev["X"], holdout["X"]  # evaluation only needs scores + labels
    for name, (s_dev, s_ho, fit_s, params) in fitted.items():
        thr = t1.youden_threshold(s_dev, dev["y"])
        if thr is None:
            raise SystemExit(f"{name}: Youden undefined on dev "
                             "(single-class dev?)")
        row = evaluate_scores(name, holdout["y"], s_ho, thr,
                              holdout["campaign"], B=args.bootstrap,
                              seed=args.seed)
        row["fit_s"] = fit_s
        row["params"] = params
        rows.append(row)

    report = {
        "analysis": "baseline comparison on the locked CIC-IDS2017 split",
        "protocol": {
            "split": "dev=mon-thu, holdout=fri (identical to frozen eval)",
            "features": "same six frozen features, same order",
            "preprocessing": "frozen model means/scales reused for all "
                             "baselines (no re-fit)",
            "thresholds": "Youden-J on dev scores only for baselines; "
                          "frozen threshold for the reference row; holdout "
                          "labels never used for selection",
            "seed": args.seed,
            "post_hoc": True,
        },
        "environment": {
            "python": sys.version.split()[0],
            "sklearn": __import__("sklearn").__version__,
            "numpy": np.__version__,
        },
        "model_sha256": t1.sha256_file(args.model),
        "dev_sha256": t1.sha256_file(args.dev),
        "holdout_sha256": t1.sha256_file(args.holdout),
        "dev_n": int(dev["y"].size),
        "holdout_n": int(holdout["y"].size),
        "invalid_rows": {"dev": dev["n_invalid"],
                         "holdout": holdout["n_invalid"]},
        "results": rows,
        "caveats": [
            "Baselines are POST-HOC comparison models, not governance-"
            "frozen; nothing here is promoted.",
            "Full-dev Youden is a documented simplification vs the frozen "
            "protocol's train/val split (favors baselines slightly; never "
            "touches holdout).",
            "Single benchmark, schedule-derived labels; metrics are "
            "comparative evidence only.",
            "Bootstrap CIs quantify sampling variability on this holdout "
            "only.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Baseline Comparison — CIC-IDS2017 locked split\n",
          "Same six features, same dev/holdout split, dev-only thresholds.\n",
          "| model | threshold | ADR [95% CI] | FPR [95% CI] | F1 | DDoS ADR "
          "| fit s |",
          "|---|---:|---|---|---:|---:|---:|"]
    for row in rows:
        h = row["holdout"]
        adr_ci = h["bootstrap_95ci"]["adr"]
        fpr_ci = h["bootstrap_95ci"]["fpr"]
        adr_s = (f"{h['adr']:.4f} [{adr_ci['lo']:.4f}, {adr_ci['hi']:.4f}]"
                 if h["adr"] is not None and adr_ci else
                 f"{h['adr']}" if h["adr"] is not None else "n/a")
        fpr_s = (f"{h['fpr']:.4f} [{fpr_ci['lo']:.4f}, {fpr_ci['hi']:.4f}]"
                 if h["fpr"] is not None and fpr_ci else "n/a")
        dd = h["ddos_subset"]
        fit = row["fit_s"] if row["fit_s"] is not None else "—"
        dd_s = f"{dd['adr']:.4f}" if dd["adr"] is not None else "n/a"
        md.append(f"| {row['name']} | {row['threshold']:.6f} | {adr_s} | "
                  f"{fpr_s} | {h['f1']:.4f} | {dd_s} | {fit} |")
    md.append("\n## Protocol\n")
    for k, v in report["protocol"].items():
        md.append(f"- **{k}**: {v}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    for row in rows:
        h = row["holdout"]
        print(f"  {row['name']}: thr={row['threshold']:.6f} "
              f"ADR={h['adr']:.4f} FPR={h['fpr']:.4f} "
              f"DDoS_ADR={h['ddos_subset']['adr']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
