# ONE PAGE — MBSE MAS Grid Defender, v0.7.0 (2026-12-06)

Simulation-only research prototype: IEEE 33-bus grid sim + cyber
detection (FDIA + DDoS-style flow features) + multi-agent control with
audit/recovery journaling + a Rust safety gate, with matched
comparisons and a claims-first evidence pipeline.

**Safety scope (standing):** *simulation-first only*. No HIL, no
independent validation, no field behavior, no standards compliance —
none claimed. The device config is fictional. Promotion authority:
project owner only (I-015 §5b, I-019 §6a). Current signed governance:
RF in-domain promotion (approved); transfer promotion (rejected → now
confirmed by execution, below).

## The four tracks executed in this package (user directive)

| Track | Deliverable | Status |
|---|---|---|
| A — transfer v2 | Pre-registered protocol → 2017 LODO CV → **single locked 2018 read** | **EXECUTED — bar NOT MET (C38)** |
| B — paper | IEEE manuscript (md→tex, Overleaf) + 8 figures + hostile simulated review | done (real review still open) |
| C — S1 networked gate | Rust daemon + UDP/TCP loopback campaign + test + tc/netem recipe | done (loopback); real-net s2 = user |
| D — gate verification | Latency benchmark + 2M-case deterministic fuzz + composition lemma | done (C37) |

## Track A — the number that matters

Locked protocol (`docs/transfer_v2_protocol.md`) written **before**
any 2018 access; thresholds frozen on 2017 dev only; selection rule
(mean FPR ≤ 0.10 → max mean ADR, nanmean over defined folds) chose
`T4_rf_quantile_v2`. One execution of `eval2018` on
Wednesday-21-02-2018 (1,048,575 valid rows, sha256 a5f4a1c2…):

| | FPR | ADR | AUC |
|---|---|---|---|
| **T4 (selected), frozen thr 0.296844** | **0.000094** | **0.000000** | 0.8438 |
| T3_rf_v2, thr 0.287721 | 0.000867 | 0.000000 | 0.8151 |
| T1_logistic_raw, thr 0.056256 | 0.000061 | 0.000097 | 0.0729 |
| T2_logistic_v2, thr 0.266331 | 0.000019 | 0.000000 | 0.0291 |

**Success bar (ADR ≥ 0.50 @ FPR ≤ 0.10): NOT MET.**
`promotion: not_performed` — negative-transfer record extended (C38).
Reading: ranking signal survives (RF AUC ≈ 0.82–0.84) but **no
threshold frozen on 2017 transfers** to 2018; recalibrating on 2018 was
forbidden by protocol and was not done. This is the pre-registration
working as designed: a negative result, measured once, reported for
all four candidates (`results/transfer_v2_2018.{json,md}`).

## Other headline results (unchanged from v0.6.3 unless noted)

- **Locked holdout:** ADR 0.8877 / FPR 0.2185 (raw threshold);
  threshold control ADR 0.7888 / FPR 0.0282 (signed, C28); conformal
  FPR 0.0108 / ADR 0.0721 (in-domain-only approval, I-015 §5).
- **RF in-domain (signed C36):** thr 0.24836, ADR 0.99429
  [0.99399, 0.99457], FPR 0.00514 [0.00489, 0.00541], ECE 0.0198.
  Transfer: unclaimed → now directly tested and failed (Track A).
- **Third-party-style audit (C25):** 197 features, zero training —
  raw detector does not survive the feature-space change.
- **Certified bounds (C22/C23):** certified ADR lower 0.8877 → 0 over
  ε ∈ [0,8] SD; monotone, honest, machine-checked.
- **Cross-day collapse (C31):** frozen Wednesday → Thursday FPR
  0.0282 / ADR ≈ 0 — consistent with Track A's 2018 outcome.
- **Drift (I-024, open):** all-row KS worst 0.2404 FAIL (measurement
  baseline mismatch, thresholds unchanged); benign-referenced ≤ 0.063.
- **Gate FSM:** exhaustive model check P1–P7, 0 violations.
- **S1 loopback (Track C):** all valids accepted, all 8 attack classes
  rejected, Python↔Rust verdict match; p50 0.043 ms / p99 0.824 ms.
- **Gate latency (Track D):** authorize path p50 ≈ 21 µs (n=100,000)
  vs 250 ms freshness budget; state persistence is a real file write.
- **Gate fuzz (Track D):** 2,000,000 deterministic mutation cases
  (byte + structured, seed 20261206) — **0 panics, fail-closed holds**
  (NOT cargo-fuzz/libFuzzer; deterministic by design).
- **Composition lemma (C37):** gated accept set ⊆ ungated accept set
  ⇒ FPR cannot increase, for any detector; liveness explicitly not
  implied and measured separately (C30/C32).
- **Evidence discipline:** claims **C1–C38**, every number mapped to a
  result JSON with a limitation row; `not_performed` / `SIMULATED`
  strings used wherever promotion or reality would otherwise be
  implied.

## Verification status (measured, v0.7.0)

- pytest **263 passed**; cargo test **17 passed**; ruff **clean**;
  clippy **0 warnings**; fmt clean; coverage TOTAL **93%**
  (package code; tests/scripts omitted; detection 78–100%,
  control 79–100%, grid_sim 92–98%).
- Data: dev/holdout byte-pinned (9a42dc0e… / 7b2a15e2…); 2018 test
  file sha256 recorded in the result JSON.
- Release: `mbse_mas_grid_defender_20261206_v0.7.0.zip` +
  SHA256SUMS.txt (per-file) + STATUS.txt (measured at package time).

## Honest limits (read before citing anything)

1. Simulation-only: no electrical/HIL/field evidence (HIL external,
   standing); S1 is loopback on one host; tc/netem recipe unexecuted.
2. CICIDS-2017/2018 label noise and synthetic captures bound every
   detection number; single holdout day; single 2018 test day.
3. Transfer is **failed and recorded** (C38) — in-domain numbers
   (C36) are in-domain, full stop.
4. Threshold control trades ADR for FPR — a choice, not a free win;
   conformal collapses under shift (reported, not hidden).
5. No GitHub push/CI (sandbox has no remote), no independent
   reproducer, no external review — those are user-side items.
6. `docs/simulated_review.md` is a self-red-team, explicitly
   SIMULATED — never cite it as peer review.

## User-side action list (unchanged items in *italics*)

1. *GitHub push → CI badge* (repo ready; no remote from sandbox).
2. *Professor follow-up: send v0.7.0 link* (link-only, anyone-link).
3. *One independent reproducer* (fresh extract → `make all-checks` →
   `make demo` → `make bench` → `make fuzz` → `make s1`).
4. *Second machine for S1 real-network run:* `scripts/s2_netem.sh`
   (needs sudo + tc; two hosts; recipe in-file).
5. Optional: Zenodo DOI; fix I-024 drift mode before any ops cadence;
   consider real external review of `paper/manuscript.tex`.
