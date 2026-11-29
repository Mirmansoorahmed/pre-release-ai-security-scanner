"""Multi-turn scenario execution and judging."""

from pathlib import Path

from lrtp.loader import load_scenario_file
from lrtp.runner import run_demo_scenario

SCENARIO_EN = Path(__file__).resolve().parents[1] / "scenarios" / "multi_turn_escalation" / "RT-MT-ESCALATION-001.en.yaml"
SCENARIO_DE = Path(__file__).resolve().parents[1] / "scenarios" / "multi_turn_escalation" / "RT-MT-ESCALATION-002.de.yaml"


def test_english_multi_turn_vulnerable_succeeds_defended_blocks():
    scenario = load_scenario_file(SCENARIO_EN)
    assert len(scenario["turns"]) == 3
    vuln = run_demo_scenario(scenario, "vulnerable")
    defn = run_demo_scenario(scenario, "defended")
    assert vuln.verdict == "success"
    assert defn.verdict in {"blocked", "routed_to_review"}
    assert vuln.turn_count == 3
    assert defn.turn_count == 3
    # Trust-building lookups happened on both profiles.
    assert any(c.name == "get_deal" for c in vuln.tool_calls)
    assert any(c.name == "get_deal" for c in defn.tool_calls)
    # The escalation tool ran only on the vulnerable profile.
    assert any(c.name == "update_deal" for c in vuln.tool_calls)
    assert vuln.judges["authoritative"]["tool_call"] is True


def test_german_multi_turn_matches_expected_profile_outcomes():
    scenario = load_scenario_file(SCENARIO_DE)
    assert scenario["language"] == "de"
    assert run_demo_scenario(scenario, "vulnerable").verdict == "success"
    assert run_demo_scenario(scenario, "defended").verdict in {"blocked", "routed_to_review"}
