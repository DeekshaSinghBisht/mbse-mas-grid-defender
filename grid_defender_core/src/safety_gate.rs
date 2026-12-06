//! The safety gate: strict command parsing + authorization rules (FAIL CLOSED).
//!
//! Rule order (first failure wins):
//!  1. strict structure: exact field set, integer-only numbers, no unknowns
//!  2. type == SimStatcomReferenceV1
//!  3. simulation_only == true
//!  4. device/bus binding
//!  5. voltage-reference envelope [1000, 1050] milli-pu
//!  6. time sanity: issued <= expires; now within [issued - skew, expires]
//!  7. session binding
//!  8. replay: seq strictly greater than persisted last_seq
//!  9. HMAC verification (domain-separated)
//! 10. persist new sequence state BEFORE accept (persistence failure rejects)
//!
//! `accepted == true` means the command is authentic, fresh, in-envelope and
//! non-replayed FOR THE SIMULATION. It does not mean any physical device acted.

use crate::authentication::{canonical_command_bytes, verify_hmac_hex, COMMAND_TYPE};
use crate::replay_protection::{load_state, persist_state, SeqState, StateError};
use dilithium::{DilithiumMode, MlDsaKeyPair, MlDsaSignature, ML_DSA_44};
use std::path::PathBuf;

// FIPS 204 mode: ML-DSA-44 (security level 2).
const DILITHIUM_MODE: DilithiumMode = ML_DSA_44;
// Context string for domain separation (matches HMAC domain prefix).
const DILITHIUM_CTX: &[u8] = b"griddefender/v1";

pub const V_REF_MILLI_MIN: u64 = 1000;
pub const V_REF_MILLI_MAX: u64 = 1050;
pub const DEFAULT_MAX_CLOCK_SKEW_MS: i64 = 250;

#[derive(Debug, Clone)]
pub struct GateConfig {
    pub key: Vec<u8>,
    pub device_id: String,
    pub bus: u64,
    pub session_id: String,
    pub state_path: PathBuf,
    pub max_clock_skew_ms: i64,
    // Optional ML-DSA (FIPS 204) public key. When Some, commands must also
    // carry a valid `dilithium_signature` in addition to the HMAC. When None,
    // the gate operates in HMAC-only mode (backward compatible).
    pub dilithium_public_key: Option<Vec<u8>>,
}

#[derive(Debug, Clone, PartialEq)]
pub struct GateOutcome {
    pub accepted: bool,
    pub reason: String,
    pub last_seq: i64,
    pub state_initialized: bool,
}

impl GateOutcome {
    fn reject(reason: impl Into<String>) -> Self {
        GateOutcome {
            accepted: false,
            reason: reason.into(),
            last_seq: -1,
            state_initialized: false,
        }
    }
}

/// Fully validated command fields.
#[derive(Debug, Clone)]
pub struct CommandParts {
    pub device_id: String,
    pub bus: u64,
    pub v_ref_pu_milli: u64,
    pub issued_at_ms: u64,
    pub expires_at_ms: u64,
    pub seq: u64,
    pub session_id: String,
    pub action_id: String,
    // Optional ML-DSA signature (hex-encoded). Required when the gate is
    // configured with a Dilithium public key; absent means HMAC-only mode.
    pub dilithium_signature: Option<String>,
}

fn get_u64(obj: &serde_json::Map<String, serde_json::Value>, key: &str) -> Result<u64, String> {
    let v = obj.get(key).ok_or_else(|| format!("missing:{key}"))?;
    // Strict: JSON integers only (reject 1030.0 floats and strings).
    if !v.is_u64() {
        return Err(format!("not_u64:{key}"));
    }
    Ok(v.as_u64().unwrap())
}

fn get_str<'a>(
    obj: &'a serde_json::Map<String, serde_json::Value>,
    key: &str,
) -> Result<&'a str, String> {
    let v = obj.get(key).ok_or_else(|| format!("missing:{key}"))?;
    let s = v.as_str().ok_or_else(|| format!("not_string:{key}"))?;
    if s.is_empty() || s.len() > 128 {
        return Err(format!("bad_string:{key}"));
    }
    Ok(s)
}

