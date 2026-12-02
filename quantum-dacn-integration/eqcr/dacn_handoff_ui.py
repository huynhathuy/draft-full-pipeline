"""Loading a DACN package into Quantum Studio: from the shared inbox, from ``?dacn_handoff=``, or by upload.

The review of a loaded package is in dacn_flow_ui.py. Loading writes an IMPORTED receipt, a
package Quantum refuses writes REJECTED, so the DACN 4.5 screen can follow without asking.
"""

from __future__ import annotations

import json

import streamlit as st

from .dacn_bridge import MAX_PACKAGE_BYTES, list_inbox, read_inbox, valid_handoff_id, write_receipt
from .dacn_handoff import HandoffError, parse_dacn_handoff
from .quantum_example import ticket_example

_ROUND_KEYS = ("studio_dacn_review", "studio_dacn_assist_error", "studio_quantum_error")


def handoff_id_of(handoff: dict | None) -> str | None:
    value = ((handoff or {}).get("source") or {}).get("handoff_id")
    return value if valid_handoff_id(value) else None


def _fresh_session(architecture, handoff) -> None:
    session = st.session_state
    session.architecture = architecture
    session.studio_dacn_handoff = handoff
    for key in _ROUND_KEYS:
        session[key] = None
    session.studio_dacn_round = 1
    session.studio_dacn_history = []
    session.studio_dacn_assist = {}
    session.studio_analyzed = False
    session.studio_pending = False
    session.studio_quantum_run = None
    session.studio_quantum_reviews = {}
    session.studio_quantum_source = "SOLVER"
    session.studio_layout = {}
    session.editor_version = session.get("editor_version", 0) + 1


def load_package(raw: bytes, origin: str) -> None:
    """Parse one package and start a new Studio session with it; errors are shown, never raised."""
    session = st.session_state
    try:
        if len(raw) > MAX_PACKAGE_BYTES:
            raise HandoffError(f"Gói lớn hơn {MAX_PACKAGE_BYTES} bytes.")
        architecture, parsed = parse_dacn_handoff(raw)
    except (HandoffError, ValueError, TypeError, KeyError) as exc:
        session.studio_dacn_load_error = f"Không nạp được gói DACN ({origin}): {exc}"
        try:
            hinted = json.loads(raw.decode("utf-8")).get("source", {}).get("handoff_id")
        except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
            hinted = None
        write_receipt(hinted, "REJECTED", reason=str(exc)[:500])
        return
    session.studio_dacn_load_error = None
    _fresh_session(architecture, parsed)
    write_receipt(handoff_id_of(parsed), "IMPORTED", package_sha256=parsed["package_sha256"], round=1)


def reset_to_example() -> None:
    session = st.session_state
    _fresh_session(ticket_example(), None)
    session.studio_dacn_load_error = None


def auto_load_from_query() -> None:
    """``?dacn_handoff=<id>`` (set by the DACN 4.5 screen) loads that package once per session."""
    session = st.session_state
    requested = st.query_params.get("dacn_handoff")
    if not valid_handoff_id(requested) or session.get("studio_dacn_auto_loaded") == requested:
        return
    session.studio_dacn_auto_loaded = requested
    if handoff_id_of(session.get("studio_dacn_handoff")) == requested:
        return
    try:
        load_package(read_inbox(requested), "thư mục bàn giao")
    except HandoffError as exc:
        session.studio_dacn_load_error = str(exc)


def show_package_picker() -> None:
    session = st.session_state
    if error := session.get("studio_dacn_load_error"):
        st.error(error)
    inbox = list_inbox()
    current = handoff_id_of(session.get("studio_dacn_handoff"))
    if inbox:
        labels = {item["handoff_id"]: (f"{item['case_id']} · rev {item['revision']} · run {item['run_id']} · "
                                       f"{item['exported_at'][:19].replace('T', ' ')} · DACN review {item['review_decision'] or 'NOT_RECORDED'}")
                  for item in inbox}
        choice = st.selectbox("Gói DACN đang chờ (gửi trực tiếp từ DACN)", list(labels), format_func=labels.get,
                              index=list(labels).index(current) if current in labels else 0, key="dacn_inbox_choice")
        if choice == current:
            st.caption("✓ Gói này đang được dùng.")
        elif st.button("Nạp gói đã chọn", type="primary", key="dacn_inbox_load"):
            try:
                load_package(read_inbox(choice), "thư mục bàn giao")
            except HandoffError as exc:
                session.studio_dacn_load_error = str(exc)
            st.rerun()
    else:
        st.caption("Chưa có gói nào trong thư mục bàn giao. Bấm “Send to Quantum” ở DACN 4.5, hoặc nạp file JSON.")
    uploaded = st.file_uploader("Hoặc nạp file gói DACN JSON", type=["json"], key="dacn_quantum_handoff_upload")
    if uploaded is not None and st.button("Nạp file đã chọn", key="dacn_quantum_handoff_load"):
        load_package(uploaded.getvalue(), "file tải lên")
        st.rerun()


def show_dacn_handoff_ui() -> None:
    """The import box above the sample Studio, when no DACN package is loaded."""
    with st.expander("Kết nối DACN → Quantum Studio", expanded=True):
        st.caption("Nạp gói từ Component Model Studio. Component và quan hệ vẫn là đề xuất; mode tương tác chưa khai báo giữ UNKNOWN.")
        show_package_picker()
        st.info("Luồng: DACN accept → Send to Quantum → rà soát (LLM gợi ý) → phương án bộ giải + LLM → lặp lại nếu cần.")
