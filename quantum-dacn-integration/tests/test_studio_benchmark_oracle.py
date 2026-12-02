from copy import deepcopy
from collections import Counter

from eqcr.quantum_tradeoff import Architecture, Preferences, analyze
from eqcr.studio_benchmark_cases import FAMILIES, SIZES, generate_core_cases, generate_diagnostics
from eqcr.studio_benchmark_oracle import closure_infeasibility, evaluate, exact_oracle


def test_prepared_corpus_has_balanced_splits_and_feasible_non_gold_witnesses():
    cases = generate_core_cases()
    assert len(cases) == 36
    assert Counter(item["split"] for item in cases) == {"test": 24, "development": 6, "validation": 6}
    assert {item["size"] for item in cases} == set(SIZES)
    assert {item["family"] for item in cases} == set(FAMILIES)
    for case in cases:
        assert case["provenance"] == "PREPARED_FIXTURE"
        assert case["witness_purpose"] == "FEASIBILITY_ONLY_NOT_GOLD"
        assert evaluate(case["architecture"], case["witness_groups"])["feasible"]


def test_independent_exact_oracle_matches_application_for_small_case():
    case = next(item for item in generate_core_cases() if item["size"] == 6 and item["family"] == "F4_CHARACTERISTICS")
    exact = exact_oracle(case["architecture"])
    application = analyze(Architecture.model_validate(case["architecture"]), Preferences())
    assert exact["enumerated"] == 203
    assert exact["feasible_count"] == len(application.feasible)
    assert exact["minimum_score"] == min(item.score(Preferences()) for item in application.feasible)
    for candidate in application.feasible:
        independent = evaluate(case["architecture"], candidate.groups)
        assert independent["feasible"]
        assert tuple(independent["vector"]) == candidate.vector


def test_diagnostic_cases_have_contradictory_hard_closure():
    cases = generate_diagnostics()
    assert len(cases) == len(SIZES)
    for case in cases:
        assert not closure_infeasibility(case["architecture"])["feasible"]
        if case["size"] <= 8:
            assert exact_oracle(case["architecture"])["feasible_count"] == 0


def test_independent_checker_rejects_hard_violation_and_counts_unknown_as_no_known_cost():
    case = next(item for item in generate_core_cases() if item["size"] == 4 and item["family"] == "F6_UNKNOWN")
    architecture = case["architecture"]
    bad = evaluate(architecture, [["C01", "C03"], ["C02", "C04"]])
    assert not bad["feasible"]
    assert "KEEP_APART" in bad["issues"]
    good = evaluate(architecture, case["witness_groups"])
    assert good["feasible"]
    assert all(edge["mode"] == "UNKNOWN" for edge in architecture["interactions"] if edge.get("cases"))
    assert all(case_item["source_id"].startswith("FR-") for edge in architecture["interactions"] for case_item in edge.get("cases", []))


def test_mutating_a_source_edge_weight_changes_only_the_independent_sync_cost():
    case = next(item for item in generate_core_cases() if item["size"] == 6 and item["family"] == "F4_CHARACTERISTICS")
    before_architecture = deepcopy(case["architecture"])
    assignment = {item: index for index, group in enumerate(case["witness_groups"]) for item in group}
    changed = next(edge for edge in before_architecture["interactions"]
                   if edge["mode"] == "SYNC" and assignment[edge["source"]] != assignment[edge["target"]])
    before = evaluate(before_architecture, case["witness_groups"])
    changed["weight"] += 1
    after = evaluate(before_architecture, case["witness_groups"])
    assert after["vector"][0] == before["vector"][0] + 1
    assert after["vector"][1:] == before["vector"][1:]
