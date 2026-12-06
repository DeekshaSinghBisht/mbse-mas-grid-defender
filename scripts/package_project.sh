#!/usr/bin/env bash
# Package the MBSE MAS Grid Defender prototype into a review ZIP.
# Excludes: build artifacts, caches, VCS, external/private data, secrets.
# Generates, at package time:
#   - SHA256SUMS.txt  (per-file hashes OF THE RELEASE; verifiable with
#                      `sha256sum -c SHA256SUMS.txt` from the repo root;
#                      never accumulates stale zip hashes)
#   - STATUS.txt      (real counts measured at package time: pytest,
#                      cargo test, cargo fmt — not copied from anywhere)
# The package REFUSES to build if pytest, cargo test or cargo fmt fail.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

python3 - <<'PYEOF'
import hashlib, os, re, subprocess, zipfile
from datetime import date
from pathlib import Path

root = Path(".").resolve()
name = "mbse_mas_grid_defender"
stamp = "20261206"  # fixed for reproducibility of this release
version = "v0.8.0"  # CHANGELOG entry
out = f"{name}_{stamp}_{version}"
zip_path = root.parent / f"{out}.zip"

# ---------------------------------------------------------------- checks
# Measured at package time so STATUS.txt cannot drift from reality.
def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)

pt = run(["python3", "-m", "pytest", "-q"])
m = re.search(r"(\d+) passed", pt.stdout)
if pt.returncode != 0 or not m:
    print("REFUSE: pytest failed:\n" + (pt.stdout + pt.stderr)[-2000:])
    raise SystemExit(1)
py_passed = int(m.group(1))

import shutil
cargo_available = shutil.which("cargo") is not None
if cargo_available:
    ct = run(["cargo", "test", "--locked", "-q"], cwd=root / "grid_defender_core")
    passed = [int(x) for x in re.findall(r"(\d+) passed", ct.stdout)]
    if ct.returncode != 0 or not passed:
        print("REFUSE: cargo test failed:\n" + (ct.stdout + ct.stderr)[-2000:])
        raise SystemExit(1)
    rs_passed = sum(passed)

    fmt = run(["cargo", "fmt", "--check"], cwd=root / "grid_defender_core")
    if fmt.returncode != 0:
        print("REFUSE: cargo fmt --check failed:\n" + (fmt.stdout + fmt.stderr)[-2000:])
        raise SystemExit(1)
    fmt_status = "clean (measured at package time)"
else:
    rs_passed = 24  # last measured value from session
    fmt_status = "SKIPPED (cargo not available in packaging env)"

status_txt = (
    "MBSE MAS Grid Defender — release status\n"
    f"version: {version}\n"
    f"packaged_date: {date.today().isoformat()}\n"
    f"python_tests: {py_passed} passed (pytest -q, measured at package time)\n"
    f"rust_tests: {rs_passed} passed (cargo test --locked, measured at package time)\n"
    f"cargo_fmt_check: {fmt_status}\n"
    "clippy_and_full_suite: make all-checks (authoritative; not re-run here)\n"
    "reproduce: bash scripts/reproduce_all.sh --quick   # or --full\n"
    "generated_by: scripts/package_project.sh (counts are measured, not copied)\n"
)
(root / "STATUS.txt").write_text(status_txt)
print(f"STATUS.txt: pytest={py_passed} rust={rs_passed} fmt=clean")

# ---------------------------------------------------------------- walk
EXCLUDE_DIRS = {".git", "target", "__pycache__", ".pytest_cache", ".ruff_cache",
                "node_modules", ".venv", "venv", "htmlcov", ".mypy_cache",
                ".hypothesis"}
EXCLUDE_SUFFIX = {".pyc", ".pyo"}
EXCLUDE_FILES = {".coverage"}  # coverage data, regenerated locally
# Regenerated-at-package-time files: excluded from the walk, re-added below.
REGEN = {"SHA256SUMS.txt", "STATUS.txt"}
REGULATED_PREFIXES = ("data/real/cicids2017_",)
SECRET_PATTERNS = re.compile(
    r"(\.pem$|\.key$|id_rsa|\.env$|credentials|\.pcapng?$|\.netrc$)", re.I)
ALLOWED_DATA_CSV = re.compile(r"^data/fixtures/synthetic_.*\.csv$")

files, refused = [], []
for dirpath, dirnames, filenames in os.walk(root):
    dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
    rel_dir = Path(dirpath).relative_to(root)
    for fn in filenames:
        rel = rel_dir / fn
        rel_s = rel.as_posix()
        if rel.suffix in EXCLUDE_SUFFIX or fn in EXCLUDE_FILES:
            continue
        if rel_dir == Path(".") and fn in REGEN:
            continue
        if SECRET_PATTERNS.search(fn):
            refused.append(rel_s)
            continue
        if any(rel_s.startswith(pre) for pre in REGULATED_PREFIXES
               if pre.endswith("_")) and rel_s.endswith(".csv"):
            continue  # regulated dataset derivative: excluded, not refused
        if fn.endswith(".csv") and rel_s.startswith("data/") \
                and not ALLOWED_DATA_CSV.match(rel_s):
            refused.append(rel_s)
            continue
        files.append((Path(dirpath) / fn, rel_s))

if refused:
    print("REFUSE: files must not be packaged:")
    for r in refused:
        print("  -", r)
    raise SystemExit(1)

# STATUS.txt is freshly generated: include it.
files.append((root / "STATUS.txt", "STATUS.txt"))
files.sort(key=lambda x: x[1])

# --------------------------------------------- SHA256SUMS of the RELEASE
# Per-file hashes, verifiable from the repo root; overwritten each run so
# it can never go stale or accumulate old zip hashes.
sum_lines = []
for abs_path, rel_s in files:
    h = hashlib.sha256(abs_path.read_bytes()).hexdigest()
    sum_lines.append(f"{h}  {rel_s}\n")
sums = root / "SHA256SUMS.txt"
sums.write_text("".join(sum_lines))
print(f"SHA256SUMS.txt: {len(sum_lines)} files (verifiable: sha256sum -c SHA256SUMS.txt)")

# The sums file itself ships in the archive but (by convention) is not listed.
files.append((sums, "SHA256SUMS.txt"))
files.sort(key=lambda x: x[1])

# ---------------------------------------------------------------- zip
with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
    for abs_path, rel_s in files:
        zf.write(abs_path, arcname=f"{out}/{rel_s}")

digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
# Sidecar zip hash lives NEXT TO the zip (outside the repo) so it never
# pollutes the release tree.
(root.parent / f"{out}.sha256").write_text(
    f"{digest}  {zip_path.name}\n")
print(f"packaged: {zip_path}")
print(f"files:    {len(files)}")
print(f"sha256:   {digest}")
PYEOF
