//! Simulated actuator - MUTATES IN-MEMORY SIMULATION STATE ONLY.
//!
//! SAFETY: This module contains no physical-device drivers, no fieldbus, no
//! sockets to equipment. Applying a command here updates a Rust struct that
//! represents the simulated device for mock-flow tests. It is NOT evidence
//! that any physical action occurred.

use serde_json::{json, Value};

use crate::authentication::{canonical_ack_bytes, hmac_hex};
use crate::safety_gate::{V_REF_MILLI_MAX, V_REF_MILLI_MIN};

#[derive(Debug, Clone)]
pub struct SimDevice {
    pub device_id: String,
    pub bus: u64,
    pub v_ref_milli: u64,
    pub q_out_mv_ar: f64,
    pub available: bool,
}

#[derive(Debug, Clone, PartialEq)]
pub struct ApplyResult {
    pub applied: bool,
    pub reason: String,
}

impl SimDevice {
    pub fn new(device_id: &str, bus: u64) -> Self {
        SimDevice {
            device_id: device_id.to_string(),
            bus,
            v_ref_milli: V_REF_MILLI_MIN,
            q_out_mv_ar: 0.0,
            available: true,
        }
    }

    /// Apply an already-gated voltage reference to the simulated device.
    pub fn apply_reference(&mut self, v_ref_milli: u64) -> ApplyResult {
        if !self.available {
            return ApplyResult {
                applied: false,
                reason: "actuator_unavailable".into(),
            };
        }
        if !(V_REF_MILLI_MIN..=V_REF_MILLI_MAX).contains(&v_ref_milli) {
            return ApplyResult {
                applied: false,
                reason: "v_ref_out_of_envelope".into(),
            };
        }
        self.v_ref_milli = v_ref_milli;
        ApplyResult {
            applied: true,
            reason: "applied_to_simulated_plant".into(),
        }
    }

    /// Build the unsigned simulated-ack payload bound to this command.
    #[allow(clippy::too_many_arguments)]
    pub fn build_ack(
        &self,
        action_id: &str,
        command_seq: u64,
        target_pu_milli: u64,
        ack_time_ms: u64,
        accepted: bool,
        failure_code: Option<&str>,
    ) -> Value {
        json!({
            "type": "SimStatcomAckV1",
            "device_id": self.device_id,
            "bus": self.bus,
            "action_id": action_id,
            "command_seq": command_seq,
            "target_pu_milli": target_pu_milli,
            "ack_time_ms": ack_time_ms,
            "accepted": accepted,
            "failure_code": failure_code,
            "simulation_only": true,
        })
    }

    /// Sign an ack payload (adds `mac`).
    pub fn sign_ack(&self, key: &[u8], mut ack: Value) -> Value {
        let obj = ack.as_object().expect("ack must be an object");
        let device_id = obj["device_id"].as_str().unwrap_or("").to_string();
        let bus = obj["bus"].as_u64().unwrap_or(0);
        let action_id = obj["action_id"].as_str().unwrap_or("").to_string();
        let command_seq = obj["command_seq"].as_u64().unwrap_or(0);
        let target = obj["target_pu_milli"].as_u64().unwrap_or(0);
        let t_ack = obj["ack_time_ms"].as_u64().unwrap_or(0);
        let accepted = obj["accepted"].as_bool().unwrap_or(false);
        let failure = obj["failure_code"].as_str();
        let canonical = canonical_ack_bytes(
            &device_id,
            bus,
            &action_id,
            command_seq,
            target,
            t_ack,
            accepted,
            failure,
        );
        let mac = hmac_hex(key, &canonical);
        ack["mac"] = Value::String(mac);
        ack
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn applies_within_envelope_and_fails_closed_outside() {
        let mut d = SimDevice::new("sim-statcom-bus18", 18);
        assert!(d.apply_reference(1030).applied);
        assert_eq!(d.v_ref_milli, 1030);
        assert!(!d.apply_reference(999).applied);
        assert!(!d.apply_reference(1051).applied);
        d.available = false;
        assert!(!d.apply_reference(1035).applied);
        assert_eq!(d.v_ref_milli, 1030, "failed apply must not change state");
    }

    #[test]
    fn ack_sign_and_field_integrity() {
        let d = SimDevice::new("sim-statcom-bus18", 18);
        let payload = d.build_ack("act-1", 3, 1030, 10_050, true, None);
        let signed = d.sign_ack(b"k", payload);
        assert!(signed["mac"].as_str().unwrap().len() == 64);
        assert_eq!(signed["action_id"], "act-1");
        assert_eq!(signed["simulation_only"], true);
    }
}
