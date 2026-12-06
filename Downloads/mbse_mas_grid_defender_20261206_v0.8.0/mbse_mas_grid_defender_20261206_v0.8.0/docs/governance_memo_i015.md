# Governance Memo — I-015: Deployment Threshold Decision

**Date:** 2026-12-05 · **Status:** DECISION RECORDED (issue remains open) ·
**Decision type:** threshold promotion (governance act, not a script output) ·
**Evidence base:** `results/conformal_threshold.{json,md}`,
`results/real_holdout_report.{json,md}`, `results/perday_drift_report.{json,md}`,
`results/calibration_report.{json,md}`, `results/baseline_comparison.{json,md}`

## 1. Question

The frozen Youden threshold (0.056477) yields holdout FPR 0.2185 —
~7,881 false alerts/h on the documented 8.0 h window (I-015). Tier-2 #7
produced a principled alternative. Should any threshold be **promoted**
to the governed deployment default?

## 2. Evidence

| Candidate | Threshold | Holdout FPR (95% CI) | Holdout ADR (95% CI) | False alerts/h | Selection basis |
|---|---|---|---|---|---|
| Frozen Youden (current governed reference) | 0.056477 | 0.2185 [0.2171, 0.2199] | 0.8877 [0.8865, 0.8888] | 7,881 | dev-only Youden, frozen pre-holdout |
| **Conformal α = 0.01 (candidate)** | **0.777959** | **0.0108 [0.0104, 0.0112]** — `meets=False` vs α=0.01 | **0.0721 [0.0711, 0.0731]** | **389** | dev-benign order statistic only; finite-sample guarantee ≤ α under exchangeability |

