#!/usr/bin/env python3
"""S1 networked-gate evidence (reality ladder §3a, stage S1).

Runs the Rust `gate_daemon` behind a REAL UDP socket and drives it with
a class-balanced campaign of operator commands:

    valid, tampered_mac, replayed_seq, expired, envelope_violation,
    wrong_session, valid_after_attack

Records per-class verdict counts and RTT percentiles (p50/p95/p99/max).
This is NETWORKED-DEPLOYMENT evidence on loopback — not HIL, not
cross-host; run `scripts/s2_netem.sh` on a second host for impaired
links (stage S2).

Usage:
    python scripts/s1_networked_gate.py                 # default loopback
    python scripts/s1_networked_gate.py --bind 0.0.0.0:9797 --port9797
"""
from __future__ import annotations

import argparse
import json
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from control.protocol import sign_command  # noqa: E402

KEY_HEX = "6d6573682d646566656e6465722d746573742d6b65792d303132333435363738"
KEY = bytes.fromhex(KEY_HEX)
DEFAULT_BIN = ROOT / "grid_defender_core/target/debug/gate_daemon"
BASE_NOW = 1_700_000_000_000


def make_cmd(seq: int, now_ms: int, *, v_ref: int = 1030,
             issued: int | None = None, expires: int | None = None,
             session: str = "sess-s1") -> dict:
    cmd = {
        "type": "SimStatcomReferenceV1",
        "device_id": "sim-statcom-bus18",
        "bus": 18,
        "v_ref_pu_milli": v_ref,
        "issued_at_ms": (now_ms - 100) if issued is None else issued,
        "expires_at_ms": (now_ms + 1000) if expires is None else expires,
        "seq": seq,
        "session_id": session,
        "action_id": f"act-s1-{seq}-{now_ms % 100000}",
        "simulation_only": True,
    }
    return sign_command(KEY, cmd)


