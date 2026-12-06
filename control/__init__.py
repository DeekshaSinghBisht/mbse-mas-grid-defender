"""Multi-agent control architecture (Python side) - SIMULATION ONLY.

Components: perception, reference/corroboration (witness), decision, safety
gate (Python mirror of the Rust gate), simulated actuator, audit journal.

TRUST BOUNDARIES (see docs/architecture.md):
- Anything crossing from decision -> actuator MUST pass a safety gate.
- The Rust gate (grid_defender_core) is authoritative for command
  authorization; control.safety_gate is a protocol-compatible mirror used
  for tests and cross-language vector generation.
- Journal acknowledgment verification proves only that a *simulated* ack was
  locally checked; it never proves a physical action occurred.
"""

from .actuator import ActuatorResult, SimulatedActuator
from .decision import ActionProposal, DecisionAgent, DecisionConfig
from .journal import ActionJournal, JournalState
from .perception import PerceptionAgent, PerceptionVerdict
from .protocol import (
    ACK_TYPE,
    COMMAND_TYPE,
    canonical_ack_bytes,
    canonical_command_bytes,
    hmac_hex,
    sign_ack,
    sign_command,
    verify_mac,
)
from .safety_gate import GateVerdict, SafetyGate
from .witness import CorroborationResult, corroborate

__all__ = [
    "ACK_TYPE",
    "COMMAND_TYPE",
    "ActionJournal",
    "ActionProposal",
    "ActuatorResult",
    "CorroborationResult",
    "DecisionAgent",
    "DecisionConfig",
    "GateVerdict",
    "JournalState",
    "PerceptionAgent",
    "PerceptionVerdict",
    "SafetyGate",
    "SimulatedActuator",
    "canonical_ack_bytes",
    "canonical_command_bytes",
    "corroborate",
    "hmac_hex",
    "sign_ack",
    "sign_command",
    "verify_mac",
]
