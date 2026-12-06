# CI Workflow — Local Execution Record

**Status: workflow steps executed locally in the release sandbox;
GitHub-hosted run pending repository creation (no `gh`/remote from the
sandbox).** This file records real command output — it is NOT a
GitHub Actions badge and must never be presented as one.

Executed 2026-12-06 on the v0.6.3 release candidate (same steps, same
order as `.github/workflows/ci.yml`):

| Job | Step | Command | Result |
|---|---|---|---|
| python | Compile check | `python -m compileall -q grid_sim detection control scripts tests` | PASS |
| python | Prerequisite checker | `python scripts/check_reproduction_prerequisites.py` | PASS (exit 0 with gate built) |
| python | Python tests | `python -m pytest -q` | PASS — 262 passed |
| rust | Format check | `cargo fmt --check` | PASS — clean |
| rust | Clippy (deny warnings) | `cargo clippy --all-targets --locked -- -D warnings` | PASS — no warnings |
| rust | Tests (locked) | `cargo test --locked` | PASS — 20 passed (17 + 3) |
| rust | Build binaries (locked) | `cargo build --locked --bins` | PASS |
| integration | Build gate + full suite | `cargo build --locked --bins` then `python -m pytest -q` | PASS — 262 passed (cross-language vectors included) |

Additional local gates (Makefile, not in CI yet):

- `ruff check scripts tests control detection grid_sim` — PASS
  (curated rule set in `ruff.toml`; E/W/F/I/UP/B).
- `scripts/package_project.sh` — regenerates `STATUS.txt` (measured
  counts) and `SHA256SUMS.txt`; `sha256sum -c` PASS (219/219) both in
  tree and from a fresh extract.

**To make this a real hosted-CI record:** push the repository to
GitHub/GitLab (owner action — see `docs/owner_checklist.md`); the
workflow file runs the exact steps above on push and the badge becomes
truthful. Until then, no badge is displayed, by policy.
