"""Prepared target trade-offs/revision; no LLM, independent annotation or runtime quality measurement."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import perf_counter
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eqcr import storage
from eqcr.models import Scenario, SourceRef
from eqcr.quantum_example import ticket_example
from eqcr.quantum_tradeoff import Architecture, Preferences, analyze, group_index, hard_constraints
from eqcr.studio_evidence import catalog_digest
from eqcr.studio_quality_goals import QualityGoalsUnavailable, compile_goals, goal_report
from eqcr.studio_scenarios import ReviewedScenario, TimingAssumptions, review_scenario
from eqcr.studio_sessions import invalidate_changed_sources, save_checkpoint


def prepared_case(threshold=900, size=6):
    if not 6 <= size <= 50:
        raise ValueError("Prepared workload supports 6..50 components.")
    data = ticket_example().model_dump(mode="json")
    data["interactions"][0]["mode"] = "SYNC"  # Explicit prepared architectural assumption, not inferred from this NFR.
    data["components"].extend({"id": f"EX{i}", "name": f"Extra {i}"} for i in range(size - 6))
    texts = {"QLAT": f"Customer sends a ticket during peak load. Ticket Creation calls Ticket Router and must acknowledge within {threshold} ms.",
             "QREC": "Monitor notices a stopped router process under normal load. Ticket Router must restore service within 10 min."}
    data["requirements"].extend({"id": key, "kind": "NFR", "text": text,
                                  "component_ids": ["CREATE", "ROUTE"] if key == "QLAT" else []} for key, text in texts.items())
    model = Architecture.model_validate(data)
    bounds = {"CREATE": 250000, "ROUTE": 200000, "COMPLETE": 200000, "LOGIN": 50000, "PROFILE": 50000, "REPORT": 50000,
              **{f"EX{i}": 5000 for i in range(size - 6)}}
    for key, metric, path, characteristic, target, unit, parts, timing in [
        ("QLAT", "RESPONSE_LATENCY", ["CREATE", "ROUTE"], "Performance efficiency", threshold, "ms",
         ("Customer", "sends a ticket", "during peak load", "Ticket Creation", "must acknowledge", f"within {threshold} ms"),
         {"component_ms": {"CREATE": 250, "ROUTE": 350}, "sync_round_trip_ms": 400, "async_enqueue_ms": 10, "async_delivery_ms": 80}),
        ("QREC", "RECOVERY_TIME", ["ROUTE"], "Reliability", 10, "min",
         ("Monitor", "stopped router process", "under normal load", "Ticket Router", "restore service", "within 10 min"),
         {"component_ms": bounds, "detection_ms": 5000})]:
        source = next(r for r in model.requirements if r.id == key)
        record = ReviewedScenario(scenario=Scenario(id="SC-LAT" if key == "QLAT" else "SC-REC", name=f"Prepared {metric}",
            **dict(zip(("stimulus_source", "stimulus", "environment", "stimulated_artifact", "response", "response_measure"), parts)),
            target=f"{target} {unit}", source_ref=SourceRef(source_id=key, quote=source.text, start=0, end=len(source.text))),
            source_digest=source.input_digest(), catalog_digest=catalog_digest(model), characteristic=characteristic,
            component_path=path, responsible_component_ids=path, metric=metric, target_value=target, target_unit=unit,
            use_for_ranking=True, assumptions=TimingAssumptions(provenance="PREPARED_FIXTURE",
                semantics="ASSUMED_UPPER_BOUND_INCLUDING_WAIT", rationale="Prepared bounds for conditional arithmetic; no observations", **timing),
            actor="AGENT_PREPARED_DEMO", rationale="Authored scenario/input for technical demonstration, not independent review",
            decision_provenance="PREPARED_FIXTURE")
        model, _ = review_scenario(model, record, allocate=False)
    return model


def revise_target(model, threshold):
    original = next(r for r in model.quality_scenarios if r.scenario.id == "SC-LAT")
    data = model.model_dump(mode="json")
    source = next(r for r in data["requirements"] if r["id"] == "QLAT")
    source["text"] = source["text"].replace(original.scenario.target, f"{threshold} ms")
    stale = invalidate_changed_sources(model, Architecture.model_validate(data))
    try:
        compile_goals(stale)
    except QualityGoalsUnavailable:
        pass
    else:
        raise AssertionError("Changed source must invalidate target before review")
    current = next(r for r in stale.requirements if r.id == "QLAT")
    reviewed = original.model_copy(update={"source_digest": current.input_digest(), "target_value": float(threshold),
        "scenario": original.scenario.model_copy(update={"response_measure": f"within {threshold} ms", "target": f"{threshold} ms",
            "source_ref": SourceRef(source_id="QLAT", quote=current.text, start=0, end=len(current.text))}),
        "actor": "AGENT_TECHNICAL_SMOKE_TEST", "rationale": "Prepared correction after source threshold revision; no expert label"})
    after, event = review_scenario(stale, reviewed, allocate=False)
    return after, event, stale


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", type=int, nargs="+", default=[6, 12, 50])
    parser.add_argument("--time-limit", type=float, default=2)
    parser.add_argument("--checkpoints", action="store_true")
    args = parser.parse_args()
    identifier = f"quality-goals-{uuid4().hex}"
    folder = storage.ARTIFACT_ROOT / "quantum-studio/quality-goals" / identifier
    folder.mkdir(parents=True, exist_ok=False)
    report = {"id": identifier, "input_provenance": "PREPARED_FIXTURE", "inference_performed": False,
        "semantic_accuracy": None, "quality_measurement_status": "NOT_MEASURED", "cases": [],
        "code_sha256": {name: sha256((Path(__file__).parents[1] / "eqcr" / name).read_bytes()).hexdigest() for name in
                        ("quantum_tradeoff.py", "studio_scenarios.py", "studio_cpsat.py", "studio_quality_goals.py", "studio_quality_search.py")}}
    for size in args.sizes:
        before = prepared_case(size=size)
        after, event, stale = revise_target(before, 9000)
        storage._write_json(folder / f"{size}-revision.json", {"event": event, "stale_input": stale.model_dump(mode="json")})
        for threshold, model in [(900, before), (9000, after)]:
            started = perf_counter()
            result = analyze(model, Preferences(), ranking="QUALITY_TARGETS", time_limit_seconds=args.time_limit)
            elapsed = perf_counter() - started
            assert result.feasible and hard_constraints(before) == hard_constraints(after)
            assert all(not rule.violated_by(group_index(c.groups)) for c in result.feasible for rule in hard_constraints(model))
            leader = result.ranked[0]
            case = {"components": size, "target_ms": threshold, "leader": leader.id, "groups": leader.groups,
                "design_vector": leader.vector, "design_score": leader.score(Preferences()), "elapsed_seconds": elapsed,
                "goal_report": goal_report(leader, compile_goals(model)), "feasible_found": len(result.feasible),
                "enumerated": result.enumerated, "search": result.search, "all_candidates_hard_valid": True}
            if args.checkpoints:
                case["checkpoint"] = save_checkpoint(model, event={"action": "LOAD_PREPARED_QUALITY_GOALS",
                    "actor": "AGENT_TECHNICAL_SMOKE_TEST", "provenance": "PREPARED_FIXTURE", "run_id": identifier,
                    "rationale": "Prepared target trade-off workload, not LLM output or independent annotation"},
                    view={"preferences": Preferences().model_dump(mode="json"), "ranking": "QUALITY_TARGETS", "layout": {}})
            storage._write_json(folder / f"{size}-{threshold}-input.json", model.model_dump(mode="json"))
            storage._write_json(folder / f"{size}-{threshold}-candidates.json", [
                {"id": c.id, "groups": c.groups, "design_vector": c.vector, "target_goals": goal_report(c, compile_goals(model))}
                for c in result.feasible])
            report["cases"].append(case)
    storage._write_json(folder / "report.json", report)
    print(json.dumps({"id": identifier, "cases": [{k: c[k] for k in ("components", "target_ms", "leader", "design_score", "feasible_found", "elapsed_seconds")}
                                                for c in report["cases"]]}))


if __name__ == "__main__":
    main()
