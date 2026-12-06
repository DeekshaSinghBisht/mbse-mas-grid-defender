"""Simulation-only distribution-grid plant for the MBSE MAS Grid Defender research prototype.

SAFETY: This package is a numerical simulation. It is not connected to any
physical equipment. Nothing produced here authorizes, proves, or performs a
physical switching, protection, or FACTS-device action.
"""

from .disturbances import DisturbanceEvent, DisturbanceSchedule
from .ieee33 import IEEE33Case, load_ieee33
from .power_flow import PowerFlowResult, solve_bfs, solve_newton_raphson
from .protection import BusProtection, ProtectionConfig
from .sensors import SensorFrame, VoltageSensor
from .simulated_statcom import SimulatedStatcom, StatcomConfig

__all__ = [
    "BusProtection",
    "DisturbanceEvent",
    "DisturbanceSchedule",
    "IEEE33Case",
    "PowerFlowResult",
    "ProtectionConfig",
    "SensorFrame",
    "SimulatedStatcom",
    "StatcomConfig",
    "VoltageSensor",
    "load_ieee33",
    "solve_bfs",
    "solve_newton_raphson",
]
