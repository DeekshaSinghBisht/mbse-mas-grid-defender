#!/usr/bin/env python3
"""Locked evaluation of the QML VQC detector on REAL CIC-IDS2017 data.

Trains the QML detector on the CIC-IDS2017 dev environment (Mon-Thu),
freezes the threshold on the dev validation split, then evaluates on the
real holdout (Friday) with bootstrap 95% confidence intervals.

This addresses the "synthetic-only" gap for journal submission: QML metrics
on real traffic, not just synthetic fixtures. All metrics are tool-validation
on real benchmark data, not production ground truth.

NO quantum advantage is claimed. The QML detector is expected to underperform
or match classical baselines; the honest comparison is the contribution.

Usage:
  python scripts/evaluate_qml_real.py \\
      --dev data/real/cicids2017_dev \\
      --holdout data/real/cicids2017_holdout \\
      --manifest data/real/cicids2017_manifest.json \\
      --out results/qml_real_holdout

The dev/holdout CSVs are NOT shipped in the release ZIP (too large). Download
from https://huggingface.co/datasets/bvk/CICIDS-2017 per the manifest column
map, then run prepare_real_dataset.py to stage them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import numpy as np
import tier1_lib as t1

from detection.ddos_detector import decide as classical_decide
from detection.ddos_detector import score as classical_score
from detection.qml_detector import decide_qml, freeze_qml_model, score_qml


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def bootstrap_ci(y_true, y_pred, B=500, seed=20261204, metric="adr"):
    """Percentile bootstrap 95% CI for ADR/FPR/F1 on labeled scored rows."""
    y = np.asarray(y_true, dtype=np.int8)
    d = np.asarray(y_pred, dtype=np.int8)
    mask = (y != -1)  # -1 = unlabeled/unscored
    y = y[mask]
    d = d[mask]
    n = len(y)
    if n == 0:
        return None
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        yb = y[idx]
        db = d[idx]
        tp = int(np.sum((yb == 1) & (db == 1)))
        fp = int(np.sum((yb == 0) & (db == 1)))
        fn = int(np.sum((yb == 1) & (db == 0)))
        tn = int(np.sum((yb == 0) & (db == 0)))
        if metric == "adr":
            den = tp + fn
            vals.append(tp / den if den else 0.0)
        elif metric == "fpr":
            den = fp + tn
            vals.append(fp / den if den else 0.0)
        elif metric == "f1":
            prec = tp / (tp + fp) if (tp + fp) else 0.0
            rec = tp / (tp + fn) if (tp + fn) else 0.0
            vals.append(2 * prec * rec / (prec + rec) if (prec + rec) else 0.0)
    vals.sort()
    lo = vals[int(0.025 * B)]
    hi = vals[int(0.975 * B)]
    return {"mean": float(np.mean(vals)), "ci95": [float(lo), float(hi)], "n": n}


def load_real_csv(path: Path):
    """Load a staged real-data CSV (output of prepare_real_dataset.py)."""
    return t1.load_split(str(path))


def main() -> int:
    ap = argparse.ArgumentParser(description="QML evaluation on real CIC-IDS2017")
    ap.add_argument("--dev", required=True, help="staged dev CSV path")
    ap.add_argument("--holdout", required=True, help="staged holdout CSV path")
    ap.add_argument("--manifest", required=True, help="manifest JSON path")
    ap.add_argument("--out", required=True, help="output directory prefix")
    ap.add_argument("--n-layers", type=int, default=2)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--max-train-rows", type=int, default=200)
    ap.add_argument("--bootstrap", type=int, default=500)
    args = ap.parse_args()

    dev_path = Path(args.dev)
    hold_path = Path(args.holdout)
    manifest_path = Path(args.manifest)
    out_prefix = Path(args.out)

    if not dev_path.exists():
        print(f"REFUSE: dev CSV not found: {dev_path}", file=sys.stderr)
        print("  Run scripts/prepare_real_dataset.py first, or download CIC-IDS2017.",
              file=sys.stderr)
        return 3
    if not hold_path.exists():
        print(f"REFUSE: holdout CSV not found: {hold_path}", file=sys.stderr)
        return 3
    if not manifest_path.exists():
        print(f"REFUSE: manifest not found: {manifest_path}", file=sys.stderr)
        return 3

    manifest = json.loads(manifest_path.read_text())

    # ---- Load data ----
    dev = load_real_csv(dev_path)
    hold = load_real_csv(hold_path)

    X_dev = [list(r) for r in dev["X"]]
    y_dev = [int(v) for v in dev["y"]]
    X_hold = [list(r) for r in hold["X"]]
    y_hold = [int(v) for v in hold["y"]]

    n_dev_pos = sum(y_dev)
    n_hold_pos = sum(y_hold)
    print(f"Dev: {len(X_dev)} rows, {n_dev_pos} attacks")
    print(f"Holdout: {len(X_hold)} rows, {n_hold_pos} attacks")

    # ---- Train QML on dev (train/val split inside freeze_qml_model) ----
    t0 = time.time()
    model, metrics = freeze_qml_model(
        X_dev, y_dev,
        model_id="qml_cicids2017_real",
        training_note="REAL CIC-IDS2017 dev (Mon-Thu); tool-validation only",
        n_layers=args.n_layers,
        steps=args.steps,
        max_train_rows=args.max_train_rows,
    )
    train_time = time.time() - t0
    print(f"QML trained in {train_time:.1f}s: {metrics}")

    # ---- Save model ----
    model_dir = out_prefix.parent if out_prefix.suffix else out_prefix
    model_dir.mkdir(parents=True, exist_ok=True)
    model_path = out_prefix.with_suffix(".json") if out_prefix.suffix else out_prefix / "qml_model.json"
    model.save(model_path)
    print(f"Model saved: {model_path}")

    # ---- Score holdout ----
    scores = score_qml(model, X_hold)
    decisions = decide_qml(model, scores)

    # Map -1 for None (unscored)
    y_true = []
    y_pred = []
    for s, d, y in zip(scores, decisions, y_hold):
        if s is None:
            continue
        y_true.append(y)
        y_pred.append(1 if d else 0)

    # ---- Bootstrap CIs ----
    adr_ci = bootstrap_ci(y_true, y_pred, B=args.bootstrap, metric="adr")
    fpr_ci = bootstrap_ci(y_true, y_pred, B=args.bootstrap, metric="fpr")
    f1_ci = bootstrap_ci(y_true, y_pred, B=args.bootstrap, metric="f1")

    # ---- Classical baseline (logistic regression from train.py) ----
    from detection.train import freeze_logistic_model
    clf_model, clf_metrics = freeze_logistic_model(
        X_dev, y_dev,
        model_id="logistic_cicids2017_real",
        training_note="REAL CIC-IDS2017 dev; classical baseline",
        use_numpy=True,
    )
    clf_scores = classical_score(clf_model, X_hold)
    clf_decisions = classical_decide(clf_model, clf_scores)
    clf_y_true = []
    clf_y_pred = []
    for s, d, y in zip(clf_scores, clf_decisions, y_hold):
        if s is None:
            continue
        clf_y_true.append(y)
        clf_y_pred.append(1 if d else 0)

    clf_adr_ci = bootstrap_ci(clf_y_true, clf_y_pred, B=args.bootstrap, metric="adr")
    clf_fpr_ci = bootstrap_ci(clf_y_true, clf_y_pred, B=args.bootstrap, metric="fpr")
    clf_f1_ci = bootstrap_ci(clf_y_true, clf_y_pred, B=args.bootstrap, metric="f1")

    # ---- Assemble report ----
    report = {
        "evaluation": "qml_vs_classical_real_cicids2017",
        "manifest": {
            "dataset": manifest.get("dataset"),
            "source_url": manifest.get("source_url"),
            "split_rule": manifest.get("split_rule"),
        },
        "dev": {
            "path": str(dev_path),
            "sha256": sha256_file(dev_path),
            "n_rows": len(X_dev),
            "n_attacks": n_dev_pos,
        },
        "holdout": {
            "path": str(hold_path),
            "sha256": sha256_file(hold_path),
            "n_rows": len(X_hold),
            "n_attacks": n_hold_pos,
        },
        "qml": {
            "model_id": model.model_id,
            "model_path": str(model_path),
            "model_sha256": sha256_file(model_path),
            "n_layers": model.n_layers,
            "threshold": model.threshold,
            "train_time_s": train_time,
            "train_metrics": metrics,
            "adr": adr_ci,
            "fpr": fpr_ci,
            "f1": f1_ci,
            "n_scored": len(y_true),
        },
        "classical_logistic": {
            "model_id": clf_model.model_id,
            "threshold": clf_model.threshold,
            "adr": clf_adr_ci,
            "fpr": clf_fpr_ci,
            "f1": clf_f1_ci,
            "n_scored": len(clf_y_true),
        },
        "honest_claims": [
            "No quantum advantage claimed or implied.",
            "QML metrics are tool-validation on real benchmark data only.",
            "Classical logistic regression may match or exceed QML; that is an acceptable outcome.",
            "Bootstrap CIs quantify sampling variability on this holdout only.",
        ],
    }

    out_json = out_prefix.with_suffix(".json") if out_prefix.suffix else out_prefix / "qml_real_report.json"
    out_json.write_text(json.dumps(report, indent=2, sort_keys=True))
    print(f"Report saved: {out_json}")

    # ---- Markdown summary ----
    md = f"""# QML vs Classical on Real CIC-IDS2017 (Locked Evaluation)

