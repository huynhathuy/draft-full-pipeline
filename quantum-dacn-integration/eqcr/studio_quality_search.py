"""Bounded CP-SAT target-goal search, with exact Python cost recomputation."""

from importlib.metadata import version
import math
import time

from ortools.sat.python import cp_model

from .quantum_tradeoff import Analysis, component_profiles, group_index, hard_constraints, ranking_key
from .studio_cpsat import (SEED, candidate_for_groups, compile_partition, hard_blocks, lexicographic,
                           pool_analysis, seed_partitions)
from .studio_quality_goals import POLICY, attach_goals, compile_goal_variables, compile_goals


def analyze_quality_targets(architecture, weights, *, conservative=False, time_limit_seconds=8.0):
    from .studio_evidence import ensure_current_evidence
    ensure_current_evidence(architecture)
    if conservative:
        raise ValueError("Chọn riêng ưu tiên target hoặc biên trên mode; chưa hỗ trợ ghép hai chính sách.")
    if not math.isfinite(time_limit_seconds) or not 0 < time_limit_seconds <= 60:
        raise ValueError("Thời hạn phải lớn hơn 0 và không quá 60 giây.")
    started = time.monotonic()
    deadline = started + time_limit_seconds
    goals = compile_goals(architecture)
    rules = hard_constraints(architecture)
    blocks, conflict = hard_blocks([item.id for item in architecture.components], rules)
    report = {"backend": "CP-SAT", "solver_version": version("ortools"), "seed": SEED, "workers": 1,
        "ranking": "QUALITY_TARGETS", "quality_policy": POLICY, "scenario_ids": [g.scenario_id for g in goals],
        "status": "INFEASIBLE" if conflict else "FEASIBLE", "primary_status": "NOT_RUN", "optimality_proven": False,
        "optimality_scope": "TARGET_MAX_EXCESS_THEN_SUM_THEN_WEIGHTED_AND_GROUP_COUNT; GLOBAL_PARETO_AND_ID_NOT_PROVEN",
        "frontier_scope": "FOUND_POOL", "frontier_dimensions": len(goals) + 5, "complete_feasible_set": False,
        "time_limit_seconds": time_limit_seconds, "conservative": False, "attempts": [],
        "cost_validation": "PYTHON_RECOMPUTED", "measurement_status": "NOT_MEASURED",
        "tie_policy": "GROUP_COUNT_THEN_FOUND_POOL_ID; GLOBAL_PARETO_NOT_ENUMERATED"}
    if conflict:
        report.update(infeasibility_proof="MUST_LINK_CLOSURE_CONFLICTS_WITH_KEEP_APART", elapsed_seconds=time.monotonic() - started)
        return Analysis(None, (), (), (), report)
    profiles = component_profiles(architecture)
    candidates = {}
    for groups in seed_partitions(architecture, blocks, rules):
        item = attach_goals(candidate_for_groups(architecture, groups, profiles, rules), goals)
        candidates[item.id] = item
    hint = min(candidates.values(), key=lambda item: ranking_key(item, weights, "QUALITY_TARGETS"))
    compiled = compile_partition(architecture, weights)
    penalties, maximum, total = compile_goal_variables(compiled, goals)
    design = lexicographic([(compiled.weighted, compiled.weighted_bound), (compiled.group_count, len(blocks))])

    def solve(model, name, expression, budget):
        nonlocal hint
        model.minimize(expression)
        model.clear_hints()
        labels, assignment = {}, group_index(hint.groups)
        for block, variable in zip(blocks, compiled.groups, strict=True):
            model.add_hint(variable, labels.setdefault(assignment[block[0]], len(labels)))
        if problem := model.validate():
            raise ValueError(f"Target CP-SAT model invalid: {problem}")
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = budget
        solver.parameters.num_search_workers = 1
        solver.parameters.random_seed = SEED
        solver.parameters.absolute_gap_limit = 0
        solver.parameters.relative_gap_limit = 0
        status = solver.solve(model)
        attempt = {"objective": name, "solver_status": solver.status_name(status), "wall_seconds": solver.wall_time,
                   "branches": solver.num_branches, "best_bound_numeric": solver.best_objective_bound if math.isfinite(solver.best_objective_bound) else None}
        report["attempts"].append(attempt)
        if status in {cp_model.INFEASIBLE, cp_model.MODEL_INVALID}:
            raise ValueError("Target solver rejected a model with a validated feasible seed.")
        if status not in {cp_model.OPTIMAL, cp_model.FEASIBLE}:
            return status, None
        item = attach_goals(candidate_for_groups(architecture, compiled.partition(solver.value), profiles, rules), goals)
        if item.vector != tuple(solver.value(axis) for axis in compiled.axes) or item.goal_excess_bp != tuple(solver.value(p) for p in penalties):
            raise ValueError("Target/five-axis CP-SAT costs differ from Python recomputation.")
        value = solver.value(expression)
        attempt.update(candidate_id=item.id, vector=item.vector, goal_excess_bp=item.goal_excess_bp, objective_value=value)
        candidates[item.id], hint = item, item
        return status, value

    # Sequential solves avoid a huge big-M scalar. Freeze a prefix only after an OPTIMAL proof.
    primary = compiled.model.clone()
    layers = [("TARGET_MAX_EXCESS", maximum), ("TARGET_SUM_EXCESS", total), ("DESIGN_TIE", design)]
    completed = 0
    for name, expression in layers:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        status, value = solve(primary, name, expression, remaining * .65)
        report["primary_status"] = cp_model.CpSolver().status_name(status)
        if status != cp_model.OPTIMAL:
            break
        primary.add(expression == value)
        completed += 1
    report["optimality_proven"] = completed == len(layers)
    if report["optimality_proven"]:
        report.update(status="OPTIMAL", primary_status="OPTIMAL")
    # Independent searches keep trade-offs outside the primary optimum available for A/B/C review.
    objectives = [("DESIGN_ONLY", design), *[(f"TARGET_{g.scenario_id}", p) for g, p in zip(goals, penalties)],
                  *[(f"AXIS_{index}", axis) for index, axis in enumerate(compiled.axes)]]
    for index, (name, expression) in enumerate(objectives):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        solve(compiled.model.clone(), name, expression, remaining / (len(objectives) - index))
    report.update(elapsed_seconds=time.monotonic() - started, candidate_count_lower_bound=len(candidates))
    return pool_analysis(candidates, "QUALITY_TARGETS", weights, report)
