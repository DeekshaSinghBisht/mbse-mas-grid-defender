# MBSE MAS Grid Defender - reproducible commands (research prototype).
# SIMULATION ONLY: nothing here touches physical equipment.

PYTHON ?= python3
export OPENBLAS_NUM_THREADS ?= 1

GATE_BIN := grid_defender_core/target/debug/guarded_simulation

.PHONY: help setup fixtures gate s1 bench fuzz test test-rust fmt fmt-check lint lint-rust \
        check prereq run-single compare common-bias journal-demo freeze-demo \
        all-checks zip clean

help:
	@echo "Targets:"
	@echo "  demo         - ONE-SHOT: build + test + simulate + gate check"
	@echo "  setup        - create .venv, install pinned deps, write lockfile"
	@echo "  fixtures     - regenerate SYNTHETIC tool-testing fixtures"
	@echo "  gate         - build the Rust safety-gate binaries (locked)"
	@echo "  test         - run the Python test suite"
	@echo "  test-rust    - run cargo fmt/clippy/tests/build (locked)"
	@echo "  prereq       - check reproduction prerequisites"
	@echo "  compare      - run the matched controller comparison"
	@echo "  common-bias  - run the common-bias/witness experiment"
	@echo "  all-checks   - prereq + fmt-check + lint + test + test-rust"
	@echo "  zip          - package the project (excludes artifacts/secrets)"

# One entry point for newcomers: everything a first run needs, with a
# pass/fail summary. Any failed step stops make and prints its error.
demo: gate
	@echo "== 1/4 build (done via 'gate') =="
	@echo "== 2/4 python tests =="
	$(PYTHON) -m pytest -q
	@echo "== 3/4 simulation (medium_fault, local variant) =="
	$(PYTHON) scripts/run_simulation.py --variant local --scenario medium_fault
	@echo "== 4/4 gate + journal model check =="
	$(PYTHON) scripts/gate_model_check.py
	@echo "DEMO PASS: build, tests, simulation and gate check all green."

setup:
	$(PYTHON) -m venv .venv
	.venv/bin/python -m pip install --upgrade pip
	.venv/bin/pip install -r requirements.txt
	.venv/bin/pip freeze > requirements.lock.txt
	@echo "setup done: venv at .venv/ (activate: source .venv/bin/activate)"
	@echo "lockfile:   requirements.lock.txt"

fixtures:
	$(PYTHON) scripts/make_fixture_data.py

gate:
	cd grid_defender_core && cargo build --locked --bins

s1: gate
	$(PYTHON) scripts/s1_networked_gate.py

bench: gate
	cd grid_defender_core && cargo run --release --locked --bin gate_bench

fuzz: gate
	cd grid_defender_core && cargo run --release --locked --bin gate_fuzz

test:
	$(PYTHON) -m pytest -q

test-rust:
	cd grid_defender_core && cargo fmt --check
	cd grid_defender_core && cargo clippy --all-targets --locked -- -D warnings
	cd grid_defender_core && cargo test --locked
	cd grid_defender_core && cargo build --locked --bins

fmt:
	$(PYTHON) -m pip show ruff >/dev/null 2>&1 && ruff format . || true
	cd grid_defender_core && cargo fmt

fmt-check:
	cd grid_defender_core && cargo fmt --check

lint:
	$(PYTHON) -m pip show ruff >/dev/null 2>&1 && ruff check . || \
	  $(PYTHON) -m compileall -q grid_sim detection control scripts tests

lint-rust:
	cd grid_defender_core && cargo clippy --all-targets --locked -- -D warnings

prereq: gate
	$(PYTHON) scripts/check_reproduction_prerequisites.py

run-single:
	$(PYTHON) scripts/run_simulation.py --variant local --scenario medium_fault

compare:
	$(PYTHON) scripts/compare_controllers.py

common-bias:
	$(PYTHON) scripts/evaluate_common_bias.py

journal-demo:
	$(PYTHON) scripts/inspect_action_journal.py results/demo_journal.db || true

freeze-demo:
	$(PYTHON) scripts/verify_study_freeze.py data/fixtures/study_freeze_demo.json

all-checks: prereq fmt-check lint test-rust test
	@echo "ALL CHECKS PASSED"

zip:
	./scripts/package_project.sh

clean:
	rm -rf grid_defender_core/target results/*.csv
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
