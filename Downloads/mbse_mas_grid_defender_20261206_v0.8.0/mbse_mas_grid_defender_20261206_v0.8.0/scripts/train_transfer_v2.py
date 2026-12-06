#!/usr/bin/env python3
"""Transfer-v2 retraining campaign (I-015 §5b) — LODO CV, freeze, single 2018 read.

PROTOCOL: docs/transfer_v2_protocol.md — pre-registered; this script
enforces its data discipline (eval2018 refuses without a freeze
artifact; no 2018 value ever influences fitting or selection).

Modes:
  cv        leave-one-day-out on 2017 dev for candidates T1..T4,
            apply the pre-registered selection rule, final-fit + FREEZE
            all four candidates.
  eval2018  single read of the locked 2018 test; score every frozen
            candidate at its FROZEN threshold (+ AUC reporting only);
            promotion: not_performed (proposal at most).

Memory plan (sandbox ~1.98 GB): dev loaded once as float32; CV fits
one candidate at a time; final fits sequential; eval2018 allocates the
test matrix once. Keep RSS < ~1.2 GB.
"""
from __future__ import annotations

import argparse
import gc
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from detection.features import FEATURE_ORDER  # noqa: E402
from detection.train import _youden_threshold, fit_logistic_numpy  # noqa: E402
from scripts.evaluate_cross_dataset import label_group  # noqa: E402
from scripts.evaluate_pooled_training import count_valid, fill_Xy  # noqa: E402

SEED = 20261204
DEV = ROOT / "data/real/cicids2017_dev.csv"
FREEZE = ROOT / "results/frozen_models/transfer_v2_candidates.json"
CV_PREFIX = ROOT / "results/transfer_v2_cv"
EVAL_PREFIX = ROOT / "results/transfer_v2_2018"
CV_SUBSAMPLE = 400_000          # protocol §3
N_KNOTS = 1025                  # protocol §2 (1025 = 1024 intervals)
RF_KW = dict(n_estimators=200, min_samples_leaf=2, max_features="sqrt",
             random_state=SEED, n_jobs=-1)
# Final fits run with n_jobs=1: parallel joblib workers on1.24M rows
# OOM-killed this sandbox (peak >1.98 GB). Scheduling is not part of
# the pre-registered recipe (n/leaf/features/seed unchanged).
RF_KW_FINAL = dict(RF_KW, n_jobs=1)
LOGI_KW = dict(lr=0.5, epochs=300, l2=1e-3)
CANDIDATES = ("T1_logistic_raw", "T2_logistic_v2",
              "T3_rf_v2", "T4_rf_quantile_v2")
PROMOTION_NOTES = ("promotion: not_performed — proposal only; "
                   "owner signature required (I-015 §5b / I-019)")


# ---------------------------------------------------------------- features

def transform_v2(X: np.ndarray) -> np.ndarray:
    """Fixed deterministic transform (protocol §2):8 dims from raw6."""
    fd, fwd, bwd, pks, plm, syn = (X[:, 0], X[:, 1], X[:, 2],
                                   X[:, 3], X[:, 4], X[:, 5])
    out = np.empty((X.shape[0], 8), dtype=np.float64)
    out[:, 0] = np.log1p(np.maximum(fd, 0.0))
    out[:, 1] = np.log1p(np.maximum(fwd, 0.0))
    out[:, 2] = np.log1p(np.maximum(bwd, 0.0))
    out[:, 3] = np.log1p(np.maximum(pks, 0.0))
    out[:, 4] = np.log1p(np.maximum(plm, 0.0))
    out[:, 5] = syn
    out[:, 6] = np.log1p(np.maximum(bwd, 0.0) / (np.maximum(fwd, 0.0) + 1.0))
    out[:, 7] = np.log1p(np.maximum(fwd, 0.0) / (np.maximum(bwd, 0.0) + 1.0))
    return out


def fit_knots(X: np.ndarray) -> dict:
    """Per-feature quantile knots on TRAIN only (protocol §2)."""
    q = np.linspace(0.0, 1.0, N_KNOTS)
    return {"q": q.tolist(),
            "vals": np.quantile(X, q, axis=0).tolist()}


