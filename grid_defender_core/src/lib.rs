//! grid_defender_core - SAFETY-GATE / AUTHORIZATION PROTOTYPE (SIMULATION ONLY).
//!
//! # What this crate is
//!
//! A research prototype of the command-authorization path for a *simulated*
//! distribution-grid control loop. It implements:
//!
//! - strict parsing of structured simulated commands ([`safety_gate`])
//! - HMAC authentication with domain separation ([`authentication`])
//! - sequence-number replay protection with persistent state ([`replay_protection`])
//! - freshness (issued/expiry) checks
//! - device/bus/command-to-device binding and voltage-reference envelope checks
//! - perception-style input validation helpers ([`perception`])
//! - a decision-policy mirror (dwell/cooldown/threshold) ([`decision`])
//! - a simulated actuator that only mutates in-memory state ([`simulated_actuator`])
//!
//! # What this crate is NOT
//!
//! - It is NOT connected to any physical equipment, fieldbus, or IED.
//! - An `accepted` verdict means "well-formed, authentic, fresh, in-envelope
//!   command for the *simulation*". It does NOT mean a physical device acted
//!   and must never be reported as physical application.
//! - HMAC with a single shared test key is NOT a production key-management
//!   design. Compromised keys authenticate malicious data; authenticating a
//!   false sensor measurement does not make it true.
//! - It does NOT provide rollback resistance, power-loss safety, multi-host
//!   fencing, or exactly-once physical action.

pub mod authentication;
pub mod decision;
pub mod perception;
pub mod replay_protection;
pub mod safety_gate;
pub mod simulated_actuator;

pub use safety_gate::{authorize_command, GateConfig, GateOutcome};

use serde_json::{json, Value};

/// Run a JSON job for the `guarded_simulation` / `grid_defender` binaries.
///
/// Jobs (all fail closed with `accepted: false` on any problem):
/// - `authorize_command`: full gate pipeline on `command`.
/// - `verify_ack`: verify an ack MAC and its binding to `command`.
/// - `full_mock_flow`: authorize -> apply to in-memory sim device -> sign ack
///   -> verify the ack (end-to-end mock; still SIMULATION ONLY).
///
/// The returned string is a single JSON object.
pub fn run_job(input: &str) -> String {
    let out = run_job_inner(input);
    match serde_json::to_string(&out) {
        Ok(s) => s,
        Err(_) => r#"{"accepted":false,"reason":"output_serialization_failed"}"#.to_string(),
    }
}

fn fail(reason: String) -> Value {
    json!({"accepted": false, "reason": reason, "last_seq": -1, "state_initialized": false})
}

fn parse_key_hex(s: &str) -> Result<Vec<u8>, String> {
    if s.is_empty() || s.len() % 2 != 0 {
        return Err("bad_key_hex_length".into());
    }
    hex::decode(s).map_err(|_| "bad_key_hex".into())
}

fn run_job_inner(input: &str) -> Value {
    let job: Value = match serde_json::from_str(input) {
        Ok(v) => v,
        Err(e) => return fail(format!("job_parse:{e}")),
    };
    let obj = match job.as_object() {
        Some(o) => o,
        None => return fail("job_not_object".into()),
    };
    let mode = obj.get("mode").and_then(|m| m.as_str()).unwrap_or("");
    let key = match obj.get("key_hex").and_then(|k| k.as_str()) {
        Some(k) => match parse_key_hex(k) {
            Ok(b) => b,
            Err(e) => return fail(e),
        },
        None => return fail("missing_key_hex".into()),
    };
    let now_ms = match obj.get("now_ms").and_then(|n| n.as_i64()) {
        Some(n) => n,
        None => return fail("missing_now_ms".into()),
    };
    let state_path = match obj.get("state_path").and_then(|p| p.as_str()) {
        Some(p) => std::path::PathBuf::from(p),
        None => return fail("missing_state_path".into()),
    };
    let session_id = match obj.get("session_id").and_then(|s| s.as_str()) {
        Some(s) => s.to_string(),
        None => return fail("missing_session_id".into()),
    };

    match mode {
        "authorize_command" => {
            let cmd = match obj.get("command") {
                Some(c) => c.clone(),
                None => return fail("missing_command".into()),
            };
            // Default device binding for the prototype (bus-18 STATCOM).
            let device_id = obj
                .get("device_id")
                .and_then(|d| d.as_str())
                .unwrap_or("sim-statcom-bus18")
                .to_string();
            let bus = obj.get("bus").and_then(|b| b.as_u64()).unwrap_or(18);
            let cfg = GateConfig {
                key,
                device_id,
                bus,
                session_id,
                state_path,
                max_clock_skew_ms: safety_gate::DEFAULT_MAX_CLOCK_SKEW_MS,
                dilithium_public_key: None,
            };
            let outcome = safety_gate::authorize_command(&cfg, &cmd, now_ms);
            json!({
                "accepted": outcome.accepted,
                "reason": outcome.reason,
                "last_seq": outcome.last_seq,
                "state_initialized": outcome.state_initialized,
            })
        }
        "verify_ack" => {
            let ack = match obj.get("ack") {
                Some(a) => a.clone(),
                None => return fail("missing_ack".into()),
            };
            let cmd = obj.get("command").cloned();
            match verify_ack_job(&key, &ack, cmd.as_ref()) {
                Ok(()) => json!({"accepted": true, "reason": "ack_verified"}),
                Err(e) => fail(format!("ack_invalid:{e}")),
            }
        }
        "full_mock_flow" => {
            let cmd = match obj.get("command") {
                Some(c) => c.clone(),
                None => return fail("missing_command".into()),
            };
            let cfg = GateConfig {
                key: key.clone(),
                device_id: "sim-statcom-bus18".to_string(),
                bus: 18,
                session_id: session_id.clone(),
                state_path: state_path.clone(),
                max_clock_skew_ms: safety_gate::DEFAULT_MAX_CLOCK_SKEW_MS,
                dilithium_public_key: None,
            };
            let outcome = safety_gate::authorize_command(&cfg, &cmd, now_ms);
            if !outcome.accepted {
                return json!({
                    "accepted": false,
                    "reason": outcome.reason,
                    "applied": false,
                    "ack_verified": false,
                });
            }
            let parts = safety_gate::parse_command(&cmd).expect("already authorized");
            let mut dev = simulated_actuator::SimDevice::new(&cfg.device_id, cfg.bus);
            let res = dev.apply_reference(parts.v_ref_pu_milli);
            let payload = dev.build_ack(
                &parts.action_id,
                parts.seq,
                parts.v_ref_pu_milli,
                now_ms as u64,
                res.applied,
                if res.applied {
                    None
                } else {
                    Some(res.reason.as_str())
                },
            );
            let signed = dev.sign_ack(&key, payload);
            let ack_ok = verify_ack_job(&key, &signed, Some(&cmd)).is_ok();
            json!({
                "accepted": true,
                "reason": "accepted",
                "applied": res.applied,
                "apply_reason": res.reason,
                "ack_verified": ack_ok,
                "ack": signed,
                "device_state": {
                    "v_ref_milli": dev.v_ref_milli,
                    "q_out_mv_ar": dev.q_out_mv_ar,
                },
            })
        }
        other => fail(format!("unknown_mode:{other}")),
    }
}

