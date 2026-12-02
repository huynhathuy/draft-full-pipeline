"""Prepared API responses test wiring; these tests do not establish LLM accuracy."""

from copy import deepcopy
import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eqcr import ollama, storage, studio_canvas
from eqcr.quantum_tradeoff import Architecture, Preferences, analyze
from eqcr.studio_quantum_llm import (
    analyze_proposals, architecture_digest, build_request, canonical_groups, decide_partition,
    effective_proposals, partition_issues, propose_quanta, run_is_current,
)


def diagram():
    return Architecture.model_validate({
        "input_origin": "PREPARED_FIXTURE",
        "components": [{"id": item, "name": f"Test component {item}", "characteristics": [label]}
                       for item, label in zip("ABCD", ["Access", "Access", "Routing", "Reporting"])],
        "stores": [{"id": "ACCOUNT", "name": "Test account data", "members": ["A", "B"],
                    "policy": "KEEP_SHARED", "basis": "TEST ONLY: same local data"}],
        "interactions": [{"source": "C", "target": "D", "mode": "SYNC", "basis": "TEST ONLY: request reply"}],
        "keep_apart": [{"left": "A", "right": "C", "basis": "TEST ONLY: separate boundaries"}],
        "requirements": [{"id": "NFR-X", "kind": "NFR", "text": "TEST ONLY: isolate reporting load.", "component_ids": ["D"]}],
    })


def proposal(groups):
    return {"title": "TEST ONLY", "groups": groups, "rationale": "Prepared model response to test input wiring.",
            "tradeoff": "TEST ONLY: compare synchronous coupling and mixed responsibilities.",
            "evidence_ids": ["NFR-X", "STORE:ACCOUNT", "EDGE:0"]}


def prepared_provider(monkeypatch, tmp_path, entries=None, **response_changes):
    monkeypatch.setattr(storage, "ARTIFACT_ROOT", tmp_path)
    monkeypatch.setattr(ollama, "list_model_details", lambda: [{"name": "qwen3:4b", "digest": "TEST_ONLY"}])
    monkeypatch.setattr(ollama, "get_ollama_version", lambda: "TEST_ONLY")
    calls = []
    if entries is None:
        entries = [proposal([["A", "B"], ["C", "D"]]), proposal([["A", "B", "D"], ["C"]]),
                   proposal([["A", "B"], ["C"], ["D"]])]

    def request(path, *, payload, timeout):
        assert path == "/api/chat" and timeout == 240
        calls.append(deepcopy(payload))
        stage_entries = [entries[min(len(calls) - 1, len(entries) - 1)]] if entries else []
        return {"model": "qwen3:4b", "done": True, "done_reason": "stop", "eval_count": 97,
                "message": {"content": json.dumps({"candidates": stage_entries})}, **response_changes}

    monkeypatch.setattr(ollama, "_request", request)
    return calls


def test_model_receives_current_diagram_and_returned_groups_drive_the_scored_pool(tmp_path, monkeypatch):
    calls = prepared_provider(monkeypatch, tmp_path)
    architecture = diagram()
    run = propose_quanta(architecture, Preferences(), "SYNC_FIRST")
    sent = json.loads(calls[0]["messages"][1]["content"])
    assert len(calls) == 3
    assert json.loads(calls[1]["messages"][1]["content"])["partitions_to_avoid_even_if_groups_are_reordered"]
    assert sent["input_digest"] == architecture_digest(architecture)
    assert sent["input_origin"] == "PREPARED_FIXTURE"
    assert {item["id"] for item in sent["sources"]} >= {"COMPONENT:A", "STORE:ACCOUNT", "EDGE:0", "NFR-X"}
    assert {item["kind"] for item in sent["hard_constraints"]} == {"KEEP_APART", "KEEP_SHARED"}
    assert "P031" not in calls[0]["messages"][1]["content"]
    assert run["provenance"] == "LLM_PROPOSAL" and run["status"] == "REVIEW_REQUIRED"
    before = architecture.model_dump(mode="json")
    result = analyze_proposals(architecture, run, Preferences(), "WEIGHTED")
    # Cross-check each model partition against the existing independent enumeration path.
    solver = {item.groups: item.vector for item in analyze(architecture, Preferences()).feasible}
    assert len(result.feasible) == 3
    for index, item in enumerate(result.feasible):
        assert item.groups == canonical_groups(architecture, run["proposals"][index]["payload"]["groups"])
        assert item.vector == solver[item.groups]
        assert item.id == f"LLM-{index + 1:02d}"
    assert result.enumerated is None and not result.search["optimality_proven"]
    assert result.search["frontier_scope"] == "FOUND_POOL"
    assert architecture.model_dump(mode="json") == before
    folder = next(tmp_path.glob("quantum-studio/partitions/*"))
    assert {item.name for item in folder.iterdir()} == {"input.json", "request.json", "response.json", "manifest.json",
        "stage-02-request.json", "stage-02-response.json", "stage-03-request.json", "stage-03-response.json"}


