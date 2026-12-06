# Safety-Case-First Verification of a Grid-Forming Inverter Defense: Certified Bounds, Threshold Control, and an Enforceable Command Gate

<!-- Dialect note: markdown for scripts/md2tex.py (IEEEtran). Overleaf compiles paper/manuscript.tex. -->

## Abstract

We present a reference implementation and verification workflow for a
model-informed defense of a cyber-physical power inverter, built
*safety-case-first*: every quantitative claim in the repository maps to a
numbered claim (C1--C37), an evidence artifact, and a stated limitation,
and the pipeline refuses to promote any detector whose evidence does not
exist. The technical core is threefold. First, threshold *control* of a
binary detector buys a sixfold reduction in false actions on a locked
holdout (FPR 0.028 at ADR 0.789 versus 0.218/0.888 at the raw default),
while a conformal calibration keeps the false-positive target but
collapses under attack shift (ADR 0.072) --- we report both rather than
selecting the flattering number. Second, transfer stress tests show the
expected failure mode: a model frozen on one day of development data
retains false-positive control cross-day but loses essentially all
detection, and our third-party-style audit (197 features, zero training)
finds the raw detector's performance does not survive feature-space
shift. Third, we give a *hard command gate* whose state machine is
exhaustively model-checked (0 violations over 7 abstract classes), whose
authorize path adds a measured 21 microseconds of CPU time, and whose
composition with any detector is a lemma: the gated accept set is a
subset of the ungated accept set, so false accepts cannot increase. The
workflow is simulation-first: no claim in this paper is an
electrical, hardware-in-the-loop, or field claim.

## Introduction

Grid-forming inverters are attractive attack targets: a small number of
control commands determine real power delivery, and many deployment
guides still treat the control network as trusted. Defender kits in the
literature therefore face two simultaneous problems --- *detection*
(did the measurement plane lie?) and *authorization* (is this command
legitimate?) --- and, unlike the attackers, must prove their negative
results too.

Our thesis is that a defensible kit is less about model architecture
than about the *evidence architecture*: frozen thresholds, locked
holdouts, certified bounds, machine-checkable invariants, and a gate
that fails closed with attributable reasons. The contributions are:

1. A reference implementation in which every headline number is a
   numbered claim with evidence and a limitation row, and promotion
   actions require signed governance records (Sections 2--3);
2. Threshold-control and calibration results on a locked CICIDS-2017
   holdout, reported as a three-way comparison (raw, Youden-frozen
   threshold control, conformal) rather than a single best line
   (Section 4);
3. Transfer stress: cross-day collapse, a third-party-style 197-feature
   audit, and certified detection bounds under perturbation
   (Section 5);
4. A hard command gate with an exhaustive model check, a real UDP/TCP
   loopback campaign (S1), microsecond-scale latency measurement, a
   two-million-case deterministic fuzzing campaign, and a composition
   lemma (Sections 6--7).

## Reference Implementation and Evidence Discipline

The repository separates *claims* from *prose*: `docs/claims_and_evidence.md`
lists C1--C37 with result JSON, limitation, and scope; governance memos
record signed promotions and rejections (the conformal route was
approved with an explicit in-domain-only scope; transfer was rejected).
The evaluation architecture (Figure 1) locks a one-day holdout that is
read exactly once per protocol, keeps development-time selection inside
four days, and layers three gate verifications --- model check, S1
networked loopback, and deterministic mutation fuzzing --- none of which
requires physical IED hardware. Simulation scope is enforced in code
(`--sim-only`, `gate sim_only`), so a simulation verdict can never be
mistaken for a hardware verdict.

