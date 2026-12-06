"""Simulated actuator: applies gated commands to the simulated plant ONLY.

This module intentionally contains NO physical-device integration: no
fieldbus, no IED drivers, no network sockets to equipment. An accepted gate
verdict leads here only as a plant-model update.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from grid_sim.simulated_statcom import ActuatorUnavailable, SimulatedStatcom


@dataclass
class ActuatorResult:
    applied: bool
    reason: str
    q_out_mv_ar: float | None = None


class SimulatedActuator:
    """Thin wrapper that couples the safety gate verdict to the device model."""

    def __init__(self, device: SimulatedStatcom):
        self.device = device
        self.applied_count = 0
        self.rejected_count = 0

    def apply_reference(self, v_ref_pu: float) -> ActuatorResult:
        """Apply an already-gated voltage reference to the simulated device."""
        if not isinstance(v_ref_pu, (int, float)) or isinstance(v_ref_pu, bool):
            self.rejected_count += 1
            return ActuatorResult(False, "non_numeric_reference")
        if not math.isfinite(v_ref_pu):
            self.rejected_count += 1
            return ActuatorResult(False, "non_finite_reference")
        try:
            self.device.set_reference(float(v_ref_pu))
        except ActuatorUnavailable as exc:
            self.rejected_count += 1
            return ActuatorResult(False, f"actuator_unavailable:{exc}")
        except ValueError as exc:
            self.rejected_count += 1
            return ActuatorResult(False, f"invalid_reference:{exc}")
        self.applied_count += 1
        return ActuatorResult(True, "applied_to_simulated_plant",
                              q_out_mv_ar=self.device.q_out)

    def simulate_ack(
        self,
        action_id: str,
        device_id: str,
        bus: int,
        target_pu_milli: int,
        command_seq: int,
        ack_time_ms: int,
        accepted: bool,
        failure_code: str | None = None,
    ) -> dict[str, Any]:
        """Build the UNSIGNED ack payload (caller signs it via protocol.sign_ack)."""
        return {
            "type": "SimStatcomAckV1",
            "device_id": device_id,
            "bus": bus,
            "action_id": action_id,
            "command_seq": command_seq,
            "target_pu_milli": target_pu_milli,
            "ack_time_ms": ack_time_ms,
            "accepted": accepted,
            "failure_code": failure_code,
            "simulation_only": True,
        }
