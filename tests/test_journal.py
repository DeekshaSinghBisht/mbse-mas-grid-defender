"""Action journal tests: intent->binding->ack, recovery, fail-closed rules.

These tests assert SIMULATION-evidence rules only. Nothing here constitutes a
physical safety claim: a verified mock ack proves only local verification of a
simulated acknowledgment.
"""

import sqlite3

import pytest

from control.journal import ActionJournal, JournalError, JournalState
from control.protocol import sign_ack, sign_command

KEY = bytes.fromhex(
    "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"
)


def _cmd(seq=0, target=1030, action="act-001", session="sess-j"):
    return sign_command(KEY, {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": target,
        "issued_at_ms": 10000,
        "expires_at_ms": 12000,
        "seq": seq,
        "session_id": session,
        "action_id": action,
        "simulation_only": True,
    })


def _ack_for(cmd, accepted=True, target=None, action=None, device=None,
             seq=None, mac_key=None):
    a = {
        "type": "SimStatcomAckV1",
        "device_id": device if device is not None else cmd["device_id"],
        "bus": cmd["bus"],
        "action_id": action if action is not None else cmd["action_id"],
        "command_seq": seq if seq is not None else cmd["seq"],
        "target_pu_milli": target if target is not None else cmd["v_ref_pu_milli"],
        "ack_time_ms": 10505,
        "accepted": accepted,
        "failure_code": None if accepted else "simulated_device_failure",
        "simulation_only": True,
    }
    return sign_ack(mac_key or KEY, a)


@pytest.fixture()
def journal(tmp_path):
    return ActionJournal(tmp_path / "journal.db", KEY)


def test_normal_mock_flow(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"],
                          cmd["v_ref_pu_milli"], now=1.0)
    st = journal.status()
    assert st.state == JournalState.INTENT_RECORDED.value
    assert not st.can_authorize_action  # intent open blocks new actions

    digest = journal.bind_command("act-001", cmd, now=1.1)
    st = journal.status()
    assert st.state == JournalState.COMMAND_BOUND.value
    assert st.command_bound
    assert st.command_digest == digest
    assert not st.can_authorize_action

    ok = journal.verify_ack("act-001", _ack_for(cmd), digest, now=1.2)
    assert ok
    st = journal.status()
    assert st.state == JournalState.SIMULATED_ACK_VERIFIED.value
    assert st.mock_ack_verified
    assert st.delivery_status == "unknown"
    assert st.physical_application_status == "unknown"
    assert st.can_authorize_action  # closed loop permits the next action
    assert st.as_dict()["journal_state"] == "SIMULATED_ACK_VERIFIED"


def test_missing_journal_fails_closed(tmp_path):
    st = ActionJournal(tmp_path / "nope.db", KEY).status()
    assert st.state == JournalState.STATE_UNKNOWN.value
    assert not st.can_authorize_action
    assert st.delivery_status == "unknown"
    assert st.physical_application_status == "unknown"


def test_duplicate_action_id_rejected(journal):
    journal.record_intent("act-001", "dev", 18, 1030, now=1.0)
    with pytest.raises(JournalError):
        journal.record_intent("act-001", "dev", 18, 1040, now=2.0)


def test_restart_after_intent_blocks_new_action(tmp_path):
    db = tmp_path / "j.db"
    j1 = ActionJournal(db, KEY)
    j1.record_intent("act-001", "dev", 18, 1030, now=1.0)
    # "restart": new process/instance over same file
    j2 = ActionJournal(db, KEY)
    st = j2.status()
    assert st.state == JournalState.INTENT_RECORDED.value
    assert not st.can_authorize_action
    with pytest.raises(JournalError):
        j2.record_intent("act-002", "dev", 18, 1030, now=2.0)


def test_restart_after_binding_blocks_until_reconciled(tmp_path):
    db = tmp_path / "j.db"
    j1 = ActionJournal(db, KEY)
    cmd = _cmd()
    j1.record_intent("act-001", cmd["device_id"], cmd["bus"],
                     cmd["v_ref_pu_milli"], now=1.0)
    j1.bind_command("act-001", cmd, now=1.1)
    # Crash here: no ack ever arrives.
    j2 = ActionJournal(db, KEY)
    st = j2.status()
    assert st.state == JournalState.COMMAND_BOUND.value
    assert not st.can_authorize_action
    with pytest.raises(JournalError):
        j2.record_intent("act-002", "dev", 18, 1030, now=2.0)
    # Explicit reconciliation unblocks (records the decision, no new evidence).
    j2.reconcile("act-001", "abandoned", now=3.0)
    assert j2.status().can_authorize_action


def test_uncertain_outcome_blocks_and_reconcile_unblocks(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"],
                          cmd["v_ref_pu_milli"], now=1.0)
    journal.bind_command("act-001", cmd, now=1.1)
    journal.mark_outcome_unknown("act-001", now=1.2, detail="dispatch timeout")
    st = journal.status()
    assert st.state == JournalState.OUTCOME_UNKNOWN.value
    assert not st.can_authorize_action
    # Forged/missing ack attempts must not clear the uncertainty silently.
    assert not journal.verify_ack("act-001", _ack_for(cmd), "wrong-digest", now=1.3)
    assert journal.status().state == JournalState.OUTCOME_UNKNOWN.value
    journal.reconcile("act-001", "simulated_applied", now=2.0)
    assert journal.status().state == JournalState.SIMULATED_ACK_VERIFIED.value
    assert journal.status().can_authorize_action


