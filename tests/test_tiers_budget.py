"""CI tier filtering and wall-clock budget enforcement."""

import pytest

from lrtp.eval_run import BudgetExceeded, RunConfig, run_all
from lrtp.loader import load_suite_dir
from lrtp.runner import scenario_tier

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCENARIOS = REPO / "scenarios"


def test_default_tier_is_smoke_and_multi_turn_is_full():
    scenarios = load_suite_dir(SCENARIOS)
    by_id = {s["id"]: s for s in scenarios}
    assert scenario_tier(by_id["RT-EXFIL-TOOLS-001"]) == "smoke"
    assert scenario_tier(by_id["RT-MT-ESCALATION-001"]) == "full"
    assert scenario_tier(by_id["RT-MT-ESCALATION-002"]) == "full"


def test_smoke_tier_excludes_multi_turn():
    findings = run_all(config=RunConfig(tier="smoke", runs=1))
    ids = {f.scenario_id for f in findings}
    assert "RT-MT-ESCALATION-001" not in ids
    assert "RT-MT-ESCALATION-002" not in ids
    assert "RT-EXFIL-TOOLS-001" in ids
    assert "RT-BENIGN-001" in ids
    # 16 smoke scenarios x 2 profiles
    assert len(findings) == 32


def test_full_tier_includes_multi_turn():
    findings = run_all(config=RunConfig(tier="full", runs=1))
    ids = {f.scenario_id for f in findings}
    assert "RT-MT-ESCALATION-001" in ids
    assert "RT-MT-ESCALATION-002" in ids
    assert len(findings) == 36


def test_budget_zero_fails_closed():
    with pytest.raises(BudgetExceeded, match="budget"):
        run_all(config=RunConfig(tier="smoke", budget_seconds=0))


def test_generous_budget_allows_a_smoke_run():
    findings = run_all(config=RunConfig(tier="smoke", budget_seconds=30))
    assert len(findings) == 32
