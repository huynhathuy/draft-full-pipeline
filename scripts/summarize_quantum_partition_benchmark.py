"""Summarize a saved quantum-v1 run without dropping failures or duplicates."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import statistics
import sys
from collections import defaultdict


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def method_key(episode: dict) -> str:
    match = re.search(r"-(exact|seed|cp|llm1|llm5)-r\d+", episode["task_id"])
    if not match:
        return episode.get("method", "UNKNOWN")
    method = match.group(1)
    if method == "cp":
        budget = episode.get("budget_seconds")
        return f"cp@{budget:g}s" if isinstance(budget, (int, float)) else "cp"
    return method


def summarize(folder: Path) -> dict:
    manifest = json.loads((folder / "run-manifest.json").read_text(encoding="utf-8"))
    episodes = read_jsonl(folder / "episodes.jsonl") if (folder / "episodes.jsonl").exists() else []
    cancellations_path = folder / "cancelled-tasks.jsonl"
    if cancellations_path.exists():
        episodes.extend(read_jsonl(cancellations_path))
    exact_by_case = {item["case_id"]: item.get("oracle", {}) for item in episodes if method_key(item) == "exact"}
    cp_certified_optima = {}
    for episode in episodes:
        candidate = episode.get("best_candidate")
        if method_key(episode).startswith("cp@") and episode.get("optimality_proven") is True \
                and isinstance(candidate, dict) and candidate.get("hard_feasible_independent"):
            current = cp_certified_optima.get(episode["case_id"])
            score = candidate["score"]
            cp_certified_optima[episode["case_id"]] = min(score, current) if current is not None else score
    cases = defaultdict(lambda: defaultdict(list))
    for episode in episodes:
        cases[episode["case_id"]][method_key(episode)].append(episode)

    methods = defaultdict(list)
    for episode in episodes:
        methods[method_key(episode)].append(episode)
    method_summary = {}
    for method, rows in sorted(methods.items()):
        failures = sum(item["status"] not in {"REVIEW_REQUIRED", "OPTIMAL", "FEASIBLE", "UNKNOWN", "INFEASIBLE", "NO_SEED"} for item in rows)
        runtimes = [item.get("elapsed_seconds") for item in rows if isinstance(item.get("elapsed_seconds"), (int, float))]
        method_summary[method] = {"requested_episodes": len(rows), "failed_or_interrupted_episodes": failures,
            "median_method_elapsed_seconds": median(runtimes),
            "schema_valid_episodes": sum(item.get("schema_valid") is True for item in rows),
            "api_or_solver_status_counts": dict(sorted(__import__("collections").Counter(item.get("status", "MISSING") for item in rows).items()))}
        if method.startswith("llm"):
            raw_count = sum(item.get("raw_candidate_count", 0) for item in rows)
            feasible_count = sum(item.get("independently_hard_feasible_candidate_count", 0) for item in rows)
            unique_count = sum(item.get("unique_feasible_partition_count", 0) for item in rows)
            method_summary[method].update({
                "feasible_episode_count": sum(item.get("feasible_episode") is True for item in rows),
                "feasible_episode_rate": (sum(item.get("feasible_episode") is True for item in rows) / len(rows)) if rows else None,
                "raw_candidate_count": raw_count,
                "independently_hard_feasible_raw_candidate_count": feasible_count,
                "raw_hard_feasibility_rate": feasible_count / raw_count if raw_count else None,
                "unique_feasible_partition_yield": unique_count,
                "episodes_with_three_unique": sum(item.get("three_unique_feasible") is True for item in rows),
                "duplicate_rate_over_feasible_raw_candidates": (feasible_count - unique_count) / feasible_count if feasible_count else None,
                "total_output_tokens": sum(item.get("tokens", item.get("eval_count", 0)) or 0 for item in rows),
                "total_model_calls": sum(item.get("stage_count", 1 if item.get("status") == "REVIEW_REQUIRED" else 0) or 0 for item in rows),
                "citation_reference_valid_candidates": sum(item.get("citation_ids_exist") is True for ep in rows for item in ep.get("candidates", [])),
                "raw_candidate_citations_are_not_semantic_validation": True,
            })
        elif method == "cp":
            method_summary[method].update({
                "optimal_primary_count": sum(item.get("optimality_proven") is True for item in rows),
                "independent_candidate_hard_violations": sum(item.get("candidate_hard_violations", 0) for item in rows),
                "candidate_count_lower_bound_sum": sum(item.get("candidate_count_lower_bound", 0) or 0 for item in rows),
            })

    exact_gaps_by_case = defaultdict(dict)
    cp_certified_gaps_by_case = defaultdict(dict)
    pareto = defaultdict(lambda: {"oracle": set(), "llm1": set(), "llm5": set()})
    case_rows = []
    for case_id, by_method in sorted(cases.items()):
        oracle = exact_by_case.get(case_id)
        all_valid_scores = []
        for method, episodes_for_method in by_method.items():
            for episode in episodes_for_method:
                for key in ("best_candidate", "best_seed"):
                    candidate = episode.get(key)
                    if isinstance(candidate, dict) and candidate.get("hard_feasible_independent") and isinstance(candidate.get("score"), int):
                        all_valid_scores.append((method, candidate))
                for candidate in episode.get("candidates", []):
                    if candidate.get("hard_feasible_independent") and isinstance(candidate.get("score"), int):
                        all_valid_scores.append((method, candidate))
        if oracle and oracle.get("minimum_score") is not None:
            pareto[case_id]["oracle"].update(tuple(vector) for vector in oracle.get("pareto_vectors", []))
        cp_reference = cp_certified_optima.get(case_id)
        for method, candidate in all_valid_scores:
            score = candidate["score"]
            if oracle and oracle.get("minimum_score") is not None:
                previous = exact_gaps_by_case[method].get(case_id)
                exact_gaps_by_case[method][case_id] = min(score - oracle["minimum_score"], previous) if previous is not None else score - oracle["minimum_score"]
            elif cp_reference is not None:
                previous = cp_certified_gaps_by_case[method].get(case_id)
                cp_certified_gaps_by_case[method][case_id] = min(score - cp_reference, previous) if previous is not None else score - cp_reference
            if method in {"llm1", "llm5"}:
                pareto[case_id][method].add(tuple(candidate["vector"]))
        if oracle and oracle.get("minimum_score") is not None:
            for method, episodes_for_method in by_method.items():
                scores = []
                for episode in episodes_for_method:
                    for key in ("best_candidate", "best_seed"):
                        candidate = episode.get(key)
                        if isinstance(candidate, dict) and candidate.get("hard_feasible_independent"):
                            scores.append(candidate["score"])
                    scores.extend(candidate["score"] for candidate in episode.get("candidates", []) if candidate.get("hard_feasible_independent") and isinstance(candidate.get("score"), int))
                if scores:
                    case_rows.append({"case_id": case_id, "family": episodes_for_method[0]["family"], "size": episodes_for_method[0]["size"],
                                      "method": method, "episodes": len(episodes_for_method), "best_observed_score": min(scores),
                                      "oracle_optimum": oracle["minimum_score"], "exact_gap": min(scores) - oracle["minimum_score"],
                                      "oracle_status": "GLOBAL_EXACT"})
        elif cp_reference is not None:
            for method, episodes_for_method in by_method.items():
                scores = [candidate["score"] for candidate_method, candidate in all_valid_scores if candidate_method == method]
                if scores:
                    case_rows.append({"case_id": case_id, "family": episodes_for_method[0]["family"], "size": episodes_for_method[0]["size"],
                                      "method": method, "episodes": len(episodes_for_method), "best_observed_score": min(scores),
                                      "oracle_optimum": None, "exact_gap": None, "cp_primary_optimum": cp_reference,
                                      "gap_to_cp_primary_optimum": min(scores) - cp_reference,
                                      "best_known_score": None, "best_known_deviation": None,
                                      "oracle_status": "CP_SAT_PRIMARY_OPTIMAL_CERTIFICATE"})
        elif all_valid_scores:
            bks = min(candidate["score"] for _, candidate in all_valid_scores)
            for method, episodes_for_method in by_method.items():
                scores = [candidate["score"] for candidate_method, candidate in all_valid_scores if candidate_method == method]
                if scores:
                    case_rows.append({"case_id": case_id, "family": episodes_for_method[0]["family"], "size": episodes_for_method[0]["size"],
                                      "method": method, "episodes": len(episodes_for_method), "best_observed_score": min(scores),
                                      "oracle_optimum": None, "exact_gap": None, "best_known_score": bks,
                                      "best_known_deviation": min(scores) - bks, "oracle_status": "BEST_KNOWN_POOL_NOT_OPTIMAL"})

    exact_summary = {}
    for method, case_gaps in sorted(exact_gaps_by_case.items()):
        gaps = list(case_gaps.values())
        exact_summary[method] = {"case_count": len(gaps), "median_exact_objective_gap": median(gaps),
                                 "exact_objective_hit_count": sum(value == 0 for value in gaps),
                                 "negative_gap_or_oracle_mismatch_count": sum(value < 0 for value in gaps)}
    cp_certified_summary = {}
    for method, case_gaps in sorted(cp_certified_gaps_by_case.items()):
        gaps = list(case_gaps.values())
        cp_certified_summary[method] = {"case_count": len(gaps), "median_gap_to_cp_certified_primary_optimum": median(gaps),
                                       "certificate_hits": sum(value == 0 for value in gaps),
                                       "negative_gap_or_certificate_mismatch_count": sum(value < 0 for value in gaps)}
    pareto_rows = []
    for case_id, values in pareto.items():
        if values["oracle"]:
            for method in ("llm1", "llm5"):
                covered = len(values["oracle"] & values[method])
                pareto_rows.append({"case_id": case_id, "method": method, "oracle_pareto_vector_count": len(values["oracle"]),
                                    "llm_pool_distinct_cost_vectors": len(values[method]),
                                    "llm_full_pool_pareto_cost_coverage": covered / len(values["oracle"])})

    fallback_completion = "STOPPED_BY_GPU_THERMAL_CAP" if manifest.get("gpu_telemetry", {}).get("threshold_tripped") else "COMPLETED"
    summary = {"run_manifest": manifest, "run_completion_status": manifest.get("completion_status", fallback_completion),
               "episode_count": len(episodes), "methods": method_summary,
               "small_exact_objective_comparison": exact_summary,
               "cp_certified_primary_objective_comparison": cp_certified_summary,
               "small_case_llm_pareto_coverage": pareto_rows,
               "semantic_reference_labels": "NONE", "semantic_accuracy": "NOT_MEASURED",
               "citation_id_existence_is_semantic_correctness": False,
               "failures_retained_in_episode_denominators": True,
               "large_case_deviation_scope": "BEST_KNOWN_POOL_NOT_OPTIMAL"}
    (folder / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with (folder / "per-case-scores.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = ["case_id", "family", "size", "method", "episodes", "best_observed_score", "oracle_optimum", "exact_gap",
                  "cp_primary_optimum", "gap_to_cp_primary_optimum", "best_known_score", "best_known_deviation", "oracle_status"]
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(case_rows)
    (folder / "summary.md").write_text(render_markdown(summary), encoding="utf-8")
    return summary


def render_markdown(summary: dict) -> str:
    lines = [f"# Quantum benchmark {summary['run_manifest']['split']} results", "",
             f"Run: `{summary['run_manifest'].get('created_at', 'resumed')}`; episodes/tasks: {summary['episode_count']}; status: `{summary['run_completion_status']}`.",
             "", "All case inputs are `PREPARED_FIXTURE`. There are no independent semantic reference labels; semantic accuracy is `NOT_MEASURED`.",
             "", "## Methods", "", "| Method | Episodes | Failures | Median seconds | Extra measurements |", "|---|---:|---:|---:|---|"]
    for method, values in summary["methods"].items():
        extra = []
        if method.startswith("llm"):
            extra = [f"feasible episodes {values['feasible_episode_count']}/{values['requested_episodes']}",
                     f"raw candidates {values['independently_hard_feasible_raw_candidate_count']}/{values['raw_candidate_count']} hard feasible",
                     f"unique yield {values['unique_feasible_partition_yield']}",
                     f"3-unique episodes {values['episodes_with_three_unique']}", f"calls {values['total_model_calls']}", f"output tokens {values['total_output_tokens']}"]
        elif method == "cp":
            extra = [f"primary optimal certificates {values['optimal_primary_count']}",
                     f"independent hard violations {values['independent_candidate_hard_violations']}"]
        lines.append(f"| {method} | {values['requested_episodes']} | {values['failed_or_interrupted_episodes']} | {values['median_method_elapsed_seconds']} | {'; '.join(extra)} |")
    lines.extend(["", "## Exact small-case score gaps", "", "For each case, the best independently feasible score in the method pool is compared with the independent exact oracle. This is objective gap, not semantic accuracy.", "", "| Method | Cases | Median gap | Exact objective hits |", "|---|---:|---:|---:|"])
    for method, values in summary["small_exact_objective_comparison"].items():
        lines.append(f"| {method} | {values['case_count']} | {values['median_exact_objective_gap']} | {values['exact_objective_hit_count']} |")
    if summary["cp_certified_primary_objective_comparison"]:
        lines.extend(["", "## Large-case CP-SAT primary-objective certificates", "",
                      "These gaps use CP-SAT's `OPTIMAL` status for the declared primary weighted objective. They are solver certificates, not independent enumeration.",
                      "", "| Method | Cases | Median gap to certified objective | Certificate hits |", "|---|---:|---:|---:|"])
        for method, values in summary["cp_certified_primary_objective_comparison"].items():
            lines.append(f"| {method} | {values['case_count']} | {values['median_gap_to_cp_certified_primary_optimum']} | {values['certificate_hits']} |")
    lines.extend(["", "## Files", "", "- `run-manifest.json`: frozen setup, hardware/model metadata, corpus hashes.",
                  "- `episodes.jsonl`: all requested episodes including errors and empty outputs.",
                  "- `cancelled-tasks.jsonl`: tasks stopped before a request (if the GPU cap was reached).",
                  "- `raw/`: L1 requests/responses and resumable per-episode state.",
                  "- `per-case-scores.csv`: exact gaps for small cases; best-known pool deviation for large cases.",
                  "- `summary.json`: machine-readable aggregate.", ""])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Aggregate a quantum-v1 run without removing failures.")
    parser.add_argument("run_folder", type=Path)
    args = parser.parse_args()
    summary = summarize(args.run_folder.resolve())
    print(json.dumps({"summary": str(args.run_folder.resolve() / "summary.json"), "episodes": summary["episode_count"],
                      "methods": list(summary["methods"]), "semantic_accuracy": summary["semantic_accuracy"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
