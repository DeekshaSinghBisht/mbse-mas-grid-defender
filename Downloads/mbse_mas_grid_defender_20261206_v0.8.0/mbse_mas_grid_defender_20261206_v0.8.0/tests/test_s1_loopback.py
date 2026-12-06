"""S1 loopback test: real UDP daemon + class-balanced campaign (fast)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts.s1_networked_gate import (  # noqa: E402
    DEFAULT_BIN,
    free_port,
    run_campaign,
)


@pytest.mark.skipif(not DEFAULT_BIN.exists(),
                    reason="gate_daemon not built (run `make gate`)")
def test_s1_campaign_loopback(tmp_path):
    bind = f"127.0.0.1:{free_port()}"
    report = run_campaign(bind, tmp_path / "s1_state.json", n_per_class=3)
    assert report["verdicts_match_expectation"] is True, report["classes"]
    assert report["totals"]["sent"] == report["totals"]["matched"]
    # every attack class fully rejected, valids fully accepted
    for cls, c in report["classes"].items():
        if c["expected_accept"]:
            assert c["accepted"] == c["sent"], (cls, c)
        else:
            assert c["accepted"] == 0, (cls, c)
    # RTT recorded and sane for loopback (generous ceiling)
    assert report["rtt_ms"]["p50"] < 250.0, report["rtt_ms"]
    assert report["rtt_ms"]["p99"] < 250.0, report["rtt_ms"]
