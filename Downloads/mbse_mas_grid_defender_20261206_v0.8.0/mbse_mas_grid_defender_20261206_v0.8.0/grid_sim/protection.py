"""Illustrative voltage protection for the modeled bus-18 load (SIMULATION ONLY).

SAFETY / PROVENANCE
-------------------
This relay model is IDEALIZED and UNREVIEWED. It is not a representation of
any commercial relay, is not coordination-checked, and must not be used for
any real protection setting. Realistic protection coordination requires a
qualified power-systems engineer.

POLICY
------
- Trip the modeled bus-18 load when voltage remains below ``threshold_pu``
  (default 0.87 pu) for ``delay_s`` (default 0.5 s) continuously.
- When tripped: the bus-18 load is disconnected (P=Q=0) and the relay LATCHES.
- No automatic reclose. Restoration only via an explicit
  ``restore()`` call driven by a separately implemented (optional) simulated
  restoration policy.
- ``ProtectionConfig.inject_failure`` simulates a relay failure to trip
  (stuck breaker / failed relay) for fault-injection scenarios.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class ProtectionConfig:
    bus: int = 18
    threshold_pu: float = 0.87
    delay_s: float = 0.5
    labeled: str = "IDEALIZED, UNREVIEWED simulation relay - not a real setting"


@dataclass
class BusProtection:
    cfg: ProtectionConfig = field(default_factory=ProtectionConfig)
    tripped: bool = False
    trip_time: float | None = None
    failed: bool = False  # injection: relay will not trip
    _below_since: float | None = None
    _last_time: float = 0.0

    def __post_init__(self) -> None:
        if not math.isfinite(self.cfg.threshold_pu):
            raise ValueError("threshold_pu must be finite")
        if self.cfg.delay_s < 0 or not math.isfinite(self.cfg.delay_s):
            raise ValueError("delay_s must be finite and >= 0")

    def update(self, v_pu: float, t: float) -> bool:
        """Feed a voltage sample at time t. Returns True if a trip occurs now."""
        if not math.isfinite(v_pu):
            # Malformed measurement: relay does not trip on garbage; a real
            # relay would typically assert on loss-of-voltage; we keep the
            # idealized model conservative and do nothing.
            self._last_time = t
            return False
        if self.tripped:
            self._last_time = t
            return False
        if self.failed:
            self._last_time = t
            return False
        if v_pu < self.cfg.threshold_pu:
            if self._below_since is None:
                self._below_since = t
            if (t - self._below_since) >= self.cfg.delay_s - 1e-12:
                self.tripped = True
                self.trip_time = t
                self._below_since = None
                self._last_time = t
                return True
        else:
            self._below_since = None
        self._last_time = t
        return False

    def restore(self) -> None:
        """Explicit restoration (must be driven by a separate policy)."""
        self.tripped = False
        self.trip_time = None
        self._below_since = None

    @property
    def load_connected(self) -> bool:
        return not self.tripped
