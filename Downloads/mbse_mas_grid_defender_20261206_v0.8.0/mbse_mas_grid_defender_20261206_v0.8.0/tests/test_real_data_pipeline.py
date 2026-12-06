"""Real-dataset pipeline: preparation, provenance refusal, exposure, eval CI.

Fixtures are TINY crafted CSVs shaped like the CIC-IDS2017 export; they are
NOT real data. The real dataset lives outside the repo (hash-verified at
preparation time; regulated outputs are excluded from release ZIPs).
"""

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import prepare_real_dataset as prep

HEAD = ["Src IP dec", "Src Port", "Dst IP dec", "Dst Port", "Protocol",
        "Timestamp", "Flow Duration", "Total Fwd Packet", "Total Bwd packets",
        "Flow Packets/s", "Packet Length Mean", "SYN Flag Count", "Label"]


def _write_raw(path: Path, rows):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEAD)
        w.writerows(rows)


@pytest.fixture()
def raw_dir(tmp_path):
    d = tmp_path / "raw"
    d.mkdir()
    # two "days": dev gets monday, holdout gets friday
    _write_raw(d / "monday.csv", [
        ["1", "2", "3", "4", "6", "56:34.2", "1000", "10", "5", "15.0",
         "100.0", "1", "BENIGN"],
        ["1", "2", "3", "4", "6", "57:01.9", "2000", "20", "6", "13.0",
         "120.0", "2", "BENIGN"],
    ])
    _write_raw(d / "friday.csv", [
        ["9", "8", "7", "6", "6", "59:50.3", "500", "60", "2", "124.0",
         "60.0", "40", "DDoS"],
        ["9", "8", "7", "6", "6", "00:11.4", "900", "8", "4", "13.3",
         "90.0", "0", "BENIGN"],
    ])
    # register computed hashes as expected provenance
    expected = {}
    for name in ("monday.csv", "friday.csv"):
        expected[name] = hashlib.sha256((d / name).read_bytes()).hexdigest()
    return d, expected


def test_prepare_end_to_end(raw_dir, tmp_path, monkeypatch):
    d, expected = raw_dir
    monkeypatch.setattr(prep, "EXPECTED_SHA256", {
        **prep.EXPECTED_SHA256, **expected,
    })
    # prepare only the days we wrote: monkeypatch day lists
    monkeypatch.setattr(prep, "DEV_DAYS", ("monday",))
    monkeypatch.setattr(prep, "HOLDOUT_DAYS", ("friday",))
    # main() processes all five EXPECTED files; stub missing ones by
    # restricting EXPECTED to our two files
    monkeypatch.setattr(prep, "EXPECTED_SHA256", expected)

    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "prepare_real_dataset.py", "--raw-dir", str(d), "--out-dir", str(out)])
    rc = prep.main()
    assert rc == 0

    man = json.loads((out / "cicids2017_manifest.json").read_text())
    assert man["days"]["monday"]["split"] == "dev"
    assert man["days"]["friday"]["split"] == "holdout"
    assert man["holdout_benign_exposure_hours"] == 8.0
    assert "Sharafaldin" in man["holdout_benign_exposure_method"]
    assert man["days"]["friday"]["label_counts"]["DDoS"] == 1

    # holdout rows carry the frozen feature order + honest metadata
    with open(out / "cicids2017_holdout.csv", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == 2
    ddos = next(r for r in rows if r["campaign"] == "DDoS")
    assert ddos["label"] == "1"
    assert ddos["event_id"] == "friday:DDoS"
    assert ddos["environment"] == "friday"
    assert float(ddos["syn_flag_cnt"]) == 40.0
    # start_time is the raw stamp, NOT a fabricated onset
    assert ddos["start_time"] == "59:50.3"


def test_prepare_refuses_hash_mismatch(raw_dir, tmp_path, monkeypatch):
    d, expected = raw_dir
    bad = dict(expected)
    bad["monday.csv"] = "00" * 32
    monkeypatch.setattr(prep, "EXPECTED_SHA256", bad)
    out = tmp_path / "out"
    monkeypatch.setattr(sys, "argv", [
        "prepare_real_dataset.py", "--raw-dir", str(d), "--out-dir", str(out)])
    assert prep.main() == 3   # refuse: hash mismatch (fail-closed)
    assert not (out / "cicids2017_dev.csv").exists()


def test_parse_ts_and_negative_refusal():
    assert prep.parse_ts_seconds("59:50.3") == pytest.approx(59 * 60 + 50.3)
    assert prep.parse_ts_seconds("bogus") is None
    assert prep.parse_ts_seconds("61:00.0") is None   # minutes must be < 60


def test_bootstrap_ci_brackets_point_estimate():
    import random

    from scripts.evaluate_real_holdout import bootstrap_cis
    rng = random.Random(3)
    labels = [1 if rng.random() < 0.3 else 0 for _ in range(2000)]
    decisions = [1 if (lab and rng.random() < 0.8) or
                 (not lab and rng.random() < 0.2) else 0
                 for lab in labels]
    cis = bootstrap_cis(labels, decisions, B=100, seed=1)
    tp = sum(1 for lab, d in zip(labels, decisions) if lab and d)
    fn = sum(1 for lab, d in zip(labels, decisions) if lab and not d)
    adr = tp / (tp + fn)
    assert cis["adr"]["lo"] <= adr <= cis["adr"]["hi"]
    assert cis["fpr"]["B"] == 100