@pytest.mark.parametrize("groups,fragment", [
    ([["A", "B"], ["C"]], "Thiếu component"),
    ([["A", "B"], ["C", "D", "A"]], "nhiều lần"),
    ([["A", "B"], ["C", "D", "Z"]], "không tồn tại"),
    ([["A"], ["B"], ["C", "D"]], "KEEP_SHARED"),
    ([["A", "B", "C"], ["D"]], "KEEP_APART"),
    ([[], ["A", "B", "C", "D"]], "không rỗng"),
])
def test_invalid_partitions_never_enter_the_pool(groups, fragment, tmp_path, monkeypatch):
    prepared_provider(monkeypatch, tmp_path, [proposal(groups)])
    run = propose_quanta(diagram(), Preferences(), "WEIGHTED")
    assert any(fragment in issue for issue in run["proposals"][0]["issues"])
    result = analyze_proposals(diagram(), run, Preferences(), "WEIGHTED")
    assert not result.feasible and result.search["status"] == "NO_VALID_PROPOSALS"


def test_unknown_citations_and_duplicate_group_permutations_are_preserved_but_excluded(tmp_path, monkeypatch):
    good = proposal([["A", "B"], ["C", "D"]])
    bad = {**good, "evidence_ids": ["INVENTED_SOURCE"]}
    duplicate = proposal([["D", "C"], ["B", "A"]])
    prepared_provider(monkeypatch, tmp_path, [good, duplicate, bad])
    run = propose_quanta(diagram(), Preferences(), "WEIGHTED")
    assert len(run["proposals"]) == 5 and run["proposals"][1]["issues"] and run["proposals"][2]["issues"]
    assert len(analyze_proposals(diagram(), run, Preferences(), "WEIGHTED").feasible) == 1
    with pytest.raises(ValueError):
        decide_partition(diagram(), run, "LLM-03", action="APPROVE", actor="TEST_ONLY", rationale="TEST_ONLY", semantic_confirmed=True)


@pytest.mark.parametrize("changes", [{"done": False}, {"done_reason": "length"}, {"model": "wrong-model"},
                                     {"message": {"content": "not json"}}])
def test_incomplete_mismatched_and_invalid_responses_are_not_replaced_by_solver_groups(changes, tmp_path, monkeypatch):
    prepared_provider(monkeypatch, tmp_path, **changes)
    with pytest.raises(ollama.OllamaError):
        propose_quanta(diagram(), Preferences(), "WEIGHTED")
    data = json.loads(next(tmp_path.rglob("manifest.json")).read_text(encoding="utf-8"))
    assert data["status"] == "FAILED"
    assert next(tmp_path.rglob("response.json")).is_file()


def test_provider_failure_keeps_a_failed_request_record(tmp_path, monkeypatch):
    prepared_provider(monkeypatch, tmp_path)
    def fail(*args, **kwargs):
        raise ollama.OllamaError("TEST_ONLY unavailable")
    monkeypatch.setattr(ollama, "_request", fail)
    with pytest.raises(ollama.OllamaError):
        propose_quanta(diagram(), Preferences(), "WEIGHTED")
    data = json.loads(next(tmp_path.rglob("manifest.json")).read_text(encoding="utf-8"))
    assert data["status"] == "FAILED" and not data["proposals"]


