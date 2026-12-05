# Argus developer and evaluator commands (Python package and command: voxassure).
# `make run` is the one-command entry point: build the image, audit the sample, print the
# assurance statement, write out/. Use INPUT=<dir> to audit your own data.

PYTHON ?= .venv/bin/python
INPUT ?=
LOCK_FLAGS = --python-version 3.12 --universal --generate-hashes \
             --exclude-newer 2026-10-31 --custom-compile-command "make lock"

.PHONY: run run-local report verify-log validation setup lock data test test-all lint typecheck check clean \
        bench bench-offline guard-bench redteam

run:
	scripts/time_run.sh $(INPUT)

run-local:
	PYTHONPATH=src PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
	$(PYTHON) -m voxassure run --input $(or $(INPUT),data/sample) --out out

# Checks the hash chain of the last run's audit log; names the first tampered record.
verify-log:
	PYTHONPATH=src $(PYTHON) -m voxassure verify-log --log out/audit_log.jsonl

# Regenerates the committed sample byte-for-byte (tests/e2e/test_data_regen.py checks it).
data:
	PYTHONPATH=src PYTHONHASHSEED=0 $(PYTHON) -m voxassure gen --seed 20261204 --n-calls 3000 \
	  --families sample --out data/sample

# Re-measures the policy on the labelled sample; unlabelled runs show these numbers.
validation:
	PYTHONPATH=src PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
	$(PYTHON) -m voxassure validate --input data/sample

setup:
	uv venv --python 3.12 .venv
	uv pip sync --python $(PYTHON) --require-hashes requirements-dev.lock

lock:
	uv pip compile pyproject.toml $(LOCK_FLAGS) -o requirements.lock
	uv pip compile pyproject.toml --extra dev $(LOCK_FLAGS) -o requirements-dev.lock

test:
	$(PYTHON) -m pytest -q --cov --cov-report=term --cov-fail-under=85

test-all:
	$(PYTHON) -m pytest -q -m "slow or not slow" --cov --cov-report=term

# Writes out/report.html (and the rest of out/) without Docker.
report: run-local
	@echo "report: out/report.html (self-contained, open it in a browser)"

# Benchmarks write bench/results/*.json with the environment they ran in.
bench: bench-offline guard-bench redteam

# Throughput, 1/2/4-worker scaling, a 100k-call day, quality, assurance, 10x projection.
bench-offline:
	PYTHONPATH=src PYTHONHASHSEED=0 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
	$(PYTHON) -m voxassure bench --input data/sample --out-dir bench/results

guard-bench:
	PYTHONPATH=src PYTHONHASHSEED=0 $(PYTHON) -m voxassure guard-bench --input data/sample \
	--min-checks 100000 --out bench/results/guard_latency.json

# Red-team evasion rates per family (tests/adversarial/ asserts them as regression guards).
redteam:
	PYTHONPATH=src PYTHONHASHSEED=0 $(PYTHON) -m voxassure redteam --out bench/results/redteam.json

lint:
	$(PYTHON) -m ruff check src tests scripts
	$(PYTHON) -m ruff format --check src tests scripts

typecheck:
	$(PYTHON) -m mypy

check: lint typecheck test

clean:
	rm -rf out .coverage coverage.xml htmlcov
