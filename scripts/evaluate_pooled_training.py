#!/usr/bin/env python3
"""Pooled cross-year training experiment (candidate direction for I-019).

QUESTION: the frozen 2017 model fails to transfer to 2018 (C28), and
the 2017-trained candidate slate fails too (C33). Does POOLED training
(2017 + 2018) with the SAME recipe restore detection on 2018?

PROTOCOL (locked, honest):
- Test set: ONE 2018 file never used for training or thresholding —
  Wednesday-21-02-2018 (DDoS-rich: HOIC + LOIC-UDP + benign).
- Training sets:
    * pooled   = CIC-IDS2017 dev + the OTHER 8 files of CSE-CIC-IDS2018
    * 2018-only = those 8 files (ablation: does 2017 help or hurt?)
    * frozen-logistic = the GOVERNED 2017 model at its frozen
      threshold (reference row; transfer setting).
- Recipe = freeze_logistic_model's recipe, re-expressed with numpy
  in-place ops for memory safety at 7M rows: seeded 80/20 train/val
  split (same seed logic), standardization fit on train only,
  full-batch L2 logistic GD (lr=0.5, epochs=300, l2=1e-3,
  deterministic), threshold = Youden J on the VALIDATION split.
  Same math as detection/train.py (fit_logistic_numpy = production
  path).
- Retention check: the pooled model is ALSO scored on the CIC-IDS2017
  holdout (reporting only).
- IN-DOMAIN evaluation of a retrained candidate — NOT a transfer
  claim, NOT a promotion. Candidates stay unpromoted
  (governance_memo_i019.md).

MEMORY PLAN (sandbox ~1.1 GB): train 2018-only first (2017 not yet
loaded), free its copies, then stack pooled, free sources, split, fit.
Peak ≈ 960 MB.

Usage:
  python scripts/evaluate_pooled_training.py \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --raw-dir /home/user/realdata2018 \
      --test-file Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv \
      --out results/pooled_training
"""

from __future__ import annotations

import argparse
import gc
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from detection.ddos_detector import FrozenModel
from detection.features import FEATURE_ORDER
from detection.train import _youden_threshold
from scripts import tier1_lib as t1
from scripts.evaluate_cross_dataset import COLUMN_MAP_2018, label_group

FEATS = list(COLUMN_MAP_2018)  # == FEATURE_ORDER


def sigmoid_z(z: np.ndarray) -> np.ndarray:
    return np.where(z >= 0, 1.0 / (1.0 + np.exp(-np.abs(z))),
                    np.exp(-np.abs(z)) / (1.0 + np.exp(-np.abs(z))))


def split_indices(n: int, seed: int):
    """freeze_logistic_model's split: seeded permutation, first 20% val."""
    rng = np.random.RandomState(seed)
    idx = rng.permutation(n)
    n_val = int(n * 0.2)
    return idx[n_val:], idx[:n_val]  # (train, val)


def count_valid(path: Path, chunksize: int) -> int:
    cols = ["Label"] + [COLUMN_MAP_2018[f] for f in FEATURE_ORDER]
    n_ok = 0
    for chunk in pd.read_csv(path, usecols=cols, chunksize=chunksize,
                             encoding="utf-8", low_memory=False):
        chunk.columns = [str(c).strip() for c in chunk.columns]
        chunk = chunk[chunk["Label"].astype(str).str.strip() != "Label"]
        for c in cols[1:]:
            chunk[c] = pd.to_numeric(chunk[c], errors="coerce")
        feat = chunk[cols[1:]].to_numpy(dtype=np.float64)
        valid = np.isfinite(feat).all(axis=1)
        valid &= (feat >= 0).all(axis=1)
        n_ok += int(valid.sum())
    return n_ok


def fill_Xy(path: Path, X: np.ndarray, y: np.ndarray, chunksize: int
            ) -> None:
    """Fill preallocated arrays; y=1 iff label != Benign (2018)."""
    cols = ["Label"] + [COLUMN_MAP_2018[f] for f in FEATURE_ORDER]
    i = 0
    for chunk in pd.read_csv(path, usecols=cols, chunksize=chunksize,
                             encoding="utf-8", low_memory=False):
        chunk.columns = [str(c).strip() for c in chunk.columns]
        chunk = chunk[chunk["Label"].astype(str).str.strip() != "Label"]
        for c in cols[1:]:
            chunk[c] = pd.to_numeric(chunk[c], errors="coerce")
        feat = chunk[cols[1:]].to_numpy(dtype=np.float64)
        valid = np.isfinite(feat).all(axis=1)
        valid &= (feat >= 0).all(axis=1)
        feat = feat[valid]
        labs = chunk["Label"].astype(str).str.strip().to_numpy()[valid]
        n = len(feat)
        X[i:i + n] = feat
        y[i:i + n] = (labs != "Benign").astype(np.int8)
        i += n
    assert i == len(X), f"fill mismatch {i} != {len(X)}"


