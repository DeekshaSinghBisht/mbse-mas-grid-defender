"""Decision agent: proposes simulated voltage-reference actions with dwell/cooldown.

The decision agent proposes; it does NOT authorize or apply. Proposals must
pass corroboration policy and the safety gate before reaching the simulated
actuator.

Matched-comparison fairness: all controller variants share DecisionConfig
(sampling is driven by the runner; dwell/cooldown/increment are identical).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class DecisionConfig:
    # Threshold sits below the settled healthy operating point (~0.92 pu with
    # the hypothetical device at v_ref=1.00) and above the medium-fault
    # operating point (~0.88 pu), so healthy runs do not act and the medium
    # fault does.
    action_threshold_pu: float = 0.91   # act when monitored V below this
    increment_pu: float = 0.01          # v_ref step
    v_ref_min_pu: float = 1.00
    v_ref_max_pu: float = 1.05
    dwell_s: float = 2.0                # minimum time between accepted actions
    cooldown_s: float = 2.0             # minimum time after a rejected action


@dataclass
class ActionProposal:
    accepted: bool
    reason: str
    new_v_ref: float | None = None
    v_ref_before: float | None = None
    blocked_by: str | None = None   # 'dwell' | 'max_ref' | 'threshold' | ...


@dataclass
class DecisionAgent:
    cfg: DecisionConfig = field(default_factory=DecisionConfig)
    v_ref: float = 1.00
    last_action_t: float | None = None
    last_reject_t: float | None = None
    actions_proposed: int = 0

    def __post_init__(self) -> None:
        c = self.cfg
        for name in ("action_threshold_pu", "increment_pu",
                     "v_ref_min_pu", "v_ref_max_pu", "dwell_s", "cooldown_s"):
            v = getattr(c, name)
            if not math.isfinite(v):
                raise ValueError(f"{name} must be finite")
        if c.increment_pu <= 0 or c.dwell_s < 0 or c.cooldown_s < 0:
            raise ValueError("increment must be > 0; dwell/cooldown must be >= 0")
        if c.v_ref_min_pu >= c.v_ref_max_pu:
            raise ValueError("v_ref_min must be < v_ref_max")
        if not (c.v_ref_min_pu <= self.v_ref <= c.v_ref_max_pu):
            raise ValueError("initial v_ref out of range")
        self.v_ref = c.v_ref_min_pu

    def consider(self, v_meas: float | None, now: float) -> ActionProposal:
        """Evaluate whether to propose raising the voltage reference."""
        c = self.cfg
        if v_meas is None or not math.isfinite(v_meas):
            return ActionProposal(False, "unusable_measurement", blocked_by="perception")
        if v_meas >= c.action_threshold_pu:
            return ActionProposal(False, "within_threshold")
        # Threshold crossed: check scheduling rules.
        if self.last_action_t is not None and (now - self.last_action_t) < c.dwell_s - 1e-12:
            return ActionProposal(False, "dwell_active", blocked_by="dwell")
        if self.last_reject_t is not None and (now - self.last_reject_t) < c.cooldown_s - 1e-12:
            return ActionProposal(False, "cooldown_active", blocked_by="cooldown")
        if self.v_ref >= c.v_ref_max_pu - 1e-12:
            return ActionProposal(False, "reference_at_max", blocked_by="max_ref")
        new_ref = min(self.v_ref + c.increment_pu, c.v_ref_max_pu)
        return ActionProposal(
            True, "propose", new_v_ref=new_ref, v_ref_before=self.v_ref
        )

    def commit(self, proposal: ActionProposal, now: float) -> None:
        """Record that a proposal was dispatched (after gate acceptance)."""
        if not proposal.accepted or proposal.new_v_ref is None:
            raise ValueError("only accepted proposals can be committed")
        self.v_ref = proposal.new_v_ref
        self.last_action_t = now
        self.actions_proposed += 1

    def note_rejected_dispatch(self, now: float) -> None:
        """A proposal failed at the gate/journal: apply cooldown."""
        self.last_reject_t = now
