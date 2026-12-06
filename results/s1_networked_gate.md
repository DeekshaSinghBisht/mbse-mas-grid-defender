# S1 — networked gate over real UDP (loopback)

- Stage **S1** of the reality ladder (§3a) — **networked-deployment evidence, NOT HIL**
- Bind: `127.0.0.1:40518`  daemon: `/home/user/mbse_mas_grid_defender/grid_defender_core/target/debug/gate_daemon`
- Verdicts match expectation: **True** (70/70)
- RTT ms: p50=0.043 p95=0.676 p99=0.824 max=1.128

| Class | sent | accepted | expected | matches |
|---|---|---|---|---|
| valid | 10 | 10 | accept | 10 |
| tampered_mac | 10 | 0 | reject | 10 |
| replayed_seq | 10 | 0 | reject | 10 |
| expired | 10 | 0 | reject | 10 |
| envelope_violation | 10 | 0 | reject | 10 |
| wrong_session | 10 | 0 | reject | 10 |
| valid_after_attack | 10 | 10 | accept | 10 |

*evidence only — no promotion implied*
