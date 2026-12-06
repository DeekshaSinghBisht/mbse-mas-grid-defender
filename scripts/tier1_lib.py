"""Shared helpers for the Tier-1 analysis scripts.

Used by:
  - evaluate_real_perday.py     (per-day metrics + KS drift)
  - train_baselines.py          (IF / RF / MLP comparison on the same split)
  - label_ambiguity_bounds.py   (metric bounds under feature-coincidence label ambiguity)
  - calibration_report.py       (Brier / ECE / reliability bins)

Rules (same spirit as detection/):
  - This module never trains or modifies the governed frozen model.
  - Missing denominators return None (JSON null), never 0.
  - All threshold selection helpers are documented dev-only procedures;
    they must never be applied to pick a threshold using holdout labels.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Sequence

import numpy as np

from detection.features import FEATURE_ORDER, validate_feature_values


# ---------------------------------------------------------------- loading
def load_split(path) -> dict:
    """Stream a prepared real-data CSV into numpy arrays (fail-closed).

    Memory-compact on purpose (small sandboxes): feature columns are
    accumulated in ``array.array('d')`` buffers (C doubles, no per-value
    Python float objects) and converted once. record_ids are NOT retained
    by this loader (callers never need them; the audit tool keeps ids).

    Rows failing feature validation are excluded and counted (never
    silently dropped): returned as ``n_invalid`` + ``invalid_reasons``.
    Labels must be '0'/'1'; anything else is counted invalid too.
    """
    import array as _array

    x_cols = [_array.array("d") for _ in range(len(FEATURE_ORDER))]
    y_arr = _array.array("b")
    envs: list[str] = []
    camps: list[str] = []
    invalid: dict[str, int] = {}
    n_raw = 0
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"empty CSV: {path}")
        missing = [c for c in ("record_id", "label") + FEATURE_ORDER
                   if c not in reader.fieldnames]
        if missing:
            raise ValueError(f"{path}: missing columns {missing}")
        for row in reader:
            n_raw += 1
            lab = str(row.get("label", "")).strip()
            if lab not in ("0", "1"):
                invalid["bad_label"] = invalid.get("bad_label", 0) + 1
                continue
            vals, reason = validate_feature_values(row)
            if vals is None:
                invalid[reason] = invalid.get(reason, 0) + 1
                continue
            for j, v in enumerate(vals):
                x_cols[j].append(v)
            y_arr.append(int(lab))
            envs.append(str(row.get("environment") or "unknown"))
            camps.append(str(row.get("campaign") or "unknown"))
    X = np.column_stack(
        [np.frombuffer(c, dtype=np.float64) for c in x_cols]
    ) if x_cols[0] else np.empty((0, len(FEATURE_ORDER)), dtype=np.float64)
    y = np.frombuffer(y_arr, dtype=np.int8).copy() if y_arr else \
        np.empty(0, dtype=np.int8)
    return {
        "X": X,
        "y": y,
        "environment": np.asarray(envs, dtype=object),
        "campaign": np.asarray(camps, dtype=object),
        "n_raw": n_raw,
        "n_invalid": int(sum(invalid.values())),
        "invalid_reasons": invalid,
        "path": str(path),
    }


# ---------------------------------------------------------------- metrics
def confusion(y: Sequence[int], d: Sequence[int]) -> dict[str, int]:
    """(tp, fp, fn, tn) over binary arrays of equal length."""
    y = np.asarray(y, dtype=np.int8)
    d = np.asarray(d, dtype=np.int8)
    if y.shape != d.shape:
        raise ValueError("y/d shape mismatch")
    tp = int(np.sum((y == 1) & (d == 1)))
    fp = int(np.sum((y == 0) & (d == 1)))
    fn = int(np.sum((y == 1) & (d == 0)))
    tn = int(np.sum((y == 0) & (d == 0)))
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def rates(c: dict[str, int]) -> dict[str, float | None]:
    """ADR / FPR / precision / F1 from a confusion dict (None if undefined)."""
    tp, fp, fn, tn = c["tp"], c["fp"], c["fn"], c["tn"]

    def ratio(a: int, b: int) -> float | None:
        return (a / b) if b else None

    prec = ratio(tp, tp + fp)
    f1 = None
    if prec is not None:
        adr = ratio(tp, tp + fn)
        if adr is not None and (prec + adr) > 0:
            f1 = 2 * prec * adr / (prec + adr)
    return {
        "adr": ratio(tp, tp + fn),
        "fpr": ratio(fp, fp + tn),
        "precision": prec,
        "f1": f1,
    }


def wilson_ci(k: int, n: int, z: float = 1.959963984540054
              ) -> tuple[float | None, float | None]:
    """Wilson score 95% interval for a binomial proportion k/n."""
    if n <= 0:
        return None, None
    phat = k / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (phat + z2 / (2 * n)) / denom
    half = (z * math.sqrt(phat * (1 - phat) / n + z2 / (4 * n * n))) / denom
    lo = 0.0 if k == 0 else max(0.0, center - half)
    hi = 1.0 if k == n else min(1.0, center + half)
    return lo, hi


# ------------------------------------------------------- threshold (dev)
def youden_threshold(scores: Sequence[float], y: Sequence[int]
                     ) -> float | None:
    """Threshold maximizing Youden's J = TPR - FPR on labeled data.

    Deterministic: candidates are the distinct observed scores in ascending
    order (decision rule is ``score >= threshold``); the SMALLEST threshold
    attaining the maximum J wins ties. Caller must pass DEV-only labels
    (never holdout) and must document that choice.
    """
    s = np.asarray(scores, dtype=np.float64)
    y = np.asarray(y, dtype=np.int8)
    if s.shape != y.shape or s.size == 0:
        return None
    if not np.all(np.isfinite(s)):
        raise ValueError("non-finite scores")
    order = np.argsort(s, kind="mergesort")
    s_sorted = s[order]
    y_sorted = y[order]
    pos = (y_sorted == 1).astype(np.int64)
    neg = 1 - pos
    P = int(pos.sum())
    N = int(neg.sum())
    if P == 0 or N == 0:
        return None
    # suffix sums: tp(t) = pos[i:].sum() for threshold at s_sorted[i]
    tp_suffix = np.cumsum(pos[::-1])[::-1]
    fp_suffix = np.cumsum(neg[::-1])[::-1]
    # first index of each distinct score value
    first_of_value = np.empty(s_sorted.size, dtype=bool)
    first_of_value[0] = True
    np.not_equal(s_sorted[1:], s_sorted[:-1], out=first_of_value[1:])
    idx = np.flatnonzero(first_of_value)
    tpr = tp_suffix[idx] / P
    fpr = fp_suffix[idx] / N
    j = tpr - fpr
    best = int(np.argmax(j))  # first strict max in ascending threshold order
    return float(s_sorted[idx[best]])


# ------------------------------------------------------- calibration
def brier_score(y: Sequence[int], p: Sequence[float]) -> float:
    y = np.asarray(y, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    if y.shape != p.shape or y.size == 0:
        raise ValueError("bad shapes for Brier")
    return float(np.mean((p - y) ** 2))


def calibration_bins(y: Sequence[int], p: Sequence[float], n_bins: int = 10
                     ) -> list[dict]:
    """Equal-width reliability bins over [0, 1]. Empty bins kept (n=0)."""
    y = np.asarray(y, dtype=np.float64)
    p = np.asarray(p, dtype=np.float64)
    if y.shape != p.shape:
        raise ValueError("bad shapes for calibration bins")
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    out = []
    for b in range(n_bins):
        lo, hi = edges[b], edges[b + 1]
        if b == n_bins - 1:
            mask = (p >= lo) & (p <= hi)
        else:
            mask = (p >= lo) & (p < hi)
        n = int(mask.sum())
        out.append({
            "bin_lo": float(lo), "bin_hi": float(hi), "n": n,
            "mean_pred": float(p[mask].mean()) if n else None,
            "frac_pos": float(y[mask].mean()) if n else None,
        })
    return out


def ece(y: Sequence[int], p: Sequence[float], n_bins: int = 10) -> float:
    """Expected Calibration Error (equal-width bins, n-weighted)."""
    bins = calibration_bins(y, p, n_bins=n_bins)
    n_total = sum(b["n"] for b in bins)
    if n_total == 0:
        raise ValueError("no rows for ECE")
    acc = 0.0
    for b in bins:
        if b["n"] == 0:
            continue
        acc += (b["n"] / n_total) * abs(b["mean_pred"] - b["frac_pos"])
    return float(acc)


# ---------------------------------------------------------------- misc
def ks_summary(a: Sequence[float], b: Sequence[float]) -> dict[str, float]:
    """Two-sided two-sample KS test (scipy, asymptotic method).

    D is method-independent; the asymptotic p-value is used throughout to
    avoid scipy's exact-method fallback warning on large samples. With
    n~1e5 even trivial D is 'significant' — interpret D, not p alone.
    """
    from scipy import stats
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    res = stats.ks_2samp(a, b, alternative="two-sided", method="asymp")
    return {"D": float(res.statistic), "pvalue": float(res.pvalue),
            "n1": int(a.size), "n2": int(b.size), "method": "asymp"}


def frozen_scores(model_path, X: np.ndarray, chunk: int = 200_000
                  ) -> np.ndarray:
    """Score rows with the GOVERNED frozen-model path (detection.ddos_detector).

    X must already be in FEATURE_ORDER columns (numpy array, shape (n, 6)).
    Scoring is done in row-chunks so the governed ``standardize`` step never
    materializes a full-length Python copy (small-memory sandboxes); results
    are identical to a single full-length call (rows are independent).
    """
    from detection.ddos_detector import FrozenModel, score
    model = FrozenModel.load(model_path)
    X = np.asarray(X, dtype=np.float64)
    if X.ndim != 2 or X.shape[1] != len(FEATURE_ORDER):
        raise ValueError(f"X shape {X.shape} != (n, {len(FEATURE_ORDER)})")
    n = X.shape[0]
    if n == 0:
        return np.empty(0, dtype=np.float64)
    parts = []
    for start in range(0, n, chunk):
        block = X[start:start + chunk]
        scores = score(model, block)  # governed path; ndarray rows are OK
        if any(s is None for s in scores):
            raise ValueError("governed scorer returned unscored rows")
        parts.append(np.asarray(scores, dtype=np.float64))
    return parts[0] if len(parts) == 1 else np.concatenate(parts)


def decisions_at(scores: np.ndarray, threshold: float) -> np.ndarray:
    """Binary decisions at a threshold (same >= rule as decide())."""
    return (np.asarray(scores, dtype=np.float64) >= float(threshold)).astype(
        np.int8)


def sha256_file(path) -> str:
    from detection.evaluate import sha256_file as _s
    return _s(path)
