"""Optional conditional target goals; no empirical quality claim or hard-rule relaxation."""

from dataclasses import dataclass, replace
from decimal import Decimal

from .studio_scenarios import UNIT_MS, scenario_issues, scenario_parts, target_is_cited


POLICY = "STUDIO-CONDITIONAL-TARGET-GOALS@1"
TICKS_PER_MS = 1000
BASIS_POINTS = 10000
SAFE_INTEGER = 2**60


class QualityGoalsUnavailable(ValueError):
    pass


def ticks(value, label, multiplier=1):
    if value is None:
        raise QualityGoalsUnavailable(f"Chưa có bound/target cho {label}.")
    exact = Decimal(str(value)) * multiplier * TICKS_PER_MS
    if not exact.is_finite() or exact < 0 or exact != exact.to_integral_value() or exact > SAFE_INTEGER:
        raise QualityGoalsUnavailable(f"{label} cần số hữu hạn không âm, biểu diễn chính xác đến 0,001 ms và trong miền integer an toàn.")
    return int(exact)


@dataclass(frozen=True)
class Goal:
    scenario_id: str
    source_id: str
    target: int
    constant: int
    terms: tuple[tuple[str, str, str, int], ...]
    bound: int
    assumption_provenance: str
    review_provenance: str
    review_actor: str

    def value(self, assignment):
        return self.constant + sum(coefficient * int((assignment[left] == assignment[right]) == (mode == "SAME"))
                                   for mode, left, right, coefficient in self.terms)

    def excess(self, total):
        numerator = max(0, total - self.target) * BASIS_POINTS
        return (numerator + self.target - 1) // self.target

    @property
    def excess_bound(self):
        return self.excess(self.bound)


def compile_goals(architecture) -> tuple[Goal, ...]:
    from .studio_uncertainty import possible_modes

    records = [record for record in architecture.quality_scenarios if record.use_for_ranking]
    if not records:
        raise QualityGoalsUnavailable("Chưa có scenario được reviewer chọn đưa target vào xếp hạng.")
    goals = []
    edges = {(edge.source, edge.target): edge for edge in architecture.interactions}
    for record in records:
        issues = scenario_issues(architecture, record)
        if issues or not all(part["value"] for part in scenario_parts(record).values()) or not target_is_cited(record):
            raise QualityGoalsUnavailable(f"{record.scenario.id}: scenario/target chưa đủ căn cứ hoặc đã cũ. {' '.join(issues)}")
        target = ticks(record.target_value, record.scenario.id, UNIT_MS[record.target_unit])
        if target <= 0:
            raise QualityGoalsUnavailable("Target phải lớn hơn 0.")
        assumption = record.assumptions
        terms = []
        if record.metric == "RECOVERY_TIME":
            constant = ticks(assumption.detection_ms, "phát hiện lỗi")
            anchor = record.component_path[0]
            # Every feasible co-location must remain comparable, not just candidates with favorable missing data.
            for component in architecture.components:
                terms.append(("SAME", anchor, component.id, ticks(assumption.component_ms.get(component.id), component.id)))
        elif record.metric == "RESPONSE_LATENCY":
            constant = ticks(assumption.component_ms.get(record.component_path[0]), record.component_path[0])
            for left, right in zip(record.component_path, record.component_path[1:]):
                edge = edges.get((left, right))
                modes = possible_modes(architecture, edge) if edge is not None else set()
                if len(modes) != 1:
                    raise QualityGoalsUnavailable(f"{record.scenario.id}: {left} → {right} thiếu cạnh hoặc còn nhiều giả thuyết mode.")
                mode = next(iter(modes))
                if mode == "ASYNC":
                    if record.completion == "CALLER_RESPONSE":
                        constant += ticks(assumption.async_enqueue_ms, f"enqueue {left} → {right}")
                        break
                    constant += ticks(assumption.async_delivery_ms, f"delivery {left} → {right}")
                else:
                    terms.append(("DIFFERENT", left, right, ticks(assumption.sync_round_trip_ms, f"RTT {left} → {right}")))
                constant += ticks(assumption.component_ms.get(right), right)
        else:
            raise QualityGoalsUnavailable(f"{record.scenario.id}: chưa có mô hình target cho metric {record.metric}.")
        bound = constant + sum(term[-1] for term in terms)
        if bound * BASIS_POINTS + target > SAFE_INTEGER:
            raise QualityGoalsUnavailable(f"{record.scenario.id}: bound vượt miền integer an toàn; không tự làm tròn.")
        goals.append(Goal(record.scenario.id, record.scenario.source_ref.source_id, target, constant, tuple(terms), bound,
                          record.assumptions.provenance, record.decision_provenance, record.actor))
    ensure_safe_sum(goals)
    return tuple(goals)


def ensure_safe_sum(goals):
    if sum(goal.excess_bound for goal in goals) > SAFE_INTEGER:
        raise QualityGoalsUnavailable("Tổng mức vượt target nằm ngoài miền integer an toàn; không tự làm tròn hoặc giảm mục tiêu.")


def attach_goals(candidate, goals):
    from .quantum_tradeoff import group_index
    assignment = group_index(candidate.groups)
    return replace(candidate, goal_excess_bp=tuple(goal.excess(goal.value(assignment)) for goal in goals))


def goal_report(candidate, goals):
    from .quantum_tradeoff import group_index
    assignment = group_index(candidate.groups)
    return {"policy": POLICY, "status": "CONDITIONAL_PREDICTION_NOT_MEASUREMENT", "provenance": "DETERMINISTIC_TRANSFORMATION",
            "policy_provenance": "ARCHITECTURAL_POLICY", "target_relation": "<=",
            "measurement_status": "NOT_MEASURED", "basis_points_per_unit_ratio": BASIS_POINTS,
            "scenarios": [{"scenario_id": goal.scenario_id, "source_id": goal.source_id,
                           "bound_ms": goal.value(assignment) / TICKS_PER_MS, "target_ms": goal.target / TICKS_PER_MS,
                           "assumption_provenance": goal.assumption_provenance, "review_provenance": goal.review_provenance,
                           "review_actor": goal.review_actor,
                           "positive_excess_basis_points": goal.excess(goal.value(assignment))} for goal in goals]}


def compile_goal_variables(compiled, goals):
    ensure_safe_sum(goals)
    model = compiled.model
    penalties = []
    for index, goal in enumerate(goals):
        total = model.new_int_var(0, goal.bound, f"target_bound_{index}")
        terms = [coefficient * (compiled.same(left, right) if mode == "SAME" else 1 - compiled.same(left, right))
                 for mode, left, right, coefficient in goal.terms]
        model.add(total == goal.constant + sum(terms))
        excess = model.new_int_var(0, max(0, goal.bound - goal.target), f"target_excess_{index}")
        model.add_max_equality(excess, [0, total - goal.target])
        penalty = model.new_int_var(0, goal.excess_bound, f"target_excess_bp_{index}")
        model.add_division_equality(penalty, excess * BASIS_POINTS + goal.target - 1, goal.target)
        penalties.append(penalty)
    maximum = model.new_int_var(0, max(goal.excess_bound for goal in goals), "target_maximum_excess_bp")
    model.add_max_equality(maximum, penalties)
    return penalties, maximum, sum(penalties)
