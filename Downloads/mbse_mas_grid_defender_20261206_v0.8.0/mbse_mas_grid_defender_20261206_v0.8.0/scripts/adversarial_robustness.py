#!/usr/bin/env python3
"""
Adversarial robustness testing for the QML VQC DDoS detector.

Implements FGSM (Fast Gradient Sign Method) and PGD (Projected Gradient
Descent) attacks against the PennyLane VQC, measuring how easily input
perturbations flip detector decisions.

Honest limitations:
- CPU-simulator QML gradient computation is slow; tests use small subsets.
- Gradients computed via PennyLane parameter-shift (autograd interface).
- No claim of certified robustness; this is empirical attack success rate.
- Results on synthetic fixtures only; real-data adversarial testing is
  future work (compute-bound).
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

# Allow running as a script: scripts/adversarial_robustness.py
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np

from detection.qml_detector import (
    QMLModel,
    _build_circuit,
    decide_qml,
    score_qml,
    standardize,
)
from detection.features import FEATURE_ORDER


def _clip_features(
    x_std: list[float], means: tuple[float, ...], scales: tuple[float, ...]
) -> list[float]:
    """Clip standardized features to [-3, 3] sigma to stay in-distribution."""
    return [min(3.0, max(-3.0, v)) for v in x_std]


def _qml_output(
    model: QMLModel,
    x_std: list[float],
) -> float | None:
    """Compute QML attack probability for a standardized input row."""
    scores = score_qml(model, [x_std])
    s = scores[0]
    return s if s is not None else None


def _numeric_gradient(
    model: QMLModel,
    x_std: list[float],
    eps: float = 1e-3,
) -> list[float]:
    """Estimate d(attack_probability)/d(x) via central finite differences.

    Used for FGSM/PGD attacks since PennyLane autograd input gradients
    have interface issues on CPU simulator.
    """
    n = len(x_std)
    grad = [0.0] * n
    base_prob = _qml_output(model, x_std)
    if base_prob is None:
        return grad

    for j in range(n):
        x_plus = list(x_std)
        x_minus = list(x_std)
        x_plus[j] += eps
        x_minus[j] -= eps
        p_plus = _qml_output(model, x_plus)
        p_minus = _qml_output(model, x_minus)
        if p_plus is not None and p_minus is not None:
            grad[j] = (p_plus - p_minus) / (2.0 * eps)
        else:
            grad[j] = 0.0
    return grad


def _fgsm_perturbation(
    model: QMLModel,
    x_std: list[float],
    y_true: int,
    epsilon: float,
) -> list[float]:
    """One-step FGSM adversarial perturbation on standardized features.

    Uses finite-difference gradient of attack probability w.r.t. input
    features, then perturbs x in the direction that increases the attack
    score (for y_true=0 benign -> push toward attack) or decreases it
    (for y_true=1 attack -> push toward benign).
    """
    grad = _numeric_gradient(model, x_std)
    grad_np = np.asarray(grad)

    # Target direction:
    # y_true=0 (benign): increase attack prob -> follow +grad
    # y_true=1 (attack): decrease attack prob -> follow -grad
    if y_true == 0:
        direction = np.sign(grad_np)
    else:
        direction = -np.sign(grad_np)

    x_adv = np.array(x_std) + epsilon * direction
    x_adv = _clip_features(x_adv.tolist(), model.means, model.scales)
    return x_adv


def _pgd_perturbation(
    model: QMLModel,
    x_std: list[float],
    y_true: int,
    epsilon: float,
    steps: int = 10,
    step_size: float | None = None,
) -> list[float]:
    """Iterative PGD adversarial perturbation on standardized features.

    Multi-step FGSM with projection back onto the epsilon-ball around
    the original point and clipping to [-3, 3] sigma.
    """
    import pennylane as qml
    from pennylane import numpy as pnp

    if step_size is None:
        step_size = epsilon / steps

    x_orig = np.array(x_std)
    x_adv = np.array(x_std)

    for _ in range(steps):
        x_current = x_adv.tolist()
        # Compute gradient at current point
        x_adv_list = _fgsm_perturbation(
            model, x_current, y_true, step_size
        )
        # PGD: take the step, then project onto epsilon-ball around x_orig
        delta = np.array(x_adv_list) - x_orig
        delta_norm = np.linalg.norm(delta, ord=np.inf)
        if delta_norm > epsilon:
            delta = delta * (epsilon / delta_norm)
        x_adv = x_orig + delta
        x_adv = np.clip(x_adv, -3.0, 3.0)

    return x_adv.tolist()


def evaluate_robustness(
    model: QMLModel,
    X_std: list[list[float]],
    y: list[int],
    epsilon: float = 0.1,
    attack: str = "fgsm",
    pgd_steps: int = 10,
    max_samples: int = 50,
    seed: int = 20261206,
) -> dict[str, Any]:
    """Evaluate adversarial robustness on a subset of samples.

    Returns attack success rate, accuracy before/after, and per-sample
    results.
    """
    rng = random.Random(seed)
    n = len(X_std)
    if n == 0:
        return {"error": "empty dataset"}

    # Subsample for speed (QML gradient computation is slow on CPU)
    indices = rng.sample(range(n), min(max_samples, n))

    # Baseline predictions
    X_subset = [X_std[i] for i in indices]
    y_subset = [y[i] for i in indices]
    baseline_scores = score_qml(model, X_subset)
    baseline_decisions = decide_qml(model, baseline_scores)

    correct_before = 0
    attacked_success = 0
    attacked_total = 0
    per_sample: list[dict[str, Any]] = []

    for idx, x_std, y_true, base_score, base_decision in zip(
        indices, X_subset, y_subset, baseline_scores, baseline_decisions
    ):
        if base_score is None:
            continue

        base_correct = bool(base_decision == (y_true == 1))
        if base_correct:
            correct_before += 1

        # Generate adversarial example
        if attack == "fgsm":
            x_adv_std = _fgsm_perturbation(model, x_std, y_true, epsilon)
        elif attack == "pgd":
            x_adv_std = _pgd_perturbation(
                model, x_std, y_true, epsilon, pgd_steps
            )
        else:
            raise ValueError(f"unknown attack: {attack}")

        # Score adversarial example
        adv_scores = score_qml(model, [x_adv_std])
        adv_decision = decide_qml(model, adv_scores)[0]

        attack_succeeded = bool(
            base_correct and adv_decision is not None and adv_decision != base_decision
        )
        if attack_succeeded:
            attacked_success += 1
        if base_correct:
            attacked_total += 1

        per_sample.append(
            {
                "sample_idx": idx,
                "y_true": y_true,
                "base_score": base_score,
                "base_decision": base_decision,
                "base_correct": base_correct,
                "adv_score": adv_scores[0],
                "adv_decision": adv_decision,
                "attack_success": attack_succeeded,
                "epsilon": epsilon,
                "attack": attack,
            }
        )

    accuracy_before = correct_before / len(indices) if indices else 0.0
    asr = attacked_success / attacked_total if attacked_total else 0.0

    return {
        "attack": attack,
        "epsilon": epsilon,
        "pgd_steps": pgd_steps,
        "n_tested": len(indices),
        "n_correct_before": correct_before,
        "accuracy_before": round(accuracy_before, 4),
        "attack_successes": attacked_success,
        "attack_total_correct": attacked_total,
        "attack_success_rate": round(asr, 4),
        "per_sample": per_sample,
    }


def run_epsilon_sweep(
    model: QMLModel,
    X_std: list[list[float]],
    y: list[int],
    epsilons: list[float],
    attack: str = "fgsm",
    max_samples: int = 30,
    seed: int = 20261206,
) -> list[dict[str, Any]]:
    """Run robustness evaluation across multiple epsilon values."""
    results = []
    for eps in epsilons:
        result = evaluate_robustness(
            model, X_std, y, epsilon=eps, attack=attack,
            max_samples=max_samples, seed=seed,
        )
        results.append(result)
    return results


def load_data_from_csv(path: Path) -> tuple[list[list[float]], list[int]]:
    """Load standardized features and labels from a prepared CSV."""
    import csv

    X: list[list[float]] = []
    y: list[int] = []
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            features = [float(row[f]) for f in FEATURE_ORDER]
            X.append(features)
            y.append(int(row["label"]))
    return X, y


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Adversarial robustness testing for QML VQC detector"
    )
    ap.add_argument(
        "--model",
        required=True,
        help="Path to frozen QML model JSON",
    )
    ap.add_argument(
        "--data",
        required=True,
        help="Path to prepared CSV with standardized features + labels",
    )
    ap.add_argument(
        "--attack",
        choices=["fgsm", "pgd"],
        default="fgsm",
        help="Attack type",
    )
    ap.add_argument(
        "--epsilon",
        type=float,
        default=0.1,
        help="Perturbation budget (sigma units)",
    )
    ap.add_argument(
        "--epsilons",
        type=str,
        default="0.05,0.1,0.2",
        help="Comma-separated epsilon sweep values",
    )
    ap.add_argument(
        "--pgd-steps",
        type=int,
        default=10,
        help="PGD iterations",
    )
    ap.add_argument(
        "--max-samples",
        type=int,
        default=30,
        help="Max samples per evaluation (QML gradients are slow)",
    )
    ap.add_argument(
        "--seed",
        type=int,
        default=20261206,
        help="RNG seed",
    )
    ap.add_argument(
        "--out",
        required=True,
        help="Output JSON path",
    )
    args = ap.parse_args()

    model = QMLModel.load(Path(args.model))
    X_raw, y = load_data_from_csv(Path(args.data))

    # Standardize using model's stored means/scales
    X_std = standardize(X_raw, model.means, model.scales)

    epsilons = [float(e.strip()) for e in args.epsilons.split(",")]

    if len(epsilons) == 1:
        result = evaluate_robustness(
            model, X_std, y, epsilon=args.epsilon, attack=args.attack,
            pgd_steps=args.pgd_steps, max_samples=args.max_samples,
            seed=args.seed,
        )
        results = [result]
    else:
        results = run_epsilon_sweep(
            model, X_std, y, epsilons=epsilons, attack=args.attack,
            max_samples=args.max_samples, seed=args.seed,
        )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(results, fh, indent=2)

    print(f"Adversarial robustness results saved to {out_path}")
    for r in results:
        print(
            f"  eps={r['epsilon']} attack={r['attack']} "
            f"ASR={r['attack_success_rate']:.4f} "
            f"({r['attack_successes']}/{r['attack_total_correct']}) "
            f"acc_before={r['accuracy_before']:.4f} "
            f"n_tested={r['n_tested']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
