"""Conditional arithmetic/solver tests with prepared timing inputs, not measured architecture quality."""

from dataclasses import replace
from pathlib import Path
import json

import pytest
from ortools.sat.python import cp_model

from eqcr.models import Scenario, SourceRef
from eqcr.quantum_tradeoff import Architecture, Preferences, analyze, group_index, hard_constraints, ranking_key
from eqcr.studio_cpsat import analyze_cpsat, compile_partition
from eqcr.studio_evidence import catalog_digest
from eqcr.studio_quality_goals import (QualityGoalsUnavailable, attach_goals, compile_goal_variables, compile_goals, goal_report)
from eqcr.studio_scenarios import ReviewedScenario, TimingAssumptions, predict_scenario, review_scenario
from test_studio_scenarios import latency_case


def goals_case(threshold=900, size=6):
    model, latency = latency_case(threshold=threshold)
    data = model.model_dump(mode="json")
    data["components"].extend({"id": f"EX{i}", "name": f"Extra {i}"} for i in range(size - 6))
    text = "Monitor notices a stopped router process under normal load. Ticket Router must restore service within 10 min."
    data["requirements"].append({"id": "QREC", "kind": "NFR", "text": text})
    model = Architecture.model_validate(data)
    latency = latency.model_copy(update={"catalog_digest": catalog_digest(model), "use_for_ranking": True})
    model, _ = review_scenario(model, latency, allocate=False)
    bounds = {"CREATE": 250000, "ROUTE": 200000, "COMPLETE": 200000, "LOGIN": 50000, "PROFILE": 50000, "REPORT": 50000}
    bounds.update({f"EX{i}": 5000 for i in range(size - 6)})
    record = ReviewedScenario(scenario=Scenario(id="SC-REC", name="Prepared recovery case", stimulus_source="Monitor",
        stimulus="stopped router process", environment="under normal load", stimulated_artifact="Ticket Router",
        response="restore service", response_measure="within 10 min", target="10 min",
        source_ref=SourceRef(source_id="QREC", quote=text, start=0, end=len(text))),
        source_digest=model.requirements[-1].input_digest(), catalog_digest=catalog_digest(model), characteristic="Reliability",
        component_path=["ROUTE"], responsible_component_ids=["ROUTE"], metric="RECOVERY_TIME", target_value=10,
        target_unit="min", use_for_ranking=True,
        assumptions=TimingAssumptions(provenance="PREPARED_FIXTURE", semantics="ASSUMED_UPPER_BOUND_INCLUDING_WAIT",
            detection_ms=5000, component_ms=bounds, rationale="Prepared sequential restart bounds; not measurements"),
        actor="TEST_ONLY", rationale="Prepared trade-off analysis, not independent review", decision_provenance="PREPARED_FIXTURE")
    return review_scenario(model, record, allocate=False)[0]


def test_numeric_target_changes_choice_without_mutating_hard_rules_or_five_axis_costs():
    tight, loose = goals_case(900), goals_case(9000)
    a = analyze(tight, Preferences(), ranking="QUALITY_TARGETS")
    b = analyze(loose, Preferences(), ranking="QUALITY_TARGETS")
    assert a.ranked[0].id == "P035" and b.ranked[0].id == "P011"
    # P035 puts CREATE/ROUTE together, isolates COMPLETE: 600 ms and 455000 ms fit both tight targets.
    assert a.ranked[0].goal_excess_bp == (0, 0) and b.ranked[0].goal_excess_bp == (0, 0)
    assert hard_constraints(tight) == hard_constraints(loose)
    assert a.enumerated == b.enumerated == 203 and len(a.feasible) == len(b.feasible) == 37
    assert {c.id: c.vector for c in a.feasible} == {c.id: c.vector for c in b.feasible}
    assert len(a.frontier) == 3 and len(b.frontier) == 2
    assert a.ranked[0] == min(a.frontier, key=lambda c: ranking_key(c, Preferences(), "QUALITY_TARGETS"))
    assert goal_report(b.ranked[0], compile_goals(loose))["measurement_status"] == "NOT_MEASURED"


