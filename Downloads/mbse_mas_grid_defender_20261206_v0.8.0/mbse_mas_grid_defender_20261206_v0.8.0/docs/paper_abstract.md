# Draft Paper Abstract — MBSE MAS Grid Defender

**Title:** MBSE MAS Grid Defender: A Multi-Agent Safety-Gate Architecture with Quantum-Resistant Authentication and Honest QML Evaluation for Power-Grid Cyber-Physical Defense

**Abstract**—We present MBSE MAS Grid Defender, a simulation-only multi-agent-system (MAS) architecture for cyber-physical defense of power distribution feeders, built around a fail-closed Rust safety gate. The architecture separates perception (sensor freshness/validity), decision (action authorization), and actuation (STATCOM voltage-reference dispatch) agents, coordinated through an action journal and an immutable hash-chained audit log. The safety gate enforces strict command structure, device/bus binding, voltage-reference envelopes, time freshness, session binding, replay protection, and authentication—rejecting any command that fails any check.

We integrate three quantum-research components, each evaluated under an honest locked-split protocol (dev-only training, frozen threshold, locked holdout, cross-dataset transfer) with no quantum advantage claimed:

1. A PennyLane variational quantum circuit (VQC) DDoS detector on six flow features, trained with parameter-shift gradients and a Youden-J frozen threshold. We explicitly reject the common QML practice of reporting optimistic random-split metrics.

2. ML-DSA (FIPS 204 / Dilithium-44) post-quantum signatures layered alongside HMAC in the Rust safety gate, providing hybrid authentication for grid control commands. HMAC covers intra-MAS speed; ML-DSA provides long-term post-quantum security. HMAC-only mode is preserved for backward compatibility.

3. A QAOA-based STATCOM reactive-power dispatch selector on the IEEE 33-bus feeder, compared against classical droop control on the same network snapshot and disturbance, with both costs reported side by side.

Additional contributions include a drift monitor with a benign-stratified KS mode that separates genuine benign drift from label-mix changes (a confound present in all-row KS monitoring), and a GHZ-θ quantum state verification primitive for channel-integrity attestation. All components are simulation-only; the project is explicitly a research prototype (production readiness 2/10 by design). Test suite: 292 passing tests (Python + Rust), with ruff, cargo fmt, and clippy clean.

**Index Terms**—multi-agent systems, power-grid security, post-quantum cryptography, ML-DSA, quantum machine learning, QAOA, GHZ state verification, fail-closed safety gate, honest evaluation.
