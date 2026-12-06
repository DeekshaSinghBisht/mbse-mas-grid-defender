# Limitations and Known Issues

Honest inventory of what is missing, unverified, or known to fail. Nothing in
this file has been "fixed by documentation" — these are real gaps.

## 1. Scope limitations (by design)

1. **Simulation only.** No physical equipment, no HIL, no pilot. Simulated
   acks are never physical proof (enforced in code + docs).
2. **No independent validation, manufacturer calibration, engineering
   approval, standards compliance, or HIL testing** — none performed, none
   claimed (see `safety_case.md` §4).
3. **Hand-built scenarios.** 18 scenarios (15 in the frozen v0.2
   battery) are demonstrations, not a
   population sample. Repeated-trial CIs now quantify *simulation*
   variability under measurement noise (20 trials/cell, σ=0.005); they
   still do not license population-level or field inference.
4. **Fictional device parameters** (`config/hypothetical_statcom.json`);
   idealized, unreviewed relay model.
5. **Test HMAC key is public** in source; no key provisioning/rotation
   design exists.

## 2. Known behavioral limitations (measured in results)

| ID | Limitation | Evidence |
|---|---|---|
| L1 | Shared bias across ALL three readings defeats corroboration AND the χ² FDIA check → false actions | `all_three_shared_bias` (witness 4 false) |
| L2 | Cyber-alert fail-safety costs availability: gated variants take no useful action during alerts → higher deficit (0.5785 vs 0.4797 pu·s on fault_with_cyber_alert) | comparison JSON |
| L3 | Missing/stale/bad witness → 3-reading controllers block 8 useful actions during faults (degrade to ~protection-only) | comparison + common-bias JSON |
| L4 | Actuator failure → repeated ack rejections; journal enters FAILED/OUTCOME_UNKNOWN; requires explicit `reconcile()`; no automatic retry policy | `actuator_failure` rows (`journal_failures=9`) |
| L5 | Nadir identical across variants (fault precedes device delay) — benefit shows in deficit only | comparison table |
| L6 | Relay trips at 0.87 pu can preempt STATCOM support in severe faults (trip ≈ 3.5 s); no coordination tuning performed | severe/protection-failure runs |
| L7 | comms_outage: primary/reference readings stale → perception blocks; actions occur outside outage windows only | comparison JSON |
| L8 | Slow sampling reduces/dispatches fewer actions (4 vs 5) with worse deficit (0.5313 vs 0.4797) | comparison JSON |

### L3 detail — stale-witness trade-off (review item, 2026-12-05)

`stale_witness` scenario (`results/controller_comparison.json`):

| variant | deficit (pu·s) | actions | blocked | false |
|---|---:|---:|---:|---:|
| protection_only (do nothing) | 0.5785 | 0 | 0 | 0 |
| local / corroborated / rust_gated | **0.4797** | 5 | 0 | 0 |
| witness / rust_gated_witness | 0.5521 | 1 | 8 | 0 |

Reading: when the witness is STALE-but-benign, witness-mediated gating is
conservative — it blocks 8 useful actions and lands between doing nothing
and acting locally. The gate cannot distinguish stale-benign from
stale-adversarial values, so it fails toward safety (false actions are 0
in every variant).

**Preference guidance:**
- **Prefer local / rust_gated** when witness freshness is assured
  upstream (age/heartbeat checks): best deficit, same zero-false-action
  safety on this scenario.
- **Prefer witness / rust_gated_witness** when the witness value may be
  adversarially stale (the I-020 blending case): gating is what keeps
  false actions at 0 under attack; the deficit cost is the price of that
  safety.
- The current gate has **no witness-age check** → a freshness-aware
  fallback (drop stale witness → degrade to local readings) is
  registered as ISSUES I-022 (future work, not implemented).

## 3. Engineering limitations (implementation)

- Quasi-steady power flow per step: no electromagnetic transients, no
  frequency dynamics, no unbalanced 3-phase modeling.
