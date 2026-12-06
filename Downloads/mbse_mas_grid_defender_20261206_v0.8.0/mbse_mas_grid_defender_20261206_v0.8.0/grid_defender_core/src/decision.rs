//! Decision-policy mirror (threshold / dwell / cooldown) - SIMULATION ONLY.
//!
//! This mirrors `control.decision.DecisionAgent` in Python so the Rust side
//! can run a complete guarded mock flow. It proposes; it never authorizes.
//! Authorization belongs to [`crate::safety_gate`].

#[derive(Debug, Clone)]
pub struct DecisionConfig {
    /// Act when measured voltage (pu) is strictly below this.
    pub action_threshold_pu: f64,
    /// Voltage-reference step in milli-pu (e.g. 10 = 0.010 pu).
    pub increment_milli: u64,
    pub v_ref_min_milli: u64,
    pub v_ref_max_milli: u64,
    pub dwell_ms: u64,
    pub cooldown_ms: u64,
}

impl Default for DecisionConfig {
    fn default() -> Self {
        DecisionConfig {
            action_threshold_pu: 0.91,
            increment_milli: 10,
            v_ref_min_milli: 1000,
            v_ref_max_milli: 1050,
            dwell_ms: 2000,
            cooldown_ms: 2000,
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum DecisionRejection {
    UnusableMeasurement,
    WithinThreshold,
    DwellActive,
    CooldownActive,
    ReferenceAtMax,
}

#[derive(Debug, Clone, PartialEq)]
pub enum DecisionOutcome {
    Propose { new_v_ref_milli: u64 },
    Reject(DecisionRejection),
}

#[derive(Debug, Clone)]
pub struct DecisionAgent {
    pub cfg: DecisionConfig,
    pub v_ref_milli: u64,
    pub last_action_ms: Option<i64>,
    pub last_reject_ms: Option<i64>,
    pub actions_proposed: u64,
}

impl DecisionAgent {
    pub fn new(cfg: DecisionConfig) -> Result<Self, &'static str> {
        if !cfg.action_threshold_pu.is_finite() || cfg.action_threshold_pu <= 0.0 {
            return Err("bad_threshold");
        }
        if cfg.increment_milli == 0 || cfg.v_ref_min_milli >= cfg.v_ref_max_milli {
            return Err("bad_envelope");
        }
        Ok(DecisionAgent {
            v_ref_milli: cfg.v_ref_min_milli,
            cfg,
            last_action_ms: None,
            last_reject_ms: None,
            actions_proposed: 0,
        })
    }

    pub fn consider(&mut self, v_meas_pu: Option<f64>, now_ms: i64) -> DecisionOutcome {
        let v = match v_meas_pu {
            Some(v) if v.is_finite() => v,
            _ => return DecisionOutcome::Reject(DecisionRejection::UnusableMeasurement),
        };
        if v >= self.cfg.action_threshold_pu {
            return DecisionOutcome::Reject(DecisionRejection::WithinThreshold);
        }
        if let Some(t) = self.last_action_ms {
            if now_ms - t < self.cfg.dwell_ms as i64 {
                return DecisionOutcome::Reject(DecisionRejection::DwellActive);
            }
        }
        if let Some(t) = self.last_reject_ms {
            if now_ms - t < self.cfg.cooldown_ms as i64 {
                return DecisionOutcome::Reject(DecisionRejection::CooldownActive);
            }
        }
        if self.v_ref_milli >= self.cfg.v_ref_max_milli {
            return DecisionOutcome::Reject(DecisionRejection::ReferenceAtMax);
        }
        let new_ref = (self.v_ref_milli + self.cfg.increment_milli).min(self.cfg.v_ref_max_milli);
        DecisionOutcome::Propose {
            new_v_ref_milli: new_ref,
        }
    }

    pub fn commit(&mut self, new_v_ref_milli: u64, now_ms: i64) {
        self.v_ref_milli = new_v_ref_milli;
        self.last_action_ms = Some(now_ms);
        self.actions_proposed += 1;
    }

    pub fn note_rejected(&mut self, now_ms: i64) {
        self.last_reject_ms = Some(now_ms);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn threshold_and_dwell_and_max() {
        let mut a = DecisionAgent::new(DecisionConfig::default()).unwrap();
        // Healthy voltage: no proposal.
        assert_eq!(
            a.consider(Some(0.93), 0),
            DecisionOutcome::Reject(DecisionRejection::WithinThreshold)
        );
        // Fault: propose.
        let p = a.consider(Some(0.89), 1000);
        assert_eq!(
            p,
            DecisionOutcome::Propose {
                new_v_ref_milli: 1010
            }
        );
        a.commit(1010, 1000);
        // Dwell blocks a second action.
        assert_eq!(
            a.consider(Some(0.89), 2000),
            DecisionOutcome::Reject(DecisionRejection::DwellActive)
        );
        // After dwell: propose again.
        assert_eq!(
            a.consider(Some(0.89), 3001),
            DecisionOutcome::Propose {
                new_v_ref_milli: 1020
            }
        );
        // Non-finite measurement is rejected fail-closed.
        assert_eq!(
            a.consider(Some(f64::NAN), 10_000),
            DecisionOutcome::Reject(DecisionRejection::UnusableMeasurement)
        );
        // Climb to max and stop.
        a.commit(1040, 4000);
        a.commit(1050, 6001);
        assert_eq!(
            a.consider(Some(0.89), 8002),
            DecisionOutcome::Reject(DecisionRejection::ReferenceAtMax)
        );
    }

    #[test]
    fn cooldown_after_rejection() {
        let mut a = DecisionAgent::new(DecisionConfig::default()).unwrap();
        a.note_rejected(1000);
        assert_eq!(
            a.consider(Some(0.89), 1500),
            DecisionOutcome::Reject(DecisionRejection::CooldownActive)
        );
        assert!(matches!(
            a.consider(Some(0.89), 3001),
            DecisionOutcome::Propose { .. }
        ));
    }
}
