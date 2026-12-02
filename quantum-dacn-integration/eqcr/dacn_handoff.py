"""Validated file handoff from DACN's initial component model to Quantum Studio."""

from __future__ import annotations

import json
from hashlib import sha256
from typing import Any

from .quantum_tradeoff import Architecture


HANDOFF_FORMAT = "dacn-quantum-handoff"
HANDOFF_VERSION = "1.0"


class HandoffError(ValueError):
    """The DACN package is malformed or cannot be represented without data loss."""


def can_start_quantum_review(handoff: dict[str, Any]) -> bool:
    """Only a package whose exact DACN revision was accepted may enter Quantum review."""
    source = handoff.get("source")
    return isinstance(source, dict) and source.get("review_decision") == "accept"


def _object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise HandoffError(f"{name} must be a JSON object.")
    return value


def _list(value: Any, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise HandoffError(f"{name} must be a JSON array.")
    return value


def parse_dacn_handoff(payload: bytes | str | dict[str, Any]) -> tuple[Architecture, dict[str, Any]]:
    """Convert a versioned DACN export to Studio inputs while retaining proposal status.

    DACN relationships do not declare SYNC/ASYNC, stores, or shared ownership.
    They therefore arrive as UNKNOWN interactions and create no hard rules.
    DACN characteristics are returned as proposals for an explicit reviewer mapping;
    this function never allocates an ISO label automatically.
    """
    try:
        if isinstance(payload, bytes):
            document = json.loads(payload.decode("utf-8"))
        elif isinstance(payload, str):
            document = json.loads(payload)
        else:
            document = payload
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise HandoffError(f"Invalid UTF-8 JSON: {exc}") from exc

    root = _object(document, "handoff")
    if root.get("format") != HANDOFF_FORMAT or root.get("schema_version") != HANDOFF_VERSION:
        raise HandoffError(f"Expected {HANDOFF_FORMAT} schema {HANDOFF_VERSION}.")
    source = _object(root.get("source"), "source")
    artifacts = _object(root.get("artifacts"), "artifacts")
    requirements_input = _object(artifacts.get("input"), "artifacts.input")
    model = _object(artifacts.get("model"), "artifacts.model")
    mapping = _object(artifacts.get("mapping"), "artifacts.mapping")
    interaction_output = _object(artifacts.get("interactions"), "artifacts.interactions")
    quality_output = _object(artifacts.get("characteristics"), "artifacts.characteristics")

    components = _list(model.get("components"), "model.components")
    relationships = _list(model.get("relationships"), "model.relationships")
    quality_records = _list(quality_output.get("characteristics"), "characteristics.characteristics")
    component_ids = [str(_object(item, "component").get("id", "")) for item in components]
    if not components:
        raise HandoffError("DACN model has no components.")
    if len(component_ids) != len(set(component_ids)) or any(not value for value in component_ids):
        raise HandoffError("DACN component IDs must be present and unique.")

    requirement_records: list[tuple[str, str, str]] = []
    requirement_ids: set[str] = set()
    for field, kind in (("functional_requirements", "FR"), ("non_functional_requirements", "NFR"), ("constraints", "UNSPECIFIED")):
        for item in _list(requirements_input.get(field, []), f"input.{field}"):
            record = _object(item, f"input.{field} item")
            identifier, text = str(record.get("id", "")), str(record.get("text", ""))
            if not identifier or not text.strip() or identifier in requirement_ids:
                raise HandoffError("Requirement IDs and texts must be present and IDs unique.")
            requirement_ids.add(identifier)
            requirement_records.append((identifier, text, kind))
    if not requirement_records:
        raise HandoffError("DACN source input contains no requirements.")

    cited_components: dict[str, set[str]] = {identifier: set() for identifier in requirement_ids}
    for component in components:
        record = _object(component, "component")
        responsibilities = _list(record.get("responsibilities", []), f"{record.get('id')}.responsibilities")
        for responsibility in responsibilities:
            role = _object(responsibility, "responsibility")
            sources = _list(role.get("sourceRequirementIds", []), "responsibility.sourceRequirementIds")
            unknown = set(map(str, sources)) - requirement_ids
            if unknown:
                raise HandoffError(f"Responsibility {role.get('id', '?')} cites unknown source IDs: {', '.join(sorted(unknown))}.")
            for identifier in sources:
                cited_components[str(identifier)].add(str(record["id"]))

    quality_ids: set[str] = set()
    for item in quality_records:
        record = _object(item, "quality characteristic")
        identifier = str(record.get("id", ""))
        if not identifier or identifier in quality_ids:
            raise HandoffError("DACN quality characteristic IDs must be present and unique.")
        quality_ids.add(identifier)
        sources = set(map(str, _list(record.get("sourceRequirementIds", []), "characteristic.sourceRequirementIds")))
        unknown_sources = sources - requirement_ids
        if unknown_sources:
            raise HandoffError(f"Characteristic {identifier} cites unknown source IDs: {', '.join(sorted(unknown_sources))}.")
        assigned_components = set(map(str, _list(record.get("componentIds", []), "characteristic.componentIds")))
        unknown_components = assigned_components - set(component_ids)
        if unknown_components:
            raise HandoffError(f"Characteristic {identifier} cites unknown components: {', '.join(sorted(unknown_components))}.")

    mapping_records = _list(mapping.get("mappings", []), "mapping.mappings")
    mapping_component_sources: dict[str, set[str]] = {identifier: set() for identifier in requirement_ids}
    for item in mapping_records:
        record = _object(item, "mapping record")
        target = _object(record.get("target"), "mapping.target")
        requirement_id = str(target.get("requirementId", ""))
        if requirement_id not in requirement_ids:
            raise HandoffError(f"Mapping {record.get('id', '?')} cites unknown requirement {requirement_id!r}.")
        ids = set(map(str, _list(record.get("componentIds", []), "mapping.componentIds")))
        unknown = ids - set(component_ids)
        if unknown:
            raise HandoffError(f"Mapping {record.get('id', '?')} cites unknown components: {', '.join(sorted(unknown))}.")
        mapping_component_sources[requirement_id].update(ids)

    requirements = []
    assignment_trace = []
    for identifier, text, kind in requirement_records:
        assigned = sorted(cited_components[identifier] | mapping_component_sources[identifier])
        requirements.append({"id": identifier, "text": text, "kind": kind, "component_ids": assigned})
        assignment_trace.append({
            "requirement_id": identifier,
            "component_ids": assigned,
            "responsibility_source": sorted(cited_components[identifier]),
            "mapping_source": sorted(mapping_component_sources[identifier]),
            "origin": "DETERMINISTIC_TRANSFORMATION",
            "review_status": "REVIEW_REQUIRED",
        })

    interactions = []
    for item in relationships:
        relationship = _object(item, "model.relationship")
        source_id, target_id = str(relationship.get("from", "")), str(relationship.get("to", ""))
        if source_id not in component_ids or target_id not in component_ids:
            raise HandoffError(f"Relationship {relationship.get('id', '?')} references an unknown component.")
        cited = set(map(str, _list(relationship.get("sourceRequirementIds", []), "relationship.sourceRequirementIds")))
        unknown = cited - requirement_ids
        if unknown:
            raise HandoffError(f"Relationship {relationship.get('id', '?')} cites unknown source IDs: {', '.join(sorted(unknown))}.")
        rationale = str(relationship.get("rationale") or "")
        basis = str(relationship.get("basis") or "unknown")
        interactions.append({
            "source": source_id,
            "target": target_id,
            "mode": "UNKNOWN",
            "weight": 1,
            "local_transaction": False,
            "basis": f"DACN {relationship.get('id', '?')} · {basis} · {rationale} Mode SYNC/ASYNC is not supplied by DACN; review required."[:600],
        })

    architecture = Architecture.model_validate({
        "input_origin": "USER_SUPPLIED",
        "components": [{"id": str(item["id"]), "name": str(item["name"])} for item in components],
        "interactions": interactions,
        "requirements": requirements,
        # No data-store ownership, separation, or accepted ISO mappings are inferred.
        "stores": [],
        "keep_apart": [],
        "quality_scenarios": [],
    })

    raw = json.dumps(root, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    summary = {
        "source": source,
        "package_sha256": sha256(raw).hexdigest(),
        "source_input": requirements_input,
        "component_records": components,
        "relationship_records": relationships,
        "quality_proposals": quality_records,
        "workflow_analysis": artifacts.get("workflows"),
        "mapping_coverage": mapping.get("coverage"),
        "requirement_assignments": assignment_trace,
        "provenance": root.get("provenance", {}),
        "review_status": "REVIEW_REQUIRED",
        "review_decisions": [],
        "open_gaps": [
            "DACN relationships do not establish SYNC or ASYNC; imported modes remain UNKNOWN.",
            "No shared data-store ownership or hard partition constraints are inferred.",
            "DACN quality categories need an explicit reviewer mapping before affecting ISO-based trade-offs.",
            "No accepted Quality Profile is created from an unreviewed quality proposal.",
        ],
    }
    return architecture, summary
