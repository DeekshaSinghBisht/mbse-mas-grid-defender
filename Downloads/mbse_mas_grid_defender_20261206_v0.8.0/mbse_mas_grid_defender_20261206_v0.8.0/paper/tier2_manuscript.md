# Layered Assurance for Closed-Loop Grid Control: Certified Bounds, Machine-Checked Gates, and Physics-Coupled Detection Under Attack

**Manuscript draft v0.1 — preprint stage. NOT peer reviewed. NOT independently validated.**
All numbers are reproducible from the artifact bundle (`results/`, `scripts/`,
`tests/`); every claim maps to the project claims register (`docs/claims.md`).
Datasets: CIC-IDS2017 and CSE-CIC-IDS2018 (public, documented provenance).
Simulation components (IEEE 33-bus, STATCOM-like device, control scenarios) are
labeled SIMULATED throughout; no real-grid or HIL measurements are claimed.

---

## Abstract

Cyber-physical control loops that act on sensed network measurements admit a
class of attacks in which consistent sensor manipulation turns directly into
wrong physical actions. We present a layered assurance stack for a
closed-loop distribution-grid control subsystem and evaluate each layer
exactly, under a locked protocol with no post-hoc tuning. (1) The deployed
six-feature logistic detector carries *exact* certified-robustness bounds,
reimplementation-verified to 3.33e-16, giving guaranteed attack-detection and
false-positive rates as functions of the measurement perturbation radius ε.
(2) The command gate — a ten-rule persist-before-accept protocol with HMAC
binding — is machine-checked by exhaustive enumeration over abstract message
classes (6,804 combinations, six stateful sequences, 40 journal replays):
zero violations of safety properties P1–P7. (3) A device-physics channel
(the STATCOM-like device's own Q–V droop telemetry) fuses with the
state-estimation χ² detector; we show it catches both the small-δ attacks
that silence the fixed-model χ² *and* a null-space (a = Hc) false-data
injection that evades a classic WLS state estimator *by construction*
(residual invariant to 5e-13): for every attack magnitude capable of causing
a false action (δ ≥ 0.0169 pu), at least one layer alarms, and the composed
gate admits **zero** false actions. A device-Q rescue channel then
restores fault liveness under *upward* sensor bias (rescue liveness
1.0000 at every bias, zero false rescues on healthy). (4) A
Byzantine-quorum design map gives
exact safety boundaries (isolated: f ≥ t; blending: f ≥ ⌊0.3127·t⌋+1, one
blending witness breaks t = 3), and a physics-gated witness — the I-020
mitigation — restores unconditional safety at the device operating point
(theorem + 294-cell simulation: worst false action 1.0000 → 0.0000, zero
liveness cost). (5) A split-conformal threshold (α = 0.01 → 0.777959)
carries a finite-sample false-positive guarantee; its locked-holdout
verification is reported honestly (FPR 0.0108, misses the 0.01 target).
(6) On real data we report both a strong in-benchmark result (CIC-IDS2017
holdout: ADR 0.8877 [0.8865, 0.8888], FPR 0.2185) *and* its collapse under
cross-dataset transfer to CSE-CIC-IDS2018 (ADR ≈ 0.0001 on 687,742 DDoS
flows, FPR 0.0282 on 6,077,131 benign flows) — a quantified
generalization boundary rather than a hidden one; the supervised
candidates (RF, MLP) fail to transfer as well (claim C33). Governance
decisions are recorded in signed memos with explicit re-entry
conditions: transfer promotion is rejected (C33), while an in-domain
remedy — a random forest trained and frozen on 2017 only, evaluated
under the I-019 §6a conditions — is approved and reproduces the
baseline exactly, with locked-holdout FPR 0.005140 / ADR 0.994290
(claim C36).

---

## 1. Introduction

Closed-loop control that reads sensed measurements and issues physical
commands is only as sound as the weakest path from sensor to actuator.
Attackers who can bias a measurement can, in principle, drive the loop
across a decision threshold and cause a wrong physical action — and the
classical detector for such attacks (state-estimation residual χ²) is
known to be evadable by construction when the attacker knows the network
model (null-space / a = Hc attacks).

This paper's stance is *layered assurance with exact evaluation*: every
layer is either formally/exactly characterized or evaluated under a
locked, reproducible protocol; every negative result is reported at the
same precision as positive ones. Our contributions are deliberately
partitioned so that each claim is either a theorem, an exhaustive
finite result, or a statistically bounded measurement — never an
extrapolation.

**Design question.** Can a control stack be composed so that (i) the
decision threshold is provably robust to bounded perturbations, (ii) the
command path cannot be bypassed even by malformed message sequences,
(iii) attacks that silence any single detector are caught by an
independent physical channel, and (iv) Byzantine participants cannot
force a false action under any quorum configuration — and can each of
these statements be *checked* rather than asserted?

## 2. System model

- **Plant (SIMULATED):** IEEE 33-bus distribution feeder (12.66 kV,
  10 MVA), BFS power-flow solver with frozen validated constants
  (V18 = 0.926895 pu healthy with the device at v_ref = 1.00 injecting
  q0 = 0.219 MVAr; 0.913096 without the device; medium-fault V18 =
  0.8935). A STATCOM-like device at bus 18 with Q–V droop
  (3 MVAr/pu, clip [0, 0.8]) provides *device-side* Q and v_ref
  telemetry assumed authenticated (trust assumption, §7).
- **Detector:** frozen six-feature logistic regression (flow duration,
  forward/backward packet counts, packets/s, packet length mean, SYN
  count), standardized with frozen means/scales; Youden threshold
  0.056477 fixed from development data; conformal candidate 0.777959
  registered separately.
- **Gate:** ten-rule command protocol (parse → type/sim-only → binding
  → envelope → freshness ±250 ms → session → sequence > last → HMAC →
  persist-before-accept) over a signed command channel.
- **Decision layer:** threshold rule V18 < 0.91 with dwell/cooldown
  (DecisionAgent, offline evaluation).
- **Witness/quorum layer:** n participants, t-threshold quorum over
  sorted readings with spread tolerance 0.01; Byzantine adversaries
  (isolated or blending strategies).
- **Fusion:** χ² state-estimate residual ⊕ device-physics residual
  (|Q − clip(3(v_ref − V_claimed))| > 0.02 MVAr), or/and/veto modes.

## 3. Contributions

### C1 — Exact certified robustness bounds for the deployed detector

For the frozen linear detector, the certified radius of each sample is
computed in closed form against the decision threshold; the
implementation is reimplementation-checked (max |Δ| = 3.33e-16).
Aggregate guarantees on the locked holdout (n = 547,557): Σ|w| = 4.4749;
at ε = 0 the empirical rates are themselves guaranteed (ADR ≥ 0.8877,
FPR ≤ 0.2185 for 229,917 guaranteed-benign samples); the bound decays
honestly with ε (ε = 0.1: ADR ≥ 0, FPR ≤ 0.2378; ε ≥ 1: FPR → 1.0).
Detected-sample radii: p05/p50/p95 = 0.012/0.204/1.835.
*Artifact:* `results/certified_robustness.{json,md}`.

### C2 — Machine-checked command gate

Exhaustive model checking over abstract message classes: 6,804
combinations + 6 stateful sequences + 40 journal replays (P6/P7) →
**0 violations**, properties P1–P7 clean (envelope, freshness, session,
sequence monotonicity, HMAC binding, persist-before-accept, rejection
completeness). Exhaustive over abstract classes, not raw bytes — stated
as scope, not overclaimed. *Artifact:* `results/gate_model_check.{json,md}`.

### C3 — Physics channel catches what χ² cannot (small-δ *and* null-space)

Fixed-model χ² is blind to constant bias below 5σ = 0.01 pu; the
false-action threshold is δ ≥ 0.0169 pu — an evasion window exists for
χ² alone. The device-physics channel closes it: residual = 3δ alarms for
δ ≥ 0.00667. We then implement the literature's null-space attack
(a = Hc against a linearized WLS state estimator with 97 measurements /
  65 states): the SE residual is invariant to floating point
(max |ΔT| ≤ 7.7e-13, projection defect 1.4e-14) — SE alarm rate stays at
chance (≈1%, χ²₀.₉₉ calibrated) for **every** δ — while for every
action-causing δ ≥ 0.0169 both the deployed fixed-χ² and the physics
channel alarm on 100% of trials, and the composed gate admits **zero**
false actions across the full sweep. The one honest counterpoint we
record: an *upward* bias during a fault hides the fault from threshold
control (liveness side) — closed by the device-Q rescue channel
(claim C32: Q-rescue liveness 1.0000 at every bias, zero false
rescues; device-trust residual I-021). *Artifacts:*
`results/fusion_experiment.{json,md}`, `results/fdia_nullspace.{json,md}`,
`results/liveness_rescue.{json,md}`.

### C4 — Byzantine quorum: exact boundaries, and the I-020 physics-gated witness

Noiseless theory + 200-cell Monte Carlo (4,000 trials/cell): isolated
adversary breaks safety iff f ≥ t; the blending adversary (v = 0.903096,
inside the spread tolerance) breaks safety iff f ≥ ⌊0.3127·t⌋+1 — a
single blending witness already defeats t = 3 (min-f for t=1..7:
isolated 1..7 vs blend 1,1,1,2,2,2,3). Shared bias defeats *any* quorum
(known residual). The I-020 mitigation gates each acting window by
device-droop consistency: at the device operating point the gate admits
only means ≥ 0.920228 while action requires mean < 0.91 — an **empty
intersection**, so false actions are impossible for any strategy, any
(n,t,f), any σ (theorem + 294-cell simulation: worst healthy false
action 1.0000 → **0.0000**; fault liveness unchanged: 0.2070 → 0.2070).
*Artifacts:* `results/byzantine_quorum.{json,md}`,
`results/quorum_physics_gate.{json,md}`.

### C5 — Split-conformal threshold with a finite-sample guarantee

Dev-only conformal calibration (α = 0.01 → 0.777959; α-sweep
reported) gives P(FPR ≤ α) under exchangeability. Locked-holdout
verification: FPR 0.0108 [0.0104, 0.0112] — *misses* the 0.01 target
(meets=False), ADR 0.0721, 389 false alerts/h; drift KS D = 0.026 noted.
The number is registered as a governance candidate, not promoted.
*Artifact:* `results/conformal_threshold.{json,md}`,
`docs/governance_memo_i015.md`.

### C6 — Two-benchmark real-data evaluation, including transfer failure

CIC-IDS2017 (provenance-documented, SHA-verified source files): dev
1,552,414 / locked holdout 547,557 rows; frozen model ADR 0.8877
[0.8865, 0.8888], FPR 0.2185 [0.2171, 0.2199]; DDoS ADR 1.0
(n = 95,144); per-day FPR 0.2242–0.2732; calibration Brier 0.2862 /
ECE 0.3121; ambiguity bounds ADR [0.8292, 0.9354] (not
ambiguity-driven); supervised baselines (RF 0.9943/0.0051,
MLP 0.9775/0.0087) recorded as candidates, not promoted.
Cross-dataset transfer (CSE-CIC-IDS2018, 9 files / 7.08 M rows, public
AWS open-data provenance, Excel-truncation documented, PortScan absent):
FPR 0.0282 [0.0281, 0.0283] (n = 6,077,131) but **ADR 0.0001** on DDoS
(n = 687,742) and 0.0000 on Bot (n = 286,191) — the frozen detector does
*not* generalize across the CIC years; interestingly it fires on unseen
families (FTP-BruteForce 0.89, SlowHTTPTest 0.89) it was never trained
for. We report this as the generalization boundary of all in-benchmark
numbers. *Artifacts:* `results/cross_dataset_2018.{json,md}`.

### C7 — Governance as a deliverable

No candidate (threshold or model) has been promoted. Two one-page
decision memos record evidence, recommendation, and explicit re-entry
conditions (I-015 threshold, I-019 model slate) for human sign-off;
ISSUES.md carries the promote/not-promote annotations. Promotion is
treated as an act requiring signature, not a code change.

## 4. Threat model

- **Knowledge:** attacker knows the network model H, all σ, the
  detector parameters, and the gate protocol ( Kerckhoffs ).
- **Channels attacked:** voltage-sensor path (primary + reference —
  shared bias is possible and is the I-001 residual), command channel
  (HMAC-bound; malformed/unsigned/replayed commands rejected by the
  machine-checked gate), quorum participants (up to f Byzantine with
  isolated or blending strategies).
- **Out of scope (stated):** compromise of device-side Q/v_ref
  telemetry (I-021); physical compromise of the device; traffic-level
  evasion of the flow classifier (feature-space attacks beyond the
  certified ε); upward sensor bias during faults (liveness side —
  recorded as open).

## 5. Results summary (all locked, no tuning)

| Layer | Headline | Bound / CI |
|---|---|---|
| Certified (ε=0) | ADR ≥ 0.8877, FPR ≤ 0.2185 | exact, reimpl 3.33e-16 |
| Holdout 2017 | ADR 0.8877 / FPR 0.2185 | Wilson [0.8865,0.8888] / [0.2171,0.2199] |
| Transfer 2018 | FPR 0.0282, ADR(DdoS) 0.0001 | Wilson, n=6.08M / 687,742 |
| Transfer 2018 (RF/MLP slate) | RF ADR 0.0001 / FPR 0.0662; MLP ADR 0.0027 / FPR 0.0852 — no candidate transfers | Wilson; dev-only training, thresholds frozen pre-2018 |
| In-domain RF (I-019 §6a, C36) | holdout FPR 0.005140 / ADR 0.994290; threshold 0.248363 reproduces baseline exactly | Wilson [0.004885,0.005407] / [0.993992,0.994573]; ECE 0.0198 |
| Liveness rescue (device-Q) | threshold liveness 0.0000 at δ=0.040 → Q-rescue 1.0000 at every δ; healthy false rescue 0 | theorem + 4,000 trials/delta |
| Conformal α=0.01 | thr 0.777959; holdout FPR 0.0108 (miss) | finite-sample under exchangeability |
| Gate check | 0 violations / 6,844+ replays | exhaustive (abstract classes) |
| Null-space FDIA | SE evaded (ΔT ≤ 7.7e-13); gated false actions 0/δ | theorem + 1,600 trials |
| Quorum blend | breaks t=3 (min-f 1,1,1,2,2,2,3) | theory + 200 cells |
| Quorum + I-020 gate | worst false action 1.0 → 0.0; liveness 0.2070 → 0.2070 | theorem + 294 cells |
| Fusion bias (δ=−0.02) | 5 false → 0 false, 0 blocked-useful (or-mode) | 6 scenarios |

## 6. Related work

Positioning table and per-axis comparison (including the QuanFraud
line of work, whose reported QSVC balanced accuracy 42.1% is below
chance on its own split) live in `docs/related_work.md`. Briefly:
FDIA null-space attacks (state-estimation literature) are *adopted as
the adversary* here and shown evadable-then-caught by the physics
channel; conformal prediction supplies the threshold guarantee;
Byzantine quorum theory supplies the f≥t boundary; the novelty claim is
the *composition* — certified detector bounds + machine-checked gate +
physics-coupled fusion + quorum witness gating — evaluated under one
locked protocol with a published negative transfer result.

## 7. Limitations (condensed; full list in `docs/limitations.md`)

1. Physics, device, scenarios are SIMULATED on one topology (IEEE 33);
   no HIL, no real-grid measurements (HIL plan external).
2. Both benchmarks are CIC-family; cross-dataset transfer *failed*
   (ADR ≈ 0) — in-benchmark numbers must not be read as deployment
   performance; 2018 files are Excel-truncated and PortScan is absent.
   Even within 2017, all-row feature KS between dev and holdout reaches
   D = 0.24 (benign-only D = 0.026) because attack mix differs; the
   drift monitor's benign-referenced thresholds vs all-row statistic
   are an open calibration item (I-024).
3. Device Q/v_ref authentication is assumed; shared sensor bias
   (I-001) defeats cross-sensor agreement (the physics-gated quorum
   defeats it under the margin theorem — claim C30); upward-bias
   liveness is rescued by the device-Q channel (C32) and inherits its
   device-trust assumption.
4. Conformal candidate misses its 0.01 target on holdout (drift).
5. Default FPR of the governed model remains 0.2185 (ops decision
   pending, ADR≈0.07 candidate registered); the signed in-domain RF
   remedy (C36) reaches FPR 0.0051 but does not change the transfer
   boundary — retraining for transfer stays commissioned (I-015 §5b).
6. No peer review, no independent validation; I-015/I-019 are signed
   by the project owner (2026-12-05), but external validation and the
   operational monitoring record are still outstanding.

## 8. Reproducibility

- `make all-checks` → fmt + clippy + ruff + pytest (262 Python) +
  `cargo test` (20) green; `make demo` runs gate + suite + simulation
  end-to-end; `make setup` builds a pinned venv (incl. Hypothesis).
- Every script runs bare (defaults) and writes under `results/repro/`
  unless asked; volatile fields (wall time, timestamps, paths) are
  stripped from evidence writers and `scripts/diff_results.py`
  normalises old-vs-new JSON for comparison.
- Releases ship generated `STATUS.txt` (measured counts) and
  `SHA256SUMS.txt` (verified with `sha256sum -c` at package time and
  again from a fresh extract); `scripts/package_project.sh` builds the
  zip and regenerates both.
- Property-based tests (Hypothesis, five gate invariants) and a
  longer/noisier simulation test accompany the example-based suite.
- All evaluation scripts take `--seed` (20261204/20261205) and write
  JSON+MD with embedded protocol, provenance (SHA-256/S3 ETag), and
  `promotion: not_performed` where applicable.
- Frozen model weights, means/scales, thresholds ship in
  `results/frozen_models/` (logistic + RF sidecar); data manifests in
  `data/real/` (byte-rebuildable from raw day CSVs via
  `scripts/prepare_real_dataset.py`, hashes pinned).
- One-command release build (`cargo build --release --locked`,
  `scripts/package_project.sh`); CI workflow is published but not yet
  executed on a remote (no repository hosting) — stated honestly
  rather than badged.

## 9. Conclusion

Layered, exactly-evaluated assurance changes what we can honestly claim:
each layer's guarantee is a theorem, an exhaustive finite check, or a
confidence-bounded measurement — and the stack's residual weaknesses
(shared bias, liveness-side bias, transfer failure, ops-pending FPR)
are recorded as first-class results rather than footnotes. The next
empirical steps are external by construction: HIL validation,
independent reproduction, and governance sign-off.

---

*Claims register:* docs/claims_and_evidence.md (C23–C36). *Decision memos:*
docs/governance_memo_i015.md, docs/governance_memo_i019.md.
*Status:* draft for internal review; venue selection deferred;
submission would require the external items above.
