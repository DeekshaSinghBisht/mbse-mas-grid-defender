"""Power-flow solvers for the IEEE 33-bus radial feeder.

Two independent numerical implementations are provided:

1. ``solve_bfs`` - backward/forward sweep (disturbance-flow style iteration),
   natural for radial networks. Primary solver used by the simulation loop.
2. ``solve_newton_raphson`` - standard Newton-Raphson in polar coordinates on
   the bus admittance matrix, used only as a numerical cross-check.

SCOPE LIMIT: Agreement between two solvers demonstrates numerical consistency
of the implementation on this data set. It does NOT validate any physical
grid model, does NOT certify the data against a real feeder, and is not
evidence of hardware accuracy.
"""

from __future__ import annotations

import cmath
import math
from dataclasses import dataclass

from .ieee33 import IEEE33Case, load_ieee33


@dataclass(frozen=True)
class PowerFlowResult:
    converged: bool
    iterations: int
    v_mag: dict[int, float]  # bus -> |V| pu
    v_ang: dict[int, float]  # bus -> angle rad (slack = 0)
    losses_mw: float
    solver: str
    residual: float

    @property
    def v_complex(self) -> dict[int, complex]:
        return {
            b: self.v_mag[b] * cmath.exp(1j * self.v_ang[b]) for b in self.v_mag
        }


class PowerFlowError(RuntimeError):
    pass


def _validate_loads(case: IEEE33Case, loads: dict[int, tuple[float, float]]) -> None:
    for bus, (p, q) in loads.items():
        if bus not in case.base_load_pu and bus != case.slack_bus:
            # extra buses not in the case are not allowed
            raise ValueError(f"load on unknown bus {bus}")
        if not (math.isfinite(p) and math.isfinite(q)):
            raise ValueError(f"non-finite load at bus {bus}: {(p, q)}")


def solve_bfs(
    case: IEEE33Case | None = None,
    loads: dict[int, tuple[float, float]] | None = None,
    v_slack: complex = 1.0 + 0.0j,
    tol: float = 1e-10,
    max_iter: int = 200,
) -> PowerFlowResult:
    """Backward/forward sweep power flow.

    Parameters
    ----------
    case : IEEE 33-bus case (default: published data).
    loads : bus -> (P_pu, Q_pu) consumption. Defaults to case base loads.
    v_slack : complex slack voltage in pu (default 1.0 angle 0).
    tol : convergence tolerance on max |dV| between iterations.
    """
    case = case or load_ieee33()
    if loads is None:
        loads = case.loads_pu()
    _validate_loads(case, loads)
    if not (math.isfinite(abs(v_slack)) and abs(v_slack) > 0):
        raise ValueError("slack voltage must be finite and non-zero")

    kids = case.children_map()
    case.parent_map()
    branch_of = {br.to: br for br in case.branches}

    # Topological order (root -> leaves) and reverse (leaves -> root).
    order: list[int] = []
    stack = [case.slack_bus]
    while stack:
        b = stack.pop()
        order.append(b)
        stack.extend(kids[b])
    rev_order = list(reversed(order))

    v: dict[int, complex] = {b: complex(v_slack) for b in case.buses}
    v[case.slack_bus] = complex(v_slack)

    residual = float("inf")
    it = 0
    converged = False
    for it in range(1, max_iter + 1):  # noqa: B007 — `it` read after loop (iterations=it)
        # --- backward sweep: branch currents from load currents downstream ---
        i_branch: dict[int, complex] = {}  # keyed by child bus (= branch to child)
        for b in rev_order:
            if b == case.slack_bus:
                continue
            p, q = loads.get(b, (0.0, 0.0))
            vb = v[b]
            if abs(vb) < 1e-12:
                raise PowerFlowError("bus voltage collapsed to zero during sweep")
            # Load current drawn at bus: I = conj(S / V) = conj(S) / conj(V).
            i_load = (complex(p, q) / vb).conjugate()
            i_down = sum(i_branch.get(c, 0j) for c in kids[b])
            i_br = i_load + i_down
            i_branch[b] = i_br

        # --- forward sweep: update voltages downstream. Gauss-Seidel: the
        # parent is earlier in `order`, so v_new[parent] is already updated. ---
        v_new = dict(v)
        max_dv = 0.0
        for b in order:
            if b == case.slack_bus:
                continue
            br = branch_of[b]
            z = complex(br.r_pu, br.x_pu)
            v_new[b] = v_new[br.frm] - z * i_branch[b]
            max_dv = max(max_dv, abs(v_new[b] - v[b]))
        v = v_new
        residual = max_dv
        if max_dv < tol:
            converged = True
            break

    if not converged:
        raise PowerFlowError(
            f"BFS did not converge in {max_iter} iterations (residual={residual:.3e})"
        )

    # Losses: sum I^2 * R over branches (complex power loss = |I|^2 * Z).
    loss_mw = 0.0
    for b, i_br in i_branch.items():
        br = branch_of[b]
        loss_mw += (abs(i_br) ** 2) * br.r_pu  # pu on S_base
    loss_mw *= case.s_base_mva  # pu -> MW (3-phase base)

    v_mag = {b: abs(vv) for b, vv in v.items()}
    v_ang = {b: cmath.phase(vv) for b, vv in v.items()}
    return PowerFlowResult(
        converged=True,
        iterations=it,
        v_mag=v_mag,
        v_ang=v_ang,
        losses_mw=loss_mw,
        solver="backward_forward_sweep",
        residual=residual,
    )