def test_wrong_target_in_ack_fails_closed(journal):
    cmd = _cmd(target=1030)
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    digest = journal.bind_command("act-001", cmd, now=1.1)
    bad = _ack_for(cmd, target=1050)  # ack claims a different target
    assert not journal.verify_ack("act-001", bad, digest, now=1.2)
    st = journal.status()
    assert st.state == JournalState.OUTCOME_UNKNOWN.value
    assert not st.can_authorize_action


def test_forged_ack_fails_closed(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    digest = journal.bind_command("act-001", cmd, now=1.1)
    forged = _ack_for(cmd, mac_key=b"attacker-key")
    assert not journal.verify_ack("act-001", forged, digest, now=1.2)
    assert journal.status().state == JournalState.OUTCOME_UNKNOWN.value


def test_ack_wrong_action_id_or_seq_fails(journal):
    cmd = _cmd(seq=2)
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    digest = journal.bind_command("act-001", cmd, now=1.1)
    wrong_action = _ack_for(cmd, action="act-999")
    assert not journal.verify_ack("act-001", wrong_action, digest, now=1.2)
    assert journal.status().state == JournalState.OUTCOME_UNKNOWN.value

    journal2 = ActionJournal(journal.db_path, KEY)
    # After reconcile we can set up again with seq binding mismatch.
    journal2.reconcile("act-001", "abandoned", now=2.0)
    cmd3 = _cmd(seq=0, action="act-002")
    journal2.record_intent("act-002", cmd3["device_id"], cmd3["bus"], 1030, now=3.0)
    digest3 = journal2.bind_command("act-002", cmd3, now=3.1)
    wrong_seq = _ack_for(cmd3, seq=99)
    assert not journal2.verify_ack("act-002", wrong_seq, digest3, now=3.2)


def test_actuator_failure_ack_marks_failed_not_verified(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    digest = journal.bind_command("act-001", cmd, now=1.1)
    fail_ack = _ack_for(cmd, accepted=False)
    assert not journal.verify_ack("act-001", fail_ack, digest, now=1.2)
    st = journal.status()
    assert st.state == JournalState.FAILED.value
    assert not st.mock_ack_verified
    assert st.can_authorize_action  # failure is a definite outcome


def test_corrupt_record_fails_closed(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    # Corrupt the state column directly.
    with sqlite3.connect(str(journal.db_path)) as conn:
        conn.execute("UPDATE actions SET state='NOT_A_STATE' WHERE action_id='act-001'")
        conn.commit()
    st = journal.status()
    assert st.state == JournalState.STATE_UNKNOWN.value
    assert not st.can_authorize_action


def test_unreadable_database_fails_closed(tmp_path):
    db = tmp_path / "j.db"
    db.write_bytes(b"this is not a sqlite database at all")
    st = ActionJournal(db, KEY).status()
    assert st.state == JournalState.STATE_UNKNOWN.value
    assert not st.can_authorize_action


def test_reconcile_only_from_blocking_states(journal):
    with pytest.raises(JournalError):
        journal.reconcile("nope", "abandoned", now=1.0)
    journal.record_intent("act-001", "dev", 18, 1030, now=1.0)
    # reconcile with bad outcome name
    with pytest.raises(JournalError):
        journal.reconcile("act-001", "made-up", now=2.0)


def test_bind_command_binding_checks(journal):
    cmd = _cmd(target=1030)
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    # device mismatch
    other = dict(cmd)
    other["device_id"] = "other"
    other = sign_command(KEY, {k: v for k, v in other.items() if k != "mac"})
    with pytest.raises(JournalError):
        journal.bind_command("act-001", other, now=1.1)
    # target mismatch
    wrong_t = _cmd(target=1040)
    with pytest.raises(JournalError):
        journal.bind_command("act-001", wrong_t, now=1.1)
    # unknown action
    with pytest.raises(JournalError):
        journal.bind_command("act-404", cmd, now=1.1)
    # correct bind, then idempotent rebind of identical command
    digest = journal.bind_command("act-001", cmd, now=1.1)
    assert journal.bind_command("act-001", cmd, now=1.15) == digest
    # genuinely different command after bound (different seq -> different digest)
    with pytest.raises(JournalError):
        journal.bind_command("act-001", _cmd(seq=1, target=1030, action="act-001"),
                             now=1.2)


def test_ack_must_be_simulation_only(journal):
    cmd = _cmd()
    journal.record_intent("act-001", cmd["device_id"], cmd["bus"], 1030, now=1.0)
    digest = journal.bind_command("act-001", cmd, now=1.1)
    ack = _ack_for(cmd)
    ack["simulation_only"] = False
    # mac invalid now (field changed) AND explicit check fails
    assert not journal.verify_ack("act-001", ack, digest, now=1.2)
