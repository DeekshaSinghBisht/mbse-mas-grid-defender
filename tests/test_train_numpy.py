"""Numpy training path: parity with the pure-python fit + freeze determinism."""

import random

from detection.train import (
    fit_logistic,
    fit_logistic_numpy,
    freeze_logistic_model,
)


def _toy(n=240, seed=7):
    rng = random.Random(seed)
    X = [[rng.uniform(-2, 2) for _ in range(6)] for _ in range(n)]
    y = [1 if sum(r) + 0.3 * r[0] > 0 else 0 for r in X]
    return X, y


def test_numpy_parity_with_pure_python():
    X, y = _toy()
    w1, b1 = fit_logistic(X, y, epochs=80, lr=0.5)
    w2, b2 = fit_logistic_numpy(X, y, epochs=80, lr=0.5)
    assert abs(b1 - b2) < 1e-12
    assert max(abs(a - b) for a, b in zip(w1, w2)) < 1e-9


def test_freeze_deterministic_and_validated():
    X, y = _toy()
    m1, met1 = freeze_logistic_model(X, y, model_id="t1", training_note="n")
    m2, met2 = freeze_logistic_model(X, y, model_id="t1", training_note="n")
    assert m1.weights == m2.weights
    assert m1.threshold == m2.threshold
    assert met1["n_train"] + met1["n_val"] == len(X)
    assert 0.0 <= m1.threshold <= 1.0
    # validation metrics consistent
    tp, fn = met1["val_tp"], met1["val_fn"]
    if tp + fn:
        assert 0.0 <= met1["val_tpr"] <= 1.0


def test_freeze_rejects_empty():
    import pytest
    with pytest.raises(ValueError):
        freeze_logistic_model([], [], model_id="x", training_note="n")
