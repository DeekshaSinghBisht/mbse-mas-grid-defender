#!/usr/bin/env python3
"""PRIVATE, NON-SCORING preflight split audit for an independent curator.

This tool inspects split CSVs BEFORE any modeling and reports:

- required CSV columns present / missing
- duplicate record ids (within and across splits)
- environment / campaign identifier overlap across splits
- input file SHA-256 hashes
- scored vs unscored class counts per split
- event counts per split
- exact feature-tuple overlaps across splits

WHAT IT DOES NOT DO:
- It does NOT validate labels (label evidence is a human/curator task).
- It does NOT prove dataset independence. Exact feature matches may occur by
  coincidence, and zero exact matches does not prove independence.
- Its report CONTAINS HOLDOUT INFORMATION and must not be shown to the
  model-selection analyst before the model and threshold are independently
  frozen (docs/independent_holdout_protocol.md).

Exit codes: 0 = audit produced (read the report!), 2 = usage/input error.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.features import FEATURE_ORDER, validate_feature_values

REQUIRED_BASE = ("record_id",) + FEATURE_ORDER
OPTIONAL_META = ("label", "environment", "campaign", "event_id")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _feature_digest(vals) -> bytes:
    """128-bit blake2b digest of the packed feature vector.

    Exact float equality -> identical bytes (IEEE-754 roundtrip through
    struct is exact). Collisions are negligible at 128 bits; digests keep
    memory bounded for multi-million-row splits.
    """
    return hashlib.blake2b(struct.pack("<6d", *vals), digest_size=16).digest()


def load_split(path: Path) -> dict:
    """Stream a split CSV into a compact, memory-bounded summary.

    Raw rows are NOT retained (they dominated memory on real datasets).
    """
    ids: set = set()
    dup_ids: list = []
    dup_total = 0
    feature_digests: Counter = Counter()
    entry = {
        "class_counts": {"benign": 0, "attack": 0, "unlabeled": 0},
        "unscored_rows": 0,
        "event_ids": set(),
        "environments": set(),
        "campaigns": set(),
    }
    n_rows = 0
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise ValueError(f"{path}: empty CSV")
        fields = list(reader.fieldnames)
        missing = [c for c in REQUIRED_BASE if c not in fields]
        for i, row in enumerate(reader):
            n_rows += 1
            rid = str(row.get("record_id", f"split:{i}"))
            if rid in ids:
                dup_total += 1
                if len(dup_ids) < 10_000:
                    dup_ids.append(rid)
            else:
                ids.add(rid)

            lab = str(row.get("label", "")).strip().lower()
            if lab in ("0", "benign", "normal", "false"):
                entry["class_counts"]["benign"] += 1
            elif lab in ("1", "attack", "malicious", "true"):
                entry["class_counts"]["attack"] += 1
            else:
                entry["class_counts"]["unlabeled"] += 1

            vals, reason = validate_feature_values(row)
            if vals is None:
                entry["unscored_rows"] += 1
            else:
                feature_digests[_feature_digest(vals)] += 1

            if row.get("event_id"):
                entry["event_ids"].add(row["event_id"])
            if row.get("environment"):
                entry["environments"].add(row["environment"])
            if row.get("campaign"):
                entry["campaigns"].add(row["campaign"])

    return {
        "path": path,
        "fields": fields,
        "missing_required_columns": missing,
        "n_rows": n_rows,
        "ids": ids,
        "duplicate_ids_within": sorted(dup_ids),
        "duplicate_ids_within_total": dup_total,
        "feature_digests": feature_digests,
        **entry,
    }


def _second_pass_examples(path: Path, digests_of_interest: set) -> list:
    """Collect example feature tuples for overlapping digests (bounded pass)."""
    examples = []
    seen = set()
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            vals, _reason = validate_feature_values(row)
            if vals is None:
                continue
            d = _feature_digest(vals)
            if d in digests_of_interest and d not in seen:
                seen.add(d)
                examples.append((d, list(vals)))
                if len(examples) >= 20:
                    break
    return examples


def audit(splits: dict[str, dict]) -> dict:
    report = {"splits": {}, "cross_split": {}, "warnings": []}

    envs: dict[str, set] = defaultdict(set)
    camps: dict[str, set] = defaultdict(set)

    # Cross-split shared record ids (set intersection over compact id sets).
    split_names = list(splits)
    ids_by_split = {n: splits[n]["ids"] for n in split_names}
    shared_ids: set = set()
    for i in range(len(split_names)):
        for j in range(i + 1, len(split_names)):
            shared_ids |= ids_by_split[split_names[i]] & ids_by_split[split_names[j]]

    for name, sp in splits.items():
        present_meta = [c for c in OPTIONAL_META if c in sp["fields"]]
        entry = {
            "path": str(sp["path"]),
            "sha256": sha256_file(sp["path"]),
            "n_rows": sp["n_rows"],
            "missing_required_columns": sp["missing_required_columns"],
            "optional_meta_present": present_meta,
            "duplicate_ids_within": sp["duplicate_ids_within"],
            "class_counts": sp["class_counts"],
            "unscored_rows": sp["unscored_rows"],
            "event_ids": sorted(sp["event_ids"]),
            "environments": sorted(sp["environments"]),
            "campaigns": sorted(sp["campaigns"]),
        }
        if sp["duplicate_ids_within_total"] > len(sp["duplicate_ids_within"]):
            entry["duplicate_ids_within_truncated"] = True
        entry["n_events"] = len(entry["event_ids"])
        for e in sp["environments"]:
            envs[e].add(name)
        for c in sp["campaigns"]:
            camps[c].add(name)
        report["splits"][name] = entry

    for rid in sorted(shared_ids)[:1000]:
        where = [n for n in split_names if rid in ids_by_split[n]]
        report["warnings"].append(
            f"record_id {rid!r} appears in splits {sorted(where)}"
        )

    # exact feature-vector overlap across DIFFERENT splits (via 128-bit digests)
    digest_owners: dict = defaultdict(set)
    for name in split_names:
        for d in splits[name]["feature_digests"]:
            digest_owners[d].add(name)
    overlapping = {d for d, owners in digest_owners.items() if len(owners) > 1}

    overlaps = []
    if overlapping:
        # Bounded second pass to recover example tuples for reporting only.
        examples: dict = {}
        for name in split_names:
            for d, vals in _second_pass_examples(splits[name]["path"], overlapping):
                examples.setdefault(d, (sorted(digest_owners[d]), vals))
        overlaps = [
            {"splits": owners, "feature_tuple": vals}
            for _d, (owners, vals) in sorted(examples.items(), key=lambda kv: kv[1][1])
        ][:20]
    report["cross_split"]["exact_feature_tuple_overlaps"] = len(overlapping)
    report["cross_split"]["exact_feature_tuple_overlap_examples"] = overlaps
    report["cross_split"]["environment_overlap"] = {
        e: sorted(s) for e, s in envs.items() if len(s) > 1
    }
    report["cross_split"]["campaign_overlap"] = {
        c: sorted(s) for c, s in camps.items() if len(s) > 1
    }
    report["cross_split"]["shared_record_ids"] = sorted(shared_ids)
    report["cross_split"]["shared_record_ids_total"] = len(shared_ids)

    report["interpretation"] = [
        "Exact feature matches may occur by coincidence.",
        "Zero exact matches does NOT prove independence.",
        "This tool does not validate labels.",
        "This report contains holdout information: do not show it to the "
        "model-selection analyst before the model and threshold are frozen.",
    ]
    # JSON-safe: sets already converted
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--split", action="append", default=None,
                    metavar="NAME=PATH", help="named split CSV (repeatable)")
    ap.add_argument("--out", type=Path, default=None,
                    help="write JSON report here (default: stdout)")
    args = ap.parse_args()
    if args.split is None:
        args.split = [
            f"dev={ROOT / 'data/fixtures/synthetic_dev.csv'}",
            f"holdout={ROOT / 'data/fixtures/synthetic_holdout.csv'}",
        ]

    splits: dict[str, dict] = {}
    for spec in args.split:
        if "=" not in spec:
            print(f"bad --split {spec!r}; expected NAME=PATH", file=sys.stderr)
            return 2
        name, path_s = spec.split("=", 1)
        path = Path(path_s)
        if not path.exists():
            print(f"split file not found: {path}", file=sys.stderr)
            return 2
        try:
            splits[name] = load_split(path)
        except Exception as exc:
            print(f"failed to load {path}: {exc}", file=sys.stderr)
            return 2
    if len(splits) < 2:
        print("need at least two splits to audit overlap", file=sys.stderr)
        return 2

    report = audit(splits)
    text = json.dumps(report, indent=2, sort_keys=True)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