def test_goal_arithmetic_matches_conditional_prediction_for_every_feasible_partition():
    model = goals_case()
    goals = compile_goals(model)
    for candidate in analyze(model, Preferences()).feasible:
        for goal, record in zip(goals, model.quality_scenarios):
            predicted = predict_scenario(model, candidate, record)
            assert predicted["prediction_status"] == "PREDICTED_UPPER_BOUND"
            assert goal.value(group_index(candidate.groups)) / 1000 == pytest.approx(predicted["predicted_upper_ms"])
            assert predicted["measurement_status"] == "NOT_MEASURED"


def test_cp_goal_encoding_equals_python_for_all_small_feasible_partitions():
    model = goals_case()
    goals = compile_goals(model)
    for candidate in analyze(model, Preferences()).feasible:
        compiled = compile_partition(model, Preferences())
        penalties, maximum, total = compile_goal_variables(compiled, goals)
        assignment, labels = group_index(candidate.groups), {}
        for block, variable in zip(compiled.blocks, compiled.groups):
            compiled.model.add(variable == labels.setdefault(assignment[block[0]], len(labels)))
        solver = cp_model.CpSolver()
        assert solver.solve(compiled.model) == cp_model.OPTIMAL
        expected = attach_goals(candidate, goals).goal_excess_bp
        assert tuple(solver.value(p) for p in penalties) == expected
        assert (solver.value(maximum), solver.value(total)) == (max(expected), sum(expected))


def test_cp_primary_quality_goal_matches_exhaustive_target_order():
    for threshold in (900, 9000):
        model = goals_case(threshold)
        exact = analyze(model, Preferences(), ranking="QUALITY_TARGETS")
        bounded = analyze_cpsat(model, Preferences(), ranking="QUALITY_TARGETS", time_limit_seconds=3)
        assert bounded.search["optimality_proven"] and bounded.search["status"] == "OPTIMAL"
        assert ranking_key(bounded.ranked[0], Preferences(), "QUALITY_TARGETS")[:-1] == ranking_key(exact.ranked[0], Preferences(), "QUALITY_TARGETS")[:-1]
        assert bounded.enumerated is None and bounded.search["frontier_scope"] == "FOUND_POOL"


def test_large_target_search_consumes_scenario_coefficients_and_preserves_hard_rules():
    model = goals_case(9000, size=12)
    result = analyze(model, Preferences(), ranking="QUALITY_TARGETS", time_limit_seconds=2)
    assert result.search["ranking"] == "QUALITY_TARGETS" and result.search["frontier_dimensions"] == 7
    assert result.ranked[0].goal_excess_bp == (0, 0) and len(result.feasible) >= 3
    for candidate in result.feasible:
        assert not any(rule.violated_by(group_index(candidate.groups)) for rule in hard_constraints(model))
    assert result.enumerated is None and result.search["complete_feasible_set"] is False


@pytest.mark.parametrize("problem", ["missing", "stale", "unsupported", "precision", "overflow", "parts", "unknown_mode", "unselected"])
def test_incomparable_or_stale_targets_do_not_become_zero_cost(problem):
    model = goals_case()
    data = model.model_dump(mode="json")
    if problem == "missing":
        data["quality_scenarios"][1]["assumptions"]["component_ms"].pop("REPORT")
    elif problem == "stale":
        data["requirements"][-1]["text"] += " New condition."
    elif problem == "unsupported":
        data["quality_scenarios"][1]["metric"] = "UNSUPPORTED"
    elif problem == "precision":
        data["quality_scenarios"][1]["assumptions"]["detection_ms"] = 0.0001
    elif problem == "overflow":
        data["quality_scenarios"][1]["assumptions"]["detection_ms"] = 1e100
    elif problem == "parts":
        data["quality_scenarios"][1]["scenario"]["environment"] = None
    elif problem == "unknown_mode":
        data["interactions"][0]["mode"] = "UNKNOWN"
    else:
        for record in data["quality_scenarios"]:
            record["use_for_ranking"] = False
    changed = Architecture.model_validate(data)
    with pytest.raises(QualityGoalsUnavailable):
        analyze(changed, Preferences(), ranking="QUALITY_TARGETS")
    assert analyze(changed, Preferences()).feasible


