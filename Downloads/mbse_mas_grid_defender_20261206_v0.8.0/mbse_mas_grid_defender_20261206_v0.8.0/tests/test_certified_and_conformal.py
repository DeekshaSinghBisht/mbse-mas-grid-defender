"""Certified robustness + conformal threshold: exactness and rank tests.

Fixtures are TINY crafted arrays — NOT real data.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import certified_robustness as cr
from scripts import conformal_threshold as ct


# ----------------------------------------------------- certified bounds
def test_invert_g_matches_brute_force():
    rng = np.random.default_rng(3)
    for _ in range(20):
        d = 6
        abs_w = rng.random(d) + 0.05
        a = rng.random(d) * 5 + 0.1
        m = float(rng.random() * (np.sum(abs_w * a) * 0.99))
        e = float(cr._invert_g(abs_w, a, np.array([m]))[0])
        g = np.sum(abs_w * np.minimum(e, a))
        assert g == pytest.approx(m, rel=1e-9, abs=1e-12)


def test_invert_g_unreachable_is_inf():
    abs_w = np.array([1.0, 2.0])
    a = np.array([1.0, 1.0])          # max push = 1*1 + 2*1 = 3
    out = cr._invert_g(abs_w, a, np.array([3.0, 4.0]))
    assert np.isinf(out[0]) or out[0] == pytest.approx(3.0)
    assert np.isinf(out[1])
    assert cr._invert_g(abs_w, a, np.array([0.0]))[0] == 0.0


def test_certified_bounds_brute_force_1d():
    # single feature: w=2, scale=10, mean=100; x=110 => z = b + 2*1 = b+2
    X = np.array([[110.0]])
    means = np.array([100.0])
    scales = np.array([10.0])
    Z = (X - means) / scales
    w = np.array([2.0])
    b = 5.0
    z = np.array([b + Z[0] @ w])            # 7.0
    z_thr = 6.0
    res = cr.certified_bounds(X, Z, z, w, scales, eps=0.25, z_thr=z_thr)
    # push-down: min(eps*s, x) = min(2.5, 110) = 2.5 -> delta = -2*2.5/10
    assert res["z_min"][0] == pytest.approx(7.0 - 0.5)
    # push-up: eps*s = 2.5 -> delta = +2*2.5/10
    assert res["z_max"][0] == pytest.approx(7.0 + 0.5)
    # radius down (detected flow): push 1.0 => 2*(min(e*10,110)/10)=1 => e=0.5
    assert res["eps_down"][0] == pytest.approx(0.5)
    # already detected: no push needed to "reach" the threshold upward
    assert res["eps_up"][0] == 0.0

    # undetected twin: b=3 => z=5 < z_thr=6; radius up = 0.5, down = 0
    z2 = np.array([3.0 + Z[0] @ w])
    res2 = cr.certified_bounds(X, Z, z2, w, scales, eps=0.25, z_thr=z_thr)
    assert res2["eps_up"][0] == pytest.approx(0.5)
    assert res2["eps_down"][0] == 0.0
    assert res2["z_max"][0] == pytest.approx(5.0 + 0.5)


def test_certified_bounds_clamp_at_zero():
    # feature near 0: push-down limited by x itself (raw >= 0)
    X = np.array([[1.0]])
    means = np.array([0.0])
    scales = np.array([10.0])
    Z = (X - means) / scales
    w = np.array([2.0])
    z = np.array([0.2 + 2.0 * 0.1])          # b=0.2, z=0.4
    # max push-down = 2 * min(eps*10, 1)/10 <= 2*0.1 = 0.2
    res = cr.certified_bounds(X, Z, z, w, scales, eps=5.0, z_thr=0.3)
    assert res["z_min"][0] == pytest.approx(0.2)   # clamp binds at x=0
    assert res["z_min"][0] < 0.3                   # flippable (margin 0.1 < 0.2)
    assert res["eps_down"][0] == pytest.approx(0.05)
    # threshold at/below the clamp floor => never flippable
    res2 = cr.certified_bounds(X, Z, z, w, scales, eps=5.0, z_thr=0.2)
    assert res2["z_min"][0] == pytest.approx(0.2)
    assert res2["z_min"][0] >= 0.2
    assert np.isinf(res2["eps_down"][0])


def test_worst_case_is_exact_by_random_sampling():
    # random perturbations within the ball never beat the closed form
    rng = np.random.default_rng(11)
    n, d = 50, 6
    X = rng.random((n, d)) * 100
    means = rng.random(d) * 50
    scales = rng.random(d) * 20 + 1.0
    w = rng.normal(size=d)
    b = 0.5
    Z = (X - means) / scales
    z = b + Z @ w
    z_thr = 0.0
    eps = 0.3
    res = cr.certified_bounds(X, Z, z, w, scales, eps, z_thr)
    for _ in range(200):
        dx = rng.uniform(-1, 1, size=(n, d)) * eps * scales
        Xp = np.maximum(X + dx, 0.0)          # respect validity
        zp = b + ((Xp - means) / scales) @ w
        assert np.all(zp >= res["z_min"] - 1e-9)
        assert np.all(zp <= res["z_max"] + 1e-9)


# ------------------------------------------------------- conformal rank
def test_conformal_quantile_matches_order_stat():
    rng = np.random.default_rng(5)
    s = rng.random(1000)
    k, t = ct.conformal_threshold(s, alpha=0.05)
    s_sorted = np.sort(s)
    assert k == int(np.ceil((1000 + 1) * (1 - 0.05)))
    assert t == pytest.approx(s_sorted[k - 1])
    # guarantee bound: (n+1-k)/(n+1) <= alpha
    assert (1000 + 1 - k) / (1000 + 1) <= 0.05 + 1e-15


def test_conformacharacterizes_empirical_fpr():
    # exchangeable: empirical exceedance rate on fresh draws <= alpha-ish
    rng = np.random.default_rng(6)
    cal = rng.random(20000)
    test = rng.random(20000)
    _, t = ct.conformal_threshold(cal, alpha=0.01)
    emp = float(np.mean(test >= t))
    assert emp <= 0.013          # within sampling noise of alpha=0.01


def test_conformal_alpha_bounds_and_errors():
    s = np.linspace(0, 1, 101)
    k, t = ct.conformal_threshold(s, alpha=0.5)
    assert 0 < k <= 101
    with pytest.raises(ValueError):
        ct.conformal_threshold(s, alpha=0.0)
    with pytest.raises(ValueError):
        ct.conformal_threshold([], alpha=0.01)
    # alpha so small that k > n: clamp to max score, bound still reported
    k2, t2 = ct.conformal_threshold(s, alpha=1e-9)
    assert k2 == 101
    assert t2 == pytest.approx(1.0)


def test_cost_curve_monotone_in_false_alert_weight():
    # higher weight on FP -> optimal threshold should not decrease
    y = np.array([0] * 100 + [1] * 100)
    scores = np.concatenate([rng_scores(100, 0.0, 0.4),
                             rng_scores(100, 0.6, 1.0)])
    t1 = ct.best_cost_threshold(y, scores, fp_weight=0.1)
    t2 = ct.best_cost_threshold(y, scores, fp_weight=0.9)
    assert t2 >= t1


def rng_scores(n, lo, hi):
    rng = np.random.default_rng(int(lo * 1000 + n))
    return rng.uniform(lo, hi, size=n)
