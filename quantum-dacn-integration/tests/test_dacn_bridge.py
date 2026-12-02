"""Shared-folder bridge: DACN inbox → Quantum Studio → receipts, including one UI run on the clinic package."""

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from eqcr import storage
from eqcr.dacn_bridge import list_inbox, optimizer_summary, read_inbox, read_receipt, write_receipt
from eqcr.dacn_handoff import HandoffError, parse_dacn_handoff

FIXTURE = Path(__file__).parent / "fixtures" / "dacn_clinic_handoff.json"
# Written by DACN's sendQuantumHandoff for this exact package (src/pipeline/quantum-handoff.ts canonicalJson).
DACN_SHA256 = "7749207d566d6e5bfd2470449915af42e8909d76a8a96319f6f27beee7a6879d"
HANDOFF_ID = "clinic__2026-12-01T00-00-00-000Z__rev0__304b818b"


@pytest.fixture
def shared(tmp_path, monkeypatch):
    directory = tmp_path / "quantum-handoff"
    (directory / "inbox").mkdir(parents=True)
    (directory / "inbox" / f"{HANDOFF_ID}.json").write_bytes(FIXTURE.read_bytes())
    monkeypatch.setenv("QUANTUM_HANDOFF_DIR", str(directory))
    return directory


def test_dacn_and_quantum_compute_the_same_package_sha256():
    _, handoff = parse_dacn_handoff(FIXTURE.read_bytes())
    assert handoff["package_sha256"] == DACN_SHA256
    assert handoff["source"]["handoff_id"] == HANDOFF_ID


def test_inbox_lists_and_reads_only_safe_ids(shared):
    (shared / "inbox" / "bad name!.json").write_text("{}", encoding="utf-8")
    entries = list_inbox()
    assert [item["handoff_id"] for item in entries] == [HANDOFF_ID]
    assert entries[0]["case_id"] == "clinic" and entries[0]["revision"] == 0 and entries[0]["review_decision"] == "accept"
    assert read_inbox(HANDOFF_ID) == FIXTURE.read_bytes()
    for bad in ("../secrets", "a/b", "", "x" * 200):
        with pytest.raises(HandoffError):
            read_inbox(bad)
    with pytest.raises(HandoffError, match="Không tìm thấy"):
        read_inbox("missing")


def test_inbox_skips_oversized_packages(shared, monkeypatch):
    import eqcr.dacn_bridge as bridge
    monkeypatch.setattr(bridge, "MAX_PACKAGE_BYTES", 10)
    assert list_inbox() == []
    with pytest.raises(HandoffError, match="lớn hơn"):
        read_inbox(HANDOFF_ID)


def test_receipt_appends_events_and_ignores_repeats(shared):
    at = datetime(2026, 12, 1, 1, tzinfo=timezone.utc)
    write_receipt(HANDOFF_ID, "IMPORTED", package_sha256=DACN_SHA256, now=at)
    write_receipt(HANDOFF_ID, "IMPORTED", package_sha256=DACN_SHA256, now=at)
    review = {"actor": "Sang", "decision": "APPROVED", "recorded_at": at.isoformat()}
    write_receipt(HANDOFF_ID, "REVIEWED", actor="Sang", decision="APPROVED", review=review, now=at)
    receipt = read_receipt(HANDOFF_ID)
    assert [event["stage"] for event in receipt["events"]] == ["IMPORTED", "REVIEWED"]
    assert receipt["stage"] == "REVIEWED" and receipt["review"] == review and receipt["package_sha256"] == DACN_SHA256
    assert write_receipt("../x", "IMPORTED") is None
    assert write_receipt(HANDOFF_ID, "DONE") is None
    assert not list((shared / "receipts").glob("*.tmp"))


def test_optimizer_summary_keeps_counts_status_and_leading_groups():
    comparison = {"status": "PROPOSED_NOT_VERIFIED", "feasible_found": 5, "pareto": 2, "recommended_candidate": "B",
                  "search": {"status": "OPTIMAL", "backend": "EXHAUSTIVE"},
                  "comparison": [{"id": "A", "groups": [["C1", "C2", "C3"]]}, {"id": "B", "groups": [["C1"], ["C2", "C3"]]}]}
    assert optimizer_summary(comparison) == {
        "candidates": 2, "feasible_found": 5, "pareto": 2, "recommended_candidate": "B", "search_status": "OPTIMAL",
        "backend": "EXHAUSTIVE", "groups": [["C1"], ["C2", "C3"]], "status": "PROPOSED_NOT_VERIFIED",
    }


def test_studio_loads_from_query_and_opens_the_round_flow(shared, tmp_path, monkeypatch):
    """Loading from the inbox needs no upload; the compact DACN flow opens at step 2 of round 1."""
    monkeypatch.setattr(storage, "ARTIFACT_ROOT", tmp_path / "runs")
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=60)
    app.query_params["dacn_handoff"] = HANDOFF_ID
    app.run()
    assert not app.exception
    assert app.session_state["studio_dacn_handoff"]["package_sha256"] == DACN_SHA256
    assert app.session_state["studio_dacn_round"] == 1
    receipt = read_receipt(HANDOFF_ID)
    assert receipt["stage"] == "IMPORTED" and receipt["round"] == 1
    assert any("Rà soát (vòng 1)" in item.value for item in app.markdown)
