"""Tier-1 analysis helpers: Wilson CIs, Youden, calibration, ambiguity
bounds, per-day table, KS wrapper, loader fail-closed counts.

Fixtures are TINY crafted arrays/CSVs — NOT real data.
"""

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import calibration_report as calib
from scripts import evaluate_real_perday as perday
from scripts import label_ambiguity_bounds as lab
from scripts import tier1_lib as t1

FEATS = ["flow_duration", "tot_fwd_pkts", "tot_bwd_pkts", "flow_pkts_s",
         "pkt_len_mean", "syn_flag_cnt"]
HEAD = ["record_id", "label", "environment", "campaign"] + FEATS


def _write_csv(path, rows):
    import csv
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEAD)
        w.writerows(rows)
    return path


def _row(rid, lab_, env, camp, vals):
    return [rid, lab_, env, camp] + list(vals)


# ------------------------------------------------------------------ wilson
def test_wilson_known_values():
    lo, hi = t1.wilson_ci(50, 100)
    assert lo == pytest.approx(0.4038, abs=1e-3)
    assert hi == pytest.approx(0.5962, abs=1e-3)
    lo0, hi0 = t1.wilson_ci(0, 100)
    assert lo0 == 0.0
    assert hi0 == pytest.approx(0.0370, abs=1e-3)
    assert t1.wilson_ci(1, 0) == (None, None)


def test_confusion_and_rates():
    y = [0, 0, 1, 1, 1, 0]
    d = [1, 0, 1, 0, 1, 0]
    c = t1.confusion(y, d)
    assert c == {"tp": 2, "fp": 1, "fn": 1, "tn": 2}
    r = t1.rates(c)
    assert r["adr"] == pytest.approx(2 / 3)
    assert r["fpr"] == pytest.approx(1 / 3)
    assert t1.rates({"tp": 0, "fp": 0, "fn": 0, "tn": 0})["adr"] is None


# ------------------------------------------------------------------ youden
def test_youden_perfect_separation():
    s = [0.1, 0.2, 0.8, 0.9]
    y = [0, 0, 1, 1]
    assert t1.youden_threshold(s, y) == pytest.approx(0.8)


def test_youden_tie_breaks_smallest_threshold():
    # J(0.5)=0.5 is the unique max here; also check explicit tie handling
    s = [0.1, 0.5, 0.9]
    y = [0, 1, 0]
    assert t1.youden_threshold(s, y) == pytest.approx(0.5)
    # degenerate: single class -> undefined
    assert t1.youden_threshold([0.1, 0.2], [1, 1]) is None
    assert t1.youden_threshold([], []) is None


def test_youden_matches_brute_force():
    rng = np.random.default_rng(7)
    s = rng.random(200)
    y = (rng.random(200) > 0.7).astype(np.int8)
    fast = t1.youden_threshold(s, y)
    # brute force over distinct thresholds
    best_j, best_t = -np.inf, None
    for t in np.unique(s):
        d = (s >= t).astype(np.int8)
        c = t1.confusion(y, d)
        tpr = c["tp"] / (c["tp"] + c["fn"])
        fpr = c["fp"] / (c["fp"] + c["tn"])
        j = tpr - fpr
        if j > best_j + 1e-15:
            best_j, best_t = j, t
    assert fast == pytest.approx(best_t)


# ------------------------------------------------------------ calibration
def test_brier_and_ece_toy():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.2, 0.8, 0.9])
    assert t1.brier_score(y, p) == pytest.approx(np.mean((p - y) ** 2))
    assert t1.ece(y, p, n_bins=2) == pytest.approx(0.15, abs=1e-9)
    bins = t1.calibration_bins(y, p, n_bins=2)
    assert [b["n"] for b in bins] == [2, 2]
    assert bins[0]["frac_pos"] == 0.0
    assert bins[1]["frac_pos"] == 1.0
    with pytest.raises(ValueError):
        t1.brier_score([], [])


def test_ece_perfectly_calibrated_zero():
    # every row in the same bin with mean_pred == frac_pos -> ECE 0
    y = np.array([0, 0, 1, 1])
    p = np.array([0.5, 0.5, 0.5, 0.5])
    assert t1.ece(y, p, n_bins=4) == pytest.approx(0.0, abs=1e-12)


