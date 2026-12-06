#!/usr/bin/env python3
"""Curator-side preparation of the REAL CICIDS2017 dataset for locked scoring.

WHAT THIS DOES (data-governance step, run BEFORE any training/scoring):
  1. Verifies SHA-256 of each raw day-file against the recorded provenance
     hashes (Hugging Face mirror LFS oids). Mismatch -> refuse.
  2. Maps columns onto the FROZEN six-feature schema used by detection/.
  3. Applies an explicit, recorded label mapping (BENIGN -> 0, all other
     labels -> 1). No label is invented; unknown/empty labels are refused.
  4. Assigns environment = capture day, campaign = source label, and
     event_id = "<day>:<label>" for attacks (grouping key ONLY - NOT an
     attack onset time; onset times are not fabricated).
  5. Splits by ENVIRONMENT (no row-level random split):
        dev     = monday + tuesday + wednesday + thursday
        holdout = friday
     -> zero environment overlap by construction (verified by the split audit).
  6. Writes a manifest with counts, hashes, mapping table, invalid-row
     counts, and honest caveats.

DATASET PROVENANCE (recorded, not assumed):
  Source : Hugging Face mirror `bvk/CICIDS-2017` (per-day CSV re-export of
           CIC-IDS2017 MachineLearningCSV, University of New Brunswick).
  Hashes : SHA-256 of each downloaded file == mirror LFS oid (verified by
           this script). The mirror's bit-for-bit equality to the UNB
           original is NOT independently verifiable (stated caveat).
  Nature : real captured testbed traffic; labels derived from the testbed
           attack schedule by the dataset authors. This is a research
           benchmark, NOT production ground truth.

OUTPUTS (under --out-dir, default data/real/):
  cicids2017_dev.csv, cicids2017_holdout.csv, cicids2017_manifest.json

NOTE: derived CSVs are REGULATED (external dataset derivatives) and must NOT
be packaged into release ZIPs (scripts/package_project.sh refuses them).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.features import FEATURE_ORDER

# SHA-256 provenance of the raw files as published by the mirror (LFS oids).
EXPECTED_SHA256 = {
    "monday.csv": "c493314d7f2cd5614193d3fd8de6d0731edfe1383ccf24df0323c8c6899ba7ab",
    "tuesday.csv": "664b615572fdbd88ae24d01f33a538983277359151e9fd5172d40da092362f71",
    "wednesday.csv": "87c6ab27cef32df2dcac315ecd992f918484e71856f32b0d2a55eb171a774d60",
    "thursday.csv": "e3cac669f495df33da7ae1e8fcc06ed511d3161b97a7ba9263f2d476cf467a0e",
    "friday.csv": "e16fa2655766ed685fe3e43455d7e4024a81f8a1965c1eabf56e53dc9f07fb6b",
}
SOURCE_URL = "https://huggingface.co/datasets/bvk/CICIDS-2017"
DEV_DAYS = ("monday", "tuesday", "wednesday", "thursday")
HOLDOUT_DAYS = ("friday",)

# Column mapping: frozen feature -> raw column (this dataset's header).
COLUMN_MAP = {
    "flow_duration": "Flow Duration",
    "tot_fwd_pkts": "Total Fwd Packet",
    "tot_bwd_pkts": "Total Bwd packets",
    "flow_pkts_s": "Flow Packets/s",
    "pkt_len_mean": "Packet Length Mean",
    "syn_flag_cnt": "SYN Flag Count",
}
META_FROM_RAW = ("Timestamp", "Label")
OUT_FIELDS = (
    "record_id", "label", "environment", "campaign", "event_id",
    "feature_time", "start_time",
) + FEATURE_ORDER


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_ts_seconds(ts: str) -> float | None:
    """Parse this export's 'MM:SS.s' timestamps (hourly wrap documented).

    Returns seconds within the current hour, or None if unparseable.
    The wrap-reconstruction for exposure happens in `estimate_exposure`.
    """
    ts = (ts or "").strip()
    parts = ts.split(":")
    if len(parts) != 2:
        return None
    try:
        mm = int(parts[0])
        ss = float(parts[1])
    except ValueError:
        return None
    if not (0 <= mm < 60 and 0.0 <= ss < 60.0):
        return None
    return mm * 60.0 + ss


# Documented capture window (Friday, holdout day): 09:00-17:00 local time.
# Source: CIC-IDS2017 dataset documentation - capture ran 2017-07-03 09:00
# to 2017-07-07 17:00 (Sharafaldin, Habibi Lashkari & Ghorbani, "Toward
# Generating a New Intrusion Detection Dataset and Intrusion Traffic
# Characterization", ICISSP 2018; UNB CIC dataset page). Benign background
# traffic flows throughout the window (including during attack windows).
DOCUMENTED_DAILY_WINDOW_HOURS = 8.0
TIMESTAMP_CAVEAT = (
    "Per-flow timestamps in this export are MM:SS.s without an hour "
    "component and are NOT time-ordered, so per-flow onset times and "
    "per-flow exposure are NOT derivable from the data. Exposure uses the "
    "documented daily capture window instead; no onset times are fabricated."
)


def process_day(
    day: str, raw_path: Path, out_fh, counters: dict,
) -> None:
    with open(raw_path, newline="", encoding="utf-8") as fh:
        reader = csv.reader(fh)
        header = [h.strip("'").strip() for h in next(reader)]
        try:
            idx = {f: header.index(COLUMN_MAP[f]) for f in FEATURE_ORDER}
            li = header.index("Label")
            ti = header.index("Timestamp")
        except ValueError as exc:
            raise SystemExit(f"{raw_path.name}: expected column missing: {exc}") from exc

        for row_i, row in enumerate(reader):
            counters["raw_rows"] += 1
            raw_label = row[li].strip()
            if raw_label == "":
                counters["invalid"]["empty_label"] += 1
                continue
            label = 0 if raw_label.upper() == "BENIGN" else 1

            values: dict[str, float] = {}
            bad_reason = None
            for f in FEATURE_ORDER:
                try:
                    v = float(row[idx[f]])
                except (ValueError, IndexError):
                    bad_reason = f"non_numeric:{f}"
                    break
                if v != v or v in (float("inf"), float("-inf")):
                    bad_reason = f"non_finite:{f}"
                    break
                if v < 0:
                    bad_reason = f"negative:{f}"
                    break
                values[f] = v
            if bad_reason:
                counters["invalid"][bad_reason] += 1
                continue

            ts = row[ti].strip()
            # Timestamp is metadata, not a scored feature: keep the raw stamp
            # as recorded; never interpret it as an onset time.
            ts_out = ts if parse_ts_seconds(ts) is not None else ""

            counters["kept"] += 1
            counters["labels"][raw_label] += 1
            out_fh.writerow({
                "record_id": f"{day}-{row_i}",
                "label": str(label),
                "environment": day,
                "campaign": raw_label,
                "event_id": f"{day}:{raw_label}" if label == 1 else "",
                "feature_time": ts_out,
                "start_time": ts_out,   # recorded stamp, NOT an onset time
                **{f: repr(values[f]) for f in FEATURE_ORDER},
            })


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw-dir", default=str(Path.home() / "realdata"),
                    help="directory containing monday..friday.csv")
    ap.add_argument("--out-dir", default=str(ROOT / "data" / "real"))
    args = ap.parse_args()

    raw_dir = Path(args.raw_dir)
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Provenance verification.
    provenance = {}
    for name, expected in EXPECTED_SHA256.items():
        p = raw_dir / name
        if not p.exists():
            print(f"REFUSE: missing raw file {p}", file=sys.stderr)
            return 2
        actual = sha256_file(p)
        if actual != expected:
            print(f"REFUSE: hash mismatch for {name}\n"
                  f"  expected {expected}\n  actual   {actual}", file=sys.stderr)
            return 3
        provenance[name] = actual
        print(f"verified {name} sha256={actual[:16]}...")

    # 2. Process days -> split CSVs.
    manifest_days = {}
    dev_path = out_dir / "cicids2017_dev.csv"
    hold_path = out_dir / "cicids2017_holdout.csv"
    t0 = time.time()
    with open(dev_path, "w", newline="") as dev_fh, \
         open(hold_path, "w", newline="") as hold_fh:
        dev_w = csv.DictWriter(dev_fh, fieldnames=OUT_FIELDS)
        hold_w = csv.DictWriter(hold_fh, fieldnames=OUT_FIELDS)
        dev_w.writeheader()
        hold_w.writeheader()
        days_in_order = [d for d in
                         ("monday", "tuesday", "wednesday", "thursday",
                          "friday") if f"{d}.csv" in EXPECTED_SHA256]
        for day in days_in_order:
            counters = {"raw_rows": 0, "kept": 0,
                        "invalid": Counter(), "labels": Counter()}
            writer = dev_w if day in DEV_DAYS else hold_w
            process_day(day, raw_dir / f"{day}.csv", writer, counters)
            manifest_days[day] = {
                "raw_rows": counters["raw_rows"],
                "kept_rows": counters["kept"],
                "invalid_rows": dict(counters["invalid"]),
                "invalid_total": sum(counters["invalid"].values()),
                "label_counts": dict(counters["labels"].most_common()),
                "split": "dev" if day in DEV_DAYS else "holdout",
            }
            print(f"{day}: raw={counters['raw_rows']} "
                  f"kept={counters['kept']} "
                  f"invalid={sum(counters['invalid'].values())}")

    exposure_h = DOCUMENTED_DAILY_WINDOW_HOURS
    exposure_note = (
        "documented daily capture window 09:00-17:00 (8 h) for the holdout "
        "day, from the CIC-IDS2017 schedule (Sharafaldin et al., ICISSP 2018)"
    )

    # 3. Manifest.
    dev_sha = sha256_file(dev_path)
    hold_sha = sha256_file(hold_path)
    manifest = {
        "dataset": "CIC-IDS2017 (per-day CSV re-export via Hugging Face mirror)",
        "source_url": SOURCE_URL,
        "provenance_note": (
            "SHA-256 of raw files matches the mirror's published LFS oids. "
            "Bit-for-bit equality to the UNB original is NOT independently "
            "verifiable from this mirror (stated caveat). Traffic is real "
            "testbed capture; labels derive from the testbed attack schedule "
            "by the dataset authors - a research benchmark, not production "
            "ground truth."
        ),
        "raw_sha256_verified": provenance,
        "label_mapping": {"BENIGN": 0, "<any other non-empty label>": 1},
        "column_map": COLUMN_MAP,
        "frozen_feature_order": list(FEATURE_ORDER),
        "split_rule": (
            "environment-level split: dev = monday..thursday, "
            "holdout = friday; NO row-level random split"
        ),
        "event_id_note": (
            "event_id groups rows by (day, label) for audit only; "
            "start_time records the raw timestamp string and is NOT an "
            "attack onset time (no onset times are fabricated)"
        ),
        "days": manifest_days,
        "holdout_benign_exposure_hours": round(exposure_h, 4),
        "holdout_benign_exposure_method": exposure_note,
        "timestamp_caveat": TIMESTAMP_CAVEAT,
        "regulated_outputs": (
            "derived CSVs contain dataset rows: DO NOT package into release "
            "ZIPs (package_project.sh refuses non-fixture CSVs under data/)"
        ),
        "generated_unix": int(time.time()),
        "wall_time_s": round(time.time() - t0, 1),
    }
    man_path = out_dir / "cicids2017_manifest.json"
    man_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))

    print(f"\nwrote {dev_path} sha256={dev_sha}")
    print(f"wrote {hold_path} sha256={hold_sha}")
    print(f"wrote {man_path}")
    print(f"holdout benign exposure estimate: {exposure_h:.3f} h")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
