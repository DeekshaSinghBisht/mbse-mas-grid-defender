#!/usr/bin/env python3
"""Generate clearly-labeled SYNTHETIC fixture datasets for tool testing.

The fixtures exist ONLY to exercise curator_split_audit.py,
locked_logistic_holdout.py and detection tests. They are NOT real traffic,
NOT attack captures, and NOT evidence of detector performance.

Outputs (deterministic, seed fixed):
    data/fixtures/synthetic_dev.csv
    data/fixtures/synthetic_holdout.csv
    data/fixtures/synthetic_holdout_bad.csv   (malformed/unscored rows)
"""

from __future__ import annotations

import csv
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.features import FEATURE_ORDER

FIXTURE_DIR = ROOT / "data" / "fixtures"
SEED = 20261204


def synth_rows(prefix: str, n_benign: int, n_attack: int, rng: random.Random,
               env: str, campaign: str) -> list[dict]:
    rows = []
    for i in range(n_benign):
        dur = rng.uniform(0.5, 60.0)
        fwd = rng.randint(4, 40)
        bwd = max(1, int(fwd * rng.uniform(0.4, 1.0)))
        rate = (fwd + bwd) / dur
        pkt_len = rng.uniform(80, 700)
        syn = rng.randint(0, 3)
        rows.append({
            "record_id": f"{prefix}-b-{i:05d}",
            "label": "0",
            "environment": env,
            "campaign": campaign,
            "event_id": "",
            "feature_time": f"{1000 + i}",
            "start_time": "",
            FEATURE_ORDER[0]: f"{dur:.6f}",
            FEATURE_ORDER[1]: str(fwd),
            FEATURE_ORDER[2]: str(bwd),
            FEATURE_ORDER[3]: f"{rate:.6f}",
            FEATURE_ORDER[4]: f"{pkt_len:.6f}",
            FEATURE_ORDER[5]: str(syn),
        })
    for i in range(n_attack):
        dur = rng.uniform(0.01, 2.5)
        fwd = rng.randint(60, 900)
        bwd = rng.randint(0, 30)
        rate = fwd / max(dur, 0.001)
        pkt_len = rng.uniform(40, 200)
        syn = rng.randint(20, 900)
        event = f"{prefix}-ev-{i // 50:03d}"
        rows.append({
            "record_id": f"{prefix}-a-{i:05d}",
            "label": "1",
            "environment": env,
            "campaign": campaign,
            "event_id": event,
            # onset = feature_time - small defensible delay for delay metrics
            "feature_time": f"{5000 + i}",
            "start_time": f"{4995 + i}",
            FEATURE_ORDER[0]: f"{dur:.6f}",
            FEATURE_ORDER[1]: str(fwd),
            FEATURE_ORDER[2]: str(bwd),
            FEATURE_ORDER[3]: f"{rate:.6f}",
            FEATURE_ORDER[4]: f"{pkt_len:.6f}",
            FEATURE_ORDER[5]: str(syn),
        })
    return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    fields = ["record_id", "label", "environment", "campaign", "event_id",
              "feature_time", "start_time"] + list(FEATURE_ORDER)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path} ({len(rows)} rows)")


def main() -> int:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    rng = random.Random(SEED)

    dev = synth_rows("dev", 600, 600, rng, env="env-sim-a", campaign="camp-dev")
    write_csv(FIXTURE_DIR / "synthetic_dev.csv", dev)

    hold = synth_rows("hold", 400, 400, rng, env="env-sim-b", campaign="camp-hold")
    write_csv(FIXTURE_DIR / "synthetic_holdout.csv", hold)

    # Malformed holdout: some unscored rows (missing / non-finite / negative).
    bad = [dict(r) for r in hold[:50]]
    bad.append({**hold[0], "record_id": "bad-missing-flow_duration",
                "flow_duration": ""})
    bad.append({**hold[1], "record_id": "bad-nan-pkt_len_mean",
                "pkt_len_mean": "nan"})
    bad.append({**hold[2], "record_id": "bad-negative-syn",
                "syn_flag_cnt": "-3"})
    write_csv(FIXTURE_DIR / "synthetic_holdout_bad.csv", bad)

    print(f"NOTE: all fixtures are SYNTHETIC (seed={SEED}). Tool-testing only; "
          "not evidence of detection performance.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
