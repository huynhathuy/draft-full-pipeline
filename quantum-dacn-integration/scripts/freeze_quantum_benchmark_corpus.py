"""Create the frozen prepared-fixture corpus for quantum benchmark v1."""

from __future__ import annotations

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eqcr.studio_benchmark_cases import FAMILIES, SIZES, corpus_bytes, corpus_sha256, generate_core_cases, generate_diagnostics
from eqcr.studio_benchmark_oracle import closure_infeasibility, evaluate, exact_oracle


OUT = ROOT / "benchmarks" / "quantum-v1"


def write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    core = generate_core_cases()
    diagnostics = generate_diagnostics()
    for case in core:
        checked = evaluate(case["architecture"], case["witness_groups"])
        if not checked["feasible"]:
            raise SystemExit(f"Invalid feasibility witness in {case['case_id']}: {checked['issues']}")
    for case in diagnostics:
        if closure_infeasibility(case["architecture"])["feasible"]:
            raise SystemExit(f"Diagnostic case is not infeasible: {case['case_id']}")
        if case["size"] <= 8 and exact_oracle(case["architecture"])["feasible_count"] != 0:
            raise SystemExit(f"Exact oracle found a feasible diagnostic case: {case['case_id']}")

    OUT.mkdir(parents=True, exist_ok=True)
    core_bytes = corpus_bytes(core)
    diagnostic_bytes = corpus_bytes(diagnostics)
    (OUT / "cases.jsonl").write_bytes(core_bytes)
    (OUT / "diagnostics.jsonl").write_bytes(diagnostic_bytes)
    manifest = {
        "benchmark_id": "quantum-v1",
        "status": "FROZEN_PREPARED_FIXTURE_CORPUS",
        "created_date": "2026-11-30",
        "provenance": "PREPARED_FIXTURE",
        "semantic_reference_labels": "NONE",
        "witness_semantics": "FEASIBILITY_ONLY_NOT_GOLD",
        "core_case_count": len(core),
        "diagnostic_case_count": len(diagnostics),
        "sizes": list(SIZES),
        "families": list(FAMILIES),
        "split_counts": {split: sum(item["split"] == split for item in core) for split in ("development", "validation", "test")},
        "core_cases_sha256": corpus_sha256(core),
        "diagnostics_sha256": corpus_sha256(diagnostics),
        "files": {"core": "cases.jsonl", "diagnostic": "diagnostics.jsonl"},
        "split_assignment": {item["case_id"]: item["split"] for item in core},
        "case_order": "size-major then family-major; F1..F6; sizes 4,6,8,12,20,50",
        "leakage_guard": "LLM receives only architecture JSON; split, family, case metadata and witness are excluded.",
        "independent_oracle": "eqcr/studio_benchmark_oracle.py; no application cost/constraint/partition helpers",
        "limitations": [
            "Generated scenario text and graphs are prepared fixtures, not independently authored domain requirements.",
            "No expert semantic labels; semantic accuracy is not measurable.",
            "Witness partitions establish feasibility only and are never optimization gold.",
            "Exact optimum is computed only for cases with at most eight components.",
        ],
    }
    write_json(OUT / "manifest.json", manifest)
    print(json.dumps({"manifest": str(OUT / "manifest.json"), "core_cases": len(core),
                      "diagnostic_cases": len(diagnostics), "core_sha256": manifest["core_cases_sha256"],
                      "split_counts": manifest["split_counts"]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
