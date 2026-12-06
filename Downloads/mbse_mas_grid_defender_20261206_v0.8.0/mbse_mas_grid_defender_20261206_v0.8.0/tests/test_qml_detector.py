"""Tests for the QML variational quantum circuit detector (I-026 quantum track).

These are tool-validation tests on SYNTHETIC fixtures only — not evidence of
detection performance on real traffic. Training uses a CPU simulator and is
intentionally tiny (few steps/rows) so tests stay fast.
"""

import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import tier1_lib as t1  # noqa: E402

from detection.qml_detector import (  # noqa: E402
    QMLModel,
    decide_qml,
    fit_qml,
    freeze_qml_model,
    score_qml,
)


@pytest.fixture
def dev_rows(tmp_path):
    dev = t1.load_split("data/fixtures/synthetic_dev.csv")
    X = [list(r) for r in dev["X"]]
    y = [int(v) for v in dev["y"]]
    # Fixture is ordered: 600 benign then 600 attack. Interleave for
    # balanced subsets so train/val splits contain both classes.
    ben = [(x, 0) for x, v in zip(X, y) if v == 0]
    att = [(x, 1) for x, v in zip(X, y) if v == 1]
    paired = [p for pair in zip(ben, att) for p in pair]
    Xb = [p[0] for p in paired]
    yb = [p[1] for p in paired]
    return Xb, yb


def test_fit_qml_returns_flat_params(dev_rows):
    X, y = dev_rows
    Xtr = X[:20]
    ytr = y[:20]
    flat = fit_qml(Xtr, ytr, steps=3, n_layers=1, seed=0)
    assert len(flat) == 1 * 6 * 3  # n_layers * n_wires * 3
    assert all(math.isfinite(v) for v in flat)


def test_freeze_and_score_roundtrip(tmp_path, dev_rows):
    X, y = dev_rows
    # freeze_qml_model does its own seeded train/val split; pass all rows.
    model, metrics = freeze_qml_model(
        X[:200], y[:200], model_id="qml_test",
        training_note="SYNTHETIC fixture tool test (NOT evidence)",
        steps=5, n_layers=1, max_train_rows=200,
    )
    assert metrics["n_train"] + metrics["n_val"] == 200
    assert metrics["n_train"] > 0 and metrics["n_val"] > 0
    assert math.isfinite(metrics["threshold_youden"])

    # save / load roundtrip
    p = tmp_path / "qml.json"
    model.save(p)
    m2 = QMLModel.load(p)
    assert m2.threshold == model.threshold
    assert m2.params == model.params
    assert m2.n_layers == model.n_layers

    # score a few fresh rows
    scores = score_qml(m2, X[100:120])
    assert len(scores) == 20
    assert all(s is not None and 0.0 <= s <= 1.0 for s in scores)
    dec = decide_qml(m2, scores)
    assert all(d is not None for d in dec)


def test_score_qml_bad_row_length_returns_none(dev_rows):
    X, _ = dev_rows
    model = QMLModel(
        model_id="x", means=(0.0,) * 6, scales=(1.0,) * 6,
        threshold=0.5, n_wires=6, n_layers=1,
        params=(0.0,) * 18,  # n_layers * n_wires * 3
    )
    scores = score_qml(model, [[1.0] * 5, [1.0] * 6])
    assert scores[0] is None
    assert scores[1] is not None


def test_freeze_rejects_single_class(dev_rows):
    X, _ = dev_rows
    with pytest.raises(ValueError):
        freeze_qml_model(
            X[:10], [0] * 10, model_id="x",
            training_note="t", steps=3, n_layers=1,
        )


def test_metrics_json_serializable(tmp_path, dev_rows):
    X, y = dev_rows
    model, metrics = freeze_qml_model(
        X[:200], y[:200], model_id="x",
        training_note="t", steps=3, n_layers=1, max_train_rows=200,
    )
    s = json.dumps(metrics)
    assert "variational_quantum_circuit" in s
