# One-page summary — MBSE MAS Grid Defender (v0.8.0)

**Status:** Research prototype — simulation only, not for operational use  
**Target:** Power grid cyber-physical security with quantum-enhanced components  
**Space application:** Satellite command security, space-weather-aware grid control, radiation hardening  
**License:** Research use only — not for operational use

---

## What It Is

MBSE MAS Grid Defender is an open-source research prototype that integrates **quantum machine learning**, **post-quantum cryptography**, and **quantum optimization** for power grid security, plus a **space application** layer for satellites and CubeSats.

The system is CPU-simulated throughout (PennyLane `default.qubit` backend). No quantum hardware, real grid equipment, or satellite links were used. All results are simulated outputs of hand-built scenarios — not population-level evidence.

---

## Quantum Components (6 implemented)

| Component | File |
|-----------|------|
| QML VQC DDoS detector | `detection/qml_detector.py` |
| ML-DSA-44 + HMAC safety gate | `grid_defender_core/src/safety_gate.rs` |
| QAOA STATCOM dispatch | `control/qaoa_statcom.py` |
| GHZ-θ state verification | `control/ghz_verifier.py` |
| DID identity binding | `control/did_identity.py` |
| Immutable audit log | `control/immutable_audit.py` |

---

## Space Application (5 new modules)

| Component | File |
|-----------|------|
| Space-weather-aware QAOA STATCOM | `control/space_weather_statcom.py` |
| Real NOAA SWPC data feed | `control/space_weather_feed.py` |
| Quantum-secured satellite command gate | `control/satellite_command_gate.py` |
| Satellite swarm GHZ-θ verification | `control/satellite_swarm_verification.py` |
| Radiation hardening analysis | `control/radiation_hardening.py` |

---

## Test Results

| Suite | Result |
|-------|--------|
| Python pytest | 322 passed, 6 pre-existing failures, 14 skipped |
| Rust cargo test | 21 lib + 3 integration = all pass |
| ruff / clippy / fmt | Clean |

---

## Real Data Evaluation (CIC-IDS2017)

QML underperforms classical logistic regression on real data (ADR 0.00 vs 1.00) — honestly reported, no quantum advantage claimed.

---

## Honest Limitations

- CPU-simulated quantum only — no hardware validation
- Real-data evaluation subsampled due to compute constraints
- No formal revocation model for DID credentials
- No blockchain anchoring for audit log
- Single-author — no power systems domain co-author

See `ISSUES.md` for full details.

---

## Release

- **ZIP:** `mbse_mas_grid_defender_20261206_v0.8.0.zip` (~38.6 MB)
- **Google Drive:** https://drive.google.com/file/d/1-Tvx9UWXRSQDVfAx-uuyl3WyvpVEIo7O/view?usp=drivesdk
- **GitHub:** https://github.com/DeekshaSinghBisht/mbse-mas-grid-defender
| reproduce | `bash scripts/reproduce_all.sh --quick` |
