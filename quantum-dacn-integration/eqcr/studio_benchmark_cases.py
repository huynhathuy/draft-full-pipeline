"""Frozen, prepared-fixture cases for the Quantum LLM-versus-math benchmark.

The generated requirements and graph structures are benchmark inputs, not expert
reference labels.  Witness partitions prove only that the declared hard rules
are jointly satisfiable; they are never passed to the LLM or scored as gold.
"""

from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

from .quantum_tradeoff import Architecture


SIZES = (4, 6, 8, 12, 20, 50)
FAMILIES = ("F1_TOPOLOGY", "F2_MIXED_MODES", "F3_SHARED_DATA", "F4_CHARACTERISTICS", "F5_HARD_RULES", "F6_UNKNOWN")
SPLITS = ("development", "validation", "test")

DOMAINS = (
    ("tutor support", ("Request Intake", "Eligibility Check", "Tutor Matching", "Session Booking", "Learning Plan", "Progress Monitor", "Escalation", "Feedback Capture", "Notification Dispatch", "Course Summary")),
    ("specimen processing", ("Sample Registration", "Label Verification", "Test Scheduling", "Instrument Queue", "Result Validation", "Clinician Notice", "Recheck Coordination", "Audit Capture", "Batch Summary", "Quality Review")),
    ("inventory reservation", ("Reservation Request", "Availability Check", "Stock Allocation", "Hold Expiry", "Payment Capture", "Fulfilment Dispatch", "Return Intake", "Stock Reconciliation", "Demand Summary", "Supplier Notice")),
    ("permit review", ("Application Intake", "Identity Check", "Document Review", "Risk Assessment", "Decision Draft", "Approval Routing", "Applicant Notice", "Appeal Intake", "Audit Record", "Case Summary")),
    ("equipment maintenance", ("Alert Intake", "Asset Lookup", "Fault Triage", "Work Order", "Technician Dispatch", "Repair Record", "Parts Reservation", "Safety Check", "Downtime Summary", "Service Notice")),
    ("course support", ("Question Intake", "Topic Classification", "Tutor Assignment", "Office Hours", "Resource Search", "Answer Delivery", "Follow-up Check", "Escalation Review", "Learning Record", "Service Summary")),
)

ISO_LABELS = (
    "Reliability", "Performance efficiency", "Security", "Maintainability",
    "Compatibility", "Functional suitability", "Flexibility", "Safety",
)


def _split(size_index: int, family_index: int) -> str:
    if family_index == size_index:
        return "development"
    if family_index == (size_index + 1) % len(FAMILIES):
        return "validation"
    return "test"


