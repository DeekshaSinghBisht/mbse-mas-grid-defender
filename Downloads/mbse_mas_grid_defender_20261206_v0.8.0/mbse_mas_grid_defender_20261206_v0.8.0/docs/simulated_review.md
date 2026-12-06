# Simulated Adversarial Review (SIMULATED — not a real peer review)

**Status:** `SIMULATED`. This document is a red-team exercise written by
the implementer to pre-attack the manuscript (`paper/manuscript.tex`).
It is **not** external review, carries **no** reviewer authority, and
must never be cited as evidence of peer acceptance. Its only purpose is
to surface the objections a real reviewer would raise, so they can be
answered in the paper or registered as open issues.

Reviewer persona: security + power systems, methodologically hostile,
statistically literate.

---

## Major comments

**M1 — Simulation-only is disqualifying for a "grid defense" claim.**
The paper's headline is a cyber-physical defense, yet nothing here is
electrical: no EMT simulation, no controller-in-the-loop, no
hardware-in-the-loop, no second machine. The honest scope is a
*software reference implementation evaluated on a public IDS dataset*.
Any sentence that a skimming reader could map onto physical grid
behavior must be explicitly fenced (the paper says this once in the
abstract — it must be repeated in the introduction and conclusion, and
the title should not oversell).

*Answer in paper:* scope fences in Abstract/Intro/Threats; title says
"Reference Implementation"; HIL declared out of scope (roadmap item
I-019 open).

**M2 — CICIDS-2017 is a weak foundation and you know it.** Label
noise, synthetic captures, a known-attack day structure, and a
literature (see your own Ref. [6]) that reports inflated scores on it.
The locked-holdout protocol is good hygiene but does not fix construct
validity: ADR 0.888 on this dataset means little about a real
inverter. Why should a power-systems venue care?

*Answer:* the contribution is the *evidence architecture* (claims,
freezes, gate), not the score; the paper says so, but the related-work
section should state the dataset critique up front rather than hiding
it in threats.

**M3 — The threshold-control trade is a downgrade dressed as a
result.** Trading ADR 0.888 → 0.789 for FPR 0.219 → 0.028 is a
*choice*, not an improvement; the paper is honest, but the abstract's
"sixfold reduction" framing still markets it. Meanwhile the in-domain
RF (ADR 0.994/FPR 0.005) makes the logistic threshold-control point
look arbitrary: why promote the weaker model? The governance answer
(in-domain RF signed only later, transfer rejected) is in the repo but
not in the paper.

*Answer:* add one sentence in Results stating the RF promotion
timeline and that transfer for it remains unclaimed — do not imply the
threshold-control point is the kit's best in-domain option.

**M4 — Conformal's "collapse" may be an artifact of your setup, not a
property of conformal prediction.** You calibrated a *marginal* FPR
guarantee on a benign-heavy development split and then evaluated under
label shift; of course the guarantee doesn't transfer — that is the
known scope of marginal conformal guarantees, not a novel failure.
Present it as "out-of-scope use of a calibrated tool fails, as
theory predicts," not as a discovery.

*Answer:* soften framing; cite the scope of marginal guarantees
(Romano et al. / Barber et al. style limits) in related work.

**M5 — Transfer evidence is too thin for the claims made.** One
cross-day pair (Wed→Thu 2017) plus one audit = n≈2 instruments. The
third-party audit's verdicts (C25) change the feature pipeline, so
"raw detector does not survive" could be a feature-construction
failure, not a detection failure. And the frozen 2018 evaluation — the
one test that would settle it — is promised but absent from this
submission.

*Answer (updated):* the pre-registered 2018 read has since been
**executed once** — bar NOT met (selected candidate ADR 0.000000 @
FPR 0.000094, AUC 0.8438; claim C38). The paper now reports this
negative result verbatim; cross-day collapse remains a control, and
the 2018 outcome is the headline transfer finding.

**M6 — The gate's threat model stops at the network layer.** HMAC +
sequence + freshness assumes the key store and the measurement path
are uncompromised; a real attacker with process access replays at the
sensor, not the socket. The model check is over an abstract 7-class
state machine — exhaustive *there*, but the refinement from those
abstract classes to the Rust implementation is argued, not verified
(no proof that the code implements the model).

*Answer:* state both explicitly as limitations (already implied by
P1–P7 scope; make the refinement gap a named threat).

## Minor comments

**m1 —** Wilson intervals are computed on ~547k rows where i.i.d. is
false (flow-level dependence); intervals are far too narrow. Say
"nominal" Wilson intervals.

**m2 —** Figure 3's certified curve reaching ADR lower = 0 at ε = 8 SD
is correct but visually suggests the method "fails"; add the ε values
of practical interest (small ε) as a marker.

**m3 —** The fuzzing campaign is deterministic mutation with a fixed
seed — reproducible, but not coverage-guided; call it exactly that
(once) so nobody mistakes it for libFuzzer results.

**m4 —** 21 µs p50 CPU time on one commodity core is not an end-to-end
latency claim; S1 loopback p50 (0.027 ms) is the right number for that.
Keep the two clearly separated (Figure 8 does; text should too).

**m5 —** References [3] and [8] are padded/odd (Gumbel for Youden
practice). Replace with primary sources or drop.

**m6 —** "ninth strike" language in STATUS/ISSUES leaks internal
narrative; keep it out of anything a reviewer sees.

**m7 —** Abstract is dense and contains four numbers; a venue editor
will cut it — lead with the architecture, keep one number.

## Reviewer recommendation (simulated)

**Reject & resubmit (major revision)** — as a *systems experience /
artifact* paper after: (i) executing the pre-registered 2018 protocol
or explicitly marking it future work; (ii) reframing conformal as a
scope demonstration; (iii) adding the RF-promotion timeline; (iv)
hardening the simulation fence. None of the objections are fatal to
the engineering contribution; all are fatal to any reading of the
paper as strong empirical ML evidence.

---

*Generated by the implementer (Track B). Not peer review. Real reviews,
if any, go in `docs/reviews/` — this file does not.*
