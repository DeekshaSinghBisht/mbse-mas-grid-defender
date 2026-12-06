//! HMAC authentication with explicit domain separation (SIMULATION ONLY).
//!
//! Message layout: `griddefender/v1|<MessageType>|key=value|...`
//! The message type is part of the signed bytes, so a MAC produced for one
//! message type can never validate for another (command vs ack vs future
//! types).
//!
//! Keys are symmetric test keys. This is NOT production key custody.

use hmac::{Hmac, Mac};
use sha2::Sha256;

pub const DOMAIN_PREFIX: &str = "griddefender/v1";
pub const COMMAND_TYPE: &str = "SimStatcomReferenceV1";
pub const ACK_TYPE: &str = "SimStatcomAckV1";

pub type HmacSha256 = Hmac<Sha256>;

/// Compute HMAC-SHA256 and return lowercase hex.
pub fn hmac_hex(key: &[u8], message: &[u8]) -> String {
    let mut mac = HmacSha256::new_from_slice(key).expect("HMAC accepts any key length");
    mac.update(message);
    hex::encode(mac.finalize().into_bytes())
}

/// Constant-time-ish verification: compare computed vs provided hex MAC.
pub fn verify_hmac_hex(key: &[u8], message: &[u8], provided_hex: &str) -> bool {
    let expected = hmac_hex(key, message);
    if expected.len() != provided_hex.len() {
        return false;
    }
    // Manual constant-time comparison (avoid early exit on first diff).
    let a = expected.as_bytes();
    let b = provided_hex.as_bytes();
    let mut diff = 0u8;
    for i in 0..a.len() {
        diff |= a[i] ^ b[i];
    }
    diff == 0
}

/// Canonical bytes for a SimStatcomReferenceV1 command (unsigned payload).
///
/// Field order is fixed and alphabetical-after-type; all values are integers
/// or short strings so Python and Rust serialization cannot diverge on float
/// formatting.
#[allow(clippy::too_many_arguments)]
pub fn canonical_command_bytes(
    device_id: &str,
    bus: u64,
    v_ref_pu_milli: u64,
    issued_at_ms: u64,
    expires_at_ms: u64,
    seq: u64,
    session_id: &str,
    action_id: &str,
) -> Vec<u8> {
    let s = format!(
        "{DOMAIN_PREFIX}|{COMMAND_TYPE}|action={action_id}|bus={bus}|device={device_id}\
         |expires_at_ms={expires_at_ms}|issued_at_ms={issued_at_ms}|seq={seq}\
         |session={session_id}|sim=true|v_ref_pu_milli={v_ref_pu_milli}"
    );
    s.into_bytes()
}

/// Canonical bytes for a SimStatcomAckV1 acknowledgment (unsigned payload).
#[allow(clippy::too_many_arguments)]
pub fn canonical_ack_bytes(
    device_id: &str,
    bus: u64,
    action_id: &str,
    command_seq: u64,
    target_pu_milli: u64,
    ack_time_ms: u64,
    accepted: bool,
    failure_code: Option<&str>,
) -> Vec<u8> {
    let failure = match failure_code {
        Some(s) if !s.is_empty() => s.to_string(),
        _ => "none".to_string(),
    };
    let s = format!(
        "{DOMAIN_PREFIX}|{ACK_TYPE}|accepted={}\
         |action={action_id}|bus={bus}|device={device_id}|failure={failure}\
         |seq={command_seq}|sim=true|target_pu_milli={target_pu_milli}|t_ack={ack_time_ms}",
        if accepted { "true" } else { "false" }
    );
    s.into_bytes()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hmac_is_deterministic_and_hex() {
        let k = b"test-key";
        let a = hmac_hex(k, b"hello");
        let b = hmac_hex(k, b"hello");
        assert_eq!(a, b);
        assert_eq!(a.len(), 64);
        assert!(a.chars().all(|c| c.is_ascii_hexdigit()));
    }

    #[test]
    fn domain_separation_command_vs_ack() {
        // Identical field values must still produce different MACs because
        // the message type is part of the signed bytes.
        let cmd = canonical_command_bytes("dev", 18, 1030, 0, 1000, 1, "s", "a");
        let ack = canonical_ack_bytes("dev", 18, "a", 1, 1030, 5, true, None);
        let k = b"k";
        assert_ne!(hmac_hex(k, &cmd), hmac_hex(k, &ack));
        // And a command MAC must not verify against ack bytes.
        let cmd_mac = hmac_hex(k, &cmd);
        assert!(!verify_hmac_hex(k, &ack, &cmd_mac));
    }

    #[test]
    fn key_change_invalidates_mac() {
        let msg = canonical_command_bytes("dev", 18, 1030, 0, 1000, 1, "s", "a");
        let mac = hmac_hex(b"key1", &msg);
        assert!(!verify_hmac_hex(b"key2", &msg, &mac));
    }
}