/// Verify an ack: MAC valid AND (when a command is supplied) bound to it.
fn verify_ack_job(key: &[u8], ack: &Value, cmd: Option<&Value>) -> Result<(), String> {
    let obj = ack.as_object().ok_or("ack_not_object")?;
    const FIELDS: [&str; 11] = [
        "type",
        "device_id",
        "bus",
        "action_id",
        "command_seq",
        "target_pu_milli",
        "ack_time_ms",
        "accepted",
        "failure_code",
        "simulation_only",
        "mac",
    ];
    if obj.len() != FIELDS.len() {
        return Err(format!("field_count:{}", obj.len()));
    }
    for f in FIELDS {
        if !obj.contains_key(f) {
            return Err(format!("missing:{f}"));
        }
    }
    if obj.get("type").and_then(|t| t.as_str()) != Some(authentication::ACK_TYPE) {
        return Err("wrong_type".into());
    }
    if obj.get("simulation_only").and_then(|t| t.as_bool()) != Some(true) {
        return Err("simulation_only_not_true".into());
    }
    for k in ["bus", "command_seq", "target_pu_milli", "ack_time_ms"] {
        if !obj.get(k).and_then(|v| v.as_u64()).is_some() {
            return Err(format!("not_u64:{k}"));
        }
    }
    if obj.get("accepted").and_then(|v| v.as_bool()).is_none() {
        return Err("accepted_not_bool".into());
    }
    let failure = match obj.get("failure_code") {
        Some(Value::Null) | Some(Value::String(_)) => obj
            .get("failure_code")
            .and_then(|v| v.as_str())
            .map(|s| s.to_string()),
        _ => return Err("bad_failure_code".into()),
    };
    let device_id = obj["device_id"].as_str().ok_or("device_not_string")?;
    let bus = obj["bus"].as_u64().unwrap();
    let action_id = obj["action_id"].as_str().ok_or("action_not_string")?;
    let command_seq = obj["command_seq"].as_u64().unwrap();
    let target = obj["target_pu_milli"].as_u64().unwrap();
    let t_ack = obj["ack_time_ms"].as_u64().unwrap();
    let accepted = obj["accepted"].as_bool().unwrap();
    let mac = obj["mac"].as_str().unwrap_or("");

    let canonical = authentication::canonical_ack_bytes(
        device_id,
        bus,
        action_id,
        command_seq,
        target,
        t_ack,
        accepted,
        failure.as_deref(),
    );
    if !authentication::verify_hmac_hex(key, &canonical, mac) {
        return Err("mac_invalid".into());
    }

    // Binding to the original command, when provided.
    if let Some(cmd) = cmd {
        let parts = safety_gate::parse_command(cmd).map_err(|e| format!("command:{e}"))?;
        if parts.device_id != device_id {
            return Err("device_mismatch".into());
        }
        if parts.bus != bus {
            return Err("bus_mismatch".into());
        }
        if parts.action_id != action_id {
            return Err("action_mismatch".into());
        }
        if parts.seq != command_seq {
            return Err("seq_mismatch".into());
        }
        if parts.v_ref_pu_milli != target {
            return Err("target_mismatch".into());
        }
        // Ack MAC must be independent of the command MAC (domain separation).
        let cmd_mac = cmd.get("mac").and_then(|m| m.as_str()).unwrap_or("");
        if !cmd_mac.is_empty() && cmd_mac == mac {
            return Err("ack_mac_equals_command_mac".into());
        }
    }
    Ok(())
}
