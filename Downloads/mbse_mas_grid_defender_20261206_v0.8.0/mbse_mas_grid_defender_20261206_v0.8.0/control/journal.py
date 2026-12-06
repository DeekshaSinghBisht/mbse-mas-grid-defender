"""Action journal: intent -> command binding -> outcome, with SQLite persistence.

STATE MACHINE (only states with actual evidence are used):

    NO_ACTION              no intent recorded yet (or reconciled back to idle)
    INTENT_RECORDED        intent recorded BEFORE simulated dispatch
    COMMAND_BOUND          signed command digest bound to the action id
    OUTCOME_UNKNOWN        dispatch attempted; no valid simulated ack arrived
                           (timeout, actuator failure, crash window)
    SIMULATED_ACK_VERIFIED a simulated ack with valid MAC and correct binding
                           was locally verified
    FAILED                 simulated ack explicitly reported accepted=false
    STATE_UNKNOWN          journal record corrupt/unreadable evidence

EVIDENCE RULES (do not overclaim):
- SIMULATED_ACK_VERIFIED proves only that a *simulated* acknowledgment passed
  local checks. It does NOT prove physical delivery or physical application.
- Delivery status: unknown unless separately supported.
- Physical application status: unknown, always, in this prototype.
- A local SQLite row does NOT prove rollback resistance, power-loss safety,
  or multi-host fencing, and does NOT provide exactly-once physical action.
- If records are missing or inconsistent => fail closed (STATE_UNKNOWN),
  can_authorize_action = false.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

from .protocol import (
    ACK_TYPE,
    canonical_command_bytes,
    verify_mac,
)


class JournalState(str, Enum):
    NO_ACTION = "NO_ACTION"
    INTENT_RECORDED = "INTENT_RECORDED"
    COMMAND_BOUND = "COMMAND_BOUND"
    OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
    SIMULATED_ACK_VERIFIED = "SIMULATED_ACK_VERIFIED"
    FAILED = "FAILED"
    STATE_UNKNOWN = "STATE_UNKNOWN"


# States that block new authorization until explicit reconciliation.
BLOCKING_STATES = {
    JournalState.INTENT_RECORDED,
    JournalState.COMMAND_BOUND,
    JournalState.OUTCOME_UNKNOWN,
    JournalState.STATE_UNKNOWN,
}


class JournalError(RuntimeError):
    pass


def _sha256_hex(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


@dataclass
class JournalStatus:
    state: str
    current_action_id: str | None
    command_bound: bool
    mock_ack_verified: bool
    command_digest: str | None
    target_pu_milli: int | None
    delivery_status: str          # always 'unknown' in this prototype
    physical_application_status: str  # always 'unknown'
    can_authorize_action: bool
    detail: str

    def as_dict(self) -> dict:
        return {
            "journal_state": self.state,
            "current_action_id": self.current_action_id,
            "command_bound": self.command_bound,
            "mock_ack_verified": self.mock_ack_verified,
            "command_digest": self.command_digest,
            "target_pu_milli": self.target_pu_milli,
            "delivery_status": self.delivery_status,
            "physical_application_status": self.physical_application_status,
            "can_authorize_action": self.can_authorize_action,
            "detail": self.detail,
        }


class ActionJournal:
    """SQLite-backed action journal.

    Construction does NOT create the database file. The schema is created
    lazily on the first write operation, so ``status()`` on a missing or
    unreadable journal fails closed (STATE_UNKNOWN) instead of silently
    inventing an empty journal.
    """

    def __init__(self, db_path: Path, key: bytes):
        self.db_path = Path(db_path)
        self.key = key
        if not key:
            raise ValueError("journal key must be non-empty")

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS actions (
                    action_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    bus INTEGER NOT NULL,
                    target_pu_milli INTEGER NOT NULL,
                    seq INTEGER NOT NULL,
                    session_id TEXT NOT NULL,
                    command_digest TEXT,
                    intent_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    detail TEXT,
                    ack TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS journal_meta (
                    k TEXT PRIMARY KEY,
                    v TEXT NOT NULL
                )
                """
            )
            # Mark corrupt rows at init if any (evidence rule).
            conn.commit()

    # ----- helpers -------------------------------------------------------
    def _meta_get(self, conn, k: str) -> str | None:
        row = conn.execute("SELECT v FROM journal_meta WHERE k=?", (k,)).fetchone()
        return row["v"] if row else None

    def _meta_set(self, conn, k: str, v: str) -> None:
        conn.execute(
            "INSERT INTO journal_meta(k,v) VALUES(?,?) "
            "ON CONFLICT(k) DO UPDATE SET v=excluded.v",
            (k, v),
        )

    def _row_state(self, row: sqlite3.Row) -> JournalState:
        try:
            return JournalState(row["state"])
        except (ValueError, KeyError):
            return JournalState.STATE_UNKNOWN

    def latest_action(self, conn) -> sqlite3.Row | None:
        return conn.execute(
            "SELECT * FROM actions ORDER BY intent_at DESC, rowid DESC LIMIT 1"
        ).fetchone()

    # ----- API -----------------------------------------------------------
    def record_intent(
        self,
        action_id: str,
        device_id: str,
        bus: int,
        target_pu_milli: int,
        now: float,
    ) -> None:
        """Record intent BEFORE dispatch. Duplicate action ids are rejected."""
        if not action_id or not isinstance(action_id, str):
            raise JournalError("action_id required")
        if not math.isfinite(now):
            raise JournalError("now must be finite")
        self._ensure_schema()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT state FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if existing is not None:
                raise JournalError(f"duplicate action_id {action_id!r}")
            # Unclosed previous action must be reconciled first.
            prev = self.latest_action(conn)
            if prev is not None and self._row_state(prev) in BLOCKING_STATES:
                raise JournalError(
                    f"previous action {prev['action_id']} in state "
                    f"{prev['state']}; reconcile before new intent"
                )
            conn.execute(
                "INSERT INTO actions(action_id,state,device_id,bus,target_pu_milli,"
                "seq,session_id,command_digest,intent_at,updated_at,detail,ack) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,NULL)",
                (
                    action_id, JournalState.INTENT_RECORDED.value, device_id, bus,
                    target_pu_milli, -1, "", None, now, now,
                    "intent recorded before simulated dispatch",
                ),
            )
            conn.commit()

    def bind_command(
        self, action_id: str, command: dict[str, Any], now: float
    ) -> str:
        """Bind a signed command to the action; returns the command digest."""
        digest = _sha256_hex(canonical_command_bytes(command))
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown action_id {action_id!r}")
            state = self._row_state(row)
            if state == JournalState.COMMAND_BOUND:
                if row["command_digest"] == digest:
                    return digest  # idempotent re-bind of identical command
                raise JournalError("action already bound to a different command")
            if state != JournalState.INTENT_RECORDED:
                raise JournalError(f"cannot bind from state {state.value}")
            if command.get("action_id") != action_id:
                raise JournalError("command action_id mismatch")
            if command.get("device_id") != row["device_id"]:
                raise JournalError("command device mismatch")
            if command.get("bus") != row["bus"]:
                raise JournalError("command bus mismatch")
            if command.get("v_ref_pu_milli") != row["target_pu_milli"]:
                raise JournalError("command target mismatch")
            conn.execute(
                "UPDATE actions SET state=?, command_digest=?, seq=?, "
                "session_id=?, updated_at=?, detail=? WHERE action_id=?",
                (
                    JournalState.COMMAND_BOUND.value, digest,
                    int(command["seq"]), str(command["session_id"]), now,
                    "command bound to action", action_id,
                ),
            )
            conn.commit()
        return digest

    def mark_outcome_unknown(self, action_id: str, now: float, detail: str) -> None:
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown action_id {action_id!r}")
            conn.execute(
                "UPDATE actions SET state=?, updated_at=?, detail=? "
                "WHERE action_id=?",
                (JournalState.OUTCOME_UNKNOWN.value, now, detail, action_id),
            )
            conn.commit()

    def record_simulated_failure(self, action_id: str, now: float, detail: str) -> None:
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                raise JournalError(f"unknown action_id {action_id!r}")
            conn.execute(
                "UPDATE actions SET state=?, updated_at=?, detail=? "
                "WHERE action_id=?",
                (JournalState.FAILED.value, now, detail, action_id),
            )
            conn.commit()

    def verify_ack(
        self,
        action_id: str,
        ack: dict[str, Any],
        expected_digest: str,
        now: float,
    ) -> bool:
        """Verify a simulated acknowledgment binds to this action + command.

        Rejects: malformed, forged MAC, wrong device/bus/target/seq/action.
        On success => SIMULATED_ACK_VERIFIED (still only simulated evidence).
        On any failure => OUTCOME_UNKNOWN (fail closed).
        """
        try:
            if ack.get("type") != ACK_TYPE:
                raise JournalError("wrong ack type")
            if ack.get("action_id") != action_id:
                raise JournalError("ack action_id mismatch")
            if ack.get("simulation_only") is not True:
                raise JournalError("ack simulation_only must be true")
            if not verify_mac(self.key, ack, "ack"):
                raise JournalError("ack mac invalid")
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT * FROM actions WHERE action_id=?", (action_id,)
                ).fetchone()
                if row is None:
                    raise JournalError("unknown action_id")
                if row["command_digest"] != expected_digest:
                    raise JournalError("command digest mismatch")
                if ack.get("device_id") != row["device_id"]:
                    raise JournalError("ack device mismatch")
                if int(ack.get("bus", -1)) != row["bus"]:
                    raise JournalError("ack bus mismatch")
                if int(ack.get("target_pu_milli", -1)) != row["target_pu_milli"]:
                    raise JournalError("ack target mismatch")
                if int(ack.get("command_seq", -1)) != int(row["seq"]):
                    raise JournalError("ack seq mismatch")
                if ack.get("accepted") is True:
                    new_state = JournalState.SIMULATED_ACK_VERIFIED
                else:
                    new_state = JournalState.FAILED
                    f"simulated failure ack: {ack.get('failure_code')}"
                conn.execute(
                    "UPDATE actions SET state=?, updated_at=?, detail=?, ack=? "
                    "WHERE action_id=?",
                    (new_state.value, now, json.dumps(ack, sort_keys=True),
                     json.dumps(ack, sort_keys=True), action_id),
                )
                conn.commit()
            return new_state == JournalState.SIMULATED_ACK_VERIFIED
        except (JournalError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
            # Fail closed: unknown outcome.
            try:
                self.mark_outcome_unknown(action_id, now, f"ack_rejected:{exc}")
            except JournalError:
                pass
            return False

    def reconcile(self, action_id: str, outcome: str, now: float) -> None:
        """Explicit reconciliation after an unknown outcome.

        ``outcome`` must be one of: 'simulated_applied', 'simulated_failed',
        'abandoned'. Records the human/simulator decision; does not create
        physical evidence.
        """
        allowed = {"simulated_applied", "simulated_failed", "abandoned"}
        if outcome not in allowed:
            raise JournalError(f"outcome must be one of {sorted(allowed)}")
        self._ensure_schema()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT state FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if row is None:
                raise JournalError("unknown action_id")
            state = self._row_state(row)
            if state not in BLOCKING_STATES:
                raise JournalError(f"reconcile only from blocking states, not {state.value}")
            final = {
                "simulated_applied": JournalState.SIMULATED_ACK_VERIFIED,
                "simulated_failed": JournalState.FAILED,
                "abandoned": JournalState.NO_ACTION,
            }[outcome]
            conn.execute(
                "UPDATE actions SET state=?, updated_at=?, detail=? "
                "WHERE action_id=?",
                (final.value, now, f"reconciled:{outcome}", action_id),
            )
            conn.commit()

    def mark_state_unknown(self, action_id: str, now: float, detail: str) -> None:
        self._ensure_schema()
        with self._connect() as conn:
            conn.execute(
                "UPDATE actions SET state=?, updated_at=?, detail=? "
                "WHERE action_id=?",
                (JournalState.STATE_UNKNOWN.value, now, detail, action_id),
            )
            conn.commit()

    def status(self) -> JournalStatus:
        if not self.db_path.exists():
            return JournalStatus(
                state=JournalState.STATE_UNKNOWN.value,
                current_action_id=None, command_bound=False,
                mock_ack_verified=False, command_digest=None,
                target_pu_milli=None, delivery_status="unknown",
                physical_application_status="unknown",
                can_authorize_action=False,
                detail="journal file missing",
            )
        try:
            with self._connect() as conn:
                row = self.latest_action(conn)
        except sqlite3.Error as exc:
            return JournalStatus(
                state=JournalState.STATE_UNKNOWN.value,
                current_action_id=None, command_bound=False,
                mock_ack_verified=False, command_digest=None,
                target_pu_milli=None, delivery_status="unknown",
                physical_application_status="unknown",
                can_authorize_action=False,
                detail=f"journal unreadable: {exc}",
            )
        if row is None:
            return JournalStatus(
                state=JournalState.NO_ACTION.value,
                current_action_id=None, command_bound=False,
                mock_ack_verified=False, command_digest=None,
                target_pu_milli=None, delivery_status="unknown",
                physical_application_status="unknown",
                can_authorize_action=True,
                detail="no actions recorded",
            )
        state = self._row_state(row)
        bound = state in (
            JournalState.COMMAND_BOUND, JournalState.OUTCOME_UNKNOWN,
            JournalState.SIMULATED_ACK_VERIFIED, JournalState.FAILED,
        ) and bool(row["command_digest"])
        ack_ok = state == JournalState.SIMULATED_ACK_VERIFIED
        can = state not in BLOCKING_STATES
        return JournalStatus(
            state=state.value,
            current_action_id=row["action_id"],
            command_bound=bound,
            mock_ack_verified=ack_ok,
            command_digest=row["command_digest"],
            target_pu_milli=row["target_pu_milli"],
            delivery_status="unknown",
            physical_application_status="unknown",
            can_authorize_action=can,
            detail=row["detail"] or "",
        )
