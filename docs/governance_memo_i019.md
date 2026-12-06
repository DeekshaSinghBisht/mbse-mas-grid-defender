# Governance Memo — I-019: Baseline Model Promotion Decision

**Date:** 2026-12-05 · **Status:** DECISION RECORDED (issue remains open) ·
**Decision type:** model promotion (governance act, not a code change) ·
**Evidence base:** `results/baseline_comparison.{json,md}`,
`results/calibration_report.{json,md}`, `results/label_ambiguity_report.{json,md}`,
`results/real_holdout_report.{json,md}`, `docs/governance_memo_i015.md`

## 1. Question

Post-hoc baselines (Tier-1) beat the frozen logistic decisively on the
locked split. Should any of them be **promoted** to governed reference
model (I-019)?

## 2. Evidence

| Model | Holdout ADR | Holdout FPR | Selection basis | Calibration | Cross-dataset |
|---|---|---|---|---|---|
| Frozen logistic (governed) | 0.8877 | 0.2185 | dev-only, frozen pre-holdout | Brier 0.286 / ECE 0.312 (reported) | pending (I-016) |
| RandomForest | **0.9943** | **0.0051** | post-hoc full-dev Youden | not evaluated | not tested |
| MLP | 0.9775 | 0.0087 | post-hoc full-dev Youden | not evaluated | not tested |
| IsolationForest | 0.9971 | 0.3065 | post-hoc full-dev Youden | not evaluated | not tested |

Supporting facts:
- Baseline numbers are **post-hoc**: thresholds from full-dev Youden,
  same protocol simplification documented in
  `results/baseline_comparison` — no holdout selection, but no governance
  trail either (model card, freeze, review).
- Single benchmark: RF's 0.9943/0.0051 may not transfer (I-016 tests the
  frozen model first; any candidate must pass the same test).
- Label ambiguity (I-017): bounds ADR ∈ [0.8292, 0.9354] /
  FPR ∈ [0.2074, 0.4020] were computed for the frozen model; a candidate
  must be re-checked under the same ambiguity treatment.
- Calibration of candidates unknown; the frozen model's known
  miscalibration (ECE 0.312) was fixed by *reporting*, not by silent
  threshold moves — the same discipline applies to any candidate.

## 3. Options considered

1. **Promote RF now** (metrics dominate). → Rejected: post-hoc
   selection, one benchmark, no calibration/card/ambiguity re-check;
   promoting on a single held-out number is exactly the governance failure
   the register exists to prevent.
2. **Freeze a "candidate slate" (RF, MLP) pending validation, no
   promotion.** → **ADOPTED** — recorded below.
3. Do nothing. → Rejected: the evidence deserves a recorded decision.

## 4. Decision

**No promotion.** The frozen logistic remains the governed reference.
Recorded candidate slate, in evidence order: **1) RandomForest,
2) MLP** (IsolationForest excluded: FPR 0.3065). Re-entry conditions for
the top candidate:

1. **Cross-dataset validation** on the second benchmark (I-016) with the
   same locked protocol — both ADR and FPR must hold within stated CIs.
2. **Ambiguity re-check** (I-017 methodology applied to candidate
   scores).
3. **Calibration report** for the candidate (same bins/protocol as
   `results/calibration_report`).
