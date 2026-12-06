//! `grid_defender` - thin CLI wrapper around [`grid_defender_core::run_job`].
//!
//! Usage: `grid_defender <job.json>`
//!
//! SIMULATION ONLY: produces authorization verdicts for simulated commands.
//! It is not connected to physical equipment. See the crate docs.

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
            println!(
                r#"{{"accepted":false,"reason":"job_read_failed:{}"}}"#,
                e.to_string().replace('"', "'")
            );
            exit(0); // fail-closed verdict still goes to stdout as JSON
        }
    };
    println!("{}", grid_defender_core::run_job(&input));
}
