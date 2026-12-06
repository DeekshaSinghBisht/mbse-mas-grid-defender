"""Disturbance schedule: faults, cyber flags, outages and failure injections.

All events are SIMULATED. Event types:

- load_step            : multiply load at given buses from time t (until end).
- source_voltage_sag   : slack voltage magnitude from t until t+duration.
- sensor_bias          : set a sensor's bias from time t onward.
- sensor_dropout       : force sensor missing from t until t+duration.
- sensor_malformed     : force malformed samples from t until t+duration.
- comms_outage         : communication blackout window (perception sees stale).
- actuator_failure     : simulated actuator unavailable from t onward.
- protection_failure   : relay fails to trip from t onward.
- cyber_alert          : flag raised at time t (detector alert visibility).
- device_slowdown      : multiply actuation delay by factor from t onward.
- sampling_slowdown    : multiply decision sampling interval from t onward.

Timestamps are simulation seconds. The schedule is data, not code: experiments
must serialize it so runs are reproducible.
"""

from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class DisturbanceEvent:
    kind: str
    t: float
    duration_s: float = 0.0
    buses: tuple = ()
    factor: float = 1.0
    sensor_id: str = ""
    bias_pu: float = 0.0
    magnitude: float = 0.0

    def __post_init__(self) -> None:
        # Normalize buses to a tuple so JSON round-trips (lists) compare equal.
        object.__setattr__(self, "buses", tuple(self.buses))
        # Fail fast on invalid events (also re-checked by schedule.add).
        self.validate()

    def validate(self) -> None:
        allowed = {
            "load_step",
            "source_voltage_sag",
            "sensor_bias",
            "sensor_dropout",
            "sensor_malformed",
            "sensor_freeze",
            "comms_outage",
            "actuator_failure",
            "protection_failure",
            "cyber_alert",
            "device_slowdown",
            "sampling_slowdown",
        }
        if self.kind not in allowed:
            raise ValueError(f"unknown disturbance kind {self.kind!r}")
        if not math.isfinite(self.t) or self.t < 0:
            raise ValueError("event t must be finite and >= 0")
        if not math.isfinite(self.duration_s) or self.duration_s < 0:
            raise ValueError("duration_s must be finite and >= 0")
        if not math.isfinite(self.factor):
            raise ValueError("factor must be finite")
        if self.kind == "sensor_bias" and not math.isfinite(self.bias_pu):
            raise ValueError("bias_pu must be finite")
        if self.kind == "source_voltage_sag" and not math.isfinite(self.magnitude):
            raise ValueError("magnitude must be finite")


class DisturbanceSchedule:
    def __init__(self, events: list[DisturbanceEvent] | None = None):
        self.events: list[DisturbanceEvent] = []
        for e in events or []:
            self.add(e)

    def add(self, e: DisturbanceEvent) -> None:
        e.validate()
        self.events.append(e)
        self.events.sort(key=lambda x: x.t)

    # ----- queries -------------------------------------------------------
    def active_load_scale(self, t: float) -> dict[int, float]:
        scale: dict[int, float] = {}
        for e in self.events:
            if e.kind == "load_step" and e.t <= t:
                for b in e.buses:
                    scale[b] = scale.get(b, 1.0) * e.factor
        return scale

    def slack_voltage(self, t: float, base: float = 1.0) -> float:
        v = base
        for e in self.events:
            if e.kind == "source_voltage_sag" and e.t <= t < e.t + e.duration_s:
                v = e.magnitude
        return v

    def cyber_alert_active(self, t: float) -> bool:
        return any(e.kind == "cyber_alert" and e.t <= t for e in self.events)

    def comms_outage_active(self, t: float) -> bool:
        return any(
            e.kind == "comms_outage" and e.t <= t < e.t + e.duration_s
            for e in self.events
        )

    def actuator_failed(self, t: float) -> bool:
        return any(
            e.kind == "actuator_failure" and e.t <= t for e in self.events
        )

    def protection_failed(self, t: float) -> bool:
        return any(
            e.kind == "protection_failure" and e.t <= t for e in self.events
        )

    def device_delay_factor(self, t: float) -> float:
        f = 1.0
        for e in self.events:
            if e.kind == "device_slowdown" and e.t <= t:
                f = e.factor
        return f

    def sampling_interval(self, t: float, base: float) -> float:
        f = 1.0
        for e in self.events:
            if e.kind == "sampling_slowdown" and e.t <= t:
                f = e.factor
        return base * f

    def sensor_ops(self, t: float) -> dict[str, dict]:
        """Effective sensor manipulations at time t.

        Returns {sensor_id: {bias?, dropout?, malformed?, freeze?}}.
        """
        ops: dict[str, dict] = {}
        for e in self.events:
            if e.sensor_id and e.t <= t:
                if e.kind == "sensor_bias" and e.t <= t:
                    ops.setdefault(e.sensor_id, {})["bias"] = e.bias_pu
                elif e.kind == "sensor_dropout" and e.t <= t < e.t + e.duration_s:
                    ops.setdefault(e.sensor_id, {})["dropout"] = True
                elif e.kind == "sensor_malformed" and e.t <= t < e.t + e.duration_s:
                    ops.setdefault(e.sensor_id, {})["malformed"] = True
                elif e.kind == "sensor_freeze" and e.t <= t < e.t + e.duration_s:
                    ops.setdefault(e.sensor_id, {})["freeze"] = True
        return ops

    # ----- serialization -------------------------------------------------
    def to_json(self) -> str:
        return json.dumps([asdict(e) for e in self.events], indent=2, sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> DisturbanceSchedule:
        raw = json.loads(text)
        return cls([DisturbanceEvent(**d) for d in raw])
