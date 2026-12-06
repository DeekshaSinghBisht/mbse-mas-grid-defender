"""Power-flow tests: convergence, canonical values, solver agreement, inputs."""


import pytest

from grid_sim.ieee33 import Z_BASE_OHM, load_ieee33
from grid_sim.power_flow import (
    PowerFlowError,
    compare_solvers,
    solve_bfs,
    solve_newton_raphson,
)


def test_base_values():
    case = load_ieee33()
    assert case.n_buses == 33
    assert len(case.branches) == 32
    p = sum(v[0] for v in case.base_load_pu.values())
    q = sum(v[1] for v in case.base_load_pu.values())
    assert round(p * 10000) == 3715  # kW
    assert round(q * 10000) == 2300  # kVAr
    assert Z_BASE_OHM == pytest.approx(12.66 ** 2 / 10.0)


def test_bfs_converges_and_matches_canonical_results():
    r = solve_bfs()
    assert r.converged
    assert r.iterations < 50
    vmin_bus = min(r.v_mag, key=r.v_mag.get)
    assert vmin_bus == 18
    # Canonical published base case: Vmin = 0.9131 pu at bus 18, Ploss ~202.67 kW.
    assert r.v_mag[18] == pytest.approx(0.9131, abs=5e-4)
    assert r.losses_mw * 1000 == pytest.approx(202.67, abs=1.0)
    # Slack exact.
    assert r.v_mag[1] == pytest.approx(1.0)


def test_slack_angle_zero_and_radial_topology():
    case = load_ieee33()
    parents = case.parent_map()
    assert parents[18] == 17          # main feeder ends at 18
    assert parents[19] == 2           # lateral off bus 2
    assert parents[23] == 3           # lateral off bus 3
    assert parents[26] == 6           # lateral off bus 6
    assert parents[33] == 32
    r = solve_bfs()
    assert r.v_ang[1] == pytest.approx(0.0)


def test_newton_raphson_agrees_with_bfs():
    _, _, diff = compare_solvers()
    assert diff < 1e-7


def test_nr_solo_convergence():
    r = solve_newton_raphson()
    assert r.converged
    assert r.iterations <= 10
    assert r.v_mag[18] == pytest.approx(solve_bfs().v_mag[18], abs=1e-7)


def test_load_scaling_lowers_voltage():
    case = load_ieee33()
    r1 = solve_bfs()
    r2 = solve_bfs(loads=case.loads_pu({18: 5.0}))
    assert r2.v_mag[18] < r1.v_mag[18] - 0.02


def test_source_sag_lowers_all_voltages():
    r = solve_bfs(v_slack=0.95 + 0j)
    assert r.v_mag[18] < solve_bfs().v_mag[18]
    assert r.v_mag[2] < 1.0


def test_nonfinite_load_rejected():
    load_ieee33()
    with pytest.raises(ValueError):
        solve_bfs(loads={18: (float("nan"), 0.0)})
    with pytest.raises(ValueError):
        solve_bfs(loads={18: (0.0, float("inf"))})


def test_unknown_bus_load_rejected():
    load_ieee33()
    with pytest.raises(ValueError):
        solve_bfs(loads={99: (0.01, 0.01)})


def test_bad_slack_rejected():
    with pytest.raises(ValueError):
        solve_bfs(v_slack=0j)


def test_singular_heavy_load_fails_loudly():
    # Absurd load: solver must raise, not silently return garbage.
    case = load_ieee33()
    with pytest.raises(PowerFlowError):
        solve_bfs(loads=case.loads_pu({18: 5000.0}), max_iter=30)


def test_reactive_injection_raises_voltage():
    """Reducing net Q consumption (STATCOM-style) must raise V18."""
    case = load_ieee33()
    base = case.loads_pu()
    r0 = solve_bfs(loads=base)
    loads2 = dict(base)
    p18, q18 = loads2[18]
    loads2[18] = (p18, q18 - 0.05)  # 0.5 MVAr injected on 10 MVA base
    r1 = solve_bfs(loads=loads2)
    assert r1.v_mag[18] > r0.v_mag[18]


def test_deficit_physics_monotonic_in_load():
    case = load_ieee33()
    vs = [solve_bfs(loads=case.loads_pu({18: m})).v_mag[18] for m in (2, 4, 6)]
    assert vs[0] > vs[1] > vs[2]
