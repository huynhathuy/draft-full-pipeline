import json

import pytest

from eqcr.dacn_handoff import HandoffError, can_start_quantum_review, parse_dacn_handoff


def package():
    return {
        "format": "dacn-quantum-handoff",
        "schema_version": "1.0",
        "source": {"repository": "DACN_new", "case_id": "CASE-01", "run_id": "run-01", "review_decision": None},
        "provenance": {"components": "LLM_PROPOSAL", "requirements": "SOURCE_REQUIREMENT"},
        "artifacts": {
            "input": {
                "title": "Tutor support",
                "functional_requirements": [{"id": "FR-01", "text": "Create a ticket."}],
                "non_functional_requirements": [{"id": "NFR-01", "text": "p95 under 2 seconds."}],
                "constraints": [{"id": "C-01", "text": "Run locally."}],
            },
            "workflows": {"operations": [{"id": "OP-01"}]},
            "model": {
                "components": [
                    {"id": "CREATE", "name": "Ticket Creation", "responsibilities": [
                        {"id": "CREATE.R1", "text": "Create ticket", "sourceRequirementIds": ["FR-01"], "basis": "explicit"}
                    ]},
                    {"id": "ROUTE", "name": "Ticket Router", "responsibilities": []},
                ],
                "relationships": [{"id": "REL-01", "from": "CREATE", "to": "ROUTE", "sourceRequirementIds": [],
                                   "basis": "unknown", "rationale": "Mode not specified."}],
            },
            "mapping": {"mappings": [
                {"id": "M1", "target": {"requirementId": "FR-01", "criterionIndex": None}, "componentIds": ["CREATE"]},
                {"id": "M2", "target": {"requirementId": "NFR-01", "criterionIndex": None}, "componentIds": ["CREATE", "ROUTE"]},
            ], "coverage": {"targets": 2, "mapped": 2}},
            "interactions": {"relationships": [], "scenarios": [], "concerns": []},
            "characteristics": {"characteristics": [
                {"id": "CH-01", "quality": "performance", "name": "Response time", "sourceRequirementIds": ["NFR-01"],
                 "componentIds": ["CREATE", "ROUTE"], "goal": "p95 under 2 seconds", "architectural": True, "effect": "Tradeoff."}
            ], "proposals": []},
        },
    }


def test_import_keeps_requirement_trace_and_marks_unreviewed_semantics_unknown():
    architecture, handoff = parse_dacn_handoff(package())

    assert architecture.input_origin == "USER_SUPPLIED"
    assert {item.id: item.component_ids for item in architecture.requirements} == {
        "FR-01": ["CREATE"], "NFR-01": ["CREATE", "ROUTE"], "C-01": [],
    }
    assert architecture.interactions[0].mode == "UNKNOWN"
    assert architecture.interactions[0].source == "CREATE"
    assert architecture.interactions[0].target == "ROUTE"
    assert architecture.stores == []
    assert architecture.keep_apart == []
    assert all(not item.quality_allocations for item in architecture.requirements)
    assert handoff["review_status"] == "REVIEW_REQUIRED"
    assert handoff["quality_proposals"][0]["quality"] == "performance"
    assert handoff["requirement_assignments"][0]["review_status"] == "REVIEW_REQUIRED"
    assert handoff["open_gaps"]


def test_import_rejects_unknown_requirement_citations_instead_of_dropping_them():
    value = package()
    value["artifacts"]["model"]["components"][0]["responsibilities"][0]["sourceRequirementIds"] = ["FR-404"]

    with pytest.raises(HandoffError, match="unknown source IDs"):
        parse_dacn_handoff(value)


def test_import_rejects_relationships_to_missing_components():
    value = package()
    value["artifacts"]["model"]["relationships"][0]["to"] = "MISSING"

    with pytest.raises(HandoffError, match="unknown component"):
        parse_dacn_handoff(value)


def test_import_rejects_quality_citations_to_unknown_requirements_or_components():
    bad_requirement = package()
    bad_requirement["artifacts"]["characteristics"]["characteristics"][0]["sourceRequirementIds"] = ["NFR-404"]
    with pytest.raises(HandoffError, match="unknown source IDs"):
        parse_dacn_handoff(bad_requirement)

    bad_component = package()
    bad_component["artifacts"]["characteristics"]["characteristics"][0]["componentIds"] = ["MISSING"]
    with pytest.raises(HandoffError, match="unknown components"):
        parse_dacn_handoff(bad_component)


def test_import_rejects_unrecognized_format_and_version():
    value = package()
    value["schema_version"] = "2.0"

    with pytest.raises(HandoffError, match="schema 1.0"):
        parse_dacn_handoff(json.dumps(value))


@pytest.mark.parametrize("decision, expected", [("accept", True), ("reject", False), (None, False), ("ACCEPT", False)])
def test_optimizer_review_gate_requires_explicit_dacn_acceptance(decision, expected):
    imported = parse_dacn_handoff(package())[1]
    imported["source"]["review_decision"] = decision

    assert can_start_quantum_review(imported) is expected