def _groups(size: int) -> tuple[tuple[str, ...], ...]:
    group_count = max(2, min(6, size // 4))
    groups = [[] for _ in range(group_count)]
    for index in range(size):
        groups[min(group_count - 1, index * group_count // size)].append(f"C{index + 1:02d}")
    return tuple(tuple(group) for group in groups)


def _case(case_id: str, size_index: int, family_index: int, *, diagnostic: bool = False) -> dict:
    size = SIZES[size_index]
    family = FAMILIES[family_index]
    domain, roles = DOMAINS[family_index]
    witness = _groups(size)
    owner = {component: group_index for group_index, group in enumerate(witness) for component in group}
    components = []
    requirements = []

    # Requirements are deliberately prepared source fixtures.  Each FR maps a
    # compact block of responsibilities; the text is not an evaluated label.
    chunk_size = 5
    fr_for_component = {}
    for start in range(0, size, chunk_size):
        members = [f"C{index + 1:02d}" for index in range(start, min(size, start + chunk_size))]
        names = [roles[index % len(roles)] + (f" {index // len(roles) + 1}" if index >= len(roles) else "") for index in range(start, min(size, start + chunk_size))]
        requirement_id = f"FR-{start // chunk_size + 1:02d}"
        sentence = ", ".join(names)
        text = f"The {domain} workflow supports {sentence} as distinct responsibilities and records their outcome for the next work step."
        requirements.append({"id": requirement_id, "kind": "FR", "component_ids": members, "text": text})
        fr_for_component.update({component: requirement_id for component in members})

    # Add source-scoped quality targets to the characteristic-focused family.
    allocations: list[tuple[str, list[str]]] = []
    if family_index == 3:
        allocations = [
            (ISO_LABELS[(size_index + 0) % len(ISO_LABELS)], [f"C{i + 1:02d}" for i in range(size) if i % 2 == 0]),
            (ISO_LABELS[(size_index + 2) % len(ISO_LABELS)], [f"C{i + 1:02d}" for i in range(size) if i % 3 != 1]),
            (ISO_LABELS[(size_index + 4) % len(ISO_LABELS)], [f"C{i + 1:02d}" for i in range(size) if i % 4 == 0]),
        ]
    elif family_index in {0, 1, 2, 4}:
        allocations = [(ISO_LABELS[(family_index + size_index) % len(ISO_LABELS)], [f"C{i + 1:02d}" for i in range(size) if i % 3 != 2])]

    for index, (label, members) in enumerate(allocations, 1):
        quote = f"For the {domain} case, the {label} target applies to the listed responsibility scope; no runtime measurement is supplied."
        requirements.append({"id": f"NFR-{index:02d}", "kind": "NFR", "component_ids": members,
                             "text": quote, "quality_allocations": [{"characteristic": label, "component_ids": members, "source_quote": quote}]})

    for index in range(size):
        component_id = f"C{index + 1:02d}"
        manual_label = f"{domain.title()} outcome"
        characteristics = [manual_label] if family_index in {0, 1, 2, 4} and index % 2 == 0 else []
        linked = {manual_label: [fr_for_component[component_id]]} if characteristics else {}
        components.append({"id": component_id, "name": roles[index % len(roles)] + (f" {index // len(roles) + 1}" if index >= len(roles) else ""),
                           "characteristics": characteristics, "characteristic_requirements": linked})

    interactions_by_pair: dict[tuple[int, int], dict] = {}

    def add_edge(left: int, right: int, mode: str, weight: int = 1, *, local: bool = False, unknown_cases: bool = False):
        if left == right:
            return
        pair = (left, right)
        item = {"source": f"C{left + 1:02d}", "target": f"C{right + 1:02d}", "mode": mode,
                "weight": weight, "local_transaction": local,
                "basis": f"PREPARED_FIXTURE:{case_id}: edge records a workflow relation for benchmark structure."}
        if local:
            item["basis"] = f"PREPARED_FIXTURE:{case_id}: local update is atomic within one work step."
        if unknown_cases:
            source_requirement = next(item for item in requirements if item["kind"] == "FR")
            source_digest = sha256(json.dumps([source_requirement["kind"], source_requirement["text"], sorted(source_requirement["component_ids"])], ensure_ascii=False).encode("utf-8")).hexdigest()
            item["cases"] = [
                {"condition": "single active worker", "mode": "SYNC", "source_id": source_requirement["id"], "source_digest": source_digest, "source_quote": source_requirement["text"]},
                {"condition": "queued work available", "mode": "ASYNC", "source_id": source_requirement["id"], "source_digest": source_digest, "source_quote": source_requirement["text"]},
            ]
        interactions_by_pair[pair] = item

    if family_index == 0:  # chain, fork, join and a closing edge
        for index in range(size - 1):
            add_edge(index, index + 1, "ASYNC" if index % 4 == 2 else "SYNC", 1 + index % 3)
        if size >= 6:
            add_edge(0, size - 1, "ASYNC", 2)
        if size >= 8:
            add_edge(0, size // 2, "SYNC", 2)
            add_edge(size // 2, size - 1, "SYNC", 1)
    elif family_index == 1:  # conflicting synchronous and asynchronous seams
        for index in range(size - 1):
            same_witness = owner[f"C{index + 1:02d}"] == owner[f"C{index + 2:02d}"]
            local = same_witness and index % 4 == 0
            add_edge(index, index + 1, "SYNC" if local or index % 2 == 0 else "ASYNC", 1 + index % 3, local=local)
        if size > 6:
            add_edge(1, size - 2, "ASYNC", 2)
    elif family_index == 2:  # overlapping stores plus sparse workflow links
        for index in range(size - 1):
            add_edge(index, index + 1, "SYNC" if index % 3 else "ASYNC", 1 + index % 2)
        for index in range(0, size - 2, 5):
            add_edge(index, index + 2, "ASYNC", 2)
    elif family_index == 3:  # fork-join and multi-characteristic ownership
        for index in range(size - 1):
            add_edge(index, index + 1, "SYNC" if index % 3 else "ASYNC", 1 + index % 3)
        for index in range(0, size - 2, 3):
            add_edge(index, index + 2, "ASYNC" if index % 2 else "SYNC", 2)
    elif family_index == 4:  # explicit co-location closure chains and separation
        for group in witness:
            for left, right in zip(group, group[1:]):
                add_edge(int(left[1:]) - 1, int(right[1:]) - 1, "SYNC", 2, local=True)
        for index in range(size - 1):
            if owner[f"C{index + 1:02d}"] != owner[f"C{index + 2:02d}"]:
                add_edge(index, index + 1, "SYNC", 1)
    else:  # conditional and unknown interaction mode; no implicit coercion
        for index in range(size - 1):
            if index % 4 == 0:
                add_edge(index, index + 1, "UNKNOWN", 0, unknown_cases=True)
            else:
                add_edge(index, index + 1, "ASYNC" if index % 2 else "SYNC", 0)
        if size >= 8:
            add_edge(0, size - 1, "UNKNOWN", 0)

    stores = []
    if family_index == 2:
        for store_index, start in enumerate(range(0, size, 3), 1):
            members = [f"C{index + 1:02d}" for index in range(start, min(size, start + 4))]
            if len(members) >= 2:
                stores.append({"id": f"DATA-{store_index:02d}", "name": f"{domain.title()} shared records {store_index}",
                               "members": members, "policy": "SPLITTABLE", "weight": 1 + store_index % 3,
                               "basis": f"PREPARED_FIXTURE:{case_id}: shared record scope may be split with a declared cost."})
        for store_index, group in enumerate(witness, 1):
            if len(group) > 1:
                stores.append({"id": f"COMMON-{store_index:02d}", "name": f"{domain.title()} common state {store_index}",
                               "members": list(group), "policy": "KEEP_SHARED", "weight": 1,
                               "basis": f"PREPARED_FIXTURE:{case_id}: this common state remains in one Quantum."})
    if family_index == 4:
        for store_index, group in enumerate(witness, 1):
            if len(group) > 1:
                stores.append({"id": f"SHARED-{store_index:02d}", "name": f"{domain.title()} local work state {store_index}",
                               "members": list(group), "policy": "KEEP_SHARED", "weight": 1,
                               "basis": f"PREPARED_FIXTURE:{case_id}: responsibilities in this local work scope retain a shared state boundary."})
        # A splittable reporting state crosses closure blocks.
        if len(witness) > 1:
            stores.append({"id": "SPLIT-REPORT", "name": f"{domain.title()} report projection", "members": [witness[0][-1], witness[-1][0]],
                           "policy": "SPLITTABLE", "weight": 2, "basis": f"PREPARED_FIXTURE:{case_id}: reporting projection can be separated at a data cost."})
    if family_index == 5:
        # No characteristics are assigned in this family; the NFR is intentionally unallocated.
        requirements.append({"id": "NFR-UNKNOWN", "kind": "NFR", "component_ids": ["C01", f"C{size:02d}"],
                             "text": "The response target is not specified for this prepared case; leave the quality mapping unresolved."})

    keep_apart = []
    if diagnostic:
        stores = [{"id": "DIAG-ALL", "name": "Contradictory shared scope", "members": [f"C{i + 1:02d}" for i in range(size)],
                   "policy": "KEEP_SHARED", "weight": 1, "basis": f"PREPARED_FIXTURE:{case_id}: deliberately contradictory diagnostic scope."}]
        interactions_by_pair.clear()
        keep_apart = [{"left": "C01", "right": f"C{size:02d}", "basis": f"PREPARED_FIXTURE:{case_id}: deliberately conflicts with DIAG-ALL."}]
    elif len(witness) > 1:
        keep_apart = [{"left": witness[0][0], "right": witness[-1][0],
                       "basis": f"PREPARED_FIXTURE:{case_id}: separate scope retained across these work units."}]

    architecture = Architecture.model_validate({"input_origin": "PREPARED_FIXTURE", "components": components,
        "interactions": list(interactions_by_pair.values()), "stores": stores, "keep_apart": keep_apart,
        "requirements": requirements}).model_dump(mode="json")
    return {"case_id": case_id, "size": size, "family": family,
            "split": "diagnostic" if diagnostic else _split(size_index, family_index),
            "provenance": "PREPARED_FIXTURE", "architecture": architecture,
            "witness_groups": [list(group) for group in witness] if not diagnostic else None,
            "witness_purpose": "FEASIBILITY_ONLY_NOT_GOLD" if not diagnostic else "NONE_DECLARED",
            "declared_status": "INFEASIBLE_BY_CONTRADICTORY_CLOSURE" if diagnostic else "FEASIBLE_WITNESS"}


def generate_core_cases() -> list[dict]:
    return [_case(f"QBM-{FAMILIES[family_index].split('_')[0]}-N{size:02d}", size_index, family_index)
            for size_index, size in enumerate(SIZES) for family_index, _ in enumerate(FAMILIES)]


def generate_diagnostics() -> list[dict]:
    return [_case(f"QBM-DIAG-N{size:02d}", size_index, family_index, diagnostic=True)
            for size_index, (size, family_index) in enumerate(zip(SIZES, range(len(FAMILIES)), strict=True))]


def corpus_bytes(cases: list[dict]) -> bytes:
    return ("\n".join(json.dumps(item, ensure_ascii=False, sort_keys=True, separators=(",", ":")) for item in cases) + "\n").encode("utf-8")


def corpus_sha256(cases: list[dict]) -> str:
    return sha256(corpus_bytes(cases)).hexdigest()


def llm_input(case: dict) -> Architecture:
    """Return only the visible architecture, never split metadata or witness."""
    return Architecture.model_validate(deepcopy(case["architecture"]))
