#!/usr/bin/env python3
"""Repeated-trial statistical analysis of the matched controller comparison.

Addresses the "no statistical treatment" gap:
  - R independent trials per (scenario, variant) cell, differing ONLY by a
    measurement-noise salt (all variants within a trial share the identical
    noise stream -> paired design),
  - mean / SD / 95% t-interval per cell,
  - paired differences vs the protection-only baseline with 95% CI,
  - Cohen's dz (paired effect size),
  - Wilcoxon signed-rank test on paired differences, with Holm correction
    across variants within each scenario.

EVERYTHING HERE IS SIMULATED. Intervals quantify simulation variability
(sensor noise), not field uncertainty. Scenarios are hand-built; no
population-level claim follows from these numbers.

Usage:
  python scripts/statistical_analysis.py --trials 20 \
      --scenarios medium_fault,severe_fault,two_readings_shared_bias,healthy \
      --out results/statistical_report
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.runner import VARIANTS, RunConfig, build_scenarios, run_simulation

GATE_BIN = (ROOT / "grid_defender_core" / "target" / "debug" /
            "guarded_simulation")

METRICS = (
    "integrated_voltage_deficit_pu_s",
    "voltage_nadir_pu",
    "actions",
    "false_actions",
    "blocked_useful_actions",
    "trips",
)


def t_critical_95(df: int) -> float:
    """Two-sided 95% t critical value (scipy if available, else table)."""
    try:
        from scipy import stats
        return float(stats.t.ppf(0.975, df))
    except Exception:
        table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
                 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
                 12: 2.179, 15: 2.131, 20: 2.086, 30: 2.042}
        if df in table:
            return table[df]
        keys = sorted(table)
        return table[min(keys, key=lambda k: abs(k - df))]


def summarize(vals: list) -> dict:
    n = len(vals)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "ci95": None}
    mean = sum(vals) / n
    if n == 1:
        return {"n": 1, "mean": round(mean, 6), "sd": None, "ci95": None}
    var = sum((v - mean) ** 2 for v in vals) / (n - 1)
    sd = math.sqrt(var)
    se = sd / math.sqrt(n)
    tc = t_critical_95(n - 1)
    return {
        "n": n,
        "mean": round(mean, 6),
        "sd": round(sd, 6),
        "sem": round(se, 6),
        "ci95": [round(mean - tc * se, 6), round(mean + tc * se, 6)],
        "min": round(min(vals), 6),
        "max": round(max(vals), 6),
    }


def paired_stats(diff: list) -> dict:
    """Paired difference summary: CI, Cohen's dz, Wilcoxon signed-rank."""
    out = summarize(diff)
    n = len(diff)
    nonzero = [d for d in diff if d != 0.0]
    if n >= 2 and out.get("sd"):
        out["cohens_dz"] = round(out["mean"] / out["sd"], 4)
    else:
        out["cohens_dz"] = None
    if not nonzero:
        out["wilcoxon_p"] = None
        out["wilcoxon_note"] = "all paired differences are exactly zero"
        return out
    try:
        from scipy import stats as sps
        if len(nonzero) >= 10:
            res = sps.wilcoxon(nonzero, alternative="two-sided")
            out["wilcoxon_p"] = round(float(res.pvalue), 6)
        else:
            out["wilcoxon_p"] = None
            out["wilcoxon_note"] = "fewer than 10 non-zero pairs"
    except Exception as exc:  # pragma: no cover
        out["wilcoxon_p"] = None
        out["wilcoxon_note"] = f"wilcoxon unavailable: {exc}"
    return out


