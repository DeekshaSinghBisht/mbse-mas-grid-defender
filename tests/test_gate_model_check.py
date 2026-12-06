"""Tests for the exhaustive gate model checker (Tier-2 item #8)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import gate_model_check as gmc


def test_expected_verdict_rule_order():
    # corrupt state wins over everything
    assert gmc.expected_verdict("bad_type", "below", "expired", "id_mismatch",
                                "mismatch", "below", "bad",
                                "corrupt") == (False, "corrupt_gate_state")
    assert gmc.expected_verdict("ok", "ok", "fresh", "match", "match",
                                "fresh", "ok",
                                "foreign") == (False, "corrupt_gate_state")
    # parse before device before envelope before freshness
    assert gmc.expected_verdict("bad_type", "below", "expired", "id_mismatch",
                                "mismatch", "below", "bad",
                                "ok") == (False, "parse")
    assert gmc.expected_verdict("ok", "below", "expired", "id_mismatch",
                                "mismatch", "below", "bad",
                                "ok") == (False, "device_binding_mismatch")
    assert gmc.expected_verdict("ok", "below", "expired", "match",
                                "mismatch", "below", "bad",
                                "ok") == (False, "v_ref_out_of_envelope")
    assert gmc.expected_verdict("ok", "ok", "expired", "match", "mismatch",
                                "below", "bad",
                                "ok") == (False, "expired")
    assert gmc.expected_verdict("ok", "ok", "not_yet", "match", "mismatch",
                                "below", "bad",
                                "ok") == (False, "not_yet_valid")
    assert gmc.expected_verdict("ok", "ok", "fresh", "match", "mismatch",
                                "below", "bad",
                                "ok") == (False, "session_mismatch")
    assert gmc.expected_verdict("ok", "ok", "fresh", "match", "match",
                                "equal", "bad",
                                "ok") == (False, "replay_detected")
    assert gmc.expected_verdict("ok", "ok", "fresh", "match", "match",
                                "fresh", "bad",
                                "ok") == (False, "mac_invalid")
    assert gmc.expected_verdict("ok", "ok", "fresh", "match", "match",
                                "fresh", "ok",
                                "ok") == (True, "accepted")


def test_build_command_signs_and_mutates(tmp_path):
    cmd = gmc.build_command("ok", "ok", "fresh", "match", "match", "fresh",
                            "ok")
    assert len(cmd["mac"]) == 64
    # envelope mutations are post-sign (stale mac on purpose)
    lo = gmc.build_command("ok", "below", "fresh", "match", "match", "fresh",
                           "ok")
    assert lo["v_ref_pu_milli"] == 999
    hi = gmc.build_command("ok", "above", "fresh", "match", "match", "fresh",
                           "ok")
    assert hi["v_ref_pu_milli"] == 1051
    # bad mac differs in exactly one nibble
    bad = gmc.build_command("ok", "ok", "fresh", "match", "match", "fresh",
                            "bad")
    good = gmc.build_command("ok", "ok", "fresh", "match", "match", "fresh",
                             "ok")
    assert bad["mac"] != good["mac"]
    assert sum(a != b for a, b in zip(bad["mac"], good["mac"])) == 1
    # parse classes
    assert "extra_field" in gmc.build_command("extra", "ok", "fresh", "match",
                                              "match", "fresh", "ok")
    assert "action_id" not in gmc.build_command("missing", "ok", "fresh",
                                                "match", "match", "fresh",
                                                "ok")
    # freshness mutations shift issued/expires
    exp = gmc.build_command("ok", "ok", "expired", "match", "match", "fresh",
                            "ok")
    assert exp["expires_at_ms"] < gmc.NOW


def test_full_model_check_passes():
    report = gmc.run_all()
    assert report["result"] == "PASS", report["violations"][:3]
    assert report["gate_product"]["n_combinations"] == 6804
    assert report["gate_product"]["n_accepts"] > 0
    assert report["sequences"]["n_checks"] >= 15
    assert report["journal"]["n_checks"] >= 40
    for k, v in report["properties"].items():
        assert v["violations"] == 0, (k, v)
