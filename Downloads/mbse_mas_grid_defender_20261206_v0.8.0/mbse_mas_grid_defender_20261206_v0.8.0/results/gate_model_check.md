# Gate + Journal Model Check (P1-P7) — exhaustive abstract classes

- result: **PASS** (0 violations)
- gate cross-product: 6,804 combinations (1 accepted)
- stateful sequences: 15 checks
- journal (P6/P7): 40 checks

| property | violations |
|---|---:|
| P1_envelope | 0 |
| P2_replay_state | 0 |
| P3_fail_closed | 0 |
| P4_freshness | 0 |
| P5_binding | 0 |
| P6_ack | 0 |
| P7_blocking | 0 |

## Method

- **gate_product**: full cross-product of 8 abstract dimensions over the REAL authorize() (real HMAC, real state file), expected verdict from an independent first-failure-wins model
- **sequences**: stateful accept/replay/expiry/corruption/persistence-injection scripts
- **journal**: real ActionJournal (sqlite): blocking-state and ack-binding checks
- **abstractions**: exhaustive over abstract classes, not all byte strings; public test key; no power-loss fault injection beyond the injected persistence failure

## Limits (stated)

- Not a proof over all byte strings or all keys.
- Crypto correctness rests on the cross-language vector battery, not on this model check.
- Single device/session configuration.
- Journal durability under power loss is out of scope (A4).

wall time: 0.5 s
