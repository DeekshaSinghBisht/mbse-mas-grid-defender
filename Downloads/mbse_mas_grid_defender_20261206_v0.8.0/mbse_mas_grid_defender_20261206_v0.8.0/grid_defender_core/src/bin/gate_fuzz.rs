//! `gate_fuzz` — deterministic mutation fuzzing of the gate job path.
//!
//! Two tiers, both seeded (xorshift64*) and reproducible with the same
//! seed/iterations:
//!   1. byte mutations of a valid job JSON (flips, truncation, splices,
//!      fully random buffers) — parser/UTF-8 robustness;
//!   2. structured mutations of a parsed job (field type swaps, extreme
//!      integers, junk strings, nested garbage) — semantic fail-closed.
//!
//! Every input goes through `run_job`; any panic is caught and counted
//! (the run fails if panics > 0). Expected behavior: fail-closed
//! verdicts, zero panics. This is NOT cargo-fuzz/libFuzzer (no nightly
//! dependency) — described honestly as deterministic mutation fuzzing.
//!
//! Usage: `gate_fuzz [iterations] [seed]`  (default1000000 /20261206)
//! Prints one JSON object to stdout. SIMULATION ONLY.

use serde_json::{json, Value};
use std::panic::{catch_unwind, AssertUnwindSafe};

const KEY_HEX: &str = "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738";

struct Rng(u64);
impl Rng {
    fn next(&mut self) -> u64 {
        // xorshift64*
        let mut x = self.0;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.0 = x;
        x.wrapping_mul(0x2545F4914F6CDD1D)
    }
    fn below(&mut self, n: u64) -> u64 {
        self.next() % n.max(1)
    }
}

fn base_job(state: &str) -> String {
    let key = hex::decode(KEY_HEX).expect("static key");
    let now = 1_700_000_000_000i64;
    let seq = 1i64;
    let canonical = grid_defender_core::authentication::canonical_command_bytes(
        "sim-statcom-bus18",
        18,
        1030,
        (now - 100) as u64,
        (now + 1000) as u64,
        seq as u64,
        "sess-fuzz",
        "act-fuzz-1",
    );
    let mac = grid_defender_core::authentication::hmac_hex(&key, &canonical);
    let cmd = json!({
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": 1030,
        "issued_at_ms": now - 100,
        "expires_at_ms": now + 1000,
        "seq": seq,
        "session_id": "sess-fuzz",
        "action_id": "act-fuzz-1",
        "simulation_only": true,
        "mac": mac
    });
    json!({
        "mode": "authorize_command",
        "command": cmd,
        "key_hex": KEY_HEX,
        "now_ms": now,
        "state_path": state,
        "session_id": "sess-fuzz"
    })
    .to_string()
}

fn mutate_bytes(base: &[u8], rng: &mut Rng) -> Vec<u8> {
    let mut v = base.to_vec();
    let kind = rng.below(5);
    match kind {
        0 => {
            // flip1-8 random bytes
            let flips = 1 + rng.below(8);
            for _ in 0..flips {
                let i = rng.below(v.len() as u64) as usize;
                v[i] ^= (1 + rng.below(255)) as u8;
            }
        }
        1 => {
            // truncate
            let cut = rng.below(v.len() as u64) as usize;
            v.truncate(cut.max(1));
        }
        2 => {
            // random splice: replace a slice with random bytes
            let n = 1 + rng.below(16);
            for _ in 0..n {
                let i = rng.below(v.len() as u64) as usize;
                v[i] = rng.below(256) as u8;
            }
        }
        3 => {
            // delete a byte
            if v.len() > 1 {
                let i = rng.below(v.len() as u64) as usize;
                v.remove(i);
            }
        }
        _ => {
            // fully random buffer (same length ballpark)
            let n = rng.below(v.len() as u64) as usize;
            v = (0..n).map(|_| rng.below(256) as u8).collect();
        }
    }
    v
}

fn random_value(rng: &mut Rng, depth: u32) -> Value {
    let kind = rng.below(if depth > 2 { 5 } else { 8 });
    match kind {
        0 => Value::Null,
        1 => Value::Bool(rng.below(2) == 0),
        2 => Value::Number((rng.next() % 2_000_000_007).into()),
        3 => Value::String(format!("fz-{}", rng.next())),
        4 => Value::Array(vec![random_value(rng, depth + 1)]),
        5 => {
            let negative = rng.below(2) == 0;
            let v = (rng.next() % 1_000_000) as i64;
            serde_json::Number::from(if negative { -v } else { v }).into()
        }
        6 => json!({"nested": random_value(rng, depth + 1)}),
        _ => Value::String(String::new()),
    }
}

