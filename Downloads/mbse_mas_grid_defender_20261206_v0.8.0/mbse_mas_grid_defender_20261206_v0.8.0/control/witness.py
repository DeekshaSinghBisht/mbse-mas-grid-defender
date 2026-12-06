"""Reference / corroboration components (two-reading and third-witness).

WHAT THIS IS
------------
Simulated multi-channel voltage agreement checks used before a proposed
control action. Channels are caller-supplied simulated readings.

HONEST LIMITATIONS (do not overclaim):
- The witness/reference channels are SIMULATED and caller-supplied.
- They are NOT inherently authenticated and NOT guaranteed independent:
  different sensor ids do not imply different bias sources.
- A common bias affecting all channels defeats agreement checks (see
  experiments in scripts/evaluate_common_bias.py).
- A bad witness can BLOCK a useful action (denial of legitimate response).
- A genuine production witness would need separately reviewed sensor, key,
  power, timing and communications independence. This prototype does not
  provide that.
"""

from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class CorroborationResult:
    allowed: bool
    reason: str
    spread_pu: float | None = None   # max - min over provided ok readings
    n_used: int = 0


def _finite(name: str, v: float | None) -> float | None:
    if v is None:
        return None
    if not isinstance(v, (int, float)) or not math.isfinite(float(v)):
        return None
    return float(v)


def corroborate(
    readings: dict[str, float | None],
    tolerance_pu: float,
) -> CorroborationResult:
    """Check that all provided readings agree within ``tolerance_pu``.

    ``readings`` maps channel name -> value (None = missing/stale/malformed;
    the caller must only pass values that passed perception freshness checks).

    Rules:
    - No readings at all => reject ('no_readings').
    - Any reading None/non-finite => reject ('unusable:<name>') when the
      channel is *required* by presence in the dict. Callers should omit
      optional channels entirely instead of passing None, unless the channel
      is required - in which case None means the required channel failed.
    - spread = max - min; allowed iff spread <= tolerance.
    """
    if not math.isfinite(tolerance_pu) or tolerance_pu < 0:
        return CorroborationResult(False, "bad_tolerance")
    if not readings:
        return CorroborationResult(False, "no_readings")

    vals: list[float] = []
    for name in sorted(readings):
        v = _finite(name, readings[name])
        if v is None:
            return CorroborationResult(False, f"unusable:{name}", n_used=len(vals))
        vals.append(v)
    if len(vals) < 2:
        return CorroborationResult(False, "insufficient_channels", n_used=len(vals))
    spread = max(vals) - min(vals)
    allowed = spread <= tolerance_pu + 1e-15
    reason = "agreement" if allowed else "disagreement"
    return CorroborationResult(allowed, reason, spread_pu=spread, n_used=len(vals))


def corroborate_three(
    primary: float | None,
    reference: float | None,
    witness: float | None,
    tolerance_pu: float,
) -> CorroborationResult:
    """Three-reading check: witness REQUIRED (None => blocked)."""
    if witness is None:
        return CorroborationResult(False, "witness_missing", n_used=0)
    if primary is None or reference is None:
        return CorroborationResult(False, "primary_or_reference_unusable", n_used=1)
    return corroborate(
        {"primary": primary, "reference": reference, "witness": witness},
        tolerance_pu,
    )


def corroborate_two(
    primary: float | None,
    reference: float | None,
    tolerance_pu: float,
) -> CorroborationResult:
    """Two-reading check (primary + reference)."""
    if primary is None or reference is None:
        return CorroborationResult(False, "channel_unusable", n_used=0)
    return corroborate({"primary": primary, "reference": reference}, tolerance_pu)