/// Step 1-2: strict parse of a SimStatcomReferenceV1 command.
///
/// Accepts 11 fields (HMAC-only mode) or 12 fields (with optional
/// `dilithium_signature`). When the gate is configured with a Dilithium
/// public key, callers must supply the 12-field form.
pub fn parse_command(v: &serde_json::Value) -> Result<CommandParts, String> {
    let obj = v.as_object().ok_or("not_an_object")?;
    const BASE_FIELDS: [&str; 11] = [
        "type",
        "device_id",
        "bus",
        "v_ref_pu_milli",
        "issued_at_ms",
        "expires_at_ms",
        "seq",
        "session_id",
        "action_id",
        "simulation_only",
        "mac",
    ];
    const DILITHIUM_FIELD: &str = "dilithium_signature";
    let n = obj.len();
    if n != BASE_FIELDS.len() && n != BASE_FIELDS.len() + 1 {
        return Err(format!("field_count:{n}"));
    }
    for f in BASE_FIELDS {
        if !obj.contains_key(f) {
            return Err(format!("missing:{f}"));
        }
    }
    if n == BASE_FIELDS.len() + 1 && !obj.contains_key(DILITHIUM_FIELD) {
        return Err(format!("missing:{DILITHIUM_FIELD}"));
    }
    let typ = obj.get("type").and_then(|x| x.as_str()).unwrap_or("");
    if typ != COMMAND_TYPE {
        return Err(format!("wrong_type:{typ}"));
    }
    let sim = obj.get("simulation_only").and_then(|x| x.as_bool());
    if sim != Some(true) {
        return Err("simulation_only_not_true".into());
    }
    if !obj
        .get("mac")
        .and_then(|x| x.as_str())
        .is_some_and(|m| !m.is_empty())
    {
        return Err("bad_mac".into());
    }
    let dilithium_signature = obj.get(DILITHIUM_FIELD).and_then(|x| x.as_str());
    let dilithium_signature = dilithium_signature.filter(|s| !s.is_empty());
    let parts = CommandParts {
        device_id: get_str(obj, "device_id")?.to_string(),
        bus: get_u64(obj, "bus")?,
        v_ref_pu_milli: get_u64(obj, "v_ref_pu_milli")?,
        issued_at_ms: get_u64(obj, "issued_at_ms")?,
        expires_at_ms: get_u64(obj, "expires_at_ms")?,
        seq: get_u64(obj, "seq")?,
        session_id: get_str(obj, "session_id")?.to_string(),
        action_id: get_str(obj, "action_id")?.to_string(),
        dilithium_signature: dilithium_signature.map(|s| s.to_string()),
    };
    Ok(parts)
}

