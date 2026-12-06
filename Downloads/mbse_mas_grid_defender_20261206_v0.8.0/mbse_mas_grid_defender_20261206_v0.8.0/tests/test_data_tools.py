"""Data-governance tool tests: split audit, locked holdout, freeze, prereqs.

Fixture datasets are SYNTHETIC and exist only to exercise the tooling.
"""

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.ddos_detector import FrozenModel
from detection.evaluate import evaluate_locked, sha256_file
from detection.train import train_logistic_model
from scripts.curator_split_audit import audit, load_split
from scripts.verify_study_freeze import verify

FIX = ROOT / "data" / "fixtures"


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    m = train_logistic_model(model_id="test-fixture-model", seed=11, n_per_class=500)
    p = tmp_path_factory.mktemp("models") / "m.json"
    m.save(p)
    return p


# --------------------------------------------------------------------------
# curator split audit
# --------------------------------------------------------------------------
def test_split_audit_on_synthetic_fixtures():
    dev = load_split(FIX / "synthetic_dev.csv")
    hold = load_split(FIX / "synthetic_holdout.csv")
    rep = audit({"dev": dev, "holdout": hold})
    assert rep["splits"]["dev"]["missing_required_columns"] == []
    assert rep["splits"]["holdout"]["missing_required_columns"] == []
    assert rep["splits"]["dev"]["sha256"] != rep["splits"]["holdout"]["sha256"]
    assert rep["cross_split"]["exact_feature_tuple_overlaps"] == 0
    assert rep["cross_split"]["environment_overlap"] == {}
    assert rep["cross_split"]["campaign_overlap"] == {}
    assert rep["cross_split"]["shared_record_ids"] == []
    assert any("does NOT prove independence" in w for w in rep["interpretation"])


def test_split_audit_detects_duplicate_and_overlap(tmp_path):
    rows = [
        {"record_id": "r1", "label": "0", "environment": "e1", "campaign": "c1",
         **{n: "1.0" for n in
            ("flow_duration", "tot_fwd_pkts", "tot_bwd_pkts", "flow_pkts_s",
             "pkt_len_mean", "syn_flag_cnt")}},
        {"record_id": "r1", "label": "1", "environment": "e1", "campaign": "c1",
         **{n: "2.0" for n in
            ("flow_duration", "tot_fwd_pkts", "tot_bwd_pkts", "flow_pkts_s",
             "pkt_len_mean", "syn_flag_cnt")}},
    ]

    def write(name, data):
        p = tmp_path / f"{name}.csv"
        with open(p, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(data[0].keys()))
            w.writeheader()
            w.writerows(data)
        return p

    a = load_split(write("a", rows))
    b = load_split(write("b", rows))  # identical content
    rep = audit({"a": a, "b": b})
    assert rep["splits"]["a"]["duplicate_ids_within"] == ["r1"]
    assert rep["cross_split"]["shared_record_ids"] == ["r1"]
    assert rep["cross_split"]["environment_overlap"] == {"e1": ["a", "b"]}
    assert rep["cross_split"]["exact_feature_tuple_overlaps"] >= 1


def test_split_audit_flags_missing_columns(tmp_path):
    p = tmp_path / "bad.csv"
    p.write_text("record_id,flow_duration\n1,2\n")
    sp = load_split(p)
    rep = audit({"x": sp, "y": load_split(FIX / "synthetic_dev.csv")})
    missing = rep["splits"]["x"]["missing_required_columns"]
    assert "pkt_len_mean" in missing and "syn_flag_cnt" in missing


# --------------------------------------------------------------------------
# locked holdout scoring
# --------------------------------------------------------------------------
def test_locked_scoring_reports_metrics(model):
    report = evaluate_locked(
        model_path=model, csv_path=FIX / "synthetic_holdout.csv",
        expected_model_sha256=sha256_file(model),
        benign_exposure_hours=2.0,
    )
    assert "error" not in report
    assert report["n_scored"] == 800
    assert report["n_unscored"] == 0
    assert report["events_total"] == 8
    assert report["events_detected"] == 8
    assert report["false_alerts_per_hour"] is not None
    # This is SYNTHETIC tool-validation output - never a performance claim.
    assert "SYNTHETIC" in report["model_training_note"]
    assert report["promotion"].startswith("not_performed")


def test_locked_scoring_hash_mismatch_fails_closed(model):
    report = evaluate_locked(
        model_path=model, csv_path=FIX / "synthetic_holdout.csv",
        expected_model_sha256="00" * 32,
    )
    assert report["error"] == "model_hash_mismatch"


def test_locked_scoring_dataset_hash_mismatch(model):
    report = evaluate_locked(
        model_path=model, csv_path=FIX / "synthetic_holdout.csv",
        expected_dataset_sha256="11" * 32,
    )
    assert report["error"] == "dataset_hash_mismatch"


