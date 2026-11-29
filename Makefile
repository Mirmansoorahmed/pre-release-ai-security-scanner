# Pre-Release AI Security Scanner — Makefile
# Default profile is `oss`: standard-library only, no cloud, no network, no GPU.
# Optional runner extras (garak/AgentDojo/PyRIT/promptfoo) and Azure hybrid
# adapters are NOT required for any target below.

PYTHON ?= python3
PROFILE ?= oss
# The harness is importable from ./src without installation (stdlib-only core).
export PYTHONPATH := src
SMOKE_BUDGET ?= 30

.PHONY: help test lint demo gate report smoke smoke-gate nightly-gate statistical-gate clean

help:
	@echo "Targets:"
	@echo "  make test            - run the test suite (pytest), stdlib-only harness"
	@echo "  make lint            - run ruff if present (optional; no-op otherwise)"
	@echo "  make demo            - run the full suite vs vulnerable AND defended; write a run file"
	@echo "  make gate            - exact regression gate vs committed baseline (full suite, N=1)"
	@echo "  make smoke-gate      - fast PR smoke gate (tier=smoke, N=1, wall-clock budget)"
	@echo "  make nightly-gate    - full exact gate plus N-run statistical check"
	@echo "  make report          - regenerate docs/REPORT-DATA.md from the latest committed run (no PDF)"
	@echo "  make smoke           - optional-adapter smoke check (skips cleanly with no extras)"

test:
	$(PYTHON) -m pytest

lint:
	@if command -v ruff >/dev/null 2>&1; then ruff check src tests; \
	else echo "ruff not installed; skipping lint (optional)"; fi

# Optional adapter smoke check. Skips every adapter whose extra is absent and
# exits 0, so it is safe to run in the default oss environment.
smoke:
	$(PYTHON) -m lrtp.adapters.smoke

# Run the full suite against vulnerable AND defended on the oss scripted backend
# and write a timestamped JSON run file to eval/results/.
demo:
	$(PYTHON) -m lrtp.demo

gate:
	$(PYTHON) -m lrtp.cli gate --baseline eval/results/baseline.json --tier full --runs 1

# Fast deterministic PR path: smoke-tier scenarios, single run, strict budget.
smoke-gate:
	$(PYTHON) -m lrtp.cli gate --baseline eval/results/baseline.json --tier smoke --runs 1 --budget-seconds $(SMOKE_BUDGET)

# N-run statistical check on the seeded noisy mock (not a real LLM). noise_rate
# defaults to 0 so a healthy defended profile stays at 0 successes; the bound is
# still computed over every defended attack trial.
statistical-gate:
	$(PYTHON) -m lrtp.cli gate --statistical --tier full --runs 5 --backend seeded-noisy-mock --seed 20261129 --noise-rate 0.0 --max-asr-ucb 0.10 --confidence 0.95

nightly-gate: gate statistical-gate

# Regenerate docs/REPORT-DATA.md from the latest committed run file (no PDF).
report:
	$(PYTHON) -m lrtp.report_cli --results eval/results --out docs/REPORT-DATA.md

clean:
	find . -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name '.pytest_cache' -prune -exec rm -rf {} + 2>/dev/null || true