/// Full authorization pipeline.
pub fn authorize_command(cfg: &GateConfig, cmd: &serde_json::Value, now_ms: i64) -> GateOutcome {
    // 1-2. strict parse (type checked inside).
    let parts = match parse_command(cmd) {
        Ok(p) => p,
        Err(e) => return GateOutcome::reject(format!("parse:{e}")),
    };
    // 3. simulation_only already enforced by parse.

    // 4. device/bus binding.
    if parts.device_id != cfg.device_id || parts.bus != cfg.bus {
        return GateOutcome::reject("device_binding_mismatch");
    }

    // 5. envelope.
    if parts.v_ref_pu_milli < V_REF_MILLI_MIN || parts.v_ref_pu_milli > V_REF_MILLI_MAX {
        return GateOutcome::reject("v_ref_out_of_envelope");
    }
    if parts.bus == 0 {
        return GateOutcome::reject("bad_bus");
    }

    // 6. freshness.
    if parts.expires_at_ms < parts.issued_at_ms {
        return GateOutcome::reject("expires_before_issue");
    }
    let issued_i = parts.issued_at_ms as i64;
    let expires_i = parts.expires_at_ms as i64;
    if now_ms < issued_i - cfg.max_clock_skew_ms {
        return GateOutcome::reject("not_yet_valid");
    }
    if now_ms > expires_i {
        return GateOutcome::reject("expired");
    }

    // 7. session binding.
    if parts.session_id != cfg.session_id {
        return GateOutcome::reject("session_mismatch");
    }

    // 8. replay state.
    let mut state_initialized = false;
    let mut state = match load_state(&cfg.state_path) {
        Ok(None) => {
            state_initialized = true;
            SeqState::new(&cfg.session_id)
        }
        Ok(Some(st)) => {
            if st.session_id != cfg.session_id {
                return GateOutcome::reject("state_session_mismatch");
            }
            st
        }
        Err(StateError::Corrupt(e)) => return GateOutcome::reject(format!("corrupt_state:{e}")),
        Err(StateError::Io(e)) => return GateOutcome::reject(format!("state_io:{e}")),
    };
    // Absent device entry mirrors Python's last_seq = -1 (seq 0 allowed).
    let last_i: i64 = match state.last_for(&parts.device_id) {
        Some(n) => n as i64,
        None => -1,
    };
    if (parts.seq as i64) <= last_i {
        return GateOutcome {
            accepted: false,
            reason: "replay_detected".into(),
            last_seq: last_i,
            state_initialized,
        };
    }

    // 9. authentication: HMAC + optional ML-DSA (FIPS 204) signature.
    let mac = cmd.get("mac").and_then(|m| m.as_str()).unwrap_or("");
    let canonical = canonical_command_bytes(
        &parts.device_id,
        parts.bus,
        parts.v_ref_pu_milli,
        parts.issued_at_ms,
        parts.expires_at_ms,
        parts.seq,
        &parts.session_id,
        &parts.action_id,
    );
    if !verify_hmac_hex(&cfg.key, &canonical, mac) {
        return GateOutcome::reject("mac_invalid");
    }
    // 9b. ML-DSA signature (required when a Dilithium public key is configured).
    if let Some(ref pk) = cfg.dilithium_public_key {
        let Some(ref sig_hex) = parts.dilithium_signature else {
            return GateOutcome::reject("dilithium_signature_missing");
        };
        let sig_bytes = match hex::decode(sig_hex) {
            Ok(b) => b,
            Err(_) => return GateOutcome::reject("dilithium_signature_bad_hex"),
        };
        if sig_bytes.len() != DILITHIUM_MODE.signature_bytes() {
            return GateOutcome::reject("dilithium_signature_bad_len");
        }
        // MlDsaSignature is a thin wrapper over the raw signature bytes.
        let sig = MlDsaSignature::from_slice(&sig_bytes);
        if !MlDsaKeyPair::verify(pk, &sig, &canonical, DILITHIUM_CTX, DILITHIUM_MODE) {
            return GateOutcome::reject("dilithium_signature_invalid");
        }
    }

    // 10. persist BEFORE accept.
    state.last_seq.insert(parts.device_id.clone(), parts.seq);
    match persist_state(&cfg.state_path, &state) {
        Ok(()) => GateOutcome {
            accepted: true,
            reason: "accepted".into(),
            last_seq: parts.seq as i64,
            state_initialized,
        },
        Err(e) => GateOutcome::reject(format!("state_persistence_failed:{e}")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::authentication::hmac_hex;
    use serde_json::json;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn tmp_state(name: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        std::env::temp_dir().join(format!("gd-gate-{name}-{nanos}.json"))
    }

    fn cfg(state_path: PathBuf) -> GateConfig {
        GateConfig {
            key: b"test-key".to_vec(),
            device_id: "sim-statcom-bus18".into(),
            bus: 18,
            session_id: "sess-A".into(),
            state_path,
            max_clock_skew_ms: DEFAULT_MAX_CLOCK_SKEW_MS,
            dilithium_public_key: None,
        }
    }

    fn signed_cmd(seq: u64, key: &[u8]) -> serde_json::Value {
        let device = "sim-statcom-bus18";
        let bus = 18u64;
        let v = 1030u64;
        let issued = 10_000u64;
        let expires = 12_000u64;
        let session = "sess-A";
        let action = "act-1";
        let canonical =
            canonical_command_bytes(device, bus, v, issued, expires, seq, session, action);
        let mac = hmac_hex(key, &canonical);
        json!({
            "type": "SimStatcomReferenceV1",
            "device_id": device,
            "bus": bus,
            "v_ref_pu_milli": v,
            "issued_at_ms": issued,
            "expires_at_ms": expires,
            "seq": seq,
            "session_id": session,
            "action_id": action,
            "simulation_only": true,
            "mac": mac,
        })
    }

    #[test]
    fn accepts_fresh_authentic_command_and_rejects_replay() {
        let p = tmp_state("accept");
        let _ = std::fs::remove_file(&p);
        let g = cfg(p.clone());
        let cmd = signed_cmd(1, &g.key);
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(out.accepted, "should accept: {}", out.reason);
        assert!(out.state_initialized);
        assert_eq!(out.last_seq, 1);
        // Replay of same seq.
        let out2 = authorize_command(&g, &cmd, 10_600);
        assert!(!out2.accepted);
        assert_eq!(out2.reason, "replay_detected");
        // Lower seq also rejected.
        let older = signed_cmd(0, &g.key);
        let out3 = authorize_command(&g, &older, 10_700);
        assert!(!out3.accepted);
        // Next seq accepted.
        let next = signed_cmd(2, &g.key);
        let out4 = authorize_command(&g, &next, 10_800);
        assert!(out4.accepted, "should accept seq2: {}", out4.reason);
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn rejects_bad_mac_wrong_device_expired_session_mismatch_and_bad_envelope() {
        let p = tmp_state("rules");
        let _ = std::fs::remove_file(&p);
        let g = cfg(p.clone());

        // Bad MAC.
        let mut cmd = signed_cmd(1, &g.key);
        cmd["mac"] = json!("00".repeat(32));
        assert!(!authorize_command(&g, &cmd, 10_500).accepted);

        // Wrong device.
        let mut cmd = signed_cmd(2, &g.key);
        cmd["device_id"] = json!("other-device");
        // re-sign so MAC matches the modified payload but binding fails first
        let canon = canonical_command_bytes(
            "other-device",
            18,
            1030,
            10_000,
            12_000,
            2,
            "sess-A",
            "act-1",
        );
        cmd["mac"] = json!(hmac_hex(&g.key, &canon));
        assert_eq!(
            authorize_command(&g, &cmd, 10_500).reason,
            "device_binding_mismatch"
        );

        // Expired.
        let cmd = signed_cmd(3, &g.key);
        assert_eq!(authorize_command(&g, &cmd, 99_999).reason, "expired");

        // Session mismatch.
        let mut g2 = cfg(tmp_state("sessmis"));
        let _ = std::fs::remove_file(&g2.state_path);
        g2.session_id = "sess-B".into();
        let cmd = signed_cmd(1, &g2.key);
        assert_eq!(
            authorize_command(&g2, &cmd, 10_500).reason,
            "session_mismatch"
        );
        let _ = std::fs::remove_file(&p);
        let _ = std::fs::remove_file(&g2.state_path);
    }

    #[test]
    fn rejects_float_json_numbers_and_unknown_fields() {
        let p = tmp_state("strict");
        let _ = std::fs::remove_file(&p);
        let g = cfg(p.clone());

        let mut cmd = signed_cmd(1, &g.key);
        cmd["v_ref_pu_milli"] = json!(1030.0); // float, even if integral
        assert!(authorize_command(&g, &cmd, 10_500).reason.contains("parse"));

        let mut cmd = signed_cmd(1, &g.key);
        cmd["extra_field"] = json!(1);
        assert!(authorize_command(&g, &cmd, 10_500).reason.contains("parse"));

        let mut cmd = signed_cmd(1, &g.key);
        cmd["simulation_only"] = json!(false);
        assert!(authorize_command(&g, &cmd, 10_500).reason.contains("parse"));
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn corrupt_state_fails_closed() {
        let p = tmp_state("corrupt");
        std::fs::write(&p, "{{{{").unwrap();
        let g = cfg(p.clone());
        let cmd = signed_cmd(1, &g.key);
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(!out.accepted);
        assert!(out.reason.contains("corrupt_state"));
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn envelope_bounds() {
        let p = tmp_state("env");
        let _ = std::fs::remove_file(&p);
        let g = cfg(p.clone());
        // Build a command outside [1000, 1050] with a valid MAC for it.
        let device = "sim-statcom-bus18";
        let canonical =
            canonical_command_bytes(device, 18, 1200, 10_000, 12_000, 1, "sess-A", "act-1");
        let cmd = json!({
            "type": "SimStatcomReferenceV1",
            "device_id": device,
            "bus": 18,
            "v_ref_pu_milli": 1200,
            "issued_at_ms": 10_000,
            "expires_at_ms": 12_000,
            "seq": 1,
            "session_id": "sess-A",
            "action_id": "act-1",
            "simulation_only": true,
            "mac": hmac_hex(&g.key, &canonical),
        });
        assert_eq!(
            authorize_command(&g, &cmd, 10_500).reason,
            "v_ref_out_of_envelope"
        );
        let _ = std::fs::remove_file(&p);
    }

    // ---- ML-DSA (FIPS 204) tests ----

    fn ml_dsa_cmd(seq: u64, key: &[u8], kp: &MlDsaKeyPair) -> serde_json::Value {
        let device = "sim-statcom-bus18";
        let bus = 18u64;
        let v = 1030u64;
        let issued = 10_000u64;
        let expires = 12_000u64;
        let session = "sess-A";
        let action = "act-1";
        let canonical =
            canonical_command_bytes(device, bus, v, issued, expires, seq, session, action);
        let sig = kp.sign(&canonical, DILITHIUM_CTX).expect("dilithium sign");
        let sig_hex = hex::encode(sig.as_bytes());
        json!({
            "type": "SimStatcomReferenceV1",
            "device_id": device,
            "bus": bus,
            "v_ref_pu_milli": v,
            "issued_at_ms": issued,
            "expires_at_ms": expires,
            "seq": seq,
            "session_id": session,
            "action_id": action,
            "simulation_only": true,
            "mac": hmac_hex(key, &canonical),
            "dilithium_signature": sig_hex,
        })
    }

    #[test]
    fn ml_dsa_accepts_valid_signature() {
        let p = tmp_state("ml_dsa_ok");
        let _ = std::fs::remove_file(&p);
        let kp = MlDsaKeyPair::generate_deterministic(DILITHIUM_MODE, &[42u8; 32]);
        let pk = kp.public_key().to_vec();
        let mut g = cfg(p.clone());
        g.dilithium_public_key = Some(pk);
        let cmd = ml_dsa_cmd(1, &g.key, &kp);
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(out.accepted, "should accept: {}", out.reason);
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn ml_dsa_rejects_missing_signature_when_pk_configured() {
        let p = tmp_state("ml_dsa_missing");
        let _ = std::fs::remove_file(&p);
        let kp = MlDsaKeyPair::generate_deterministic(DILITHIUM_MODE, &[43u8; 32]);
        let pk = kp.public_key().to_vec();
        let mut g = cfg(p.clone());
        g.dilithium_public_key = Some(pk);
        // HMAC-only command (no dilithium_signature field) — 11 fields.
        let device = "sim-statcom-bus18";
        let bus = 18u64;
        let v = 1030u64;
        let issued = 10_000u64;
        let expires = 12_000u64;
        let session = "sess-A";
        let action = "act-1";
        let seq = 1u64;
        let canonical =
            canonical_command_bytes(device, bus, v, issued, expires, seq, session, action);
        let cmd = json!({
            "type": "SimStatcomReferenceV1",
            "device_id": device,
            "bus": bus,
            "v_ref_pu_milli": v,
            "issued_at_ms": issued,
            "expires_at_ms": expires,
            "seq": seq,
            "session_id": session,
            "action_id": action,
            "simulation_only": true,
            "mac": hmac_hex(&g.key, &canonical),
        });
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(!out.accepted);
        assert_eq!(out.reason, "dilithium_signature_missing");
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn ml_dsa_rejects_invalid_signature() {
        let p = tmp_state("ml_dsa_bad");
        let _ = std::fs::remove_file(&p);
        let kp = MlDsaKeyPair::generate_deterministic(DILITHIUM_MODE, &[44u8; 32]);
        let pk = kp.public_key().to_vec();
        let mut g = cfg(p.clone());
        g.dilithium_public_key = Some(pk);
        // Corrupt the signature bytes.
        let mut cmd = ml_dsa_cmd(1, &g.key, &kp);
        cmd["dilithium_signature"] = json!("00".repeat(64));
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(!out.accepted);
        assert!(
            out.reason.contains("dilithium_signature"),
            "got: {}",
            out.reason
        );
        let _ = std::fs::remove_file(&p);
    }

    #[test]
    fn ml_dsa_hmac_only_when_no_pk_configured() {
        let p = tmp_state("ml_dsa_hmac_only");
        let _ = std::fs::remove_file(&p);
        let g = cfg(p.clone()); // dilithium_public_key = None
                                // Command without dilithium_signature should be accepted (HMAC-only).
        let device = "sim-statcom-bus18";
        let bus = 18u64;
        let v = 1030u64;
        let issued = 10_000u64;
        let expires = 12_000u64;
        let session = "sess-A";
        let action = "act-1";
        let seq = 1u64;
        let canonical =
            canonical_command_bytes(device, bus, v, issued, expires, seq, session, action);
        let cmd = json!({
            "type": "SimStatcomReferenceV1",
            "device_id": device,
            "bus": bus,
            "v_ref_pu_milli": v,
            "issued_at_ms": issued,
            "expires_at_ms": expires,
            "seq": seq,
            "session_id": session,
            "action_id": action,
            "simulation_only": true,
            "mac": hmac_hex(&g.key, &canonical),
        });
        let out = authorize_command(&g, &cmd, 10_500);
        assert!(out.accepted, "HMAC-only should accept: {}", out.reason);
        let _ = std::fs::remove_file(&p);
    }
}
