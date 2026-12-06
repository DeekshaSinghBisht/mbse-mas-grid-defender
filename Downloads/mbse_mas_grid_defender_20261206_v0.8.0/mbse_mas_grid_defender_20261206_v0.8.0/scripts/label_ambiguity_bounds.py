#!/usr/bin/env python3
"""Metric bounds under label ambiguity from exact feature coincidences.

Motivation (ISSUE I-017): the split audit found 31,999 exact six-feature
coincidences between dev and holdout. Quantized flow stats make identical
vectors expected — but identical vectors carrying contradictory
schedule-derived labels mean some holdout labels are indeterminate *from the
features the model sees*.

This script computes HONEST SENSITIVITY BOUNDS, not a correction:
  1. Ambiguous set A (holdout rows): rows whose exact feature vector
     (IEEE-754 bit pattern, same digest as the audit tool) has an
     OPPOSITE label somewhere — in dev (cross-split disagreement) or
     elsewhere in holdout (within-split conflict). Identical features
     with AGREEING labels are coincidences, not ambiguity, and are
     excluded (any-label cross counts are still reported for continuity
     with the split audit's 31,999 figure).
  2. Baseline metrics at the FROZEN threshold (unchanged).
  3. Pessimistic labeling: every ambiguous row is assigned the label that
     hurts the detector (detected -> benign, undetected -> attack).
  4. Optimistic labeling: the complement assignment.

Reported bounds = [pessimistic, optimistic] for ADR and FPR. These are
worst/best cases over the ambiguity set ONLY — rows outside A keep their
recorded labels. This does NOT claim the recorded labels are wrong; it
quantifies how much the headline metrics could move if the ambiguous rows
were labeled the other way.

Usage:
  python scripts/label_ambiguity_bounds.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --out results/label_ambiguity_report
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import tier1_lib as t1
from scripts.curator_split_audit import _feature_digest


def row_digests(split: dict) -> list:
    """Per-row 128-bit feature digests (identical definition to the audit)."""
    return [_feature_digest(tuple(float(v) for v in row))
            for row in split["X"]]


def build_ambiguity(dev: dict, holdout: dict) -> dict:
    """Classify holdout rows by label ambiguity.

    A holdout row is AMBIGUOUS iff some other row with the EXACT same
    six-feature vector (dev or holdout) carries the OPPOSITE label — i.e.
    the recorded labels contradict each other for identical features.
      - cross: opposite label exists in DEV (schedule disagreement
        across splits; the split-audit's 31,999 coincidences, restricted
        to label disagreements),
      - within: opposite label exists elsewhere in HOLDOUT.
    Also reports any-label cross-split counts for continuity with the
    split audit (coincidence without disagreement is NOT ambiguity).
    """
    dev_labels: dict = {}
    for d, lab in zip(row_digests(dev), dev["y"]):
        dev_labels.setdefault(d, set()).add(int(lab))
    ho_digests = row_digests(holdout)
    ho_labels: dict = {}
    for d, lab in zip(ho_digests, holdout["y"]):
        ho_labels.setdefault(d, set()).add(int(lab))

    set(dev_labels)
    cross = np.zeros(len(ho_digests), dtype=bool)
    within = np.zeros(len(ho_digests), dtype=bool)
    cross_any = np.zeros(len(ho_digests), dtype=bool)
    for i, (d, lab) in enumerate(zip(ho_digests, holdout["y"])):
        lab = int(lab)
        opp = 1 - lab
        dev_set = dev_labels.get(d)
        if dev_set is not None:
            cross_any[i] = True
            if opp in dev_set:
                cross[i] = True
        if opp in ho_labels.get(d, ()):
            within[i] = True
    ambiguous = cross | within
    return {
        "digests": ho_digests,
        "cross": cross,
        "within": within,
        "ambiguous": ambiguous,
        "n_cross_rows": int(cross.sum()),
        "n_within_rows": int(within.sum()),
        "n_ambiguous_rows": int(ambiguous.sum()),
        "n_cross_tuples": len({d for d, c in zip(ho_digests, cross) if c}),
        "n_within_tuples": len(
            {d for d, w in zip(ho_digests, within) if w}),
        # audit continuity (any label, split membership only):
        "n_cross_anylabel_rows": int(cross_any.sum()),
        "n_cross_anylabel_tuples": len(
            {d for d, c in zip(ho_digests, cross_any) if c}),
    }


def adversarial_labels(y: np.ndarray, d: np.ndarray, ambiguous: np.ndarray,
                       mode: str) -> np.ndarray:
    """Relabel ambiguous rows: 'pessimistic' (detected->0, undetected->1)
    or 'optimistic' (the complement). Rows outside ambiguous unchanged."""
    y2 = y.copy()
    amb = ambiguous
    if mode == "pessimistic":
        y2[amb & (d == 1)] = 0
        y2[amb & (d == 0)] = 1
    elif mode == "optimistic":
        y2[amb & (d == 1)] = 1
        y2[amb & (d == 0)] = 0
    else:
        raise ValueError(mode)
    return y2


def metrics_block(y: np.ndarray, d: np.ndarray) -> dict:
    c = t1.confusion(y, d)
    r = t1.rates(c)
    return {"confusion": c, **r}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "label_ambiguity"))
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)
    scores = t1.frozen_scores(args.model, holdout["X"])
    # digests need X once; after build_ambiguity the matrices can go
    amb = build_ambiguity(dev, holdout)
    del dev["X"], holdout["X"]

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)
    d = t1.decisions_at(scores, model.threshold)
    y = holdout["y"]

    A = amb["ambiguous"]

    baseline = metrics_block(y, d)
    pess = metrics_block(adversarial_labels(y, d, A, "pessimistic"), d)
    opt = metrics_block(adversarial_labels(y, d, A, "optimistic"), d)

    # How much of the baseline error mass sits inside the ambiguity set?
    fp_mask = (y == 0) & (d == 1)
    fn_mask = (y == 1) & (d == 0)
    tp_mask = (y == 1) & (d == 1)
    tn_mask = (y == 0) & (d == 0)
    flips_pess = int((adversarial_labels(y, d, A, "pessimistic") != y).sum())
    flips_opt = int((adversarial_labels(y, d, A, "optimistic") != y).sum())

    report = {
        "analysis": "label-ambiguity sensitivity bounds (frozen threshold, "
                    "holdout)",
        "model_id": model.model_id,
        "model_threshold": model.threshold,
        "model_sha256": t1.sha256_file(args.model),
        "dev_sha256": t1.sha256_file(args.dev),
        "holdout_sha256": t1.sha256_file(args.holdout),
        "holdout_n": int(y.size),
        "ambiguity": {
            "definition": "holdout row whose exact six-feature vector "
                          "(IEEE-754, same blake2b digest as "
                          "curator_split_audit) carries the OPPOSITE "
                          "label in dev or elsewhere in holdout; "
                          "agreeing-label coincidences excluded",
            "cross_split_rows": amb["n_cross_rows"],
            "cross_split_tuples": amb["n_cross_tuples"],
            "within_holdout_conflict_rows": amb["n_within_rows"],
            "within_holdout_conflict_tuples": amb["n_within_tuples"],
            "ambiguous_rows": amb["n_ambiguous_rows"],
            "ambiguous_fraction": amb["n_ambiguous_rows"] / int(y.size),
            "cross_anylabel_rows": amb["n_cross_anylabel_rows"],
            "cross_anylabel_tuples": amb["n_cross_anylabel_tuples"],
            "audit_reference": "results/real_split_audit_report.json "
                               "(31,999 cross-split tuples, any label; "
                               "cross_anylabel_* here counts the same "
                               "membership restricted to holdout rows)",
        },
        "baseline_recorded_labels": baseline,
        "bounds": {
            "pessimistic": pess,
            "optimistic": opt,
            "adr_interval": [pess["adr"], opt["adr"]],
            "fpr_interval": [opt["fpr"], pess["fpr"]],
            "rows_relabelled_pessimistic": flips_pess,
            "rows_relabelled_optimistic": flips_opt,
        },
        "error_mass_in_ambiguity_set": {
            "baseline_fp_in_ambiguous": int((fp_mask & A).sum()),
            "baseline_fp_total": int(fp_mask.sum()),
            "baseline_fn_in_ambiguous": int((fn_mask & A).sum()),
            "baseline_fn_total": int(fn_mask.sum()),
            "baseline_tp_in_ambiguous": int((tp_mask & A).sum()),
            "baseline_tn_in_ambiguous": int((tn_mask & A).sum()),
        },
        "interpretation": [
            "Bounds are worst/best cases over the ambiguity set ONLY; all "
            "other rows keep recorded labels.",
            "This does NOT assert recorded labels are wrong — it quantifies "
            "metric sensitivity to indeterminate rows (I-017).",
            "The adversary is unrestricted within A (label flips only, no "
            "feature changes; scores/decisions fixed).",
        ],
        "caveats": [
            "Schedule-derived labels; coincidences are expected for "
            "quantized flow stats.",
            "Cross-split coincidence does not imply label error — it "
            "implies the model cannot distinguish those rows by features "
            "alone.",
            "Bounds computed at the frozen threshold on the holdout only.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    b, p, o = baseline, pess, opt
    md = ["# Label-Ambiguity Sensitivity Bounds — holdout (frozen "
          "threshold)\n",
          f"- ambiguous rows: **{amb['n_ambiguous_rows']:,}** / "
          f"{y.size:,} "
          f"({report['ambiguity']['ambiguous_fraction']:.4f})",
          f"- cross-split tuples: {amb['n_cross_tuples']:,} "
          f"(rows {amb['n_cross_rows']:,}); within-holdout conflicts: "
          f"{amb['n_within_tuples']:,} tuples "
          f"(rows {amb['n_within_rows']:,})\n",
          "| scenario | ADR | FPR | precision | F1 |",
          "|---|---:|---:|---:|---:|",
          f"| recorded labels (baseline) | {b['adr']:.4f} | {b['fpr']:.4f} "
          f"| {b['precision']:.4f} | {b['f1']:.4f} |",
          f"| pessimistic (worst case) | {p['adr']:.4f} | {p['fpr']:.4f} "
          f"| {p['precision']:.4f} | {p['f1']:.4f} |",
          f"| optimistic (best case) | {o['adr']:.4f} | {o['fpr']:.4f} "
          f"| {o['precision']:.4f} | {o['f1']:.4f} |",
          "",
          f"- ADR interval (pess→opt): **[{p['adr']:.4f}, {o['adr']:.4f}]**",
          f"- FPR interval (opt→pess): **[{o['fpr']:.4f}, {p['fpr']:.4f}]** "
          f"(pessimistic {p['fpr']:.4f}, optimistic {o['fpr']:.4f})",
          f"- rows flipped (pess/opt): {flips_pess:,} / {flips_opt:,}",
          "",
          "## Error mass inside the ambiguity set\n",
          f"- baseline FP in A: {report['error_mass_in_ambiguity_set']['baseline_fp_in_ambiguous']:,}"
          f" / {report['error_mass_in_ambiguity_set']['baseline_fp_total']:,}",
          f"- baseline FN in A: {report['error_mass_in_ambiguity_set']['baseline_fn_in_ambiguous']:,}"
          f" / {report['error_mass_in_ambiguity_set']['baseline_fn_total']:,}",
          "",
          "## Interpretation\n"]
    for i in report["interpretation"]:
        md.append(f"- {i}")
    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"  ambiguous rows {amb['n_ambiguous_rows']:,} "
          f"(cross {amb['n_cross_rows']:,}, within {amb['n_within_rows']:,})")
    print(f"  ADR interval [{p['adr']:.4f}, {o['adr']:.4f}] "
          f"baseline {b['adr']:.4f}")
    print(f"  FPR interval [{o['fpr']:.4f}, {p['fpr']:.4f}] "
          f"(pess {p['fpr']:.4f}, opt {o['fpr']:.4f}) "
          f"baseline {b['fpr']:.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