def fit_recipe(Xtr: np.ndarray, ytr: np.ndarray, Xval: np.ndarray,
               yval: np.ndarray, epochs: int, seed: int) -> dict:
    """freeze_logistic_model recipe on prepared arrays (in-place std)."""
    means = Xtr.mean(axis=0)
    scales = Xtr.std(axis=0)
    scales = np.where(scales > 1e-12, scales, 1.0)
    Xtr -= means
    Xtr /= scales
    Xval -= means
    Xval /= scales
    w = np.zeros(Xtr.shape[1], dtype=np.float64)
    b = 0.0
    n_t = len(Xtr)
    for _ in range(epochs):
        z = b + Xtr @ w
        p = sigmoid_z(z)
        err = p - ytr
        gw = (Xtr.T @ err) / n_t + 1e-3 * w
        gb = float(err.mean())
        w -= 0.5 * gw
        b -= 0.5 * gb
    scores = sigmoid_z(b + Xval @ w)
    thr = float(_youden_threshold(scores.tolist(), yval.tolist()))
    pred = (scores >= thr).astype(np.int8)
    tp = int(np.sum((yval == 1) & (pred == 1)))
    fp = int(np.sum((yval == 0) & (pred == 1)))
    fn = int(np.sum((yval == 1) & (pred == 0)))
    tn = int(np.sum((yval == 0) & (pred == 0)))
    return {
        "weights": [float(v) for v in w], "bias": float(b),
        "means": [float(v) for v in means],
        "scales": [float(v) for v in scales],
        "threshold": thr,
        "val_metrics": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "epochs": epochs, "l2": 1e-3, "lr": 0.5, "val_fraction": 0.2,
        "seed": seed,
    }


def score(X: np.ndarray, m: dict) -> np.ndarray:
    w = np.asarray(m["weights"])
    means = np.asarray(m["means"])
    scales = np.asarray(m["scales"])
    return sigmoid_z(m["bias"] + (X - means) / scales @ w)


