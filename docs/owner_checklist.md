# Owner checklist — what YOU have to do (external items)

Date: 2026-12-05. Everything below is outside the sandbox's authority:
it needs your signature, your accounts, or physical/lab resources.
Everything that COULD be done internally has been done (v0.5.0).

## 1. Sign the two governance memos — DONE (signed 2026-12-05)

*(Owner signature recorded via session directive: I-015 §5/§5b and
I-019 §6/§6a. Remaining human items are sections 2–7 below.)*

### Original instructions (kept for the record)

- `docs/governance_memo_i015.md` — threshold decision. Options:
  (a) keep frozen Youden (FPR 0.2185 / ADR 0.8877) as default,
  (b) adopt conformal 0.777959 as the LOW-FPR mode (holdout FPR
  0.0108, ADR 0.0721) once its re-entry conditions are met.
  Record promote/reject + date + signature block at the bottom.
- `docs/governance_memo_i019.md` — model decision. Candidate slate
  RF #1 → MLP #2, conditioned on cross-dataset validation — **condition
  1 now executed with a NEGATIVE result**: neither candidate transfers
  to 2018 (`results/candidate_cross_dataset.{json,md}`, claim C33).
  The practical decision this memo forces: keep I-019 open and accept
  that a transferable detector needs new training data/approach (or
  explicitly scope claims to single-benchmark use). Record the
  decision.

**DONE 2026-12-05 — both memos signed (owner approval recorded via
session, decision blocks as recommended):** I-015 = keep default (a)
+ register low-FPR mode (b) + commission retraining; I-019 = reject
RF/MLP, keep open, single-benchmark scope. Issues I-015/I-019 stay
OPEN **by decision** (no promotion; default FPR unresolved pending
retraining).

## 2. Operations threshold call (product decision)

The governed model's default FPR is 0.2185 (7,881 false alerts/h on
the 2017 holdout). Either accept that, run in the registered
low-FPR mode, or commission retraining. This is a risk/ops tradeoff,
not a code change.

**DONE 2026-12-05 (recorded in memo I-015 §5):** staged decision —
default reporting stays (a); low-FPR mode registered (activation
trigger = signature + alert-budget context, now signed, awaiting ops
context); retraining COMMISSIONED as the backlog fix.

## 3. Hardware-in-the-Loop (the physical realism cap)

`docs/external_review_and_hil.md` is PLAN ONLY. To lift the
physical-realism score (currently 6/10) you need:
1. a real-time simulator or HIL rig (or a partner lab),
2. run the proposed campaign in that doc (steps 1-5),
3. results go in a SEPARATE report — the honesty rules in that doc
   must be followed (no retrofitting claims into this repo).

## 4. Independent reproduction (the validation cap)

Share `mbse_mas_grid_defender_20261205_v0.5.0.zip` + the data
manifests with an external party and ask them to run
`scripts/check_reproduction_prerequisites.py` → `make all-checks`.
Until someone outside this project repeats the results, every claim
stays "not independently validated".

## 5. GitHub push + CI (issue I-010) — exact commands for you

The sandbox has no `gh` CLI and no git remote — push is impossible
from here. All workflow steps have been executed locally and recorded
(`docs/ci_local_execution.md`); to make the hosted badge truthful:

1. Create an empty GitHub repository (e.g. `mbse-mas-grid-defender`).
2. From the project directory on any machine with the files:

```bash
git remote add origin https://github.com/<you>/mbse-mas-grid-defender.git
git push -u origin master
```

3. The `ci` workflow runs fmt + clippy + cargo tests + pytest on push;
   then paste the badge markdown into README (intentionally absent
   until a real run exists).
Alternatively give me a remote + credential in a later session.

## 6. Paper submission decision (optional, external)

`paper/tier2_manuscript.md` is a preprint-stage draft with honest
claims. To submit you choose: venue, authorship/order, and ideally
items 3-4 first (HIL + independent reproduction materially change
reviewer odds). Positioning vs QuanFraud etc.:
`docs/related_work.md`.

## 7. Data preservation (optional)

- Raw days live OUTSIDE the zip (size). After the 2026-12-06
  workspace wipe: `~/realdata/` was rebuilt (all five CIC-IDS2017
  days re-downloaded from the HF mirror, SHA-verified by
  `prepare_real_dataset.py`); `~/realdata2018/` currently holds
  Thursday only — re-fetch the rest with `~/realdata2018/dl2018.sh`.
  `data/real/` itself is byte-rebuilt (dev `9a42dc0e…`, holdout
  `7b2a15e2…`). Provenance: `data/real/cicids2017_manifest.json`,
  `results/cross_dataset_2018.json`.
- **Redundancy now exists:** release zip + `data/real` tarball +
  git bundle uploaded to Drive alongside the release, so a future
  wipe costs nothing (delete duplicates after verifying).
- If you want full 2018 coverage (the Excel-truncated files drop
  PortScan), download the official PCAPs from UNB and re-run
  CICFlowMeter — external data work, documented as a limitation today.

## 8. Open technical items parked (no action needed now)

- Liveness-side sensor bias: RESCUED by the device-Q channel
  (`results/liveness_rescue.*`, claim C32) — needs no owner action
  beyond noting the device-trust assumption (I-021).
- Shared bias at quorum level: defeated by the physics gate
  (`results/quorum_physics_gate.*`, claim C30 amendment) under the
  margin theorem — monitoring requirement only.
