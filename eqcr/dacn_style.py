"""Publish the architect's selected Quantum candidate for DACN stage 4.6."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from uuid import uuid4

from .dacn_bridge import (
    MAX_PACKAGE_BYTES, RECEIPT_LOCK, bridge_dir, read_receipt, valid_handoff_id,
    write_bridge_file, write_receipt,
)
from .dacn_handoff import HandoffError, can_start_quantum_review
from .quantum_tradeoff import Architecture, group_index, hard_constraints
from .studio_evidence import evidence_blockers


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def optimization_digest(architecture: Architecture, summary: dict) -> str:
    return sha256(_json_bytes({
        "architecture": architecture.model_dump(mode="json"),
        "optimizer": {key: value for key, value in summary.items() if key != "style_source_sha256"},
    })).hexdigest()


def _objectives(architecture: Architecture, assignment: dict[str, int]) -> list[dict]:
    by_id = {requirement.id: requirement for requirement in architecture.requirements}
    objectives = []
    for requirement in architecture.requirements:
        root = requirement
        while root.duplicate_of:
            root = by_id[root.duplicate_of]
        for allocation in requirement.quality_allocations:
            objectives.append({
                "nfr_root": root.id, "source_requirement_id": requirement.id, "text": root.text,
                "iso_characteristic": allocation.characteristic, "component_ids": allocation.component_ids,
                "quantum_ids": [f"Q{index}" for index in sorted({assignment[c] for c in allocation.component_ids})],
                "provenance": "QUANTUM_ROUND_REVIEW", "review_status": "APPROVED",
                "allocation_evidence": allocation.model_dump(mode="json"),
            })
    return objectives


def export_reviewed_partition(architecture: Architecture, handoff: dict, *, round_no: int, candidate_id: str,
                              actor: str, rationale: str, directory: Path | None = None,
                              now: datetime | None = None) -> dict:
    """Publish a selected candidate from the current optimization and return its receipt reference."""
    source = handoff["source"]
    handoff_id = source.get("handoff_id")
    if not valid_handoff_id(handoff_id) or not can_start_quantum_review(handoff):
        raise HandoffError("Cần gói DACN đã được duyệt để gửi sang Style.")
    actor, rationale = actor.strip(), rationale.strip()
    if not actor or len(actor) > 200 or not rationale or len(rationale) > 1500:
        raise HandoffError("Cần tên reviewer và lý do chọn phương án (tối đa 1.500 ký tự).")
    if evidence_blockers(architecture):
        raise HandoffError("Cần xử lý các blocker của bằng chứng Quantum trước khi bàn giao.")
    base = directory or bridge_dir()
    with RECEIPT_LOCK:
        receipt = read_receipt(handoff_id, base) or {}
        optimizer = receipt.get("optimizer") or {}
        round_review = receipt.get("review") or {}
        if (receipt.get("package_sha256") != handoff["package_sha256"] or receipt.get("round") != round_no
                or receipt.get("stage") not in {"OPTIMIZED", "PARTITION_SELECTED"}
                or round_review.get("round") != round_no
                or round_review.get("decision") not in {"APPROVED", "APPROVED_WITH_DEFERRED_ITEMS"}
                or optimizer.get("style_source_sha256") != optimization_digest(architecture, optimizer)):
            raise HandoffError("Kết quả Quantum đã đổi. Mở lại vòng hiện tại và chạy tối ưu trước khi chọn.")
        matches = [item for item in optimizer.get("options", []) if item["id"] == candidate_id]
        if len(matches) != 1:
            raise HandoffError("Chọn một phương án trong danh sách tối ưu hiện tại.")
        selected = matches[0]
        groups = tuple(tuple(group) for group in selected["groups"])
        assignment = group_index(groups)
        if (not groups or any(not group for group in groups)
                or sum(map(len, groups)) != len(assignment)
                or set(assignment) != {component.id for component in architecture.components}
                or any(rule.violated_by(assignment) for rule in hard_constraints(architecture))):
            raise HandoffError("Phân hoạch phải chứa đủ component đúng một lần và thỏa hard constraints.")

        reviewed_at = now or datetime.now(timezone.utc)
        review_id = f"qreview-{uuid4().hex}"
        data = architecture.model_dump(mode="json")
        constraints = handoff["source_input"].get("constraints", [])
        artifact = {
            "schema_version": "QUANTUM_STYLE_HANDOFF@1",
            "project_id": source["case_id"],
            "source": {
                "component_run_id": source["run_id"], "component_revision": source["model_revision"],
                "component_review_id": source["review_id"], "component_handoff_id": handoff_id,
                "component_handoff_sha256": handoff["package_sha256"], "quantum_review_id": review_id,
                "quantum_round": round_no, "provenance": source.get("run_model_origin") or "UNKNOWN",
            },
            "partition": {"id": candidate_id, "design_score": selected["score"], "origin": selected["origin"],
                          "groups": [{"id": f"Q{index}", "component_ids": list(group)} for index, group in enumerate(groups, 1)]},
            "review": {"id": review_id, "decision": "PREFERRED_CANDIDATE", "actor": actor, "rationale": rationale,
                       "recorded_at": reviewed_at.isoformat(), "optimization_sha256": optimizer["style_source_sha256"]},
            "objectives": _objectives(architecture, assignment),
            "comparison": [{**item, "costs": item["vector"]} for item in optimizer["options"]],
            "deployment": {"quantum_is_deployment_unit": None, "status": "UNKNOWN"},
            "quality_measurement_status": "NOT_MEASURED",
            "constraints": constraints,
            "source_notices": (["DACN constraints are carried as source evidence pending explicit disposition."] if constraints else []),
            **{key: data[key] for key in ("components", "interactions", "requirements", "stores", "keep_apart",
                                          "quality_scenarios", "interaction_contracts", "ownership_decisions")},
        }
        content = _json_bytes(artifact)
        if len(content) > MAX_PACKAGE_BYTES:
            raise HandoffError("Artefact Style vượt quá giới hạn bàn giao.")
        digest = sha256(content).hexdigest()
        selection = {"candidate_id": candidate_id, "review_id": review_id, "artifact_sha256": digest}
        try:
            write_bridge_file(base / "style-handoffs" / f"{digest}.json", content)
        except OSError as exc:
            raise HandoffError("Không ghi được artefact Style vào thư mục bàn giao.") from exc
        published = write_receipt(handoff_id, "PARTITION_SELECTED", package_sha256=handoff["package_sha256"],
                                  directory=base, now=reviewed_at, round=round_no,
                                  candidate_id=candidate_id, selection=selection)
        if not published or published.get("selection") != selection:
            raise HandoffError("Không cập nhật được receipt cho artefact Style.")
        return selection