def test_legacy_rankings_and_unselected_scenarios_preserve_results():
    model = goals_case()
    data = model.model_dump(mode="json")
    data["quality_scenarios"] = []
    without = Architecture.model_validate(data)
    for ranking in ("WEIGHTED", "SYNC_FIRST", "CHARACTERISTIC_FIRST"):
        assert analyze(model, Preferences(), ranking=ranking) == analyze(without, Preferences(), ranking=ranking)
    with pytest.raises(ValueError, match="Chọn riêng"):
        analyze(model, Preferences(), ranking="QUALITY_TARGETS", conservative=True)


def test_timeout_keeps_feasible_seed_without_an_optimality_or_infeasibility_claim():
    result = analyze(goals_case(size=12), Preferences(), ranking="QUALITY_TARGETS", time_limit_seconds=1e-8)
    assert result.feasible and result.search["status"] == "FEASIBLE"
    assert not result.search["optimality_proven"] and result.search["primary_status"] == "NOT_RUN"
    assert result.enumerated is None


def test_tight_soft_targets_never_filter_hard_feasible_partitions():
    model = goals_case(threshold=1)
    result = analyze(model, Preferences(), ranking="QUALITY_TARGETS")
    assert len(result.feasible) == 37 and max(result.ranked[0].goal_excess_bp) > 0
    assert all(not rule.violated_by(group_index(candidate.groups)) for rule in hard_constraints(model) for candidate in result.feasible)


def test_hard_conflict_remains_infeasible_with_target_mode():
    model = goals_case()
    data = model.model_dump(mode="json")
    data["interactions"][1]["local_transaction"] = True
    data["keep_apart"].append({"left": "ROUTE", "right": "COMPLETE", "basis": "Prepared conflicting isolation policy"})
    changed = Architecture.model_validate(data)
    exact = analyze(changed, Preferences(), ranking="QUALITY_TARGETS")
    bounded = analyze_cpsat(changed, Preferences(), ranking="QUALITY_TARGETS")
    assert not exact.feasible and exact.search["status"] == "INFEASIBLE"
    assert not bounded.feasible and bounded.search["status"] == "INFEASIBLE"


@pytest.mark.parametrize("threshold,expected", [(900, "P035"), (9000, "P011")])
def test_ui_three_candidates_render_target_drivers_and_persist_selected_view(tmp_path, monkeypatch, threshold, expected):
    from streamlit.testing.v1 import AppTest
    from eqcr import storage, studio_canvas
    monkeypatch.setattr(storage, "ARTIFACT_ROOT", tmp_path)
    rendered = []
    monkeypatch.setattr(studio_canvas, "render_board", lambda **kwargs: rendered.append(kwargs))
    model = goals_case(threshold)
    view = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    view.session_state.architecture = model
    view.session_state.studio_analyzed = True
    view.run()
    next(w for w in view.button if w.label == "Ưu tiên target dự đoán").click().run()
    assert not view.exception
    assert view.session_state.studio_ranking == "QUALITY_TARGETS"
    plans = rendered[-1]["plans"]
    assert len([p for p in plans if p["label"].startswith(("A ·", "B ·", "C ·"))]) == 3
    assert rendered[-1]["active_plan"] in {p["id"] for p in plans}
    assert all(p["target_goals"]["measurement_status"] == "NOT_MEASURED" for p in plans)
    assert all({g["source_id"] for g in p["target_goals"]["scenarios"]} == {"QLAT", "QREC"} for p in plans)
    # Selecting a different drawing must not discard the target trace or alter the recommendation.
    next(w for w in view.radio if w.label == "Phương án hiển thị trên sơ đồ").set_value("C").run()
    next(w for w in view.button if w.label.startswith("Chọn C")).click().run()
    assert not view.exception
    comparison = view.session_state.studio_last_review
    assert comparison["recommended_candidate"] == expected
    assert comparison["target_goal_policy"]["measurement_status"] == "NOT_MEASURED"
    saved = json.loads((tmp_path / "quantum-studio/reviews" / f"{comparison['id']}.json").read_text(encoding="utf-8"))
    restored = Architecture.model_validate(saved["architecture"])
    assert saved["ranking"] == "QUALITY_TARGETS" and saved["target_goal_policy"] == comparison["target_goal_policy"]
    assert saved["selected_candidate"] == rendered[-1]["active_plan"]
    assert analyze(restored, Preferences.model_validate(saved["preferences"]), ranking=saved["ranking"]).ranked[0].id == expected


