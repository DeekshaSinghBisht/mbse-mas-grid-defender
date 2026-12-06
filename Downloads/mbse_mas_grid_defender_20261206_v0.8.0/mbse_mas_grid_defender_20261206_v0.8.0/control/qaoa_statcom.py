"""QAOA STATCOM dispatch — quantum approximate optimization (research track).

Selects a STATCOM voltage reference on the IEEE 33-bus feeder using QAOA
(PennyLane, CPU simulator), and compares it against classical droop control
on the same network snapshot and disturbance.

METHOD
------
- Discretize v_ref in [1.00, 1.05] pu into 2^n levels (n qubits, default 3
  qubits = 8 levels of 0.00625 pu each).
- For each level, simulate the STATCOM + droop response and run a backward/
  forward sweep power flow; the cost is the maximum voltage deviation
  below the pre-disturbance baseline (pu).
- Encode the 2^n costs as a diagonal cost Hamiltonian
  C = sum_j c_j |j><j| and run QAOA with p layers.
- Return the QAOA-selected v_ref, the classical droop-selected v_ref, and
  both costs for side-by-side comparison.

SAFETY / CLAIMS NOTE
--------------------
This is a *research track*, not a promoted controller. CPU-simulated QAOA
on a 3-qubit problem is a proof of concept only; no quantum advantage is
claimed. The classical droop controller uses the project's own
``SimulatedStatcom`` + ``solve_bfs``. All quantum code is simulation-only.
See docs/quantum_track.md.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pennylane as qml
from scipy.optimize import minimize as _minimize

from grid_sim.ieee33 import load_ieee33
from grid_sim.power_flow import solve_bfs
from grid_sim.simulated_statcom import StatcomConfig


@dataclass(frozen=True)
class QAOAResult:
    """Side-by-side QAOA vs classical droop result."""

    n_qubits: int
    p_layers: int
    v_ref_levels: tuple[float, ...]       # discrete v_ref values (pu)
    costs: tuple[float, ...]              # cost per level (voltage deviation, pu)
    best_v_ref_qaoa: float                # v_ref chosen by QAOA
    best_cost_qaoa: float                 # cost at QAOA choice
    best_v_ref_droop: float               # v_ref chosen by classical droop
    best_cost_droop: float                # cost at droop choice
    qaoa_counts: dict[int, int]           # measurement bitstring -> count
    droop_mv_ar_per_pu: float


def _voltage_deviation_for_vref(
    case,
    v_ref_pu: float,
    droop_mv_ar_per_pu: float,
    cfg: StatcomConfig,
    v_pre_pu: float = 1.0,
    max_iter: int = 50,
) -> float:
    """Cost for a fixed v_ref: max voltage deviation below baseline at bus 18.

    Models the STATCOM as reduced Q consumption at bus 18. The droop law
    Q = droop * (v_ref - v_meas) is implicit (v_meas depends on Q), so we
    iterate: guess v_meas -> compute Q -> update load -> power flow -> new
    v_meas, until convergence.

    Returns max(0, v_pre - v_18_true) in pu. Lower is better.
    """
    # Bus-18 base load (P, Q in pu).
    p18, q18 = case.base_load_pu[18]
    s_base = case.s_base_mva  # MVA

    # Iterate droop fixed point.
    v_meas = v_pre_pu
    q_out = 0.0
    for _ in range(max_iter):
        # Droop target from current measurement.
        q_des = droop_mv_ar_per_pu * (v_ref_pu - v_meas)
        q_des = min(max(q_des, cfg.q_min_mv_ar), cfg.q_max_mv_ar)
        if abs(q_des - q_out) < 1e-6:
            break
        q_out = q_des
        # STATCOM injects Q => reduces Q consumption at bus 18.
        # q_out in MVAr; loads in pu on S_base MVA.
        q_net_pu = q18 - q_out / s_base
        loads = dict(case.base_load_pu)
        loads[18] = (p18, q_net_pu)
        try:
            pf = solve_bfs(case, loads=loads, v_slack=complex(1.0, 0.0))
        except Exception:
            # Power flow failed -> worst cost.
            return v_pre_pu  # max possible deviation
        v_meas = pf.v_mag[18]

    # Final power flow with converged Q.
    q_des = droop_mv_ar_per_pu * (v_ref_pu - v_meas)
    q_des = min(max(q_des, cfg.q_min_mv_ar), cfg.q_max_mv_ar)
    q_net_pu = q18 - q_des / s_base
    loads = dict(case.base_load_pu)
    loads[18] = (p18, q_net_pu)
    try:
        pf = solve_bfs(case, loads=loads, v_slack=complex(1.0, 0.0))
        v18 = pf.v_mag[18]
    except Exception:
        return v_pre_pu

    return max(0.0, v_pre_pu - v18)


def _droop_best_vref(
    case,
    v_ref_levels: tuple[float, ...],
    droop_mv_ar_per_pu: float,
    cfg: StatcomConfig,
    v_pre_pu: float = 1.0,
) -> tuple[float, float]:
    """Classical droop: sweep all discrete levels, pick min cost."""
    best_v, best_c = v_ref_levels[0], float("inf")
    for v in v_ref_levels:
        c = _voltage_deviation_for_vref(case, v, droop_mv_ar_per_pu, cfg, v_pre_pu)
        if c < best_c:
            best_c, best_v = c, v
    return best_v, best_c


def _qaoa_cost_hamiltonian(n_qubits: int, costs: tuple[float, ...]):
    """Build a diagonal cost Hamiltonian from precomputed costs.

    C = sum_j c_j |j><j| where |j> is a computational basis state.
    Constructed as a sum of PauliZ products via the projector expansion
    |j><j| = prod_k (I + (-1)^bit_k(j) Z_k) / 2.
    """
    n_states = 2**n_qubits
    coeffs: list[float] = []
    ops: list = []

    for j in range(n_states):
        bits = [(j >> k) & 1 for k in range(n_qubits)]
        # Start with (I) / 2^n as the base term.
        term_coeffs = [1.0 / (2 ** n_qubits)]
        term_ops = [qml.Identity(0)]
        for k, bit in enumerate(bits):
            sign = -1.0 if bit else 1.0
            new_coeffs = []
            new_ops = []
            for c, o in zip(term_coeffs, term_ops):
                # term * I/2
                new_coeffs.append(c / 2.0)
                new_ops.append(o)
                # term * sign * Z_k / 2
                new_coeffs.append(c * sign / 2.0)
                new_ops.append(qml.prod(o, qml.PauliZ(k)))
            term_coeffs = new_coeffs
            term_ops = new_ops
        for c, o in zip(term_coeffs, term_ops):
            coeffs.append(costs[j] * c)
            ops.append(o)

    return qml.Hamiltonian(coeffs, ops)


def run_qaoa_statcom(
    n_qubits: int = 3,
    p_layers: int = 2,
    steps: int = 40,
    lr: float = 0.1,
    seed: int = 20261204,
    droop_mv_ar_per_pu: float = 3.0,
    v_pre_pu: float = 1.0,
    shots: int | None = None,
) -> QAOAResult:
    """Run QAOA STATCOM dispatch vs classical droop.

    Parameters
    ----------
    n_qubits : int
        Number of qubits; 2^n_qubits discrete v_ref levels in [1.00, 1.05].
    p_layers : int
        Number of QAOA layers (repeats of cost + mixer).
    steps : int
        Optimizer iterations (COBYLA maxiter).
    lr : float
        Learning rate (retained for interface compatibility; COBYLA does not
        use a learning rate).
    seed : int
        RNG seed (deterministic).
    droop_mv_ar_per_pu : float
        Droop gain for both the cost simulation and the classical baseline.
    v_pre_pu : float
        Pre-disturbance baseline voltage (pu).
    shots : int | None
        Not used (analytic probabilities). Kept for interface compatibility.

    Returns
    -------
    QAOAResult
    """
    case = load_ieee33()
    cfg = StatcomConfig()
    cfg.droop_mv_ar_per_pu = droop_mv_ar_per_pu

    # Discretize v_ref in [1.00, 1.05].
    v_min, v_max = 1.00, 1.05
    n_levels = 2**n_qubits
    step = (v_max - v_min) / (n_levels - 1)
    v_ref_levels = tuple(round(v_min + i * step, 6) for i in range(n_levels))

    # Precompute cost for each level (classical precomputation).
    costs = tuple(
        _voltage_deviation_for_vref(case, v, droop_mv_ar_per_pu, cfg, v_pre_pu)
        for v in v_ref_levels
    )

    # Classical droop baseline: sweep all levels, pick min cost.
    best_v_droop, best_c_droop = _droop_best_vref(
        case, v_ref_levels, droop_mv_ar_per_pu, cfg, v_pre_pu
    )

    # ---- QAOA ----
    # Use probs() + classical optimizer (COBYLA) to avoid autograd/complex
    # gradient issues with DiagonalQubitUnitary. The cost expectation is
    # computed classically from the measurement probabilities.
    dev = qml.device("default.qubit", wires=n_qubits, shots=None)
    cost_arr = np.array(costs, dtype=np.float64)

    @qml.qnode(dev, interface="autograd")
    def probs_circuit(params_flat):
        # params_flat: flat array [gamma_0, beta_0, gamma_1, beta_1, ...]
        p = params_flat.reshape(p_layers, 2)
        for w in range(n_qubits):
            qml.Hadamard(w)
        for layer in range(p_layers):
            gamma, beta = p[layer]
            # Cost unitary: exp(-i * gamma * C), diagonal.
            # Diagonal unitary with entries exp(-i * gamma * c_j).
            phases = np.exp(-1j * gamma * cost_arr)
            qml.DiagonalQubitUnitary(
                phases, wires=list(range(n_qubits))
            )
            # Mixer: RX on all qubits.
            for k in range(n_qubits):
                qml.RX(beta, wires=k)
        return qml.probs(wires=list(range(n_qubits)))

    def cost_expectation(params_flat):
        probs = probs_circuit(params_flat)
        return float(np.sum(probs * cost_arr))

    rng = np.random.default_rng(seed)
    x0 = rng.uniform(0, np.pi, p_layers * 2)

    res_opt = _minimize(
        cost_expectation,
        x0,
        method="COBYLA",
        options={"maxiter": steps, "tol": 1e-9, "disp": False},
    )

    # Sample from the final probabilities for counts.
    probs_final = probs_circuit(res_opt.x)
    n_shots = shots if shots is not None else 4096
    rng_draw = np.random.default_rng(seed + 1)
    draw = rng_draw.choice(n_levels, size=n_shots, p=probs_final)
    counts: dict[int, int] = {}
    for idx in draw:
        counts[int(idx)] = counts.get(int(idx), 0) + 1

    # Pick the sampled bitstring with the lowest cost.
    best_bitstring = min(
        counts, key=lambda i: costs[i] if i < n_levels else float("inf")
    )
    best_v_qaoa = v_ref_levels[best_bitstring]
    best_c_qaoa = costs[best_bitstring]

    return QAOAResult(
        n_qubits=n_qubits,
        p_layers=p_layers,
        v_ref_levels=v_ref_levels,
        costs=costs,
        best_v_ref_qaoa=best_v_qaoa,
        best_cost_qaoa=best_c_qaoa,
        best_v_ref_droop=best_v_droop,
        best_cost_droop=best_c_droop,
        qaoa_counts=counts,
        droop_mv_ar_per_pu=droop_mv_ar_per_pu,
    )
