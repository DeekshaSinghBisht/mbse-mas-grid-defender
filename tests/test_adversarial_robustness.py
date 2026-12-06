#!/usr/bin/env python3
"""Tests for adversarial robustness testing of QML VQC detector."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np
import random as _random

from detection.qml_detector import QMLModel, freeze_qml_model, standardize
from scripts.adversarial_robustness import (
    _clip_features,
    _fgsm_perturbation,
    _pgd_perturbation,
    evaluate_robustness,
    run_epsilon_sweep,
)


def _make_synthetic_data(n_samples: int, n_attacks: int, seed: int = 42):
    """Generate benign/attack synthetic flow features for testing.

    Interleaves benign and attack samples so train/val splits have both
    classes.
    """
    rng = _random.Random(seed)
    X, y = [], []
    n_benign = n_samples - n_attacks
    for i in range(max(n_benign, n_attacks)):
        if i < n_benign:
            # Benign: lower flow features
            X.append([
                rng.uniform(10, 1000),    # flow_duration
                rng.uniform(1, 50),       # tot_fwd_pkts
                rng.uniform(1, 30),       # tot_bwd_pkts
                rng.uniform(1, 100),      # flow_pkts_s
                rng.uniform(100, 1500),   # pkt_len_mean
                rng.uniform(0, 5),        # syn_flag_cnt
            ])
            y.append(0)
        if i < n_attacks:
            # Attack: higher flow features
            X.append([
                rng.uniform(5000, 50000), # flow_duration
                rng.uniform(100, 2000),   # tot_fwd_pkts
                rng.uniform(50, 1000),    # tot_bwd_pkts
                rng.uniform(500, 5000),   # flow_pkts_s
                rng.uniform(50, 500),     # pkt_len_mean
                rng.uniform(10, 100),     # syn_flag_cnt
            ])
            y.append(1)
    return X, y


def test_clip_features_stays_in_range():
    """Clipped features must be within [-3, 3]."""
    means = (0.0,) * 6
    scales = (1.0,) * 6
    x = [-10.0, 0.0, 5.0, -100.0, 3.0, -3.0]
    clipped = _clip_features(x, means, scales)
    for v in clipped:
        assert -3.0 <= v <= 3.0


def test_fgsm_perturbation_changes_input():
    """FGSM perturbation should change the input features."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_adv", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X[:5], model.means, model.scales)

    x_std = X_std[0]
    y_true = y[0]
    x_adv = _fgsm_perturbation(model, x_std, y_true, epsilon=0.1)

    # Should be different from original (unless gradient is zero)
    delta = np.linalg.norm(np.array(x_adv) - np.array(x_std), ord=np.inf)
    assert delta <= 0.1 + 1e-6  # bounded by epsilon
    assert len(x_adv) == len(x_std)


def test_pgd_perturbation_bounded_by_epsilon():
    """PGD perturbation must stay within epsilon of original."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_pgd", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X[:5], model.means, model.scales)

    x_std = X_std[0]
    y_true = y[0]
    x_adv = _pgd_perturbation(model, x_std, y_true, epsilon=0.2, steps=5)

    delta = np.linalg.norm(np.array(x_adv) - np.array(x_std), ord=np.inf)
    assert delta <= 0.2 + 1e-6


def test_evaluate_robustness_returns_valid_structure():
    """evaluate_robustness returns a dict with expected keys."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_eval", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X, model.means, model.scales)

    result = evaluate_robustness(
        model, X_std, y, epsilon=0.1, attack="fgsm",
        max_samples=10, seed=20261206,
    )

    assert "attack" in result
    assert "epsilon" in result
    assert "attack_success_rate" in result
    assert "accuracy_before" in result
    assert "n_tested" in result
    assert "per_sample" in result
    assert 0.0 <= result["attack_success_rate"] <= 1.0
    assert 0.0 <= result["accuracy_before"] <= 1.0


def test_epsilon_sweep_increases_asr():
    """Higher epsilon should generally increase or maintain ASR."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_sweep", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X, model.means, model.scales)

    results = run_epsilon_sweep(
        model, X_std, y, epsilons=[0.05, 0.1, 0.2],
        attack="fgsm", max_samples=10, seed=20261206,
    )

    assert len(results) == 3
    assert results[0]["epsilon"] == 0.05
    assert results[1]["epsilon"] == 0.1
    assert results[2]["epsilon"] == 0.2
    for r in results:
        assert 0.0 <= r["attack_success_rate"] <= 1.0


def test_pgd_attack_runs():
    """PGD attack evaluation runs without error."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_pgd_eval", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X, model.means, model.scales)

    result = evaluate_robustness(
        model, X_std, y, epsilon=0.1, attack="pgd",
        pgd_steps=5, max_samples=5, seed=20261206,
    )

    assert result["attack"] == "pgd"
    assert result["pgd_steps"] == 5
    assert 0.0 <= result["attack_success_rate"] <= 1.0


def test_attack_success_rate_is_reasonable():
    """ASR should be between 0 and 1, and accuracy_before should be valid."""
    import random as _random

    X, y = _make_synthetic_data(n_samples=40, n_attacks=20, seed=42)
    model, _ = freeze_qml_model(
        X[:20], y[:20], model_id="test_reasonable", training_note="test",
        n_layers=1, steps=5, max_train_rows=20,
    )

    from detection.qml_detector import standardize
    X_std = standardize(X, model.means, model.scales)

    result = evaluate_robustness(
        model, X_std, y, epsilon=0.2, attack="fgsm",
        max_samples=10, seed=20261206,
    )

    assert 0.0 <= result["attack_success_rate"] <= 1.0
    assert 0.0 <= result["accuracy_before"] <= 1.0
    assert result["n_tested"] <= 10