- Single STATCOM at bus 18; no DG/DER, no storage, no demand response.
- Journal = local SQLite: **no** rollback resistance, power-loss atomicity,
  multi-host fencing, or exactly-once physical guarantees (stated in the
  status tool disclaimer).
- Gate sequence state = local JSON file: same caveats; corrupt → fail-closed
  (tested), but an attacker with file write access can reset replay
  protection (A4 in threat model).
- Rust gate invoked as a subprocess per command (~ms overhead); timeout
  15 s → fail-closed. No persistent gate daemon, no IPC hardening.
- Clock: simulation time only; real clock-sync attack surface unmodeled.
- No automatic restoration policy for tripped load (explicitly out of scope).
- Debug (`-O`) Rust build used for measurements; release build not benchmarked.
- Python pure-stdlib crypto (HMAC-SHA256); no constant-time guarantees
  asserted (HMAC comparison uses `hmac.compare_digest`).

## 3a. Known limitations of the real-data evaluation (added 2026-12-04)

- **FPR 0.2185 at the frozen Youden threshold** (recall-tilted): false
  alerts ≈ 7,881/h on the documented 8 h window — unacceptable for
  deployment; the threshold is FROZEN and was not retuned on holdout
  (protocol). A deployment threshold decision is future, reviewed work.
- **One benchmark, one holdout environment** (friday); no cross-dataset or
  cross-network claim.
- **31,999 exact feature-vector coincidences** across dev/holdout (audit
  finding): identical 6-feature vectors recur across days; record ids and
  environments remain disjoint, but feature-level separation is imperfect
  by nature of quantized flow statistics.
- **No per-flow onset times** (export timestamps lack hour component and
  are not time-ordered) → detection-delay metrics are null, not guessed.
- **Labels are schedule-derived** (dataset authors), not production ground
  truth; "- Attempted" variants counted as attacks (mapping recorded).

### Tier-1 analysis limitations (added 2026-12-04)

- **monday–thursday metrics are in-sample** (the model was trained on the
  dev split); only friday is out-of-sample. Per-day dev numbers exist to
  expose drift, not as performance claims.
- **The frozen linear model underperforms supervised baselines on the same
  split** (RF: ADR 0.9943 / FPR 0.0051 vs 0.8877 / 0.2185): comparisons
  are post-hoc, dev-thresholded, and nothing was promoted (I-019). The
  frozen model remains the governed reference.
- **Calibration degrades sharply out-of-sample** (ECE 0.054 in-sample →
  0.312 holdout; AUC 0.929 → 0.861): probabilities from this model must
  not be read as calibrated risks on unseen data without recalibration
  (reviewed future work).
- **Ambiguity bounds are worst/best-case sensitivity, not corrections**:
  the adversary may flip labels of ALL ambiguous rows; bounds do not
  assert that any recorded label is wrong, and agreeing-label feature
  coincidences are excluded from the ambiguity set by definition.

## 3b. Tier-2 limitations (added 2026-12-05)

