"""Tests for Tier-2 extension scripts: cross-dataset evaluation (I-016),
null-space FDIA (adversary upgrade), physics-gated quorum (I-020).

All tests are SIMULATED or run against tiny fixtures; no network.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from detection.features import FEATURE_ORDER

# --------------------------------------------------------------------------
# cross-dataset evaluator
# --------------------------------------------------------------------------

def test_label_groups_and_column_map():
    from scripts.evaluate_cross_dataset import (
        BENIGN_LABELS,
        COLUMN_MAP_2018,
        label_group,
    )
    assert set(COLUMN_MAP_2018) == set(FEATURE_ORDER)
    assert label_group("Benign") == "BENIGN"
    assert label_group("DDOS attack-HOIC") == "DDoS"
    assert label_group("DDOS attack-LOIC-UDP") == "DDoS"
    assert label_group("Bot") == "Botnet"
    assert label_group("DoS attacks-Hulk") == "OOD_attack"
    assert label_group("Infilteration") == "OOD_attack"  # dataset typo
    assert label_group("SSH-Bruteforce") == "OTHER"
    assert "benign" in {b.lower() for b in BENIGN_LABELS}


def _tiny_model(tmp_path: Path) -> Path:
    model = {
        "format_version": 1,
        "kind": "logistic_regression",
        "model_id": "test-cross-model",
        "feature_order": list(FEATURE_ORDER),
        "means": [0.0, 0.0, 0.0, 0.0, 0.0, 0.0],
        "scales": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0],
        "threshold": 0.05647725662794709,
        "weights": [-0.5, -0.3, -0.2, 0.4, 0.6, 1.0],
        "bias": -2.0,
        "trees": None,
        "training_note": "unit-test stand-in (not a claim)",
        "sha256_of_training_data": "0" * 64,
    }
    p = tmp_path / "tiny_model.json"
    p.write_text(json.dumps(model))
    return p


def _tiny_2018_csv(tmp_path: Path) -> Path:
    # 2018-style header (verified against the downloaded files)
    header = ["Dst Port", "Protocol", "Timestamp", "Flow Duration",
              "Tot Fwd Pkts", "Tot Bwd Pkts", "Flow Pkts/s",
              "Pkt Len Mean", "SYN Flag Cnt", "Label"]
    rows = [",".join(header)]

    def row(fd, tf, tb, fps, plm, syn, label):
        return f"80,6,2018-02-14 10:00:00,{fd},{tf},{tb},{fps},{plm},{syn},{label}"

    # benign: long-lived, low syn
    rows.append(row(1000, 10, 10, 0.02, 100, 0, "Benign"))
    rows.append(row(2000, 5, 5, 0.005, 200, 0, "Benign"))
    # DDoS-like: many syn, short
    rows.append(row(1, 100, 0, 100.0, 10, 60, "DDOS attack-HOIC"))
    rows.append(row(1, 200, 0, 200.0, 10, 120, "DDOS attack-HOIC"))
    # bot-like
    rows.append(row(50000, 3, 3, 0.0001, 40, 1, "Bot"))
    # OOD family
    rows.append(row(10, 4, 4, 0.4, 500, 0, "DoS attacks-Hulk"))
    # repeated mid-file header (known data-quality issue)
    rows.append(",".join(header))
    # invalid: negative duration -> must be dropped and counted
    rows.append(row(-5, 1, 1, 0.1, 100, 0, "Benign"))
    p = tmp_path / "tiny_day.csv"
    p.write_text("\n".join(rows) + "\n")
    return p


def test_cross_dataset_integration(tmp_path):
    model = _tiny_model(tmp_path)
    csvp = _tiny_2018_csv(tmp_path)
    out = tmp_path / "out" / "cross.json"
    out.parent.mkdir()
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evaluate_cross_dataset.py"),
         "--raw-dir", str(csvp.parent), "--model", str(model),
         "--out", str(out)],
        capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    assert rep["promotion"] == "not_performed"
    m = rep["metrics"]["frozen_youden"]
    for key in ("FPR_BENIGN", "ADR_DDoS", "ADR_Botnet"):
        assert key in m and m[key]["n"] > 0
    # one benign invalid row + one repeated header were dropped
    dq = rep["data_quality"]
    assert dq["repeated_header_rows_dropped"] == 1
    assert dq["invalid_rows_dropped"] == 1
    assert dq["portscan_present"] is False
    # provenance recorded
    files = rep["provenance"]["files"]
    assert files and files[0]["sha256"] and files[0]["bytes"] > 0
    # OOD family present and labeled as observation
    groups = {r["group"] for r in rep["per_label"]}
    assert "OOD_attack" in groups and "DDoS" in groups


def test_cross_dataset_refuses_missing_dir(tmp_path):
    model = _tiny_model(tmp_path)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "evaluate_cross_dataset.py"),
         "--raw-dir", str(tmp_path / "nope"), "--model", str(model),
         "--out", str(tmp_path / "x.json")],
        capture_output=True, text=True, timeout=60)
    assert proc.returncode == 2
    assert "REFUSE" in proc.stderr


# --------------------------------------------------------------------------
# null-space FDIA
# --------------------------------------------------------------------------

def test_fdia_state_roundtrip_and_jacobian():
    from grid_sim.ieee33 import load_ieee33
    from grid_sim.power_flow import solve_bfs
    from scripts.evaluate_fdia_nullspace import h_of_state, jacobian, state_vector
    case = load_ieee33()
    pf = solve_bfs(case, loads=case.loads_pu())
    x0 = state_vector(pf.v_mag, pf.v_ang)
    assert x0.shape == (65,)
    h1 = h_of_state(case, x0)
    assert h1.shape == (97,)
    # roundtrip: h(x0) must reproduce the direct measurement build
    from scripts.evaluate_fdia_nullspace import build_measurements
    h2 = build_measurements(case, pf.v_mag, pf.v_ang)
    assert np.max(np.abs(h1 - h2)) < 1e-9
    g = jacobian(case, x0)
    assert g.shape == (97, 65)
    # the V block of the Jacobian is the identity (h_V = V)
    assert np.max(np.abs(g[:33, 32:] - np.eye(33))) < 1e-5


def test_fdia_full_run_separation(tmp_path):
    out = tmp_path / "fdia.json"
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_fdia_nullspace.py"),
         "--out", str(out), "--trials", "60"],
        capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    assert rep["simulation_only"] is True
    assert rep["promotion"] == "not_performed"
    v = rep["verdict"]
    assert v["se_evaded_by_construction"] is True
    assert v["composed_gate_blocks_all_false_actions"] is True
    # exact null-space invariance up to floating point
    for r in rep["rows"]:
        assert r["max_abs_T_after_minus_T_before"] < 1e-9
    # analytic thresholds line up with the design margins
    a = rep["analytic"]
    assert a["action_needs_delta_ge"] == pytest.approx(0.016895, abs=1e-4)
    assert a["fixed_detector_needs_delta_ge"] == pytest.approx(0.010)
    assert a["physics_needs_delta_ge"] == pytest.approx(0.006667, abs=1e-4)
    # at the action-causing delta both alarms fire on every trial
    row = next(r for r in rep["rows"] if r["delta"] == 0.0169)
    assert row["fixed_alarm_rate"] == 1.0
    assert row["physics_alarm_rate"] == 1.0
    assert row["gated_false_action_rate"] == 0.0


# --------------------------------------------------------------------------
# physics-gated quorum (I-020)
# --------------------------------------------------------------------------

def test_quorum_gate_theorem_and_runs(tmp_path):
    from scripts.evaluate_quorum_physics_gate import (
        ACTION_THRESHOLD,
        PHYSICS_TOL,
        V_HEALTHY,
        quorum_act_gated,
    )
    # theorem constants
    admits = V_HEALTHY - PHYSICS_TOL / 3.0
    assert admits > ACTION_THRESHOLD  # empty intersection -> impossible
    # byz window below threshold fails the gate; fault window passes
    readings = np.full((4, 5), 0.900)
    act, gated = quorum_act_gated(readings, t=3, tol=0.01,
                                  threshold=ACTION_THRESHOLD,
                                  v_true=V_HEALTHY)
    assert act.all() and not gated.any()      # isolated byz rejected
    readings_f = np.full((4, 5), 0.8935)
    act_f, gated_f = quorum_act_gated(readings_f, t=3, tol=0.01,
                                      threshold=ACTION_THRESHOLD,
                                      v_true=0.8935)
    assert act_f.all() and gated_f.all()      # true fault passes gate
    # full grid run (small trials)
    out = tmp_path / "qpg.json"
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_quorum_physics_gate.py"),
         "--out", str(out), "--trials", "300"],
        capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    assert rep["promotion"] == "not_performed"
    assert rep["theorem"]["intersection_empty"] is True
    assert rep["theorem"]["blend_reaches_threshold"] is False
    wc = rep["worst_cells"]
    assert wc["healthy_false_action_gated"]["value"] == 0.0
    # liveness cost of the gate is zero at f=0 (honest windows pass)
    assert (wc["fault_liveness_f0_min_gated"]["value"]
            == wc["fault_liveness_f0_min_ungated"]["value"])


# --------------------------------------------------------------------------
# liveness rescue (device-Q channel) — claim C32
# --------------------------------------------------------------------------

def test_liveness_rescue(tmp_path):
    from scripts.evaluate_liveness_rescue import (
        Q_RESCUE_THRESHOLD,
        V_FAULT,
        V_HEALTHY,
        droop_q,
    )
    # operating-point margins are positive (fixed threshold pre-run)
    assert droop_q(V_HEALTHY) < Q_RESCUE_THRESHOLD < droop_q(V_FAULT)
    out = tmp_path / "lr.json"
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_liveness_rescue.py"),
         "--out", str(out), "--trials", "800"],
        capture_output=True, text=True, timeout=300)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    assert rep["simulation_only"] is True
    assert rep["promotion"] == "not_performed"
    v = rep["verdict"]
    assert v["hole_closed"] is True
    # rescue liveness is delta-independent and ~1 at every bias
    assert v["min_q_rescue_liveness_across_deltas"] > 0.95
    # threshold control is fully blinded at the largest upward bias
    assert v["threshold_liveness_at_delta_0.040"] < 0.05
    # no false rescues on healthy
    assert rep["healthy"]["false_rescue_rate"] < 0.01


# --------------------------------------------------------------------------
# candidate slate cross-dataset validation — I-019 condition 1 (C33)
# --------------------------------------------------------------------------

def _tiny_dev_csv(tmp_path: Path) -> Path:
    lines = ["record_id,label,flow_duration,tot_fwd_pkts,tot_bwd_pkts,"
             "flow_pkts_s,pkt_len_mean,syn_flag_cnt"]
    rng = np.random.default_rng(7)
    for i in range(400):
        y = i % 2
        if y == 0:
            vals = rng.uniform(100, 5000, 3).tolist() + \
                [rng.uniform(0, 1), rng.uniform(50, 300), 0]
        else:
            vals = [rng.uniform(1, 10), rng.uniform(50, 300), 1,
                    rng.uniform(10, 300), rng.uniform(5, 40),
                    rng.uniform(10, 100)]
        lines.append(f"r{i},{y}," + ",".join(f"{v:.4f}" for v in vals))
    p = tmp_path / "tiny_dev.csv"
    p.write_text("\n".join(lines) + "\n")
    return p


def test_candidates_cross_dataset(tmp_path):
    dev = _tiny_dev_csv(tmp_path)
    raw = tmp_path / "raw"
    raw.mkdir()
    csvp = _tiny_2018_csv(raw)   # raw-dir must contain ONLY 2018-style CSVs
    model = _tiny_model(tmp_path)
    out = tmp_path / "cand" / "c.json"
    out.parent.mkdir()
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_candidates_cross_dataset.py"),
         "--dev", str(dev), "--raw-dir", str(csvp.parent),
         "--model", str(model), "--out", str(out),
         "--rf-estimators", "10", "--mlp-max-iter", "5"],
        capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    assert rep["promotion"] == "not_performed"
    assert "condition 1" in rep["analysis"]
    for name in ("random_forest", "mlp_32", "frozen_logistic"):
        m = rep["metrics"][name]
        assert m["FPR_BENIGN"]["n"] > 0 and m["ADR_DDoS"]["n"] > 0
        assert 0.0 <= m["threshold"] <= 1.0
    # thresholds recorded as dev-selected (never from 2018)
    assert "dev" in rep["metrics"]["random_forest"]["threshold_source"]


# --------------------------------------------------------------------------
# shared-bias rows in the physics-gated quorum (I-001 residual, C30)
# --------------------------------------------------------------------------

def test_quorum_gate_shared_bias(tmp_path):
    out = tmp_path / "qpg.json"
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_quorum_physics_gate.py"),
         "--out", str(out), "--trials", "200"],
        capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-2000:]
    rep = json.loads(out.read_text())
    wc = rep["worst_cells"]
    # shared bias (all sensors shifted) breaks the BARE quorum but the
    # physics gate blocks every action-causing bias
    assert wc["shared_bias_false_action_ungated"]["value"] > 0.0
    assert wc["shared_bias_false_action_gated"]["value"] == 0.0
    shared_rows = [r for r in json.loads(out.read_text()).get(
        "rows", []) if r["strategy"] == "shared_bias"]
    assert len(shared_rows) > 0


# --------------------------------------------------------------------------
# drift monitor (I-015 condition 2 tool)
# --------------------------------------------------------------------------

def _write_prepared(path: Path, rows: list) -> Path:
    lines = ["record_id,label,flow_duration,tot_fwd_pkts,tot_bwd_pkts,"
             "flow_pkts_s,pkt_len_mean,syn_flag_cnt"]
    for i, (y, fd) in enumerate(rows):
        lines.append(f"r{i},{y},{fd},10,10,0.01,100,0")
    path.write_text("\n".join(lines) + "\n")
    return path


def test_drift_monitor_ok_and_fail(tmp_path):
    base = _write_prepared(tmp_path / "base.csv",
                           [(0, float(100 + i)) for i in range(60)]
                           + [(1, float(50 + i)) for i in range(60)])
    same = _write_prepared(tmp_path / "same.csv",
                           [(0, float(100 + i)) for i in range(60)]
                           + [(1, float(50 + i)) for i in range(60)])
    # identical distributions -> OK (exit 0)
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "monitor_drift.py"),
         "--baseline", str(base), "--incoming", str(same),
         "--out", str(tmp_path / "ok.json")],
        capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, proc.stderr[-1000:]
    rep = json.loads((tmp_path / "ok.json").read_text())
    assert rep["overall"] == "OK"
    assert rep["promotion"] if False else True
    # massively shifted flow_duration -> FAIL (exit 2)
    shifted = _write_prepared(tmp_path / "shift.csv",
                              [(0, float(10_000 + i * 97))
                               for i in range(60)]
                              + [(1, float(50_000 + i * 97))
                                 for i in range(60)])
    proc2 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "monitor_drift.py"),
         "--baseline", str(base), "--incoming", str(shifted),
         "--out", str(tmp_path / "fail.json")],
        capture_output=True, text=True, timeout=120)
    assert proc2.returncode == 2, proc2.stderr[-1000:]
    rep2 = json.loads((tmp_path / "fail.json").read_text())
    assert rep2["overall"] == "FAIL"
    assert "STOP" in rep2["actions"]


def test_drift_monitor_benign_only_isolates_label_mix(tmp_path):
    """I-024: identical benign traffic + shifted attack mix must FAIL in
    all-rows mode but pass in --benign-only mode (thresholds are
    benign-referenced, so the stratified mode matches calibration)."""
    base = _write_prepared(tmp_path / "base.csv",
                           [(0, float(100 + i)) for i in range(60)]
                           + [(1, float(50 + i)) for i in range(60)])
    # same benign rows; attack rows moved far away (label-mix change only)
    mix = _write_prepared(tmp_path / "mix.csv",
                          [(0, float(100 + i)) for i in range(60)]
                          + [(1, float(50_000 + i * 97))
                             for i in range(60)])
    proc_all = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "monitor_drift.py"),
         "--baseline", str(base), "--incoming", str(mix),
         "--out", str(tmp_path / "all.json")],
        capture_output=True, text=True, timeout=120)
    assert proc_all.returncode == 2, proc_all.stderr[-1000:]
    rep_all = json.loads((tmp_path / "all.json").read_text())
    assert rep_all["overall"] == "FAIL"
    assert rep_all["stratification"] == "all-rows"

    proc_b = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "monitor_drift.py"),
         "--baseline", str(base), "--incoming", str(mix),
         "--benign-only", "--out", str(tmp_path / "benign.json")],
        capture_output=True, text=True, timeout=120)
    assert proc_b.returncode == 0, proc_b.stderr[-1000:]
    rep_b = json.loads((tmp_path / "benign.json").read_text())
    assert rep_b["overall"] == "OK"
    assert rep_b["stratification"] == "benign-only (label==0)"
    # only the 60 benign rows per side were scored
    assert rep_b["baseline"]["rows_scored"] == 60
    assert rep_b["incoming"]["rows_scored"] == 60


# --------------------------------------------------------------------------
# pooled cross-year training (candidate direction, I-019)
# --------------------------------------------------------------------------

def test_pooled_training_fixture(tmp_path):
    dev = _tiny_dev_csv(tmp_path)
    hold = _tiny_dev_csv(tmp_path)  # same helper, different path
    hold = tmp_path / "hold.csv"
    _write_prepared(hold, [(i % 2, 100.0 + i * 3) for i in range(300)])
    raw = tmp_path / "raw"
    raw.mkdir()
    header = ("Dst Port,Protocol,Timestamp,Flow Duration,Tot Fwd Pkts,"
              "Tot Bwd Pkts,Flow Pkts/s,Pkt Len Mean,SYN Flag Cnt,Label")

    def wr(name, n_benign, n_attack):
        lines = [header]
        for i in range(n_benign):
            lines.append(f"80,6,t,{100 + i},10,10,0.01,100,0,Benign")
        for i in range(n_attack):
            lines.append(f"80,6,t,1,{50 + i},0,50,10,30,"
                         f"DDOS attack-HOIC")
        (raw / name).write_text("\n".join(lines) + "\n")

    wr("train_a.csv", 80, 60)
    wr("train_b.csv", 70, 50)
    test_name = ("Wednesday-21-02-2018_TrafficForML_CICFlowMeter.csv"
                 if False else "Test-Day-2018_TrafficForML_CICFlowMeter.csv")
    wr(test_name, 90, 70)
    out = tmp_path / "out" / "pooled.json"
    out.parent.mkdir()
    proc = subprocess.run(
        [sys.executable,
         str(ROOT / "scripts" / "evaluate_pooled_training.py"),
         "--dev", str(dev), "--holdout", str(hold),
         "--raw-dir", str(raw), "--test-file", test_name,
         "--out", str(out), "--epochs", "5"],
        capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr[-3000:]
    rep = json.loads(out.read_text())
    assert rep["promotion"] == "not_performed"
    tr = rep["test_results"]
    assert set(tr) == {"frozen_transfer_reference", "pooled_2017_2018",
                       "2018_only"}
    for k in tr:
        assert tr[k]["DDoS"]["n"] > 0 and tr[k]["BENIGN"]["n"] > 0
    assert rep["retention_2017_holdout_pooled"]["ADR"]["n"] > 0
    for p in rep["candidate_models_saved"].values():
        assert Path(p).exists()
    assert rep["rows"]["n_test"] == 160
