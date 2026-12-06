# MBSE Multi-Agent Grid Defender v0.8.0

**Status:** Research prototype — simulation only, not for operational use  
**Target:** Power grid cyber-physical security with quantum-enhanced components  
**Space application:** Satellite command security, space-weather-aware grid control, radiation hardening  
**License:** Research use only — see LICENSE notice below

---

## What This Is

MBSE MAS Grid Defender is an open-source research prototype that integrates **quantum machine learning**, **post-quantum cryptography**, and **quantum optimization** for power grid security, plus a **space application** layer for satellites and CubeSats.

The system is CPU-simulated throughout (PennyLane `default.qubit` backend). No quantum hardware, real grid equipment, or satellite links were used. All results are simulated outputs of hand-built scenarios — not population-level evidence.

---

## What's Included

### Core Grid Security Components

| Component | File | What It Does |
|-----------|------|-------------|
| QML VQC DDoS detector | `detection/qml_detector.py` | PennyLane variational quantum circuit classifier for network-flow DDoS detection |
| Classical logistic baseline | `detection/ddos_detector.py` | Classical ML baseline for comparison |
| ML-DSA-44 + HMAC safety gate | `grid_defender_core/src/safety_gate.rs` | Rust safety gate with post-quantum (FIPS 204) signatures alongside HMAC |
| QAOA STATCOM dispatch | `control/qaoa_statcom.py` | Quantum approximate optimization for STATCOM voltage-reference control vs classical droop |
| GHZ-θ state verification | `control/ghz_verifier.py` | N-qubit GHZ state verification with θ-protocol parity checks |
| DID identity binding | `control/did_identity.py` | did:grid DID documents + verifiable credentials |
| Immutable audit log | `control/immutable_audit.py` | Hash-chained JSONL tamper-evident log |

### Space Application (New in v0.8.0)

| Component | File | What It Does |
|-----------|------|-------------|
| Space-weather-aware QAOA STATCOM | `control/space_weather_statcom.py` | QAOA STATCOM dispatch modulated by space-weather stress (G-scale geomagnetic storms) |
| Real NOAA SWPC data feed | `control/space_weather_feed.py` | Fetches live K-index, DST, solar wind, X-ray flux from NOAA SWPC (with synthetic fallback) |
| Quantum-secured satellite command gate | `control/satellite_command_gate.py` | ML-DSA-44 authenticated commands for satellites/CubeSats with replay protection and TTL expiry |
| Satellite swarm GHZ-θ verification | `control/satellite_swarm_verification.py` | Distributed GHZ-θ verification across satellite constellations |
| Radiation hardening analysis | `control/radiation_hardening.py` | TID/SEE risk assessment for LEO, GEO, and deep space environments |

### Supporting Files

- `docs/formal_security_analysis.md` — Game-based security definitions for all primitives
- `docs/threat_model.md` — Six threat scenarios (T-1→T-6) with claimed/not-claimed properties
- `docs/space_application.md` — Space application documentation
- `docs/paper_outline.md` — 11-section IEEE paper outline (incl. Section 10: space application)
- `paper/main.tex` — LaTeX paper draft (IEEEtran format)
- `scripts/bootstrap_ci.py` — Bootstrap 95% confidence intervals
- `scripts/adversarial_robustness.py` — FGSM/PGD adversarial testing for QML
- `scripts/evaluate_qml_real.py` — QML on real CIC-IDS2017 data
- `scripts/qml_ablation.py` / `scripts/qaoa_ablation.py` — Ablation studies

---

## Test Results

| Suite | Result |
|-------|--------|
| Python pytest | **322 passed**, 6 pre-existing failures, 14 skipped |
| Rust cargo test | **21 lib + 3 integration = all pass** |
| ruff check | Clean |
| cargo fmt | Clean |
| cargo clippy -D warnings | 0 warnings |

The 6 pre-existing failures are in `test_cross_dataset_and_adversary.py` (5) and `test_longer_noisier.py` (1) — environment-specific issues unrelated to the quantum components or space application.

---

## Real Data Evaluation (CIC-IDS2017)

Real CIC-IDS2017 data was downloaded from the Hugging Face mirror `bvk/CICIDS-2017`, SHA-256 verified, and split by environment (dev: Mon–Thu, holdout: Fri).

**Honest result:** QML underperforms classical logistic regression on real data:

| Metric | QML VQC | 95% CI | Classical | 95% CI |
|--------|---------|--------|-----------|--------|
| ADR | 0.0000 | [0.0000, 0.0000] | 1.0000 | [1.0000, 1.0000] |
| FPR | 0.1080 | [0.0708, 0.1477] | 0.0120 | [0.0039, 0.0221] |
| F1 | 0.0000 | [0.0000, 0.0000] | 0.9940 | [0.9889, 0.9981] |

No quantum advantage is claimed or implied. Results on balanced subsamples due to CPU-simulator compute constraints.

---

## Quick Demo

```cmd
# Quantum-secured satellite command (ML-DSA + HMAC)
python control/satellite_command_gate.py

# Space-weather-aware QAOA STATCOM (quiet → G5 storm)
python control/space_weather_statcom.py

# Satellite swarm GHZ-θ verification
python control/satellite_swarm_verification.py

# Radiation hardening analysis (LEO, GEO, deep space)
python control/radiation_hardening.py

# Run all tests
python -m pytest tests/ -q
```

---

## Setup

```cmd
# Install Python dependencies
pip install pennylane numpy scikit-learn

# Run tests
python -m pytest tests/ -q

# Rust safety gate (optional, requires cargo)
cd grid_defender_core
cargo test --locked
cd ..
```

Python 3.10+ required. Tested on Python 3.13.

---

## Honest Limitations

- **CPU-simulated quantum only** — no hardware quantum validation
- **Real-data evaluation subsampled** — full 547K holdout scoring prohibitively slow on CPU
- **No formal revocation model** for DID credentials (expiry only)
- **No blockchain anchoring** for audit log (local hash chain)
- **Single-author** — no power systems domain co-author
- **Synthetic space-weather data** by default; real NOAA feed available via `control/space_weather_feed.py` (may fall back to synthetic if unreachable)
- **ML-DSA uses development placeholder** in Python gate; production needs `dilithium-rs` FFI

See `ISSUES.md` for the full list of known issues and what's not solvable from the repo alone.

---

## Relation to Prior Work

This project was benchmarked against **QuanFraud** (IEEE TSC, 2026) for the assurance-first model (GHZ-θ verification + DID identity binding). Our project extends beyond QuanFraud with ML-DSA post-quantum signatures, QAOA grid/space control, and a space application layer — none of which QuanFraud covers.

---

## Release

- **ZIP:** `mbse_mas_grid_defender_20261206_v0.8.0.zip` (~38.6 MB)
- **Google Drive:** https://drive.google.com/file/d/1NBPt8Ta_PNwscilGK0JZTNgN_XOlWXom/view?usp=drivesdk
- **SHA-256:** `4c7d027352e14d8b5ddea05e4398a9b3e5512330d3fec3ca965003a3f4916f5f`

---

## License / Use

**Research prototype for simulation studies. Not for operational use, not for safety-related decisions, not for compliance evidence.** Nothing in this repository connects to real equipment. No HIL testing, independent validation, manufacturer calibration, engineering approval, or standards compliance has been performed or is claimed.

---

*Generated 2026-12-06. Version 0.8.0.*
