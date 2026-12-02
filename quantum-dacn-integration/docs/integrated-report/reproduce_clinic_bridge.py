"""Offline illustration for the report; prepared fixtures, no LLM or human labels.

This is a research harness, not an application importer. It reads the pinned
DACN clinic gold package and evaluates explicitly prepared bridge policies.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from eqcr.quantum_tradeoff import Architecture, Preferences, analyze, ranking_key
from eqcr.studio_uncertainty import score_bounds

UPSTREAM_SHA = "06c7a24836fb2d2fbb7872d019aa5038ae761e31"


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run(dacn: Path, output: Path):
    revision = subprocess.check_output(
        ["git", "-C", str(dacn), "rev-parse", "HEAD"], text=True
    ).strip()
    if revision != UPSTREAM_SHA:
        raise ValueError(f"Use DACN snapshot {UPSTREAM_SHA}; found {revision}")
    names = [
        "input.json", "answers.json", "gold/2-workflows.json",
        "gold/3-components.json", "gold/4-mapping.json",
        "gold/5-interactions.json", "gold/6-characteristics.json",
    ]
    files = {name: dacn / "cases" / "clinic" / name for name in names}
    source = load(files["input.json"])
    operations = load(files["gold/2-workflows.json"])["analysis"]["operations"]
    components = load(files["gold/3-components.json"])["output"]["components"]
    relationships = load(files["gold/5-interactions.json"])["output"]["relationships"]
    characteristics = load(files["gold/6-characteristics.json"])["output"]["characteristics"]
    coverage = load(files["gold/4-mapping.json"])["output"]["coverage"]
    assignments = {
        operation["id"]: [
            c["id"] for c in components if operation["id"] in c["operationIds"]
        ] for operation in operations
    }
    assert len(operations) == 4 and all(len(owners) == 1 for owners in assignments.values())
    assert {c["id"] for c in components} == {"C1", "C2", "C3"}
    requirements = []
    for field, kind in [
        ("functional_requirements", "FR"),
        ("non_functional_requirements", "NFR"),
        ("constraints", "UNSPECIFIED"),
    ]:
        for item in source[field]:
            record = {"id": item["id"], "text": item["text"], "kind": kind}
            # Explicit experimental policy. Not automatically approved upstream.
            if item["id"] in {"R3", "R4"}:
                iso = "Performance efficiency" if item["id"] == "R3" else "Security"
                ch = next(c for c in characteristics if c["id"] == ("CH2" if item["id"] == "R3" else "CH3"))
                assert set(ch["componentIds"]) == {"C1", "C3"}
                record["component_ids"] = ["C1", "C3"]
                record["quality_allocations"] = [{
                    "characteristic": iso, "component_ids": ["C1", "C3"],
                    "source_quote": item["text"],
                }]
            requirements.append(record)
    by_rel = {r["id"]: r for r in relationships}
    assert not by_rel["REL3"]["sourceRequirementIds"]
    edges = []
    for rel_id, weight in [("REL1", 1), ("REL2", 2)]:
        rel = by_rel[rel_id]
        edges.append({
            "source": rel["from"], "target": rel["to"], "mode": "UNKNOWN",
            "weight": weight,
            "basis": f"{rel_id}: upstream inferred dependency; mode and weight are prepared experiment inputs.",
        })
    preview = {
        "input_origin": "PREPARED_FIXTURE",
        "components": [{"id": c["id"], "name": c["name"]} for c in components],
        "requirements": requirements, "interactions": edges,
    }
    before = deepcopy(preview)
    before["interactions"][0]["mode"] = "SYNC"
    before["interactions"][1]["mode"] = "ASYNC"
    before["keep_apart"] = [{
        "left": "C1", "right": "C3",
        "basis": "PF-ISOLATION-01: prepared isolation policy, not entailed by clinic requirements.",
    }]
    after = deepcopy(before)
    after["interactions"][1]["mode"] = "SYNC"
    weights = Preferences()
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, data in [("preview_unknown", preview), ("prepared_before", before), ("prepared_after", after)]:
        architecture = Architecture.model_validate(data)
        analysis = analyze(architecture, weights)
        candidates = sorted(analysis.feasible, key=lambda c: ranking_key(c, weights, "WEIGHTED"))
        result = {
            "input_provenance": "PREPARED_FIXTURE",
            "output_provenance": "DETERMINISTIC_TRANSFORMATION",
            "measurement_status": "NOT_MEASURED", "enumerated": analysis.enumerated,
            "feasible_count": len(analysis.feasible), "frontier_count": len(analysis.frontier),
            "candidates": [],
        }
        for c in candidates:
            bounds = score_bounds(architecture, c, weights)
            result["candidates"].append({
                "id": c.id, "groups": c.groups, "vector": c.vector,
                "score": c.score(weights), "bounds": {"lower": bounds.lower, "upper": bounds.upper},
            })
        results[name] = result
        write(output / f"{name}-input.json", data)
        write(output / f"{name}-result.json", result)
    assert results["preview_unknown"]["enumerated"] == 5
    assert results["preview_unknown"]["feasible_count"] == 5
    assert sorted(c["score"] for c in results["prepared_before"]["candidates"]) == [8, 11, 13]
    assert sorted(c["score"] for c in results["prepared_after"]["candidates"]) == [11, 14, 17]
    assert results["prepared_before"]["candidates"][0]["groups"] != results["prepared_after"]["candidates"][0]["groups"]
    sidecar = {
        "warning": "No human review or fresh LLM inference took place. These are prepared what-if inputs.",
        "excluded_unresolved_relationships": [by_rel["REL3"]],
        "unmapped_quality_or_constraint_records": [c for c in characteristics if c["id"] in {"CH1", "CH4"}],
        "unsupported_partition_constraint": "R5 is local/data-residency scope, not a must-link or deployment proof.",
        "missing": ["runtime observations", "reviewed source spans", "application importer"],
        "operation_assignments": assignments,
    }
    write(output / "sidecar.json", sidecar)
    manifest = {
        "upstream_repository": "https://github.com/XuanSang2005/DACN_new",
        "upstream_sha": revision,
        "source_hashes": {name: sha256(path.read_bytes()).hexdigest() for name, path in files.items()},
        "source_kind": "HAND_WRITTEN_GOLD_FIXTURE",
        "new_llm_calls": 0, "human_decisions": 0,
        "review_provenance": "PREPARED_FIXTURE",
        "coverage": coverage,
        "results": results,
    }
    write(output / "manifest.json", manifest)
    for name, result in results.items():
        print(name, result["enumerated"], result["feasible_count"],
              [(c["id"], c["groups"], c["score"]) for c in result["candidates"]])
    print(f"PASS: explicit fixture policies, preserved unresolved records; evidence written to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dacn-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "integrated-report-evidence")
    args = parser.parse_args()
    run(args.dacn_root.resolve(), args.out.resolve())
