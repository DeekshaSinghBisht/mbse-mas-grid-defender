//! `gate_daemon` — S1 networked gate: a real UDP transport around `run_job`.
//!
//! Stage S1 of the staged reality ladder (docs/external_review_and_hil.md
//! §3a): the exact certified gate pipeline (authorize_command / verify_ack /
//! full_mock_flow) reachable over a real socket instead of a subprocess
//! file hand-off. Real kernel networking, real RTT — simulated endpoints.
//!
//! SIMULATION ONLY. An `accepted` verdict covers a simulated command; it
//! never indicates a physical action. This daemon must never be wired to
//! real equipment.
//!
//! Usage: `gate_daemon <bind-addr>`   e.g. `gate_daemon 127.0.0.1:9797`
//! Datagram -> job JSON (UTF-8) -> `run_job` -> verdict JSON echoed back
//! to the source address. Non-UTF-8 / oversized datagrams fail closed.

use std::env;
use std::io::Write;
use std::net::UdpSocket;
use std::time::Duration;

const MAX_DATAGRAM: usize = 64 * 1024;

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 2 {
        eprintln!("usage: {} <bind-addr>  (e.g. 127.0.0.1:9797)", args[0]);
        std::process::exit(2);
    }
    let sock = match UdpSocket::bind(&args[1]) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("bind_failed: {e}");
            std::process::exit(2);
        }
    };
    // Keep datagrams bounded; allow slightly larger than a max job.
    let _ = sock.set_read_timeout(Some(Duration::from_secs(30)));
    match sock.local_addr() {
        Ok(a) => println!("gate_daemon listening on {a}"),
        Err(_) => println!("gate_daemon listening"),
    }
    let _ = std::io::stdout().flush();

    let mut buf = vec![0u8; MAX_DATAGRAM + 1];
    loop {
        match sock.recv_from(&mut buf) {
            Ok((n, peer)) => {
                let out = if n > MAX_DATAGRAM {
                    r#"{"accepted":false,"reason":"datagram_too_large"}"#.to_string()
                } else {
                    match std::str::from_utf8(&buf[..n]) {
                        Ok(s) => grid_defender_core::run_job(s),
                        Err(_) => r#"{"accepted":false,"reason":"non_utf8_datagram"}"#.to_string(),
                    }
                };
                if let Err(e) = sock.send_to(out.as_bytes(), peer) {
                    eprintln!("send_error: {e}");
                }
            }
            Err(e) => {
                if e.kind() == std::io::ErrorKind::WouldBlock
                    || e.kind() == std::io::ErrorKind::TimedOut
                {
                    continue;
                }
                eprintln!("recv_error: {e}");
            }
        }
    }
}