## Data
- Dev (Mon-Thu): {len(X_dev)} rows, {n_dev_pos} attacks
- Holdout (Fri): {len(X_hold)} rows, {n_hold_pos} attacks
- Split: environment-level (no row-level random split)

## QML VQC ({args.n_layers} layers, {args.steps} steps)
- Train time: {train_time:.1f}s
- Threshold (Youden J, frozen on dev val): {model.threshold:.6f}
- ADR: {adr_ci['mean']:.4f} [95% CI {adr_ci['ci95'][0]:.4f}, {adr_ci['ci95'][1]:.4f}]
- FPR: {fpr_ci['mean']:.4f} [95% CI {fpr_ci['ci95'][0]:.4f}, {fpr_ci['ci95'][1]:.4f}]
- F1: {f1_ci['mean']:.4f} [95% CI {f1_ci['ci95'][0]:.4f}, {f1_ci['ci95'][1]:.4f}]
- Scored: {len(y_true)} rows

## Classical Logistic Regression Baseline
- Threshold: {clf_model.threshold:.6f}
- ADR: {clf_adr_ci['mean']:.4f} [95% CI {clf_adr_ci['ci95'][0]:.4f}, {clf_adr_ci['ci95'][1]:.4f}]
- FPR: {clf_fpr_ci['mean']:.4f} [95% CI {clf_fpr_ci['ci95'][0]:.4f}, {clf_fpr_ci['ci95'][1]:.4f}]
- F1: {clf_f1_ci['mean']:.4f} [95% CI {clf_f1_ci['ci95'][0]:.4f}, {clf_f1_ci['ci95'][1]:.4f}]
- Scored: {len(clf_y_true)} rows

## Honest Claims
- No quantum advantage claimed.
- QML may underperform classical; acceptable outcome.
- CIs quantify sampling variability on this holdout only.
"""
    out_md = out_prefix.with_suffix(".md") if out_prefix.suffix else out_prefix / "qml_real_report.md"
    out_md.write_text(md)
    print(f"Markdown saved: {out_md}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
