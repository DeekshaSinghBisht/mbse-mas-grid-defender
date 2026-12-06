#!/usr/bin/env python3
"""Feature/score drift monitor (I-015 re-entry condition 2: plan+tool).

Compares an INCOMING batch (prepared-format CSV with the six frozen
features) against a BASELINE batch (normally CIC-IDS2017 dev) using
per-feature two-sample Kolmogorov-Smirnov statistics, plus score drift
of the frozen model when --model is given.

THRESHOLDS (fixed here, documented as HEURISTICS — not guarantees).
Calibration references are BENIGN-population KS values from
results/perday_drift_report: dev↔holdout benign D=0.0262, consecutive
dev-day benign D<=0.063.
    D <= 0.05  -> OK       (near the benign calibration reference)
    0.05 < D <= 0.10 -> WARN  (investigate; re-run locked evaluation)
    D > 0.10   -> FAIL    (stop: distribution moved; governance must
                           re-review before any operational use)
Verdict = max over features (and score, if scored). Exit code: 0 OK,
1 WARN, 2 FAIL, 3 usage/refusal — CI-friendly.

STRATIFICATION (I-024 fix): by default the per-feature KS is computed
on ALL rows, so an incoming batch with a different attack mix can
legitimately reach WARN/FAIL even when benign traffic is unchanged
(measured: own dev↔holdout all-row D up to 0.2404 —
results/repro/drift_check_full.json, recorded 2026-12-06). Pass
--benign-only to restrict both sides to label==0 rows, which matches
the benign calibration reference above and isolates genuine benign
drift from label-mix changes. The mode is recorded in the report;
thresholds are unchanged (they were always benign-referenced).

This is a MONITORING SIGNAL, not a statistical guarantee; the plan
(cadence, actions, ownership) is docs/drift_monitoring_plan.md.

Usage:
  python scripts/monitor_drift.py \
      --baseline data/real/cicids2017_dev.csv \
      --incoming path/to/new_batch.csv \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --out results/drift_check
  # benign-stratified (matches calibration reference; recommended):
  python scripts/monitor_drift.py --benign-only ...
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from detection.features import FEATURE_ORDER
from scripts import tier1_lib as t1

WARN_AT = 0.05
FAIL_AT = 0.10


def verdict_for(d: float) -> str:
    if d > FAIL_AT:
        return "FAIL"
    if d > WARN_AT:
        return "WARN"
    return "OK"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", default="data/real/cicids2017_dev.csv")
    ap.add_argument("--incoming", default="data/real/cicids2017_holdout.csv")
    ap.add_argument("--model", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--max-rows", type=int, default=500_000,
                    help="subsample cap per side (speed; seeded)")
    ap.add_argument("--seed", type=int, default=20261204)
    ap.add_argument("--benign-only", action="store_true",
                    help="restrict both sides to label==0 rows before "
                         "KS (I-024: matches the benign calibration "
                         "reference; recommended for ops cadence)")
    args = ap.parse_args()

    t0 = time.time()
    base = t1.load_split(args.baseline)
    inc = t1.load_split(args.incoming)
    base.pop("environment", None), base.pop("campaign", None)
    inc.pop("environment", None), inc.pop("campaign", None)
    if len(base["y"]) == 0 or len(inc["y"]) == 0:
        print("REFUSE: empty baseline or incoming", file=sys.stderr)
        return 3

    rng = np.random.default_rng(args.seed)
    Xb = np.asarray(base["X"], dtype=np.float64)
    Xi = np.asarray(inc["X"], dtype=np.float64)
    yb = np.asarray(base["y"])
    yi = np.asarray(inc["y"])
    if args.benign_only:
        Xb, yb = Xb[yb == 0], yb[yb == 0]
        Xi, yi = Xi[yi == 0], yi[yi == 0]
        if len(Xb) == 0 or len(Xi) == 0:
            print("REFUSE: no benign rows on one side (--benign-only)",
                  file=sys.stderr)
            return 3
    if len(Xb) > args.max_rows:
        Xb = Xb[rng.choice(len(Xb), args.max_rows, replace=False)]
    if len(Xi) > args.max_rows:
        Xi = Xi[rng.choice(len(Xi), args.max_rows, replace=False)]

    per_feature = {}
    worst_d, worst_f = 0.0, None
    for j, name in enumerate(FEATURE_ORDER):
        d, p = stats.ks_2samp(Xb[:, j], Xi[:, j])
        per_feature[name] = {"ks_D": float(d), "p_value": float(p),
                             "verdict": verdict_for(float(d))}
        if d > worst_d:
            worst_d, worst_f = float(d), name

    score_block = None
    if args.model:
        from detection.ddos_detector import FrozenModel
        m = FrozenModel.load(Path(args.model))
        m.validate()
        sb = t1.frozen_scores(args.model, Xb)
        si = t1.frozen_scores(args.model, Xi)
        d, p = stats.ks_2samp(sb, si)
        score_block = {"ks_D": float(d), "p_value": float(p),
                       "verdict": verdict_for(float(d))}

    overall = verdict_for(worst_d)
    if score_block and score_block["verdict"] == "FAIL":
        overall = "FAIL"
    elif score_block and score_block["verdict"] == "WARN" \
            and overall == "OK":
        overall = "WARN"

    report = {
        "analysis": "feature/score drift check (I-015 condition 2 tool)",
        "stratification": ("benign-only (label==0)" if args.benign_only
                           else "all-rows"),
        "thresholds": {"warn_above": WARN_AT, "fail_above": FAIL_AT,
                       "note": "heuristics referenced to benign-population "
                               "KS (dev↔holdout benign D=0.0262; all-row "
                               "dev↔holdout D up to 0.2404 — I-024); NOT a "
                               "statistical guarantee"},
        "baseline": {"path": args.baseline,
                     "rows_scored": len(Xb)},
        "incoming": {"path": args.incoming,
                     "rows_scored": len(Xi)},
        "per_feature": per_feature,
        "score_drift": score_block,
        "worst_feature": {"name": worst_f, "ks_D": worst_d},
        "overall": overall,
        "actions": {
            "OK": "proceed; log the check",
            "WARN": "investigate source change; re-run the locked "
                    "evaluation before quoting any rate",
            "FAIL": "STOP — distribution moved; governance re-review "
                    "required before operational use (memo i015)",
        }[overall],
        "plan": "docs/drift_monitoring_plan.md",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    if args.out:
        out = Path(args.out)
        jp = out if out.suffix == ".json" else Path(str(out) + ".json")
        jp.parent.mkdir(parents=True, exist_ok=True)
        jp.write_text(json.dumps(report, indent=2, sort_keys=True))
        md = [f"# Drift check: {overall}\n",
              f"- baseline `{args.baseline}` (n={len(Xb):,}) vs "
              f"incoming `{args.incoming}` (n={len(Xi):,})",
              f"- worst feature: **{worst_f}** D={worst_d:.4f} "
              f"(warn>{WARN_AT}, fail>{FAIL_AT})",
              "| feature | KS D | verdict |",
              "|---|---:|---|"]
        for k, v in per_feature.items():
            md.append(f"| {k} | {v['ks_D']:.4f} | {v['verdict']} |")
        if score_block:
            md.append(f"\nscore KS D={score_block['ks_D']:.4f} "
                      f"({score_block['verdict']})")
        md.append(f"\n**Action:** {report['actions']}\n")
        jp.with_suffix(".md").write_text("\n".join(md))

    print(f"overall={overall} worst={worst_f} D={worst_d:.4f} "
          f"wall={report['wall_time_s']}s")
    return {"OK": 0, "WARN": 1, "FAIL": 2}[overall]


if __name__ == "__main__":
    raise SystemExit(main())
