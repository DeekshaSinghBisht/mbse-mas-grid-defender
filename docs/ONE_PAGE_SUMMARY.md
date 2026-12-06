# One-page summary — MBSE MAS Grid Defender (v0.6.2)

**What it is:** a research prototype of a layered assurance stack for a
closed-loop distribution-grid control subsystem: an ML DDoS detector on
substation traffic feeds a physics-based STATCOM controller whose
commands pass a machine-checked safety gate before actuation. Every
number below is reproducible from the artifact (`make demo`,
`bash scripts/reproduce_all.sh --quick`); SIMULATED components are
labeled as such. Not peer reviewed; not for operational use.

## Pipeline

```
 perception          witness              decision
+----------------+  +------------------+  +------------------------+
| 6-feature ML   |  | 3 readings +     |  | threshold / rescue /   |
| DDoS detector  |  | physics-gated    |  | quorum (k-of-n)        |
| (logistic =    |  | Byzantine witness|  +-----------+------------+
|  certified     |  +--------+---------+              |
|  reference;    |           |                        v
|  RF = in-domain|           +----------->+------------------------+
|  operating)    |                      | SAFETY GATE (Rust)      |
+-------+--------+                      | 10 rules, HMAC, persist-|
        |                               | before-accept, P1-P7    |
        v                               +-----------+------------+
+----------------+                                  v
| χ² FDIA +      |                      +------------------------+
| device-Q fusion| -------------------->| SQLite journal (intent/ |
+----------------+      alerts          | bind/ack, fail-closed) |
                                         +-----------+------------+
                                                     v
                                         simulated actuator -> IEEE 33-bus
```

## Headline results (all evidence in `results/`, claims C1–C36)

| claim | number |
|---|---|
| Certified robustness bounds (logistic) | reimplementation-verified to **3.33e-16** |
| Machine-checked gate | **6,804** combinations + 6 sequences + 40 replays → **0** violations (P1–P7) |
| Frozen logistic, locked 2017 holdout | ADR **0.8877** [0.8865, 0.8888] · FPR **0.2185** |
| Low-FPR mode (conformal, signed) | FPR **0.0108** · ADR 0.0721 — registered, not activated |
| RF in-domain (signed amendment) | FPR **0.0051** · ADR **0.9943** — CIC-IDS2017 only |
| Cross-dataset transfer (2018) | **fails** for every model (C28/C33) — honest negative |
| Physics-gated quorum (I-020) | worst false action **1.0000 → 0.0000**, liveness unchanged |
| Device-Q rescue liveness | **1.0000** at every upward bias, 0 false rescues |
| Shared-bias gate (C30 amend) | bare quorum 1.0000 → gated **0.0000** |
| Tests | **251** Python + **20** Rust, `make all-checks` green |

## Main limitations (full list: `docs/limitations.md`)

1. **Simulation-only, one topology** (IEEE 33-bus); no HIL, no real-grid
   measurements; device Q model is fictional-by-design (I-021 residual).
2. **Default FPR 0.2185** is unusable for deployment; fixes are governed
   (RF in-domain approved; low-FPR mode registered) but retraining for
   transfer remains the open project (I-015/I-019 stay open).
3. **Transfer fails** on CSE-CIC-IDS2018 for every candidate — claims are
   explicitly single-benchmark (signed scope).
4. **No independent reproduction, no CI execution yet** (workflow
   authored; sandbox has no remote — I-010).
5. Stale-benign witness costs liveness (deficit 0.5521 vs 0.4797);
   preference guidance in limitations L3, fix registered as I-022.

## Entry points

| audience | start here |
|---|---|
| first run | `make demo` |
| evidence | `docs/claims_and_evidence.md` (C1–C36) |
| write-up | `paper/tier2_manuscript.md` |
| governance | `docs/governance_memo_i015.md`, `docs/governance_memo_i019.md` (signed 2026-12-05) |
| open issues | `ISSUES.md` |
| reproduce | `bash scripts/reproduce_all.sh --quick` |
