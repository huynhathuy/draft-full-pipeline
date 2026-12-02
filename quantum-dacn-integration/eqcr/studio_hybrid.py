"""One candidate pool from the solver (exhaustive ≤8 components, CP-SAT 9–50) and the LLM.

The solver gives the search guarantee; the LLM adds named groupings with a rationale and, for
CP-SAT, groupings the bounded search may not have found. Every candidate is scored by the same
code (explain_candidate), so origin never changes a score. A grouping found by both is one row
marked BOTH; the LLM's rationale is attached to it.
"""

from __future__ import annotations

from dataclasses import dataclass

from .quantum_tradeoff import Analysis, Architecture, Candidate, Preferences, dominance_vector, ranking_key
from .studio_quantum_llm import analyze_proposals, effective_proposals, run_is_current

AXES = ("SYNC qua ranh giới", "Tách dữ liệu", "ASYNC giữ chung", "Characteristic rải nhiều nhóm", "Quantum trộn đặc tính")


def group_key(groups) -> tuple[tuple[str, ...], ...]:
    return tuple(sorted(tuple(sorted(group)) for group in groups))


@dataclass(frozen=True)
class HybridResult:
    analysis: Analysis
    origins: dict[str, dict]
    summary: dict


def combine(architecture: Architecture, preferences: Preferences, ranking: str, solver: Analysis,
            run: dict | None, reviews: dict | None = None) -> HybridResult:
    llm_rows, llm = {}, None
    if run and run_is_current(architecture, run):
        llm = analyze_proposals(architecture, run, preferences, ranking, reviews)
        llm_rows = {row["id"]: row for row in effective_proposals(architecture, run, reviews)}
    pool: dict[tuple, Candidate] = {}
    origins: dict[str, dict] = {}
    for candidate in solver.feasible:
        key = group_key(candidate.groups)
        pool.setdefault(key, candidate)
        origins.setdefault(pool[key].id, {"origin": "SOLVER", "llm_ids": []})
    agreements, llm_only = [], []
    for candidate in (llm.feasible if llm else ()):
        key = group_key(candidate.groups)
        payload = llm_rows.get(candidate.id, {}).get("payload", {})
        note = {"llm_id": candidate.id, "title": payload.get("title"), "rationale": payload.get("rationale"), "tradeoff": payload.get("tradeoff")}
        if key in pool:
            target = origins[pool[key].id]
            target.update(origin="BOTH", **{k: v for k, v in note.items() if k != "llm_id"})
            target["llm_ids"].append(candidate.id)
            agreements.append(candidate.id)
        else:
            pool[key] = candidate
            origins[candidate.id] = {"origin": "LLM", "llm_ids": [candidate.id], **{k: v for k, v in note.items() if k != "llm_id"}}
            llm_only.append(candidate.id)
    feasible = tuple(pool.values())
    vectors = {item.id: dominance_vector(item, ranking) for item in feasible}
    frontier = tuple(item for item in feasible if not any(
        vectors[other.id] != vectors[item.id] and all(a <= b for a, b in zip(vectors[other.id], vectors[item.id], strict=True))
        for other in feasible))
    ranked = tuple(sorted(frontier, key=lambda item: ranking_key(item, preferences, ranking)))
    solver_search = solver.search or {"backend": "EXHAUSTIVE", "complete_feasible_set": True, "frontier_scope": "GLOBAL",
                                      "status": "OPTIMAL" if solver.feasible else "INFEASIBLE", "optimality_proven": bool(solver.feasible)}
    complete = bool(solver_search.get("complete_feasible_set"))
    search = {
        "backend": f"HYBRID({solver_search.get('backend', 'SOLVER')}+LLM)" if llm else solver_search.get("backend", "SOLVER"),
        "status": solver_search.get("status"), "optimality_proven": solver_search.get("optimality_proven"),
        "complete_feasible_set": complete, "frontier_scope": "GLOBAL" if complete else "FOUND_POOL",
        "solver": solver_search, "llm": (llm.search if llm else {"status": "NOT_RUN"}),
        "measurement_status": "NOT_MEASURED",
    }
    leader = ranked[0] if ranked else None
    summary = {
        "solver_candidates": len(solver.feasible), "llm_proposed": len(run.get("proposals", [])) if llm else 0,
        "llm_valid": len(llm.feasible) if llm else 0, "agreements": agreements, "llm_only": llm_only,
        "llm_agrees_with_leader": bool(leader and origins.get(leader.id, {}).get("origin") == "BOTH"),
    }
    return HybridResult(Analysis(solver.enumerated, feasible, frontier, ranked, search), origins, summary)