def test_locked_scoring_unscored_rows_reported(model):
    report = evaluate_locked(model_path=model,
                             csv_path=FIX / "synthetic_holdout_bad.csv")
    assert report["n_unscored"] == 3
    reasons = {u["reason"] for u in report["unscored"]}
    assert any("missing_value" in r for r in reasons)
    assert any("non_finite" in r for r in reasons)
    assert any("negative" in r for r in reasons)
    assert report["n_scored"] == 50


def test_locked_scoring_missing_columns(model, tmp_path):
    p = tmp_path / "missing.csv"
    p.write_text("record_id\n1\n")
    report = evaluate_locked(model_path=model, csv_path=p)
    assert report["error"] == "missing_columns"


def test_null_denominators_not_zero(model, tmp_path):
    # All-benign unlabeled dataset: attack rate must be null, not 0.
    p = tmp_path / "unlabeled.csv"
    fields = ["record_id", "label", "environment", "campaign", "event_id",
              "feature_time", "start_time",
              "flow_duration", "tot_fwd_pkts", "tot_bwd_pkts", "flow_pkts_s",
              "pkt_len_mean", "syn_flag_cnt"]
    with open(p, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerow({**{f: "" for f in fields}, "record_id": "u1",
                    "flow_duration": "1", "tot_fwd_pkts": "5",
                    "tot_bwd_pkts": "5", "flow_pkts_s": "2",
                    "pkt_len_mean": "100", "syn_flag_cnt": "1"})
    report = evaluate_locked(model_path=model, csv_path=p)
    assert report["attack_detection_rate"] is None
    assert report["confusion"]["fn"] == 0 and report["confusion"]["tp"] == 0
    # false alerts per hour: exposure not provided -> null
    assert report["false_alerts_per_hour"] is None


def test_locked_scoring_never_trains(model):
    before = FrozenModel.load(model)
    evaluate_locked(model_path=model, csv_path=FIX / "synthetic_holdout.csv")
    after = FrozenModel.load(model)
    assert before.weights == after.weights
    assert before.threshold == after.threshold


# --------------------------------------------------------------------------
# study freeze verification
# --------------------------------------------------------------------------
def test_verify_study_freeze_roundtrip(tmp_path, model):
    art = tmp_path / "artifact.json"
    art.write_text('{"a": 1}')
    digest = hashlib.sha256(art.read_bytes()).hexdigest()
    manifest = tmp_path / "freeze.json"
    manifest.write_text(json.dumps({
        "frozen_at_unix": 1733300000,
        "note": "test",
        "artifacts": [{"path": "artifact.json", "sha256": digest,
                       "role": "model"}],
    }))
    rep = verify(manifest, base_dir=tmp_path)
    assert rep["ok"] is True
    assert rep["artifacts"][0]["status"] == "match"
    assert "custody_caveat" in rep

    # Tamper -> mismatch
    art.write_text('{"a": 2}')
    rep2 = verify(manifest, base_dir=tmp_path)
    assert rep2["ok"] is False
    assert rep2["artifacts"][0]["status"] == "mismatch"

    # Missing artifact -> fail
    art.unlink()
    rep3 = verify(manifest, base_dir=tmp_path)
    assert rep3["ok"] is False
    assert rep3["artifacts"][0]["status"] == "missing"


def test_verify_freeze_bad_manifest(tmp_path):
    m = tmp_path / "m.json"
    m.write_text("{nope")
    rep = verify(m, base_dir=tmp_path)
    assert rep["ok"] is False and "error" in rep


# --------------------------------------------------------------------------
# prerequisite checker
# --------------------------------------------------------------------------
def test_prerequisite_checker_fails_when_gate_missing(tmp_path, monkeypatch):
    # Point ROOT checks at an empty tree: gate binary + Cargo.lock missing.
    from scripts import check_reproduction_prerequisites as checker
    monkeypatch.setattr(checker, "ROOT", tmp_path)
    report = checker.check()
    names = {r["name"]: r for r in report["required"]}
    assert names["gate_binary"]["ok"] is False
    assert names["cargo_lock"]["ok"] is False
    assert report["all_required_ok"] is False


@pytest.mark.skipif(
    not (ROOT / "grid_defender_core" / "target" / "debug" /
         "guarded_simulation").exists(),
    reason="gate binary not built yet - run `cargo build --locked --bins` "
           "(see README setup); check_reproduction_prerequisites.py reports "
           "this explicitly",
)
def test_prerequisite_checker_passes_on_real_tree():
    from scripts.check_reproduction_prerequisites import check
    report = check()
    # On a fully prepared workspace all required items are expected present.
    missing = [r["name"] for r in report["required"] if not r["ok"]]
    assert missing == [], f"missing prerequisites: {missing}"