Supporting facts:
- The conformal guarantee is exact under exchangeability; measured
  benign drift (dev vs holdout KS D = 0.026) sits under the guarantee's
  assumption, and the empirical holdout FPR (0.0108) lands marginally
  above α — honestly reported, consistent with drift (Tier-2 #7).
- ADR at 1 % FPR is 0.0721: the frozen model's ROC (report-only table)
  cannot deliver low FPR *and* useful detection simultaneously — this is
  a model limitation (I-019), not a threshold-selection failure.
- Cost-curve thresholds (dev-selected, report-only) show the same wall:
  FPR ≤ 0.03 requires ADR ≤ ~0.36.

## 3. Options considered

1. **Promote conformal 0.777959** as default. → Rejected: ADR 0.0721
   makes the detector operationally near-useless; empirical FPR missed α;
   single-benchmark evidence.
2. **Promote a cost-curve threshold** (e.g. fp_weight=2 → FPR 0.0264,
   ADR 0.3540). → Rejected: same single-benchmark problem; weights are
   arbitrary without an operational cost model.
3. **Keep frozen Youden; register the conformal threshold as the
   low-FPR candidate** with explicit re-entry conditions. → **ADOPTED.**

## 4. Decision

**No promotion.** The frozen Youden threshold (0.056477) remains the
governed reference for continuity of all published numbers. The
conformal threshold **0.777959 (α = 0.01)** is entered in the candidate
register as the *principled low-FPR operating point*, with re-entry
conditions:

1. Replication on a second benchmark (I-016) — candidate must hold its
   FPR guarantee (or its drift-adjusted bound) out of capture.
2. A documented drift-monitoring plan (benign-score KS with action
   thresholds) accompanies any deployment.
3. An operational accept/reject of ADR ≈ 0.07 at 1 % FPR — almost
   certainly a reject for detection duty; the candidate is then re-fit
   after any model change (I-019).
4. If the underlying model is ever replaced (I-019), the conformal
   procedure — not the number — is re-run on dev only.

I-015 **remains open**: the default's FPR is still 0.2185. This memo
converts "no reviewed threshold exists" into "a reviewed decision not to
promote exists, with conditions."

## 4a. Addendum — re-entry condition 2 executed (2026-12-05)

**Drift-monitoring plan + tool delivered** (claim C34):
`docs/drift_monitoring_plan.md` (cadence, actions, ownership, the
"two WARNs or one FAIL without re-approval voids quoting any rate"
rule) and `scripts/monitor_drift.py` (per-feature + score KS,
OK/WARN/FAIL at D 0.05/0.10, CI-friendly exit codes, smoke-checked
dev↔holdout). Condition 2 is SATISFIED as tooling+plan; running it in
production remains an ops action (owner checklist §1/§5). Conditions
1 (second benchmark — executed, C28), 3 (ops accept/reject of the
ADR≈0.07 candidate — OWNER), 4 (re-run procedure on model change —
documented in `docs/model_card.md` §7) — status: only the ops call
and signature remain external.

## 5. Owner decision block — RECOMMENDED, PENDING SIGNATURE (recorded 2026-12-05)

**Agent recommendation (for owner approval): (a)+(b) combined.**

| # | decision item | recommended choice | date |
|---|---|---|---|
| 1 | Default operating point | **(a) KEEP frozen Youden 0.056477** as the governed default for all benchmark reporting (continuity with every published number: ADR 0.8877 / FPR 0.2185) | 2026-12-05 |
| 2 | Low-FPR mode | **(b) REGISTER conformal 0.777959** as the low-FPR operating mode — verification FPR 0.0108 [0.0104, 0.0112], ADR 0.0721, 389 false alerts/h vs 7,881/h — usable only under `docs/model_card.md` §7 + active drift monitor; re-entry status: cond 1 executed (C28), cond 2 executed (C34), cond 3 = this decision, cond 4 documented (model card §7) | 2026-12-05 |
| 3 | Promote/reject a new model | **REJECT — nothing is promoted by this memo**; the governed model stands | 2026-12-05 |

**Operations threshold call (product decision), same record:**

1. **Now** (research prototype, no production deployment): default
   reporting stays (a); mode (b) registered, not activated.
2. **Activation trigger:** owner signature on this block, in an ops
   context with an alert budget (choose 7,881/h vs 389/h load).
3. **Commission retraining:** ACCEPTED as the backlog fix for the
   FPR/ADR tension — path via I-019 conditions; claim C35
   (in-domain/pooled direction) is the registered lead. Not a code
   change; not performed here.

**Honest caveat:** neither point is a deployment-grade DDoS detector
(ADR 0.8877 at FPR 0.2185; ADR 0.0721 at FPR 0.0108). This memo
records operating-point governance, not fitness for service.

Signature (project owner): **APPROVED — project owner, recorded via
session directive, 2026-12-05** (approval of this decision block as
written)

Status: **SIGNED 2026-12-05.** Decision in force: (a) frozen Youden
kept as default; (b) conformal 0.777959 REGISTERED as low-FPR mode
(activation per §5 trigger); retraining commissioned as backlog fix.
I-015 stays OPEN — default FPR 0.2185 unresolved until retraining
lands.

## 6. Sign-off (original)

Drafted by the project agent from recorded results; **requires human
reviewer signature before any operational use.** No code, data, or
frozen artifact was modified by this memo.

## 5b. Addendum — second in-domain remedy: RF approved (2026-12-05)

The default-FPR problem (0.2185) now has TWO governed remedies:

1. **Low-FPR mode** — conformal 0.777959 (FPR 0.0108, ADR 0.0721),
   registered in §5 (alert-budget-critical contexts, certified
   reference);
2. **RF in-domain operating model** — FPR 0.005140 / ADR 0.994290,
   approved the same date via the I-019 §6a amendment (CIC-IDS2017
   in-domain only, where ADR matters).

Preference: RF for in-domain alerting; conformal mode when the alert
budget is the binding constraint on the certified reference; frozen
Youden stays the reporting default for published continuity.
Retraining a transfer-capable model remains commissioned backlog —
I-015 stays OPEN until that lands (or the owner retires the issue).
