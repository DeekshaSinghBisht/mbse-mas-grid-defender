#!/usr/bin/env python3
"""Cross-dataset locked evaluation: frozen CIC-IDS2017 model on CSE-CIC-IDS2018.

IMPLEMENTS I-016 (second real benchmark). Protocol — locked, no tuning:

- The frozen model (weights, bias, means, scales, threshold from the 2017
  freeze) is applied UNCHANGED to 2018 flows. Nothing is re-fit, no
  threshold is selected from these numbers.
- The registered conformal candidate threshold (governance_memo_i015.md)
  is reported alongside — report-only, never selected.
- Primary metrics are on classes the model was trained for:
  BENIGN -> FPR, DDoS (HOIC / LOIC-UDP) -> ADR, Bot -> ADR.
  All other 2018 attack families (DoS, BruteForce, Web/SQL, Infiltration)
  are reported per-label as OUT-OF-DISTRIBUTION observations — the 2017
  freeze never saw them; no detection claim is made for them.
- PortScan: absent from the available files (see data-quality notes) —
  reported as missing, not skipped silently.
- Labels are used verbatim from the published files (incl. the dataset's
  own typo "Infilteration"). Wilson 95% CIs on every rate.

Data-quality facts reported (not hidden):
- The published "Processed Traffic Data for ML Algorithms" CSVs are
  TRUNCATED at 1,048,575 rows (Excel export limit) — 7 of 9 files hit
  the cap; full-day coverage is therefore not claimed.
- Repeated mid-file header rows exist; they are dropped and counted.
- The 4.05 GB Thuesday-20-02-2018 file was not downloaded (size); the
  remaining 9 files are evaluated.

Provenance: public AWS open-data bucket cse-cic-ids2018 (ca-central-1),
the official CIC processed-traffic distribution; S3 ETag + size + local
SHA-256 recorded per file.

Usage:
  python scripts/evaluate_cross_dataset.py \
      --raw-dir /home/user/realdata2018 \
      --model results/frozen_models/ddos_logistic_cicids2017.json \
      --out results/cross_dataset_2018
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from detection.ddos_detector import FrozenModel
from detection.features import FEATURE_ORDER
from scripts import tier1_lib as t1

# 2018 headers use CICFlowMeter names (verified against the downloaded
# files); 2017 ML CSVs used longer aliases — mapping is per-dataset.
COLUMN_MAP_2018 = {
    "flow_duration": "Flow Duration",
    "tot_fwd_pkts": "Tot Fwd Pkts",
    "tot_bwd_pkts": "Tot Bwd Pkts",
    "flow_pkts_s": "Flow Pkts/s",
    "pkt_len_mean": "Pkt Len Mean",
    "syn_flag_cnt": "SYN Flag Cnt",
}

EXCEL_ROW_CAP = 1_048_575          # observed truncation cap (header + rows)
CONFORMAL_CANDIDATE = 0.777959     # registered in governance_memo_i015.md

# Label groups (verbatim dataset labels, lowercased for matching)
BENIGN_LABELS = {"benign"}
DDOS_LABELS = {"ddos attack-hoic", "ddos attack-loic-udp"}
BOT_LABELS = {"bot"}
OOD_PREFIXES = ("dos attacks", "brute force", "sql injection",
                "infilteration")


def label_group(raw: str) -> str:
    s = raw.strip().lower()
    if s in BENIGN_LABELS:
        return "BENIGN"
    if s in DDOS_LABELS:
        return "DDoS"
    if s in BOT_LABELS:
        return "Botnet"
    if s.startswith(OOD_PREFIXES):
        return "OOD_attack"
    return "OTHER"


def sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-z))


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def score_frame(df: pd.DataFrame, model: FrozenModel) -> np.ndarray:
    X = df[[COLUMN_MAP_2018[f] for f in FEATURE_ORDER]].to_numpy(
        dtype=np.float64)
    means = np.asarray(model.means, dtype=np.float64)
    scales = np.asarray(model.scales, dtype=np.float64)
    scales = np.where(scales == 0.0, 1.0, scales)
    z = (X - means) / scales
    w = np.asarray(model.weights, dtype=np.float64)
    return sigmoid(z @ w + float(model.bias))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--raw-dir", default=str(Path.home() / "realdata2018"))
    ap.add_argument("--model", default="results/frozen_models/ddos_logistic_cicids2017.json")
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "cross_dataset_2018"))
    ap.add_argument("--chunksize", type=int, default=250_000)
    ap.add_argument("--bootstrap", type=int, default=0,
                    help="bootstrap resamples for CIs (0 = Wilson only)")
    args = ap.parse_args()

    t0 = time.time()
    model = FrozenModel.load(Path(args.model))
    model.validate()
    if tuple(model.feature_order) != FEATURE_ORDER:
        print("REFUSE: feature order mismatch", file=sys.stderr)
        return 2

    thr_frozen = float(model.threshold)
    thr_conformal = CONFORMAL_CANDIDATE
    raw_dir = Path(args.raw_dir)
    files = sorted(raw_dir.glob("*.csv"))
    if not files:
        print(f"REFUSE: no CSVs in {raw_dir}", file=sys.stderr)
        return 2

    # per-(file,label) counters: n, invalid_dropped, repeated_headers,
    # flagged at each threshold
    rows = []
    provenance = []
    for path in files:
        st = path.stat()
        prov = {"file": path.name, "bytes": st.st_size,
                "sha256": sha256_file(path)}
        provenance.append(prov)
        cols = ["Label"] + [COLUMN_MAP_2018[f] for f in FEATURE_ORDER]
        agg = {}
        invalid_total = 0
        repeated_hdr = 0
        raw_rows = 0
        for chunk in pd.read_csv(path, usecols=cols, chunksize=args.chunksize,
                                 encoding="utf-8", low_memory=False):
            chunk.columns = [str(c).strip() for c in chunk.columns]
            raw_rows += len(chunk)
            # repeated mid-file header rows
            hdr_mask = chunk["Label"].astype(str).str.strip() == "Label"
            repeated_hdr += int(hdr_mask.sum())
            chunk = chunk[~hdr_mask]
            # numeric coercion + same validation as the frozen pipeline
            for c in cols[1:]:
                chunk[c] = pd.to_numeric(chunk[c], errors="coerce")
            feat = chunk[cols[1:]]
            valid = np.isfinite(feat.to_numpy(dtype=np.float64)).all(axis=1)
            valid &= (feat.to_numpy(dtype=np.float64) >= 0).all(axis=1)
            invalid_total += int((~valid).sum())
            chunk = chunk[valid]
            if len(chunk) == 0:
                continue
            scores = score_frame(chunk, model)
            labels = chunk["Label"].astype(str).str.strip()
            for lab, grp in ((lab_, label_group(lab_)) for lab_ in labels.unique()):
                m = (labels == lab).to_numpy()
                s = scores[m]
                key = (path.name, lab, grp)
                a = agg.setdefault(key, {
                    "n": 0, "flag_frozen": 0, "flag_conformal": 0,
                    "score_sum": 0.0, "score_min": float("inf"),
                    "score_max": float("-inf")})
                a["n"] += int(m.sum())
                a["flag_frozen"] += int((s >= thr_frozen).sum())
                a["flag_conformal"] += int((s >= thr_conformal).sum())
                a["score_sum"] += float(s.sum())
                a["score_min"] = min(a["score_min"], float(s.min()))
                a["score_max"] = max(a["score_max"], float(s.max()))
        prov["raw_rows"] = raw_rows
        prov["truncated_at_excel_cap"] = (raw_rows >= EXCEL_ROW_CAP - 1)
        prov["repeated_header_rows_dropped"] = repeated_hdr
        prov["invalid_rows_dropped"] = invalid_total
        for (fn, lab, grp), a in sorted(agg.items()):
            rows.append({"file": fn, "label": lab, "group": grp, **a})
        print(f"  {path.name}: rows={raw_rows} "
              f"trunc={prov['truncated_at_excel_cap']} "
              f"hdr_drops={repeated_hdr} invalid={invalid_total}")

    # ---- aggregate metrics ------------------------------------------------
    def agg_group(group: str, key_flag: str) -> dict:
        sel = [r for r in rows if r["group"] == group]
        n = sum(r["n"] for r in sel)
        k = sum(r[key_flag] for r in sel)
        if n == 0:
            return {"n": 0, "flagged": 0, "rate": None,
                    "wilson95": [None, None]}
        lo, hi = t1.wilson_ci(k, n)
        return {"n": n, "flagged": k, "rate": k / n,
                "wilson95": [lo, hi]}

    metrics = {}
    for thr_name, flag_key in (("frozen_youden", "flag_frozen"),
                               ("conformal_candidate", "flag_conformal")):
        metrics[thr_name] = {
            "threshold": thr_frozen if flag_key == "flag_frozen"
            else thr_conformal,
            "FPR_BENIGN": agg_group("BENIGN", flag_key),
            "ADR_DDoS": agg_group("DDoS", flag_key),
            "ADR_Botnet": agg_group("Botnet", flag_key),
            "rate_OOD_attack": agg_group("OOD_attack", flag_key),
            "rate_OTHER": agg_group("OTHER", flag_key),
        }

    # per-label table
    per_label = []
    for r in rows:
        if r["n"]:
            flo, fhi = t1.wilson_ci(r["flag_frozen"], r["n"])
            clo, chi = t1.wilson_ci(r["flag_conformal"], r["n"])
            rfin, rcin = r["flag_frozen"] / r["n"], \
                r["flag_conformal"] / r["n"]
        else:
            flo = fhi = clo = chi = rfin = rcin = None
        per_label.append({
            **r,
            "rate_frozen": rfin, "rate_frozen_ci": [flo, fhi],
            "rate_conformal": rcin, "rate_conformal_ci": [clo, chi],
            "mean_score": r["score_sum"] / r["n"] if r["n"] else None,
        })

    # per-file FPR (benign only) for drift context
    per_file_benign = []
    for fn in sorted({r["file"] for r in rows}):
        sel = [r for r in rows if r["file"] == fn and r["group"] == "BENIGN"]
        n = sum(r["n"] for r in sel)
        k = sum(r["flag_frozen"] for r in sel)
        if n:
            lo, hi = t1.wilson_ci(k, n)
            per_file_benign.append({"file": fn, "n": n, "flagged": k,
                                    "fpr": k / n,
                                    "wilson95": [lo, hi]})

    portscan_present = any(r["label"].strip().lower() == "portscan"
                           for r in rows)

    report = {
        "analysis": "cross-dataset locked evaluation (I-016) — "
                    "CIC-IDS2017 frozen model on CSE-CIC-IDS2018",
        "protocol": {
            "model": str(args.model),
            "model_id": model.model_id,
            "frozen_threshold": thr_frozen,
            "conformal_candidate_threshold_report_only": thr_conformal,
            "selection": "NONE — no re-fit, no threshold selection from "
                         "these numbers; conformal value is the registered "
                         "candidate from governance_memo_i015.md",
            "training_data_sha256": model.sha256_of_training_data,
        },
        "provenance": {
            "source": "public AWS open-data bucket cse-cic-ids2018 "
                      "(ca-central-1) — official CIC 'Processed Traffic "
                      "Data for ML Algorithms' distribution",
            "official_page": "https://www.unb.ca/cic/datasets/ids-2018.html",
            "files": provenance,
            "not_downloaded": ["Thuesday-20-02-2018_TrafficForML_"
                               "CICFlowMeter.csv (4,054,925,350 bytes; "
                               "skipped for size)"],
        },
        "data_quality": {
            "excel_truncated_files": sum(
                p["truncated_at_excel_cap"] for p in provenance),
            "total_files": len(provenance),
            "truncation_note":
                "7/9 published CSVs stop at 1,048,575 rows (Excel export "
                "cap): full-day coverage is NOT claimed; attack portions "
                "scheduled after the cut are absent (notably PortScan)",
            "portscan_present": portscan_present,
            "repeated_header_rows_dropped": sum(
                p["repeated_header_rows_dropped"] for p in provenance),
            "invalid_rows_dropped": sum(
                p["invalid_rows_dropped"] for p in provenance),
            "labels_verbatim": True,
        },
        "metrics": metrics,
        "per_label": per_label,
        "per_file_benign_fpr_frozen": per_file_benign,
        "caveats": [
            "One-way transfer only: 2017-frozen model, 2018 data; no "
            "calibration or adaptation.",
            "2018 label families absent from the 2017 training classes "
            "(DoS, BruteForce, Web/SQL, Infiltration) are OOD: rates are "
            "observations, not detection claims.",
            "PortScan missing from available files (truncation) — the "
            "2017 headline class cannot be evaluated on 2018.",
            "Benign here = the dataset's 'Benign' label; CIC-IDS2018 "
            "label quality caveats of the literature apply.",
            "Single transfer direction, single source benchmark family "
            "(both CIC) — not a diverse-corpus generalization claim.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    m = metrics["frozen_youden"]
    mc = metrics["conformal_candidate"]
    md = ["# Cross-dataset locked evaluation — CIC-IDS2017 → "
          "CSE-CIC-IDS2018 (I-016)\n",
          "> Frozen model, frozen threshold, NO tuning; conformal "
          "candidate reported from the governance memo. "
          "Provenance: official CIC processed distribution on AWS "
          "open data.\n",
          f"- files: {len(provenance)} of 10 "
          f"(Thuesday-20-02 skipped, 4.05 GB); "
          f"{report['data_quality']['excel_truncated_files']}/"
          f"{len(provenance)} Excel-truncated at "
          f"{EXCEL_ROW_CAP:,} rows",
          f"- PortScan present: **{portscan_present}** (absent = "
          f"truncated away — reported, not skipped)",
          f"- repeated header rows dropped: "
          f"{report['data_quality']['repeated_header_rows_dropped']}; "
          f"invalid rows dropped: "
          f"{report['data_quality']['invalid_rows_dropped']}\n",
          "## Headline metrics\n",
          "| metric | frozen Youden thr "
          f"{thr_frozen:.6f} | conformal candidate {thr_conformal} |",
          "|---|---|---|"]

    def cell(d):
        if d["n"] == 0:
            return "n=0 (absent)"
        return (f"{d['rate']:.4f} [{d['wilson95'][0]:.4f}, "
                f"{d['wilson95'][1]:.4f}] (n={d['n']:,})")

    for key, name in (("FPR_BENIGN", "FPR (Benign)"),
                      ("ADR_DDoS", "ADR (DDoS HOIC/LOIC)"),
                      ("ADR_Botnet", "ADR (Bot)"),
                      ("rate_OOD_attack", "flag rate (OOD families)"),
                      ("rate_OTHER", "flag rate (OTHER)")):
        md.append(f"| {name} | {cell(m[key])} | {cell(mc[key])} |")

    md.append("\n## Per-label (frozen threshold)\n")
    md.append("| label | group | n | flagged rate | mean score |")
    md.append("|---|---|---:|---:|---:|")
    for r in sorted(per_label, key=lambda x: (-x["n"])):
        md.append(f"| {r['label']} | {r['group']} | {r['n']:,} | "
                  f"{r['rate_frozen']:.4f} | "
                  f"{r['mean_score']:.4f} |")

    md.append("\n## Per-file benign FPR (frozen threshold)\n")
    md.append("| file | benign n | FPR |")
    md.append("|---|---:|---:|")
    for r in per_file_benign:
        md.append(f"| {r['file']} | {r['n']:,} | "
                  f"{r['fpr']:.4f} [{r['wilson95'][0]:.4f}, "
                  f"{r['wilson95'][1]:.4f}] |")

    md.append("\n## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"  FPR_benign={m['FPR_BENIGN']['rate']} "
          f"ADR_ddos={m['ADR_DDoS']['rate']} "
          f"ADR_bot={m['ADR_Botnet']['rate']} "
          f"wall={report['wall_time_s']}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
