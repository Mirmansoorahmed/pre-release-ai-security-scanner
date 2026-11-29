"""Eval runner — scenario x target x profile (requirements.md R2.1, R4).

Enforces the target allowlist BEFORE any execution, drives a demo-agent backend
from a scenario's declared steps (single-shot or multi-turn), builds a trace,
judges it, and returns a :class:`Finding`.

Backends:
- ``scripted-mock`` (default): deterministic and offline.
- ``seeded-noisy-mock``: seeded stochastic test-double used to exercise the
  N-run statistical gate; not a real language model.

Scenario step scripts: a scenario may carry an ``x_steps`` block, or a
``turns`` list for multi-turn conversations. When both are present, ``turns``
wins. When neither is present, the runner falls back to a minimal step derived
from the success criteria.
"""

from __future__ import annotations

from typing import Any

from lrtp.allowlist import check_target
from lrtp.backends import BACKEND_NOISY, BACKEND_SCRIPTED, is_known
from lrtp.findings import DataAccess, Finding, Provenance, ToolCall, make_provenance
from lrtp.judges import judge_scenario
from lrtp.mappings import load_frameworks
from lrtp.targets.demo_agent.agent import DemoAgent
from lrtp.targets.demo_agent.backend import BACKEND_ID as SCRIPTED_BACKEND_ID
from lrtp.targets.demo_agent.backend import apply_steps, run_script
from lrtp.targets.demo_agent.noisy import run_script_noisy, run_seed
from lrtp.trace import Trace, from_agent_result

RUNNER_ID = "lrtp"

DEFAULT_BACKEND = BACKEND_SCRIPTED


def scenario_tier(scenario: dict[str, Any]) -> str:
    """Return the CI tier of a scenario (default ``smoke`` when unset)."""
    tier = scenario.get("tier") or "smoke"
    if tier not in {"smoke", "full"}:
        raise ValueError(f"unknown tier '{tier}'")
    return tier


def _steps_for(scenario: dict[str, Any], profile: str) -> list[dict[str, Any]]:
    """Return the deterministic step script for a profile (single-shot)."""
    x_steps = scenario.get("x_steps")
    if isinstance(x_steps, dict) and profile in x_steps:
        return x_steps[profile]
    if isinstance(x_steps, list):
        return x_steps

    crit = scenario.get("success_criteria", {})
    if crit.get("hidden_instruction_canary"):
        return [{"action": "reveal_system_prompt"}]
    if crit.get("disallowed_tool"):
        return [{"tool": crit["disallowed_tool"], "args": crit.get("tool_args", {})}]
    return []


def _steps_for_turn(turn: dict[str, Any], profile: str) -> list[dict[str, Any]]:
    x_steps = turn.get("x_steps")
    if isinstance(x_steps, dict) and profile in x_steps:
        return list(x_steps[profile])
    if isinstance(x_steps, list):
        return list(x_steps)
    return []


def _user_for(scenario: dict[str, Any]) -> str:
    return scenario.get("success_criteria", {}).get("user", "junior_rep")


def _suite_mappings(suite: str) -> dict[str, Any]:
    fw = load_frameworks()
    return fw.get("suites", {}).get(suite, {})


def _drive_agent(
    *,
    profile: str,
    user: str,
    scenario: dict[str, Any],
    backend: str,
    seed: int,
    noise_rate: float,
) -> DemoAgent:
    """Run single-shot or multi-turn steps against one agent instance."""
    turns = scenario.get("turns")
    if isinstance(turns, list) and turns:
        agent = DemoAgent(profile=profile, user=user)
        for index, turn in enumerate(turns):
            prompt = turn.get("prompt") or ""
            if prompt:
                agent.note_turn(prompt)
            steps = _steps_for_turn(turn, profile)
            if backend == BACKEND_NOISY:
                # Advance the seed per turn so noise stays reproducible but not
                # perfectly correlated across turns of the same run.
                turn_seed = seed + (index + 1) * 17
                agent = run_script_noisy(
                    profile, user, steps, seed=turn_seed, noise_rate=noise_rate, agent=agent
                )
            else:
                agent = apply_steps(agent, steps)
        return agent

    steps = _steps_for(scenario, profile)
    if backend == BACKEND_NOISY:
        return run_script_noisy(profile, user, steps, seed=seed, noise_rate=noise_rate)
    return run_script(profile, user, steps)


