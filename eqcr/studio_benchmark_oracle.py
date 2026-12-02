"""Independent checker and exact small-case oracle for benchmark JSON inputs.

This module intentionally does not import Studio cost, constraint, partition,
or optimizer helpers. It consumes only a serialized architecture dictionary.
"""

from __future__ import annotations

from collections.abc import Iterator


WEIGHTS = (3, 6, 1, 2, 2)


def canonical(groups) -> tuple[tuple[str, ...], ...]:
    return tuple(sorted((tuple(sorted(group)) for group in groups), key=lambda group: group[0]))


def set_partitions(items: list[str]) -> Iterator[tuple[tuple[str, ...], ...]]:
    """Yield canonical set partitions by restricted-growth construction."""
    blocks: list[list[str]] = []

    def visit(position: int):
        if position == len(items):
            yield canonical(blocks)
            return
        value = items[position]
        for block in blocks:
            block.append(value)
            yield from visit(position + 1)
            block.pop()
        blocks.append([value])
        yield from visit(position + 1)
        blocks.pop()

    yield from visit(0)


def _profiles(architecture: dict) -> dict[str, set[str]]:
    profiles = {item["id"]: set(item.get("characteristics", [])) for item in architecture["components"]}
    requirements = architecture.get("requirements", [])
    by_id = {item["id"]: item for item in requirements}
    roots: dict[str, list[str]] = {}
    for requirement in requirements:
        root = requirement
        while root.get("duplicate_of"):
            root = by_id[root["duplicate_of"]]
        roots.setdefault(root["id"], []).append(requirement["id"])
    for requirement in requirements:
        if requirement.get("duplicate_of"):
            continue
        for allocation in requirement.get("quality_allocations", []):
            label = f"{allocation['characteristic']} · {requirement['id']}"
            for component in allocation["component_ids"]:
                profiles[component].add(label)
    return profiles


def evaluate(architecture: dict, groups) -> dict:
    groups = canonical(groups)
    expected = {item["id"] for item in architecture["components"]}
    found = [component for group in groups for component in group]
    if not groups or any(not group for group in groups) or set(found) != expected or len(found) != len(expected):
        return {"feasible": False, "issues": ["PARTITION_COVERAGE"], "vector": None, "score": None}
    assignment = {component: index for index, group in enumerate(groups) for component in group}
    issues = []
    for rule in architecture.get("keep_apart", []):
        if assignment[rule["left"]] == assignment[rule["right"]]:
            issues.append("KEEP_APART")
    for edge in architecture.get("interactions", []):
        if edge.get("local_transaction") and assignment[edge["source"]] != assignment[edge["target"]]:
            issues.append("LOCAL_TRANSACTION")
    for store in architecture.get("stores", []):
        if store.get("policy") == "KEEP_SHARED" and len(store["members"]) > 1:
            if len({assignment[item] for item in store["members"]}) != 1:
                issues.append("KEEP_SHARED")
    if issues:
        return {"feasible": False, "issues": sorted(set(issues)), "vector": None, "score": None}

    sync = sum(edge.get("weight", 1) for edge in architecture.get("interactions", [])
               if edge["mode"] == "SYNC" and assignment[edge["source"]] != assignment[edge["target"]])
    data = sum(store.get("weight", 1) * (len({assignment[item] for item in store["members"]}) - 1)
               for store in architecture.get("stores", []))
    async_internal = sum(edge.get("weight", 1) for edge in architecture.get("interactions", [])
                         if edge["mode"] == "ASYNC" and assignment[edge["source"]] == assignment[edge["target"]])
    profiles = _profiles(architecture)
    spread = sum(max(0, len({assignment[item] for item in expected if label in profiles[item]}) - 1)
                 for label in {label for labels in profiles.values() for label in labels})
    mixed = sum(max(0, len({label for component in group for label in profiles[component]}) - 1)
                for group in groups)
    vector = (sync, data, async_internal, spread, mixed)
    return {"feasible": True, "issues": [], "groups": groups, "vector": vector,
            "score": sum(a * b for a, b in zip(vector, WEIGHTS, strict=True))}


def exact_oracle(architecture: dict) -> dict:
    components = [item["id"] for item in architecture["components"]]
    if len(components) > 8:
        raise ValueError("Exact benchmark oracle is declared only for at most eight components.")
    feasible = []
    enumerated = 0
    for groups in set_partitions(components):
        enumerated += 1
        value = evaluate(architecture, groups)
        if value["feasible"]:
            feasible.append({"groups": groups, **value})
    if not feasible:
        return {"enumerated": enumerated, "feasible_count": 0, "minimum_score": None,
                "optimal_count": 0, "optimal_vectors": [], "pareto_vectors": [], "status": "INFEASIBLE"}
    minimum = min(item["score"] for item in feasible)
    optimal = [item for item in feasible if item["score"] == minimum]
    vectors = sorted({item["vector"] for item in feasible})
    pareto = [vector for vector in vectors if not any(other != vector and all(a <= b for a, b in zip(other, vector, strict=True)) for other in vectors)]
    return {"enumerated": enumerated, "feasible_count": len(feasible), "minimum_score": minimum,
            "optimal_count": len(optimal), "optimal_vectors": sorted({item["vector"] for item in optimal}),
            "pareto_vectors": pareto, "status": "OPTIMAL"}


def closure_infeasibility(architecture: dict) -> dict:
    """Check exact hard-rule satisfiability by must-link closure vs cannot-link."""
    ids = [item["id"] for item in architecture["components"]]
    parent = {item: item for item in ids}

    def root(item):
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    must_links = []
    for edge in architecture.get("interactions", []):
        if edge.get("local_transaction"):
            must_links.append((edge["source"], edge["target"]))
    for store in architecture.get("stores", []):
        if store.get("policy") == "KEEP_SHARED" and len(store.get("members", [])) > 1:
            must_links.extend((store["members"][0], member) for member in store["members"][1:])
    for left, right in must_links:
        parent[root(right)] = root(left)
    conflicts = [rule for rule in architecture.get("keep_apart", []) if root(rule["left"]) == root(rule["right"])]
    return {"feasible": not conflicts, "conflict_count": len(conflicts), "method": "INDEPENDENT_MUST_LINK_CLOSURE"}