def rows(result: HybridResult, preferences: Preferences, names: dict[str, str], limit: int = 8) -> list[dict]:
    """Table rows: the ranked frontier first, then LLM groupings that are not on it."""
    frontier_ids = {item.id for item in result.analysis.frontier}
    ordered = list(result.analysis.ranked) + [item for item in result.analysis.feasible
                                              if item.id not in frontier_ids and result.origins.get(item.id, {}).get("origin") != "SOLVER"]
    label = {"SOLVER": "Bộ giải", "LLM": "LLM", "BOTH": "Bộ giải + LLM"}
    out = []
    for item in ordered[:limit]:
        origin = result.origins.get(item.id, {"origin": "SOLVER"})
        out.append({
            "Phương án": item.id, "Nguồn": label[origin["origin"]],
            "Nhóm Quantum": " | ".join(", ".join(names.get(c, c) for c in group) for group in item.groups),
            "Điểm": item.score(preferences), "Pareto": "✓" if item.id in frontier_ids else "bị trội",
            **dict(zip(AXES, item.vector, strict=True)),
            "LLM giải thích": (origin.get("rationale") or "")[:240],
        })
    return out


AXIS_KEYS = ("sync_cross", "data_split", "async_shared", "characteristic_spread", "characteristic_mix")


def tied_with_leader(result: HybridResult) -> int:
    """How many ranked candidates have exactly the leader's cost vector (1 = the leader stands alone).

    When the vector is all zero the math has no signal (e.g. every mode UNKNOWN, no quality applied):
    the leader is then only the tie-break (fewer groups), not a finding."""
    ranked = result.analysis.ranked
    return sum(1 for item in ranked if item.vector == ranked[0].vector) if ranked else 0


def options(result: HybridResult, preferences: Preferences, names: dict[str, str], limit: int = 5, ranking: str = "SYNC_FIRST") -> list[dict]:
    """The candidate quanta returned to DACN, JSON-safe: the ranked frontier, then LLM-only groupings, then the
    best dominated feasible groupings, so the reviewer always gets alternatives even when the frontier has one."""
    frontier_ids = {item.id for item in result.analysis.frontier}
    ordered = list(result.analysis.ranked) + [item for item in result.analysis.feasible
                                              if item.id not in frontier_ids and result.origins.get(item.id, {}).get("origin") != "SOLVER"]
    seen = {item.id for item in ordered}
    ordered += sorted((item for item in result.analysis.feasible if item.id not in seen), key=lambda item: ranking_key(item, preferences, ranking))
    out = []
    for rank, item in enumerate(ordered[:limit], start=1):
        origin = result.origins.get(item.id, {"origin": "SOLVER"})
        out.append({
            "rank": rank, "id": str(item.id)[:80], "origin": origin["origin"], "pareto": item.id in frontier_ids,
            "groups": [[str(c)[:80] for c in group] for group in item.groups][:60],
            "group_names": [[str(names.get(c, c))[:120] for c in group] for group in item.groups][:60],
            "score": item.score(preferences), "vector": dict(zip(AXIS_KEYS, item.vector, strict=True)),
            "rationale": (origin.get("rationale") or "")[:400] or None,
            "tradeoff": (origin.get("tradeoff") or "")[:400] or None,
        })
    return out
