"""Network-flow detector tests: schema, frozen model, scoring, unscored rows."""

import json
from pathlib import Path

import pytest

from detection.ddos_detector import FrozenModel, decide, score
from detection.features import (
    FEATURE_ORDER,
    FeatureError,
    extract_features,
    read_csv_rows,
    standardize,
    validate_feature_values,
)
from detection.train import fit_logistic, generate_synthetic_flows, train_logistic_model


def test_feature_order_frozen():
    assert FEATURE_ORDER == (
        "flow_duration", "tot_fwd_pkts", "tot_bwd_pkts",
        "flow_pkts_s", "pkt_len_mean", "syn_flag_cnt",
    )


def test_validate_feature_values_ok():
    row = {name: "1.5" for name in FEATURE_ORDER}
    vals, reason = validate_feature_values(row)
    assert reason == "ok"
    assert len(vals) == 6


@pytest.mark.parametrize("mutate,expected_reason", [
    ({"flow_duration": ""}, "missing_value"),
    ({"flow_duration": "abc"}, "non_numeric"),
    ({"pkt_len_mean": "nan"}, "non_finite"),
    ({"pkt_len_mean": "inf"}, "non_finite"),
    ({"syn_flag_cnt": "-3"}, "negative"),
    ({"tot_fwd_pkts": None}, "missing_value"),
])
def test_validate_feature_values_rejects(mutate, expected_reason):
    row = {name: "1.0" for name in FEATURE_ORDER}
    row.update(mutate)
    vals, reason = validate_feature_values(row)
    assert vals is None
    assert reason.startswith(expected_reason)


def test_missing_column_detected():
    row = {name: "1.0" for name in FEATURE_ORDER if name != "syn_flag_cnt"}
    vals, reason = validate_feature_values(row)
    assert vals is None
    assert "missing_column" in reason


def test_extract_features_unscored_accounting():
    rows = [
        {"record_id": "a", **{n: "1.0" for n in FEATURE_ORDER}},
        {"record_id": "b", **{n: "1.0" for n in FEATURE_ORDER}, "pkt_len_mean": "nan"},
    ]
    ids, X, unscored = extract_features(rows)
    assert ids == ["a"]
    assert len(X) == 1
    assert len(unscored) == 1
    assert unscored[0].startswith("b\t")


def test_standardize_uses_frozen_stats():
    X = [[1.0, 2.0, 3.0, 4.0, 5.0, 6.0]]
    Z = standardize(X, means=[1.0] * 6, scales=[2.0] * 6)
    assert Z[0][0] == 0.0
    assert Z[0][1] == 0.5
    with pytest.raises(FeatureError):
        standardize(X, means=[1.0], scales=[1.0])


def test_train_logistic_deterministic():
    m1 = train_logistic_model(seed=7, n_per_class=300)
    m2 = train_logistic_model(seed=7, n_per_class=300)
    assert m1.weights == m2.weights
    assert m1.threshold == m2.threshold
    assert m1.sha256_of_training_data == m2.sha256_of_training_data


def test_synthetic_data_is_labeled_as_such():
    X, y, note = generate_synthetic_flows(10, 10, seed=1)
    assert "SYNTHETIC" in note
    assert len(X) == 20 and len(y) == 20


def test_model_save_load_roundtrip(tmp_path: Path):
    m = train_logistic_model(seed=7, n_per_class=300)
    p = tmp_path / "m.json"
    m.save(p)
    m2 = FrozenModel.load(p)
    assert m2.weights == m.weights
    assert m2.threshold == m.threshold
    assert m2.feature_order == FEATURE_ORDER
    assert "SYNTHETIC" in m2.training_note


def test_model_rejects_wrong_feature_order(tmp_path: Path):
    m = train_logistic_model(seed=7, n_per_class=300)
    p = tmp_path / "m.json"
    m.save(p)
    raw = json.loads(p.read_text())
    raw["feature_order"] = list(reversed(FEATURE_ORDER))
    p.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        FrozenModel.load(p)


def test_threshold_is_frozen_not_selected_at_scoring():
    m = train_logistic_model(seed=7, n_per_class=300)
    assert 0.0 < m.threshold < 1.0
    # decide() only applies; it never moves the threshold.
    scores = [0.0, m.threshold, 1.0]
    d = decide(m, scores)
    assert d == [False, True, True]


def test_score_and_decide_handle_unscored_none():
    m = train_logistic_model(seed=7, n_per_class=300)
    X = [[1.0, 2.0, 3.0, 4.0, 5.0, 6.0]]
    scores = score(m, X)
    assert len(scores) == 1 and scores[0] is not None
    assert decide(m, [None])[0] is None


def test_logistic_fit_separates_simple_data():
    X = [[0.0], [0.1], [0.2], [5.0], [5.1], [5.2]]
    y = [0, 0, 0, 1, 1, 1]
    w, b = fit_logistic(X, y, epochs=200, lr=0.5)
    # After standardization-free fit on raw features: positive weight.
    assert w[0] > 0


def test_read_csv_rows_requires_columns(tmp_path: Path):
    p = tmp_path / "bad.csv"
    p.write_text("record_id,flow_duration\n1,2\n")
    with pytest.raises(FeatureError):
        read_csv_rows(p)
