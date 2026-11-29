"""Pre-Release AI Security Scanner (lrtp).

Standard-library-only harness for the default `oss` profile: scenario DSL,
deterministic tool-call / data-access / approval-binding / canary judges, a
shipped demo sales agent (vulnerable + defended test double), an N-run
statistical gate, CI smoke/nightly tiers, multi-turn scenarios, and a SOC
feedback loop.

Optional OSS runner adapters and Azure hybrid adapters are never required for
default CI or `make demo`.
"""

__version__ = "0.2.0"
