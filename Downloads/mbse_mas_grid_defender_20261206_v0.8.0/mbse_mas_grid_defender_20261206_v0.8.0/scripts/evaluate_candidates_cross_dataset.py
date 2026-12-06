#!/usr/bin/env python3
"""Candidate slate cross-dataset validation (I-019 re-entry condition 1).

Trains the registered candidate slate (RandomForest, MLP-32) on the
CIC-IDS2017 DEV split only — exact baseline hyperparameters and seed —
selects each threshold by Youden-J on dev scores (the registered
procedure from results/baseline_comparison), FREEZES both, and only
then scores CSE-CIC-IDS2018 with the same locked protocol as
evaluate_cross_dataset.py (identical feature mapping, validation,
label groups, Wilson CIs).

2018 is never used for training, calibration, threshold selection, or
model choice. All candidates are reported side by side with the
governed logistic reference — no promotion happens here (governance
act, docs/governance_memo_i019.md).

This executes ONE of the five re-entry conditions of the I-019 memo.
A candidate that transfers (or fails to) is EVIDENCE for the memo, not
a decision.

Usage:
  python scripts/evaluate_candidates_cross_dataset.py \
      --dev data/real/cicids2017_dev.csv \
      --raw-dir /home/user/realdata2018 \
      --reference results/cross_dataset_2018.json \
      --out results/candidate_cross_dataset
"""

from __future__ import annotations

import argparse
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
from scripts import tier1_lib as t1
from scripts.evaluate_cross_dataset import COLUMN_MAP_2018, label_group


def train_one(name, X, y, means, scales, seed, rf_est, mlp_max_iter):
    """Fit ONE candidate with the exact baseline hyperparameters."""
    import gc

    from sklearn.ensemble import RandomForestClassifier
    from sklearn.neural_network import MLPClassifier

    t0 = time.time()
    if name == "random_forest":
        model = RandomForestClassifier(n_estimators=rf_est,
                                       min_samples_leaf=2,
                                       max_features="sqrt",
                                       random_state=seed, n_jobs=-1)
        model.fit(X, y)
        entry = {
            "model": model, "kind": "raw",
            "fit_s": round(time.time() - t0, 1),
            "params": {"n_estimators": rf_est, "min_samples_leaf": 2,
                       "max_features": "sqrt", "random_state": seed},
        }
    elif name == "mlp_32":
        Z = (X - means) / scales
        gc.collect()
        model = MLPClassifier(hidden_layer_sizes=(32,), activation="relu",
                              solver="adam", batch_size=256,
                              max_iter=mlp_max_iter, early_stopping=True,
                              validation_fraction=0.1, n_iter_no_change=5,
                              random_state=seed)
        model.fit(Z, y)
        del Z
        gc.collect()
        entry = {
            "model": model, "kind": "standardized",
            "fit_s": round(time.time() - t0, 1),
            "params": {"hidden_layer_sizes": [32],
                       "max_iter": mlp_max_iter, "early_stopping": True,
                       "n_iter": int(model.n_iter_),
                       "random_state": seed},
        }
    else:
        raise ValueError(name)
    return entry


