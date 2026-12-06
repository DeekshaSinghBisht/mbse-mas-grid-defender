#!/usr/bin/env python3
"""
Bootstrap 95% confidence intervals for QML vs classical results on
real CIC-IDS2017 data.

Reads prediction files produced by the evaluation pipeline and computes
bias-corrected percentile bootstrap CIs for ADR, FPR, F1.

Usage:
    python3 scripts/bootstrap_ci.py --predictions results/predictions.json \
        --n-bootstrap 10000 --seed 20261206 --out results/bootstrap_ci.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path
from typing import Any


def load_predictions(path: Path) -> list[dict[str, Any]]:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, dict) and "predictions" in data:
        return data["predictions"]
    if isinstance(data, list):
        return data
    raise SystemExit(f"Unexpected predictions format in {path}")


def confusion_matrix(
    decisions: list[bool], labels: list[int]
) -> dict[str, int]:
    tp = fp = fn = tn = 0
    for d, y in zip(decisions, labels):
        if d and y == 1:
            tp += 1
        elif d and y == 0:
            fp += 1
        elif not d and y == 1:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def metrics_from_cm(cm: dict[str, int]) -> dict[str, float]:
    tp, fp, fn, tn = cm["tp"], cm["fp"], cm["fn"], cm["tn"]
    adr = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) > 0 else 0.0
    acc = (tp + tn) / (tp + fp + fn + tn) if (tp + fp + fn + tn) > 0 else 0.0
    return {"adr": adr, "fpr": fpr, "f1": f1, "acc": acc}


def bootstrap_ci(
    decisions: list[bool],
    labels: list[int],
    n_bootstrap: int,
    seed: int,
    metric: str = "adr",
) -> dict[str, float]:
    rng = random.Random(seed)
    n = len(decisions)
    estimates: list[float] = []

    for _ in range(n_bootstrap):
        idx = [rng.randrange(n) for _ in range(n)]
        boot_decisions = [decisions[i] for i in idx]
        boot_labels = [labels[i] for i in idx]
        cm = confusion_matrix(boot_decisions, boot_labels)
        m = metrics_from_cm(cm)
        estimates.append(m[metric])

    estimates.sort()
    alpha = 0.05
    lo_idx = int(math.floor(alpha / 2 * n_bootstrap))
    hi_idx = int(math.ceil((1 - alpha / 2) * n_bootstrap)) - 1
    lo_idx = max(0, min(lo_idx, n_bootstrap - 1))
    hi_idx = max(0, min(hi_idx, n_bootstrap - 1))

    point = metrics_from_cm(confusion_matrix(decisions, labels))[metric]
    return {
        "point_estimate": point,
        "ci_lower": estimates[lo_idx],
        "ci_upper": estimates[hi_idx],
        "n_bootstrap": n_bootstrap,
        "metric": metric,
    }


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Bootstrap 95% CIs for detection metrics"
    )
    ap.add_argument(
        "--predictions",
        required=True,
        help="JSON file with 'predictions' list of {decision, label}",
    )
    ap.add_argument(
        "--n-bootstrap",
        type=int,
        default=10000,
        help="Number of bootstrap resamples",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=20261206,
        help="RNG seed for reproducibility",
    )
    ap.add_argument(
        "--out",
        required=True,
        help="Output JSON path",
    )
    args = ap.parse_args()

    preds = load_predictions(Path(args.predictions))
    decisions = [bool(p["decision"]) for p in preds]
    labels = [int(p["label"]) for p in preds]

    results: dict[str, Any] = {
        "n_samples": len(preds),
        "n_bootstrap": args.n_bootstrap,
        "seed": args.seed,
        "metrics": {},
    }

    for metric in ("adr", "fpr", "f1", "acc"):
        results["metrics"][metric] = bootstrap_ci(
            decisions, labels, args.n_bootstrap, args.seed, metric
        )

    cm = confusion_matrix(decisions, labels)
    results["confusion_matrix"] = cm
    results["point_metrics"] = metrics_from_cm(cm)

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    print(f"Bootstrap CI written to {out_path}")
    for metric, res in results["metrics"].items():
        print(
            f"  {metric.upper()}: {res['point_estimate']:.4f} "
            f"[{res['ci_lower']:.4f}, {res['ci_upper']:.4f}]"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
