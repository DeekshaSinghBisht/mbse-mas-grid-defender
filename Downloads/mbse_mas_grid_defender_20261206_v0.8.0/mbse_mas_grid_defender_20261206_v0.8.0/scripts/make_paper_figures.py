#!/usr/bin/env python3
"""Generate the paper figure set from shipped results (Track B).

Eight figures, PDF (LaTeX) + PNG (README/preview) into paper/figures/:
  fig1_pipeline          pipeline / assurance-stack diagram
  fig2_operating_points  FPR-ADR operating points with Wilson CIs
  fig3_certified_decay   certified bounds vs epsilon
  fig4_transfer collapse 2017 vs 2018 headline rates
  fig5_drift_ks          per-feature KS (all-row) + benign reference
  fig6_liveness          threshold vs device-Q rescue liveness
  fig7_witness_tradeoff  stale-witness variant tradeoff (from L3 table)
  fig8_gate_evidence     gate: model-check + S1 + fuzz + latency summary

Deterministic; reads only shipped JSON/MD — regenerating never re-runs
experiments. Run: python scripts/make_paper_figures.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper/figures"
OUT.mkdir(parents=True, exist_ok=True)

C = {
    "blue": "#0072B2", "verm": "#D55E00", "green": "#009E73",
    "purple": "#CC79A7", "orange": "#E69F00", "sky": "#56B4E9",
    "black": "#000000", "grey": "#777777",
}
plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8.5, "axes.labelsize": 8,
    "legend.fontsize": 7, "figure.dpi": 300, "savefig.dpi": 300,
    "axes.spines.top": False, "axes.spines.right": False,
})


def save(fig, name: str) -> None:
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight")
    plt.close(fig)
    print(f"wrote {name}.{{pdf,png}}")


def jload(rel: str):
    return json.loads((ROOT / rel).read_text())


# ---------------------------------------------------------------- fig1
def fig1_pipeline() -> None:
    fig, ax = plt.subplots(figsize=(7.0, 2.4))
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 34)
    ax.axis("off")
    boxes = [
        (2, 20, 17, 12, "CIC-IDS2017\ndev / holdout\n(byte-pinned)", C["sky"]),
        (22, 20, 17, 12, "Feature layer\n6 flow features\n(+ v2 transforms)", C["sky"]),
        (42, 20, 17, 12, "Detectors\nfrozen logistic /\nRF (C36)", C["green"]),
        (62, 20, 17, 12, "Safety gate\n10 rules, HMAC\nRust + Python", C["orange"]),
        (82, 20, 16, 12, "Simulated actuator\nIEEE-33 STATCOM\nSIMULATION ONLY", C["grey"]),
        (22, 3, 34, 11, "Evidence: certified bounds · model check (0 viol.) ·\n"
                       "property tests · S1 UDP · coverage · checksums", C["purple"]),
        (62, 3, 36, 11, "Governance: claims C1–C37 · signed memos I-015/I-019 ·\n"
                        "promotion: not_performed (owner signature)", C["purple"]),
    ]
    for x, y, w, h, t, col in boxes:
        ax.add_patch(plt.Rectangle((x, y), w, h, facecolor=col,
                                   alpha=0.22, edgecolor=col, lw=1.2))
        ax.text(x + w / 2, y + h / 2, t, ha="center", va="center", fontsize=7.2)
    for x0, x1 in ((19, 22), (39, 42), (59, 62), (79, 82)):
        ax.annotate("", xy=(x1, 26), xytext=(x0, 26),
                    arrowprops=dict(arrowstyle="->", color=C["black"], lw=1.1))
    ax.annotate("", xy=(39, 14), xytext=(39, 20),
                arrowprops=dict(arrowstyle="->", color=C["black"], lw=1.1))
    ax.annotate("", xy=(80, 14), xytext=(80, 20),
                arrowprops=dict(arrowstyle="->", color=C["black"], lw=1.1))
    ax.text(50, 33, "Layered assurance pipeline (evidence flow)",
            ha="center", fontsize=9, style="italic")
    save(fig, "fig1_pipeline")


# ---------------------------------------------------------------- fig2
def fig2_operating_points() -> None:
    rf = jload("results/rf_in_domain_promotion.json")["holdout_metrics"]
    cf = jload("results/conformal_threshold.json")["holdout_verification"]
    ho = jload("results/real_holdout_report.json")
    xd = jload("results/cross_dataset_2018.json")["metrics"]["frozen_youden"]
    pts = [
        ("Frozen Youden (2017 holdout)", ho["false_positive_rate"],
         ho["attack_detection_rate"], C["verm"], None),
        ("Conformal $\\alpha$=0.01 (registered)", cf["fpr"], cf["adr"],
         C["orange"], None),
        ("RF in-domain, C36 (approved)", rf["fpr"], rf["adr"],
         C["green"], (rf["fpr_ci95"], rf["adr_ci95"])),
        ("Frozen model → 2018 (transfer)",
         xd["FPR_BENIGN"]["rate"], xd["ADR_DDoS"]["rate"],
         C["purple"], (xd["FPR_BENIGN"]["wilson95"],
                       xd["ADR_DDoS"]["wilson95"])),
    ]
    fig, ax = plt.subplots(figsize=(3.5, 2.9))
    for label, fpr, adr, col, ci in pts:
        xerr = yerr = None
        if ci:
            def bounds(pair, v):
                if isinstance(pair, dict):
                    lo, hi = pair["lo"], pair["hi"]
                else:
                    lo, hi = pair[0], pair[1]
                return [[max(v - lo, 0.0)], [max(hi - v, 0.0)]]
            xerr = bounds(ci[0], fpr)
            yerr = bounds(ci[1], adr)
        ax.errorbar(max(fpr, 1e-5), adr, xerr=xerr, yerr=yerr, fmt="o",
                    color=col, ms=5.5, capsize=2.5, lw=1.1,
                    label=label, zorder=3)
    ax.set_xscale("log")
    ax.set_xlabel("False-positive rate (log scale)")
    ax.set_ylabel("Attack detection rate")
    ax.set_ylim(-0.05, 1.08)
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="center left", bbox_to_anchor=(0.02, 0.52),
              framealpha=0.9)
    ax.set_title("Operating points (all locked, no 2018 tuning)", fontsize=8)
    save(fig, "fig2_operating_points")


# ---------------------------------------------------------------- fig3
def fig3_certified_decay() -> None:
    curves = jload("results/certified_robustness.json")["curves"]
    eps = [c["eps_sd"] for c in curves]
    adr = [c["certified_adr_lower"] for c in curves]
    fpr = [c["certified_fpr_upper"] for c in curves]
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    ax.plot(eps, adr, "o-", color=C["blue"], label="ADR lower bound")
    ax.plot(eps, fpr, "s--", color=C["verm"], label="FPR upper bound")
    ax.axhline(0.8877, color=C["grey"], lw=0.7, ls=":")
    ax.axhline(0.2185, color=C["grey"], lw=0.7, ls=":")
    ax.set_xlabel("Perturbation budget $\\epsilon$ (feature SD units)")
    ax.set_ylabel("Certified bound")
    ax.set_ylim(-0.03, 1.05)
    ax.grid(alpha=0.25)
    ax.legend(loc="center right")
    ax.set_title("Exact certified bounds, frozen linear model", fontsize=8)
    save(fig, "fig3_certified_decay")


# ---------------------------------------------------------------- fig4
def fig4_transfer_collapse() -> None:
    ho = jload("results/real_holdout_report.json")
    xd = jload("results/cross_dataset_2018.json")["metrics"]["frozen_youden"]
    groups = ["ADR (attack)", "FPR (benign)"]
    y2017 = [ho["attack_detection_rate"], ho["false_positive_rate"]]
    y2018 = [xd["ADR_DDoS"]["rate"], xd["FPR_BENIGN"]["rate"]]
    x = np.arange(len(groups))
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    b1 = ax.bar(x - 0.19, y2017, 0.36, color=C["blue"],
                label="CIC-IDS2017 holdout (in-domain)")
    b2 = ax.bar(x + 0.19, y2018, 0.36, color=C["verm"],
                label="CSE-CIC-IDS2018 (transfer)")
    for bars in (b1, b2):
        for r in bars:
            h = r.get_height()
            ax.annotate(f"{h:.4f}" if h < 0.01 else f"{h:.3f}",
                        xy=(r.get_x() + r.get_width() / 2, h),
                        xytext=(0, 2), textcoords="offset points",
                        ha="center", fontsize=6.3)
    ax.set_xticks(x, groups)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Rate")
    ax.grid(alpha=0.2, axis="y")
    ax.legend(loc="upper center", framealpha=0.9)
    ax.set_title("Cross-dataset transfer collapse (frozen model)", fontsize=8)
    save(fig, "fig4_transfer_collapse")


# ---------------------------------------------------------------- fig5
def fig5_drift_ks() -> None:
    full = jload("results/repro/drift_check_full.json")
    per = full["per_feature"]
    names = list(per.keys())
    ds = [per[k]["ks_D"] for k in names]
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    cols = [C["verm"] if d > 0.10 else (C["orange"] if d > 0.05 else C["green"])
            for d in ds]
    ax.barh(range(len(names)), ds, color=cols, alpha=0.85)
    ax.set_yticks(range(len(names)),
                  [n.replace("_", " ") for n in names])
    ax.invert_yaxis()
    ax.axvline(0.05, color=C["black"], lw=0.8, ls="--")
    ax.axvline(0.10, color=C["black"], lw=0.8, ls=":")
    ax.axvline(0.0262, color=C["blue"], lw=1.2)
    ax.text(0.027, -0.62, "benign ref. 0.026", color=C["blue"], fontsize=6.2)
    ax.text(0.052, len(names) - 0.35, "WARN", fontsize=6.2)
    ax.text(0.102, len(names) - 0.35, "FAIL", fontsize=6.2)
    ax.set_xlabel("KS D (dev vs holdout, all rows)")
    ax.set_xlim(0, max(ds) * 1.25)
    ax.grid(alpha=0.2, axis="x")
    ax.set_title("Feature drift: all-row vs benign-referenced (I-024)",
                 fontsize=7.5)
    save(fig, "fig5_drift_ks")


# ---------------------------------------------------------------- fig6
def fig6_liveness() -> None:
    d = jload("results/liveness_rescue.json")
    rows = d["fault_rows"]
    delta = [r["delta_up"] for r in rows]
    thr = [r["threshold_control_liveness"] for r in rows]
    q = [r["q_rescue_liveness"] for r in rows]
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    ax.plot(delta, thr, "o--", color=C["verm"], label="threshold control only")
    ax.plot(delta, q, "s-", color=C["green"], label="+ device-Q rescue")
    ax.set_xlabel("Upward bias $\\delta_{up}$ (pu)")
    ax.set_ylabel("Liveness (fault cleared)")
    ax.set_ylim(0, 1.12)
    ax.grid(alpha=0.25)
    ax.legend(loc="center right", framealpha=0.9)
    ax.set_title("Liveness: upward-bias hole closed by device-Q", fontsize=8)
    save(fig, "fig6_liveness")


# ---------------------------------------------------------------- fig7
def fig7_witness_tradeoff() -> None:
    # L3 table in docs/limitations.md: variant | false acts | blocked …
    text = (ROOT / "docs/limitations.md").read_text()
    rows = []
    for line in text.splitlines():
        if line.startswith("|") and any(
                v in line for v in
                ("protection_only", "local", "corroborated", "rust_gated",
                 "witness")) and "---" not in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 3 and cells[0] not in ("Variant", "variant"):
                try:
                    false = float(cells[1].split("±")[0].split("(")[0]
                                  .replace("**", ""))
                    blocked = float(cells[2].split("±")[0].split("(")[0]
                                    .replace("**", ""))
                    rows.append((cells[0], false, blocked))
                except ValueError:
                    continue
    if not rows:
        print("NOTE: fig7 skipped — L3 table not parseable")
        return
    labels = [r[0] for r in rows]
    false = [r[1] for r in rows]
    blocked = [r[2] for r in rows]
    x = np.arange(len(labels))
    fig, ax = plt.subplots(figsize=(3.5, 2.7))
    ax.bar(x - 0.19, false, 0.36, color=C["verm"], label="false actions")
    ax.bar(x + 0.19, blocked, 0.36, color=C["sky"], label="blocked useful")
    ax.set_xticks(x, labels, rotation=22, ha="right", fontsize=6.5)
    ax.set_ylabel("Rate / count")
    ax.grid(alpha=0.2, axis="y")
    ax.legend(framealpha=0.9)
    ax.set_title("Witness-freshness tradeoff (L3; false = 0 everywhere)",
                 fontsize=7.5)
    save(fig, "fig7_witness_tradeoff")


# ---------------------------------------------------------------- fig8
def fig8_gate_evidence() -> None:
    bench = jload("results/gate_latency_benchmark.json")
    fuzz = jload("results/gate_fuzz_report.json")
    s1 = jload("results/s1_networked_gate.json")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 2.5))
    # latency vs budget
    lat = bench["latency_ns"]
    vals = [lat["p50"], lat["p95"], lat["p99"], lat["max"]]
    labs = ["p50", "p95", "p99", "max"]
    ax1.bar(labs, [v / 1e6 for v in vals], color=C["blue"], alpha=0.85)
    ax1.axhline(250.0, color=C["verm"], lw=1.2, ls="--",
                label="250 ms freshness budget")
    ax1.set_yscale("log")
    ax1.set_ylabel("Latency (ms, log)")
    ax1.legend(fontsize=6.5)
    ax1.set_title(f"Gate verdict latency (n={bench['iterations']})",
                  fontsize=7.5)
    # class acceptance from S1
    classes = list(s1["classes"].keys())
    acc = [s1["classes"][c]["accepted"] / max(s1["classes"][c]["sent"], 1)
           for c in classes]
    cols = [C["green"] if "valid" in c else C["verm"] for c in classes]
    ax2.barh(range(len(classes)), acc, color=cols, alpha=0.85)
    ax2.set_yticks(range(len(classes)),
                   [c.replace("_", " ") for c in classes], fontsize=6.2)
    ax2.invert_yaxis()
    ax2.set_xlabel("Accepted fraction (expect 1 for valid, 0 else)")
    ax2.set_xlim(0, 1.08)
    ax2.set_title(f"S1 UDP campaign — match="
                  f"{s1['verdicts_match_expectation']}; fuzz panics="
                  f"{fuzz['panics']}", fontsize=7.5)
    ax2.grid(alpha=0.2, axis="x")
    fig.tight_layout()
    save(fig, "fig8_gate_evidence")


def main() -> int:
    fig1_pipeline()
    fig2_operating_points()
    fig3_certified_decay()
    fig4_transfer_collapse()
    fig5_drift_ks()
    fig6_liveness()
    fig7_witness_tradeoff()
    fig8_gate_evidence()
    print(f"all figures in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
