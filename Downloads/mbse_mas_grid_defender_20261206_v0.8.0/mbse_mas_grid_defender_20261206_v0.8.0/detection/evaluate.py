"""Locked scoring / evaluation path for a FROZEN detector on held-out data.

Rules enforced here:
- The model is loaded as-is: no training, no threshold selection.
- Optional expected model-hash and dataset-hash values must match.
- Feature names/order come from the model file and must match the code.
- Missing denominators are reported as ``null`` (JSON null), never 0.
- Unscored records and undetected events are reported explicitly.
- Nothing here "promotes" a model; promotion is an external governance act.

detection delay uses ``feature_time`` (feature-availability time) when present;
if it is absent, delay is reported as null with a reason, not guessed.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections.abc import Sequence
from pathlib import Path

from .ddos_detector import FrozenModel, decide, score
from .features import FEATURE_ORDER, extract_features


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _fpr_stats(rows: Sequence[dict]) -> tuple[int, int, int, int]:
    """(tp, fp, fn, tn) over scored labeled rows."""
    tp = fp = fn = tn = 0
    for r in rows:
        if r["decision"] is None or r["label"] is None:
            continue
        if r["label"] == 1 and r["decision"]:
            tp += 1
        elif r["label"] == 1 and not r["decision"]:
            fn += 1
        elif r["label"] == 0 and r["decision"]:
            fp += 1
        else:
            tn += 1
    return tp, fp, fn, tn


def evaluate_locked(
    model_path: Path,
    csv_path: Path,
    expected_model_sha256: str | None = None,
    expected_dataset_sha256: str | None = None,
    benign_exposure_hours: float | None = None,
) -> dict:
    """Score a dataset with a frozen model and return a JSON-safe report."""
    model = FrozenModel.load(model_path)
    if expected_model_sha256:
        actual = sha256_file(model_path)
        if actual.lower() != expected_model_sha256.lower():
            return {"error": "model_hash_mismatch",
                    "expected": expected_model_sha256, "actual": actual}
    if expected_dataset_sha256:
        actual_ds = sha256_file(csv_path)
        if actual_ds.lower() != expected_dataset_sha256.lower():
            return {"error": "dataset_hash_mismatch",
                    "expected": expected_dataset_sha256, "actual": actual_ds}

    with open(csv_path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None:
            return {"error": "empty_dataset"}
        missing = [c for c in ("record_id",) + FEATURE_ORDER if c not in reader.fieldnames]
        if missing:
            return {"error": "missing_columns", "columns": missing}
        raw_rows = list(reader)

    ids, X, unscored_msgs = extract_features(raw_rows)
    unscored = [dict(zip(["record_id", "reason"], m.split("\t", 1))) for m in unscored_msgs]
    scores = score(model, X)
    decisions = decide(model, scores)

    # Join back with labels/metadata by record_id (only scored rows).
    by_id = {r.get("record_id"): r for r in raw_rows}
    scored_rows: list[dict] = []
    for rid, s, d in zip(ids, scores, decisions):
        raw = by_id.get(rid, {})
        label: int | None = None
        if "label" in raw and str(raw["label"]).strip() != "":
            lv = str(raw["label"]).strip().lower()
            if lv in ("1", "attack", "malicious", "true"):
                label = 1
            elif lv in ("0", "benign", "normal", "false"):
                label = 0
        scored_rows.append({
            "record_id": rid,
            "score": s,
            "decision": d,
            "label": label,
            "environment": raw.get("environment") or None,
            "campaign": raw.get("campaign") or None,
            "event_id": raw.get("event_id") or None,
            "feature_time": raw.get("feature_time") or None,
            "start_time": raw.get("start_time") or None,
        })

    tp, fp, fn, tn = _fpr_stats(scored_rows)
    n_labeled = tp + fp + fn + tn
    n_unlabeled = sum(1 for r in scored_rows if r["label"] is None)

    def ratio(num, den):
        return (num / den) if den else None

    # Per environment / campaign.
    def group_stats(key: str) -> dict[str, dict]:
        groups: dict[str, list[dict]] = {}
        for r in scored_rows:
            g = r[key] or "unknown"
            groups.setdefault(g, []).append(r)
        out = {}
        for g, rows in sorted(groups.items()):
            a, b, c, d_ = _fpr_stats(rows)
            out[g] = {
                "n_scored": len(rows),
                "tp": a, "fp": b, "fn": c, "tn": d_,
                "fpr": ratio(b, b + d_),
                "attack_detection_rate": ratio(a, a + c),
            }
        return out

    # Event-level detection: an event is detected if any of its rows alerted.
    events: dict[str, dict] = {}
    for r in scored_rows:
        if r["label"] != 1 or not r["event_id"]:
            continue
        e = events.setdefault(r["event_id"], {"detected": False, "first_alert_time": None,
                                              "onset": r.get("start_time")})
        if r["decision"] is True:
            e["detected"] = True
            if e["first_alert_time"] is None and r["feature_time"]:
                try:
                    e["first_alert_time"] = float(r["feature_time"])
                except (TypeError, ValueError):
                    pass
    detected_events = sum(1 for e in events.values() if e["detected"])
    undetected = sorted(k for k, e in events.items() if not e["detected"])

    delays = []
    delay_reasons = []
    for k, e in events.items():
        if not e["detected"]:
            continue
        if e["first_alert_time"] is None or e["onset"] is None:
            delay_reasons.append(k)
            continue
        try:
            onset = float(e["onset"])
            delay = e["first_alert_time"] - onset
            delays.append(delay)
        except (TypeError, ValueError):
            delay_reasons.append(k)

    # False alerts per hour only when exposure provided.
    fah = None
    fah_note = None
    if benign_exposure_hours is not None:
        if benign_exposure_hours > 0:
            fah = fp / benign_exposure_hours
        else:
            fah_note = "benign_exposure_hours <= 0; rate undefined (null)"

    report = {
        "model_id": model.model_id,
        "model_kind": model.kind,
        "model_threshold": model.threshold,
        "model_training_note": model.training_note,
        "dataset": str(csv_path),
        "dataset_sha256": sha256_file(csv_path),
        "model_sha256": sha256_file(model_path),
        "n_rows_total": len(raw_rows),
        "n_scored": len(scored_rows),
        "n_unscored": len(unscored),
        "unscored": unscored,
        "n_labeled_scored": n_labeled,
        "n_unlabeled_scored": n_unlabeled,
        "confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
        "false_positive_rate": ratio(fp, fp + tn),
        "false_alert_count": fp,
        "attack_detection_rate": ratio(tp, tp + fn),
        "events_total": len(events),
        "events_detected": detected_events,
        "events_undetected": undetected,
        "detection_delay": {
            "n_with_delay": len(delays),
            "mean_s": (sum(delays) / len(delays)) if delays else None,
            "min_s": min(delays) if delays else None,
            "max_s": max(delays) if delays else None,
            "events_missing_timing": delay_reasons,
            "note": "delay = first_alert(feature_time) - onset(start_time); null when timing unavailable",
        },
        "false_alerts_per_hour": fah,
        "false_alerts_per_hour_note": fah_note
            or "null unless benign_exposure_hours supplied by curator",
        "per_environment": group_stats("environment"),
        "per_campaign": group_stats("campaign"),
        "promotion": "not_performed; evaluation does not promote models",
    }
    # JSON-safe: ensure floats are finite
    return json.loads(json.dumps(report, allow_nan=False))
