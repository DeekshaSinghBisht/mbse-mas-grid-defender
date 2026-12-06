//! Sequence-number replay protection with persistent simulation state.
//!
//! State file (JSON): `{"session_id": "...", "last_seq": {"<device>": n}}`
//!
//! Rules:
//! - Missing state file at gate construction => initialize fresh (first boot).
//! - Corrupt / unreadable state => fail closed (authorize returns reject).
//! - Session id stored in state must match the gate session.
//! - A command's `seq` must be strictly greater than the stored last seq.
//!
//! Persistence here is a local file write. It does NOT prove rollback
//! resistance, power-loss safety, or multi-host fencing.

use serde_json::{json, Value};
use std::collections::BTreeMap;
use std::fs;
use std::io;
use std::path::Path;

#[derive(Debug, Clone, PartialEq)]
pub struct SeqState {
    pub session_id: String,
    pub last_seq: BTreeMap<String, u64>,
}

#[derive(Debug)]
pub enum StateError {
    Corrupt(String),
    Io(String),
}

impl std::fmt::Display for StateError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            StateError::Corrupt(e) => write!(f, "corrupt:{e}"),
            StateError::Io(e) => write!(f, "io:{e}"),
        }
    }
}

impl SeqState {
    pub fn new(session_id: &str) -> Self {
        SeqState {
            session_id: session_id.to_string(),
            last_seq: BTreeMap::new(),
        }
    }

    pub fn last_for(&self, device: &str) -> Option<u64> {
        self.last_seq.get(device).copied()
    }

    pub fn to_value(&self) -> Value {
        let last: serde_json::Map<String, Value> = self
            .last_seq
            .iter()
            .map(|(k, v)| (k.clone(), json!(v)))
            .collect();
        json!({ "session_id": self.session_id, "last_seq": Value::Object(last) })
    }
}

/// Load state. `Ok(None)` = file missing (first boot). `Err(Corrupt)` must
/// fail closed.
pub fn load_state(path: &Path) -> Result<Option<SeqState>, StateError> {
    let raw = match fs::read_to_string(path) {
        Ok(s) => s,
        Err(e) if e.kind() == io::ErrorKind::NotFound => return Ok(None),
        Err(e) => return Err(StateError::Io(e.to_string())),
    };
    let v: Value =
        serde_json::from_str(&raw).map_err(|e| StateError::Corrupt(format!("json: {e}")))?;
    let session = v
        .get("session_id")
        .and_then(|x| x.as_str())
        .ok_or_else(|| StateError::Corrupt("missing session_id".into()))?
        .to_string();
    let last = v
        .get("last_seq")
        .and_then(|x| x.as_object())
        .ok_or_else(|| StateError::Corrupt("missing last_seq".into()))?;
    let mut map = BTreeMap::new();
    for (k, val) in last {
        match val.as_u64() {
            Some(n) => {
                map.insert(k.clone(), n);
            }
            None => return Err(StateError::Corrupt(format!("bad seq value for {k}"))),
        }
    }
    Ok(Some(SeqState {
        session_id: session,
        last_seq: map,
    }))
}

/// Atomically persist state (write temp file in same directory, fsync, rename).
pub fn persist_state(path: &Path, state: &SeqState) -> Result<(), StateError> {
    let dir = path
        .parent()
        .ok_or_else(|| StateError::Io("state path has no parent".into()))?;
    fs::create_dir_all(dir).map_err(|e| StateError::Io(e.to_string()))?;
    let tmp = dir.join(format!(
        ".{}.tmp-{}",
        path.file_name()
            .map(|s| s.to_string_lossy().to_string())
            .unwrap_or_else(|| "state".into()),
        std::process::id()
    ));
    let data = serde_json::to_string_pretty(&state.to_value())
        .map_err(|e| StateError::Io(e.to_string()))?;
    fs::write(&tmp, data).map_err(|e| StateError::Io(e.to_string()))?;
    // Best-effort fsync of the file.
    if let Ok(f) = fs::OpenOptions::new().write(true).open(&tmp) {
        let _ = f.sync_all();
    }
    fs::rename(&tmp, path).map_err(|e| {
        let _ = fs::remove_file(&tmp);
        StateError::Io(e.to_string())
    })?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::{SystemTime, UNIX_EPOCH};

    fn tmp_path(name: &str) -> std::path::PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        std::env::temp_dir().join(format!("gd-state-test-{name}-{nanos}.json"))
    }

    #[test]
    fn missing_state_is_none_and_persist_roundtrip() {
        let p = tmp_path("roundtrip");
        let _ = fs::remove_file(&p);
        assert!(load_state(&p).unwrap().is_none());
        let mut st = SeqState::new("sess-1");
        st.last_seq.insert("dev".into(), 7);
        persist_state(&p, &st).unwrap();
        let back = load_state(&p).unwrap().expect("state exists");
        assert_eq!(back.session_id, "sess-1");
        assert_eq!(back.last_for("dev"), Some(7));
        let _ = fs::remove_file(&p);
    }

    #[test]
    fn corrupt_state_fails_closed() {
        let p = tmp_path("corrupt");
        fs::write(&p, "{not json").unwrap();
        assert!(matches!(load_state(&p), Err(StateError::Corrupt(_))));
        let _ = fs::remove_file(&p);
    }

    #[test]
    fn non_integer_seq_fails_closed() {
        let p = tmp_path("badseq");
        fs::write(&p, r#"{"session_id":"s","last_seq":{"d":"not-a-number"}}"#).unwrap();
        assert!(matches!(load_state(&p), Err(StateError::Corrupt(_))));
        let _ = fs::remove_file(&p);
    }
}