def apply_knots(X: np.ndarray, knots: dict) -> np.ndarray:
    """Piecewise-linear quantile map -> normal scores (clipped tails)."""
    from scipy.stats import norm
    q = np.asarray(knots["q"], dtype=np.float64)
    vals = np.asarray(knots["vals"], dtype=np.float64)  # (1025, d)
    out = np.empty(X.shape, dtype=np.float64)
    n_ref = None
    for j in range(X.shape[1]):
        xp, idx = np.unique(vals[:, j], return_index=True)
        fp = q[idx]
        if len(xp) < 2:
            out[:, j] = 0.0
            continue
        u = np.interp(X[:, j], xp, fp)
        if n_ref is None:
            n_ref = max(len(xp), 2)
        eps = 0.5 / max(N_KNOTS, 2)
        out[:, j] = norm.ppf(np.clip(u, eps, 1.0 - eps))
    return out


def standardize_fit(X: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    mu = X.mean(axis=0)
    sd = X.std(axis=0)
    sd[sd < 1e-12] = 1.0
    return mu, sd


def build_features(X_raw: np.ndarray, cand: str,
                   knots: dict | None = None,
                   mu: np.ndarray | None = None,
                   sd: np.ndarray | None = None) -> np.ndarray:
    """Feature pipeline for a candidate; fitted params passed in."""
    if cand == "T1_logistic_raw":
        X = X_raw.astype(np.float64, copy=True)
    elif cand == "T2_logistic_v2":
        X = transform_v2(X_raw)
    elif cand == "T3_rf_v2":
        X = transform_v2(X_raw)
    elif cand == "T4_rf_quantile_v2":
        if knots is None:
            raise ValueError("T4 requires quantile knots")
        X = apply_knots(transform_v2(X_raw), knots)
    else:
        raise ValueError(cand)
    if mu is not None and sd is not None:
        X = (X - mu) / sd
    return X


def needs_standardization(cand: str) -> bool:
    return cand.startswith("T1") or cand.startswith("T2")


def make_model(cand: str, final: bool = False):
    if cand.startswith("T1") or cand.startswith("T2"):
        return ("logistic", None)
    from sklearn.ensemble import RandomForestClassifier
    kw = RF_KW_FINAL if final else RF_KW
    return ("rf", RandomForestClassifier(**kw))


def fit_model(kind: str, model, X, y):
    if kind == "logistic":
        w, b = fit_logistic_numpy(X, y, **LOGI_KW)
        return {"w": w, "b": b}
    model.fit(X, y)
    return model


def scores_of(kind: str, fitted, X) -> np.ndarray:
    if kind == "logistic":
        z = X @ np.asarray(fitted["w"]) + fitted["b"]
        return 1.0 / (1.0 + np.exp(-z))
    return fitted.predict_proba(X)[:, 1]


# ---------------------------------------------------------------- metrics

def rates(y: np.ndarray, pred: np.ndarray) -> dict:
    y = y.astype(np.int64)
    tp = int(((pred == 1) & (y == 1)).sum())
    fp = int(((pred == 1) & (y == 0)).sum())
    fn = int(((pred == 0) & (y == 1)).sum())
    tn = int(((pred == 0) & (y == 0)).sum())
    adr = tp / (tp + fn) if (tp + fn) else float("nan")
    fpr = fp / (fp + tn) if (fp + tn) else float("nan")
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "adr": adr, "fpr": fpr,
            "youden": (adr - fpr) if (tp + fn) and (fp + tn) else float("nan")}


def wilson(k: int, n: int) -> dict:
    if n == 0:
        return {"lo": float("nan"), "hi": float("nan")}
    z = 1.959963984540054
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return {"lo": (c - r) / d, "hi": (c + r) / d}


# ---------------------------------------------------------------- loading

def load_dev() -> pd.DataFrame:
    cols = ["label", "environment"] + list(FEATURE_ORDER)
    df = pd.read_csv(DEV, usecols=cols,
                     dtype={c: "float32" for c in FEATURE_ORDER})
    df["label"] = df["label"].astype(np.int8)
    df["environment"] = df["environment"].astype(str)
    return df


def split_train_val(n: int, seed: int):
    rng = np.random.RandomState(seed)
    idx = rng.permutation(n)
    n_val = int(n * 0.2)
    return idx[n_val:], idx[:n_val]