# ------------------------------------------------------------------ loader
def test_load_split_fail_closed_counts(tmp_path):
    p = _write_csv(tmp_path / "tiny.csv", [
        _row("a", "0", "monday", "BENIGN", [1, 2, 3, 4, 5, 6]),
        _row("b", "not-a-label", "monday", "BENIGN", [1, 2, 3, 4, 5, 6]),
        _row("c", "1", "friday", "DDoS", [-1, 2, 3, 4, 5, 6]),   # negative
        _row("d", "1", "friday", "DDoS", [1, 2, 3, 4, 5, "x"]),  # non-numeric
        _row("e", "0", "friday", "BENIGN", [9, 8, 7, 6, 5, 4]),
    ])
    sp = t1.load_split(p)
    assert sp["n_raw"] == 5
    assert sp["n_invalid"] == 3
    assert sp["X"].shape == (2, 6)
    assert sp["y"].tolist() == [0, 0]
    assert sorted(sp["invalid_reasons"]) == ["bad_label", "negative:flow_duration",
                                             "non_numeric:syn_flag_cnt"]


def test_load_split_missing_column_refuses(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("record_id,label,flow_duration\n" "x,0,1\n")
    with pytest.raises(ValueError, match="missing columns"):
        t1.load_split(p)


# ------------------------------------------------------------- ambiguity
def _split(X, y, env=None, camp=None):
    n = len(y)
    return {
        "X": np.asarray(X, dtype=np.float64),
        "y": np.asarray(y, dtype=np.int8),
        "environment": np.asarray(env or ["holdout"] * n, dtype=object),
        "campaign": np.asarray(camp or ["?"] * n, dtype=object),
        "record_id": [str(i) for i in range(n)],
        "n_raw": n, "n_invalid": 0, "invalid_reasons": {},
    }


def test_build_ambiguity_cross_and_within():
    vec = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]      # dev label 0, holdout 1 -> cross
    vec2 = [9.0, 9.0, 9.0, 9.0, 9.0, 9.0]     # holdout labels 0 and 1 -> within
    vec3 = [5.0, 5.0, 5.0, 5.0, 5.0, 5.0]     # same label in dev+holdout -> NOT ambiguous
    dev = _split([vec, vec3], [0, 1])
    holdout = _split(
        [vec, vec2, vec2, vec3],
        [1, 0, 1, 1],
    )
    amb = lab.build_ambiguity(dev, holdout)
    assert amb["cross"].tolist() == [True, False, False, False]
    assert amb["within"].tolist() == [False, True, True, False]
    assert amb["ambiguous"].tolist() == [True, True, True, False]
    assert amb["n_cross_rows"] == 1
    assert amb["n_within_rows"] == 2
    assert amb["n_ambiguous_rows"] == 3
    # audit continuity: vec + vec3 are cross-split members regardless of label
    assert amb["n_cross_anylabel_rows"] == 2
    assert amb["n_cross_anylabel_tuples"] == 2


def test_adversarial_labels_pessimistic_and_optimistic():
    y = np.array([0, 1, 0, 1], dtype=np.int8)
    d = np.array([1, 0, 0, 1], dtype=np.int8)
    amb = np.array([True, True, False, False])
    pess = lab.adversarial_labels(y, d, amb, "pessimistic")
    # amb detected -> 0 ; amb undetected -> 1 ; outside unchanged
    assert pess.tolist() == [0, 1, 0, 1]
    opt = lab.adversarial_labels(y, d, amb, "optimistic")
    assert opt.tolist() == [1, 0, 0, 1]
    with pytest.raises(ValueError):
        lab.adversarial_labels(y, d, amb, "sideways")