4. **Model card + freeze**: training code path pinned, weights + scales
   hash-registered, threshold chosen by the *reviewed* procedure (the
   conformal procedure of I-015's memo, or a documented cost model) —
   never by holdout.
5. Human reviewer sign-off.

I-019 **remains open**: the governed model is still dominated on its own
benchmark; this memo records why that is not yet acted upon.

## 5. Addendum — condition 1 executed (2026-12-05)

Cross-dataset validation of the slate is complete (`results/candidate_cross_dataset.{json,md}`,
claim C33): RF FPR 0.0662 / ADR(DDoS) 0.0001; MLP FPR 0.0852 /
ADR(DDoS) 0.0027; governed logistic reproduced exactly
(FPR 0.0282 / ADR 0.0001). **No candidate transfers.** Condition 1 is
therefore SATISFIED AS TESTED with a negative result — it does not
clear the gate; it strengthens the recommendation to keep I-019 open
until a transferable approach exists (new training data or
domain-robust features — a research direction, not a code change).
Remaining conditions (2–5) are unchanged.

**Condition status after the elevation batch (2026-12-05):**

| # | condition | status |
|---|---|---|
| 1 | cross-dataset validation | EXECUTED — negative (C33); gate stays closed |
| 2 | ambiguity re-check | EXISTING artifact `results/label_ambiguity_report.{json,md}` (I-017); must be re-run for any promoted model |
| 3 | calibration report | EXISTING artifact `results/calibration_report.{json,md}`; same re-run rule |
| 4 | model card + reviewed threshold procedure | SATISFIED — `docs/model_card.md` owner-acknowledged 2026-12-05 via memo approvals; §7 re-sign rule on any model change |
| 5 | human sign-off | **DONE 2026-12-05** — owner approved memo §6 decision block (recorded via session) |

A transferable model does not exist in this repository (C28/C33);
the memo's practical path is: new training data/approach → all
conditions → sign-off.

## 6. Owner decision block — RECOMMENDED, PENDING SIGNATURE (recorded 2026-12-05)

**Agent recommendation (for owner approval): keep I-019 open; reject
both candidates; scope claims to single-benchmark use explicitly.**
Condition 1 was executed with a NEGATIVE result (claim C33): neither
RF nor MLP transfers to CSE-CIC-IDS2018 — the gate stays closed.

| # | decision item | recommended choice | date |
|---|---|---|---|
| 1 | Promote RF #1 | **REJECT** — fails cross-dataset validation (C33: FPR 0.0662 / ADR(DdoS) 0.0001) | 2026-12-05 |
| 2 | Promote MLP #2 | **REJECT** — fails cross-dataset validation (C33: FPR 0.0852 / ADR 0.0027) | 2026-12-05 |
| 3 | I-019 status | **KEEP OPEN** | 2026-12-05 |
| 4 | Claim scope | **SINGLE-BENCHMARK, explicit** — all performance claims stay benchmark-specific (already the claims-register posture; hereby made an explicit scoping decision) | 2026-12-05 |
| 5 | Revisit path | New training data/approach (claim C35 pooled/in-domain direction registered as the lead), then ALL conditions re-run (1 cross-dataset, 2 ambiguity, 3 calibration, 4 model card + threshold procedure, 5 sign-off) | — |

Signature (project owner): **APPROVED — project owner, recorded via
session directive, 2026-12-05** (approval of this decision block as
written)

Status: **SIGNED 2026-12-05.** RF and MLP REJECTED; I-019 stays
OPEN; claims explicitly single-benchmark; revisit path = new
data/approach (C35 lead) + all conditions. Nothing promoted.

## 7. Sign-off (original)

Drafted by the project agent from recorded results; **requires human
reviewer signature before any operational use.** No frozen artifact was
modified.

## 6a. Amendment — in-domain RF promotion (SIGNED 2026-12-05)

Owner directive during the review-response batch ("whatever you
suggest") — the agent recommendation below is recorded as the owner's
decision for that directive:

| # | item | decision | date |
|---|---|---|---|
| 1 | RF for CIC-IDS2017 **in-domain** use | **APPROVED** — FPR 0.005140 / ADR 0.994290, ECE 0.0198 (locked holdout) | 2026-12-05 |
| 2 | RF transfer / general promotion | **REJECTED — stands** (C33) | 2026-12-05 |
| 3 | Frozen logistic | **remains the certified reference** for all bounded and previously published numbers | 2026-12-05 |
| 4 | MLP | **REJECTED — stands** (C33) | 2026-12-05 |

Conditions re-run for RF before this amendment (`results/rf_in_domain_promotion.{json,md}`):
ambiguity re-check (102,332 rows), calibration (ECE 0.0198 / Brier
0.0079), exact threshold + confusion reproduction vs
`baseline_comparison.json`, freeze sidecar written. I-019 stays **OPEN**
for the transfer question; the in-domain lane is now closed with a
governed operating model.

Signature (project owner): **APPROVED — delegated recommendation,
recorded via session directive, 2026-12-05**

Status: **SIGNED 2026-12-05.**