# ---------------------------------------------------------------- cv mode

def cmd_cv(_args) -> int:
    t0 = time.time()
    df = load_dev()
    envs = sorted(df["environment"].unique())
    y_all = df["label"].to_numpy()
    Xraw_all = df[list(FEATURE_ORDER)].to_numpy(dtype=np.float64)
    env_all = df["environment"].to_numpy()
    del df
    gc.collect()
    print(f"dev rows={len(y_all)} days={envs} "
          f"pos={int(y_all.sum())} neg={int((y_all == 0).sum())}")

    cv_table: dict[str, list[dict]] = {c: [] for c in CANDIDATES}
    for fold, held in enumerate(envs):
        tr_mask = env_all != held
        va_mask = ~tr_mask
        Xtr_full, ytr_full = Xraw_all[tr_mask], y_all[tr_mask]
        Xte, yte = Xraw_all[va_mask], y_all[va_mask]
        rng = np.random.RandomState(SEED + fold)
        tr_idx, va_idx = split_train_val(len(ytr_full), SEED + fold)
        # subsample TRAIN portion only (protocol §3), same for all cands
        if len(tr_idx) > CV_SUBSAMPLE:
            tr_idx = rng.choice(tr_idx, CV_SUBSAMPLE, replace=False)
        Xfit, yfit = Xtr_full[tr_idx], ytr_full[tr_idx]
        Xval, yval = Xtr_full[va_idx], ytr_full[va_idx]
        print(f"fold {held}: fit={len(yfit)} val={len(yval)} "
              f"heldout={len(yte)} pos_held={int(yte.sum())}")
        for cand in CANDIDATES:
            tt = time.time()
            knots = None
            if cand == "T4_rf_quantile_v2":
                knots = fit_knots(build_features(Xfit, "T3_rf_v2"))
            mu = sd = None
            if needs_standardization(cand):
                Xf0 = build_features(Xfit, cand, knots)
                mu, sd = standardize_fit(Xf0)
            Xf = build_features(Xfit, cand, knots, mu, sd)
            Xv = build_features(Xval, cand, knots, mu, sd)
            Xt = build_features(Xte, cand, knots, mu, sd)
            kind, model = make_model(cand)
            fitted = fit_model(kind, model, Xf, yfit)
            sv = scores_of(kind, fitted, Xv)
            thr = _youden_threshold(sv, yval)
            st = scores_of(kind, fitted, Xt)
            m = rates(yte, (st >= thr).astype(np.int8))
            m.update({"candidate": cand, "held_out": held,
                      "threshold": float(thr),
                      "fit_rows": int(len(yfit)),
                      "wall_s": round(time.time() - tt, 1)})
            cv_table[cand].append(m)
            print(f"  {cand:24s} held={held:10s} "
                  f"FPR={m['fpr']:.4f} ADR={m['adr']:.4f} "
                  f"J={m['youden']:.4f} ({m['wall_s']}s)")
            del Xf, Xv, Xt, fitted
            gc.collect()

    # ---- apply pre-registered selection rule (protocol §3)
    def _nanmean(vals):
        """Means over DEFINED folds only: an all-benign held-out day
        (monday) has undefined ADR/J — it contributes FPR only.
        Clarification recorded in the protocol before any 2018 read."""
        clean = [v for v in vals if v == v]  # NaN != NaN
        return float(np.mean(clean)) if clean else float("nan")

    agg = {}
    for cand in CANDIDATES:
        rows = cv_table[cand]
        agg[cand] = {
            "mean_fpr": float(np.mean([r["fpr"] for r in rows])),
            "mean_adr": _nanmean([r["adr"] for r in rows]),
            "mean_youden": _nanmean([r["youden"] for r in rows]),
            "n_adr_folds": sum(1 for r in rows if r["adr"] == r["adr"]),
            "folds": rows,
        }
    qualified = [c for c in CANDIDATES if agg[c]["mean_fpr"] <= 0.10]
    if qualified:
        winner = sorted(qualified,
                        key=lambda c: (-agg[c]["mean_adr"],
                                       agg[c]["mean_fpr"], c))[0]
        rule = "mean FPR<=0.10 -> max mean ADR"
    else:
        winner = sorted(CANDIDATES,
                        key=lambda c: (-agg[c]["mean_youden"],
                                       agg[c]["mean_fpr"], c))[0]
        rule = "fallback -> max mean Youden J (no candidate FPR<=0.10)"
    print(f"SELECTION: {winner}  [{rule}]", flush=True)
    for c in CANDIDATES:
        a = agg[c]
        print(f"  {c:24s} FPR={a['mean_fpr']:.4f} ADR={a['mean_adr']:.4f} "
              f"J={a['mean_youden']:.4f}")

    # ---- final fit + FREEZE all four (protocol §4)
    print("final fits on full dev ...", flush=True)
    tr_idx, va_idx = split_train_val(len(y_all), SEED)
    Xfit, yfit = Xraw_all[tr_idx], y_all[tr_idx]
    Xval, yval = Xraw_all[va_idx], y_all[va_idx]
    freeze = {
        "kind": "transfer_v2_candidate_set",
        "protocol": "docs/transfer_v2_protocol.md",
        "seed": SEED,
        "created_unix": int(time.time()),
        "dev_rows": int(len(y_all)),
        "dev_file": str(DEV.relative_to(ROOT)),
        "dev_sha256": hashlib.sha256(DEV.read_bytes()).hexdigest(),
        "train_rows": int(len(yfit)),
        "val_rows": int(len(yval)),
        "selection_rule": rule,
        "selected": winner,
        "cv_mean": {c: {k: agg[c][k] for k in
                        ("mean_fpr", "mean_adr", "mean_youden")}
                    for c in CANDIDATES},
        "candidates": {},
        "promotion": PROMOTION_NOTES,
    }
    for cand in CANDIDATES:
        tt = time.time()
        knots = None
        if cand == "T4_rf_quantile_v2":
            knots = fit_knots(build_features(Xfit, "T3_rf_v2"))
        mu = sd = None
        if needs_standardization(cand):
            mu, sd = standardize_fit(build_features(Xfit, cand))
        Xf = build_features(Xfit, cand, knots, mu, sd)
        Xv = build_features(Xval, cand, knots, mu, sd)
        kind, model = make_model(cand, final=True)
        fitted = fit_model(kind, model, Xf, yfit)
        sv = scores_of(kind, fitted, Xv)
        thr = _youden_threshold(sv, yval)
        m = rates(yval, (sv >= thr).astype(np.int8))
        entry = {
            "model_kind": kind,
            "threshold": float(thr),
            "val_metrics_at_threshold": m,
            "standardize": (None if mu is None else
                            {"mean": [float(v) for v in mu],
                             "scale": [float(v) for v in sd]}),
            "knots": knots,
            "logistic": ({"weights": fitted["w"], "bias": fitted["b"]}
                         if kind == "logistic" else None),
            "wall_s": round(time.time() - tt, 1),
        }
        if kind == "rf":
            import joblib
            p = ROOT / f"results/frozen_models/transfer_v2_{cand}.joblib"
            joblib.dump(fitted, p, compress=3)
            entry["model_file"] = str(p.relative_to(ROOT))
            entry["model_file_sha256"] = hashlib.sha256(
                p.read_bytes()).hexdigest()
        freeze["candidates"][cand] = entry
        FREEZE.write_text(json.dumps(freeze, indent=1))  # incremental
        print(f"  froze {cand}: thr={thr:.6f} "
              f"valFPR={m['fpr']:.4f} valADR={m['adr']:.4f} "
              f"({entry['wall_s']}s)", flush=True)
        del Xf, Xv, fitted
        gc.collect()

    FREEZE.parent.mkdir(parents=True, exist_ok=True)
    FREEZE.write_text(json.dumps(freeze, indent=1))
    print(f"wrote {FREEZE}")

    md = ["# Transfer-v2 LODO CV + freeze (2017 only, pre-2018)",
          "",
          "- Protocol: `docs/transfer_v2_protocol.md` (pre-registered)",
          f"- Selection rule: {rule}",
          f"- **Selected candidate: {winner}**",
          f"- Freeze: `{FREEZE.relative_to(ROOT)}` (all four candidates)",
          f"- {PROMOTION_NOTES}",
          "",
          "| Candidate | mean FPR | mean ADR | mean Youden J | folds |",
          "|---|---|---|---|---|"]
    for c in CANDIDATES:
        a = agg[c]
        md.append(f"| {c} | {a['mean_fpr']:.4f} | {a['mean_adr']:.4f} "
                  f"| {a['mean_youden']:.4f} | {len(a['folds'])} |")
    md += ["", "## Per-fold detail", "",
           "| Candidate | Held-out day | FPR | ADR | J | thr |",
           "|---|---|---|---|---|---|"]
    for c in CANDIDATES:
        for r in cv_table[c]:
            md.append(f"| {c} | {r['held_out']} | {r['fpr']:.4f} "
                      f"| {r['adr']:.4f} | {r['youden']:.4f} "
                      f"| {r['threshold']:.6f} |")
    md.append("")
    md.append(f"Wall: {round(time.time() - t0, 1)}s. Next: "
              "`python scripts/train_transfer_v2.py eval2018` "
              "(single read; requires this freeze).")
    CV_PREFIX.with_suffix(".md").write_text("\n".join(md))
    CV_PREFIX.with_suffix(".json").write_text(json.dumps(
        {"selection_rule": rule, "selected": winner,
         "aggregate": agg, "promotion": PROMOTION_NOTES}, indent=1))
    print(f"wrote {CV_PREFIX}.{{json,md}}")
    return 0


