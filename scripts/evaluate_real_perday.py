#!/usr/bin/env python3
"""Per-day generalization + score-drift analysis for the FROZEN detector.

Answers: does the frozen logistic model hold up across each weekday of the
CIC-IDS2017 capture, and do benign score distributions drift day to day?

HONESTY NOTES (printed into the report):
  - monday-thursday rows are IN-SAMPLE (the frozen model was trained on the
    dev split = those environments); their metrics are optimistic by
    construction and are reported only to expose drift, not as performance
    claims.
  - friday is the true locked holdout (out-of-sample).
  - Labels are the dataset authors' schedule-derived labels; no onset times
    are fabricated. KS p-values are tiny at n~1e5 for trivial D — read D.

Usage:
  python scripts/evaluate_real_perday.py \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --dev data/real/cicids2017_dev.csv \
      --holdout data/real/cicids2017_holdout.csv \
      --out results/perday_drift_report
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

DAY_ORDER = ["monday", "tuesday", "wednesday", "thursday", "friday"]


def per_day_table(split: dict, scores: np.ndarray, threshold: float,
                  in_sample: bool) -> dict:
    """Metrics per environment (day) for one split."""
    env = split["environment"]
    y = split["y"]
    d = t1.decisions_at(scores, threshold)
    out: dict = {}
    for day in DAY_ORDER:
        mask = env == day
        n = int(mask.sum())
        if n == 0:
            continue
        c = t1.confusion(y[mask], d[mask])
        r = t1.rates(c)
        adr_lo, adr_hi = t1.wilson_ci(c["tp"], c["tp"] + c["fn"])
        fpr_lo, fpr_hi = t1.wilson_ci(c["fp"], c["fp"] + c["tn"])
        benign = scores[mask & (y == 0)]
        attack = scores[mask & (y == 1)]
        out[day] = {
            "n": n,
            "n_benign": int(benign.size),
            "n_attack": int(attack.size),
            "alerts": int(d[mask].sum()),
            "confusion": c,
            "adr": r["adr"],
            "adr_wilson95": [adr_lo, adr_hi],
            "fpr": r["fpr"],
            "fpr_wilson95": [fpr_lo, fpr_hi],
            "precision": r["precision"],
            "f1": r["f1"],
            "benign_score_quantiles": (
                {str(q): float(np.quantile(benign, q))
                 for q in (0.5, 0.95, 0.99)} if benign.size else None),
            "attack_score_quantiles": (
                {str(q): float(np.quantile(attack, q))
                 for q in (0.5, 0.95, 0.99)} if attack.size else None),
            "sample_kind": "IN-SAMPLE (dev-trained model)" if in_sample
                           else "HOLDOUT (out-of-sample)",
        }
    return out


def drift_block(dev: dict, dev_scores: np.ndarray,
                holdout: dict, holdout_scores: np.ndarray,
                seed: int, ks_n: int) -> dict:
    """KS tests on BENIGN score distributions: consecutive days + pooled."""
    def benign_scores(split, scores, day):
        m = (split["environment"] == day) & (split["y"] == 0)
        return scores[m]

    pairs = []
    days_present = [d for d in DAY_ORDER
                    if np.any(dev["environment"] == d)
                    or np.any(holdout["environment"] == d)]
    for a, b in zip(days_present, days_present[1:]):
        sa = (benign_scores(dev, dev_scores, a) if a != "friday"
              else benign_scores(holdout, holdout_scores, a))
        sb = (benign_scores(dev, dev_scores, b) if b != "friday"
              else benign_scores(holdout, holdout_scores, b))
        if sa.size == 0 or sb.size == 0:
            continue
        full = t1.ks_summary(sa, sb)
        # capped subsample: stable D estimate independent of n
        rng = np.random.default_rng(seed)
        sa_s = rng.choice(sa, size=min(ks_n, sa.size), replace=False)
        sb_s = rng.choice(sb, size=min(ks_n, sb.size), replace=False)
        sub = t1.ks_summary(sa_s, sb_s)
        pairs.append({
            "pair": f"{a}_vs_{b}",
            "full": full,
            f"capped_{ks_n}": sub,
        })

    dev_benign = dev_scores[dev["y"] == 0]
    ho_benign = holdout_scores[holdout["y"] == 0]
    pooled = {
        "dev_benign_vs_holdout_benign": {
            "full": t1.ks_summary(dev_benign, ho_benign),
            "note": "largest single drift signal: training-week benign vs "
                    "holdout-day benign",
        }
    }
    return {
        "consecutive_days": pairs,
        "pooled": pooled,
        "interpretation": [
            "KS p-values at n~1e5 reject for trivial D; read the D magnitude.",
            "D ~ 0.0x = negligible drift; D approaching 0.5+ = distributions "
            "barely overlap (severe drift).",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--dev", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--holdout", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "real_perday"), help="output prefix (json + .md)")
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--ks-n", type=int, default=50000,
                    help="cap per side for the subsampled KS check")
    args = ap.parse_args()

    t0 = time.time()
    dev = t1.load_split(args.dev)
    holdout = t1.load_split(args.holdout)
    dev_scores = t1.frozen_scores(args.model, dev["X"])
    holdout_scores = t1.frozen_scores(args.model, holdout["X"])
    # free feature matrices early (only scores/labels/env are needed below)
    del dev["X"], holdout["X"]

    from detection.ddos_detector import FrozenModel
    model = FrozenModel.load(args.model)
    thr = model.threshold

    dev_days = per_day_table(dev, dev_scores, thr, in_sample=True)
    holdout_days = per_day_table(holdout, holdout_scores, thr,
                                 in_sample=False)
    drift = drift_block(dev, dev_scores, holdout, holdout_scores,
                        seed=args.seed, ks_n=args.ks_n)

    report = {
        "analysis": "per-day generalization + benign-score drift (frozen "
                    "logistic, governed scorer)",
        "model_id": model.model_id,
        "model_threshold": thr,
        "model_sha256": t1.sha256_file(args.model),
        "dev_sha256": t1.sha256_file(args.dev),
        "holdout_sha256": t1.sha256_file(args.holdout),
        "per_day": {**dev_days, **holdout_days},
        "drift": drift,
        "invalid_rows": {
            "dev": {"n": dev["n_invalid"], "reasons": dev["invalid_reasons"]},
            "holdout": {"n": holdout["n_invalid"],
                        "reasons": holdout["invalid_reasons"]},
        },
        "caveats": [
            "monday-thursday metrics are IN-SAMPLE (model trained on dev); "
            "only friday is out-of-sample.",
            "Labels derive from the dataset authors' attack schedule, not "
            "production ground truth.",
            "Single capture week; no cross-dataset generalization claim.",
            "Wilson intervals quantify sampling variability per day only.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Per-day Generalization + Score Drift — CIC-IDS2017 (frozen "
          "logistic)\n",
          f"- model: `{model.model_id}` threshold={thr:.6f} (frozen)",
          "- dev (mon–thu): **in-sample**; holdout (fri): **out-of-sample**",
          f"- invalid rows excluded: dev={dev['n_invalid']} "
          f"holdout={holdout['n_invalid']}\n",
          "## Per-day metrics (Wilson 95% CI on ADR / FPR)\n",
          "| day | kind | n | n_atk | ADR [95% CI] | FPR [95% CI] | alerts "
          "| benign p50 score |",
          "|---|---|---:|---:|---|---|---:|---:|"]
    for day in DAY_ORDER:
        row = report["per_day"].get(day)
        if not row:
            continue
        kind = "in-sample" if row["sample_kind"].startswith("IN") else "holdout"
        adr_s = (f"{row['adr']:.4f} "
                 f"[{row['adr_wilson95'][0]:.4f}, {row['adr_wilson95'][1]:.4f}]"
                 if row["adr"] is not None else "n/a (no attacks)")
        fpr_s = (f"{row['fpr']:.4f} "
                 f"[{row['fpr_wilson95'][0]:.4f}, {row['fpr_wilson95'][1]:.4f}]"
                 if row["fpr"] is not None else "n/a")
        p50 = (row["benign_score_quantiles"] or {}).get("0.5")
        md.append(f"| {day} | {kind} | {row['n']} | {row['n_attack']} | "
                  f"{adr_s} | {fpr_s} | {row['alerts']} | "
                  f"{p50:.4f} |" if p50 is not None else
                  f"| {day} | {kind} | {row['n']} | {row['n_attack']} | "
                  f"{adr_s} | {fpr_s} | {row['alerts']} | n/a |")

    md.append("\n## KS drift on benign score distributions\n")
    md.append("| pair | D (full) | p (full) | D (capped) | p (capped) |")
    md.append("|---|---:|---:|---:|---:|")
    for pr in report["drift"]["consecutive_days"]:
        full = pr["full"]
        cap = pr.get(f"capped_{args.ks_n}", {})
        md.append(f"| {pr['pair']} | {full['D']:.4f} | {full['pvalue']:.3g} "
                  f"| {cap.get('D', float('nan')):.4f} "
                  f"| {cap.get('pvalue', float('nan')):.3g} |")
    pooled = report["drift"]["pooled"]["dev_benign_vs_holdout_benign"]["full"]
    md.append(f"| dev_benign_vs_holdout_benign | {pooled['D']:.4f} "
              f"| {pooled['pvalue']:.3g} | — | — |")
    md.append("\nRead D magnitude, not p (n~1e5 makes tiny D significant).\n")
    md.append("## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"wrote {json_path.with_suffix('.md')}")
    for day in DAY_ORDER:
        row = report["per_day"].get(day)
        if row:
            print(f"  {day}: n={row['n']} ADR={row['adr']} "
                  f"FPR={row['fpr']} kind={row['sample_kind']}")
    print(f"  dev-vs-holdout benign KS D={pooled['D']:.4f} "
          f"p={pooled['pvalue']:.3g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
