"""Cross-language tests: Python-signed commands through the real Rust binary.

These tests require the built `guarded_simulation` binary. They are skipped
(not silently passed) when the binary is absent.
"""

import json
import subprocess
from pathlib import Path

import pytest

from control.protocol import sign_ack, sign_command

ROOT = Path(__file__).resolve().parent.parent
GATE_BIN = ROOT / "grid_defender_core" / "target" / "debug" / "guarded_simulation"
KEY_HEX = "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"
KEY = bytes.fromhex(KEY_HEX)

pytestmark = pytest.mark.skipif(
    not GATE_BIN.exists(),
    reason="build with `cargo build --locked --bins` in grid_defender_core",
)


def _run_job(job: dict) -> dict:
    import tempfile
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(job, fh)
        path = fh.name
    try:
        proc = subprocess.run([str(GATE_BIN), path], capture_output=True,
                              text=True, timeout=15)
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)
    finally:
        Path(path).unlink(missing_ok=True)


def _cmd(seq=0, action="act-xl-1", session="sess-xl"):
    return sign_command(KEY, {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": seq,
        "session_id": session,
        "action_id": action,
        "simulation_only": True,
    })


def test_python_signed_command_accepted_by_rust(tmp_path):
    out = _run_job({
        "mode": "authorize_command",
        "command": _cmd(0),
        "key_hex": KEY_HEX,
        "now_ms": 10500,
        "state_path": str(tmp_path / "state.json"),
        "session_id": "sess-xl",
    })
    assert out["accepted"] is True, out
    assert out["reason"] == "accepted"


def test_rust_rejects_python_replay(tmp_path):
    state = str(tmp_path / "state.json")
    cmd = _cmd(0)
    assert _run_job({"mode": "authorize_command", "command": cmd,
                     "key_hex": KEY_HEX, "now_ms": 10500,
                     "state_path": state, "session_id": "sess-xl"})["accepted"]
    out = _run_job({"mode": "authorize_command", "command": cmd,
                    "key_hex": KEY_HEX, "now_ms": 10600,
                    "state_path": state, "session_id": "sess-xl"})
    assert out["accepted"] is False
    assert out["reason"] == "replay_detected"


def test_rust_rejects_wrong_key(tmp_path):
    out = _run_job({
        "mode": "authorize_command",
        "command": _cmd(0),
        "key_hex": "ab" * 32,
        "now_ms": 10500,
        "state_path": str(tmp_path / "state.json"),
        "session_id": "sess-xl",
    })
    assert out["accepted"] is False
    assert out["reason"] == "mac_invalid"


def test_rust_rejects_expired(tmp_path):
    out = _run_job({
        "mode": "authorize_command",
        "command": _cmd(0),
        "key_hex": KEY_HEX,
        "now_ms": 99999,
        "state_path": str(tmp_path / "state.json"),
        "session_id": "sess-xl",
    })
    assert out["accepted"] is False
    assert out["reason"] == "expired"


def test_rust_rejects_session_mismatch(tmp_path):
    out = _run_job({
        "mode": "authorize_command",
        "command": _cmd(0, session="sess-A"),
        "key_hex": KEY_HEX,
        "now_ms": 10500,
        "state_path": str(tmp_path / "state.json"),
        "session_id": "sess-B",
    })
    assert out["accepted"] is False
    assert out["reason"] == "session_mismatch"


def test_rust_full_mock_flow_and_ack(tmp_path):
    out = _run_job({
        "mode": "full_mock_flow",
        "command": _cmd(0, action="act-mock-1"),
        "key_hex": KEY_HEX,
        "now_ms": 10500,
        "state_path": str(tmp_path / "state.json"),
        "session_id": "sess-xl",
    })
    assert out["accepted"] and out["applied"] and out["ack_verified"], out
    ack = out["ack"]
    assert ack["simulation_only"] is True
    # Python can verify the Rust-signed ack (byte-exact canonicalization).
    assert sign_ack(KEY, {k: v for k, v in ack.items() if k != "mac"})["mac"] == ack["mac"]


def test_rust_rejects_corrupt_state(tmp_path):
    state = tmp_path / "state.json"
    state.write_text("{corrupt")
    out = _run_job({
        "mode": "authorize_command",
        "command": _cmd(0),
        "key_hex": KEY_HEX,
        "now_ms": 10500,
        "state_path": str(state),
        "session_id": "sess-xl",
    })
    assert out["accepted"] is False
    assert "corrupt_state" in out["reason"]


def test_rust_rejects_unknown_mode(tmp_path):
    out = _run_job({
        "mode": "do_something_else",
        "key_hex": KEY_HEX,
        "now_ms": 10500,
        "state_path": str(tmp_path / "s.json"),
        "session_id": "x",
    })
    assert out["accepted"] is False
    assert "unknown_mode" in out["reason"]


def test_rust_and_python_gates_agree_on_vector_battery(tmp_path):
    """The fixture battery (generated by Python) must produce identical
    verdicts from the Python mirror and the Rust binary."""
    from control.safety_gate import SafetyGate

    fixtures = json.loads(
        (ROOT / "grid_defender_core" / "tests" / "fixtures" /
         "gate_vectors.json").read_text()
    )
    mismatches = []
    for i, vec in enumerate(fixtures["vectors"]):
        state = tmp_path / f"vec-{i}.json"
        if vec.get("state_initial_raw") is not None:
            state.write_text(vec["state_initial_raw"])
        elif vec.get("state_initial") is not None:
            state.write_text(json.dumps(vec["state_initial"]))
        # command
        if "command_raw_json" in vec:
            cmd = json.loads(vec["command_raw_json"])
        else:
            cmd = vec["command"]
        # Python mirror verdict
        gate = SafetyGate(key=KEY, device_id=fixtures["device_id"],
                          bus=fixtures["bus"], session_id=fixtures["session_id"],
                          state_path=state)
        py = gate.authorize(cmd, now_ms=vec["now_ms"])
        # Rust verdict (fresh state file for exact parity)
        state2 = tmp_path / f"vec-r-{i}.json"
        if vec.get("state_initial_raw") is not None:
            state2.write_text(vec["state_initial_raw"])
        elif vec.get("state_initial") is not None:
            state2.write_text(json.dumps(vec["state_initial"]))
        rs = _run_job({
            "mode": "authorize_command", "command": cmd,
            "key_hex": fixtures["key_hex"], "now_ms": vec["now_ms"],
            "state_path": str(state2),
            "session_id": fixtures["session_id"],
            "device_id": fixtures["device_id"], "bus": fixtures["bus"],
        })
        if py.accepted != rs.get("accepted"):
            mismatches.append((vec["name"], py.accepted, rs))
    assert not mismatches, f"cross-language verdict mismatches: {mismatches}"