def holm_correction(p_by_variant: dict) -> dict:
    """Holm-Bonferroni adjusted p-values across variants."""
    items = [(v, p) for v, p in p_by_variant.items() if p is not None]
    items.sort(key=lambda kv: kv[1])
    m = len(items)
    out = {}
    prev = 0.0
    for i, (v, p) in enumerate(items):
        adj = min(1.0, (m - i) * p)
        adj = max(adj, prev)
        prev = adj
        out[v] = round(adj, 6)
    for v, p in p_by_variant.items():
        if p is None:
            out[v] = None
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--trials", type=int, default=20)
    ap.add_argument("--noise-std", type=float, default=0.005,
                    help="sensor noise sigma (pu) for the trials; default "
                         "0.005 elicits decision-level variability near the "
                         "0.91 threshold (baseline experiments use 0.001)")
    ap.add_argument("--scenarios", default=(
        "medium_fault,severe_fault,two_readings_shared_bias,healthy"))
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "statistical_report"))
    args = ap.parse_args()

    trials = args.trials
    scenario_names = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    schedules = build_scenarios()
    for s in scenario_names:
        if s not in schedules:
            print(f"unknown scenario {s!r}", file=sys.stderr)
            return 2

    t0 = time.time()
    per_trial: dict = {}   # scenario -> variant -> {metric: [values]}
    with tempfile.TemporaryDirectory(prefix="stats-") as td:
        tmp = Path(td)
        for scenario in scenario_names:
            print(f"[pass] {scenario}", flush=True)
            for variant in VARIANTS:
                vals: dict = {m: [] for m in METRICS}
                unscored = 0
                for t in range(1, trials + 1):
                    cfg = RunConfig(
                        variant=variant,
                        scenario=scenario,
                        schedule=schedules[scenario],
                        keep_trace=False,
                        journal_path=tmp / f"{variant}-{scenario}-{t}.db",
                        gate_state_path=tmp / f"{variant}-{scenario}-{t}.gate.json",
                        gate_bin=GATE_BIN,
                        noise_salt=t,
                        sensor_noise_std=args.noise_std,
                    )
                    r = run_simulation(cfg)
                    m = r["metrics"]
                    if m["unscored"]:
                        unscored += 1
                        continue
                    for k in METRICS:
                        vals[k].append(float(m[k]))
                vals["_unscored"] = unscored
                per_trial.setdefault(scenario, {})[variant] = vals
                d = vals["integrated_voltage_deficit_pu_s"]
                print(f"  {variant:22s} n={len(d)} unscored={unscored} "
                      f"deficit_mean={(sum(d)/len(d)) if d else None}",
                      flush=True)

    report = {
        "title": "Repeated-trial statistical analysis (SIMULATED)",
        "simulation_only": True,
        "trials_per_cell": trials,
        "noise": {
            "sensor_noise_std_pu": args.noise_std,
            "salt": "trial index t = 1..N salts per-sensor RNG seeds; all "
                    "variants within a trial share the identical noise "
                    "stream (paired design)",
        },
        "methods": {
            "ci": "two-sided 95% Student-t interval over trial means",
            "effect_size": "Cohen's dz = mean(diff)/sd(diff) on paired "
                           "differences vs protection_only",
            "test": "Wilcoxon signed-rank on paired differences "
                    "(two-sided), Holm-corrected across variants within "
                    "each scenario",
            "caveat": "Intervals quantify SIMULATION variability under "
                      "measurement noise only. Scenarios are hand-built "
                      "selected demonstrations; no population inference. "
                      "Very large |dz| arises when paired differences are "
                      "near-deterministic (tiny sd); interpret dz together "
                      "with the CI width and the scenario semantics.",
        },
        "cells": {},
        "paired_vs_protection_only": {},
    }

    for scenario, byv in per_trial.items():
        for variant, vals in byv.items():
            cell = {m: summarize(vals[m]) for m in METRICS}
            cell["unscored_trials"] = vals["_unscored"]
            report["cells"][f"{scenario}/{variant}"] = cell

    for scenario, byv in per_trial.items():
        base = byv["protection_only"]["integrated_voltage_deficit_pu_s"]
        entry = {}
        pvals = {}
        for variant in VARIANTS:
            if variant == "protection_only":
                continue
            cur = byv[variant]["integrated_voltage_deficit_pu_s"]
            n = min(len(base), len(cur))
            diff = [cur[i] - base[i] for i in range(n)]
            ps = paired_stats(diff)
            entry[variant] = ps
            pvals[variant] = ps.get("wilcoxon_p")
        entry["_holm_adjusted_p"] = holm_correction(pvals)
        report["paired_vs_protection_only"][scenario] = entry


    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True))

    md = ["# Repeated-Trial Statistical Analysis (SIMULATED)\n"]
    md.append(f"- trials per cell: {trials}")
    md.append(f"- sensor noise σ = {args.noise_std} pu; trial salts the RNG; "
              "variants paired within trial")
    md.append("- methods: 95% t-CI; Cohen's dz; Wilcoxon signed-rank + Holm "
              "vs protection-only (deficit)")
    md.append("- **Caveat: simulation variability only; hand-built "
              "scenarios; no population inference.**\n")
    md.append("## Deficit (pu·s) per cell: mean [95% CI]\n")
    md.append("| scenario | " + " | ".join(VARIANTS) + " |")
    md.append("|---|" + "---:|" * len(VARIANTS))
    for scenario in scenario_names:
        row = [scenario]
        for v in VARIANTS:
            c = report["cells"][f"{scenario}/{v}"]["integrated_voltage_deficit_pu_s"]
            if c["ci95"]:
                row.append(f"{c['mean']} [{c['ci95'][0]}, {c['ci95'][1]}]")
            else:
                row.append(str(c["mean"]))
        md.append("| " + " | ".join(row) + " |")
    md.append("\n## Paired deficit difference vs protection-only\n")
    md.append("| scenario | variant | mean diff | 95% CI | dz | p (Holm) |")
    md.append("|---|---|---:|---:|---:|---:|")
    for scenario in scenario_names:
        entry = report["paired_vs_protection_only"][scenario]
        holm = entry["_holm_adjusted_p"]
        for v in VARIANTS:
            if v == "protection_only":
                continue
            ps = entry[v]
            ci = ps.get("ci95")
            ci_s = f"[{ci[0]}, {ci[1]}]" if ci else "n/a"
            md.append(f"| {scenario} | {v} | {ps.get('mean')} | {ci_s} "
                      f"| {ps.get('cohens_dz')} | {holm.get(v)} |")
    md_path = json_path.with_suffix(".md")
    md_path.write_text("\n".join(md))
    print(f"wrote {json_path}")
    print(f"wrote {md_path}")
    print(f"wall_time_s={round(time.time() - t0, 1)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
