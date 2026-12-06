#!/usr/bin/env python3
"""Locked scoring path: evaluate a FROZEN logistic model on holdout data.

Rules:
- loads the model as-is: no training, no threshold selection
- optional expected model/dataset SHA-256 must match (fail closed)
- feature names/order validated against the model contract
- unscored records and undetected events reported explicitly
- missing denominators are JSON null (never 0)
- does NOT promote the model

    python scripts/locked_logistic_holdout.py \
        --model results/frozen_models/ddos_logistic.json \
        --data data/holdout/holdout.csv \
        --expected-model-sha256 <hex> \
        --expected-dataset-sha256 <hex> \
        --benign-exposure-hours 12.5 \
        --out results/holdout_report.json

Exit codes: 0 = report produced, 1 = hash/validation failure, 2 = usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.evaluate import evaluate_locked


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", type=Path, default=Path("results/frozen_models/ddos_logistic_cicids2017.json"))
    ap.add_argument("--data", type=Path, default=Path("data/real/cicids2017_holdout.csv"))
    ap.add_argument("--expected-model-sha256", default=None)
    ap.add_argument("--expected-dataset-sha256", default=None)
    ap.add_argument("--benign-exposure-hours", type=float, default=None)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    if not args.model.exists():
        print(json.dumps({"error": "model_not_found", "path": str(args.model)}))
        return 2
    if not args.data.exists():
        print(json.dumps({"error": "data_not_found", "path": str(args.data)}))
        return 2

    report = evaluate_locked(
        model_path=args.model,
        csv_path=args.data,
        expected_model_sha256=args.expected_model_sha256,
        expected_dataset_sha256=args.expected_dataset_sha256,
        benign_exposure_hours=args.benign_exposure_hours,
    )
    text = json.dumps(report, indent=2, sort_keys=True, allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)

    if "error" in report:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