1. **Certified radii are small** (#5): certified ADR collapses at
   ε = 0.1 sd (detected-attack radius p05 = 0.012 sd). Exact bounds
   quantify weak worst-case robustness — this is a measurement, not a
   guarantee of useful attack tolerance. ℓ∞ feature-space only: upstream
   feature extraction, packet forgery, and model replacement are out of
   scope.
2. **Conformal guarantee is marginal off-distribution** (#7): the
   finite-sample bound assumes dev/holdout exchangeability; measured
   benign drift (KS D = 0.026) accompanies holdout FPR 0.0108 vs
   α = 0.01 (meets=False, Wilson95 [0.0104, 0.0112]). ADR at 1% FPR is
   only 0.0721 — the frozen model's ROC makes a 1% FPR threshold
   operationally weak; the honest tradeoff is now explicit.
3. **Fusion trust assumptions** (#6): the physics channel assumes
   device-side Q and v_ref telemetry is authenticated and outside the
   compromised sensor path; an attacker compromising device telemetry
   defeats it. The χ² channel must account for the device's Q injection
   (I-021) or it false-alarms. Control-irrelevant stealth bias
   (δ ∈ (−0.01, 0)) evades both channels — but cannot cause a false
   action (threshold margin 0.0169). Gating results are an offline
   replay of the real DecisionAgent, not an embedded controller run.
4. **Model check scope** (#8): exhaustive over 6,804 abstract input
   classes, not all byte strings or all keys; public test key; no
   power-loss fault injection beyond the single injected persistence
   failure.
5. **Quorum result is simulation-only** (#9): the value-blending
   adversary (I-020) breaks classical f ≥ t boundaries; shared/common
   bias still defeats quorum entirely (I-001 residual scope); Gaussian
   honest noise, coordinated single-value Byzantine model.

## 3c. Cross-dataset + adversary-upgrade limitations (added 2026-12-05)

1. **Cross-dataset transfer failed (claim C28):** the frozen model's
   ADR on CSE-CIC-IDS2018 DDoS is 0.0001 — every in-benchmark number
   (Tier-1, certified bounds, conformal) is benchmark-specific and must
   not be quoted as deployment performance. PortScan could not be
   evaluated (absent from the truncated files); 7/9 files stop at
   Excel's 1,048,575-row cap (full-day coverage not claimed).
2. **Liveness-side sensor bias — RESCUED, assumption shifted (claims
   C29/C32):** an UPWARD V18 bias during a fault still blinds
   threshold control, but the device-Q rescue channel (pre-fixed
   0.27 MVAr threshold, honest device telemetry) restores liveness
   1.0000 at every bias with zero false rescues. Residual: the rescue
   trusts device Q/v_ref (I-021) — a compromised DEVICE defeats it.
3. **Physics-gated quorum needs a margin (claim C30):** the gate's
   impossibility theorem requires V_true − 0.02/3 > threshold
   (margin 0.0102 pu at the settled operating point); under large load
   shifts the margin must be re-verified (monitoring requirement).
   Shared bias (I-001 residual at quorum level) is also defeated by
   the gate under the same theorem (swept b ∈ {0.010…0.030}, gated
   false action 0.0000); the BARE quorum without the device channel
   remains defeated by shared bias (C27).
4. **SE model in the FDIA experiment is linearized** (the literature's
   y = Hx + e); nonlinear re-estimation residuals are not characterized.

## 4. Evidence limitations

1. **ToN-IoT historical result: RETIRED / UNVERIFIABLE.** Original data,
   labels, onset times, and analysis provenance unavailable; no number from
   that work is reproduced or endorsed.
2. **LOIC: TOOLING + DOCS ONLY.** Feature extraction and detector pipeline
   exist and are tested; NO completed LOIC analysis, capture, or performance
   claim is made.
3. **Synthetic fixtures** validate tooling only; ADR/FPR on them carry zero
   probative value about real detection.
4. **Real dataset now evaluated, with caveats:** CIC-IDS2017 locked
   holdout executed (ADR 0.8877, FPR 0.2185, DDoS ADR 1.0) — one
   benchmark only, testbed-scheduled labels, linear model, no
   cross-dataset generalization claim. Raw data is NOT bundled
   (regulated); a second benchmark is still missing.
5. **Prior prototype numbers** (e.g. deficit 0.11188659 / 0.10370434, nadir
   0.87317118) are CONTEXT ONLY — not reproduced by this build; current
   regenerated numbers differ (see results.md).
6. **CI workflow** written but not executed on GitHub (local equivalents run
   here: fmt, clippy, cargo test, pytest).
7. **Private curator tooling** (`curator_private_input.py`, private-network
   inputs) excluded from this release — the private path cannot be exercised
   end-to-end from this repository alone.

## 5. Missing items requiring external parties

See `claims_and_evidence.md` §3 for the full table. Headline: real dataset,
label provenance, reviewed protection settings, vendor device data, HIL
campaign, independent review, key management, freeze-manifest custody.

## 6. Issue register

Open issues are tracked in `ISSUES.md` at the repository root (numbered,
with severity and what a fix would require).
