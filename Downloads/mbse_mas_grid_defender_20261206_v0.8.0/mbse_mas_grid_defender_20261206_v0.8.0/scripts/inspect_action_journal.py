#!/usr/bin/env python3
"""Read-only status tool for the action journal (SQLite).

SIMULATION ONLY. Reports journal state, current action id, whether a command
is bound, whether a simulated acknowledgment was locally verified, delivery
status (unknown unless actually supported - it is not, in this prototype),
physical application status (always unknown), and ``can_authorize_action``.

    python scripts/inspect_action_journal.py path/to/journal.db

Exit codes: 0 = journal readable, 2 = journal missing/unreadable (fail closed).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.journal import ActionJournal

# Test-only key: the status tool does not verify MACs, but ActionJournal
# requires a key at construction. Read-only inspection never uses it.
_DUMMY_KEY = b"read-only-inspection-key"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("journal", type=Path, help="path to journal SQLite file")
    ap.add_argument("--pretty", action="store_true", default=True)
    args = ap.parse_args()

    if not args.journal.exists():
        print(json.dumps({
            "error": "journal_missing",
            "path": str(args.journal),
            "journal_state": "STATE_UNKNOWN",
            "can_authorize_action": False,
            "delivery_status": "unknown",
            "physical_application_status": "unknown",
            "detail": "journal file does not exist; fail closed",
        }, indent=2, sort_keys=True))
        return 2

    try:
        journal = ActionJournal(args.journal, _DUMMY_KEY)
        status = journal.status().as_dict()
    except Exception as exc:  # unreadable/corrupt => fail closed
        print(json.dumps({
            "error": "journal_unreadable",
            "path": str(args.journal),
            "journal_state": "STATE_UNKNOWN",
            "can_authorize_action": False,
            "delivery_status": "unknown",
            "physical_application_status": "unknown",
            "detail": str(exc),
        }, indent=2, sort_keys=True))
        return 2

    status["path"] = str(args.journal)
    status["read_only"] = True
    status["disclaimer"] = (
        "SIMULATED journal. A verified mock acknowledgment proves only that a "
        "simulated ack passed local checks. It does not prove physical "
        "delivery or physical application. A local SQLite row does not prove "
        "rollback resistance, power-loss safety, multi-host fencing, or "
        "exactly-once physical action."
    )
    print(json.dumps(status, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
