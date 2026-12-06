#!/usr/bin/env python3
"""Reproduction prerequisite checker - FAILS (exit 1) when essentials are missing.

Checks (required):
  - Python >= 3.10
  - importable: numpy (not required at runtime for core, but listed), pytest
  - project packages import: grid_sim, detection, control
  - Rust toolchain: cargo, rustc (needed to rebuild/verify the gate)
  - gate binary grid_defender_core/target/debug/guarded_simulation
    (needed to SCORE rust_gated* variants; without it those runs are UNSCORED)
  - Cargo.lock present (locked Rust builds)
  - requirements.txt present

Optional (reported, not fatal):
  - external datasets under data/ (see data/README.md)
  - scikit-learn (optional random-forest baseline)

Exit codes: 0 = all required prerequisites satisfied, 1 = missing required.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def check() -> dict:
    required = []
    optional = []

    def req(name, ok, detail=""):
        required.append({"name": name, "ok": bool(ok), "detail": detail})

    def opt(name, ok, detail=""):
        optional.append({"name": name, "ok": bool(ok), "detail": detail})

    req("python>=3.10", sys.version_info >= (3, 10), sys.version.split()[0])

    for mod in ("pytest", "grid_sim", "detection", "control"):
        try:
            __import__(mod)
            req(f"import:{mod}", True, "")
        except Exception as exc:
            req(f"import:{mod}", False, str(exc))

    cargo = shutil.which("cargo")
    rustc = shutil.which("rustc")
    req("cargo", cargo is not None, cargo or "not on PATH")
    req("rustc", rustc is not None, rustc or "not on PATH")
    if cargo:
        try:
            out = subprocess.run([cargo, "--version"], capture_output=True,
                                 text=True, timeout=30)
            req("cargo_runs", out.returncode == 0, out.stdout.strip())
        except Exception as exc:
            req("cargo_runs", False, str(exc))

    gate = ROOT / "grid_defender_core" / "target" / "debug" / "guarded_simulation"
    req("gate_binary", gate.exists(),
        str(gate) if gate.exists() else
        "missing: run `cargo build --locked --bins` in grid_defender_core "
        "(rust_gated* experiment variants are UNSCORED without it)")

    req("cargo_lock", (ROOT / "grid_defender_core" / "Cargo.lock").exists(),
        "grid_defender_core/Cargo.lock")
    req("requirements_txt", (ROOT / "requirements.txt").exists(), "requirements.txt")
    req("hypothetical_statcom_config",
        (ROOT / "config" / "hypothetical_statcom.json").exists(),
        "config/hypothetical_statcom.json")

    # Optional datasets
    data_dir = ROOT / "data"
    datasets = sorted(p.name for p in data_dir.glob("*")
                      if p.is_file() and p.name != "README.md") if data_dir.exists() else []
    opt("external_datasets", bool(datasets),
        ", ".join(datasets) if datasets else
        "none present (expected: external datasets are NOT bundled; see data/README.md)")
    try:
        import sklearn
        opt("scikit_learn", True, getattr(sklearn, "__version__", ""))
    except ImportError:
        opt("scikit_learn", False, "optional RF baseline unavailable")

    return {
        "required": required,
        "optional": optional,
        "all_required_ok": all(r["ok"] for r in required),
    }


def main() -> int:
    report = check()
    print(json.dumps(report, indent=2, sort_keys=True))
    if not report["all_required_ok"]:
        missing = [r["name"] for r in report["required"] if not r["ok"]]
        print(f"\nMISSING REQUIRED: {', '.join(missing)}", file=sys.stderr)
        return 1
    print("\nAll required reproduction prerequisites satisfied.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
