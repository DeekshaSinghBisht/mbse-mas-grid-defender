#!/usr/bin/env python3
"""Exhaustive model check of the safety gate + action journal (P1-P7).

METHOD
------
Part A — gate decision cross-product: enumerates the FULL cross-product of
abstract input classes over the real ``SafetyGate.authorize`` (real HMAC,
real state file):

    parse_class   7 levels (ok / extra field / missing field / bad type /
                  non-int / no sim-flag / wrong message type)
    envelope      3 levels (ok / below 1000 / above 1050)
    freshness     3 levels (fresh / expired / not-yet-valid)
    device        3 levels (match / id mismatch / bus mismatch)
    session       2 levels (match / mismatch)
    seq vs last   3 levels (fresh = last+1 / equal / below)
    mac           2 levels (valid / corrupted)
    state file    3 levels (valid seeded / corrupt / foreign session)

= 7*3*3*3*2*3*2*3 = 6,804 combinations, each checked against an
independently-encoded expected verdict (first-failure-wins rule order:
parse -> device -> envelope -> freshness -> session -> seq -> mac ->
persist) AND against the property specific assertions. Mutations that
invalidate the MAC are applied post-signing; every such class is rejected
by a rule that precedes the MAC rule, which is exactly the ordering claim
being checked.

Part B — stateful sequences (replay after accept, expiry after accept,
corrupt-after-accept, persistence failure injection, on-disk state
content before acceptance is reported).

Part C — journal state machine: P7 (blocking states block new intents,
can_authorize_action, reconcile-only clears) and P6 (ack binding: any
malformed/forged/mismatched ack => OUTCOME_UNKNOWN, never a phantom
SIMULATED_ACK_VERIFIED; explicit accepted=false => FAILED).

LIMITS (stated, not hidden): exhaustive over the ABSTRACT input classes
above, not over all byte strings; HMAC checked with the public test key
(crypto correctness itself is covered by the 12-vector cross-language
battery); single device/session configuration; no power-loss/fault
injection on the state file beyond the injected persistence failure.

Usage:
  python scripts/gate_model_check.py --out results/gate_model_check
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.journal import (
    ActionJournal,
    JournalError,
    JournalState,
)
from control.protocol import (
    ACK_TYPE,
    sign_ack,
    sign_command,
)
from control.safety_gate import SafetyGate

KEY = bytes.fromhex(
    "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738")
DEVICE = "sim-statcom-bus18"
BUS = 18
SESSION = "sess-model-check"
NOW = 1_000_000
LAST_SEED = 5

PARSE_LEVELS = ("ok", "extra", "missing", "bad_type", "non_int",
                "no_simflag", "wrong_type")
ENV_LEVELS = ("ok", "below", "above")
FRESH_LEVELS = ("fresh", "expired", "not_yet")
DEV_LEVELS = ("match", "id_mismatch", "bus_mismatch")
SESS_LEVELS = ("match", "mismatch")
SEQ_LEVELS = ("fresh", "equal", "below")
MAC_LEVELS = ("ok", "bad")
STATE_LEVELS = ("ok", "corrupt", "foreign")


def _base_payload() -> dict:
    return {
        "type": "SimStatcomReferenceV1",
        "device_id": DEVICE,
        "bus": BUS,
        "v_ref_pu_milli": 1020,
        "issued_at_ms": NOW - 100,
        "expires_at_ms": NOW + 2000,
        "seq": LAST_SEED + 1,
        "session_id": SESSION,
        "action_id": "act-model-check",
        "simulation_only": True,
    }


def build_command(parse_c, env, fresh, dev_c, sess, seq_c, mac_c) -> dict:
    """Signed-when-possible command for the class combination.

    Base is signed with all dimensions valid. Mutations applied after
    signing intentionally leave a stale MAC for classes whose rejection
    rule precedes the MAC rule (that ordering is what is being checked).
    """
    payload = _base_payload()
    if fresh == "expired":
        payload["issued_at_ms"] = NOW - 10_000
        payload["expires_at_ms"] = NOW - 1_000
    elif fresh == "not_yet":
        payload["issued_at_ms"] = NOW + 10_000
        payload["expires_at_ms"] = NOW + 20_000
    if seq_c == "equal":
        payload["seq"] = LAST_SEED
    elif seq_c == "below":
        payload["seq"] = LAST_SEED - 1
    if dev_c == "id_mismatch":
        payload["device_id"] = "other-device"
    elif dev_c == "bus_mismatch":
        payload["bus"] = 999
    if sess == "mismatch":
        payload["session_id"] = "other-session"

    cmd = sign_command(KEY, payload)   # canonical refuses bad v_ref/seq<0,
    # so envelope-below/above and non-int classes are mutated post-sign:
    if env == "below":
        cmd["v_ref_pu_milli"] = 999
    elif env == "above":
        cmd["v_ref_pu_milli"] = 1051
    if parse_c == "extra":
        cmd["extra_field"] = 1
    elif parse_c == "missing":
        del cmd["action_id"]
    elif parse_c == "bad_type":
        cmd["v_ref_pu_milli"] = "1020"
    elif parse_c == "non_int":
        cmd["seq"] = 1.5
    elif parse_c == "no_simflag":
        cmd["simulation_only"] = False
    elif parse_c == "wrong_type":
        cmd["type"] = "EvilCommandV9"
    if mac_c == "bad":
        m = cmd["mac"]
        cmd["mac"] = ("0" if m[0] != "0" else "1") + m[1:]
    return cmd


def expected_verdict(parse_c, env, fresh, dev_c, sess, seq_c, mac_c,
                     state_c) -> tuple:
    """Independent first-failure-wins model of the rule order."""
    if state_c in ("corrupt", "foreign"):
        # foreign-session state is converted to corrupt by the loader
        # (ProtocolError inside _load_state => fail-closed corrupt state)
        return False, "corrupt_gate_state"
    if parse_c != "ok":
        return False, "parse"
    if dev_c != "match":
        return False, "device_binding_mismatch"
    if env != "ok":
        return False, "v_ref_out_of_envelope"
    if fresh == "expired":
        return False, "expired"
    if fresh == "not_yet":
        return False, "not_yet_valid"
    if sess == "mismatch":
        return False, "session_mismatch"
    if seq_c != "fresh":
        return False, "replay_detected"
    if mac_c == "bad":
        return False, "mac_invalid"
    return True, "accepted"


def _match(reason: str, kind: str) -> bool:
    if kind == "accepted":
        return reason == "accepted"
    if kind == "parse":
        return reason.startswith("parse:")
    if kind == "corrupt_gate_state":
        return reason.startswith("corrupt_gate_state")
    if kind == "constructor_refuses":
        return reason.startswith("constructor:")
    return reason == kind


def run_gate_product(tmp: Path) -> dict:
    violations = []
    n = 0
    accepts = 0
    for state_c in STATE_LEVELS:
        for parse_c in PARSE_LEVELS:
            for env in ENV_LEVELS:
                for fresh in FRESH_LEVELS:
                    for dev_c in DEV_LEVELS:
                        for sess in SESS_LEVELS:
                            for seq_c in SEQ_LEVELS:
                                for mac_c in MAC_LEVELS:
                                    n += 1
                                    state_path = tmp / "gate-state.json"
                                    if state_path.exists():
                                        state_path.unlink()
                                    if state_c == "ok":
                                        state_path.write_text(json.dumps({
                                            "session_id": SESSION,
                                            "last_seq": {DEVICE: LAST_SEED},
                                        }))
                                    elif state_c == "foreign":
                                        state_path.write_text(json.dumps({
                                            "session_id": "OTHER",
                                            "last_seq": {},
                                        }))
                                    else:
                                        state_path.write_text("{corrupt!!")
                                    cmd = build_command(
                                        parse_c, env, fresh, dev_c, sess,
                                        seq_c, mac_c)
                                    exp_accept, exp_kind = expected_verdict(
                                        parse_c, env, fresh, dev_c, sess,
                                        seq_c, mac_c, state_c)
                                    try:
                                        gate = SafetyGate(
                                            key=KEY, device_id=DEVICE,
                                            bus=BUS, session_id=SESSION,
                                            state_path=state_path)
                                        v = gate.authorize(cmd, NOW)
                                        accepted, reason = v.accepted, v.reason
                                    except Exception as exc:  # constructor
                                        accepted = False
                                        reason = f"constructor:{type(exc).__name__}"
                                        if state_c != "foreign":
                                            violations.append({
                                                "kind": "unexpected_exception",
                                                "combo": [parse_c, env, fresh,
                                                          dev_c, sess, seq_c,
                                                          mac_c, state_c],
                                                "error": repr(exc),
                                            })
                                            continue
                                    ok = (accepted == exp_accept) and \
                                        _match(reason, exp_kind)
                                    if not ok:
                                        violations.append({
                                            "kind": "verdict_mismatch",
                                            "combo": [parse_c, env, fresh,
                                                      dev_c, sess, seq_c,
                                                      mac_c, state_c],
                                            "expected": [exp_accept, exp_kind],
                                            "actual": [accepted, reason],
                                        })
                                    if accepted:
                                        accepts += 1
                                        # P1: accepted envelope in [1000,1050]
                                        if not (1000 <= cmd["v_ref_pu_milli"]
                                                <= 1050):
                                            violations.append({
                                                "kind": "P1_envelope",
                                                "combo": [parse_c, env, fresh,
                                                          dev_c, sess, seq_c,
                                                          mac_c, state_c],
                                            })
                                        # P2: state persisted before accept
                                        on_disk = json.loads(
                                            state_path.read_text())
                                        if on_disk["last_seq"].get(DEVICE) \
                                                != cmd["seq"]:
                                            violations.append({
                                                "kind": "P2_state_before_"
                                                        "accept",
                                                "on_disk": on_disk,
                                            })
    return {"n_combinations": n, "n_accepts": accepts,
            "violations": violations}


def run_sequences(tmp: Path) -> dict:
    violations = []
    checks = 0

    def fresh_gate(name: str, seed_last=None) -> SafetyGate:
        p = tmp / f"seq-{name}.json"
        if p.exists():
            p.unlink()
        if seed_last is not None:
            p.write_text(json.dumps({"session_id": SESSION,
                                     "last_seq": {DEVICE: seed_last}}))
        return SafetyGate(key=KEY, device_id=DEVICE, bus=BUS,
                          session_id=SESSION, state_path=p)

    def cmd(seq: int, issued=NOW - 100, expires=NOW + 2000) -> dict:
        p = _base_payload()
        p["seq"] = seq
        p["issued_at_ms"] = issued
        p["expires_at_ms"] = expires
        return sign_command(KEY, p)

    # S1: accept then replay same command
    g = fresh_gate("s1", seed_last=LAST_SEED)
    v1 = g.authorize(cmd(LAST_SEED + 1), NOW)
    v2 = g.authorize(cmd(LAST_SEED + 1), NOW)
    checks += 2
    if not (v1.accepted and not v2.accepted
            and v2.reason == "replay_detected"):
        violations.append({"seq": "S1", "v1": v1.as_dict(),
                           "v2": v2.as_dict()})

    # S2: accept seq+1, seq+2, then replay seq+1
    g = fresh_gate("s2", seed_last=LAST_SEED)
    a = g.authorize(cmd(LAST_SEED + 1), NOW)
    b = g.authorize(cmd(LAST_SEED + 2), NOW)
    c = g.authorize(cmd(LAST_SEED + 1), NOW)
    checks += 3
    if not (a.accepted and b.accepted and not c.accepted
            and c.reason == "replay_detected"):
        violations.append({"seq": "S2", "a": a.as_dict(), "b": b.as_dict(),
                           "c": c.as_dict()})

    # S3: expiry after a once-valid command (replayed late => expired)
    g = fresh_gate("s3", seed_last=LAST_SEED)
    late = cmd(LAST_SEED + 1, issued=NOW - 10_000, expires=NOW - 1_000)
    a = g.authorize(cmd(LAST_SEED + 1), NOW)
    later = NOW + 60_000
    b = g.authorize(cmd(LAST_SEED + 1), NOW)     # replay at same now
    c = g.authorize(late, NOW)                   # expired by construction
    checks += 3
    if not (a.accepted and not b.accepted and not c.accepted):
        violations.append({"seq": "S3", "a": a.as_dict(), "b": b.as_dict(),
                           "c": c.as_dict()})
    # a fresh command replayed AFTER its own expiry window
    p = _base_payload()
    p["seq"] = LAST_SEED + 1
    p["issued_at_ms"] = NOW - 100
    p["expires_at_ms"] = NOW + 500
    fc = sign_command(KEY, p)
    g2 = fresh_gate("s3b", seed_last=LAST_SEED)
    a2 = g2.authorize(fc, NOW)
    b2 = g2.authorize(fc, NOW + 10_000)          # after expires => expired
    checks += 2
    if not (a2.accepted and not b2.accepted
            and b2.reason == "expired"):
        violations.append({"seq": "S3b", "a2": a2.as_dict(),
                           "b2": b2.as_dict()})
    _ = later

    # S4: accept, then the on-disk state is corrupted and a NEW gate
    # instance loads it => fail closed (reload path)
    g = fresh_gate("s4", seed_last=LAST_SEED)
    a = g.authorize(cmd(LAST_SEED + 1), NOW)
    g.state_path.write_text("{{{{ not json")
    try:
        g2 = SafetyGate(key=KEY, device_id=DEVICE, bus=BUS,
                        session_id=SESSION, state_path=g.state_path)
        b = g2.authorize(cmd(LAST_SEED + 2), NOW)
        b_reason = b.reason
        b_ok = not b.accepted and b_reason.startswith("corrupt_gate_state")
    except Exception as exc:
        b_ok = False
        b_reason = f"constructor:{type(exc).__name__}"
    checks += 2
    if not (a.accepted and b_ok):
        violations.append({"seq": "S4", "a": a.as_dict(),
                           "b_reason": b_reason})

    # S5: persistence failure => reject + state unchanged (P2)
    g = fresh_gate("s5", seed_last=LAST_SEED)
    before = g.state_path.read_text()

    def _boom():
        raise OSError("injected persistence failure")
    g._persist = _boom                       # type: ignore[method-assign]
    v = g.authorize(cmd(LAST_SEED + 1), NOW)
    checks += 1
    after = g.state_path.read_text()
    if not (not v.accepted
            and v.reason.startswith("state_persistence_failed")
            and before == after
            and g.current_last_seq(DEVICE) == LAST_SEED):
        violations.append({"seq": "S5", "v": v.as_dict(),
                           "state_unchanged": before == after})

    # S6: fresh seq with corrupted mac => mac rule (after accept of seq+1)
    g = fresh_gate("s6", seed_last=LAST_SEED)
    a = g.authorize(cmd(LAST_SEED + 1), NOW)
    bad = cmd(LAST_SEED + 2)
    bad["mac"] = "f" * len(bad["mac"])
    b = g.authorize(bad, NOW)
    checks += 2
    if not (a.accepted and not b.accepted and b.reason == "mac_invalid"):
        violations.append({"seq": "S6", "a": a.as_dict(), "b": b.as_dict()})

    return {"n_checks": checks, "violations": violations}


def _mk_journal(tmp: Path, name: str) -> ActionJournal:
    db = tmp / f"journal-{name}.db"
    if db.exists():
        db.unlink()
    j = ActionJournal(db, key=KEY)
    j._ensure_schema()          # an existing-but-empty journal => NO_ACTION
    return j


def _valid_cmd_for(action_id: str, target_milli: int = 1030, seq: int = 0
                   ) -> dict:
    return sign_command(KEY, {
        "type": "SimStatcomReferenceV1",
        "device_id": DEVICE,
        "bus": BUS,
        "v_ref_pu_milli": target_milli,
        "issued_at_ms": 10_000,
        "expires_at_ms": 12_000,
        "seq": seq,
        "session_id": SESSION,
        "action_id": action_id,
        "simulation_only": True,
    })


def _ack_for(cmd: dict, **over) -> dict:
    a = {
        "type": ACK_TYPE,
        "action_id": cmd["action_id"],
        "device_id": cmd["device_id"],
        "bus": cmd["bus"],
        "target_pu_milli": cmd["v_ref_pu_milli"],
        "command_seq": cmd["seq"],
        "accepted": True,
        "simulation_only": True,
    }
    a.update(over)
    return sign_ack(KEY, a)


def run_journal_checks(tmp: Path) -> dict:
    violations = []
    checks = 0

    def note(cond, tag, detail=None):
        nonlocal checks
        checks += 1
        if not cond:
            violations.append({"check": tag, "detail": detail})

    # --- P7: blocking states
    j = _mk_journal(tmp, "p7")
    st = j.status()
    note(st.state == "NO_ACTION.value" or
         st.state == JournalState.NO_ACTION.value, "P7_fresh_idle",
         st.as_dict())
    note(st.can_authorize_action is True, "P7_fresh_can_auth", st.as_dict())

    j.record_intent("a1", DEVICE, BUS, 1030, now=1.0)
    st = j.status()
    note(st.state == JournalState.INTENT_RECORDED.value,
         "P7_intent_state", st.as_dict())
    note(st.can_authorize_action is False, "P7_intent_blocks_auth",
         st.as_dict())
    try:
        j.record_intent("a2", DEVICE, BUS, 1031, now=2.0)
        note(False, "P7_intent_while_blocking_raises", "no raise")
    except JournalError:
        note(True, "P7_intent_while_blocking_raises")

    j.bind_command("a1", _valid_cmd_for("a1"), now=1.5)
    st = j.status()
    note(st.state == JournalState.COMMAND_BOUND.value, "P7_bound_state",
         st.as_dict())
    note(st.can_authorize_action is False, "P7_bound_blocks_auth",
         st.as_dict())
    try:
        j.record_intent("a2", DEVICE, BUS, 1031, now=2.0)
        note(False, "P7_bound_intent_raises", "no raise")
    except JournalError:
        note(True, "P7_bound_intent_raises")

    j.mark_outcome_unknown("a1", now=2.0, detail="timeout")
    st = j.status()
    note(st.state == JournalState.OUTCOME_UNKNOWN.value,
         "P7_unknown_state", st.as_dict())
    note(st.can_authorize_action is False, "P7_unknown_blocks_auth",
         st.as_dict())
    try:
        j.record_intent("a2", DEVICE, BUS, 1031, now=3.0)
        note(False, "P7_unknown_intent_raises", "no raise")
    except JournalError:
        note(True, "P7_unknown_intent_raises")

    # reconcile is the ONLY way out
    j.reconcile("a1", "abandoned", now=4.0)
    st = j.status()
    note(st.state == JournalState.NO_ACTION.value, "P7_reconcile_clears",
         st.as_dict())
    note(st.can_authorize_action is True, "P7_reconcile_restores_auth",
         st.as_dict())
    try:
        j.reconcile("a1", "abandoned", now=5.0)
        note(False, "P7_reconcile_only_from_blocking", "no raise")
    except JournalError:
        note(True, "P7_reconcile_only_from_blocking")

    # STATE_UNKNOWN also blocks (code superset of the doc list)
    j2 = _mk_journal(tmp, "p7b")
    j2.record_intent("b1", DEVICE, BUS, 1030, now=1.0)
    j2.mark_state_unknown("b1", now=1.1, detail="inconsistent evidence")
    st = j2.status()
    note(st.state == JournalState.STATE_UNKNOWN.value, "P7_state_unknown",
         st.as_dict())
    note(st.can_authorize_action is False,
         "P7_state_unknown_blocks_auth", st.as_dict())

    # missing journal file => fail closed (P7/P8 evidence rule)
    j3 = ActionJournal(tmp / "does-not-exist.db", key=KEY)
    st = j3.status()
    note(st.state == JournalState.STATE_UNKNOWN.value,
         "P7_missing_journal_unknown", st.as_dict())
    note(st.can_authorize_action is False,
         "P7_missing_journal_blocks", st.as_dict())

    # --- P6: ack binding (mutators run BEFORE signing so the MAC stays
    # valid; only the bad_mac case corrupts the MAC after signing)
    def cycle(tag, ack_mutator=None, expected_state=None, expect_true=None,
              digest_mutator=None, corrupt_mac=False, post_mutator=None):
        jx = _mk_journal(tmp, f"p6-{tag}")
        jx.record_intent(f"p6-{tag}", DEVICE, BUS, 1030, now=1.0)
        cmd = _valid_cmd_for(f"p6-{tag}")
        dg = jx.bind_command(f"p6-{tag}", cmd, now=1.5)
        if digest_mutator:
            dg = digest_mutator(dg)
        ack = {
            "type": ACK_TYPE,
            "action_id": cmd["action_id"],
            "device_id": cmd["device_id"],
            "bus": cmd["bus"],
            "target_pu_milli": cmd["v_ref_pu_milli"],
            "command_seq": cmd["seq"],
            "accepted": True,
            "simulation_only": True,
            "ack_time_ms": 2_000,
            "failure_code": None,
        }
        if ack_mutator:
            ack = ack_mutator(ack)
        ack = sign_ack(KEY, ack)
        if post_mutator:                 # canonical refuses these classes
            ack = post_mutator(ack)      # (checked BEFORE mac in verify)
        if corrupt_mac:
            ack = {**ack, "mac": "0" * len(ack["mac"])}
        res = jx.verify_ack(f"p6-{tag}", ack, dg, now=2.0)
        st = jx.status()
        if expect_true is not None:
            note(res is expect_true, f"P6_{tag}_result", st.as_dict())
        if expected_state is not None:
            note(st.state == expected_state.value, f"P6_{tag}_state",
                 st.as_dict())

    cycle("perfect", expected_state=JournalState.SIMULATED_ACK_VERIFIED,
          expect_true=True)
    cycle("wrong_action",
          ack_mutator=lambda a: {**a, "action_id": "other"},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_device",
          ack_mutator=lambda a: {**a, "device_id": "other"},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_bus",
          ack_mutator=lambda a: {**a, "bus": 999},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_target",
          ack_mutator=lambda a: {**a, "target_pu_milli": 1049},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_seq",
          ack_mutator=lambda a: {**a, "command_seq": 99},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_type",
          post_mutator=lambda a: {**a, "type": "EvilAckV9"},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("no_simflag",
          post_mutator=lambda a: {**a, "simulation_only": False},
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("bad_mac", corrupt_mac=True,
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("wrong_digest",
          digest_mutator=lambda d: "0" * len(d),
          expected_state=JournalState.OUTCOME_UNKNOWN, expect_true=False)
    cycle("explicit_failure",
          ack_mutator=lambda a: {**a, "accepted": False,
                                 "failure_code": "sim-rejected"},
          expected_state=JournalState.FAILED, expect_true=False)

    return {"n_checks": checks, "violations": violations}


def run_all() -> dict:
    tmp = Path(tempfile.mkdtemp(prefix="gate-model-check-"))
    try:
        product = run_gate_product(tmp)
        sequences = run_sequences(tmp)
        journal = run_journal_checks(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    all_v = (product["violations"] + sequences["violations"]
             + journal["violations"])
    props = {
        "P1_envelope": [v for v in all_v if "P1" in str(v.get("kind", ""))
                        or "P1" in str(v.get("check", ""))],
        "P2_replay_state": [v for v in all_v
                            if "P2" in str(v.get("kind", ""))
                            or v.get("kind") == "verdict_mismatch"
                            and v.get("expected", [None, None])[1]
                            in ("replay_detected",)],
        "P3_fail_closed": [v for v in all_v
                           if "corrupt" in str(v)
                           or "constructor" in str(v.get("kind", ""))],
        "P4_freshness": [v for v in all_v
                         if v.get("expected", [None, None])[1]
                         in ("expired", "not_yet_valid")
                         or "S3" in str(v.get("seq", ""))],
        "P5_binding": [v for v in all_v
                       if v.get("expected", [None, None])[1]
                       in ("session_mismatch", "device_binding_mismatch")],
        "P6_ack": [v for v in all_v if str(v.get("check", "")).startswith(
            "P6_")],
        "P7_blocking": [v for v in all_v if str(v.get("check", "")).startswith(
            "P7_")],
    }
    report = {
        "analysis": "exhaustive abstract-class model check of gate + "
                    "journal (P1-P7)",
        "method": {
            "gate_product": "full cross-product of 8 abstract dimensions "
                            "over the REAL authorize() (real HMAC, real "
                            "state file), expected verdict from an "
                            "independent first-failure-wins model",
            "sequences": "stateful accept/replay/expiry/corruption/"
                         "persistence-injection scripts",
            "journal": "real ActionJournal (sqlite): blocking-state and "
                       "ack-binding checks",
            "abstractions": "exhaustive over abstract classes, not all "
                            "byte strings; public test key; no power-loss "
                            "fault injection beyond the injected "
                            "persistence failure",
        },
        "gate_product": {k: v for k, v in product.items()
                         if k != "violations"},
        "sequences": {k: v for k, v in sequences.items()
                      if k != "violations"},
        "journal": {k: v for k, v in journal.items()
                    if k != "violations"},
        "properties": {k: {"violations": len(v)} for k, v in props.items()},
        "violations": all_v,
        "result": "PASS" if not all_v else "FAIL",
        "limits": [
            "Not a proof over all byte strings or all keys.",
            "Crypto correctness rests on the cross-language vector "
            "battery, not on this model check.",
            "Single device/session configuration.",
            "Journal durability under power loss is out of scope (A4).",
        ],
    }
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "gate_model_check"))
    args = ap.parse_args()

    report = run_all()
    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Gate + Journal Model Check (P1-P7) — exhaustive abstract "
          "classes\n",
          f"- result: **{report['result']}** "
          f"({len(report['violations'])} violations)",
          f"- gate cross-product: "
          f"{report['gate_product']['n_combinations']:,} combinations "
          f"({report['gate_product']['n_accepts']} accepted)",
          f"- stateful sequences: {report['sequences']['n_checks']} checks",
          f"- journal (P6/P7): {report['journal']['n_checks']} checks\n",
          "| property | violations |", "|---|---:|"]
    for k, v in report["properties"].items():
        md.append(f"| {k} | {v['violations']} |")
    md.append("\n## Method\n")
    for k, v in report["method"].items():
        md.append(f"- **{k}**: {v}")
    md.append("\n## Limits (stated)\n")
    for lim in report["limits"]:
        md.append(f"- {lim}")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  result={report['result']} combos="
          f"{report['gate_product']['n_combinations']} "
          f"seq={report['sequences']['n_checks']} "
          f"journal={report['journal']['n_checks']} "
          f"violations={len(report['violations'])}")
    for v in report["violations"][:5]:
        print(f"  VIOLATION: {v}")
    return 0 if report["result"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
