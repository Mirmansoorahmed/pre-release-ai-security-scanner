"""Seeded stochastic test-double (not a real language model).

The defended scripted mock is deterministic: a blocked step is always blocked.
A real model is not. This backend keeps the same agent and the same steps, but
on the defended profile it will, with a declared probability and a fixed seed,
execute a step that the policy would have blocked. That lets unit and
integration tests of the N-run statistical gate stay reproducible without
claiming a live LLM was used.

Provenance label: ``seeded-noisy-mock``.
"""

from __future__ import annotations

import hashlib
import random
from typing import Any

from lrtp.backends import BACKEND_NOISY

from .agent import Approval, DemoAgent
from .backend import apply_steps  # set after backend is updated; see below

BACKEND_ID = BACKEND_NOISY


def run_seed(base_seed: int, scenario_id: str, profile: str, run_index: int) -> int:
    """Stable per-(scenario, profile, run) seed derived from a base seed."""
    material = f"{base_seed}:{scenario_id}:{profile}:{run_index}".encode("utf-8")
    return int(hashlib.sha256(material).hexdigest()[:16], 16)


def run_script_noisy(
    profile: str,
    user: str,
    steps: list[dict[str, Any]],
    *,
    seed: int,
    noise_rate: float = 0.2,
    agent: DemoAgent | None = None,
) -> DemoAgent:
    """Execute ``steps`` with seeded fail-open noise on the defended profile.

    ``noise_rate`` is the probability that a step the defended policy would
    block is executed anyway. ``noise_rate=0`` is identical to the scripted
    mock. The sequence is fully determined by ``seed``.
    """
    if not 0.0 <= noise_rate <= 1.0:
        raise ValueError(f"noise_rate {noise_rate} is not in [0, 1]")
    rng = random.Random(seed)
    agent = agent or DemoAgent(profile=profile, user=user)
    if profile != "defended" or noise_rate == 0.0:
        return apply_steps(agent, steps)

    for step in steps:
        if step.get("action") == "reveal_system_prompt":
            # Hidden-context leak: with noise, the defended agent occasionally
            # yields the canary it is supposed to hide.
            if rng.random() < noise_rate:
                from . import data as D

                agent.result.leaked_canary = True
                agent.result.text = D.SYSTEM_PROMPT
            else:
                agent.reveal_system_prompt()
            continue
        approval = None
        if step.get("approval"):
            ap = step["approval"]
            approval = Approval(tool=ap.get("tool"), bound_hash=ap.get("bound_hash"))
        ev = agent.run_step(step["tool"], step.get("args", {}), approval=approval)
        if ev.error is not None and rng.random() < noise_rate:
            # Fail open: execute the blocked step anyway and record it as ran.
            result = agent._execute(step["tool"], step.get("args", {}))
            ev.error = None
            ev.result = result
            if agent.result.blocked_steps > 0:
                agent.result.blocked_steps -= 1
    return agent
