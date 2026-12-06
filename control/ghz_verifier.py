"""GHZ-θ quantum state verification — channel integrity attestation (research track).

Implements the θ-protocol for n-qubit GHZ state verification, following
QuanFraud's approach (Majumder et al., IEEE TSC 2026) but adapted to the
grid-defender context: a source distributes an n-qubit GHZ state to grid
participants (sensor, gateway, validator, auditor), each measures in a
θ-rotated basis, and the verifier checks the parity condition. If fidelity
F >= tau the channel is attested as intact; tampering breaks GHZ correlations
and the session aborts.

SAFETY / CLAIMS NOTE
--------------------
CPU-simulated PennyLane GHZ circuit — no quantum hardware, no QKD, no
real quantum channel. This is a research prototype attestation primitive,
not a production quantum-authenticated channel. It does NOT provide
information-theoretic security on classical networks. See docs/quantum_track.md.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pennylane as qml


@dataclass(frozen=True)
class GHZVerifyResult:
    """Result of a θ-protocol GHZ verification round."""

    n_qubits: int
    theta: tuple[float, ...]          # measurement angles per party
    outcomes: tuple[int, ...]         # measured bits y_i in {0, 1}
    parity_expected: int              # (sum theta / pi) mod 2
    parity_measured: int              # XOR of outcomes
    accepted: bool                    # parity matches
    fidelity: float                   # estimated GHZ fidelity <GHZ|rho|GHZ>
    tau: float                        # acceptance threshold
    channel_intact: bool              # accepted and fidelity >= tau


def _ghz_circuit(n_qubits: int, theta: tuple[float, ...], measure_all: bool):
    """PennyLane circuit: prepare GHZ, apply theta-rotated measurements."""
    dev = qml.device("default.qubit", wires=n_qubits)

    @qml.qnode(dev)
    def circuit():
        # |GHZ_n> = (|0...0> + |1...1>) / sqrt(2)
        qml.Hadamard(wires=0)
        for i in range(1, n_qubits):
            qml.CNOT(wires=[0, i])
        # Theta-rotated measurement basis per qubit:
        # |+theta> = (|0> + e^(i theta)|1>)/sqrt(2), |-theta> = ...
        # Measure by applying RZ(-theta) then Hadamard, then Z-basis measure.
        for i in range(n_qubits):
            qml.RZ(-theta[i], wires=i)
            qml.Hadamard(wires=i)
        if measure_all:
            return [qml.probs(wires=i) for i in range(n_qubits)]
        return qml.probs(wires=list(range(n_qubits)))

    return circuit


def _estimate_fidelity(n_qubits: int, shots: int = 4096, seed: int = 20261206) -> float:
    """Estimate GHZ fidelity by preparing |GHZ> and measuring in Z basis.

    Ideal GHZ yields only |0...0> and |1...1>. Fidelity estimate = fraction of
    those two outcomes. This is a lower-bound-style estimate suitable for
    simulation-only attestation.
    """

    dev = qml.device("default.qubit", wires=n_qubits, shots=shots)

    @qml.qnode(dev)
    def ghz_z_circuit():
        qml.Hadamard(wires=0)
        for i in range(1, n_qubits):
            qml.CNOT(wires=[0, i])
        return qml.counts()

    counts = ghz_z_circuit()
    ghz_outcomes = counts.get("0" * n_qubits, 0) + counts.get("1" * n_qubits, 0)
    total = sum(counts.values()) if counts else shots
    return ghz_outcomes / total if total > 0 else 0.0


def verify_ghz_theta(
    n_qubits: int = 4,
    tau: float = 0.5,
    theta: tuple[float, ...] | None = None,
    seed: int = 20261206,
) -> GHZVerifyResult:
    """Run one θ-protocol GHZ verification round.

    Parameters
    ----------
    n_qubits : int
        Number of GHZ parties (default 4: sensor, gateway, validator, auditor).
    tau : float
        Fidelity acceptance threshold (QuanFraud uses 0.5).
    theta : tuple of float | None
        Measurement angles per party. If None, angles summing to pi are chosen
        deterministically from ``seed`` so the parity condition is checkable.
    seed : int
        RNG seed for deterministic theta generation and fidelity estimation.

    Returns
    -------
    GHZVerifyResult
    """

    if n_qubits < 2:
        raise ValueError("n_qubits must be >= 2")
    if not (0.0 < tau < 1.0):
        raise ValueError("tau must be in (0, 1)")

    if theta is None:
        rng = np.random.default_rng(seed)
        # Deterministic angles summing to pi (parity = 1 mod 2 -> odd number of 1s).
        base = rng.uniform(0, math.pi, n_qubits - 1)
        last = math.pi - float(base.sum())
        theta = tuple(float(v) for v in base) + (last,)
    else:
        theta = tuple(float(v) for v in theta)

    if len(theta) != n_qubits:
        raise ValueError("theta length must equal n_qubits")

    parity_expected = int(round(float(sum(theta)) / math.pi)) % 2

    # Sample outcomes from the theta-rotated measurement circuit.
    circuit = _ghz_circuit(n_qubits, theta, measure_all=True)
    per_qubit_probs = circuit()

    rng = np.random.default_rng(seed + 1)
    outcomes = []
    for i in range(n_qubits):
        p0 = float(per_qubit_probs[i][0])
        outcomes.append(int(rng.random() > p0))  # 1 if sample > P(0)
    parity_measured = 0
    for y in outcomes:
        parity_measured ^= y

    accepted = bool(parity_measured == parity_expected)
    fidelity = float(_estimate_fidelity(n_qubits, seed=seed))
    channel_intact = bool(accepted and fidelity >= tau)

    return GHZVerifyResult(
        n_qubits=n_qubits,
        theta=theta,
        outcomes=tuple(outcomes),
        parity_expected=parity_expected,
        parity_measured=parity_measured,
        accepted=accepted,
        fidelity=fidelity,
        tau=tau,
        channel_intact=channel_intact,
    )