def make_job(cmd: dict, now_ms: int, state: Path,
             session: str = "sess-s1") -> dict:
    return {
        "mode": "authorize_command",
        "command": cmd,
        "key_hex": KEY_HEX,
        "now_ms": int(now_ms),
        "state_path": str(state),
        "session_id": session,
    }


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start_daemon(bin_path: Path, bind: str,
                 timeout_s: float = 15.0) -> subprocess.Popen:
    if not bin_path.exists():
        raise FileNotFoundError(
            f"gate_daemon missing: {bin_path} — run `make gate` first")
    proc = subprocess.Popen(
        [str(bin_path), bind],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if proc.poll() is not None:
            err = proc.stderr.read() if proc.stderr else ""
            raise RuntimeError(f"daemon exited early: {err}")
        line = ""
        if proc.stdout:
            # non-blocking-ish: the listening line is the first flush
            import select
            r, _, _ = select.select([proc.stdout], [], [], 0.2)
            if r:
                line = proc.stdout.readline()
        if "listening" in line:
            return proc
        time.sleep(0.05)
    proc.kill()
    raise TimeoutError("daemon did not report listening")


def rpc(sock: socket.socket, addr: tuple, job: dict,
        timeout_s: float = 3.0) -> tuple[dict, float]:
    payload = json.dumps(job, sort_keys=True).encode()
    t0 = time.perf_counter()
    sock.sendto(payload, addr)
    data, _ = sock.recvfrom(65536)
    rtt = (time.perf_counter() - t0) * 1000.0
    return json.loads(data), rtt


def percentile(xs: list[float], p: float) -> float:
    if not xs:
        return float("nan")
    ys = sorted(xs)
    k = min(len(ys) - 1, max(0, int(round(p / 100.0 * (len(ys) - 1)))))
    return ys[k]


def run_campaign(bind: str, state: Path, n_per_class: int = 10,
                 daemon_bin: Path = DEFAULT_BIN) -> dict:
    """Full S1 campaign against a freshly started daemon. Returns report."""
    state.parent.mkdir(parents=True, exist_ok=True)
    state.unlink(missing_ok=True)
    proc = start_daemon(daemon_bin, bind)
    rtts: list[float] = []
    classes: dict[str, dict] = {}
    try:
        host, port_s = bind.rsplit(":", 1)
        if host == "0.0.0.0":
            host = "127.0.0.1"
        addr = (host, int(port_s))
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(3.0)

            def note(cls: str, verdict: dict, rtt: float, expect: bool):
                rtts.append(rtt)
                d = classes.setdefault(cls, {"sent": 0, "accepted": 0,
                                             "expected_accept": expect,
                                             "matches": 0})
                d["sent"] += 1
                ok = bool(verdict.get("accepted"))
                d["accepted"] += int(ok)
                d["matches"] += int(ok == expect)

            now = BASE_NOW
            seq = 0
            last_valid_job = None

            def send_valid(tag: str) -> dict:
                nonlocal now, seq, last_valid_job
                seq += 1
                now += 10
                cmd = make_cmd(seq, now)
                job = make_job(cmd, now, state)
                v, rtt = rpc(s, addr, job)
                note(tag, v, rtt, expect=True)
                last_valid_job = job
                return v

            # establish session + baseline accepts
            for _ in range(n_per_class):
                send_valid("valid")
            # attacks
            for _ in range(n_per_class):
                seq += 1
                now += 10
                cmd = make_cmd(seq, now)
                mac = cmd["mac"]
                cmd["mac"] = mac[:-1] + ("0" if mac[-1] != "0" else "1")
                v, rtt = rpc(s, addr, make_job(cmd, now, state))
                note("tampered_mac", v, rtt, expect=False)
            for _ in range(n_per_class):
                assert last_valid_job is not None
                v, rtt = rpc(s, addr, last_valid_job)
                note("replayed_seq", v, rtt, expect=False)
            # sign-then-mutate: signing enforces the envelope/window in
            # Python; the GATE re-checks envelope/freshness BEFORE the
            # MAC, so these land on the intended rule (or earlier) and
            # must be rejected either way.
            for _ in range(n_per_class):
                seq += 1
                now += 10
                cmd = make_cmd(seq, now)
                cmd["issued_at_ms"] = now - 400
                cmd["expires_at_ms"] = now - 50
                v, rtt = rpc(s, addr, make_job(cmd, now, state))
                note("expired", v, rtt, expect=False)
            for _ in range(n_per_class):
                seq += 1
                now += 10
                cmd = make_cmd(seq, now)
                cmd["v_ref_pu_milli"] = 1500
                v, rtt = rpc(s, addr, make_job(cmd, now, state))
                note("envelope_violation", v, rtt, expect=False)
            for i in range(n_per_class):
                seq += 1
                now += 10
                cmd = make_cmd(seq, now, session=f"sess-evil-{i}")
                v, rtt = rpc(s, addr,
                             make_job(cmd, now, state,
                                      session=f"sess-evil-{i}"))
                note("wrong_session", v, rtt, expect=False)
            # state must still serve legitimate traffic
            for _ in range(n_per_class):
                send_valid("valid_after_attack")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

    total_sent = sum(c["sent"] for c in classes.values())
    total_match = sum(c["matches"] for c in classes.values())
    report = {
        "stage": "S1",
        "analysis": "networked gate over real UDP sockets (loopback)",
        "ladder": "docs/external_review_and_hil.md §3a — NOT HIL",
        "bind": bind,
        "daemon": str(daemon_bin),
        "n_per_class": n_per_class,
        "classes": classes,
        "verdicts_match_expectation": total_match == total_sent,
        "totals": {"sent": total_sent, "matched": total_match},
        "rtt_ms": {
            "p50": round(percentile(rtts, 50), 3),
            "p95": round(percentile(rtts, 95), 3),
            "p99": round(percentile(rtts, 99), 3),
            "max": round(max(rtts), 3) if rtts else None,
            "budget_note": "gate budget250 ms freshness window; RTT is "
                           "transport+gate verdict time on loopback",
        },
        "promotion": "evidence only — no promotion implied",
    }
    return report


def write_report(report: dict, out_prefix: Path) -> None:
    out_prefix.with_suffix(".json").write_text(json.dumps(report, indent=1))
    md = [
        "# S1 — networked gate over real UDP (loopback)",
        "",
        "- Stage **S1** of the reality ladder (§3a) — "
        "**networked-deployment evidence, NOT HIL**",
        f"- Bind: `{report['bind']}`  daemon: `{report['daemon']}`",
        f"- Verdicts match expectation: "
        f"**{report['verdicts_match_expectation']}** "
        f"({report['totals']['matched']}/{report['totals']['sent']})",
        f"- RTT ms: p50={report['rtt_ms']['p50']} "
        f"p95={report['rtt_ms']['p95']} p99={report['rtt_ms']['p99']} "
        f"max={report['rtt_ms']['max']}",
        "",
        "| Class | sent | accepted | expected | matches |",
        "|---|---|---|---|---|",
    ]
    for cls, c in report["classes"].items():
        md.append(f"| {cls} | {c['sent']} | {c['accepted']} | "
                  f"{'accept' if c['expected_accept'] else 'reject'} | "
                  f"{c['matches']} |")
    md += ["", f"*{report['promotion']}*", ""]
    out_prefix.with_suffix(".md").write_text("\n".join(md))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bind", default=None,
                    help="daemon bind addr (default:127.0.0.1:<free port>)")
    ap.add_argument("--n", type=int, default=10, help="per class")
    ap.add_argument("--state",
                    default=str(ROOT / "results/repro/s1_state.json"))
    ap.add_argument("--daemon-bin", default=str(DEFAULT_BIN))
    ap.add_argument("--out", default=str(ROOT / "results/s1_networked_gate"))
    args = ap.parse_args()
    bind = args.bind or f"127.0.0.1:{free_port()}"
    report = run_campaign(bind, Path(args.state), args.n,
                          Path(args.daemon_bin))
    out = Path(args.out)
    write_report(report, out)
    print(f"wrote {out}.{{json,md}}")
    print(f"match={report['verdicts_match_expectation']} "
          f"rtt_p50={report['rtt_ms']['p50']}ms "
          f"p99={report['rtt_ms']['p99']}ms")
    return 0 if report["verdicts_match_expectation"] else 1


if __name__ == "__main__":
    sys.exit(main())
