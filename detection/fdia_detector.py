"""Transparent false-data-injection (FDIA) detection baseline (SIMULATION ONLY).

Method (documented, simple, auditable):

1. Input validation - every observation must be present, finite and fresh.
   Missing / stale / malformed inputs produce status "unscored" (never a
   silent "healthy").
2. Model-residual check - expected voltages are computed from a power-flow
   solve using the *scheduled/known* loads; the residual
   r = V_measured - V_expected is tested with a chi-square-style statistic
   T = sum((r_i / sigma_i)^2) against a frozen threshold.
3. Primary-vs-reference consistency check - |V_primary - V_reference| at the
   monitored bus against a frozen tolerance.

IMPORTANT CAVEATS (documented, not solved):
- A detector alert is NOT an authorization to act.
- Two sensors with different identifiers are not assumed independent; a
  common bias source can defeat the consistency check. A coordinated attack
  that fakes consistent measurements across all monitored channels (classic
  FDIA against the residual test) can evade this baseline - see
  docs/threat_model.md.
- Signing or authenticating a false measurement does not make it true.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from grid_sim.ieee33 import load_ieee33
from grid_sim.power_flow import solve_bfs


@dataclass(frozen=True)
class FdiaConfig:
    sigma_pu: float = 0.002            # assumed measurement sigma per bus
    chi2_threshold: float = 25.0       # frozen detection threshold (sum of squares)
    ref_tolerance_pu: float = 0.01     # primary/reference agreement tolerance
    max_age_s: float = 1.0             # freshness bound
    monitored_buses: tuple = (18,)


@dataclass
class FdiaDetector:
    cfg: FdiaConfig = field(default_factory=FdiaConfig)
    _case: object = field(default=None, repr=False)

    def __post_init__(self) -> None:
        if not (math.isfinite(self.cfg.sigma_pu) and self.cfg.sigma_pu > 0):
            raise ValueError("sigma_pu must be finite and > 0")
        if not (math.isfinite(self.cfg.chi2_threshold) and self.cfg.chi2_threshold > 0):
            raise ValueError("chi2_threshold must be finite and > 0")
        if not (math.isfinite(self.cfg.ref_tolerance_pu) and self.cfg.ref_tolerance_pu >= 0):
            raise ValueError("ref_tolerance_pu must be finite and >= 0")
        self._case = load_ieee33()

    # ------------------------------------------------------------------
    def evaluate(
        self,
        measured: dict[int, float | None],
        now: float,
        sample_times: dict[int, float],
        loads_pu: dict[int, tuple],
        primary_bus18: float | None = None,
        primary_time: float | None = None,
        reference: float | None = None,
        reference_time: float | None = None,
    ) -> dict:
        """Run both checks. Returns a dict with status and details.

        status: 'ok' | 'alert' | 'unscored'
        """
        # --- validation of monitored measurements ---
        residuals = []
        for bus in self.cfg.monitored_buses:
            v = measured.get(bus)
            t = sample_times.get(bus)
            if v is None:
                return {"status": "unscored", "reason": f"missing:bus{bus}",
                        "chi2": None, "consistency": None}
            if not math.isfinite(v):
                return {"status": "unscored", "reason": f"non_finite:bus{bus}",
                        "chi2": None, "consistency": None}
            if t is None or now - t > self.cfg.max_age_s:
                return {"status": "unscored", "reason": f"stale:bus{bus}",
                        "chi2": None, "consistency": None}
            residuals.append((bus, v))

        # --- expected voltages from power flow with scheduled loads ---
        try:
            pf = solve_bfs(self._case, loads=loads_pu)
        except Exception as exc:  # solver failure => unscored, never healthy
            return {"status": "unscored", "reason": f"power_flow_failed:{exc}",
                    "chi2": None, "consistency": None}

        chi2 = 0.0
        per_bus = {}
        for bus, v in residuals:
            r = v - pf.v_mag[bus]
            w = (r / self.cfg.sigma_pu) ** 2
            chi2 += w
            per_bus[bus] = {"expected": pf.v_mag[bus], "measured": v, "residual": r, "weight": w}

        # --- primary vs reference consistency (bus 18) ---
        consistency = None
        consistency_alert = False
        consistency_status = "not_evaluated"
        if primary_bus18 is None or reference is None:
            # Reference channel missing: consistency check cannot run.
            # The residual check still applies; note the gap explicitly.
            consistency_status = "reference_missing"
        else:
            if not (math.isfinite(primary_bus18) and math.isfinite(reference)):
                consistency_status = "malformed"
                consistency_alert = True  # fail closed: malformed pair => alert
            elif primary_time is None or reference_time is None or \
                    now - primary_time > self.cfg.max_age_s or \
                    now - reference_time > self.cfg.max_age_s:
                consistency_status = "stale"
                # Stale pair: cannot corroborate; treated as unscored element.
            else:
                consistency = abs(primary_bus18 - reference)
                consistency_status = "ok"
                consistency_alert = consistency > self.cfg.ref_tolerance_pu

        chi2_alert = chi2 > self.cfg.chi2_threshold

        if chi2_alert or consistency_alert:
            status = "alert"
        elif consistency_status in ("stale", "reference_missing"):
            # Residual check passed but corroboration unavailable.
            status = "unscored" if consistency_status == "stale" else "ok"
            if consistency_status == "stale":
                return {"status": status, "reason": "reference_stale",
                        "chi2": chi2, "consistency": None,
                        "per_bus": per_bus, "consistency_status": consistency_status}
        else:
            status = "ok"

        return {
            "status": status,
            "chi2": chi2,
            "chi2_threshold": self.cfg.chi2_threshold,
            "chi2_alert": chi2_alert,
            "consistency": consistency,
            "consistency_status": consistency_status,
            "consistency_alert": consistency_alert,
            "per_bus": per_bus,
        }
