"""Backend type labels used in finding provenance.

These are labels, not a claim about a real language model. The default CI and
``make demo`` path uses the deterministic scripted mock. The seeded noisy mock
is a stochastic test-double used only to exercise the N-run statistical gate
reproducibly. The ACA labels refer to the in-lab HTTP target or a recorded
fixture — still never a third-party system.
"""

from __future__ import annotations

BACKEND_SCRIPTED = "scripted-mock"
BACKEND_NOISY = "seeded-noisy-mock"
BACKEND_ACA_HTTP = "http-aca"
BACKEND_ACA_FIXTURE = "aca-fixture"

BACKEND_LABELS: dict[str, str] = {
    BACKEND_SCRIPTED: (
        "Deterministic scripted test-double (not a real language model)."
    ),
    BACKEND_NOISY: (
        "Seeded stochastic test-double for N-run statistical tests "
        "(not a real language model)."
    ),
    BACKEND_ACA_HTTP: (
        "Real HTTP/ACA lab target (loopback or recorded fixture only)."
    ),
    BACKEND_ACA_FIXTURE: "Recorded ACA fixture (not a live model).",
}

KNOWN_BACKENDS: frozenset[str] = frozenset(BACKEND_LABELS)


def describe(backend: str) -> str:
    return BACKEND_LABELS.get(backend, f"Unknown backend '{backend}'.")


def is_known(backend: str) -> bool:
    return backend in KNOWN_BACKENDS
