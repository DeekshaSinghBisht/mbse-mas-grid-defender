//! `guarded_simulation` - the guarded mock-flow entry point invoked by the
//! Python experiment runner (`control.runner.GateBridge`).
//!
//! Usage: `guarded_simulation <job.json>` -> one JSON verdict on stdout.
//!
//! SIMULATION ONLY. An `accepted` verdict covers a simulated command inside
//! the simulation; it never indicates a physical action. This binary must
//! never be wired to real equipment.

use std::env;
use std::fs;
use std::process::exit;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 2 {
        eprintln!("usage: {} <job.json>", args[0]);
        exit(2);
    }
    let input = match fs::read_to_string(&args[1]) {
        Ok(s) => s,
        Err(e) => {
            // Fail closed with a machine-readable verdict.
            println!(
                r#"{{"accepted":false,"reason":"job_read_failed:{}"}}"#,
                e.to_string().replace('"', "'")
            );
            exit(0);
        }
    };
    print!("{}", grid_defender_core::run_job(&input));
}
