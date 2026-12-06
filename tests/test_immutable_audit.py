"""Tests for immutable hash-chained audit log (control/immutable_audit.py).

Research-track tool-validation tests. Simulation-only local hash chain;
no blockchain, no distributed consensus.
"""

import json
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "control"))

from immutable_audit import (  # noqa: E402
    GENESIS_HASH,
    AuditEntry,
    ImmutableAudit,
)


def test_audit_starts_with_genesis(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    assert len(audit) == 1
    e = audit.latest()
    assert e.index == 0
    assert e.previous_hash == GENESIS_HASH
    assert e.event_type == "genesis"


def test_append_and_chain(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    e1 = audit.append("act-1", "intent_recorded", {"device": "d1", "bus": 18})
    e2 = audit.append("act-1", "command_bound", {"digest": "abc"})
    assert e1.index == 1
    assert e2.index == 2
    assert e2.previous_hash == e1.hash
    assert e1.hash != e2.hash


def test_verify_passes_on_clean_chain(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    audit.append("act-1", "intent_recorded", {})
    audit.append("act-1", "command_bound", {})
    ok, reason = audit.verify()
    assert ok is True
    assert reason is None


def test_verify_detects_tampering(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    audit.append("act-1", "intent_recorded", {})
    audit.append("act-1", "command_bound", {})

    # Tamper with the first real entry's details by rewriting the file.
    lines = p.read_text().strip().split("\n")
    entry = json.loads(lines[1])  # genesis is line 0
    entry["details"] = {"tampered": True}
    lines[1] = json.dumps(entry, sort_keys=True)
    p.write_text("\n".join(lines) + "\n")

    # Reload and verify - should fail.
    audit2 = ImmutableAudit(p)
    ok, reason = audit2.verify()
    assert ok is False
    assert reason is not None
    assert "chain" in reason.lower() or "hash" in reason.lower()


def test_tamper_detected_flag(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    assert audit.tamper_detected() is False
    audit.append("act-1", "intent_recorded", {})
    assert audit.tamper_detected() is False


def test_entry_hash_recomputes(tmp_path):
    p = tmp_path / "audit.jsonl"
    audit = ImmutableAudit(p)
    e = audit.append("act-1", "intent_recorded", {"k": "v"})
    expected = AuditEntry.compute_hash(
        e.index, e.timestamp, e.action_id, e.event_type, e.details, e.previous_hash
    )
    assert e.hash == expected
