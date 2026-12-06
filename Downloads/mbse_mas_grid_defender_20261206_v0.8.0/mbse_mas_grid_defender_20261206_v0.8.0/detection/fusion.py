"""Cross-layer fusion: grid-physics residual channel + network channel.

IMPLEMENTS the independent physics channel called for by docs/ISSUES.md
I-001 (agreement-based defenses are defeated by a shared sensor bias;
the missing independent channel is the device's own physics).

CHANNELS
--------
1. Physics channel (``DevicePhysicsCheck``): the STATCOM-like device
   publishes its reactive output Q (MVAr) and voltage reference v_ref
   (device-side telemetry, assumed authenticated and outside the
   compromised voltage-sensor path). The droop law

       Q_expected = clip(droop * (v_ref - V_claimed), q_min, q_max)

   is a physical constraint: a falsified voltage V_claimed cannot change
   the device's measured Q. residual = Q_measured - Q_expected;
   |residual| > tol_mv_ar raises a raw alert, which must persist for
   ``persistence_samples`` consecutive samples to become an alert
   (the persistence window is >= the droop settling time so actuator
   transients on faults do not arm it).

2. Network channel: ANY provider of a ``Verdict``. In the grid-sim
   evaluation this is the state-estimate chi-square detector
   (``detection.fdia_detector.FdiaDetector``); on real traffic data it
   is the frozen CICIDS logistic score thresholded (adapter below).
   The fusion rule is channel-agnostic — it never sees raw features.

VERDICT SEMANTICS (mirrors fdia_detector): status is one of
``ok`` | ``alert`` | ``unscored``. ``unscored`` NEVER becomes healthy.

FUSION MODES
------------
- ``or``: alert if either channel alerts; unscored if either is
  unscored (and none alerts); else ok. (max safety, min liveness)
- ``and``: alert only if both alert; unscored if either is unscored;
  else ok. (max liveness, min safety)
- ``physics_veto``: a physics alert vetoes any network ``ok``; physics
  unscored is fail-closed unscored; physics ok passes the network
  verdict through.

SIMULATION ONLY labels/evaluation live in scripts/evaluate_fusion.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

VALID_MODES = ("or", "and", "physics_veto")
VALID_STATUS = ("ok", "alert", "unscored")


@dataclass(frozen=True)
class Verdict:
    """Layer verdict. status in {ok, alert, unscored}; unscored != healthy."""

    status: str
    reason: str
    detail: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.status not in VALID_STATUS:
            raise ValueError(f"invalid status {self.status!r}")


def ok(reason: str = "ok", **detail) -> Verdict:
    return Verdict("ok", reason, detail)


def alert(reason: str, **detail) -> Verdict:
    return Verdict("alert", reason, detail)


def unscored(reason: str, **detail) -> Verdict:
    return Verdict("unscored", reason, detail)


@dataclass(frozen=True)
class PhysicsConfig:
    droop_mv_ar_per_pu: float = 3.0    # grid_sim/simulated_statcom.py
    q_min_mv_ar: float = 0.0
    q_max_mv_ar: float = 0.6
    tol_mv_ar: float = 0.02            # frozen alert threshold
    persistence_samples: int = 8       # 2.0 s at dt=0.25 >= droop settling
    max_age_s: float = 1.0

    def validate(self) -> None:
        if not (math.isfinite(self.droop_mv_ar_per_pu)
                and self.droop_mv_ar_per_pu > 0):
            raise ValueError("droop must be finite > 0")
        if not (math.isfinite(self.tol_mv_ar) and self.tol_mv_ar > 0):
            raise ValueError("tol_mv_ar must be finite > 0")
        if self.persistence_samples < 1:
            raise ValueError("persistence_samples must be >= 1")
        if self.q_min_mv_ar > self.q_max_mv_ar:
            raise ValueError("q_min must be <= q_max")


class DevicePhysicsCheck:
    """Stateful droop-consistency check (persistence counter).

    Inputs are assumed device-side/authenticated telemetry: Q measured at
    the device, v_ref the device was commanded. V_claimed is the (possibly
    falsified) voltage-sensor reading. An attacker who biases V_claimed by
    delta shifts the expected Q by droop*delta while the true Q cannot
    follow -> |residual| ~ droop*|delta|, which exceeds tol_mv_ar for
    |delta| >= tol/droop (0.02/3 = 0.0067 pu).
    """

    def __init__(self, cfg: PhysicsConfig | None = None):
        self.cfg = cfg or PhysicsConfig()
        self.cfg.validate()
        self._streak = 0          # consecutive raw-alert samples
        self.last_raw_alert = False
        self.last_residual: float | None = None

    def evaluate(self, q_sc_mv_ar: float | None, v_ref: float | None,
                 v_claimed: float | None, now: float,
                 sample_time: float | None) -> Verdict:
        # fail-closed input validation (never silently healthy)
        for name, v in (("q_sc", q_sc_mv_ar), ("v_ref", v_ref),
                        ("v_claimed", v_claimed)):
            if v is None:
                self._streak = 0
                return unscored(f"missing:{name}")
            if not isinstance(v, (int, float)) or not math.isfinite(float(v)):
                self._streak = 0
                return unscored(f"non_finite:{name}")
        if sample_time is None or now - sample_time > self.cfg.max_age_s:
            self._streak = 0
            return unscored("stale")

        expected = self.cfg.droop_mv_ar_per_pu * (v_ref - v_claimed)
        expected = min(max(expected, self.cfg.q_min_mv_ar),
                       self.cfg.q_max_mv_ar)
        residual = float(q_sc_mv_ar) - expected
        self.last_residual = residual
        raw = abs(residual) > self.cfg.tol_mv_ar
        self.last_raw_alert = raw
        if raw:
            self._streak += 1
        else:
            self._streak = 0
        if self._streak >= self.cfg.persistence_samples:
            return alert("physics_residual_persist",
                         residual_mv_ar=residual,
                         expected_mv_ar=expected,
                         streak=self._streak)
        return ok("physics_within_tol", residual_mv_ar=residual,
                  expected_mv_ar=expected, streak=self._streak)


def fuse(network: Verdict, physics: Verdict, mode: str) -> Verdict:
    """Fuse two channel verdicts under the given mode.

    unscored propagation: any unscored input can never become ``ok``
    (except in ``and`` mode an ``ok``+``alert`` never happens — see
    rules; unscored is always propagated unless a higher-priority alert
    rule fires first, and even then: ``or``/``physics_veto`` alert wins,
    ``and`` stays unscored).
    """
    if mode not in VALID_MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if network.status not in VALID_STATUS or physics.status not in VALID_STATUS:
        raise ValueError("invalid verdict status")

    if mode == "or":
        if network.status == "alert" or physics.status == "alert":
            who = []
            if network.status == "alert":
                who.append("network")
            if physics.status == "alert":
                who.append("physics")
            return alert(f"or:{'+'.join(who)}", network=network.reason,
                         physics=physics.reason)
        if network.status == "unscored" or physics.status == "unscored":
            who = []
            if network.status == "unscored":
                who.append("network")
            if physics.status == "unscored":
                who.append("physics")
            return unscored(f"or_unscored:{'+'.join(who)}",
                            network=network.reason, physics=physics.reason)
        return ok("or:both_ok", network=network.reason,
                  physics=physics.reason)

    if mode == "and":
        if network.status == "unscored" or physics.status == "unscored":
            who = []
            if network.status == "unscored":
                who.append("network")
            if physics.status == "unscored":
                who.append("physics")
            return unscored(f"and_unscored:{'+'.join(who)}",
                            network=network.reason, physics=physics.reason)
        if network.status == "alert" and physics.status == "alert":
            return alert("and:both_alert", network=network.reason,
                         physics=physics.reason)
        # one alert, one ok -> ok (agreement required to alert)
        return ok("and:no_joint_alert", network=network.reason,
                  physics=physics.reason)

    # physics_veto
    if physics.status == "alert":
        return alert("physics_veto", physics=physics.reason,
                     network=network.reason)
    if physics.status == "unscored":
        return unscored("physics_veto_unscored", physics=physics.reason,
                        network=network.reason)
    return Verdict(network.status, f"veto_pass:{network.reason}",
                   {"network": network.reason, "physics": physics.reason})


# ---------------------------------------------------------------------------
# Channel adapters (fusion is channel-agnostic)
# ---------------------------------------------------------------------------
def verdict_from_fdia(result: dict) -> Verdict:
    """Adapter: FdiaDetector.evaluate() dict -> Verdict."""
    status = result.get("status", "unscored")
    if status not in VALID_STATUS:
        status = "unscored"
    return Verdict(status, str(result.get("reason", status)),
                   {k: result.get(k) for k in
                    ("chi2", "chi2_alert", "consistency",
                     "consistency_status", "consistency_alert")})


def verdict_from_score(score: float | None, threshold: float) -> Verdict:
    """Adapter: real-data network channel (frozen logistic score).

    score >= threshold -> alert (attack-like); missing/non-finite score
    -> unscored (fail closed, never healthy).
    """
    if score is None or not isinstance(score, (int, float)) \
            or not math.isfinite(float(score)):
        return unscored("missing_or_non_finite_score")
    if float(score) >= threshold:
        return alert("network_score_above_threshold",
                     score=float(score), threshold=threshold)
    return ok("network_score_below_threshold", score=float(score),
              threshold=threshold)
