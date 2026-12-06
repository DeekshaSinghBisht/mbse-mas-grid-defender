"""Immutable, hash-chained audit log (research track).

Append-only log where every entry carries the SHA-256 hash of the previous
entry, forming a tamper-evident chain. Any modification to a historical entry
breaks the chain and is detected on verification. This is a local-file
analogue of QuanFraud's on-chain audit trail — same tamper-evidence property,
no blockchain required.

SAFETY / CLAIMS NOTE
--------------------
Single-node SQLite/JSONL simulation. No distributed consensus, no power-loss
guarantees, no multi-host fencing. A local hash chain proves internal
consistency of *this* log; it does not prove anything to an external auditor
without a trusted timestamp or anchor. See docs/quantum_track.md.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path

GENESIS_HASH = "0" * 64


def _sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@dataclass
class AuditEntry:
    index: int
    timestamp: float
    action_id: str
    event_type: str
    details: dict
    previous_hash: str
    hash: str

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "timestamp": self.timestamp,
            "action_id": self.action_id,
            "event_type": self.event_type,
            "details": self.details,
            "previous_hash": self.previous_hash,
            "hash": self.hash,
        }

    @classmethod
    def compute_hash(
        cls,
        index: int,
        timestamp: float,
        action_id: str,
        event_type: str,
        details: dict,
        previous_hash: str,
    ) -> str:
        payload = json.dumps(
            {
                "index": index,
                "timestamp": timestamp,
                "action_id": action_id,
                "event_type": event_type,
                "details": details,
                "previous_hash": previous_hash,
            },
            sort_keys=True,
        ).encode()
        return _sha256_hex(payload)


class ImmutableAudit:
    """Append-only hash-chained audit log stored as JSONL.

    Each line is one AuditEntry JSON object. ``hash`` covers all fields
    including ``previous_hash``, so the chain is tamper-evident: altering any
    historical entry invalidates its own hash and every subsequent entry's
    ``previous_hash``.
    """

    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._entries: list[AuditEntry] = []
        self._load_or_genesis()

    # ----- internal ------------------------------------------------------
    def _load_or_genesis(self) -> None:
        if not self.path.exists():
            self._write_entry(
                action_id="genesis",
                event_type="genesis",
                details={"note": "audit log initialized"},
            )
            return
        with self.path.open("r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                obj = json.loads(line)
                self._entries.append(
                    AuditEntry(
                        index=obj["index"],
                        timestamp=obj["timestamp"],
                        action_id=obj["action_id"],
                        event_type=obj["event_type"],
                        details=obj["details"],
                        previous_hash=obj["previous_hash"],
                        hash=obj["hash"],
                    )
                )

    def _write_entry(
        self,
        action_id: str,
        event_type: str,
        details: dict,
    ) -> AuditEntry:
        if self._entries:
            previous_hash = self._entries[-1].hash
            index = self._entries[-1].index + 1
        else:
            previous_hash = GENESIS_HASH
            index = 0
        timestamp = time.time()
        entry_hash = AuditEntry.compute_hash(
            index, timestamp, action_id, event_type, details, previous_hash
        )
        entry = AuditEntry(
            index=index,
            timestamp=timestamp,
            action_id=action_id,
            event_type=event_type,
            details=details,
            previous_hash=previous_hash,
            hash=entry_hash,
        )
        self._entries.append(entry)
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry.to_dict(), sort_keys=True) + "\n")
        return entry

    # ----- public API ----------------------------------------------------
    def append(
        self,
        action_id: str,
        event_type: str,
        details: dict | None = None,
    ) -> AuditEntry:
        """Append an audit entry. Returns the written entry."""
        return self._write_entry(
            action_id, event_type, details if details is not None else {}
        )

    def verify(self) -> tuple[bool, str | None]:
        """Verify the full chain. Returns (ok, failure_reason)."""
        previous_hash = GENESIS_HASH
        for entry in self._entries:
            if entry.previous_hash != previous_hash:
                return (
                    False,
                    f"chain broken at index {entry.index}: "
                    f"previous_hash {entry.previous_hash[:16]}... != expected "
                    f"{previous_hash[:16]}...",
                )
            expected = AuditEntry.compute_hash(
                entry.index,
                entry.timestamp,
                entry.action_id,
                entry.event_type,
                entry.details,
                entry.previous_hash,
            )
            if entry.hash != expected:
                return (
                    False,
                    f"hash mismatch at index {entry.index}: entry hash "
                    f"{entry.hash[:16]}... != recomputed {expected[:16]}...",
                )
            previous_hash = entry.hash
        return True, None

    def tamper_detected(self) -> bool:
        ok, _ = self.verify()
        return not ok

    def entries(self) -> list[AuditEntry]:
        return list(self._entries)

    def latest(self) -> AuditEntry | None:
        return self._entries[-1] if self._entries else None

    def __len__(self) -> int:
        return len(self._entries)