def wilson(k: int, n: int) -> dict:
    if n == 0:
        return {"n": 0, "flagged": 0, "rate": None,
                "wilson95": [None, None]}
    lo, hi = t1.wilson_ci(k, n)
    return {"n": n, "flagged": k, "rate": k / n, "wilson95": [lo, hi]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--raw-dir", default=str(Path.home() / "realdata2018"))
    ap.add_argument("--test-file", default=str(Path.home() / "realdata2018" / "Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv"))
    ap.add_argument("--model", default=str(
        ROOT / "results/frozen_models/ddos_logistic_cicids2017.json"))
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "pooled_training"))
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--epochs", type=int, default=300)
    ap.add_argument("--chunksize", type=int, default=100_000)
    args = ap.parse_args()

    t0 = time.time()
    raw_dir = Path(args.raw_dir)
    files = sorted(p for p in raw_dir.glob("*.csv")
                   if p.name != args.test_file)
    test_path = raw_dir / args.test_file
    if not test_path.exists() or not files:
        print("REFUSE: missing test file or train files", file=sys.stderr)
        return 2

    # ---- 2018 train files (two-pass: count then fill)
    counts = [count_valid(p, args.chunksize) for p in files]
    for p, c in zip(files, counts):
        print(f"  count {p.name}: {c}")
    n18 = int(sum(counts))
    X18 = np.empty((n18, len(FEATURE_ORDER)), dtype=np.float64)
    y18 = np.empty(n18, dtype=np.int8)
    off = 0
    for p, c in zip(files, counts):
        fill_Xy(p, X18[off:off + c], y18[off:off + c], args.chunksize)
        off += c
    print(f"2018 train: {n18} rows")

    # ---- 2018-ONLY model FIRST (2017 not loaded yet: memory plan)
    tr18, val18 = split_indices(n18, args.seed)
    Xtr18, ytr18 = X18[tr18], y18[tr18]
    Xval18, yval18 = X18[val18], y18[val18]
    del tr18, val18
    gc.collect()
    print("training 2018-only ...")
    only18 = fit_recipe(Xtr18, ytr18, Xval18, yval18, args.epochs,
                        args.seed)
    del Xtr18, ytr18, Xval18, yval18
    gc.collect()
    print(f"  2018-only thr={only18['threshold']:.6f} "
          f"val={only18['val_metrics']}")

    # ---- test file (never trained on)
    ntest = count_valid(test_path, args.chunksize)
    Xt = np.empty((ntest, len(FEATURE_ORDER)), dtype=np.float64)
    yt = np.empty(ntest, dtype=np.int8)
    fill_Xy(test_path, Xt, yt, args.chunksize)
    print(f"test file {args.test_file}: {ntest} rows")
    ["Label"] + [COLUMN_MAP_2018[f] for f in FEATURE_ORDER]
    labs = []
    for chunk in pd.read_csv(test_path, usecols=["Label"],
                             chunksize=args.chunksize,
                             encoding="utf-8", low_memory=False):
        c = chunk["Label"].astype(str).str.strip()
        labs.extend(c[c != "Label"].tolist())
    if len(labs) != ntest:
        print(f"REFUSE: label count {len(labs)} != valid {ntest}",
              file=sys.stderr)
        return 2
    groups_test = np.array([label_group(lab) for lab in labs])
    del labs, yt
    gc.collect()

    # ---- load 2017 dev, stack pooled, free sources, split, fit
    dev = t1.load_split(args.dev)
    dev.pop("environment", None)
    dev.pop("campaign", None)
    X2017 = np.asarray(dev["X"], dtype=np.float64)
    y2017 = np.asarray(dev["y"], dtype=np.int8)
    n17 = len(y2017)
    del dev
    gc.collect()
    print(f"2017 dev: {n17} rows")

    Xp = np.empty((n17 + n18, len(FEATURE_ORDER)), dtype=np.float64)
    Xp[:n17] = X2017
    Xp[n17:] = X18
    yp = np.concatenate([y2017, y18])
    del X2017, y2017, X18, y18
    gc.collect()

    trp, valp = split_indices(len(yp), args.seed)
    Xtr, ytr = Xp[trp], yp[trp]
    Xval, yval = Xp[valp], yp[valp]
    del Xp, yp, trp, valp
    gc.collect()
    print("training pooled (2017+2018) ...")
    pooled = fit_recipe(Xtr, ytr, Xval, yval, args.epochs, args.seed)
    del Xtr, ytr, Xval, yval
    gc.collect()
    print(f"  pooled thr={pooled['threshold']:.6f} "
          f"val={pooled['val_metrics']}")

    # ---- frozen reference model
    frozen = FrozenModel.load(Path(args.model))
    frozen.validate()
    ref = {"weights": list(frozen.weights), "bias": float(frozen.bias),
           "means": list(frozen.means), "scales": list(frozen.scales),
           "threshold": float(frozen.threshold)}

    # ---- score held-out test file (explicit args: no closure capture, so
    # `del Xt` below actually releases the test matrix before reporting)
    def eval_test(m, X, groups):
        s = score(X, m)
        pred = (s >= m["threshold"]).astype(np.int8)
        out = {}
        for g in ("BENIGN", "DDoS", "Botnet", "OOD_attack", "OTHER"):
            mask = groups == g
            n_g = int(mask.sum())
            if n_g:
                out[g] = wilson(int(pred[mask].sum()), n_g)
        return out

    results = {
        "frozen_transfer_reference": eval_test(ref, Xt, groups_test),
        "pooled_2017_2018": eval_test(pooled, Xt, groups_test),
        "2018_only": eval_test(only18, Xt, groups_test),
    }
    del Xt
    gc.collect()

    # ---- retention: pooled model on 2017 holdout (reporting only)
    ho = t1.load_split(args.holdout)
    ho.pop("environment", None)
    ho.pop("campaign", None)
    Xho = np.asarray(ho["X"], dtype=np.float64)
    yho = np.asarray(ho["y"], dtype=np.int8)
    del ho
    gc.collect()
    s_ho = score(Xho, pooled)
    pred_ho = (s_ho >= pooled["threshold"]).astype(np.int8)
    retention = {
        "ADR": wilson(int(pred_ho[yho == 1].sum()), int((yho == 1).sum())),
        "FPR": wilson(int(pred_ho[yho == 0].sum()), int((yho == 0).sum())),
        "note": "pooled model scored on 2017 holdout (reporting only)",
    }
    del Xho, yho, s_ho, pred_ho
    gc.collect()

    # ---- save candidate models (UNPROMOTED)
    out_dir = Path(args.out)
    json_path = out_dir if out_dir.suffix == ".json" else \
        Path(str(out_dir) + ".json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    saved = {}
    for name, m in (("pooled_2017_2018", pooled), ("2018_only", only18)):
        p = json_path.parent / f"candidate_{name}_logistic.json"
        m2 = FrozenModel(
            model_id=f"candidate-{name}-logistic",
            kind="logistic_regression",
            feature_order=tuple(FEATURE_ORDER),
            means=tuple(m["means"]), scales=tuple(m["scales"]),
            threshold=m["threshold"],
            weights=tuple(m["weights"]), bias=m["bias"],
            training_note=(
                "CANDIDATE — NOT PROMOTED. Pooled cross-year training "
                "experiment (I-019 direction); recipe identical to "
                "freeze_logistic_model; test day never seen."),
            sha256_of_training_data="",
        )
        m2.validate()
        m2.save(p)
        saved[name] = str(p)

    report = {
        "analysis": "pooled cross-year training (candidate direction "
                    "for I-019) — IN-DOMAIN 2018 day-holdout, not a "
                    "transfer claim, not a promotion",
        "protocol": {
            "test_file": args.test_file,
            "test_used_for": "evaluation ONLY (never training, "
                             "calibration, or thresholding)",
            "train_pooled": "CIC-IDS2017 dev + 8 remaining 2018 files",
            "train_2018_only": "8 remaining 2018 files (ablation)",
            "recipe": "freeze_logistic_model recipe (seeded 80/20, "
                      "train-only standardization, full-batch L2 GD "
                      "lr=0.5 epochs=300 l2=1e-3, Youden on val)",
            "seed": args.seed, "epochs": args.epochs,
            "selection": "NONE from the test file",
        },
        "rows": {"n_2017_dev": n17, "n_2018_train": int(n18),
                 "n_test": int(ntest)},
        "test_results": results,
        "retention_2017_holdout_pooled": retention,
        "candidate_models_saved": saved,
        "validation_metrics": {"pooled": pooled["val_metrics"],
                               "2018_only": only18["val_metrics"]},
        "caveats": [
            "IN-DOMAIN result: the test day shares the capture "
            "pipeline with training days — this does NOT contradict "
            "the transfer failure (C28/C33); it quantifies what "
            "in-domain retraining buys.",
            "Single test day (Wednesday-21-02): DDoS-rich but no "
            "Bot/PortScan; Excel-truncation caveats apply.",
            "Candidates are UNPROMOTED: I-019 memo conditions + "
            "human sign-off required; 2017 holdout retention reported "
            "honestly alongside.",
            "2018 labels used as published (verbatim); invalid rows "
            "dropped and counted by the shared validation rules.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Pooled cross-year training (candidate direction, I-019)\n",
          f"> Test day **never seen in training**: `{args.test_file}`. "
          f"IN-DOMAIN evaluation, NOT transfer, NOT promotion.\n",
          "| model | thr | FPR (Benign) | ADR (DDoS) |",
          "|---|---:|---:|---:|"]

    def fmt(d):
        if not d or d["n"] == 0:
            return "n=0"
        return (f"{d['rate']:.4f} [{d['wilson95'][0]:.4f}, "
                f"{d['wilson95'][1]:.4f}] (n={d['n']:,})")

    for key, label, m in (
            ("frozen_transfer_reference", "frozen 2017 (transfer)",
             ref),
            ("pooled_2017_2018", "pooled 2017+2018", pooled),
            ("2018_only", "2018-only", only18)):
        r = results[key]
        md.append(f"| {label} | {m['threshold']:.6f} | "
                  f"{fmt(r.get('BENIGN'))} | {fmt(r.get('DDoS'))} |")
    md.append(f"\nRetention — pooled model on 2017 holdout: "
              f"ADR {fmt(retention['ADR'])}, FPR {fmt(retention['FPR'])}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    for k, r in results.items():
        b, d = r.get("BENIGN", {}), r.get("DDoS", {})
        print(f"  {k}: FPR={b.get('rate')} ADR_ddos={d.get('rate')}")
    print(f"  retention pooled@2017holdout: "
          f"ADR={retention['ADR']['rate']} FPR={retention['FPR']['rate']}")
    print(f"  wall={report['wall_time_s']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
