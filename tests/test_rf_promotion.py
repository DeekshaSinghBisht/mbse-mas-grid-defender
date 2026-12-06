"""RF in-domain promotion package integrity (claim C36, I-019 §6a).

File-level checks only (no retrain — the retrain is deterministic and
self-verifying inside scripts/evaluate_rf_in_domain.py).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIDECAR = ROOT / "results/frozen_models/rf_in_domain_cicids2017.json"
REPORT = ROOT / "results/rf_in_domain_promotion.json"

EXPECTED_THR = 0.2483629050513753
EXPECTED_FP = 1483


def test_sidecar_schema_and_anchors():
    assert SIDECAR.exists(), "freeze sidecar missing — rerun evaluate_rf_in_domain"
    s = json.loads(SIDECAR.read_text())
    assert s["kind"] == "random_forest"
    assert s["threshold"] == EXPECTED_THR
    assert "in-domain" in s["scope"] and "transfer" in s["scope"]
    assert s["holdout_metrics"]["confusion"]["fp"] == EXPECTED_FP
    assert s["recipe"]["n_estimators"] == 200
    assert s["seed"] == 20261204
    assert "APPROVED" in s["approved"]


def test_report_cross_check_and_scope():
    assert REPORT.exists(), "promotion report missing"
    r = json.loads(REPORT.read_text())
    assert r["threshold_reproduces_baseline"] is True
    assert r["cross_dataset_cross_check"]["ok"] is True
    assert r["threshold"] == EXPECTED_THR
    fpr = r["holdout_metrics"]["fpr"]
    assert 0.0048 <= fpr <= 0.0055, fpr
    adr = r["holdout_metrics"]["adr"]
    assert adr >= 0.993, adr
    # calibration present and sane
    assert r["calibration"]["holdout"]["ece"] < 0.05
    # ambiguity re-check ran with the I-017 row count
    assert r["ambiguity_recheck"]["n_ambiguous_rows"] == 102332
    # governance scope strings
    assert "APPROVED" in r["promotion"]["in_domain_cicids2017"]
    assert "REJECTED" in r["promotion"]["transfer_general"]
    assert "logistic" in r["promotion"]["certified_reference"]
