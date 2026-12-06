# External Review and Hardware-in-the-Loop (HIL) Plan

**Status: PLAN ONLY — no external review and no HIL testing has occurred.**
(Owner-facing summary of all remaining external actions:
`docs/owner_checklist.md`, updated 2026-12-05.)
This document defines what would be required. It is NOT evidence.

## 1. Current status (facts)

| Activity | Status | Evidence |
|---|---|---|
| External code review | NOT PERFORMED | none exists |
| External threat-model review | NOT PERFORMED | none exists |
| Protection engineering review | NOT PERFORMED | relay remains idealized |
| Manufacturer device validation | NOT PERFORMED | config fictional |
| HIL testing | NOT PERFORMED | no hardware, no rig, no traces |
| Standards assessment (IEC 61850/62443, NERC CIP, SIL) | NOT PERFORMED | no claim made |
| Pilot / utility acceptance | NOT PERFORMED | none |

Anyone citing this repository as "externally validated" or "HIL-tested" would
be making a false statement.

## 2. Proposed external review (when resources exist)

| Stage | Reviewer profile | Inputs provided | Expected output |
|---|---|---|---|
| R1 Architecture & threat model | OT-security engineer (independent) | `docs/architecture.md`, `docs/threat_model.md`, code | Challenge report; updated threat register |
| R2 Safety-case critique | Functional-safety assessor | `docs/safety_case.md`, `docs/claims_and_evidence.md`, test evidence | Gap list mapped to S1–S7 in safety_case.md |
| R3 Protection model review | Protection engineer (P.E. where required) | `grid_sim/protection.py`, scenario definitions, trip metrics | Reviewed settings or rejection of relay model |
| R4 Protocol/gate review | Cryptography/protocol engineer | `control/protocol.py`, `grid_defender_core/src/protocol.rs`, cross-language tests | Findings (e.g. state-file integrity, clock trust) |
| R5 Data-protocol review | Data custodian / ML governance | `docs/data_protocol.md`, `docs/independent_holdout_protocol.md`, audit tooling | Approval or required changes before any real-data run |

Review artifacts (when they exist) go in `docs/reviews/` with date, reviewer
identity/role, and scope. None exist today.

## 3. Proposed HIL campaign (when a rig exists)

**Prerequisites (all currently missing):**

1. Real-time simulator or HIL platform with the IEEE 33-bus (or actual
   feeder) model + STATCOM or phasor-in-the-loop device.
2. Reviewed device parameters replacing `hypothetical_statcom.json`.
3. Reviewed protection settings replacing the idealized relay.
4. Interface spec: how `SimStatcomReferenceV1` maps to real setpoints
   (this mapping does NOT exist — the prototype's protocol is
   simulation-scoped by design).
5. Test plan with pass/fail criteria approved BEFORE execution.
6. Independent observer present; raw traces retained.

**Minimum test set (illustrative):**

| ID | Test | Pass criterion (to be agreed) |
|---|---|---|
| H1 | Nominal setpoint tracking within envelope | Error within agreed band; no envelope violation ever |
| H2 | Delayed response characterization | Measured delay documented vs assumed 0.5 s |
| H3 | Replay/forged-command injection at the interface | Rejected by gate; no device movement |
| H4 | Communication loss during fault | Documented device behavior; journal shows OUTCOME_UNKNOWN, not success |
| H5 | Device refusal / failure injection | Journal FAILED; no phantom ack |
| H6 | Power-cycle mid-action | Recovery per reviewed policy; no silent state loss |

**Reporting rule:** HIL results, if ever produced, live in a SEPARATE report
with rig identity, dates, raw traces, and deviations. This repository must
never be updated to imply HIL results it does not contain.

## 3a. Staged realism ladder (executable before a full HIL rig)

**Status: PLAN ONLY — none of these stages has been run yet.** They are
ordered so each stage is achievable with commodity hardware and honest
reporting; passing a stage does NOT make the project "HIL-tested".

| Stage | What it adds | What to record | Still missing vs true HIL |
|---|---|---|---|
| S1 Networked gate | Rust `grid_defender` gate + Python client over **real UDP sockets** on two hosts (or host + VM), real kernel latency/jitter | pcap or socket logs, per-command RTT p50/p99, rejection counts under tamper/replay/forgery injections | simulated device, no RF/power hardware |
| S2 Impaired link | S1 + `tc netem` latency/loss/reorder on the link (e.g. 50–500 ms, 0–5% loss) | freshness-window accept/reject behavior vs the ±250 ms spec, journal OUTCOME_UNKNOWN rates | still simulated endpoints |
| S3 Separated deployment | S1 across two physical machines (e.g. laptop + Raspberry Pi/NUC), gate as a systemd/Docker service | uptime, restart recovery (state file), cross-boot sequence handling | device still simulated |
| S4 Real data in the loop | Replay a real PMU/SCADA/NetFlow feed (or CIC traces with original timestamps) into the perception path at line rate | detection latency budget, drift-monitor dry-run log vs `docs/drift_monitoring_plan.md` | open-loop replay, not closed-loop |
| S5 Device/simulator in the loop | RTDS/OPC-UA/real STATCOM controller with the reviewed interface mapping from §3 | H1–H6 traces per §3 | — this stage IS the HIL campaign |

Reporting rule: results from S1–S4 are reported as **networked /
deployment / replay evidence**, never as "HIL", and live in
`results/` with the stage ID in the filename.

## 4. What must NOT be claimed until the above exists

- "Validated", "verified", "certified", "compliant", "approved",
  "field-tested", "HIL-tested", "utility-grade", "SIL-rated".
- Any detection performance on real attack data (ToN-IoT retired;
  LOIC tooling-only).
- Manufacturer fidelity of the STATCOM model.

## 5. Minimal path to a defensible first claim

1. Independent review R1+R4 (cheapest, highest value).
2. Real dataset + executed holdout protocol (unblocks detector claims).
3. Reviewed protection + device models.
4. HIL H1–H6 with retained traces.
5. Only then: update `claims_and_evidence.md` with reviewed evidence — each
   new claim must cite a specific artifact.
