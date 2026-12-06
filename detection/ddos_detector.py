"""Experimental network-flow detector: logistic regression (and optional RF).

SAFETY / CLAIMS NOTE
--------------------
This module implements a *baseline classifier on six flow features*. Any
metrics produced from SYNTHETIC data are tool-validation metrics only and are
NOT evidence of detection performance on real traffic. Random row-level splits
on record data can leak event information; see docs/limitations.md.

The decision threshold is part of the frozen model file and is never chosen
at scoring time.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .features import FEATURE_ORDER, standardize

MODEL_FORMAT_VERSION = 1


@dataclass(frozen=True)
class FrozenModel:
    """A previously fixed model + preprocessing + threshold."""

    model_id: str
    kind: str                      # "logistic_regression" | "random_forest"
    feature_order: tuple[str, ...]
    means: tuple[float, ...]
    scales: tuple[float, ...]
    threshold: float
    weights: tuple[float, ...] | None = None   # logistic
    bias: float | None = None
    # random forest: list of trees as {"feature": int, "threshold": float,
    # "left": node, "right": node} with leaf = {"value": float}
    trees: list | None = None
    training_note: str = ""
    sha256_of_training_data: str = ""

    def validate(self) -> None:
        if tuple(self.feature_order) != FEATURE_ORDER:
            raise ValueError(
                f"feature order mismatch: model has {self.feature_order}, "
                f"code expects {FEATURE_ORDER}"
            )
        if len(self.means) != len(FEATURE_ORDER) or len(self.scales) != len(FEATURE_ORDER):
            raise ValueError("preprocessing vector length mismatch")
        if not math.isfinite(self.threshold):
            raise ValueError("threshold must be finite")
        if self.kind == "logistic_regression":
            if self.weights is None or len(self.weights) != len(FEATURE_ORDER):
                raise ValueError("logistic model missing weights")
            if self.bias is None or not math.isfinite(self.bias):
                raise ValueError("logistic model missing bias")
        elif self.kind == "random_forest":
            if not self.trees:
                raise ValueError("random forest missing trees")
        else:
            raise ValueError(f"unknown model kind {self.kind!r}")

    # ------------------------------------------------------------------
    @classmethod
    def load(cls, path: Path) -> FrozenModel:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("format_version") != MODEL_FORMAT_VERSION:
            raise ValueError("unsupported model format_version")
        m = cls(
            model_id=raw["model_id"],
            kind=raw["kind"],
            feature_order=tuple(raw["feature_order"]),
            means=tuple(raw["means"]),
            scales=tuple(raw["scales"]),
            threshold=float(raw["threshold"]),
            weights=tuple(raw["weights"]) if raw.get("weights") else None,
            bias=raw.get("bias"),
            trees=raw.get("trees"),
            training_note=raw.get("training_note", ""),
            sha256_of_training_data=raw.get("sha256_of_training_data", ""),
        )
        m.validate()
        return m

    def save(self, path: Path) -> None:
        self.validate()
        payload = {
            "format_version": MODEL_FORMAT_VERSION,
            "model_id": self.model_id,
            "kind": self.kind,
            "feature_order": list(self.feature_order),
            "means": list(self.means),
            "scales": list(self.scales),
            "threshold": self.threshold,
            "weights": list(self.weights) if self.weights is not None else None,
            "bias": self.bias,
            "trees": self.trees,
            "training_note": self.training_note,
            "sha256_of_training_data": self.sha256_of_training_data,
        }
        Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def _tree_value(node, x: Sequence[float]) -> float:
    if "value" in node:
        return float(node["value"])
    if x[node["feature"]] <= node["threshold"]:
        return _tree_value(node["left"], x)
    return _tree_value(node["right"], x)


def score(model: FrozenModel, X: Sequence[Sequence[float]]) -> list[float | None]:
    """Return probability/score per row; None only if row length mismatches."""
    model.validate()
    Z = standardize(X, model.means, model.scales)
    out: list[float | None] = []
    for row in Z:
        if model.kind == "logistic_regression":
            z = float(model.bias) + sum(w * v for w, v in zip(model.weights, row))
            out.append(_sigmoid(z))
        else:
            vals = [_tree_value(t, row) for t in model.trees]
            out.append(sum(vals) / len(vals))
    return out


def decide(model: FrozenModel, scores: Sequence[float | None]) -> list[bool | None]:
    """Apply the FROZEN threshold. None scores stay None (unscored)."""
    return [
        None if s is None else bool(s >= model.threshold) for s in scores
    ]
