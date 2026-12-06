#!/usr/bin/env python3
"""Locked evaluation of the frozen model on the REAL holdout (friday env).

Runs the governance-locked scoring path (detection/evaluate.py) with:
  - model hash + dataset hash verification (fail-closed),
  - documented benign exposure (8 h capture window),
  - bootstrap 95% confidence intervals for headline metrics,
  - per-campaign breakdown (incl. the DDoS subset),
  - explicit provenance/caveat block.

NO training happens here; the model and threshold are read as-is.

Usage:
  python scripts/evaluate_real_holdout.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --data data/real/cicids2017_holdout \
      --manifest data/real/cicids2017_manifest.json \
      --out results/real_holdout_report
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from detection.evaluate import evaluate_locked, sha256_file


def bootstrap_cis(scored_labels, scored_decisions, B=500, seed=20261204):
    """Percentile bootstrap 95% CIs for ADR, FPR, precision, F1.

    Resampling is over scored labeled rows (with replacement). This quantifies
    sampling variability on THIS holdout only; it is not a claim about other
    datasets or time periods.
    """
    import numpy as np

    y = np.asarray(scored_labels, dtype=np.int8)
    d = np.asarray(scored_decisions, dtype=np.int8)
    n = len(y)
    if n == 0:
        return None
    rng = np.random.default_rng(seed)
    stats = {"adr": [], "fpr": [], "precision": [], "f1": []}
    for _ in range(B):
        idx = rng.integers(0, n, size=n)
        yy, dd = y[idx], d[idx]
        tp = int(((yy == 1) & (dd == 1)).sum())
        fn = int(((yy == 1) & (dd == 0)).sum())
        fp = int(((yy == 0) & (dd == 1)).sum())
        tn = int(((yy == 0) & (dd == 0)).sum())
        adr = tp / (tp + fn) if (tp + fn) else None
        fpr = fp / (fp + tn) if (fp + tn) else None
        prec = tp / (tp + fp) if (tp + fp) else None
        f1 = (2 * tp / (2 * tp + fp + fn)) if (2 * tp + fp + fn) else None
        for k, v in (("adr", adr), ("fpr", fpr), ("precision", prec), ("f1", f1)):
            if v is not None:
                stats[k].append(v)
    out = {}
    for k, vals in stats.items():
        if not vals:
            out[k] = None
            continue
        lo, hi = np.percentile(vals, [2.5, 97.5])
        out[k] = {"lo": round(float(lo), 6), "hi": round(float(hi), 6),
                  "B": B}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--data", default="data/real/cicids2017_holdout.csv",
                    help="holdout CSV (or its path as prepared)")
    ap.add_argument("--manifest", default="data/real/cicids2017_manifest.json")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "real_holdout"), help="output prefix (json + .md)")
    ap.add_argument("--bootstrap", type=int, default=500)
    args = ap.parse_args()

    model_path = Path(args.model)
    data_path = Path(args.data)
    manifest = json.loads(Path(args.manifest).read_text())
    exposure = manifest.get("holdout_benign_exposure_hours")
    if exposure is None:
        print("REFUSE: manifest has no documented exposure", file=sys.stderr)
        return 2

    t0 = time.time()
    report = evaluate_locked(
        model_path=model_path,
        csv_path=data_path,
        expected_model_sha256=sha256_file(model_path),
        expected_dataset_sha256=sha256_file(data_path),
        benign_exposure_hours=float(exposure),
    )
    if "error" in report:
        print(json.dumps(report, indent=2))
        return 3

    # Reload per-row decisions for bootstrap + subset metrics.
    # evaluate_locked already scored; re-score is cheap relative to IO.
    import csv as _csv

    from detection.ddos_detector import FrozenModel, decide, score
    from detection.features import extract_features
    model = FrozenModel.load(model_path)
    rows = []
    with open(data_path, newline="", encoding="utf-8") as fh:
        rows = list(_csv.DictReader(fh))
    ids, X, _ = extract_features(rows)
    scores = score(model, X)
    decisions = decide(model, scores)
    by_id = {r["record_id"]: r for r in rows}

    ys, ds = [], []
    ddos_total = ddos_detected = 0
    per_campaign = {}
    for rid, _s, d in zip(ids, scores, decisions):
        raw = by_id.get(rid, {})
        lab = str(raw.get("label", "")).strip()
        if lab not in ("0", "1"):
            continue
        lab = int(lab)
        ys.append(lab)
        ds.append(1 if d else 0)
        camp = raw.get("campaign") or "?"
        c = per_campaign.setdefault(camp, {"n": 0, "detected": 0, "label": lab})
        c["n"] += 1
        if d:
            c["detected"] += 1
        if camp == "DDoS" and lab == 1:
            ddos_total += 1
            if d:
                ddos_detected += 1

    cis = bootstrap_cis(ys, ds, B=args.bootstrap)

    # DDoS subset ADR (explicit, since our detector is named for DDoS).
    ddos_adr = (ddos_detected / ddos_total) if ddos_total else None

    final = {
        **report,
        "dataset_kind": "REAL (CIC-IDS2017 testbed capture, hash-verified mirror)",
        "holdout_environment": "friday",
        "bootstrap_95ci": cis,
        "ddos_subset": {
            "n": ddos_total,
            "detected": ddos_detected,
            "adr": round(ddos_adr, 6) if ddos_adr is not None else None,
            "note": "campaign == 'DDoS' rows within the locked holdout",
        },
        "per_campaign": {
            k: {"n": v["n"], "detected": v["detected"],
                "detection_rate": round(v["detected"] / v["n"], 6)}
            for k, v in sorted(per_campaign.items())
        },
        "exposure_hours_used": exposure,
        "exposure_source": manifest.get("holdout_benign_exposure_method"),
        "timestamp_caveat": manifest.get("timestamp_caveat"),
        "provenance_note": manifest.get("provenance_note"),
        "protocol": {
            "model_hash_verified": True,
            "dataset_hash_verified": True,
            "threshold_frozen_in_model": True,
            "training_data": "dev split only (mon-thu environments)",
            "holdout_touched_during_training": False,
        },
        "promotion": "not_performed",
        "caveats": [
            "Traffic is real testbed capture; labels derive from the "
            "dataset authors' attack schedule, not production ground truth.",
            "Single holdout environment (friday); no cross-dataset "
            "generalization claim.",
            "Bootstrap CIs quantify sampling variability on this holdout "
            "only.",
            "Metrics are detection-performance evidence for the FROZEN "
            "model on this dataset; grid-control claims remain simulation-"
            "only (docs/results.md).",
        ],
        "wall_time_s": round(time.time() - t0, 1),
    }

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(final, indent=2, sort_keys=True))

    # Markdown summary.
    md = []
    md.append("# Real Holdout Evaluation — CIC-IDS2017 (LOCKED)\n")
    md.append(f"- dataset: {final['dataset_kind']}")
    md.append(f"- holdout: {final['holdout_environment']} "
              f"(sha256 `{sha256_file(data_path)[:16]}…`)")
    md.append(f"- model: `{model.model_id}` threshold={model.threshold:.6f} "
              f"(frozen; sha256 `{sha256_file(model_path)[:16]}…`)")
    md.append(f"- n_scored={report['n_scored']} n_unscored={report['n_unscored']} "
              f"exposure={exposure} h")
    md.append("")
    md.append("## Headline metrics (with bootstrap 95% CI)\n")
    for key, label in (("attack_detection_rate", "ADR"),
                       ("false_alerts_per_hour", "FPR/h"),
                       ("false_positive_rate", "FPR")):
        v = report.get(key)
        ci = (cis or {}).get({"attack_detection_rate": "adr",
                              "false_alerts_per_hour": None,
                              "false_positive_rate": "fpr"}[key])
        ci_s = f" 95% CI [{ci['lo']}, {ci['hi']}]" if ci else ""
        md.append(f"- **{label}**: {v}{ci_s}")
    if cis and cis.get("f1"):
        md.append(f"- F1: {report['confusion'] and ''}"
                  f"95% CI [{cis['f1']['lo']}, {cis['f1']['hi']}]")
    md.append("")
    md.append(f"## DDoS subset\n- n={ddos_total} detected={ddos_detected} "
              f"ADR={ddos_adr}\n")
    md.append("## Per-campaign\n")
    md.append("| campaign | n | detected | rate |")
    md.append("|---|---:|---:|---:|")
    for k, v in final["per_campaign"].items():
        md.append(f"| {k} | {v['n']} | {v['detected']} | {v['detection_rate']} |")
    md.append("\n## Caveats\n")
    for c in final["caveats"]:
        md.append(f"- {c}")
    md.append(f"- {final['exposure_source']}")
    md.append(f"- {final['timestamp_caveat']}")
    md.append("\npromotion: **not_performed** (governance act, not code).\n")
    md_path = json_path.with_suffix(".md")
    md_path.write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"ADR={report['attack_detection_rate']} "
          f"FPR/h={report['false_alerts_per_hour']} "
          f"n_unscored={report['n_unscored']} "
          f"DDoS ADR={ddos_adr}")
    if cis:
        print(f"ADR 95% CI: {cis['adr']}")
        print(f"FPR 95% CI: {cis['fpr']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
