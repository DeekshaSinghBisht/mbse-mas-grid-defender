"""Quantum machine-learning detector: variational quantum circuit (VQC).

A small PennyLane variational classifier for the six frozen flow features,
following the same freeze/score/decide discipline as the classical
detectors in :mod:`detection.ddos_detector`:

- angle encoding (one RY per standardized feature, 6 wires),
- ``n_layers`` trainable entangling layers (Rot + CNOT ring),
- readout ``p = (1 - <Z0>) / 2``,
- trained with parameter-shift gradients + Adam on cross-entropy loss,
- threshold = Youden J on a held-out validation split, then frozen.

SAFETY / CLAIMS NOTE
--------------------
This is a *research track*, not a promoted detector. QML on tabular
network-flow features has no established advantage over classical models
and is evaluated here under the same locked protocol as the classical
baselines (dev-only training, frozen threshold, locked holdout +
cross-dataset transfer) so the comparison is honest. Simulation only
(no quantum hardware); CPU-simulator training is slow, so real-data runs
subsample. Any metrics from SYNTHETIC fixtures are tool-validation only.
See docs/quantum_track.md for the pre-registered evaluation plan.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .features import FEATURE_ORDER, standardize

QML_MODEL_FORMAT_VERSION = 1
QML_KIND = "variational_quantum_circuit"


@dataclass(frozen=True)
class QMLModel:
    """A frozen VQC + preprocessing + threshold (JSON-serializable)."""

    model_id: str
    kind: str = QML_KIND
    feature_order: tuple[str, ...] = FEATURE_ORDER
    means: tuple[float, ...] = ()
    scales: tuple[float, ...] = ()
    threshold: float = 0.5
    n_wires: int = 6
    n_layers: int = 3
    # circuit parameters, shape (n_layers, n_wires, 3), flattened row-major
    params: tuple[float, ...] = ()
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
        if self.kind != QML_KIND:
            raise ValueError(f"unknown model kind {self.kind!r}")
        if self.n_wires != len(FEATURE_ORDER):
            raise ValueError("n_wires must equal the feature count (angle encoding)")
        if len(self.params) != self.n_layers * self.n_wires * 3:
            raise ValueError("circuit parameter vector length mismatch")
        if not all(math.isfinite(p) for p in self.params):
            raise ValueError("circuit parameters must be finite")

    @classmethod
    def load(cls, path: Path) -> QMLModel:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        if raw.get("format_version") != QML_MODEL_FORMAT_VERSION:
            raise ValueError("unsupported model format_version")
        m = cls(
            model_id=raw["model_id"],
            kind=raw.get("kind", QML_KIND),
            feature_order=tuple(raw["feature_order"]),
            means=tuple(raw["means"]),
            scales=tuple(raw["scales"]),
            threshold=float(raw["threshold"]),
            n_wires=int(raw["n_wires"]),
            n_layers=int(raw["n_layers"]),
            params=tuple(raw["params"]),
            training_note=raw.get("training_note", ""),
            sha256_of_training_data=raw.get("sha256_of_training_data", ""),
        )
        m.validate()
        return m

    def save(self, path: Path) -> None:
        self.validate()
        payload = {
            "format_version": QML_MODEL_FORMAT_VERSION,
            "model_id": self.model_id,
            "kind": self.kind,
            "feature_order": list(self.feature_order),
            "means": list(self.means),
            "scales": list(self.scales),
            "threshold": self.threshold,
            "n_wires": self.n_wires,
            "n_layers": self.n_layers,
            "params": list(self.params),
            "training_note": self.training_note,
            "sha256_of_training_data": self.sha256_of_training_data,
        }
        Path(path).write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


# ---------------------------------------------------------------------------
# Circuit (PennyLane). Imported lazily so the classical pipeline never
# pays the quantum dependency cost.
# ---------------------------------------------------------------------------

def _build_circuit(n_wires: int, n_layers: int):
    import pennylane as qml

    dev = qml.device("default.qubit", wires=n_wires)
    n_params = n_layers * n_wires * 3

    @qml.qnode(dev, interface="autograd")
    def circuit(x, params_flat):
        # params_flat is 1-D, length n_layers * n_wires * 3.
        # Per layer: [Rot(phi,theta,omega) per wire] then CNOT ring.
        idx = 0
        for j in range(n_wires):
            qml.RY(x[j], wires=j)
        for _layer in range(n_layers):
            for j in range(n_wires):
                qml.Rot(
                    params_flat[idx], params_flat[idx + 1], params_flat[idx + 2],
                    wires=j,
                )
                idx += 3
            for j in range(n_wires):
                qml.CNOT(wires=[j, (j + 1) % n_wires])
        return qml.expval(qml.PauliZ(0))

    return qml, circuit, n_params


def fit_qml(
    X: Sequence[Sequence[float]],
    y: Sequence[int],
    n_layers: int = 3,
    steps: int = 60,
    lr: float = 0.05,
    seed: int = 20261204,
    l2: float = 1e-4,
) -> list[float]:
    """Train VQC parameters on standardized rows (caller standardizes).

    Returns the flat parameter vector. Deterministic given ``seed``.
    """
    import numpy as np
    from pennylane import numpy as pnp

    qml, circuit, n_params = _build_circuit(len(FEATURE_ORDER), n_layers)

    rng = np.random.default_rng(seed)
    params = pnp.array(
        rng.uniform(-np.pi, np.pi, n_params), requires_grad=True
    )
    Xa = [pnp.array(row, requires_grad=False) for row in X]
    ya = [float(v) for v in y]
    if not Xa:
        raise ValueError("empty training set")

    def cost(p):
        total = 0.0
        for xi, yi in zip(Xa, ya):
            prob = (1.0 - circuit(xi, p)) / 2.0
            prob = pnp.clip(prob, 1e-6, 1 - 1e-6)
            total = total - (yi * pnp.log(prob) + (1 - yi) * pnp.log(1 - prob))
        return total / len(Xa) + l2 * pnp.sum(p ** 2)

    opt = qml.AdamOptimizer(stepsize=lr)
    for _ in range(steps):
        params = opt.step(cost, params)

    return [float(v) for v in np.asarray(params).ravel()]


def score_qml(model: QMLModel, X: Sequence[Sequence[float]]) -> list[float | None]:
    """Probability per row via the frozen circuit; None on bad row length."""
    model.validate()
    _, circuit, _ = _build_circuit(model.n_wires, model.n_layers)
    from pennylane import numpy as pnp

    params = pnp.array(list(model.params), requires_grad=False)
    out: list[float | None] = []
    for row in X:
        try:
            zrow = standardize([row], model.means, model.scales)[0]
        except Exception:
            out.append(None)
            continue
        if len(zrow) != model.n_wires:
            out.append(None)
            continue
        z = float(circuit(pnp.array(zrow, requires_grad=False), params))
        out.append(min(1.0, max(0.0, (1.0 - z) / 2.0)))
    return out


def decide_qml(model: QMLModel, scores: Sequence[float | None]) -> list[bool | None]:
    """Apply the FROZEN threshold. None scores stay None (unscored)."""
    return [None if s is None else bool(s >= model.threshold) for s in scores]


def _youden_threshold(scores: Sequence[float], y: Sequence[int]) -> float:
    """Threshold maximizing Youden's J (mirrors detection.train)."""
    pairs = sorted(zip(scores, y))
    n_pos = sum(1 for v in y if v == 1)
    n_neg = sum(1 for v in y if v == 0)
    if n_pos == 0 or n_neg == 0:
        raise ValueError("need both classes for a Youden threshold")
    best_t, best_j = 0.5, -1.0
    tp = fp = 0
    # sweep thresholds at each distinct score
    for t, _ in pairs:
        tp = sum(1 for s, v in pairs if s >= t and v == 1)
        fp = sum(1 for s, v in pairs if s >= t and v == 0)
        j = tp / n_pos - fp / n_neg
        if j > best_j:
            best_j, best_t = j, t
    return float(best_t)


