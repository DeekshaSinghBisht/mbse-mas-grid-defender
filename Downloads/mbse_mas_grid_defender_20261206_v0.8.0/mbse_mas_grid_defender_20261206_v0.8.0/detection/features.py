"""Feature extraction and validation for the network-flow detector.

The six-feature schema is frozen:

    flow_duration, tot_fwd_pkts, tot_bwd_pkts, flow_pkts_s,
    pkt_len_mean, syn_flag_cnt

Feature ORDER is part of the model contract and must never change silently.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Iterable, Sequence
from pathlib import Path

FEATURE_ORDER: tuple[str, ...] = (
    "flow_duration",
    "tot_fwd_pkts",
    "tot_bwd_pkts",
    "flow_pkts_s",
    "pkt_len_mean",
    "syn_flag_cnt",
)

REQUIRED_COLUMNS: tuple[str, ...] = ("record_id",) + FEATURE_ORDER
OPTIONAL_LABEL_COLUMNS: tuple[str, ...] = (
    "label",
    "environment",
    "campaign",
    "event_id",
    "feature_time",
)


class FeatureError(ValueError):
    """Raised on malformed feature rows when strict validation is requested."""


def validate_feature_values(row: dict[str, str]) -> tuple[list[float] | None, str]:
    """Return ([values...], 'ok') or (None, reason).

    Rejects missing, non-numeric and non-finite values. Negative durations or
    packet counts are rejected as malformed.
    """
    vals: list[float] = []
    for name in FEATURE_ORDER:
        if name not in row:
            return None, f"missing_column:{name}"
        raw = row[name]
        if raw is None or str(raw).strip() == "":
            return None, f"missing_value:{name}"
        try:
            v = float(raw)
        except (TypeError, ValueError):
            return None, f"non_numeric:{name}"
        if not math.isfinite(v):
            return None, f"non_finite:{name}"
        if v < 0:
            return None, f"negative:{name}"
        vals.append(v)
    return vals, "ok"


def extract_features(rows: Iterable[dict[str, str]]) -> tuple[list[str], list[list[float]], list[str]]:
    """Validate and vectorize rows.

    Returns (record_ids, X, unscored_reasons_by_id_index). Rows that fail
    validation are excluded from X; their ids are returned in a parallel
    'unscored' list with reasons (caller should persist both).
    """
    ids: list[str] = []
    X: list[list[float]] = []
    unscored: list[str] = []
    for i, row in enumerate(rows):
        rid = str(row.get("record_id", f"row-{i}"))
        vals, reason = validate_feature_values(row)
        if vals is None:
            unscored.append(f"{rid}\t{reason}")
            continue
        ids.append(rid)
        X.append(vals)
    return ids, X, unscored


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            raise FeatureError(f"empty CSV: {path}")
        missing = [c for c in REQUIRED_COLUMNS if c not in reader.fieldnames]
        if missing:
            raise FeatureError(f"{path}: missing required columns {missing}")
        return list(reader)


def standardize(X: Sequence[Sequence[float]], means: Sequence[float], scales: Sequence[float]) -> list[list[float]]:
    """Apply frozen standardization. Scales of 0 are treated as 1 (frozen)."""
    if len(means) != len(FEATURE_ORDER) or len(scales) != len(FEATURE_ORDER):
        raise FeatureError("preprocessing vector length mismatch")
    out = []
    for row in X:
        if len(row) != len(FEATURE_ORDER):
            raise FeatureError(f"feature vector length {len(row)} != {len(FEATURE_ORDER)}")
        out.append([
            (row[j] - means[j]) / (scales[j] if scales[j] != 0 else 1.0)
            for j in range(len(FEATURE_ORDER))
        ])
    return out
