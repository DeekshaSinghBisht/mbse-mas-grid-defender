#!/usr/bin/env python3
"""Semantic diff of two result JSON files.

Ignores run-volatile fields (wall times, timestamps, fit times) and
normalises absolute binary paths to basenames, so a rerun can be
compared byte-for-byte after normalisation:

    python3 scripts/diff_results.py results/a.json results/repro/a.json

Exit codes: 0 = equal after normalisation, 1 = differ, 2 = usage.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

VOLATILE_KEYS = {
    "wall_time_s", "generated_unix", "generated_at", "generated_unix_ns",
    "started_unix", "fit_s", "wall_time", "packaged_date",
}
PATH_KEYS = {"gate_binary"}  # compared by basename only


def normalise(obj, key: str | None = None):
    if isinstance(obj, dict):
        return {k: normalise(v, k) for k, v in obj.items()
                if k not in VOLATILE_KEYS}
    if isinstance(obj, list):
        return [normalise(x) for x in obj]
    if key in PATH_KEYS and isinstance(obj, str):
        return Path(obj).name
    return obj


def first_diff(a, b, path="$"):
    if type(a) is not type(b):
        return f"{path}: type {type(a).__name__} != {type(b).__name__}"
    if isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a:
                return f"{path}.{k}: missing in first"
            if k not in b:
                return f"{path}.{k}: missing in second"
            d = first_diff(a[k], b[k], f"{path}.{k}")
            if d:
                return d
        return None
    if isinstance(a, list):
        if len(a) != len(b):
            return f"{path}: len {len(a)} != {len(b)}"
        for i, (x, y) in enumerate(zip(a, b)):
            d = first_diff(x, y, f"{path}[{i}]")
            if d:
                return d
        return None
    if a != b:
        return f"{path}: {a!r} != {b!r}"
    return None


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    p1, p2 = Path(sys.argv[1]), Path(sys.argv[2])
    for p in (p1, p2):
        if not p.exists():
            print(f"missing: {p}", file=sys.stderr)
            return 2
    a = normalise(json.loads(p1.read_text()))
    b = normalise(json.loads(p2.read_text()))
    d = first_diff(a, b)
    if d is None:
        print(f"EQUAL after normalisation: {p1} == {p2} "
              f"(volatile keys ignored: {sorted(VOLATILE_KEYS)})")
        return 0
    print(f"DIFF: {d}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