def test_ui_missing_goal_selection_is_a_review_warning_and_not_infeasibility(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest
    from eqcr import storage, studio_canvas
    from eqcr.quantum_example import ticket_example
    monkeypatch.setattr(storage, "ARTIFACT_ROOT", tmp_path)
    monkeypatch.setattr(studio_canvas, "render_board", lambda **kwargs: None)
    view = AppTest.from_file(Path(__file__).parents[1] / "app.py", default_timeout=30)
    view.session_state.architecture = ticket_example()
    view.session_state.studio_analyzed = True
    view.run()
    next(w for w in view.button if w.label == "Ưu tiên target dự đoán").click().run()
    assert not view.exception and any("Chưa xếp theo target" in w.value for w in view.warning)
    assert not any("INFEASIBLE" in w.value for w in view.error)


@pytest.mark.parametrize("completion,expected", [("CALLER_RESPONSE", 260), ("BUSINESS_COMPLETION", 680)])
def test_async_goal_obeys_the_declared_response_completion_boundary(completion, expected):
    model, record = latency_case(mode="ASYNC")
    model, _ = review_scenario(model, record.model_copy(update={"completion": completion, "use_for_ranking": True}), allocate=False)
    goal = compile_goals(model)[0]
    for candidate in analyze(model, Preferences()).feasible:
        assert goal.value(group_index(candidate.groups)) / 1000 == expected
        assert predict_scenario(model, candidate, model.quality_scenarios[0])["predicted_upper_ms"] == expected


def test_scenario_reordering_does_not_change_the_target_choice_or_pareto_set():
    model = goals_case()
    data = model.model_dump(mode="json")
    data["quality_scenarios"].reverse()
    a = analyze(model, Preferences(), ranking="QUALITY_TARGETS")
    b = analyze(Architecture.model_validate(data), Preferences(), ranking="QUALITY_TARGETS")
    assert a.ranked[0].id == b.ranked[0].id and {c.id for c in a.frontier} == {c.id for c in b.frontier}


def test_aggregate_target_penalty_overflow_is_rejected_before_solver_build():
    from eqcr.studio_quality_goals import Goal, ensure_safe_sum
    goal = Goal("TEST", "SOURCE", 1, 0, (), 70_000_000_000_000, "PREPARED_FIXTURE", "PREPARED_FIXTURE", "TEST_ONLY")
    ensure_safe_sum([goal])
    with pytest.raises(QualityGoalsUnavailable, match="Tổng mức vượt"):
        ensure_safe_sum([goal, goal])


def test_decimal_bound_at_exact_target_has_the_same_status_in_profile_and_optimizer():
    model, record = latency_case(threshold=0.3)
    assumption = record.assumptions.model_copy(update={"component_ms": {"CREATE": 0.1, "ROUTE": 0.2}, "sync_round_trip_ms": 0.0})
    record = record.model_copy(update={"assumptions": assumption, "use_for_ranking": True})
    model, _ = review_scenario(model, record, allocate=False)
    candidate = analyze(model, Preferences(), ranking="QUALITY_TARGETS").ranked[0]
    profile = predict_scenario(model, candidate, record)
    assert candidate.goal_excess_bp == (0,)
    assert profile["target_comparison"] == "UPPER_BOUND_WITHIN_TARGET" and profile["predicted_upper_ms"] == 0.3


def test_nearly_matching_numeric_target_is_not_a_source_citation():
    model, record = latency_case(threshold=10000000)
    record = record.model_copy(update={"target_value": 10000000.001, "use_for_ranking": True})
    model, _ = review_scenario(model, record, allocate=False)
    profile = predict_scenario(model, analyze(model, Preferences()).ranked[0], record)
    assert profile["target_provenance"] == "UNKNOWN" and profile["predicted_upper_ms"] is None
    with pytest.raises(QualityGoalsUnavailable):
        compile_goals(model)


def test_numeric_form_rejects_nonfinite_underflow_and_lossy_decimal_storage():
    from eqcr.studio_scenario_ui import optional_number
    for value in ("1e-1000", "1e309", "1.0000000000000001", "NaN", "Infinity"):
        with pytest.raises(ValueError):
            optional_number(value)
    assert optional_number("0,3000") == 0.3 and optional_number("0") == 0
    assert optional_number("  ") is None
