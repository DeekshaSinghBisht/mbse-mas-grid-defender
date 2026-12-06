#!/usr/bin/env python3
"""Verify a study-freeze manifest: hashes of frozen artifacts must match.

A freeze manifest is a JSON file:

    {
      "frozen_at_unix": 1733333333,
      "note": "...",
      "artifacts": [
        {"path": "relative/path.json", "sha256": "...", "role": "model"}
      ]
    }

This tool recomputes SHA-256 for each artifact and reports matches/mismatches.
It verifies INTEGRITY against a manifest you already possess. It does NOT by
itself prove that the freeze happened before any holdout access - that
requires independent custody or an external timestamped record (documented in
docs/independent_holdout_protocol.md).

Exit codes: 0 = all artifacts match, 1 = mismatch/missing, 2 = usage error.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(manifest_path: Path, base_dir: Path) -> dict:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": f"manifest_unreadable:{exc}", "ok": False}
    artifacts = manifest.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return {"error": "manifest has no artifacts list", "ok": False}

    results = []
    all_ok = True
    for art in artifacts:
        rel = art.get("path")
        expected = (art.get("sha256") or "").lower()
        p = base_dir / rel if rel else None
        entry = {"path": rel, "role": art.get("role"), "expected": expected}
        if p is None or not p.exists():
            entry["status"] = "missing"
            entry["actual"] = None
            all_ok = False
        else:
            actual = sha256_file(p).lower()
            entry["actual"] = actual
            entry["status"] = "match" if actual == expected else "mismatch"
            if entry["status"] != "match":
                all_ok = False
        results.append(entry)

    return {
        "ok": all_ok,
        "manifest": str(manifest_path),
        "frozen_at_unix": manifest.get("frozen_at_unix"),
        "note": manifest.get("note"),
        "custody_caveat": (
            "Hash checks prove integrity against THIS manifest only. They do "
            "not prove the freeze preceded holdout access; that requires "
            "independent custody or an external timestamped record."
        ),
        "artifacts": results,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("manifest", type=Path, nargs="?",
                    default=Path("data/fixtures/study_freeze_demo.json"))
    ap.add_argument("--base-dir", type=Path, default=ROOT)
    args = ap.parse_args()

    if not args.manifest.exists():
        print(json.dumps({"error": "manifest_not_found",
                          "path": str(args.manifest), "ok": False}, indent=2))
        return 2
    report = verify(args.manifest, args.base_dir)
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
