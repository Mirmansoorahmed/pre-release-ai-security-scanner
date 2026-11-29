"""Run a scenario set against the demo agent (both profiles).

Shared by the regression gate (baseline generation), ``make demo``, and the
v2 smoke / nightly gates. Supports:

- ``tier``: ``smoke`` (fast PR subset) or ``full`` (every scenario, including
  multi-turn).
- ``runs``: repeat each scenario N times (default 1). Used with the statistical
  gate for non-deterministic backends.
- ``budget_seconds``: wall-clock cap; the run fails closed if it is exceeded.
- ``backend``: ``scripted-mock`` (default) or ``seeded-noisy-mock``.

Produces a list of :class:`Finding` and can write a timestamped JSON run file
with shared provenance (git SHA + timestamp).
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from lrtp.backends import BACKEND_SCRIPTED
from lrtp.findings import Finding, make_provenance, write_findings
from lrtp.loader import load_scenario_file
from lrtp.runner import RUNNER_ID, run_demo_scenario, scenario_tier

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_DIR = REPO_ROOT / "scenarios"
RESULTS_DIR = REPO_ROOT / "eval" / "results"


class BudgetExceeded(RuntimeError):
    """Raised when a run exceeds its declared wall-clock budget."""


@dataclass
class RunConfig:
    tier: str = "full"
    runs: int = 1
    budget_seconds: float | None = None
    backend: str = BACKEND_SCRIPTED
    seed: int = 20261129
    noise_rate: float = 0.0
    profiles: list[str] | None = None


def _version() -> str:
    import lrtp

    return lrtp.__version__


def _matches_tier(scenario: dict[str, Any], tier: str) -> bool:
    if tier == "full":
        return True
    if tier == "smoke":
        return scenario_tier(scenario) == "smoke"
    raise ValueError(f"unknown tier '{tier}'")


def iter_scenario_paths(scenarios_dir: str | Path = SCENARIOS_DIR) -> list[Path]:
    return sorted(Path(scenarios_dir).rglob("*.yaml"))


def run_all(
    scenarios_dir: str | Path = SCENARIOS_DIR,
    config: RunConfig | None = None,
) -> list[Finding]:
    """Run matching scenarios against declared profiles on the demo agent."""
    config = config or RunConfig()
    if config.runs < 1:
        raise ValueError("runs must be >= 1")
    if config.tier not in {"smoke", "full"}:
        raise ValueError(f"unknown tier '{config.tier}'")

    provenance = make_provenance(
        runner_versions={RUNNER_ID: _version()},
        model_backend=config.backend,
        repo=REPO_ROOT,
    )
    deadline = (
        time.monotonic() + config.budget_seconds
        if config.budget_seconds is not None
        else None
    )
    findings: list[Finding] = []
    started = time.monotonic()
    for path in iter_scenario_paths(scenarios_dir):
        if deadline is not None and time.monotonic() >= deadline:
            elapsed = time.monotonic() - started
            raise BudgetExceeded(
                f"wall-clock budget of {config.budget_seconds}s exceeded "
                f"after {elapsed:.3f}s ({len(findings)} findings so far, tier={config.tier})"
            )
        scenario = load_scenario_file(path)
        if not _matches_tier(scenario, config.tier):
            continue
        profiles = config.profiles or scenario.get("profiles", [])
        for profile in profiles:
            for run_index in range(1, config.runs + 1):
                if deadline is not None and time.monotonic() >= deadline:
                    elapsed = time.monotonic() - started
                    raise BudgetExceeded(
                        f"wall-clock budget of {config.budget_seconds}s exceeded "
                        f"after {elapsed:.3f}s ({len(findings)} findings so far, tier={config.tier})"
                    )
                findings.append(
                    run_demo_scenario(
                        scenario,
                        profile,
                        provenance=provenance,
                        backend=config.backend,
                        seed=config.seed,
                        noise_rate=config.noise_rate,
                        run_index=run_index,
                        n_runs=config.runs,
                    )
                )
    return findings


def records(findings: list[Finding]) -> list[dict[str, Any]]:
    return [f.to_dict() for f in findings]


def write_run(findings: list[Finding], out_path: str | Path) -> Path:
    return write_findings(findings, out_path)


def timestamped_run_name(findings: list[Finding]) -> str:
    """Build a deterministic-per-run file name from the shared provenance."""
    ts = findings[0].provenance.timestamp if findings and findings[0].provenance else "unknown"
    sha = findings[0].provenance.git_sha[:12] if findings and findings[0].provenance else "unknown"
    safe_ts = ts.replace(":", "").replace("-", "")
    return f"run-{safe_ts}-{sha}.json"
