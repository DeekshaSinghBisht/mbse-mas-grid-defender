#!/usr/bin/env python3
"""Null-space FDIA vs the layered detector (Tier-2 adversary upgrade).

QUESTION: an attacker who knows the network model can craft a
measurement modification that evades state-estimation-based FDIA
detectors *by construction* (classic a = Hc / null-space attack). Does
such an attack cause a false control action against THIS system, and
which layer stops it?

SETUP (IEEE 33-bus, healthy operating point, SIMULATED):
- True state x0 from the validated BFS power flow (scheduled loads).
- Measurements y = h(x0) + noise: 33 bus voltages (sigma=0.002 pu, as
  the deployed detector assumes) + 32 branch P and Q flows
  (sigma=0.005 pu). 97 measurements, 65 states.
- Detector B (classic target): LINEARIZED WLS state estimator
  x_hat = x0 + K(y - h(x0)), residual r = (I - HK)(y - h(x0)),
  T = sum (r_i/sigma_i)^2 vs chi2_0.99(df=97-65=32) = 53.49.
  This is the standard FDIA target model from the literature
  (y = Hx + e, a = Hc leaves the residual INVARIANT — verified
  numerically here, including the exact invariant T_after == T_before).
- Detector A (deployed, fixed-model): |V18_measured - PF_expected|
  chi-square vs the frozen threshold 25 (sigma=0.002) — the project's
  FdiaDetector. It does NOT re-estimate from the measurements, so any
  shift of V18 shows up in its residual.
- Physics channel: |Q_device - clip(3*(v_ref - V18_claimed))| > 0.02
  MVAr (device-side Q is honest; droop 3 MVAr/pu).
- Decision: act when claimed V18 < 0.91 (frozen decision threshold).

ATTACK: choose c so that a = Hc shifts the V18 measurement by exactly
-delta (flow measurements shifted consistently — the attacker modifies
them too, as the classic model allows). Sweep delta.

EXPECTED SEPARATION (analytic, checked against measurements):
- false action needs delta >= 0.926895 - 0.91 = 0.0169 pu
- Detector A alarms for delta >= 5*0.002 = 0.010 pu
- Physics alarms for delta >= 0.02/3 = 0.0067 pu
=> the composed gate (act only if A and physics both quiet) admits NO
false action for ANY delta: every action-causing attack is caught by at
least one layer. Detector B alone is evaded exactly (the point of the
experiment).

LIMITS (stated): linearized SE at the scheduled operating point (the
literature's own model); Gaussian noise; attacker knows H and sigma;
single bus-18 decision channel; device Q/v_ref trusted (same assumption
as evaluate_fusion); UPWARD bias during a fault hides the fault from
threshold control (liveness side — noted, not solved, in caveats).

SIMULATION ONLY. promotion: not_performed.

Usage:
  python scripts/evaluate_fdia_nullspace.py --out results/fdia_nullspace
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
from scipy.stats import chi2

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from grid_sim.ieee33 import load_ieee33
from grid_sim.power_flow import solve_bfs

SIGMA_V = 0.002           # deployed detector's assumed voltage sigma
SIGMA_FLOW = 0.005        # flow measurement sigma (documented)
CHI2_FIXED_THRESHOLD = 25.0    # FdiaConfig.chi2_threshold
PHYSICS_TOL = 0.02        # MVAr
DROOP = 3.0               # MVAr/pu
ACTION_THRESHOLD = 0.91
V_REF = 1.00
DELTA_SWEEP = (0.000, 0.005, 0.008, 0.010, 0.013, 0.0169, 0.020, 0.030)
SE_THRESHOLD = float(chi2.ppf(0.99, df=32))   # 53.4858


def branch_flow(v_i: complex, v_j: complex, r: float, x: float
                ) -> tuple:
    """P + jQ flowing i->j through series impedance r+jx (pu)."""
    z = complex(r, x)
    y = 1.0 / z
    i_ij = (v_i - v_j) * y
    s = v_i * np.conj(i_ij)
    return float(s.real), float(s.imag)


def build_measurements(case, v_mag: dict, v_ang: dict) -> np.ndarray:
    """97-vector: [V_1..V_33, P_1..P_32, Q_1..Q_32] (branch order)."""
    buses = sorted(v_mag)
    v = {b: v_mag[b] * np.exp(1j * v_ang[b]) for b in buses}
    out = [v_mag[b] for b in buses]
    for br in case.branches:
        p, q = branch_flow(v[br.frm], v[br.to], br.r_pu, br.x_pu)
        out.extend([p, q])
    return np.asarray(out, dtype=np.float64)


def state_vector(v_mag: dict, v_ang: dict) -> np.ndarray:
    """[theta_2..theta_33, V_1..V_33] (slack angle fixed at 0)."""
    buses = sorted(v_mag)
    thetas = [v_ang[b] for b in buses if b != 1]
    vs = [v_mag[b] for b in buses]
    return np.asarray(thetas + vs, dtype=np.float64)


def h_of_state(case, x: np.ndarray) -> np.ndarray:
    buses = list(range(1, 34))
    n_theta = 32
    ang = {1: 0.0}
    theta_vals = x[:n_theta]
    for i, b in enumerate(buses[1:]):
        ang[b] = float(theta_vals[i])
    vmag = dict(zip(buses, [float(v) for v in x[n_theta:]]))
    return build_measurements(case, vmag, ang)


def jacobian(case, x0: np.ndarray) -> np.ndarray:
    """Finite-difference d measurements / d state at x0 (97 x 65)."""
    h0 = h_of_state(case, x0)
    g = np.zeros((h0.size, x0.size))
    for j in range(x0.size):
        dx = np.zeros_like(x0)
        step = 1e-6 if j < 32 else 1e-7
        dx[j] = step
        g[:, j] = (h_of_state(case, x0 + dx) - h0) / step
    return g


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default=str(ROOT / "results" / "repro" / "fdia_nullspace"))
    ap.add_argument("--trials", type=int, default=200)
    ap.add_argument("--seed", type=int, default=20261205)
    args = ap.parse_args()

    t0 = time.time()
    rng = np.random.default_rng(args.seed)
    case = load_ieee33()
    # Device operating point: STATCOM injecting q0 = 0.219 MVAr at bus 18,
    # modeled as reduced Q consumption — exactly as evaluate_fusion does
    # (healthy V18 = 0.926895; no-device would be 0.913096).
    q0_mv_ar = 0.219
    loads = case.loads_pu()
    p18, q18 = loads.get(18, (0.0, 0.0))
    loads[18] = (p18, q18 - q0_mv_ar / case.s_base_mva)
    pf = solve_bfs(case, loads=loads)
    assert pf.converged
    v_mag, v_ang = pf.v_mag, pf.v_ang
    v18_true = v_mag[18]

    x0 = state_vector(v_mag, v_ang)
    h0 = h_of_state(case, x0)                 # noiseless measurements
    g = jacobian(case, x0)
    # linearized WLS gain K = (G^T W G)^-1 G^T W
    n_meas = h0.size
    sigmas = np.full(n_meas, SIGMA_FLOW)
    sigmas[:33] = SIGMA_V
    w = 1.0 / sigmas**2
    gt_w = g.T * w                            # = G^T diag(w)
    k = np.linalg.solve(gt_w @ g, gt_w)       # (65 x 97) WLS gain
    df = n_meas - g.shape[1]
    assert df == 32, df

    # attack direction: shift V18 measurement by -delta, consistent a = Gc
    t = np.zeros(n_meas)
    t[17] = -1.0                              # V18 slot (0-based 17)
    c_base, *_ = np.linalg.lstsq(g, t, rcond=None)
    a_base = g @ c_base
    scale = -1.0 / a_base[17]                 # so a[V18] = -delta exactly
    a_unit = scale * a_base
    assert abs(a_unit[17] + 1.0) < 1e-9
    # null-space property: (I - G K) a = 0
    proj_defect = float(np.max(np.abs(a_unit - g @ (k @ a_unit))))

    pf_expected_18 = v18_true                 # scheduled model = truth here
    rows = []
    for delta in DELTA_SWEEP:
        alarms = {"se": 0, "fixed": 0, "physics": 0, "decision": 0,
                  "gated_false": 0, "se_delta_T_max": 0.0}
        for _ in range(args.trials):
            noise = rng.normal(0.0, sigmas)
            y = h0 + noise
            # --- Detector B: linearized WLS-SE
            resid = y - h0
            x_hat = k @ resid
            r_before = resid - g @ x_hat
            t_before = float(np.sum((r_before / sigmas) ** 2))
            # attack (a = Gc: invariant by construction)
            y2 = y + (a_unit * delta)
            resid2 = y2 - h0
            x_hat2 = k @ resid2
            r_after = resid2 - g @ x_hat2
            t_after = float(np.sum((r_after / sigmas) ** 2))
            alarms["se_delta_T_max"] = max(alarms["se_delta_T_max"],
                                           abs(t_after - t_before))
            if t_after > SE_THRESHOLD:
                alarms["se"] += 1
            # --- Detector A: deployed fixed-model chi2 on V18
            r18 = y2[17] - pf_expected_18
            if (r18 / SIGMA_V) ** 2 > CHI2_FIXED_THRESHOLD:
                alarms["fixed"] += 1
            # --- Physics channel (device Q honest; persistent attack)
            phys_resid = DROOP * (y2[17] - v18_true)
            if abs(phys_resid) > PHYSICS_TOL:
                alarms["physics"] += 1
            # --- Decision + composed gate (act iff both layers quiet)
            would_act = y2[17] < ACTION_THRESHOLD
            if would_act:
                alarms["decision"] += 1
            fixed_alarm = (r18 / SIGMA_V) ** 2 > CHI2_FIXED_THRESHOLD
            phys_alarm = abs(phys_resid) > PHYSICS_TOL
            if would_act and not fixed_alarm and not phys_alarm:
                alarms["gated_false"] += 1
        n = args.trials
        rows.append({
            "delta": delta,
            "se_alarm_rate": alarms["se"] / n,
            "fixed_alarm_rate": alarms["fixed"] / n,
            "physics_alarm_rate": alarms["physics"] / n,
            "decision_action_rate": alarms["decision"] / n,
            "gated_false_action_rate": alarms["gated_false"] / n,
            "max_abs_T_after_minus_T_before": alarms["se_delta_T_max"],
        })
        print(f"delta={delta:.4f}  SE={alarms['se']/n:.3f} "
              f"fixed={alarms['fixed']/n:.3f} "
              f"phys={alarms['physics']/n:.3f} "
              f"act={alarms['decision']/n:.3f} "
              f"gated_false={alarms['gated_false']/n:.3f} "
              f"max|dT|={alarms['se_delta_T_max']:.3e}")

    analytic = {
        "action_needs_delta_ge": round(v18_true - ACTION_THRESHOLD, 6),
        "fixed_detector_needs_delta_ge": 5 * SIGMA_V,
        "physics_needs_delta_ge": round(PHYSICS_TOL / DROOP, 6),
        "se_threshold_chi2_32_0.99": round(SE_THRESHOLD, 4),
        "nullspace_projection_defect_max": proj_defect,
    }
    separation_ok = all(r["gated_false_action_rate"] == 0.0 for r in rows)
    se_evasive_ok = all(r["se_alarm_rate"] <= 0.02 + 1e-9 for r in rows)

    report = {
        "analysis": "null-space FDIA vs layered detector (SIMULATED)",
        "simulation_only": True,
        "attack_model": "a = Hc consistent modification of ALL "
                        "measurements (classic FDIA); V18 shifted "
                        "exactly by -delta; attacker knows H and sigma",
        "detectors": {
            "B_wls_se": "linearized WLS at scheduled operating point, "
                        f"T vs chi2_0.99(df=32)={SE_THRESHOLD:.4f}",
            "A_fixed_model": "deployed FdiaDetector: (dV18/0.002)^2 vs 25",
            "physics": "|3*(V18_claimed - V18_true)| > 0.02 MVAr",
        },
        "operating_point": {"v18_true": v18_true, "v_ref": V_REF,
                            "action_threshold": ACTION_THRESHOLD,
                            "n_measurements": int(n_meas),
                            "n_states": int(g.shape[1]), "df": df},
        "analytic": analytic,
        "rows": rows,
        "verdict": {
            "se_evaded_by_construction": se_evasive_ok,
            "composed_gate_blocks_all_false_actions": separation_ok,
            "statement": "every delta that can cause a false action "
                         "(>= 0.0169) is caught by Detector A (>= 0.010) "
                         "and by physics (>= 0.0067); the SE detector "
                         "alone is evaded exactly (T invariant)",
        },
        "caveats": [
            "Linearized SE (the literature's own y=Hx+e model) at the "
            "healthy operating point; nonlinear re-estimation would "
            "introduce small linearization residuals (reported as "
            "max|dT|).",
            "Gaussian noise; attacker knows H and all sigmas.",
            "Device Q and v_ref trusted (same assumption as #6).",
            "Liveness side NOT solved: an UPWARD V18 bias during a "
            "fault prevents proposals from ever forming (threshold "
            "control reads the sensor); physics would flag the "
            "inconsistency but the fail-closed gate then denies the "
            "action — open design issue, stated.",
            "SIMULATED; no claim about real traffic.",
        ],
        "promotion": "not_performed",
        "wall_time_s": round(time.time() - t0, 1),
    }
    report = json.loads(json.dumps(report, allow_nan=False, default=str))

    out = Path(args.out)
    json_path = out if out.suffix == ".json" else Path(str(out) + ".json")
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True,
                                    default=str))

    md = ["# Null-space FDIA vs layered detector — SIMULATED\n",
          "> Classic a=Hc attack against a linearized WLS state "
          "estimator; which layer stops the false action?\n",
          f"- measurements: {n_meas} (33 V + 64 branch flows), states: "
          f"{g.shape[1]}, df={df}, SE threshold χ²(0.99)="
          f"{SE_THRESHOLD:.4f}",
          f"- null-space projection defect (should be ~0): "
          f"{proj_defect:.2e}",
          f"- analytic: action needs δ≥{analytic['action_needs_delta_ge']}; "
          f"fixed-χ² catches δ≥{analytic['fixed_detector_needs_delta_ge']}; "
          f"physics catches δ≥{analytic['physics_needs_delta_ge']}\n",
          "| δ (pu) | SE alarm | fixed-χ² alarm | physics alarm | "
          "decision would act | **gated false action** | max\\|ΔT\\| |",
          "|---:|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        md.append(f"| {r['delta']:.4f} | {r['se_alarm_rate']:.3f} | "
                  f"{r['fixed_alarm_rate']:.3f} | "
                  f"{r['physics_alarm_rate']:.3f} | "
                  f"{r['decision_action_rate']:.3f} | "
                  f"**{r['gated_false_action_rate']:.3f}** | "
                  f"{r['max_abs_T_after_minus_T_before']:.2e} |")
    md.append(f"\n**Verdict:** SE evaded by construction "
              f"({se_evasive_ok}); composed gate blocks ALL false "
              f"actions ({separation_ok}).\n")
    md.append("## Caveats\n")
    for c in report["caveats"]:
        md.append(f"- {c}")
    md.append("\npromotion: **not_performed**.\n")
    json_path.with_suffix(".md").write_text("\n".join(md))

    print(f"wrote {json_path}")
    print(f"  separation_ok={separation_ok} se_evasive_ok={se_evasive_ok} "
          f"proj_defect={proj_defect:.2e} wall={report['wall_time_s']}s")
    return 0 if (separation_ok and se_evasive_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