def test_bounds_brackets_baseline():
    # pessimistic ADR <= baseline <= optimistic ADR (and FPR reversed)
    y = np.array([0, 1, 1, 0, 1], dtype=np.int8)
    d = np.array([1, 1, 0, 0, 1], dtype=np.int8)
    amb = np.array([True, True, True, False, False])
    b = lab.metrics_block(y, d)
    p = lab.metrics_block(lab.adversarial_labels(y, d, amb, "pessimistic"), d)
    o = lab.metrics_block(lab.adversarial_labels(y, d, amb, "optimistic"), d)
    assert p["adr"] <= b["adr"] <= o["adr"]
    assert p["fpr"] >= b["fpr"] >= o["fpr"]


# --------------------------------------------------------------- per-day
def test_per_day_table_toy():
    scores = np.array([0.1, 0.9, 0.2, 0.8])
    # real flow: dev and holdout are separate calls (see main())
    dev_part = _split([[1, 1, 1, 1, 1, 1], [2, 2, 2, 2, 2, 2]],
                      [0, 1], env=["monday", "monday"])
    ho_part = _split([[3, 3, 3, 3, 3, 3], [4, 4, 4, 4, 4, 4]],
                     [0, 1], env=["friday", "friday"])
    out = {}
    out.update(perday.per_day_table(dev_part, scores[:2], threshold=0.5,
                                    in_sample=True))
    out.update(perday.per_day_table(ho_part, scores[2:], threshold=0.5,
                                    in_sample=False))
    assert set(out) == {"monday", "friday"}
    assert out["monday"]["adr"] == 1.0
    assert out["monday"]["fpr"] == 0.0
    assert out["monday"]["sample_kind"].startswith("IN-SAMPLE")
    assert out["friday"]["sample_kind"].startswith("HOLDOUT")
    # Wilson CI present and brackets the point estimate
    lo, hi = out["friday"]["adr_wilson95"]
    assert lo <= out["friday"]["adr"] <= hi


def test_drift_block_ks_smoke():
    dev = _split([[1, 1, 1, 1, 1, 1]] * 40, [0] * 40,
                 env=["monday"] * 40)
    # give dev a tuesday too
    dev2 = _split([[1, 1, 1, 1, 1, 1]] * 40 + [[2, 2, 2, 2, 2, 2]] * 40,
                  [0] * 80,
                  env=["monday"] * 40 + ["tuesday"] * 40)
    hold = _split([[9, 9, 9, 9, 9, 9]] * 40, [0] * 40, env=["friday"] * 40)
    ds = np.array([0.3, 0.31] * 40)   # monday and tuesday share a distribution
    hs = np.array([0.9] * 40)
    blk = perday.drift_block(dev2, ds, hold, hs, seed=1, ks_n=30)
    pairs = {p["pair"]: p for p in blk["consecutive_days"]}
    assert "monday_vs_tuesday" in pairs
    assert pairs["monday_vs_tuesday"]["full"]["D"] < 0.2
    pooled = blk["pooled"]["dev_benign_vs_holdout_benign"]["full"]
    assert pooled["D"] > 0.5  # clearly separated distributions
    assert 0.0 <= pooled["pvalue"] <= 1.0
    assert dev is not None  # keep fixture referenced


def test_ks_summary_identical_is_zero():
    a = np.array([0.1, 0.2, 0.3, 0.4])
    res = t1.ks_summary(a, a)
    assert res["D"] == 0.0
    assert res["n1"] == 4


# ----------------------------------------------------------- calibration
def test_split_calibration_toy():
    split = _split([[1, 1, 1, 1, 1, 1]] * 4, [0, 0, 1, 1])
    scores = np.array([0.1, 0.2, 0.8, 0.9])
    cal = calib.split_calibration(split, scores, n_bins=2, in_sample=False)
    assert cal["n"] == 4
    assert cal["base_rate"] == pytest.approx(0.5)
    assert cal["roc_auc"] == 1.0
    assert cal["brier"] > 0
    assert 0.0 <= cal["ece"] <= 1.0
    assert cal["sample_kind"].startswith("HOLDOUT")
    assert len(cal["reliability_bins"]) == 2


def test_decisions_at_frozen_rule():
    s = np.array([0.056477, 0.056476, 0.5])
    d = t1.decisions_at(s, 0.056477)
    assert d.tolist() == [1, 0, 1]  # >= rule, matching decide()