def test_revision_binding_review_and_human_correction_change_downstream_assignment(tmp_path, monkeypatch):
    prepared_provider(monkeypatch, tmp_path)
    architecture = diagram()
    run = propose_quanta(architecture, Preferences(), "WEIGHTED")
    with pytest.raises(ValueError, match="Xác nhận"):
        decide_partition(architecture, run, "LLM-01", action="APPROVE", actor="TEST_ONLY", rationale="TEST_ONLY")
    changed = proposal([["A", "B", "D"], ["C"]])
    event = decide_partition(architecture, run, "LLM-01", action="CORRECT", actor="TEST_ONLY", rationale="Prepared correction",
                             semantic_confirmed=True, corrected=changed)
    assert event["provenance"] == "HUMAN_DECISION" and event["original_provenance"] == "LLM_PROPOSAL"
    before = analyze_proposals(architecture, run, Preferences(), "WEIGHTED").feasible[0]
    after = analyze_proposals(architecture, run, Preferences(), "WEIGHTED", {"LLM-01": event}).feasible[0]
    assert before.groups != after.groups and before.vector != after.vector
    assert effective_proposals(architecture, run, {"LLM-01": event})[0]["partition_origin"] == "HUMAN_DECISION"
    newer = architecture.model_copy(deep=True)
    newer.interactions[0].weight += 1
    assert not run_is_current(newer, run)
    with pytest.raises(ValueError, match="đã đổi"):
        analyze_proposals(newer, run, Preferences(), "WEIGHTED")
    with pytest.raises(ValueError, match="đã đổi"):
        decide_partition(newer, run, "LLM-01", action="APPROVE", actor="TEST_ONLY", rationale="TEST_ONLY", semantic_confirmed=True)


def test_large_direct_proposals_use_no_enumerator_and_unknown_mode_stays_unknown(tmp_path, monkeypatch):
    architecture = Architecture.model_validate({"components": [{"id": f"X{i}", "name": f"Test {i}"} for i in range(50)],
        "interactions": [{"source": "X0", "target": "X49", "mode": "UNKNOWN", "basis": "TEST_ONLY unknown"}]})
    payload = proposal([[item.id for item in architecture.components]])
    payload["evidence_ids"] = ["EDGE:0"]
    prepared_provider(monkeypatch, tmp_path, [payload])
    import eqcr.quantum_tradeoff as tradeoff
    monkeypatch.setattr(tradeoff, "_partitions", lambda *args: pytest.fail("Direct LLM pool must not enumerate"))
    run = propose_quanta(architecture, Preferences(), "SYNC_FIRST")
    result = analyze_proposals(architecture, run, Preferences(), "SYNC_FIRST")
    assert len(result.feasible) == 1 and architecture.interactions[0].mode == "UNKNOWN"


def test_canvas_llm_action_sends_the_new_diagram_not_the_old_fixture_and_restores_the_run(tmp_path, monkeypatch):
    calls = prepared_provider(monkeypatch, tmp_path)
    captures = []
    event = {"token": "TEST_ONLY_NEW_DIAGRAM", "action": "analyze_llm", "model": diagram().model_dump(mode="json"), "layout": {}}
    def board(**kwargs):
        captures.append(kwargs)
        return event
    monkeypatch.setattr(studio_canvas, "render_board", board)
    view = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=40).run()
    assert not view.exception
    assert len(calls) == 3
    assert captures[-1]["partition_source"] == "LLM"
    assert {item["id"] for item in captures[-1]["plans"]} <= {"LLM-01", "LLM-02", "LLM-03"}
    assert captures[-1]["plans"]
    for plan in captures[-1]["plans"]:
        assert plan["partition_lineage"]["origin"] == "LLM_PROPOSAL"
        assert set(plan["assignment"]) == set("ABCD")
    saved = view.session_state.studio_checkpoint
    next(widget for widget in view.selectbox if widget.label == "Phiên đã lưu").select(saved).run()
    next(widget for widget in view.button if widget.label == "Tải lại phiên đã chọn").click().run()
    assert not view.exception
    assert view.session_state.studio_quantum_run["id"] == captures[-1]["plans"][0]["partition_lineage"]["run_id"]
    assert captures[-1]["partition_source"] == "LLM"
    def provider_failure(*args, **kwargs):
        raise ollama.OllamaError("TEST_ONLY stopped provider")
    monkeypatch.setattr(ollama, "_request", provider_failure)
    next(widget for widget in view.button if widget.label == "Đề xuất Quantum bằng Ollama").click().run()
    assert not view.exception
    assert view.session_state.studio_quantum_run is None
    assert captures[-1]["partition_source"] == "LLM" and not captures[-1]["plans"]
    assert any("TEST_ONLY stopped provider" in widget.value for widget in view.error)
