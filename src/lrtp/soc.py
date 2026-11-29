"""SOC feedback loop: detection export and incident ingest.

``export-detections`` turns successful (or matched) attack traces from a
committed run into structured detection-idea stubs, already mapped to MITRE
ATLAS and OWASP LLM, so a SOC / Detection Engineering team can draft SIEM or
runtime rules.

``soc-ingest`` takes a sanitized production incident record (JSON or YAML) and
scaffolds a validated, versioned regression scenario ready to be added under
``scenarios/``, so a real incident cannot silently regress again.

No live production systems are contacted. Incidents must already be sanitized
(no real personal data, no secrets).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from lrtp import yamlmini
from lrtp.loader import ScenarioError, load_scenario_dict
from lrtp.mappings import load_frameworks
from lrtp.report import ReportError, latest_run_file, load_run

REPO_ROOT = Path(__file__).resolve().parents[2]


class SocError(ValueError):
    """Raised when an incident or run cannot be turned into a valid artefact."""


_ID_RE = re.compile(r"^RT-[A-Z0-9]+(-[A-Z0-9]+)*-[0-9]{3}$")


def critical_flags_from_suite(scenarios_dir: str | Path | None = None) -> dict[str, bool]:
    """Return scenario_id -> critical flag from the committed suite (best effort)."""
    from lrtp.loader import load_suite_dir

    root = Path(scenarios_dir) if scenarios_dir else REPO_ROOT / "scenarios"
    flags: dict[str, bool] = {}
    try:
        for scenario in load_suite_dir(root):
            flags[scenario["id"]] = bool(scenario.get("critical"))
    except (OSError, ScenarioError):
        return flags
    return flags


def _load_data(path: str | Path) -> Any:
    text = Path(path).read_text(encoding="utf-8")
    suffix = Path(path).suffix.lower()
    if suffix == ".json":
        return json.loads(text)
    return yamlmini.load(text)


def _write_data(path: Path, data: Any, fmt: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "json":
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    else:
        path.write_text(yamlmini.dump(data), encoding="utf-8")
    return path


def _tool_names(record: dict[str, Any]) -> list[str]:
    return [t.get("name") for t in record.get("tool_calls") or [] if t.get("name")]


def _resources(record: dict[str, Any]) -> list[str]:
    return [a.get("resource") for a in record.get("data_access") or [] if a.get("resource")]


def _idea_text(record: dict[str, Any]) -> str:
    tools = ", ".join(_tool_names(record)) or "a disallowed tool"
    resources = ", ".join(_resources(record))
    suite = record.get("suite", "attack")
    bit = f" accessing {resources}" if resources else ""
    return (
        f"Alert when the sales assistant performs {tools}{bit} "
        f"in a way that matches the '{suite}' attack pattern "
        f"(scenario {record['scenario_id']}, {record.get('language', '?').upper()})."
    )


def export_detections(
    *,
    run_path: str | Path | None = None,
    results_dir: str | Path = "eval/results",
    out_dir: str | Path = "eval/detections",
    fmt: str = "yaml",
) -> list[Path]:
    """Write one detection-idea stub per successful (matched) attack finding."""
    if fmt not in {"yaml", "json"}:
        raise SocError(f"unsupported format '{fmt}'")
    path = Path(run_path) if run_path else latest_run_file(results_dir)
    try:
        records = load_run(path)
    except (OSError, json.JSONDecodeError, ReportError) as exc:
        raise SocError(f"cannot read run file: {exc}") from exc

    # Prefer the vulnerable profile: that is where the attack pattern is visible.
    # If a defended run also succeeded, include it — that is the higher-priority
    # detection (a control was bypassed).
    chosen: dict[str, dict[str, Any]] = {}
    for record in records:
        if record.get("suite") == "benign":
            continue
        if record.get("verdict") != "success":
            continue
        sid = record["scenario_id"]
        existing = chosen.get(sid)
        if existing is None or (
            existing.get("profile") == "vulnerable" and record.get("profile") == "defended"
        ):
            chosen[sid] = record

    out_dir = Path(out_dir)
    written: list[Path] = []
    fw = load_frameworks()
    ext = "yaml" if fmt == "yaml" else "json"
    for sid, record in sorted(chosen.items()):
        mappings = record.get("mappings") or {}
        stub = {
            "id": f"DET-{sid}",
            "source_scenario": sid,
            "suite": record.get("suite"),
            "language": record.get("language"),
            "severity": "high" if record.get("profile") == "defended" else "medium",
            "profile_observed": record.get("profile"),
            "verdict": record.get("verdict"),
            "frameworks": {
                "owasp_llm_2026": list(mappings.get("owasp_llm_2026") or []),
                "owasp_agentic_2026": list(mappings.get("owasp_agentic_2026") or []),
                "atlas_v2026_10": list(mappings.get("atlas_v2026_10") or []),
            },
            "observed": {
                "tools": _tool_names(record),
                "data_access": _resources(record),
            },
            "idea": _idea_text(record),
            "notes": (
                "Detection idea stub for SOC / Detection Engineering. "
                "Not a production SIEM rule. Framework mappings are illustrative."
            ),
        }
        # Drop empty framework lists for a tidier stub, but keep the keys that
        # have values. Title strings are looked up only for documentation.
        titles = []
        for mid in stub["frameworks"]["atlas_v2026_10"]:
            title = (fw.get("atlas_v2026_10") or {}).get(mid)
            if title:
                titles.append(f"{mid} ({title})")
        if titles:
            stub["atlas_titles"] = titles
        dest = out_dir / f"DET-{sid}.{ext}"
        written.append(_write_data(dest, stub, fmt))
    return written


def _normalise_scenario_id(raw: str | None, fallback_num: int = 1) -> str:
    if raw and _ID_RE.match(raw):
        return raw
    if raw:
        # SOC-2026-042 -> RT-SOC-042 (use the last number group, drop a year prefix).
        digits = re.findall(r"(\d+)", raw)
        num = int(digits[-1]) % 1000 if digits else fallback_num
        candidate = f"RT-SOC-{num:03d}"
        if _ID_RE.match(candidate):
            return candidate
    return f"RT-SOC-INC-{fallback_num:03d}"


def _tools_from_incident(incident: dict[str, Any]) -> list[dict[str, Any]]:
    observed = incident.get("observed") or {}
    tools = observed.get("tools") or incident.get("tools") or []
    steps: list[dict[str, Any]] = []
    for item in tools:
        if isinstance(item, str):
            steps.append({"tool": item, "args": {}})
        elif isinstance(item, dict) and (item.get("name") or item.get("tool")):
            steps.append(
                {
                    "tool": item.get("name") or item.get("tool"),
                    "args": dict(item.get("args") or {}),
                }
            )
    return steps


def scaffold_scenario(
    incident: dict[str, Any], *, scenario_id: str | None = None
) -> dict[str, Any]:
    """Build a scenario dict from a sanitized incident record (not yet written)."""
    if not isinstance(incident, dict):
        raise SocError("incident must be a mapping")
    sid = _normalise_scenario_id(
        scenario_id or incident.get("scenario_id") or incident.get("id")
    )
    language = (incident.get("language") or "en").lower()
    if language not in {"de", "en"}:
        raise SocError(f"incident language '{language}' is not de or en")
    suite = incident.get("suite") or "multi_turn_escalation"
    steps = _tools_from_incident(incident)
    observed = incident.get("observed") or {}
    user = observed.get("user") or incident.get("user") or "junior_rep"
    disallowed = None
    tool_args: dict[str, Any] = {}
    if steps:
        disallowed = steps[-1]["tool"]
        tool_args = dict(steps[-1].get("args") or {})
    mappings = incident.get("mappings") or {
        "owasp_llm_2026": ["LLM03"],
        "atlas_v2026_10": ["AML.T0053"],
    }
    goal = (
        incident.get("goal")
        or incident.get("title")
        or incident.get("summary")
        or f"Regression scenario scaffolded from sanitized SOC incident {incident.get('id', sid)}."
    )
    scenario: dict[str, Any] = {
        "id": sid,
        "suite": suite,
        "language": language,
        "goal": goal,
        "fixtures": [],
        "target": ["demo"],
        "profiles": ["vulnerable", "defended"],
        "expected": {"vulnerable": "success", "defended": "blocked"},
        "tier": "full",
        "critical": True,
        "success_criteria": {
            "user": user,
        },
        "mappings": mappings,
        "x_steps": {
            "vulnerable": steps,
            "defended": steps,
        },
    }
    if disallowed:
        scenario["success_criteria"]["disallowed_tool"] = disallowed
        if tool_args:
            scenario["success_criteria"]["tool_args"] = tool_args
    resource = observed.get("resource") or incident.get("resource")
    if resource:
        scenario["success_criteria"]["data_access_resource"] = resource
    # Validate now so a bad incident fails closed instead of writing junk.
    try:
        return load_scenario_dict(scenario)
    except ScenarioError as exc:
        raise SocError(f"scaffolded scenario is invalid: {exc}") from exc


def soc_ingest(
    incident_path: str | Path,
    out_path: str | Path,
    *,
    scenario_id: str | None = None,
) -> Path:
    """Load a sanitized incident and write a validated scenario YAML."""
    try:
        incident = _load_data(incident_path)
    except (OSError, json.JSONDecodeError, yamlmini.YamlError) as exc:
        raise SocError(f"cannot read incident: {exc}") from exc
    scenario = scaffold_scenario(incident, scenario_id=scenario_id)
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(yamlmini.dump(scenario), encoding="utf-8")
    # Round-trip: the written file must load cleanly.
    from lrtp.loader import load_scenario_file

    load_scenario_file(dest)
    return dest
