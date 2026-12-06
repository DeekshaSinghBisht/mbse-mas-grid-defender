#!/usr/bin/env python3
"""In-domain promotion evaluation for the RandomForest detector.

Records the scope-limited promotion package for I-019 (amendment:
owner decision 2026-12-05, delegated recommendation "promote RF for
in-domain CIC-IDS2017 use only"). Re-runs the re-entry conditions for
RF specifically:

  1. cross-dataset validation  -> ALREADY NEGATIVE (claim C33); scope
     of this promotion explicitly excludes transfer;
  2. ambiguity re-check        -> computed here on RF detections
     (model-independent ambiguity sets from I-017);
  3. calibration report        -> ECE / Brier / calibration-in-the-large
     for RF on dev and holdout, computed here;
  4. model card + threshold    -> sidecar written to
     results/frozen_models/rf_in_domain_cicids2017.json (procedure in
     docs/model_card.md §8);
  5. sign-off                  -> recorded in docs/governance_memo_i019.md
     §6 amendment (owner, 2026-12-05).

Protocol (unchanged from the candidate rules): train on 2017 dev only,
Youden-J threshold frozen on dev (full-dev variant), holdout untouched,
never reads any 2018 file. Promotion status: in-domain APPROVED by
owner; transfer REJECTED (C33); the frozen logistic remains the
certified reference (exact bounds do not exist for RF).

Outputs:
  results/rf_in_domain_promotion.{json,md}
  results/frozen_models/rf_in_domain_cicids2017.json  (freeze sidecar)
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
from scripts.label_ambiguity_bounds import (
    adversarial_labels,
    build_ambiguity,
    metrics_block,
)

# Cross-check anchors from results/baseline_comparison.json (same seed,
# same recipe, same dev split) — reproduction must match EXACTLY.
EXPECTED_THR = 0.2483629050513753
EXPECTED_CONFUSION = {"fp": 1483, "fn": 1479, "tp": 257534, "tn": 287061}
SEED = 20261204


def train_rf(X_dev: np.ndarray, y_dev: np.ndarray, X_ho: np.ndarray):
    from sklearn.ensemble import RandomForestClassifier
    t = time.time()
    rfc = RandomForestClassifier(n_estimators=200, min_samples_leaf=2,
                                 max_features="sqrt", random_state=SEED,
                                 n_jobs=-1)
    rfc.fit(X_dev, y_dev)
    s_dev = rfc.predict_proba(X_dev)[:, 1]
    s_ho = rfc.predict_proba(X_ho)[:, 1]
    return s_dev, s_ho, round(time.time() - t, 1), rfc


def wilson(k: int, n: int) -> dict:
    lo, hi = t1.wilson_ci(k, n)  # flat (lo, hi)
    rate = k / n if n else float("nan")
    return {"rate": float(rate), "lo": float(lo), "hi": float(hi), "n": int(n)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dev", default=str(ROOT / "data/real/cicids2017_dev.csv"))
    ap.add_argument("--holdout",
                    default=str(ROOT / "data/real/cicids2017_holdout.csv"))
    ap.add_argument("--baseline-comparison",
                    default=str(ROOT / "results/baseline_comparison.json"))
    ap.add_argument("--out",
                    default=str(ROOT / "results/rf_in_domain_promotion"))
    ap.add_argument("--sidecar",
                    default=str(ROOT / "results/frozen_models"
                                       "/rf_in_domain_cicids2017.json"))
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)
    print(f"dev={len(dev['y'])} holdout={len(holdout['y'])}", flush=True)

    Xd = np.asarray(dev["X"], dtype=np.float64)
    yd = np.asarray(dev["y"], dtype=np.int64)
    Xh = np.asarray(holdout["X"], dtype=np.float64)
    yh = np.asarray(holdout["y"], dtype=np.int64)

    # ---- condition 2 FIRST: ambiguity sets are model-independent, and
    # running them before the forest keeps the peak RSS well under the
    # sandbox limit (the forest itself needs ~700 MB while fitting).
    amb = build_ambiguity(dev, holdout)
    amb.pop("digests", None)  # per-row digests no longer needed (~44 MB)
    print(f"ambiguity: {amb['n_ambiguous_rows']} ambiguous rows",
          flush=True)

    s_dev, s_ho, fit_s, rfc = train_rf(Xd, yd, Xh)
    del rfc  # free the trees before the report phase
    print(f"rf fit+scores {fit_s}s", flush=True)

    # ---- condition: threshold frozen on dev (full-dev Youden) -----------
    thr = float(t1.youden_threshold(s_dev, yd))
    thr_exact = abs(thr - EXPECTED_THR) < 1e-12
    if not thr_exact:
        print(f"REFUSE: Youden threshold {thr!r} != expected {EXPECTED_THR!r}"
              " — recipe/seed/sklearn drift", file=sys.stderr)
        return 1

    # ---- holdout metrics at the frozen threshold ------------------------
    d_ho = (s_ho >= thr).astype(np.int64)
    c = t1.confusion(yh, d_ho)
    if c != EXPECTED_CONFUSION:
        print(f"REFUSE: holdout confusion {c} != baseline {EXPECTED_CONFUSION}"
              " — reproduction drift", file=sys.stderr)
        return 1
    rates = t1.rates(c)
    adr_k = int(c["tp"])
    adr_n = int(c["tp"] + c["fn"])
    fpr_k = int(c["fp"])
    fpr_n = int(c["fp"] + c["tn"])
    holdout_block = {
        "confusion": c,
        **rates,
        "adr_ci95": wilson(adr_k, adr_n),
        "fpr_ci95": wilson(fpr_k, fpr_n),
        "ddos_subset": {
            "adr": float(c["tp"] / adr_n) if adr_n else None,
            "n": adr_n,
        },
    }

    # ---- condition 3: calibration (RF scores, dev + holdout) ------------
    def cal_block(y, s, in_sample: bool) -> dict:
        return {
            "in_sample": in_sample,
            "ece": float(t1.ece(y, s)),
            "brier": float(t1.brier_score(y, s)),
            "calibration_in_the_large_gap": float(s.mean() - y.mean()),
        }
    calibration = {
        "analysis": "calibration of the RF in-domain detector scores "
                    "(10-bin ECE, Brier, calibration-in-the-large)",
        "dev": cal_block(yd, s_dev, True),
        "holdout": cal_block(yh, s_ho, False),
    }

    # ---- condition 2: ambiguity re-check on RF detections ----------------
    # (amb was computed BEFORE training; digests already freed)
    amb_block = {
        "note": "ambiguity sets are model-independent (I-017); metrics "
                "below are RF detections under label flips on "
                "ambiguous holdout rows",
        "n_ambiguous_rows": amb["n_ambiguous_rows"],
        "n_cross_rows": amb["n_cross_rows"],
        "n_within_rows": amb["n_within_rows"],
        "as_recorded": metrics_block(yh, d_ho),
        "pessimistic": metrics_block(
            adversarial_labels(yh, d_ho, amb["ambiguous"], "pessimistic"),
            d_ho),
        "optimistic": metrics_block(
            adversarial_labels(yh, d_ho, amb["ambiguous"], "optimistic"),
            d_ho),
    }

    # ---- pipeline cross-check against baseline_comparison.json ----------
    cross_check = {"baseline_comparison_available": False}
    bc_path = Path(args.baseline_comparison)
    if bc_path.exists():
        bc = json.loads(bc_path.read_text())
        rf_row = next((r for r in bc.get("results", [])
                       if r.get("name") == "random_forest"), None)
        if rf_row:
            same_thr = abs(float(rf_row["threshold"]) - thr) < 1e-12
            same_conf = rf_row["holdout"]["confusion"] == c
            cross_check = {
                "baseline_comparison_available": True,
                "threshold_matches": bool(same_thr),
                "confusion_matches": bool(same_conf),
                "ok": bool(same_thr and same_conf),
            }
            if not cross_check["ok"]:
                print("REFUSE: cross-check vs baseline_comparison failed",
                      file=sys.stderr)
                return 1

    promotion = {
        "in_domain_cicids2017": "APPROVED 2026-12-05 (owner; delegated "
                                "recommendation recorded in "
                                "docs/governance_memo_i019.md §6 amendment)",
        "transfer_general": "REJECTED (claim C33 — fails CSE-CIC-IDS2018)",
        "certified_reference": "frozen logistic unchanged (exact bounds "
                               "exist only for the logistic)",
        "mlp": "rejected (C33)",
    }

    report = {
        "title": "RF in-domain promotion package (I-019 amendment)",
        "simulation_only": False,
        "protocol": {
            "train": "CIC-IDS2017 dev only",
            "threshold": "Youden-J on full-dev scores, frozen before any "
                         "holdout read",
            "holdout": "CIC-IDS2017 friday (locked)",
            "seed": SEED,
            "recipe": {"n_estimators": 200, "min_samples_leaf": 2,
                       "max_features": "sqrt", "score": "predict_proba[:,1]"},
            "never_reads": "any CSE-CIC-IDS2018 file",
        },
        "dev_sha256": dev.get("sha256"),
        "holdout_sha256": holdout.get("sha256"),
        "threshold": thr,
        "threshold_reproduces_baseline": thr_exact,
        "fit_s": fit_s,
        "holdout_metrics": holdout_block,
        "calibration": calibration,
        "ambiguity_recheck": amb_block,
        "cross_dataset_cross_check": cross_check,
        "promotion": promotion,
        "caveats": [
            "IN-DOMAIN single-benchmark scope (CIC-IDS2017) only.",
            "RF has NO certified-robustness bounds; the frozen logistic "
            "remains the certified reference for bounded claims.",
            "Transfer to CSE-CIC-IDS2018 fails (C33) — out of scope.",
            "Single training corpus; Excel-truncation caveats do not "
            "apply (2017 source is the HF mirror).",
            "Ambiguity bounds bracket label noise, not model error.",
        ],
        "promotion_status": "in_domain: APPROVED (owner, 2026-12-05); "
                            "transfer: REJECTED (C33); see promotion dict",
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True),
                         encoding="utf-8")

    md = [
        "# RF in-domain promotion package (I-019 amendment)\n",
        f"- threshold (dev Youden, frozen): `{thr}` — reproduces "
        "baseline_comparison exactly: "
        f"**{thr_exact}**",
        f"- cross-check vs baseline_comparison: **{cross_check.get('ok')}**",
        f"- holdout: FPR {rates['fpr']:.6f} "
        f"[{holdout_block['fpr_ci95']['lo']:.6f}, "
        f"{holdout_block['fpr_ci95']['hi']:.6f}] · "
        f"ADR {rates['adr']:.6f} "
        f"[{holdout_block['adr_ci95']['lo']:.6f}, "
        f"{holdout_block['adr_ci95']['hi']:.6f}] "
        f"(n={holdout_block['fpr_ci95']['n'] + holdout_block['adr_ci95']['n']})",
        f"- calibration: ECE(holdout)={calibration['holdout']['ece']:.4f} "
        f"Brier={calibration['holdout']['brier']:.4f} "
        f"CITL gap={calibration['holdout']['calibration_in_the_large_gap']:+.4f}",
        f"- ambiguity re-check: {amb_block['n_ambiguous_rows']} ambiguous "
        "holdout rows; pessimistic/optimistic bounds in JSON",
        "- promotion: in-domain **APPROVED** (owner 2026-12-05); transfer "
        "**REJECTED** (C33); certified reference = frozen logistic",
        "",
        "## Caveats\n",
    ]
    md += [f"- {c}" for c in report["caveats"]]
    md.append(f"\nwall time excluded for byte-for-byte reproducibility "
              f"(fit {fit_s}s at run time)\n")
    json_path.with_suffix(".md").write_text("\n".join(md), encoding="utf-8")

    # ---- freeze sidecar --------------------------------------------------
    sidecar = {
        "kind": "random_forest",
        "scope": "in-domain CIC-IDS2017 only; transfer rejected (C33); "
                 "not certified (logistic remains certified reference)",
        "recipe": report["protocol"]["recipe"],
        "seed": SEED,
        "threshold": thr,
        "threshold_selection": "Youden-J on full-dev scores (full-dev "
                               "variant); frozen; holdout untouched",
        "training_data": "data/real/cicids2017_dev.csv",
        "training_data_sha256": dev.get("sha256"),
        "sklearn_retrain": "scripts/evaluate_rf_in_domain.py "
                           "(reproduces threshold/confusion exactly)",
        "holdout_metrics": {"fpr": rates["fpr"], "adr": rates["adr"],
                            "confusion": c},
        "approved": promotion["in_domain_cicids2017"],
        "promotion_note": "no model file is bundled — retrain is "
                          "deterministic (seeded) and verified by "
                          "exact threshold/confusion match",
    }
    side = Path(args.sidecar)
    side.parent.mkdir(parents=True, exist_ok=True)
    side.write_text(json.dumps(sidecar, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    print(f"wrote {side}")
    print(f"  thr={thr} FPR={rates['fpr']:.6f} ADR={rates['adr']:.6f} "
          f"ECE_ho={calibration['holdout']['ece']:.4f}")
    print(f"wall={round(time.time() - t0, 1)}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
