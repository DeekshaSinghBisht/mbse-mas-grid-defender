"""Simulated voltage sensors with bias, noise, staleness and dropout (SIMULATION ONLY).

SAFETY: These are simulated measurement channels. A sensor identifier is not
evidence of physical independence: two channels with different ids may still
share a common bias source. The reference channel is caller-supplied and not
authenticated or guaranteed independent.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field


@dataclass(frozen=True)
class SensorSample:
    sensor_id: str
    bus: int
    value_pu: float | None  # None = dropout / no measurement
    t: float
    fresh: bool
    malformed: bool = False


@dataclass
class VoltageSensor:
    sensor_id: str
    bus: int
    noise_std: float = 0.001
    bias_pu: float = 0.0
    max_age_s: float = 1.0
    rng_seed: int | None = None
    # runtime state
    last_value: float | None = None
    last_t: float | None = None
    dropout_active: bool = False
    forced_malformed: bool = False
    freeze_active: bool = False  # channel stops updating: value AND timestamp stick
    _rng: random.Random = field(default=None, repr=False)  # type: ignore

    def __post_init__(self) -> None:
        if not math.isfinite(self.noise_std) or self.noise_std < 0:
            raise ValueError("noise_std must be finite and >= 0")
        if not math.isfinite(self.bias_pu):
            raise ValueError("bias_pu must be finite")
        if self.max_age_s <= 0:
            raise ValueError("max_age_s must be > 0")
        self._rng = random.Random(self.rng_seed)

    def measure(self, true_v_pu: float, t: float) -> SensorSample:
        """Sample the simulated channel at time t."""
        if self.freeze_active:
            # Channel frozen: last value and last timestamp keep sticking, so
            # downstream freshness checks will eventually mark it stale.
            stuck_t = self.last_t if self.last_t is not None else t
            return SensorSample(
                self.sensor_id, self.bus, self.last_value, stuck_t,
                fresh=False, malformed=False,
            )
        if self.forced_malformed:
            self.last_value = None
            self.last_t = t
            return SensorSample(self.sensor_id, self.bus, None, t, fresh=True, malformed=True)
        if self.dropout_active:
            self.last_value = None
            self.last_t = t
            return SensorSample(self.sensor_id, self.bus, None, t, fresh=True, malformed=False)
        if not math.isfinite(true_v_pu):
            # Upstream produced garbage: propagate as malformed, never as a number.
            self.last_value = None
            self.last_t = t
            return SensorSample(self.sensor_id, self.bus, None, t, fresh=True, malformed=True)
        noise = self._rng.gauss(0.0, self.noise_std)
        val = true_v_pu + self.bias_pu + noise
        if not math.isfinite(val):
            self.last_value = None
            self.last_t = t
            return SensorSample(self.sensor_id, self.bus, None, t, fresh=True, malformed=True)
        self.last_value = val
        self.last_t = t
        return SensorSample(self.sensor_id, self.bus, val, t, fresh=True, malformed=False)

    def set_bias(self, bias_pu: float) -> None:
        if not math.isfinite(bias_pu):
            raise ValueError("bias_pu must be finite")
        self.bias_pu = bias_pu

    def set_dropout(self, active: bool) -> None:
        self.dropout_active = bool(active)


def is_fresh(sample: SensorSample, now: float, max_age_s: float) -> bool:
    """Freshness check used by the perception layer."""
    if sample.value_pu is None or sample.malformed:
        return False
    age = now - sample.t
    return sample.fresh and age <= max_age_s + 1e-12


def validate_sample(sample: SensorSample, now: float, max_age_s: float) -> str:
    """Return 'ok' or a rejection reason (fail-closed validity check)."""
    if sample.malformed:
        return "malformed"
    if sample.value_pu is None:
        return "missing"
    if not math.isfinite(sample.value_pu):
        return "non_finite"
    if now - sample.t > max_age_s + 1e-12:
        return "stale"
    return "ok"


@dataclass
class SensorFrame:
    """A bundle of sensor samples plus their validity verdicts at time t."""

    t: float
    samples: dict[str, SensorSample]
    verdicts: dict[str, str]  # sensor_id -> ok|stale|missing|malformed|non_finite

    @property
    def ok_ids(self) -> list[str]:
        return [sid for sid, v in self.verdicts.items() if v == "ok"]

    def value(self, sid: str) -> float | None:
        if self.verdicts.get(sid) != "ok":
            return None
        return self.samples[sid].value_pu
