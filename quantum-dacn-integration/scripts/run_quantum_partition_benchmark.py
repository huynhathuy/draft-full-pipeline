"""Run the frozen v1 Quantum partition benchmark sequentially and resumably."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import random
import subprocess
import sys
import threading
import time
import traceback
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from eqcr import ollama, storage
from eqcr.quantum_tradeoff import Architecture, Preferences, hard_constraints
from eqcr.studio_benchmark_cases import corpus_sha256, llm_input
from eqcr.studio_benchmark_oracle import evaluate, exact_oracle
from eqcr.studio_cpsat import analyze_cpsat, candidate_for_groups, hard_blocks, seed_partitions
from eqcr.studio_quantum_llm import (PROMPT_VERSION, build_request, canonical_groups, digest,
                                     partition_issues, propose_quanta)


WEIGHT_RECORD = {"sync": 3, "data": 6, "async_seam": 1, "characteristics": 2}
METHODS = ("exact", "seed", "cp", "llm1", "llm5")


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_corpus(kind: str) -> tuple[list[dict], dict]:
    folder = ROOT / "benchmarks" / "quantum-v1"
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    filename = "diagnostics.jsonl" if kind == "diagnostic" else "cases.jsonl"
    cases_path = folder / filename
    expected_hash = manifest["diagnostics_sha256"] if kind == "diagnostic" else manifest["core_cases_sha256"]
    rows = [json.loads(line) for line in cases_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if corpus_sha256(rows) != expected_hash:
        raise SystemExit(f"Corpus hash mismatch: {cases_path}")
    if kind in {"development", "validation", "test"}:
        rows = [item for item in rows if item["split"] == kind]
    return rows, manifest


def hardware_metadata() -> dict:
    gpu = "NOT_AVAILABLE"
    try:
        result = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                                capture_output=True, text=True, timeout=5, check=True)
        gpu = result.stdout.strip() or "NO_GPU_REPORTED"
    except (OSError, subprocess.SubprocessError):
        pass
    ram_bytes = None
    try:
        import psutil
        ram_bytes = psutil.virtual_memory().total
    except ImportError:
        pass
    return {"os": platform.platform(), "python": platform.python_version(), "cpu": platform.processor() or "UNKNOWN",
            "logical_cpu_count": os.cpu_count(), "ram_bytes": ram_bytes, "gpu": gpu,
            "ortools": importlib.metadata.version("ortools")}


class GpuTemperatureMonitor:
    """Sample NVIDIA telemetry and stop scheduling new prompts at a conservative cap."""

    def __init__(self, output: Path, stop_celsius: int, interval_seconds: float = 5.0):
        self.output = output
        self.stop_celsius = stop_celsius
        self.interval_seconds = interval_seconds
        self.stop_event = threading.Event()
        self.tripped = threading.Event()
        self.samples: list[dict] = []
        self.sensor_error: str | None = None
        self.thread: threading.Thread | None = None

    def sample(self) -> dict:
        try:
            result = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu,memory.used", "--format=csv,noheader,nounits"],
                                    capture_output=True, text=True, timeout=4, check=True)
            fields = [item.strip() for item in result.stdout.strip().splitlines()[0].split(",")]
            row = {"at": datetime.now(timezone.utc).isoformat(), "temperature_c": int(fields[0]),
                   "utilization_percent": int(fields[1]), "memory_used_mib": int(fields[2]), "sensor": "nvidia-smi"}
            self.sensor_error = None
        except (OSError, subprocess.SubprocessError, ValueError, IndexError) as exc:
            self.sensor_error = f"{type(exc).__name__}: {exc}"
            row = {"at": datetime.now(timezone.utc).isoformat(), "sensor": "UNAVAILABLE", "error": self.sensor_error}
        self.samples.append(row)
        self.output.mkdir(parents=True, exist_ok=True)
        with (self.output / "gpu-telemetry.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
        if row.get("temperature_c", 0) >= self.stop_celsius:
            self.tripped.set()
        return row

    def _poll(self):
        while not self.stop_event.is_set():
            self.sample()
            self.stop_event.wait(self.interval_seconds)

    def start(self):
        first = self.sample()
        if first.get("sensor") != "nvidia-smi":
            raise RuntimeError("GPU temperature sensor unavailable; no further LLM prompts will be sent.")
        if self.tripped.is_set():
            raise RuntimeError(f"GPU temperature already at/above stop cap {self.stop_celsius} C.")
        self.thread = threading.Thread(target=self._poll, name="quantum-gpu-telemetry", daemon=True)
        self.thread.start()

    def check_before_prompt(self, *_args):
        if self.sensor_error:
            raise ollama.OllamaError(f"GPU temperature telemetry failed; remaining prompts cancelled: {self.sensor_error}")
        if self.tripped.is_set():
            latest = next((row.get("temperature_c") for row in reversed(self.samples) if "temperature_c" in row), None)
            raise ollama.OllamaError(f"GPU thermal stop cap reached ({latest} C >= {self.stop_celsius} C); remaining prompts cancelled.")

    def close(self) -> dict:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=self.interval_seconds + 1)
        values = [row["temperature_c"] for row in self.samples if isinstance(row.get("temperature_c"), int)]
        return {"sensor": "nvidia-smi", "sample_count": len(values), "interval_seconds": self.interval_seconds,
                "stop_cap_celsius": self.stop_celsius, "minimum_celsius": min(values) if values else None,
                "maximum_celsius": max(values) if values else None, "last_celsius": values[-1] if values else None,
                "threshold_tripped": self.tripped.is_set(), "sensor_error": self.sensor_error}


def task_id(case_id: str, method: str, repeat: int, budget: float | None = None) -> str:
    budget_part = f"-b{budget:g}" if budget is not None else ""
    return f"{case_id}-{method}-r{repeat:02d}{budget_part}"


def score_candidate(case: dict, groups, provenance: str, payload: dict | None = None,
                    proposal_issues: list[str] | None = None) -> dict:
    architecture = case["architecture"]
    independent = evaluate(architecture, groups)
    ids = {item["id"] for source in (
        *[{"id": f"COMPONENT:{item['id']}"} for item in architecture["components"]],
        *[{"id": f"STORE:{item['id']}"} for item in architecture.get("stores", [])],
        *[{"id": f"REQ:{item['id']}"} for item in architecture.get("requirements", [])],
        *[{"id": f"EDGE:{index}"} for index, _ in enumerate(architecture.get("interactions", []))],
        *[{"id": f"APART:{index}"} for index, _ in enumerate(architecture.get("keep_apart", []))],
    ) for item in (source,)}
    cited = payload.get("evidence_ids", []) if isinstance(payload, dict) else []
    citations_exist = bool(cited) and all(item in ids or item in {req["id"] for req in architecture.get("requirements", [])} for item in cited)
    return {"provenance": provenance, "groups": groups, "canonical_groups": independent.get("groups"),
            "hard_feasible_independent": independent["feasible"], "independent_issues": independent["issues"],
            "vector": independent["vector"], "score": independent["score"],
            "citation_ids_exist": citations_exist if payload is not None else None,
            "application_issues": proposal_issues or [],
            "rationale": payload.get("rationale") if payload else None,
            "tradeoff": payload.get("tradeoff") if payload else None,
            "title": payload.get("title") if payload else None}


def _run_exact(case: dict) -> dict:
    started = time.perf_counter()
    result = exact_oracle(case["architecture"])
    return {"status": result["status"], "method": "INDEPENDENT_EXACT_ORACLE", "elapsed_seconds": time.perf_counter() - started,
            "oracle": result}


def _run_seed(case: dict, weights: Preferences) -> dict:
    started = time.perf_counter()
    architecture = Architecture.model_validate(case["architecture"])
    ids = [item.id for item in architecture.components]
    rules = hard_constraints(architecture)
    blocks, conflict = hard_blocks(ids, rules)
    if conflict:
        return {"status": "INFEASIBLE", "method": "CP_SAT_SEED_BASELINE", "elapsed_seconds": time.perf_counter() - started, "candidates": []}
    candidates = [candidate_for_groups(architecture, groups) for groups in seed_partitions(architecture, blocks, rules)]
    candidates = list({item.groups: item for item in candidates}.values())
    best = min(candidates, key=lambda item: (item.score(weights), len(item.groups))) if candidates else None
    return {"status": "FEASIBLE" if best else "NO_SEED", "method": "CP_SAT_SEED_BASELINE",
            "elapsed_seconds": time.perf_counter() - started, "seed_candidate_count": len(candidates),
            "best_seed": score_candidate(case, best.groups, "DETERMINISTIC_TRANSFORMATION") if best else None}


def _run_cp(case: dict, weights: Preferences, budget: float) -> dict:
    started = time.perf_counter()
    architecture = Architecture.model_validate(case["architecture"])
    result = analyze_cpsat(architecture, weights, ranking="WEIGHTED", time_limit_seconds=budget)
    elapsed = time.perf_counter() - started
    candidates = [score_candidate(case, item.groups, "CP_SAT_CANDIDATE") for item in result.feasible]
    best = min((item for item in candidates if item["hard_feasible_independent"]), key=lambda item: (item["score"], len(item["groups"])), default=None)
    return {"status": result.search.get("primary_status", result.search.get("status", "UNKNOWN")),
            "method": "CP_SAT", "elapsed_seconds": elapsed, "reported_elapsed_seconds": result.search.get("elapsed_seconds"),
            "optimality_proven": result.search.get("optimality_proven", False),
            "solver_version": result.search.get("solver_version"), "seed": result.search.get("seed"),
            "workers": result.search.get("workers"), "candidate_count_lower_bound": result.search.get("candidate_count_lower_bound"),
            "attempts": result.search.get("attempts", []), "best_candidate": best,
            "candidate_hard_violations": sum(not item["hard_feasible_independent"] for item in candidates)}


def _llm_candidates(case: dict, rows: list[dict]) -> tuple[list[dict], dict]:
    candidates = []
    raw_feasible = []
    unique_groups = set()
    api_proposals = 0
    for row in rows:
        payload = row.get("payload")
        if not isinstance(payload, dict):
            continue
        api_proposals += 1
        groups = payload.get("groups")
        if not isinstance(groups, list):
            candidates.append({"provenance": "LLM_PROPOSAL", "hard_feasible_independent": False,
                               "independent_issues": ["INVALID_GROUPS"], "application_issues": row.get("issues", [])})
            continue
        result = score_candidate(case, groups, "LLM_PROPOSAL", payload, row.get("issues", []))
        candidates.append(result)
        if result["hard_feasible_independent"]:
            raw_feasible.append(result)
            unique_groups.add(tuple(tuple(group) for group in result["canonical_groups"]))
    meta = {"raw_candidate_count": api_proposals,
            "independently_hard_feasible_candidate_count": len(raw_feasible),
            "unique_feasible_partition_count": len(unique_groups),
            "duplicate_rate": ((len(raw_feasible) - len(unique_groups)) / len(raw_feasible)) if raw_feasible else None,
            "feasible_episode": bool(raw_feasible),
            "three_unique_feasible": len(unique_groups) >= 3,
            "best_candidate": min(raw_feasible, key=lambda item: (item["score"], len(item["groups"]))) if raw_feasible else None}
    return candidates, meta


def _run_llm1(case: dict, weights: Preferences, model: str, raw_folder: Path, before_prompt=None) -> dict:
    architecture = llm_input(case)
    request = build_request(architecture, weights, "WEIGHTED", model)
    atomic_json(raw_folder / "input.json", architecture.model_dump(mode="json"))
    atomic_json(raw_folder / "request.json", request)
    if before_prompt is not None:
        before_prompt()
    started = time.perf_counter()
    response = ollama._request("/api/chat", payload=request, timeout=240)
    elapsed = time.perf_counter() - started
    atomic_json(raw_folder / "response.json", response)
    if response.get("model") != model or response.get("done") is not True or response.get("done_reason") != "stop":
        raise ValueError("Response model/done status does not match the frozen LLM protocol.")
    parsed = json.loads(response["message"]["content"])
    if set(parsed) != {"candidates"} or not isinstance(parsed["candidates"], list) or len(parsed["candidates"]) > 1:
        raise ValueError("L1 response violates the frozen one-candidate schema.")
    rows = []
    schema_valid = True
    for payload in parsed["candidates"]:
        issues = partition_issues(architecture, payload)
        rows.append({"payload": payload, "issues": issues})
    candidates, meta = _llm_candidates(case, rows)
    return {"status": "REVIEW_REQUIRED", "method": "LLM_ONE_CALL", "elapsed_seconds": elapsed,
            "client_total_duration_ns": response.get("total_duration"), "load_duration_ns": response.get("load_duration"),
            "prompt_eval_count": response.get("prompt_eval_count"), "eval_count": response.get("eval_count"),
            "schema_valid": schema_valid, "candidates": candidates, **meta}


def _run_llm5(case: dict, weights: Preferences, model: str, before_stage=None) -> dict:
    architecture = llm_input(case)
    started = time.perf_counter()
    run = propose_quanta(architecture, weights, "WEIGHTED", model, before_stage=before_stage)
    elapsed = time.perf_counter() - started
    raw_folder = storage.ARTIFACT_ROOT / "quantum-studio" / "partitions" / run["id"]
    candidates, meta = _llm_candidates(case, run.get("proposals", []))
    return {"status": run["status"], "method": "LLM_CURRENT_FIVE_CALL_RECIPE", "elapsed_seconds": elapsed,
            "run_id": run["id"], "raw_run_path": raw_folder.relative_to(ROOT).as_posix(),
            "model_digest": run.get("model_digest"), "ollama_version": run.get("ollama_version"),
            "prompt_version": run.get("prompt_version"), "stage_count": len(run.get("stages", [])),
            "stages": run.get("stages", []), "tokens": run.get("tokens", 0),
            "schema_valid": run.get("status") == "REVIEW_REQUIRED", "candidates": candidates, **meta}


def warmup(model: str, folder: Path) -> dict:
    schema = {"type": "object", "additionalProperties": False, "required": ["ready"],
              "properties": {"ready": {"type": "boolean"}}}
    request = {"model": model, "stream": False, "think": False, "format": schema,
               "options": {"temperature": 0, "seed": 713, "num_predict": 8},
               "messages": [{"role": "user", "content": "Return only {\"ready\":true}."}]}
    started = time.perf_counter()
    response = ollama._request("/api/chat", payload=request, timeout=240)
    elapsed = time.perf_counter() - started
    atomic_json(folder / "warmup_request.json", request)
    atomic_json(folder / "warmup_response.json", response)
    return {"elapsed_seconds": elapsed, "model": response.get("model"), "done_reason": response.get("done_reason"),
            "eval_count": response.get("eval_count"), "total_duration_ns": response.get("total_duration"),
            "warmup_excluded_from_candidate_metrics": True}


def main() -> None:
    parser = argparse.ArgumentParser(description="Frozen same-input LLM, seed, exact-oracle and CP-SAT benchmark.")
    parser.add_argument("--split", choices=("development", "validation", "test", "diagnostic", "all"), default="development")
    parser.add_argument("--methods", nargs="+", choices=METHODS, default=["exact", "seed", "cp", "llm1", "llm5"])
    parser.add_argument("--repeats", type=int, default=1, help="Repeated run count for CP and LLM methods.")
    parser.add_argument("--cp-budgets", nargs="+", type=float, default=[1, 5, 15])
    parser.add_argument("--model", default="qwen3:4b")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--case-ids", nargs="+", help="Restrict a split to predeclared case IDs (does not alter the corpus).")
    parser.add_argument("--dry-run", action="store_true", help="Validate inputs and print task count without solver/model execution.")
    parser.add_argument("--order-seed", type=int, default=4771)
    parser.add_argument("--skip-warmup", action="store_true", help="Reuse a previously warmed local model; no warm-up API request.")
    parser.add_argument("--warmup-from", type=Path, help="Prior run folder that performed the excluded model warm-up.")
    parser.add_argument("--gpu-stop-celsius", type=int, default=82, help="Stop scheduling LLM requests at/above this local GPU temperature.")
    args = parser.parse_args()
    if args.repeats < 1 or any(not 0 < item <= 60 for item in args.cp_budgets):
        parser.error("--repeats must be >=1 and CP budgets must be in (0,60].")
    corpus_kind = "diagnostic" if args.split == "diagnostic" else "all" if args.split == "all" else args.split
    cases, corpus_manifest = load_corpus(corpus_kind)
    if args.split == "all":
        diagnostics, _ = load_corpus("diagnostic")
        cases += diagnostics
    if args.case_ids:
        unknown = set(args.case_ids) - {item["case_id"] for item in cases}
        if unknown:
            raise SystemExit(f"Case IDs are not in the selected split: {', '.join(sorted(unknown))}")
        cases = [item for item in cases if item["case_id"] in set(args.case_ids)]
    if not cases:
        raise SystemExit("Selected split has no cases.")
    for case in cases:
        Architecture.model_validate(case["architecture"])
        if case["split"] != "diagnostic" and case["declared_status"] != "FEASIBLE_WITNESS":
            raise SystemExit(f"Unexpected core status: {case['case_id']}")

    if args.resume:
        output = args.resume.resolve()
        manifest_path = output / "run-manifest.json"
        if not manifest_path.is_file():
            raise SystemExit("--resume path has no run-manifest.json")
        run_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if run_manifest["core_cases_sha256"] != corpus_manifest["core_cases_sha256"] or run_manifest["model"] != args.model:
            raise SystemExit("Resume manifest does not match this corpus/model.")
    else:
        output = ROOT / "runs" / "quantum-studio" / "benchmarks" / f"quantum-v1-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"
        output.mkdir(parents=True, exist_ok=False)
        run_manifest = {"benchmark_id": "quantum-v1", "created_at": datetime.now(timezone.utc).isoformat(),
                        "split": args.split, "methods": args.methods, "repeats": args.repeats,
                        "cp_budgets_seconds": args.cp_budgets, "model": args.model,
                        "prompt_version": PROMPT_VERSION, "ranking": "WEIGHTED", "weights": WEIGHT_RECORD,
                        "core_cases_sha256": corpus_manifest["core_cases_sha256"],
                        "diagnostics_sha256": corpus_manifest["diagnostics_sha256"],
                        "case_ids": [item["case_id"] for item in cases], "order_seed": args.order_seed,
                        "hardware": hardware_metadata(), "provenance": "PREPARED_FIXTURE",
                        "semantic_reference_labels": "NONE", "witness_partitions_are_gold": False,
                        "llm_recipe": {"one_call": "first focus only; one candidate maximum", "five_call": "existing propose_quanta recipe; at most five calls; stop after three unique feasible candidates"},
                        "llm_seed": 713, "cp_seed": 611, "cp_workers": 1}
        run_manifest["selected_case_ids"] = [item["case_id"] for item in cases]
        run_manifest["gpu_thermal_policy"] = {"stop_cap_celsius": args.gpu_stop_celsius, "sampling_interval_seconds": 5,
                                                "note": "Conservative run stop policy; not a GPU manufacturer limit."}
        atomic_json(output / "run-manifest.json", run_manifest)
    if args.dry_run:
        planned = sum((1 if method in {"exact", "seed"} else args.repeats * (len(args.cp_budgets) if method == "cp" else 1))
                      for method in args.methods for case in cases if method != "exact" or case["size"] <= 8)
        print(json.dumps({"dry_run": True, "split": args.split, "case_count": len(cases), "case_ids": [item["case_id"] for item in cases],
                          "methods": args.methods, "estimated_tasks": planned, "output": str(output)}, ensure_ascii=False, indent=2))
        return

    completed_path = output / "episodes.jsonl"
    completed_ids = set()
    if completed_path.exists():
        for line in completed_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                completed_ids.add(json.loads(line)["task_id"])
    model_record = None
    thermal_monitor = None
    if any(method in {"llm1", "llm5"} for method in args.methods):
        model_record = next((item for item in ollama.list_model_details() if item["name"] == args.model), None)
        if model_record is None:
            raise SystemExit(f"Local model is not installed: {args.model}")
        run_manifest["model_digest"] = model_record.get("digest")
        run_manifest["ollama_version"] = ollama.get_ollama_version()
        run_manifest["model_details"] = model_record.get("details", {})
        thermal_monitor = GpuTemperatureMonitor(output, args.gpu_stop_celsius)
        try:
            thermal_monitor.start()
        except RuntimeError as exc:
            run_manifest["thermal_start_error"] = str(exc)
            run_manifest["gpu_telemetry"] = thermal_monitor.close()
            atomic_json(output / "run-manifest.json", run_manifest)
            raise SystemExit(str(exc)) from exc
        if args.skip_warmup:
            run_manifest["warmup"] = {"status": "REUSED_FROM_PRIOR_LOCAL_RUN", "source_run": str(args.warmup_from) if args.warmup_from else "UNSPECIFIED",
                                       "excluded_from_candidate_metrics": True}
        elif not run_manifest.get("warmup"):
            thermal_monitor.check_before_prompt()
            run_manifest["warmup"] = warmup(args.model, output)
            atomic_json(output / "run-manifest.json", run_manifest)

    tasks = []
    for case in cases:
        for method in args.methods:
            if method == "exact":
                if case["size"] <= 8:
                    tasks.append((case, method, 1, None))
            elif method == "seed":
                tasks.append((case, method, 1, None))
            elif method == "cp":
                for repeat in range(1, args.repeats + 1):
                    for budget in args.cp_budgets:
                        tasks.append((case, method, repeat, budget))
            else:
                for repeat in range(1, args.repeats + 1):
                    tasks.append((case, method, repeat, None))
    random.Random(args.order_seed).shuffle(tasks)
    completed_this_invocation = 0
    weights = Preferences(**WEIGHT_RECORD)
    print(f"Benchmark {args.split}: {len(cases)} cases; {len(tasks)} tasks; output={output}", flush=True)

    for task_position, (case, method, repeat, budget) in enumerate(tasks):
        identifier = task_id(case["case_id"], method, repeat, budget)
        if thermal_monitor is not None and thermal_monitor.tripped.is_set():
            print(f"Thermal stop: cancelled remaining tasks at/above {args.gpu_stop_celsius} C.", flush=True)
            cancellations_path = output / "cancelled-tasks.jsonl"
            with cancellations_path.open("a", encoding="utf-8") as stream:
                for pending_case, pending_method, pending_repeat, pending_budget in tasks[task_position:]:
                    pending_id = task_id(pending_case["case_id"], pending_method, pending_repeat, pending_budget)
                    if pending_id in completed_ids:
                        continue
                    cancellation = {"task_id": pending_id, "case_id": pending_case["case_id"],
                                    "split": pending_case["split"], "family": pending_case["family"], "size": pending_case["size"],
                                    "method": pending_method, "repeat": pending_repeat, "budget_seconds": pending_budget,
                                    "status": "CANCELLED_BY_GPU_THERMAL_CAP", "attempted_prompts": 0,
                                    "reason": f"Temperature monitor reached {args.gpu_stop_celsius} C; task not started.",
                                    "provenance": "PREPARED_FIXTURE"}
                    stream.write(json.dumps(cancellation, ensure_ascii=False) + "\n")
                    completed_ids.add(pending_id)
            break
        if identifier in completed_ids:
            continue
        episode_folder = output / "raw" / case["case_id"] / method / identifier
        episode_folder.mkdir(parents=True, exist_ok=True)
        state_path = episode_folder / "state.json"
        if state_path.exists():
            previous = json.loads(state_path.read_text(encoding="utf-8"))
            if previous.get("status") == "RUNNING":
                interrupted = {"task_id": identifier, "case_id": case["case_id"], "method": method,
                               "repeat": repeat, "budget_seconds": budget, "status": "INTERRUPTED_NOT_RETRIED",
                               "error": "Process stopped after task start; no automatic retry to preserve the frozen call count."}
                with completed_path.open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(interrupted, ensure_ascii=False) + "\n")
                completed_ids.add(identifier)
                completed_this_invocation += 1
                print(f"[{completed_this_invocation}/{len(tasks)}] {identifier}: interrupted (not retried)", flush=True)
                continue
        atomic_json(state_path, {"task_id": identifier, "status": "RUNNING", "started_at": datetime.now(timezone.utc).isoformat()})
        started = time.perf_counter()
        episode = {"task_id": identifier, "case_id": case["case_id"], "split": case["split"], "family": case["family"],
                   "size": case["size"], "method": method, "repeat": repeat, "budget_seconds": budget,
                   "provenance": "PREPARED_FIXTURE", "source_case_sha256": hashlib.sha256(json.dumps(case["architecture"], ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                   "llm_input_excludes_witness": True, "status": "RUNNING"}
        try:
            if method == "exact":
                episode.update(_run_exact(case))
                episode["oracle_scope"] = "GLOBAL_EXACT"
            elif method == "seed":
                episode.update(_run_seed(case, weights))
            elif method == "cp":
                episode.update(_run_cp(case, weights, budget))
                episode["oracle_scope"] = "GLOBAL_EXACT" if case["size"] <= 8 and episode.get("optimality_proven") else "BEST_FOUND_POOL"
            elif method == "llm1":
                episode.update(_run_llm1(case, weights, args.model, episode_folder,
                                         before_prompt=thermal_monitor.check_before_prompt if thermal_monitor else None))
                episode["model_digest"] = model_record.get("digest") if model_record else None
                episode["prompt_version"] = PROMPT_VERSION
            elif method == "llm5":
                episode.update(_run_llm5(case, weights, args.model,
                                         before_stage=thermal_monitor.check_before_prompt if thermal_monitor else None))
                episode["oracle_scope"] = "GLOBAL_EXACT" if case["size"] <= 8 else "BEST_FOUND_POOL"
            episode["status"] = episode.get("status", "COMPLETED")
        except Exception as exc:  # retain every requested episode, including failures
            episode.update(status="FAILED", error_type=type(exc).__name__, error=str(exc)[:1200],
                           traceback=traceback.format_exc(limit=5))
            if method == "llm5":
                match = re.search(r"Run: (studio-quantum-[A-Za-z0-9-]+)", str(exc))
                if match:
                    run_id = match.group(1)
                    raw_folder = storage.ARTIFACT_ROOT / "quantum-studio" / "partitions" / run_id
                    raw_manifest = raw_folder / "manifest.json"
                    if raw_manifest.is_file():
                        failed_run = json.loads(raw_manifest.read_text(encoding="utf-8"))
                        episode.update(run_id=run_id, raw_run_path=raw_folder.relative_to(ROOT).as_posix(),
                                       stage_count=len(failed_run.get("stages", [])), tokens=failed_run.get("tokens", 0),
                                       candidates=[])
        episode["runner_elapsed_seconds"] = time.perf_counter() - started
        episode["completed_at"] = datetime.now(timezone.utc).isoformat()
        episode["method_label"] = episode.get("method")
        episode["method"] = method
        if thermal_monitor is not None:
            episode["gpu_temperature_max_so_far_celsius"] = max((row.get("temperature_c", 0) for row in thermal_monitor.samples), default=None)
        if method == "llm1" and "response.json" in {item.name for item in episode_folder.iterdir()}:
            response = json.loads((episode_folder / "response.json").read_text(encoding="utf-8"))
            episode["request_sha256"] = sha256_file(episode_folder / "request.json")
            episode["response_sha256"] = sha256_file(episode_folder / "response.json")
        atomic_json(state_path, episode)
        with completed_path.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(episode, ensure_ascii=False, separators=(",", ":")) + "\n")
        completed_ids.add(identifier)
        completed_this_invocation += 1
        print(f"[{completed_this_invocation}/{len(tasks)}] {identifier}: {episode['status']} ({episode['runner_elapsed_seconds']:.2f}s)", flush=True)

    if thermal_monitor is not None:
        run_manifest["gpu_telemetry"] = thermal_monitor.close()
        run_manifest["completion_status"] = "STOPPED_BY_GPU_THERMAL_CAP" if thermal_monitor.tripped.is_set() else "COMPLETED"
        atomic_json(output / "run-manifest.json", run_manifest)
    print(json.dumps({"run_folder": str(output), "new_tasks_completed": completed_this_invocation,
                      "cumulative_episodes": len(completed_ids), "planned_tasks_this_invocation": len(tasks),
                      "episodes_file": str(completed_path)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
