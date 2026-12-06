"""Longer-horizon + noisier-sensor runs (review item: current scenarios
are hand-built and short).

  L1  a 45 s severe-fault run of the full rust_gated_witness stack
      completes with ZERO false actions (safety holds over a longer
      horizon than the 20 s default);
  L2  a repeated-trial statistical pass at the documented sigma=0.005
      noise with a reduced trial count runs end-to-end and emits a
      well-formed report (noisier sensors, CI machinery intact).

Both are subprocess smoke tests of the real entry points; they write
only into tmp paths (never over shipped evidence).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

GATE_BIN = (ROOT / "grid_defender_core" / "target" / "debug"
            / "guarded_simulation")

HAS_GATE = GATE_BIN.exists()


def _extract_json(stdout: str) -> dict:
    """run_simulation may print progress lines; decode the first
    top-level JSON object that carries metrics."""
    dec = json.JSONDecoder()
    i = stdout.find("{")
    while i != -1:
        try:
            obj, _ = dec.raw_decode(stdout[i:])
            if isinstance(obj, dict) and "metrics" in obj:
                return obj
        except json.JSONDecodeError:
            pass
        i = stdout.find("{", i + 1)
    raise AssertionError(f"no result JSON in output:\n{stdout[-2000:]}")


@pytest.mark.skipif(not HAS_GATE, reason="Rust gate binary not built")
def test_longer_severe_fault_run_zero_false_actions(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/run_simulation.py"),
         "--variant", "rust_gated_witness",
         "--scenario", "severe_fault",
         "--duration", "45",
         "--journal-path", str(tmp_path / "journal.db"),
         "--gate-state-path", str(tmp_path / "state.json")],
        capture_output=True, text=True, timeout=300, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr[-2000:]
    result = _extract_json(proc.stdout)
    m = result["metrics"]
    assert m["false_actions"] == 0, m
    assert m["actions"] >= 1, m  # liveness still exercised at 45 s
    assert not m.get("unscored"), m


def test_noisier_repeated_trials_report(tmp_path):
    out = tmp_path / "stat_report"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/statistical_analysis.py"),
         "--trials", "5",
         "--noise-std", "0.005",
         "--scenarios", "severe_fault",
         "--out", str(out)],
        capture_output=True, text=True, timeout=600, cwd=ROOT)
    assert proc.returncode == 0, proc.stderr[-2000:] + proc.stdout[-2000:]
    report = json.loads(Path(str(out) + ".json").read_text())
    assert report["simulation_only"] is True
    assert report["trials_per_cell"] == 5
    assert abs(report["noise"]["sensor_noise_std_pu"] - 0.005) < 1e-12
    cells = report["cells"]
    assert any(k.startswith("severe_fault/") for k in cells), list(cells)[:5]
    # paired statistics present for non-baseline variants
    paired = report["paired_vs_protection_only"].get("severe_fault", {})
    assert paired, "expected paired stats for severe_fault"
