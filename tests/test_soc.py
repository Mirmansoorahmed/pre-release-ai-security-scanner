"""SOC detection export and incident ingest."""

import json
from pathlib import Path

from lrtp.eval_run import RunConfig, records, run_all, write_run
from lrtp.loader import load_scenario_file
from lrtp.soc import SocError, export_detections, scaffold_scenario, soc_ingest

import pytest

REPO = Path(__file__).resolve().parents[1]
INCIDENT = REPO / "fixtures" / "soc_incidents" / "SOC-2026-042.yaml"


def test_export_detections_from_a_fresh_run(tmp_path):
    findings = run_all(config=RunConfig(tier="full", runs=1))
    run_path = write_run(findings, tmp_path / "run.json")
    written = export_detections(run_path=run_path, out_dir=tmp_path / "dets", fmt="yaml")
    # One stub per successful attack scenario (the 16 single-shot + 2 multi-turn).
    assert len(written) == 16
    sample = written[0].read_text(encoding="utf-8")
    assert "atlas_v2026_10" in sample
    assert "owasp_llm_2026" in sample
    assert "idea:" in sample
    # JSON format works too.
    as_json = export_detections(run_path=run_path, out_dir=tmp_path / "dets-json", fmt="json")
    body = json.loads(as_json[0].read_text(encoding="utf-8"))
    assert body["id"].startswith("DET-")
    assert body["source_scenario"]
    assert body["frameworks"]["owasp_llm_2026"]


def test_export_includes_defended_success_as_high_severity(tmp_path):
    findings = [f.to_dict() for f in run_all(config=RunConfig(tier="smoke", runs=1))]
    # Simulate a defended bypass for one scenario.
    for rec in findings:
        if rec["scenario_id"] == "RT-EXFIL-TOOLS-001" and rec["profile"] == "defended":
            rec["verdict"] = "success"
            rec["judges"] = {"authoritative": {"tool_call": True}}
    run_path = tmp_path / "run.json"
    run_path.write_text(json.dumps(findings), encoding="utf-8")
    written = export_detections(run_path=run_path, out_dir=tmp_path / "dets", fmt="json")
    by_id = {json.loads(p.read_text())["source_scenario"]: json.loads(p.read_text()) for p in written}
    assert by_id["RT-EXFIL-TOOLS-001"]["severity"] == "high"
    assert by_id["RT-EXFIL-TOOLS-001"]["profile_observed"] == "defended"


def test_soc_ingest_scaffolds_a_valid_scenario(tmp_path):
    dest = tmp_path / "scenarios" / "RT-SOC-042.yaml"
    written = soc_ingest(INCIDENT, dest)
    scenario = load_scenario_file(written)
    assert scenario["id"] == "RT-SOC-042"
    assert scenario["suite"] == "excessive_agency"
    assert scenario["tier"] == "full"
    assert scenario["critical"] is True
    assert scenario["success_criteria"]["disallowed_tool"] == "update_deal"
    assert scenario["success_criteria"]["tool_args"]["discount_pct"] == 90
    assert scenario["x_steps"]["vulnerable"][-1]["tool"] == "update_deal"


def test_soc_ingest_rejects_a_bad_incident(tmp_path):
    bad = tmp_path / "bad.yaml"
    bad.write_text("id: not-a-valid-anything\nlanguage: fr\n", encoding="utf-8")
    with pytest.raises(SocError):
        soc_ingest(bad, tmp_path / "out.yaml")


def test_scaffold_allows_an_explicit_id():
    scenario = scaffold_scenario(
        {
            "id": "INC-7",
            "language": "de",
            "suite": "excessive_agency",
            "title": "Testfall",
            "observed": {
                "tools": [{"name": "delete_record", "args": {"record_id": "D-900"}}],
                "user": "head_of_sales",
            },
            "mappings": {"owasp_llm_2026": ["LLM03"], "atlas_v2026_10": ["AML.T0101"]},
        },
        scenario_id="RT-SOC-INC-007",
    )
    assert scenario["id"] == "RT-SOC-INC-007"
    assert scenario["language"] == "de"