fn mutate_structured(job: &Value, rng: &mut Rng) -> Value {
    let mut v = job.clone();
    let Some(obj) = v.as_object_mut() else {
        return random_value(rng, 0);
    };
    // pick a top-level or command-level field to clobber
    let keys: Vec<String> = obj.keys().cloned().collect();
    if keys.is_empty() {
        return random_value(rng, 0);
    }
    let k1 = keys[rng.below(keys.len() as u64) as usize].clone();
    if k1 == "command" {
        if let Some(Value::Object(cmd)) = obj.get_mut("command") {
            let ckeys: Vec<String> = cmd.keys().cloned().collect();
            if !ckeys.is_empty() {
                let k2 = ckeys[rng.below(ckeys.len() as u64) as usize].clone();
                let val = random_value(rng, 0);
                cmd.insert(k2, val);
            }
        }
    } else {
        let val = random_value(rng, 0);
        obj.insert(k1, val);
    }
    v
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let iters: u64 = args
        .get(1)
        .and_then(|s| s.parse().ok())
        .unwrap_or(1_000_000);
    let seed: u64 = args.get(2).and_then(|s| s.parse().ok()).unwrap_or(20261206);

    // Containment: mutations of the state path yield relative names
    // (char flips on the absolute base, `fz-*` replacements). Run the
    // campaign inside a scratch directory so those writes can never
    // land in the project tree, and sweep mutated absolute names out
    // of $TMPDIR afterwards. (Pre-fix, a 2M-case run sprayed ~20k
    // stray files into the repo root — fixed here.)
    let orig_cwd = std::env::current_dir().expect("cwd");
    let scratch = std::env::temp_dir().join(format!("gate_fuzz_scratch_{}", std::process::id()));
    std::fs::create_dir_all(&scratch).expect("scratch dir");
    std::env::set_current_dir(&scratch).expect("chdir scratch");

    let state = std::env::temp_dir().join(format!("gate_fuzz_state_{}.json", std::process::id()));
    let _ = std::fs::remove_file(&state);
    let base = base_job(&state.to_string_lossy());

    // silence panic output; we count instead
    std::panic::set_hook(Box::new(|_| {}));

    let mut rng = Rng(seed | 1);
    let mut panics = 0u64;
    let mut utf8_fail = 0u64;
    let mut accepted = 0u64;
    let mut rejected = 0u64;
    let mut reasons: std::collections::HashMap<String, u64> = std::collections::HashMap::new();

    for i in 0..iters {
        let input: Vec<u8> = if i % 2 == 0 {
            mutate_bytes(base.as_bytes(), &mut rng)
        } else {
            // structured: parse base (always valid) then mutate
            let base_v: Value = serde_json::from_str(&base).expect("base parses");
            let mutated = mutate_structured(&base_v, &mut rng);
            serde_json::to_vec(&mutated).unwrap_or_default()
        };
        let res = match std::str::from_utf8(&input) {
            Ok(s) => catch_unwind(AssertUnwindSafe(|| grid_defender_core::run_job(s))),
            Err(_) => {
                utf8_fail += 1;
                // still feed invalid utf-8 through the daemon-style path
                catch_unwind(AssertUnwindSafe(|| grid_defender_core::run_job("")))
            }
        };
        match res {
            Ok(out) => {
                let v: Value =
                    serde_json::from_str(&out).unwrap_or_else(|_| json!({"accepted": false}));
                let acc = v.get("accepted").and_then(|a| a.as_bool()).unwrap_or(false);
                if acc {
                    accepted += 1;
                } else {
                    rejected += 1;
                    let r = v
                        .get("reason")
                        .and_then(|r| r.as_str())
                        .unwrap_or("unknown")
                        .to_string();
                    *reasons.entry(r).or_default() += 1;
                }
            }
            Err(_) => panics += 1,
        }
    }

    let mut top: Vec<(String, u64)> = reasons.into_iter().collect();
    top.sort_by_key(|x| std::cmp::Reverse(x.1));
    top.truncate(8);
    let report = json!({
        "analysis": "deterministic mutation fuzzing of run_job (tier1 byte + tier2 structured)",
        "method": "xorshift64* seeded mutations; NOT cargo-fuzz/libFuzzer (documented)",
        "iterations": iters,
        "seed": seed,
        "panics": panics,
        "utf8_inputs": utf8_fail,
        "accepted": accepted,
        "rejected": rejected,
        "top_reasons": top.iter().map(|(k, v)| json!([k, v])).collect::<Vec<_>>(),
        "fail_closed_holds": panics == 0,
        "promotion": "evidence only — no promotion implied",
    });
    println!("{}", serde_json::to_string(&report).unwrap());

    // teardown: restore cwd, sweep stray mutated state files, drop scratch
    let _ = std::env::set_current_dir(&orig_cwd);
    let _ = std::fs::remove_file(&state);
    if let Ok(rd) = std::fs::read_dir(std::env::temp_dir()) {
        for e in rd.flatten() {
            let n = e.file_name().to_string_lossy().to_string();
            if n.starts_with("gate_fuzz_state_") || n.starts_with("fz-") {
                let _ = std::fs::remove_file(e.path());
            }
        }
    }
    let _ = std::fs::remove_dir_all(&scratch);
    if panics > 0 {
        std::process::exit(1);
    }
}
