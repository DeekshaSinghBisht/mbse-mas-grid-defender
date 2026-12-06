"""Simulated STATCOM-like device for bus 18 (SIMULATION ONLY).

SAFETY / PROVENANCE
-------------------
This is a hypothetical, fictional device model for research simulation. Its
parameters are illustrative baseline values, NOT manufacturer data, NOT
calibrated against any physical device, and NOT a validated representation of
any real STATCOM or of any WECC generic model family.

Parameters live in ``config/hypothetical_statcom.json`` (explicitly labeled
fictional). Units and sign conventions are documented there and below.

MODEL
-----
State: reactive output Q (MVAr), actuation queue for delayed commands.

1. A controller sets a voltage reference ``v_ref`` in [1.00, 1.05] pu
   (monotonic increase in the studied action family).
2. Droop: Q_desired = droop * (v_ref - v_meas), clipped to [q_min, q_max].
   droop = 3 MVAr/pu (e.g. error of 0.01 pu -> 0.03 MVAr).
   Sign: positive Q injects reactive power into the grid (capacitive support).
3. Commands take effect only after ``actuation_delay`` seconds (0.5 s).
4. The applied target then drives Q through a first-order lag
   (time constant ``tau_lag`` = 0.5 s) with a rate limit
   (``ramp_limit`` = 0.3 MVAr/s).
5. Output hard-limited to [0.0, 0.6] MVAr.

Simulation step is externally provided (approximately 0.25 s).

Notation: all times in seconds, Q in MVAr, voltages in pu.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "hypothetical_statcom.json"


class ActuatorUnavailable(RuntimeError):
    """Raised when the simulated actuator is in a failed/unavailable state."""


@dataclass
class StatcomConfig:
    """Hypothetical baseline configuration (fictional values).

    Mutable so experiments can inject a device_slowdown factor at runtime;
    all fields remain validated on construction and on each command.
    """

    device_id: str = "sim-statcom-bus18"
    bus: int = 18
    v_ref_min_pu: float = 1.00
    v_ref_max_pu: float = 1.05
    nominal_frequency_hz: float = 60.0
    actuation_delay_s: float = 0.5
    droop_mv_ar_per_pu: float = 3.0
    q_min_mv_ar: float = 0.0
    q_max_mv_ar: float = 0.6
    tau_lag_s: float = 0.5
    ramp_limit_mv_ar_s: float = 0.3
    simulation_step_s: float = 0.25
    labeled: str = "FICTIONAL / HYPOTHETICAL - not manufacturer data"

    def validate(self) -> None:
        for name in (
            "actuation_delay_s",
            "droop_mv_ar_per_pu",
            "tau_lag_s",
            "ramp_limit_mv_ar_s",
            "simulation_step_s",
            "nominal_frequency_hz",
        ):
            v = getattr(self, name)
            if not math.isfinite(v) or v <= 0:
                raise ValueError(f"{name} must be finite and > 0, got {v}")
        if not (math.isfinite(self.v_ref_min_pu) and math.isfinite(self.v_ref_max_pu)):
            raise ValueError("v_ref bounds must be finite")
        if self.v_ref_min_pu >= self.v_ref_max_pu:
            raise ValueError("v_ref_min must be < v_ref_max")
        if self.q_min_mv_ar > self.q_max_mv_ar:
            raise ValueError("q_min must be <= q_max")
        if self.bus <= 0:
            raise ValueError("bus must be positive")

    @classmethod
    def from_json(cls, path: Path = CONFIG_PATH) -> StatcomConfig:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        # Metadata keys start with '_' (label/provenance/units documentation).
        clean = {k: v for k, v in raw.items() if not k.startswith("_")}
        cfg = cls(**clean)
        cfg.validate()
        return cfg


def _finite(x: float, name: str) -> float:
    if not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise ValueError(f"{name} must be a finite number, got {x!r}")
    return float(x)


class SimulatedStatcom:
    """Discrete-time simulated STATCOM driving the plant's reactive injection."""

    def __init__(self, cfg: StatcomConfig | None = None, dt: float | None = None):
        self.cfg = cfg or StatcomConfig()
        self.cfg.validate()
        self.dt = _finite(dt if dt is not None else self.cfg.simulation_step_s, "dt")
        if self.dt <= 0:
            raise ValueError("dt must be > 0")
        self.v_ref = self.cfg.v_ref_min_pu
        self.q_out = 0.0  # MVAr currently injected
        self.time = 0.0
        self._pending: list[tuple[float, float]] = []  # (effective_time, v_ref)
        self.available = True
        self.last_cmd_accepted_at: float | None = None

    # ----- commands -------------------------------------------------------
    def set_reference(self, v_ref: float) -> None:
        """Queue a new voltage reference; applied after actuation delay."""
        if not self.available:
            raise ActuatorUnavailable("simulated actuator unavailable; command rejected")
        v_ref = _finite(v_ref, "v_ref")
        if not (self.cfg.v_ref_min_pu <= v_ref <= self.cfg.v_ref_max_pu):
            raise ValueError(
                f"v_ref {v_ref} outside [{self.cfg.v_ref_min_pu}, {self.cfg.v_ref_max_pu}]"
            )
        self._pending.append((self.time + self.cfg.actuation_delay_s, v_ref))
        self.last_cmd_accepted_at = self.time

    def set_available(self, ok: bool) -> None:
        """Simulated actuator health flag (fault injection helper)."""
        self.available = bool(ok)

    # ----- dynamics -------------------------------------------------------
    def step(self, v_meas_pu: float) -> float:
        """Advance one dt; return current Q injection (MVAr)."""
        v_meas_pu = _finite(v_meas_pu, "v_meas_pu")
        self.time += self.dt

        # Apply due references (monotonic application order).
        while self._pending and self._pending[0][0] <= self.time + 1e-12:
            _, ref = self._pending.pop(0)
            self.v_ref = ref

        # Droop target from current reference and measurement.
        q_des = self.cfg.droop_mv_ar_per_pu * (self.v_ref - v_meas_pu)
        q_des = min(max(q_des, self.cfg.q_min_mv_ar), self.cfg.q_max_mv_ar)

        if not self.available:
            # Failed actuator: output frozen (no further movement).
            return self.q_out

        # First-order lag toward target: q += (q_des - q) * dt / tau.
        q_next = self.q_out + (q_des - self.q_out) * (self.dt / self.cfg.tau_lag_s)
        # Ramp limit.
        max_step = self.cfg.ramp_limit_mv_ar_s * self.dt
        dq = q_next - self.q_out
        if dq > max_step:
            q_next = self.q_out + max_step
        elif dq < -max_step:
            q_next = self.q_out - max_step
        # Hard output limit.
        q_next = min(max(q_next, self.cfg.q_min_mv_ar), self.cfg.q_max_mv_ar)
        if not math.isfinite(q_next):
            raise ValueError("non-finite Q produced by device model")
        self.q_out = q_next
        return self.q_out

    @property
    def state(self) -> dict:
        return {
            "device_id": self.cfg.device_id,
            "bus": self.cfg.bus,
            "v_ref": self.v_ref,
            "q_out_mv_ar": self.q_out,
            "time": self.time,
            "available": self.available,
            "pending_commands": len(self._pending),
            "labeled": self.cfg.labeled,
        }