def freeze_qml_model(
    X,
    y,
    model_id: str,
    training_note: str,
    sha256_of_training_data: str = "",
    val_fraction: float = 0.2,
    seed: int = 20261204,
    n_layers: int = 2,
    steps: int = 20,
    lr: float = 0.05,
    max_train_rows: int = 200,
) -> tuple[QMLModel, dict]:
    """Train + freeze a VQC on caller-provided arrays.

    Mirrors ``freeze_logistic_model``: seeded train/validation split,
    standardization fit on TRAIN only, Youden threshold on VALIDATION,
    then frozen. CPU-simulator QML training is slow, so the training side
    is capped at ``max_train_rows`` rows (subsampled, seeded). Returns
    (QMLModel, metrics_dict).
    """
    import random as _random

    n = len(X)
    if n == 0 or len(y) != n:
        raise ValueError("empty or mismatched training set")
    rng = _random.Random(seed)
    idx = list(range(n))
    rng.shuffle(idx)
    n_val = int(n * val_fraction)
    val_idx, tr_idx = idx[:n_val], idx[n_val:]
    if not tr_idx or not val_idx:
        raise ValueError("train or validation split is empty")

    # Cap QML training rows (CPU-simulator training is slow).
    if len(tr_idx) > max_train_rows:
        tr_idx = rng.sample(tr_idx, max_train_rows)

    Xtr = [X[i] for i in tr_idx]
    ytr = [y[i] for i in tr_idx]
    Xval = [X[i] for i in val_idx]
    yval = [y[i] for i in val_idx]

    d = len(FEATURE_ORDER)
    means = [sum(r[j] for r in Xtr) / len(Xtr) for j in range(d)]
    scales = []
    for j in range(d):
        var = sum((r[j] - means[j]) ** 2 for r in Xtr) / len(Xtr)
        s = var ** 0.5
        scales.append(s if s > 1e-12 else 1.0)

    Ztr = standardize(Xtr, means, scales)
    flat = fit_qml(Ztr, ytr, n_layers=n_layers, steps=steps, lr=lr, seed=seed)

    draft = QMLModel(
        model_id=model_id, means=tuple(means), scales=tuple(scales),
        threshold=0.5, n_wires=d, n_layers=n_layers, params=tuple(flat),
        training_note=training_note,
        sha256_of_training_data=sha256_of_training_data,
    )
    val_scores = score_qml(draft, Xval)
    if any(s is None for s in val_scores):
        raise ValueError("unscorable validation rows")
    thr = _youden_threshold([float(s) for s in val_scores], yval)

    model = QMLModel(
        model_id=model_id, means=tuple(means), scales=tuple(scales),
        threshold=thr, n_wires=d, n_layers=n_layers, params=tuple(flat),
        training_note=training_note,
        sha256_of_training_data=sha256_of_training_data,
    )
    model.validate()
    metrics = {
        "model_id": model_id,
        "kind": QML_KIND,
        "n_train": len(Xtr),
        "n_val": len(Xval),
        "threshold_youden": thr,
        "n_layers": n_layers,
        "steps": steps,
        "seed": seed,
        "max_train_rows": max_train_rows,
    }
    return model, metrics