def scores_of(name, entry, X, means, scales):
    if entry["kind"] == "raw":
        return entry["model"].predict_proba(X)[:, 1]
    Z = (X - means) / scales
    return entry["model"].predict_proba(Z)[:, 1]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--raw-dir", default=str(Path.home() / "realdata2018"))
    ap.add_argument("--model", default=str(
        ROOT / "results/frozen_models/ddos_logistic_cicids2017.json"),
        help="frozen logistic (scaling source + governed reference row)")
    ap.add_argument("--reference", default=None,
                    help="results/cross_dataset_2018.json (logistic row)")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "candidate_cross_dataset"))
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--rf-estimators", type=int, default=200)
    ap.add_argument("--mlp-max-iter", type=int, default=60)
    ap.add_argument("--chunksize", type=int, default=100_000)
    ap.add_argument("--model-cache", default=None,
                    help="pickle path for fitted candidates "
                         "(avoids retraining after a crash)")
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    # free the ~200MB of Python-string environment/campaign lists —
    # not needed for training or thresholds (memory-tight sandbox)
    dev.pop("environment", None)
    dev.pop("campaign", None)
    print(f"dev: n={len(dev['y'])} invalid={dev.get('n_invalid', 0)}")

    # frozen logistic = scaling source + governed reference
    # (thresholds for candidates are selected on dev BEFORE any 2018 read)
    if args.reference and Path(args.reference).exists():
        json.loads(Path(args.reference).read_text())
    # scaling: reuse the frozen logistic's means/scales (as baselines did)
    model_path = Path(args.model)
    if not model_path.exists():
        print("REFUSE: frozen logistic model file missing", file=sys.stderr)
        return 2
    frozen = FrozenModel.load(model_path)
    frozen.validate()
    means = np.asarray(frozen.means, dtype=np.float64)
    scales = np.asarray(frozen.scales, dtype=np.float64)
    scales = np.where(scales == 0.0, 1.0, scales)

    import gc
    import pickle
    cache_path = Path(args.model_cache) if args.model_cache else None
    fitted, thresholds = {}, {}
    if cache_path and cache_path.exists():
        with open(cache_path, "rb") as fh:
            blob = pickle.load(fh)
        fitted, thresholds = blob["fitted"], blob["thresholds"]
        print(f"reused candidate models from {cache_path}: "
              f"{sorted(fitted)}")

    # train any missing candidate, freeze its Youden-on-dev threshold,
    # and checkpoint IMMEDIATELY (crash-resumable, no retraining)
    for name in ("random_forest", "mlp_32"):
        if name in fitted:
            continue
        entry = train_one(name, dev["X"], dev["y"], means, scales,
                          args.seed, args.rf_estimators,
                          args.mlp_max_iter)
        s_dev = scores_of(name, entry, dev["X"], means, scales)
        thr = t1.youden_threshold(s_dev, dev["y"])
        if thr is None:
            print(f"REFUSE: Youden undefined for {name}", file=sys.stderr)
            return 2
        del s_dev
        gc.collect()
        fitted[name] = entry
        thresholds[name] = float(thr)
        print(f"{name}: dev Youden threshold = {thresholds[name]:.6f} "
              f"(fit {entry['fit_s']}s)")
        if cache_path:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(cache_path, "wb") as fh:
                pickle.dump({"fitted": fitted, "thresholds": thresholds},
                            fh)
            print(f"checkpointed -> {cache_path}")

    # dev arrays no longer needed (thresholds frozen) — free memory now
    del dev
    gc.collect()

    # ---- score 2018 (locked; identical pipeline to evaluate_cross_dataset)
    files = sorted(Path(args.raw_dir).glob("*.csv"))
    if not files:
        print(f"REFUSE: no CSVs in {args.raw_dir}", file=sys.stderr)
        return 2
    agg = {n: {} for n in list(fitted) + ["frozen_logistic"]}
    provenance = []
    for path in files:
        cols = ["Label"] + [COLUMN_MAP_2018[f] for f in FEATURE_ORDER]
        hdr_drops = 0
        raw_rows = 0
        for chunk in pd.read_csv(path, usecols=cols,
                                 chunksize=args.chunksize,
                                 encoding="utf-8", low_memory=False):
            chunk.columns = [str(c).strip() for c in chunk.columns]
            raw_rows += len(chunk)
            hdr_mask = chunk["Label"].astype(str).str.strip() == "Label"
            hdr_drops += int(hdr_mask.sum())
            chunk = chunk[~hdr_mask]
            for c in cols[1:]:
                chunk[c] = pd.to_numeric(chunk[c], errors="coerce")
            feat = chunk[cols[1:]].to_numpy(dtype=np.float64)
            valid = np.isfinite(feat).all(axis=1)
            valid &= (feat >= 0).all(axis=1)
            if not valid.all():
                chunk = chunk[valid]
                feat = feat[valid]
            if len(chunk) == 0:
                continue
            labels = chunk["Label"].astype(str).str.strip()
            groups = labels.map(label_group).to_numpy()
            Xc = feat
            sc = {
                "frozen_logistic":
                    1.0 / (1.0 + np.exp(-(
                        ((Xc - means) / scales)
                        @ np.asarray(frozen.weights, dtype=np.float64)
                        + float(frozen.bias)))),
            }
            for name, entry in fitted.items():
                sc[name] = scores_of(name, entry, Xc, means, scales)
            for name, s in sc.items():
                a = agg[name]
                for g in ("BENIGN", "DDoS", "Botnet", "OOD_attack", "OTHER"):
                    m = groups == g
                    n_g = int(m.sum())
                    if n_g == 0:
                        continue
                    d = a.setdefault(g, {"n": 0, "flagged": 0})
                    d["n"] += n_g
                    thr = (frozen.threshold if name == "frozen_logistic"
                           else thresholds[name])
                    d["flagged"] += int((s[m] >= thr).sum())
        provenance.append({"file": path.name, "raw_rows": raw_rows,
                           "repeated_header_rows_dropped": hdr_drops})
        print(f"  scored {path.name} rows={raw_rows}")

    def cell(a, g):
        d = a.get(g, {"n": 0, "flagged": 0})
        if d["n"] == 0:
            return {"n": 0, "flagged": 0, "rate": None,
                    "wilson95": [None, None]}
        lo, hi = t1.wilson_ci(d["flagged"], d["n"])
        return {"n": d["n"], "flagged": d["flagged"],
                "rate": d["flagged"] / d["n"], "wilson95": [lo, hi]}

    metrics = {}
    for name in list(fitted) + ["frozen_logistic"]:
        thr = frozen.threshold if name == "frozen_logistic" else thresholds[name]
        metrics[name] = {
            "threshold": float(thr),
            "threshold_source": ("frozen model file" if name ==
                                 "frozen_logistic" else
                                 "Youden-J on 2017 dev scores (registered "
                                 "candidate procedure)"),
            "FPR_BENIGN": cell(agg[name], "BENIGN"),
            "ADR_DDoS": cell(agg[name], "DDoS"),
            "ADR_Botnet": cell(agg[name], "Botnet"),
            "rate_OOD_attack": cell(agg[name], "OOD_attack"),
            "rate_OTHER": cell(agg[name], "OTHER"),
        }

    # transfer delta vs in-benchmark (logistic) for context
    report = {
        "analysis": "I-019 re-entry condition 1: candidate slate "
                    "(RF, MLP-32) cross-dataset validation on "
                    "CSE-CIC-IDS2018 — EVIDENCE ONLY, no promotion",
        "protocol": {
            "training": "CIC-IDS2017 dev only; exact baseline "
                        "hyperparameters; seed fixed",
            "thresholds": "Youden-J on dev scores, frozen BEFORE any "
                          "2018 read",
            "selection": "NONE from 2018; every candidate reported",
            "pipeline": "identical to scripts/evaluate_cross_dataset.py "
                        "(feature map, validation, label groups)",
            "seed": args.seed,
            "fit": {n: {"params": e["params"], "fit_s": e["fit_s"]}
                    for n, e in fitted.items()},
        },
        "reference_logistic_from": args.reference,
        "provenance": {"source": "cse-cic-ids2018 (AWS open data) — see "
                                 "reference JSON for ETags/SHA-256",
                       "files": provenance},
        "metrics": metrics,
        "memo_condition": "I-019 (docs/governance_memo_i019.md) "
                          "condition: cross-dataset validation of the "
                          "candidate slate — this file records the "
                          "result; promotion still requires ALL memo "
                          "conditions + human sign-off",
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Candidate slate cross-dataset validation (I-019 condition 1)\n",
          "> RF + MLP trained on 2017 dev only, Youden thresholds frozen "
          "on dev, then scored on CSE-CIC-IDS2018. **Evidence for the "
          "governance memo — no promotion.**\n",
          "| model | thr | FPR (Benign) | ADR (DDoS) | ADR (Bot) |",
          "|---|---:|---:|---:|---:|"]

    def fmt(d):
        if d["n"] == 0:
            return "n=0"
        return (f"{d['rate']:.4f} [{d['wilson95'][0]:.4f}, "
                f"{d['wilson95'][1]:.4f}] (n={d['n']:,})")

    for name, m in metrics.items():
        md.append(f"| {name} | {m['threshold']:.6f} | "
                  f"{fmt(m['FPR_BENIGN'])} | {fmt(m['ADR_DDoS'])} | "
                  f"{fmt(m['ADR_Botnet'])} |")
    md.append("\n## Caveats\n")
    md.append("- Trained on 2017 dev only; 2018 never used for training, "
              "calibration, thresholding, or selection.")
    md.append("- The frozen logistic row is the GOVERNED reference at its "
              "frozen threshold (not re-tuned).")
    md.append("- Candidates remain UNPROMOTED: all I-019 memo conditions "
              "+ human sign-off required.")
    md.append("- 2018 data-quality caveats (Excel truncation, no "
              "PortScan) apply as in the reference report.")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    for name, m in metrics.items():
        print(f"  {name}: FPR={m['FPR_BENIGN']['rate']} "
              f"ADR_ddos={m['ADR_DDoS']['rate']} "
              f"ADR_bot={m['ADR_Botnet']['rate']}")
    print(f"  wall={report['wall_time_s']}s")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        raise SystemExit(1) from None
