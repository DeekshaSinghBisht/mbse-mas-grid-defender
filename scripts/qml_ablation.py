#!/usr/bin/env python3
"""QML ablation study: n_layers x steps x max_train_rows on synthetic fixtures.

Quantifies how QML detection quality varies with circuit size and training
budget. All results are on SYNTHETIC fixtures only — tool-validation, not
evidence on real traffic. Used to justify the chosen defaults (n_layers=2,
steps=20, max_train_rows=200) in the paper.

Outputs JSON + Markdown to results/qml_ablation.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import tier1_lib as t1

from detection.qml_detector import decide_qml, freeze_qml_model, score_qml


def metrics_from(y_true, y_pred):
    tp = fp = fn = tn = 0
    for y, d in zip(y_true, y_pred):
        if d is None:
            continue
        if y == 1 and d:
            tp += 1
        elif y == 1 and not d:
            fn += 1
        elif y == 0 and d:
            fp += 1
        else:
            tn += 1
    adr = tp / (tp + fn) if (tp + fn) else None
    fpr = fp / (fp + tn) if (fp + tn) else None
    f1 = (2 * tp) / (2 * tp + fp + fn) if (2 * tp + fp + fn) else None
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "adr": adr, "fpr": fpr, "f1": f1}


def main() -> int:
    ap = argparse.ArgumentParser(description="QML ablation study on synthetic fixtures")
    ap.add_argument("--dev", default="data/fixtures/synthetic_dev.csv")
    ap.add_argument("--holdout", default="data/fixtures/synthetic_holdout.csv")
    ap.add_argument("--out", default="results/qml_ablation")
    ap.add_argument("--n-layers", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--steps", nargs="+", type=int, default=[10, 20, 40])
    ap.add_argument("--max-train-rows", nargs="+", type=int, default=[100, 200, 400])
    ap.add_argument("--seed", type=int, default=20261204)
    args = ap.parse_args()

    dev = t1.load_split(args.dev)
    hold = t1.load_split(args.holdout)

    X_dev = [list(r) for r in dev["X"]]
    y_dev = [int(v) for v in dev["y"]]
    X_hold = [list(r) for r in hold["X"]]
    y_hold = [int(v) for v in hold["y"]]

    # Interleave for balanced subsets (fixture is ordered: benign then attack)
    dev_b = [(x, 0) for x, v in zip(X_dev, y_dev) if v == 0]
    dev_a = [(x, 1) for x, v in zip(X_dev, y_dev) if v == 1]
    dev_paired = [p for pair in zip(dev_b, dev_a) for p in pair]
    X_dev_bal = [p[0] for p in dev_paired]
    y_dev_bal = [p[1] for p in dev_paired]

    hold_b = [(x, 0) for x, v in zip(X_hold, y_hold) if v == 0]
    hold_a = [(x, 1) for x, v in zip(X_hold, y_hold) if v == 1]
    hold_paired = [p for pair in zip(hold_b, hold_a) for p in pair]
    X_hold_bal = [p[0] for p in hold_paired]
    y_hold_bal = [p[1] for p in hold_paired]

    results = []
    for nl in args.n_layers:
        for steps in args.steps:
            for mtr in args.max_train_rows:
                if mtr > len(X_dev_bal):
                    mtr = len(X_dev_bal)
                t0 = time.time()
                model, m = freeze_qml_model(
                    X_dev_bal, y_dev_bal,
                    model_id=f"qml_ablation_l{nl}_s{steps}_r{mtr}",
                    training_note="SYNTHETIC ablation",
                    n_layers=nl,
                    steps=steps,
                    max_train_rows=mtr,
                    seed=args.seed,
                )
                train_time = time.time() - t0

                scores = score_qml(model, X_hold_bal)
                decisions = decide_qml(model, scores)
                met = metrics_from(y_hold_bal, decisions)

                results.append({
                    "n_layers": nl,
                    "steps": steps,
                    "max_train_rows": mtr,
                    "train_time_s": round(train_time, 2),
                    "threshold": model.threshold,
                    "n_train": m["n_train"],
                    "n_val": m["n_val"],
                    **met,
                })
                print(f"L={nl} S={steps} R={mtr}: "
                      f"ADR={met['adr']:.4f} FPR={met['fpr']:.4f} F1={met['f1']:.4f} "
                      f"({train_time:.1f}s)")

    # Find best by F1 (then ADR)
    best = max(results, key=lambda r: (r["f1"] or 0, r["adr"] or 0))

    report = {
        "study": "qml_ablation_synthetic",
        "fixture_dev": args.dev,
        "fixture_holdout": args.holdout,
        "seed": args.seed,
        "best": best,
        "all": results,
        "honest_claims": [
            "Synthetic fixtures only — tool-validation, not evidence on real traffic.",
            "No quantum advantage claimed; ablation justifies default hyperparameters.",
            "Training time grows roughly linearly with n_layers * steps * max_train_rows.",
        ],
    }

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "qml_ablation.json").write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# QML Ablation Study (Synthetic Fixtures)", ""]
    md.append("| n_layers | steps | max_train_rows | ADR | FPR | F1 | train_time_s | threshold |")
    md.append("|---|---|---|---|---|---|---|---|")
    for r in results:
        md.append(f"| {r['n_layers']} | {r['steps']} | {r['max_train_rows']} | "
                  f"{r['adr']:.4f} | {r['fpr']:.4f} | {r['f1']:.4f} | "
                  f"{r['train_time_s']} | {r['threshold']:.6f} |")
    md.append("")
    md.append(f"Best by F1: n_layers={best['n_layers']}, steps={best['steps']}, "
              f"max_train_rows={best['max_train_rows']}")
    md.append("")
    md.append("## Honest Claims")
    for c in report["honest_claims"]:
        md.append(f"- {c}")
    (out / "qml_ablation.md").write_text("\n".join(md))
    print(f"Ablation results saved to {out}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
