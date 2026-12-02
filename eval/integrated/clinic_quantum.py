"""Exercise the Quantum Studio forms with the declared Clinic fixture review."""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys


quantum_root, bridge, handoff_id, fixture, output = sys.argv[1:]
sys.path.insert(0, quantum_root)

from streamlit.testing.v1 import AppTest

from eqcr import storage
from eqcr.dacn_bridge import read_inbox, read_receipt
from eqcr.dacn_handoff import parse_dacn_handoff
from eqcr.studio_hybrid import group_key


def main() -> None:
    plan = json.loads(Path(fixture).read_text(encoding="utf-8"))
    assert plan["mode"] == "PREPARED_FIXTURE"
    root = Path(bridge)
    storage.ARTIFACT_ROOT = Path(output) / "quantum-run"
    architecture, package = parse_dacn_handoff(read_inbox(handoff_id, root))
    app = AppTest.from_file(str(Path(quantum_root) / "app.py"), default_timeout=60)
    app.query_params["dacn_handoff"] = handoff_id
    app.run()
    assert not app.exception, str(app.exception)
    key = package["package_sha256"][:10] + "_r1"
    modes = {(item["from"], item["to"]): item["mode"] for item in plan["interactions"]}
    for index, edge in enumerate(architecture.interactions):
        if (edge.source, edge.target) in modes:
            app.radio(key=f"mode_{key}_{index}").set_value(modes[(edge.source, edge.target)])
    for item in plan["allocations"]:
        proposal = item["proposal"]
        app.selectbox(key=f"iso_{key}_{proposal}").select(item["iso"])
        app.multiselect(key=f"qc_{key}_{proposal}").set_value(item["components"])
        app.checkbox(key=f"qa_{key}_{proposal}").check()
    app.text_input(key=f"actor_{key}").input(plan["actor"])
    app.text_area(key=f"why_{key}").input(plan["quantumRationale"])
    app.checkbox(key=f"attest_{key}").check()
    next(button for button in app.button if button.label.startswith("Ghi review vòng 1")).click().run()
    assert not app.exception, str(app.exception)
    receipt = read_receipt(handoff_id, root)
    assert receipt and receipt["stage"] == "OPTIMIZED"
    optimizer = receipt["optimizer"]
    target = group_key(plan["selectedGroups"])
    selected = next(item for item in optimizer["options"] if group_key(item["groups"]) == target)
    next(widget for widget in app.selectbox if widget.label == "Phương án duyệt để chọn style").select(selected["id"])
    app.text_area(key="dacn_style_rationale_1").input(plan["partitionRationale"])
    next(button for button in app.button if button.label == "Duyệt phân hoạch và gửi sang Style").click().run()
    assert not app.exception, str(app.exception)
    receipt = read_receipt(handoff_id, root)
    assert receipt and receipt["stage"] == "PARTITION_SELECTED"
    selection = receipt["selection"]
    assert selection["candidate_id"] == selected["id"]
    artifact = root / "style-handoffs" / f"{selection['artifact_sha256']}.json"
    assert sha256(artifact.read_bytes()).hexdigest() == selection["artifact_sha256"]
    print(json.dumps({
        "selected": selected["id"], "leader": optimizer["recommended_candidate"], "backend": optimizer["backend"],
        "optimizationStatus": optimizer["search_status"], "feasibleFound": optimizer["feasible_found"],
    }))


if __name__ == "__main__":
    main()