# ------------------------------------------------------------- eval2018

def cmd_eval2018(args) -> int:
    t0 = time.time()
    if not FREEZE.exists():
        print("REFUSE: freeze artifact missing — run mode `cv` first "
              "(protocol §4)", file=sys.stderr)
        return 3
    freeze = json.loads(FREEZE.read_text())
    if freeze.get("kind") != "transfer_v2_candidate_set":
        print("REFUSE: bad freeze artifact", file=sys.stderr)
        return 3
    test_path = Path(args.test_file)
    if not test_path.exists():
        print(f"REFUSE: test file missing: {test_path}", file=sys.stderr)
        return 3

    print(f"SINGLE 2018 READ: {test_path.name}")
    ntest = count_valid(test_path, args.chunksize)
    print(f"valid rows: {ntest}")
    X = np.empty((ntest, len(FEATURE_ORDER)), dtype=np.float64)
    y = np.empty(ntest, dtype=np.int8)
    fill_Xy(test_path, X, y, args.chunksize)
    # label groups for the per-class table (same single execution)
    groups = np.empty(ntest, dtype=object)
    i = 0
    for chunk in pd.read_csv(test_path,
                             usecols=["Label"],
                             chunksize=args.chunksize,
                             encoding="utf-8", low_memory=False):
        lab = chunk["Label"].astype(str).str.strip()
        lab = lab[lab != "Label"]
        for v in lab:
            if i < ntest:
                groups[i] = label_group(v)
            i += 1
    if i != ntest:
        print(f"NOTE: label rows {i} != valid {ntest} — per-class "
              "table uses min length")
    n = min(len(y), len(groups))
    y, X, groups = y[:n], X[:n], groups[:n]
    print(f"pos={int(y.sum())} neg={int((y == 0).sum())}")

    from sklearn.metrics import roc_auc_score
    results = {}
    for cand in CANDIDATES:
        ent = freeze["candidates"][cand]
        knots = ent.get("knots")
        std = ent.get("standardize")
        mu = sd = None
        if std:
            mu = np.asarray(std["mean"])
            sd = np.asarray(std["scale"])
        Xf = build_features(X, cand, knots, mu, sd)
        kind = ent["model_kind"]
        if kind == "logistic":
            fitted = {"w": np.asarray(ent["logistic"]["weights"]),
                      "b": ent["logistic"]["bias"]}
        else:
            import joblib
            fitted = joblib.load(ROOT / ent["model_file"])
        s = scores_of(kind, fitted, Xf)
        thr = ent["threshold"]
        m = rates(y, (s >= thr).astype(np.int8))
        m["adr_ci95"] = wilson(m["tp"], m["tp"] + m["fn"])
        m["fpr_ci95"] = wilson(m["fp"], m["fp"] + m["tn"])
        try:
            m["auc"] = float(roc_auc_score(y, s))
        except ValueError:
            m["auc"] = float("nan")
        # per-class TPR (attack groups) / benign FPR
        per_class = {}
        for g in ("DDoS", "Botnet", "OOD_attack", "OTHER"):
            mask = groups[:n] == g
            ng = int(mask.sum())
            if ng:
                per_class[g] = {"n": ng,
                                "tpr": float((s[mask] >= thr).mean())}
        benign = groups[:n] == "BENIGN"
        nb = int(benign.sum())
        if nb:
            per_class["BENIGN"] = {"n": nb,
                                   "fpr": float((s[benign] >= thr).mean())}
        m["per_class"] = per_class
        m["threshold_frozen_from"] = "2017 dev only (transfer_v2 protocol)"
        results[cand] = m
        print(f"  {cand:24s} thr={thr:.6f} FPR={m['fpr']:.4f} "
              f"ADR={m['adr']:.4f} AUC={m['auc']:.4f}")

    winner = freeze["selected"]
    w = results[winner]
    bar_met = (w["adr"] >= 0.50 and w["fpr"] <= 0.10)
    out = {
        "analysis": "transfer-v2 single 2018 read (pre-registered)",
        "protocol": "docs/transfer_v2_protocol.md",
        "test_file": test_path.name,
        "test_file_sha256": hashlib.sha256(test_path.read_bytes()).hexdigest(),
        "valid_rows": int(n),
        "selected_candidate": winner,
        "success_bar": "ADR>=0.50 and FPR<=0.10 at frozen threshold",
        "success_bar_met": bool(bar_met),
        "candidates": results,
        "promotion": (PROMOTION_NOTES + ("; BAR MET — proposal for "
                      "I-015 §5b amendment (owner signature required)"
                      if bar_met else
                      "; bar not met — negative-transfer record extended")),
        "wall_s": round(time.time() - t0, 1),
    }
    EVAL_PREFIX.with_suffix(".json").write_text(json.dumps(out, indent=1))

    md = ["# Transfer-v2 — single locked 2018 read",
          "",
          "- Protocol: `docs/transfer_v2_protocol.md` (pre-registered)",
          f"- Test: `{test_path.name}` (never used for fitting/selection)",
          f"- Valid rows: {n:,}; positive: {int(y.sum()):,}",
          f"- Selected candidate (2017 CV rule): **{winner}**",
          f"- Success bar (ADR≥0.50 @ FPR≤0.10 frozen): "
          f"**{'MET' if bar_met else 'NOT MET'}**",
          f"- {out['promotion']}",
          "",
          "| Candidate | thr | FPR [95% CI] | ADR [95% CI] | AUC |",
          "|---|---|---|---|---|"]
    for c in CANDIDATES:
        m = results[c]
        md.append(
            f"| {c} | {m['threshold']:.6f} "
            f"| {m['fpr']:.4f} [{m['fpr_ci95']['lo']:.4f},"
            f"{m['fpr_ci95']['hi']:.4f}] "
            f"| {m['adr']:.4f} [{m['adr_ci95']['lo']:.4f},"
            f"{m['adr_ci95']['hi']:.4f}] | {m['auc']:.4f} |")
    md += ["", "## Per-class (selected candidate)", "",
           "| Group | n | rate |", "|---|---|---|"]
    for g, v in results[winner].get("per_class", {}).items():
        rate = v.get("tpr", v.get("fpr"))
        md.append(f"| {g} | {v['n']:,} | {rate:.4f} |")
    md.append("")
    md.append(f"Wall: {round(out['wall_s'], 1)}s.")
    EVAL_PREFIX.with_suffix(".md").write_text("\n".join(md))
    print(f"wrote {EVAL_PREFIX}.{{json,md}}")
    print(out["promotion"])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="mode", required=True)
    sub.add_parser("cv", help="2017 LODO CV + freeze (protocol §3-4)")
    p_ev = sub.add_parser("eval2018", help="single 2018 read (protocol §5)")
    p_ev.add_argument("--test-file",
                      default=str(Path.home() / "realdata2018" /
                                  "Wednesday-21-02-2018_TrafficForML"
                                  "_CICFlowMeter.csv"))
    p_ev.add_argument("--chunksize", type=int, default=250_000)
    args = ap.parse_args()
    if args.mode == "cv":
        return cmd_cv(args)
    return cmd_eval2018(args)


if __name__ == "__main__":
    sys.exit(main())