def _build_ybus(case: IEEE33Case):
    n = case.n_buses
    y = [[0j for _ in range(n)] for _ in range(n)]
    for br in case.branches:
        f, t = br.frm - 1, br.to - 1
        z = complex(br.r_pu, br.x_pu)
        ys = 1.0 / z
        y[f][f] += ys
        y[t][t] += ys
        y[f][t] -= ys
        y[t][f] -= ys
    return y


def solve_newton_raphson(
    case: IEEE33Case | None = None,
    loads: dict[int, tuple[float, float]] | None = None,
    v_slack_mag: float = 1.0,
    tol: float = 1e-10,
    max_iter: int = 50,
) -> PowerFlowResult:
    """Newton-Raphson power flow in polar coordinates (cross-check solver)."""
    case = case or load_ieee33()
    if loads is None:
        loads = case.loads_pu()
    _validate_loads(case, loads)

    n = case.n_buses
    slack = case.slack_bus - 1
    ybus = _build_ybus(case)

    # Flat start.
    vm = [1.0] * n
    va = [0.0] * n
    vm[slack] = v_slack_mag
    va[slack] = 0.0

    # Specified net injection: load consumption -> injection = -load.
    p_spec = [0.0] * n
    q_spec = [0.0] * n
    for b, (p, q) in loads.items():
        p_spec[b - 1] = -p
        q_spec[b - 1] = -q

    pq_buses = [i for i in range(n) if i != slack]
    npv = len(pq_buses)
    residual = float("inf")
    it = 0
    converged = False

    for it in range(1, max_iter + 1):  # noqa: B007 — `it` read after loop (iterations=it)
        # Mismatches.
        p_calc = [0.0] * n
        q_calc = [0.0] * n
        for i in range(n):
            for j in range(n):
                g = ybus[i][j].real
                b = ybus[i][j].imag
                d = va[i] - va[j]
                p_calc[i] += vm[i] * vm[j] * (g * math.cos(d) + b * math.sin(d))
                q_calc[i] += vm[i] * vm[j] * (g * math.sin(d) - b * math.cos(d))

        dp = [p_spec[i] - p_calc[i] for i in pq_buses]
        dq = [q_spec[i] - q_calc[i] for i in pq_buses]
        mismatch = dp + dq
        residual = max((abs(m) for m in mismatch), default=0.0)
        if residual < tol:
            converged = True
            break

        # Jacobian blocks.
        j11 = [[0.0] * npv for _ in range(npv)]
        j12 = [[0.0] * npv for _ in range(npv)]
        j21 = [[0.0] * npv for _ in range(npv)]
        j22 = [[0.0] * npv for _ in range(npv)]
        # Jacobian entries. Rows: PQ-bus P mismatches then Q mismatches.
        # Cols: PQ-bus angle states then PQ-bus magnitude states. Slack is
        # fixed, so no columns exist for it. With theta_ij = va_i - va_j:
        #   dP_i/dVa_i = -Q_i - B_ii Vm_i^2 ; dP_i/dVm_i = P_i/Vm_i + G_ii Vm_i
        #   dQ_i/dVa_i =  P_i - G_ii Vm_i^2 ; dQ_i/dVm_i = Q_i/Vm_i - B_ii Vm_i
        #   j != i:
        #     dP_i/dVa_j = Vm_i Vm_j (G sin - B cos)
        #     dQ_i/dVa_j = -Vm_i Vm_j (G cos + B sin)
        #     dP_i/dVm_j = Vm_i (G cos + B sin)
        #     dQ_i/dVm_j = Vm_i (G sin - B cos)
        idx = {bus: k for k, bus in enumerate(pq_buses)}
        for i in pq_buses:
            ki = idx[i]
            for j in range(n):
                g = ybus[i][j].real
                b = ybus[i][j].imag
                d = va[i] - va[j]
                if i == j:
                    j11[ki][ki] = -q_calc[i] - b * vm[i] ** 2
                    j12[ki][ki] = p_calc[i] / vm[i] + g * vm[i]
                    j21[ki][ki] = p_calc[i] - g * vm[i] ** 2
                    j22[ki][ki] = q_calc[i] / vm[i] - b * vm[i]
                elif j in idx:
                    kj = idx[j]
                    sin_d, cos_d = math.sin(d), math.cos(d)
                    j11[ki][kj] = vm[i] * vm[j] * (g * sin_d - b * cos_d)
                    j21[ki][kj] = -vm[i] * vm[j] * (g * cos_d + b * sin_d)
                    j12[ki][kj] = vm[i] * (g * cos_d + b * sin_d)
                    j22[ki][kj] = vm[i] * (g * sin_d - b * cos_d)

        # Assemble full Jacobian and solve J * dx = mismatch.
        m = 2 * npv
        jac = [[0.0] * m for _ in range(m)]
        for r in range(npv):
            for c in range(npv):
                jac[r][c] = j11[r][c]
                jac[r][npv + c] = j12[r][c]
                jac[npv + r][c] = j21[r][c]
                jac[npv + r][npv + c] = j22[r][c]

        dx = _solve_linear(jac, mismatch)
        for k, bus in enumerate(pq_buses):
            va[bus] += dx[k]
            vm[bus] += dx[npv + k]
            if vm[bus] <= 0:
                raise PowerFlowError("non-positive voltage magnitude in NR iteration")

    if not converged:
        raise PowerFlowError(
            f"Newton-Raphson did not converge in {max_iter} iterations "
            f"(residual={residual:.3e})"
        )

    # Branch I^2 R losses (direct, avoids slack-injection bookkeeping).
    loss_pu = 0.0
    for br in case.branches:
        f, t = br.frm - 1, br.to - 1
        vf = cmath.rect(vm[f], va[f])
        vt = cmath.rect(vm[t], va[t])
        ys = 1.0 / complex(br.r_pu, br.x_pu)
        ibf = (vf - vt) * ys
        loss_pu += (abs(ibf) ** 2) * br.r_pu

    return PowerFlowResult(
        converged=True,
        iterations=it,
        v_mag={i + 1: vm[i] for i in range(n)},
        v_ang={i + 1: va[i] for i in range(n)},
        losses_mw=loss_pu * case.s_base_mva,
        solver="newton_raphson_polar",
        residual=residual,
    )


def _solve_linear(a: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting (small dense systems)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        if abs(m[piv][col]) < 1e-14:
            raise PowerFlowError("singular Jacobian")
        m[col], m[piv] = m[piv], m[col]
        div = m[col][col]
        for j in range(col, n + 1):
            m[col][j] /= div
        for r in range(n):
            if r == col:
                continue
            factor = m[r][col]
            if factor == 0.0:
                continue
            for j in range(col, n + 1):
                m[r][j] -= factor * m[col][j]
    return [m[i][n] for i in range(n)]


def compare_solvers(
    case: IEEE33Case | None = None,
    loads: dict[int, tuple[float, float]] | None = None,
    tol: float = 1e-7,
) -> tuple[PowerFlowResult, PowerFlowResult, float]:
    """Run both solvers and return (bfs, nr, max |dV| difference)."""
    r1 = solve_bfs(case, loads)
    r2 = solve_newton_raphson(case, loads)
    diff = max(abs(r1.v_mag[b] - r2.v_mag[b]) for b in r1.v_mag)
    if diff > tol:
        raise PowerFlowError(f"solver disagreement {diff:.3e} pu > tol {tol:.1e}")
    return r1, r2, diff