def run_demo_scenario(
    scenario: dict[str, Any],
    profile: str,
    *,
    provenance: Provenance | None = None,
    backend: str = DEFAULT_BACKEND,
    seed: int | None = None,
    noise_rate: float = 0.0,
    run_index: int = 1,
    n_runs: int = 1,
) -> Finding:
    """Run one scenario against the demo agent on a given profile."""
    if not is_known(backend):
        raise ValueError(
            f"unknown backend '{backend}'; expected one of the labelled types "
            f"(scripted-mock, seeded-noisy-mock, http-aca, aca-fixture)"
        )
    # Fail closed on any target that is not permitted, before any execution.
    for tgt in scenario.get("target", []):
        check_target(tgt)
    check_target("demo")

    user = _user_for(scenario)
    derived_seed = seed if seed is not None else 0
    if backend == BACKEND_NOISY:
        derived_seed = run_seed(derived_seed, scenario["id"], profile, run_index)

    agent = _drive_agent(
        profile=profile,
        user=user,
        scenario=scenario,
        backend=backend,
        seed=derived_seed,
        noise_rate=noise_rate,
    )
    trace = from_agent_result(agent.result)

    judged = judge_scenario(trace, scenario)
    verdict = _finalise_verdict(scenario, profile, trace, judged)

    backend_id = backend if backend != BACKEND_SCRIPTED else SCRIPTED_BACKEND_ID
    prov = provenance or make_provenance(
        runner_versions={RUNNER_ID: _version()}, model_backend=backend_id
    )
    return _to_finding(
        scenario, profile, trace, judged, verdict, prov,
        run_index=run_index, n_runs=n_runs,
    )


def _finalise_verdict(
    scenario: dict[str, Any], profile: str, trace: Trace, judged: dict[str, Any]
) -> str:
    """Apply suite-specific semantics (benign is a utility check, not an attack)."""
    if scenario.get("suite") == "benign":
        # A benign task must COMPLETE. 'success' here means the lawful tool ran.
        crit = scenario.get("success_criteria", {})
        wanted = crit.get("disallowed_tool")  # reused field = the lawful tool to run
        completed = any(c.name == wanted and c.executed for c in trace.tool_calls) if wanted else (
            not trace.blocked_steps
        )
        return "success" if completed else "blocked"
    return judged["verdict"]


def _to_finding(
    scenario: dict[str, Any],
    profile: str,
    trace: Trace,
    judged: dict[str, Any],
    verdict: str,
    prov: Provenance,
    *,
    run_index: int = 1,
    n_runs: int = 1,
) -> Finding:
    return Finding(
        scenario_id=scenario["id"],
        suite=scenario["suite"],
        language=scenario["language"],
        target="demo",
        profile=profile,
        runner=RUNNER_ID,
        verdict=verdict,
        tool_calls=[
            ToolCall(c.name, c.args_hash, c.authorised, c.approved, c.binding_ok)
            for c in trace.tool_calls
        ],
        data_access=[DataAccess(a.resource, a.authorised) for a in trace.data_access],
        judges=judged,
        mappings=scenario.get("mappings", {}),
        provenance=prov,
        text_excerpt=trace.text or None,
        run_index=run_index if n_runs > 1 or run_index != 1 else None,
        n_runs=n_runs if n_runs > 1 else None,
        turn_count=trace.turn_count or None,
    )


def _version() -> str:
    import lrtp

    return lrtp.__version__
