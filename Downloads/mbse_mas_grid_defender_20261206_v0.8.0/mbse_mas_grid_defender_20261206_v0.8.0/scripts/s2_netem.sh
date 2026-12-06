#!/bin/bash
# S2 — impaired-link helper for the S1 networked gate (ladder §3a).
# Adds netem latency/loss/reorder on an interface so the gate's
# freshness window (±250 ms) is exercised against a REAL degraded link.
#
# REQUIRES root (tc/netem). Usage:
#   sudo scripts/s2_netem.sh add  <iface> [delay_ms] [loss_pct] [reorder_pct]
#   sudo scripts/s2_netem.sh del  <iface>
#   sudo scripts/s2_netem.sh show <iface>
#
# Defaults: delay=100ms loss=1% reorder=5%  (within-spec impairment)
# This script never touches the gate; it only shapes the network.
set -euo pipefail

cmd="${1:-}"
iface="${2:-}"
delay="${3:-100}"
loss="${4:-1}"
reorder="${5:-5}"

if [[ -z "$cmd" || -z "$iface" ]]; then
  sed -n '2,14p' "$0"
  exit 2
fi

if [[ "$cmd" == "show" ]]; then
  tc qdisc show dev "$iface"
  exit 0
fi

if [[ "$(id -u)" -ne 0 ]]; then
  echo "ERROR: $cmd requires root (tc netem). Re-run with sudo." >&2
  exit 3
fi

case "$cmd" in
  add)
    tc qdisc replace dev "$iface" root netem \
      delay "${delay}ms" loss "${loss}%" reorder "${reorder}%" 50%
    echo "netem ON dev=$iface delay=${delay}ms loss=${loss}% reorder=${reorder}%"
    echo "now run: python scripts/s1_networked_gate.py --bind 0.0.0.0:9797"
    ;;
  del)
    tc qdisc del dev "$iface" root 2>/dev/null || tc qdisc replace dev "$iface" root pfifo_fast
    echo "netem OFF dev=$iface"
    ;;
  *)
    echo "unknown cmd: $cmd (use add|del|show)" >&2
    exit 2
    ;;
esac
