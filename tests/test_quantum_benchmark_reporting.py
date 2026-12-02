import json

from eqcr.ollama import OllamaError
from scripts.run_quantum_partition_benchmark import GpuTemperatureMonitor
from scripts.summarize_quantum_partition_benchmark import summarize


def test_summary_uses_case_level_exact_gap_and_keeps_failed_episode(tmp_path):
    manifest = {"benchmark_id": "quantum-v1", "split": "test", "created_at": "fixture"}
    exact = {"task_id": "QBM-F1-N04-exact-r01", "case_id": "QBM-F1-N04", "family": "F1_TOPOLOGY", "size": 4,
             "method": "INDEPENDENT_EXACT_ORACLE", "status": "OPTIMAL", "elapsed_seconds": 0.01,
             "oracle": {"minimum_score": 5, "pareto_vectors": [[0, 0, 0, 0, 0]]}}
    candidate = {"provenance": "LLM_PROPOSAL", "groups": [["C01", "C02"], ["C03", "C04"]],
                 "canonical_groups": [["C01", "C02"], ["C03", "C04"]], "hard_feasible_independent": True,
                 "independent_issues": [], "vector": [1, 0, 0, 0, 0], "score": 6, "citation_ids_exist": True}
    feasible = {"task_id": "QBM-F1-N04-llm1-r01", "case_id": "QBM-F1-N04", "family": "F1_TOPOLOGY", "size": 4,
                "method": "LLM_ONE_CALL", "status": "REVIEW_REQUIRED", "elapsed_seconds": 1,
                "schema_valid": True, "raw_candidate_count": 1, "independently_hard_feasible_candidate_count": 1,
                "unique_feasible_partition_count": 1, "duplicate_rate": 0, "feasible_episode": True,
                "three_unique_feasible": False, "tokens": 12, "candidates": [candidate]}
    failed = {"task_id": "QBM-F1-N04-llm1-r02", "case_id": "QBM-F1-N04", "family": "F1_TOPOLOGY", "size": 4,
              "method": "LLM_ONE_CALL", "status": "FAILED", "elapsed_seconds": 2, "schema_valid": False,
              "raw_candidate_count": 0, "independently_hard_feasible_candidate_count": 0,
              "unique_feasible_partition_count": 0, "feasible_episode": False, "three_unique_feasible": False,
              "candidates": []}
    (tmp_path / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "episodes.jsonl").write_text("\n".join(json.dumps(item) for item in (exact, feasible, failed)) + "\n", encoding="utf-8")

    result = summarize(tmp_path)

    assert result["episode_count"] == 3
    assert result["methods"]["llm1"]["requested_episodes"] == 2
    assert result["methods"]["llm1"]["failed_or_interrupted_episodes"] == 1
    assert result["methods"]["llm1"]["feasible_episode_rate"] == 0.5
    assert result["small_exact_objective_comparison"]["llm1"]["median_exact_objective_gap"] == 1
    assert result["semantic_accuracy"] == "NOT_MEASURED"


def test_large_cp_solver_certificate_is_separate_from_independent_exact_oracle(tmp_path):
    manifest = {"benchmark_id": "quantum-v1", "split": "test", "created_at": "fixture"}
    cp_candidate = {"hard_feasible_independent": True, "score": 23, "vector": [1, 2, 0, 2, 2],
                    "groups": [["C01"], ["C02"]]}
    llm_candidate = {"hard_feasible_independent": True, "score": 59, "vector": [5, 2, 0, 10, 6],
                     "groups": [["C01"], ["C02"]]}
    cp = {"task_id": "QBM-F5-N50-cp-r01-b1", "case_id": "QBM-F5-N50", "family": "F5_HARD_RULES", "size": 50,
          "method": "CP_SAT", "status": "OPTIMAL", "optimality_proven": True, "budget_seconds": 1,
          "best_candidate": cp_candidate}
    llm = {"task_id": "QBM-F5-N50-llm1-r01", "case_id": "QBM-F5-N50", "family": "F5_HARD_RULES", "size": 50,
           "method": "LLM_ONE_CALL", "status": "REVIEW_REQUIRED", "elapsed_seconds": 1,
           "schema_valid": True, "raw_candidate_count": 1, "independently_hard_feasible_candidate_count": 1,
           "unique_feasible_partition_count": 1, "feasible_episode": True, "three_unique_feasible": False,
           "tokens": 10, "candidates": [llm_candidate]}
    (tmp_path / "run-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (tmp_path / "episodes.jsonl").write_text("\n".join(json.dumps(item) for item in (cp, llm)) + "\n", encoding="utf-8")

    result = summarize(tmp_path)

    assert result["small_exact_objective_comparison"] == {}
    assert result["cp_certified_primary_objective_comparison"]["llm1"]["median_gap_to_cp_certified_primary_optimum"] == 36
    assert result["cp_certified_primary_objective_comparison"]["llm1"]["negative_gap_or_certificate_mismatch_count"] == 0
    assert result["semantic_accuracy"] == "NOT_MEASURED"


def test_temperature_gate_stops_the_next_prompt_at_the_configured_cap(tmp_path):
    monitor = GpuTemperatureMonitor(tmp_path, 82)
    monitor.samples.append({"temperature_c": 82})
    monitor.tripped.set()

    try:
        monitor.check_before_prompt()
    except OllamaError as exc:
        assert "82 C >= 82 C" in str(exc)
    else:
        raise AssertionError("The next prompt should be blocked after the thermal stop cap is reached.")
