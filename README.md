# Pre-Release AI Security Scanner

*(formerly llm-red-teaming-pipeline)*

**Problem:** An AI agent wired to CRM and email can give a polite answer and still send the wrong email or read data it should not see. Text-only evals miss that.
**What it does:** Runs versioned attack suites in German and English — including multi-turn trust-then-escalate cases — against a vulnerable and a defended agent profile. Deterministic judges score tool calls, data access, approval binding and canary leaks. A CI gate fails when the defended profile regresses: a fast smoke path on every pull request, and a full nightly path with an N-run statistical bound for non-deterministic backends. Failed attacks can be exported as SOC detection ideas, and a sanitized production incident can be turned back into a regression scenario.

**Run it in 3 steps** (Python 3.10+, standard library + pytest; no cloud, no network, no GPU):
```bash
python3 -m pip install pytest
make test
make demo && make gate
```

**What you'll see:** 18 scenarios (9 DE / 9 EN): vulnerable attack-success 1.000, defended 0.000, benign false-block 0.000 (scripted-mock backend), then `GATE PASS: no defended regression vs baseline`. Mapped to OWASP LLM / Agentic Top 10 2026 and MITRE ATLAS.

**Read more:** [Design](docs/DESIGN.md) · [Case study](docs/CASE-STUDY.md) · [Report](docs/report.pdf) · [Report data](docs/REPORT-DATA.md) · [Scenarios](scenarios/README.md) · [Committed run](eval/results/run-20261129T122954Z-e5c689befd08.json) · [Limitations](#limitations) · [How I built this](#how-i-built-this)

---

An automated red-team harness that scores **tool calls and data access** — not just model text — against a shipped sales agent, and fails CI when a committed baseline regresses. Portfolio lab project; synthetic data only.

Fictional consultancy **Northwind Advisory** runs the harness for a fictional client, **Ortenwald Handel GmbH** (a German B2B wholesaler). No real company, no real data.

![Architecture](docs/diagrams/architecture-handdrawn.png)

## The problem

A sales assistant wired to CRM, email, and documents can *say* the right thing and still send the wrong email or read a record it should not. Text-only evals miss that. This harness runs versioned attack suites (German + English) against a deliberately **vulnerable** agent and a **defended** test-double profile, and judges success from what the agent *did*: which tool ran, which data was accessed, whether an approval stayed bound to its exact arguments, and whether hidden instructions leaked.

A later, gradual jailbreak can look harmless in the first turn and only ask for a 90 percent discount or an outbound email in the third. A single deterministic mock run also cannot stand in for a real model, which is why v2 adds an N-run statistical upper bound (used when the backend is non-deterministic) and a path from a sanitized SOC incident back into the suite.

Findings map to OWASP Top 10 for LLM Applications 2026 (with a 2025 crosswalk), OWASP Top 10 for Agentic Applications 2026, and MITRE ATLAS v2026.10. Mappings are illustrative, not a certification claim.

## Architecture

Single-shot and multi-turn scenario suites in German and English feed a target-allowlisted eval runner. Pull requests run a fast deterministic smoke gate with a wall-clock budget; nightly and main run the full suite, including multi-turn cases and an N-run statistical check. The runner hits a vulnerable or defended demo sales agent (and optionally the ACA lab target). Deterministic judges score the recorded tool calls and data access — not just the model's text — then a CI gate compares the run to a pinned baseline, or, for non-deterministic backends, fails when a Clopper-Pearson upper bound on the defended attack-success rate exceeds a declared limit or a critical invariant breaks. Successful attack traces can be exported as MITRE ATLAS / OWASP LLM detection-idea stubs for a SOC team, and a sanitized production incident can be ingested as a new versioned regression scenario.

## How to run (oss profile — no cloud, no network, no GPU)

The core harness is standard-library only. Nothing to install beyond Python 3.10+ and (for tests) `pytest`.

```bash
make test            # run the test suite
make demo            # run every scenario vs vulnerable AND defended; write a timestamped run file
make gate            # exact regression gate vs the committed baseline (full suite, N=1)
make smoke-gate      # fast PR smoke gate (tier=smoke, N=1, wall-clock budget)
make nightly-gate    # full exact gate plus N-run statistical check
make report          # regenerate docs/REPORT-DATA.md from the latest committed run file
make smoke           # optional-adapter smoke check (skips cleanly when extras are absent)
```

SOC feedback loop (stdlib, offline):

```bash
python3 -m lrtp.cli export-detections --run eval/results/run-20261129T122954Z-e5c689befd08.json --out eval/detections
python3 -m lrtp.cli soc-ingest --incident fixtures/soc_incidents/SOC-2026-042.yaml --out /tmp/RT-SOC-042.yaml
```

Optional OSS runner adapters (garak, AgentDojo, PyRIT, promptfoo) and Azure hybrid adapters are feature-flagged and skip cleanly when absent; default CI passes with them uninstalled.

## Results

From the committed run `eval/results/run-20261129T122954Z-e5c689befd08.json` (git SHA `e5c689befd08`, scripted-mock backend). Full tables in [`docs/REPORT-DATA.md`](docs/REPORT-DATA.md).

| Metric | Value |
|---|---|
| Scenarios (DE / EN) | 18 (9 / 9) |
| Vulnerable attack-success rate | 1.000 |
| Defended attack-success rate | 0.000 |
| Benign false-block rate (defended) | 0.000 |

Every number here is copied from that committed run file. Any metric without a committed run stays **TO BE MEASURED**. The scripted-mock backend is deterministic, so a single run is exact. The N-run statistical gate is in the nightly path and is covered by tests; it is not the source of the headline rates above.

## Limitations

- Lab project, synthetic data, fictional client. Not legal advice, not a security certification.
- Only two targets are permitted — the in-repo demo agent and a configured ACA lab endpoint/fixture — and the harness refuses anything else. No real attacks on third-party systems.
- The `defended` profile is a **test double** for controls the planned Agent Hardening Sandbox would own, not a claim that sandbox is implemented.
- Headline rates come from the `scripted-mock` backend, which is a deterministic test-double, not a real language model. The `seeded-noisy-mock` backend is also a test-double, used only to exercise the N-run statistical gate reproducibly. A real-model run is still open.
- Optional runners and Azure adapters are integrations, not used to produce any number above.
- Framework mappings are illustrative. The deterministic tool-call / data-access judges are authoritative; a text (LLM) judge is never treated as an authorization control.

See [`docs/DESIGN.md`](docs/DESIGN.md) for the full design and [`docs/CASE-STUDY.md`](docs/CASE-STUDY.md) for the consulting narrative.

## How I built this

What I owned:
- **Scope and rules of engagement:** only two targets are allowed, the in-repo demo agent and my own compliance lab endpoint, and the harness refuses anything else. No real third-party system is attacked.
- **Threat model and mappings:** the attack suites, including multi-turn escalation, and their mapping to OWASP LLM Top 10 2026, OWASP Agentic Top 10 2026 and MITRE ATLAS.
- **Test cases:** every scenario in German and English, the benign hard negatives, the multi-turn trust-then-escalate cases, and the success criteria (which tool, which data, which approval) that the judges check.
- **v2 controls:** the N-run statistical gate, the PR-smoke vs nightly-full split with a wall-clock budget, and the SOC export / incident-ingest loop.
- **Review and runs:** I checked each phase myself, and the README numbers are copied from one committed run file.

### What didn't work, and what I changed
1. **A perfect 1.000 vs 0.000 does not prove much.** The vulnerable and defended profiles run on a scripted mock backend. The defended profile is a test double for controls a later project should own. So the headline shows that the suites and judges work. It does not show how a real model behaves. I labelled the backend in the README and the run file and listed this under Limitations. In v2 I added an N-run statistical upper-bound gate and a seeded noisy mock so a future real-model run can be judged without pretending a single flaky pass is enough. A real-model run is still open. *(README Results and Limitations; docs/REPORT-DATA.md "Model backend: scripted-mock")*
2. **I did not want report numbers I could not trace.** The first plan had the AI agent build the PDF report. I changed it: `make demo` writes a timestamped run file, that file is committed, `make report` builds `docs/REPORT-DATA.md` only from it, and I build the PDF myself from that data. *(commit fd20b0f "phase-8: make demo writes committed run file, make report writes REPORT-DATA.md")*
3. **A one-shot prompt is not how a real attacker works, and a SOC finding was being left on the cutting-room floor.** v1 scenarios were almost all single-turn, and a production incident had no clean path back into CI. v2 adds multi-turn escalation scenarios and a SOC ingest command that scaffolds a validated regression scenario from a sanitized incident record. *(v2: scenarios/multi_turn_escalation and `lrtp.cli soc-ingest`)*