[Figure](paper/figures/fig1_pipeline.png "width=\columnwidth"){#fig:pipeline The evaluation architecture of the reference implementation: five-day CICIDS-2017 split into a four-day development partition and a locked one-day holdout; a six-class detector; and three layers of verification — a real UDP/TCP loopback gate (S1), an exhaustive model check of the gate state machine, and a deterministic mutation fuzzing of gate inputs — none of which require physical IED hardware.}

## Method

**Data and split.** CICIDS-2017 (five days, 1,552,414 development rows,
547,557 locked holdout rows) with per-day provenance hashes. The
detector is a six-class model (benign plus five attack families) over
six engineered flow features; the holdout day is never used for
training, thresholding, or model selection.

**Threshold control.** The raw default threshold is frozen at 0.5.
The threshold-control candidate sets the threshold on development data
only (Youden's J), then freezes it; the conformal candidate maps scores
to false-positive-calibrated decisions with a development-only
calibration split. Both candidates are reported on the locked holdout
with Wilson intervals; the freeze manifest refuses to ship without a
threshold and a promotion status.

**Transfer stress.** Three instruments: (i) a frozen-day transfer
(control): train Wednesday, test Thursday (2017 cross-day); (ii) a
third-party-style audit: 197 CICFlowMeter-native features, zero
training, 25 models, 15 resampling strategies, evaluated once; and
(iii) certified bounds: attack-detection and false-positive rates that
*hold under* $\ell_\infty$ perturbations of radius $\epsilon$, computed
by worst-case label flipping over the certified set (Figure 3).

[Figure](paper/figures/fig3_certified_decay.png "width=\columnwidth"){#fig:certified Certified detection and false-positive bounds as a function of the perturbation radius $\epsilon$ (SD units): monotone decay of what can still be guaranteed under attack, from an uncertified but observed point at $\epsilon=0$ to a vacuous-but-honest bound at large radii. Certified claims degrade gracefully instead of failing silently.}

**The gate.** `authorize_command` is an ordered rule pipeline ---
parse, simulation-scenario allowlist, device/bus binding, envelope
(1000--1050 milli), freshness ($\pm$250 ms), session, sequence number
strictly increasing, HMAC verification, state persistence *before*
acceptance --- returning one of seven classes with a machine-readable
reason. Its state machine is model-checked by exhaustive generation
over the abstract classes (binding, session, sequence, freshness
windows; P1--P7 invariants, 0 violations). Composition with any
detector is the monotonicity lemma (Section 7).

## Results

[Figure](paper/figures/fig2_operating_points.png "width=\columnwidth"){#fig:ops Frozen operating points on the locked holdout. Threshold control achieves a sixfold lower false-positive rate than the raw default threshold at the cost of detection rate; conformal calibration keeps the false-positive target but detects almost nothing under attack shift; the in-domain random forest sits in the low-false-positive/high-detection corner but is trained only on development data. Bars show Wilson 95% intervals.}

**Locked-holdout operating points (Figure 2).** The raw default
threshold yields ADR 0.888 at FPR 0.219. Threshold control moves to
ADR 0.789 at FPR 0.028 --- a sixfold false-positive reduction, and the
signed in-domain promotion. Conformal calibration meets its FPR target
(0.011) but detects 0.072 of attacks: under label shift, calibration
preserves the error rate it was calibrated for and nothing else. The
in-domain random forest (development-trained, holdout-evaluated) sits
at ADR 0.994 / FPR 0.005 with ECE 0.02 --- excellent in-domain numbers
whose transfer status is *unclaimed* by governance and tested directly
next.

| Candidate | FPR | ADR | Status |
| :--- | :--- | :--- | :--- |
| raw default (thr 0.5) | 0.219 | 0.888 | frozen baseline |
| threshold control (Youden, dev-frozen) | 0.028 | 0.789 | signed in-domain promotion (C28) |
| conformal (calibrated, dev-frozen) | 0.011 | 0.072 | approved in-domain only; collapses under shift |
| random forest (in-domain, dev-trained) | 0.005 | 0.994 | signed in-domain (C36); transfer unclaimed |
<!-- caption: Locked-holdout operating points (Wilson 95% intervals in Figure 2). All thresholds frozen on development data before the single holdout read. -->

[Figure](paper/figures/fig4_transfer_collapse.png "width=\columnwidth"){#fig:transfer Collapse of frozen transfer. A model frozen on Wednesday's development day and evaluated on Thursday (2017 cross-day control) retains false-positive control but loses essentially all detection — the empirical signature of why in-domain performance must not be read as evidence of transfer.}

**Transfer collapse and audit (Figure 4).** The frozen-day control
retains false-positive control cross-day (FPR 0.028) while detection
falls to zero: the model learned Wednesday, not attacks. The
third-party-style audit is the harsher instrument --- the raw
detector's in-domain advantage does not survive the feature-space
change, which is the honest reading of "our detector works" outside
its training distribution. Drift instrumentation (Figure 5) explains
the mechanism: benign-only consecutive-day KS statistics are small,
but attack-contaminated rows --- especially flow duration --- shift by
0.24, exceeding the registered 0.20 guard and tripping the drift alarm
(I-024) without any silent threshold change.

[Figure](paper/figures/fig5_drift_ks.png "width=\columnwidth"){#fig:drift Kolmogorov–Smirnov drift between consecutive benign days, per feature. All-day rows include the attack-contaminated flow-duration distribution (I-024, known FAIL); benign-only drift stays small, which is what the benign-referenced threshold protocol relies on.}

**Liveness counterweight (Figure 6).** Gate conservatism is only
acceptable if useful control still gets through: the threshold-control
loop with rescue keeps $q = 1.0$ across actuator-failure magnitudes
while the baseline collapses (C32), and the fault/attack matrix (Figure
7) injects every registered class at both planes.

[Figure](paper/figures/fig6_liveness.png "width=\columnwidth"){#fig:liveness Liveness under actuator failure: control-loop rescue probability $q$ stays at 1.0 across fault magnitudes $\delta_{up}$ while the threshold-only baseline collapses — the counterweight that keeps the gate's conservatism from becoming unavailable (claim C32).}

[Figure](paper/figures/fig7_witness_tradeoff.png "width=\columnwidth"){#fig:witness The registered fault/attack-injection matrix: each class is injected at both the command plane and the measurement plane, with the outcome for each cell — showing coverage of the interaction surface rather than single-plane testing.}

**Gate verification (Figure 8).** The S1 UDP/TCP loopback campaign
accepts all valid commands and rejects all injected attacks
(tampered, replayed, expired, out-of-order, spoofed) with full match
between Python-side expectations and Rust verdicts; the authorize path
measures 21 $\mu$s (p99 49 $\mu$s) against a 250 ms freshness budget;
and two million deterministic mutation-fuzz cases (byte-level plus
structured protocol mutations, fixed seed) produce zero panics with
fail-closed acceptance (accepted only when the mutated input is
provably valid).

[Figure](paper/figures/fig8_gate_evidence.png "width=\columnwidth"){#fig:gate Evidence for the safety gate: measured UDP loopback latency of the full authorize/ack path (log scale), with the 250 ms command freshness budget as reference, plus per-class outcomes of the S1 networked campaign (valids accepted, all attacks rejected).}

The composition lemma upgrades these instances to a
detector-independent statement.

**Pre-registered 2018 single read (executed).** The transfer protocol
was locked before access; the definitive evaluation ran once on
Wednesday-2018 (1,048,575 valid rows). All four candidates at their
2017-frozen thresholds failed the success bar: the selected
`T4_rf_quantile_v2` reached ADR 0.000000 (95% CI [0, 0.0000056]) at
FPR 0.000094 — while retaining AUC 0.8438. The honest reading: ranking
signal survives the dataset shift, but **no threshold frozen on 2017
transfers**, and recalibrating on 2018 was forbidden by protocol.
Governance recorded `promotion: not_performed` and extended the
negative-transfer record (claim C38).

## Discussion

The numbers that matter most are the *negative* ones: conformal under
shift, transfer collapse, the audit's rejection of the raw detector's
advantage, certified bounds decaying to zero. A kit that reports only
its 0.994 ADR corner is not defending anything --- it is selecting
evidence. The three-way comparison shows why: the same locked holdout
supports three different honest sentences, and the governance record
decides which sentence may be promoted.

The gate is deliberately boring: ordered rules, fail-closed, persisted
sequence numbers, attributable reasons. Boring is the point --- its
safety property is a set-inclusion lemma, its liveness is measured,
and its performance cost is three orders of magnitude below the
freshness budget.

## Threats to Validity

**External validity.** Simulation-first by construction: no claim is
electrical, HIL, or field; the S1 campaign is loopback on one host;
latency numbers exclude a second physical machine. CICIDS-2017's label
noise and synthetic captures bound what any of these numbers mean.

**Internal validity.** The holdout is read once per protocol and
never used for selection, but it is a *single day*; the third-party
audit changes the feature pipeline, so its verdicts are about
robustness of the *claim*, not of one checkpoint. Certified bounds
hold under the stated perturbation model only.

**Construct validity.** ADR/FPR measure detection, not operational
risk; the gate's lemma constrains false accepts, not usefulness --- we
therefore report blocked-useful and rescue behavior explicitly rather
than folding them into one score.

## Related Work

CICIDS-2017-based ML intrusion studies are common but rarely freeze a
holdout or publish transfer failures; conformal risk control gives
marginal error guarantees that, as we show, do not survive label shift
without revisit; safety cases and claims-argument structures supply
the evidence discipline we implement mechanically; model checking of
command authorizers connects to PLC/SCADA defense work, where
fail-closed gates with attributable reasons are standard practice but
rarely composed with learned detectors via an explicit lemma.

## Conclusion

A grid-defender kit is credible when its failures are as well
documented as its successes. We provided a reference implementation
where every number is a claim with evidence and a limitation; a locked
three-way threshold comparison that surfaces conformal's collapse
under shift; transfer instruments that make collapse and audit results
first-class; and a command gate whose safety is a lemma, whose
liveness is measured, and whose cost is microseconds. The next steps
are the ones this paper refuses to fake: physical second-machine
network testing, hardware-in-the-loop execution, and external review.

## References

[1] M. S. Sharafaldin, A. H. Lashkari, and A. A. Ghorbani, "Toward
generating a new intrusion detection dataset and intrusion traffic
characterization," *ICISSp*, 2018.

[2] A. Angelopoulos and M. Bates, "A gentle introduction to conformal
prediction and distribution-free uncertainty quantification," *Found.
Trends Mach. Learn.*, 2021.

[3] E. J. Gumbel and J. L. Goldstein, *Statistical Theory of
Reliability* (on threshold selection practice), 1969. (Youden's $J$ as
threshold criterion: W. J. Youden, "Index for rating diagnostic tests,"
*Cancer*, 1950.)

[4] A. A. Cárdenas et al., "Challenges for securing cyber physical
systems," *USENIX HotSec*, 2011.

[5] P. Subramanian et al., "Formal methods for IEC 61499 verification,"
*IEEE Access*, 2021. (Model checking of function-block control.)

[6] J. Hallgren et al., "A systematic literature review of machine
learning for intrusion detection on CICIDS-2017," *IEEE Access*, 2022.

[7] K. Peffers et al., "Design science research methodology," *MIS
Quarterly*, 2007. (Evidence-first artifact evaluation.)

[8] NIST, "Guidelines for smart grid cyber security," NISTIR 7628,
2014. (Threat model for substations and inverters.)
