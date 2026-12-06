#!/usr/bin/env python3
"""Train + freeze the flow detector on the REAL dev split (curator step).

Protocol (docs/independent_holdout_protocol.md):
  - Reads ONLY the dev split (monday-thursday environments).
  - Validates every row fail-closed; invalid rows are counted and excluded.
  - Fits standardization on the train portion only; Youden-J threshold on
    the validation portion; then FREEZES weights + threshold in the model
    JSON with the dev-file SHA-256 recorded.
  - Never reads the holdout file.

Usage:
  python scripts/train_frozen_real.py \
      --dev data/real/cicids2017_dev.csv \
      --out results/frozen_models/ddos_logistic_cicids2017.json
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.evaluate import sha256_file
from detection.features import FEATURE_ORDER
from detection.train import freeze_logistic_model


def load_dev(path: Path):
    """Stream the dev CSV into numpy-ready arrays with fail-closed validation."""
    X, y = [], []
    n_raw = 0
    invalid: dict[str, int] = {}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise SystemExit("empty dev file")
        missing = [c for c in ("label",) + FEATURE_ORDER if c not in reader.fieldnames]
        if missing:
            raise SystemExit(f"missing columns: {missing}")
        for row in reader:
            n_raw += 1
            lab = str(row["label"]).strip()
            if lab not in ("0", "1"):
                invalid["bad_label"] = invalid.get("bad_label", 0) + 1
                continue
            vals = []
            bad = None
            for f in FEATURE_ORDER:
                try:
                    v = float(row[f])
                except (TypeError, ValueError):
                    bad = f"non_numeric:{f}"
                    break
                if v != v or v in (float("inf"), float("-inf")):
                    bad = f"non_finite:{f}"
                    break
                if v < 0:
                    bad = f"negative:{f}"
                    break
                vals.append(v)
            if bad:
                invalid[bad] = invalid.get(bad, 0) + 1
                continue
            X.append(vals)
            y.append(int(lab))
    return X, y, n_raw, invalid


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "frozen_logistic"))
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--lr", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()

    dev_path = Path(args.dev)
    t0 = time.time()
    dev_sha = sha256_file(dev_path)
    X, y, n_raw, invalid = load_dev(dev_path)
    n_pos = sum(y)
    n_neg = len(y) - n_pos
    print(f"dev rows raw={n_raw} valid={len(y)} invalid={sum(invalid.values())} "
          f"invalid_breakdown={invalid}")
    print(f"class balance: attack={n_pos} benign={n_neg}")
    if n_pos == 0 or n_neg == 0:
        print("REFUSE: dev split must contain both classes", file=sys.stderr)
        return 2

    note = (
        f"REAL dataset training: CIC-IDS2017 dev split "
        f"(monday-thursday environments), file sha256={dev_sha}. "
        f"Rows validated fail-closed (invalid excluded, counted: {invalid}). "
        f"Standardization fit on train portion only; Youden-J threshold on "
        f"validation portion; frozen at save. "
        f"NOT tuned on holdout (friday). Labels derive from the testbed "
        f"attack schedule (dataset authors), not production ground truth. "
        f"seed={args.seed} epochs={args.epochs} lr={args.lr}"
    )
    model, metrics = freeze_logistic_model(
        X, y,
        model_id="ddos-logistic-cicids2017-dev-v1",
        training_note=note,
        sha256_of_training_data=dev_sha,
        seed=args.seed,
        epochs=args.epochs,
        lr=args.lr,
        use_numpy=True,
    )
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    model.save(out)

    print(f"train/val: {metrics['n_train']}/{metrics['n_val']}")
    print(f"val threshold (Youden J, frozen): {metrics['val_threshold']:.6f}")
    print(f"val TPR={metrics['val_tpr']:.4f} FPR={metrics['val_fpr']:.4f} "
          f"tp={metrics['val_tp']} fp={metrics['val_fp']} "
          f"fn={metrics['val_fn']} tn={metrics['val_tn']}")
    print(f"weights: {[round(w, 4) for w in model.weights]} bias={model.bias:.4f}")
    print(f"wrote {out} sha256={sha256_file(out)}")
    print(f"wall_time_s={time.time() - t0:.1f}")
    print("NOTE: holdout NOT read by this script.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
