//! `gate_bench` — end-to-end gate verdict latency benchmark (Track D).
//!
//! Measures the FULL `run_job(authorize_command)` path: JSON parse,
//! all gate rules, HMAC, persist-before-accept state write, verdict
//! serialize — per iteration, on this machine, deterministic inputs.
//!
//! Usage: `gate_bench [iterations] [state_path]`  (default100000, tmp)
//! Prints one JSON object to stdout. SIMULATION ONLY.

use serde_json::json;
use std::time::Instant;

fn valid_job(seq: i64, now_ms: i64, state: &str) -> String {
    // Signed with the same canonical bytes + HMAC the gate verifies
    // (authentication::{canonical_command_bytes, hmac_hex} are public).
    let key = crate_key();
    let canonical = grid_defender_core::authentication::canonical_command_bytes(
        "sim-statcom-bus18",
        18,
        1030,
        (now_ms - 100) as u64,
        (now_ms + 1000) as u64,
        seq as u64,
        "sess-bench",
        &format!("act-bench-{seq}"),
    );
    let mac = grid_defender_core::authentication::hmac_hex(&key, &canonical);
    let cmd = json!({
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": now_ms - 100,
        "expires_at_ms": now_ms + 1000,
        "seq": seq,
        "session_id": "sess-bench",
        "action_id": format!("act-bench-{seq}"),
        "simulation_only": true,
        "mac": mac
    });
    json!({
        "mode": "authorize_command",
        "command": cmd,
        "key_hex": KEY_HEX,
        "now_ms": now_ms,
        "state_path": state,
        "session_id": "sess-bench"
    })
    .to_string()
}

const KEY_HEX: &str = "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738";

fn crate_key() -> Vec<u8> {
    hex::decode(KEY_HEX).expect("static key hex")
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let n: usize = args.get(1).and_then(|s| s.parse().ok()).unwrap_or(100_000);
    let state = args.get(2).cloned().unwrap_or_else(|| {
        std::env::temp_dir()
            .join(format!("gate_bench_state_{}.json", std::process::id()))
            .to_string_lossy()
            .into_owned()
    });
    let _ = std::fs::remove_file(&state);

    let mut nanos: Vec<u64> = Vec::with_capacity(n);
    let mut rejected = 0usize;
    let start = 1_700_000_000_000i64;
    for i in 0..n {
        let seq = i as i64 + 1;
        let now = start + i as i64 * 10;
        let job = valid_job(seq, now, &state);
        let t0 = Instant::now();
        let out = grid_defender_core::run_job(&job);
        nanos.push(t0.elapsed().as_nanos() as u64);
        let ok = serde_json::from_str::<serde_json::Value>(&out)
            .ok()
            .and_then(|v| v.get("accepted").and_then(|a| a.as_bool()))
            .unwrap_or(false);
        if !ok {
            rejected += 1;
            if rejected <= 3 {
                eprintln!("unexpected reject at seq {seq}: {out}");
            }
        }
    }
    nanos.sort_unstable();
    let pct = |p: f64| -> u64 {
        let k = ((p / 100.0) * (nanos.len() as f64 - 1.0)).round() as usize;
        nanos[k.min(nanos.len() - 1)]
    };
    let mean = nanos.iter().sum::<u64>() / nanos.len().max(1) as u64;
    let report = json!({
        "analysis": "gate verdict latency (full run_job authorize path)",
        "iterations": n,
        "rejected": rejected,
        "state_persistence": "persist-before-accept included (real file write)",
        "latency_ns": {
            "p50": pct(50.0),
            "p95": pct(95.0),
            "p99": pct(99.0),
            "max": nanos[nanos.len() - 1],
            "mean": mean,
        },
        "budget_note": "freshness window is250000000 ns; headroom = budget/p99",
        "promotion": "evidence only — no promotion implied",
    });
    println!("{}", serde_json::to_string(&report).unwrap());
    let _ = std::fs::remove_file(&state);
    if rejected > 0 {
        std::process::exit(1);
    }
}
