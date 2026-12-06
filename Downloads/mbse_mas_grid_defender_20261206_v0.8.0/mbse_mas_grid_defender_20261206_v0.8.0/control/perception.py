"""Perception agent: freshness and validity checks for simulated measurements.

The perception agent never invents values. Every input is classified:

    ok | stale | missing | malformed | non_finite

Anything other than ``ok`` is excluded from decision-making (fail closed:
the decision agent must not act on it).
"""

from __future__ import annotations

from dataclasses import dataclass

from grid_sim.sensors import SensorSample, validate_sample


@dataclass
class PerceptionVerdict:
    t: float
    statuses: dict[str, str]          # sensor_id -> status
    values: dict[str, float]          # only 'ok' sensors appear

    @property
    def ok(self) -> bool:
        return all(s == "ok" for s in self.statuses.values())

    def require(self, sensor_id: str) -> float | None:
        """Return value if that sensor is ok, else None."""
        return self.values.get(sensor_id)


@dataclass
class PerceptionAgent:
    """Checks sensor samples at simulation time ``now``."""

    max_age_s: float = 1.0
    required: tuple = ()          # sensor ids that must be ok for a verdict 'complete'

    def evaluate(self, now: float, samples: dict[str, SensorSample]) -> PerceptionVerdict:
        statuses: dict[str, str] = {}
        values: dict[str, float] = {}
        for sid, sample in samples.items():
            status = validate_sample(sample, now, self.max_age_s)
            statuses[sid] = status
            if status == "ok":
                values[sid] = sample.value_pu  # type: ignore[assignment]
        return PerceptionVerdict(t=now, statuses=statuses, values=values)

    @staticmethod
    def all_ok(verdict: PerceptionVerdict, ids: list[str]) -> bool:
        return all(verdict.statuses.get(i) == "ok" for i in ids)
