"""UI for direct model-authored Quantum groups, distinct from requirement extraction."""

from __future__ import annotations

from collections import Counter
import json

import streamlit as st

from . import ollama
from .studio_quantum_llm import canonical_groups, decide_partition, diagram_sources, propose_quanta, run_is_current
from .studio_review_ui import commit_revision


def run_quantum_analysis(architecture) -> None:
    """Called only by an explicit UI request, never by page load or regression defaults."""
    session = st.session_state
    session.studio_quantum_source = "LLM"
    session.studio_quantum_run = None
    session.studio_quantum_error = ""
    try:
        with st.spinner("Ollama đang đọc sơ đồ và đề xuất các nhóm Quantum…", show_time=True):
            run = propose_quanta(architecture, session.studio_weights, session.studio_ranking,
                                 session.get("studio_quantum_model", "qwen3:4b").strip())
        view = {"quantum_run": run, "quantum_reviews": {}, "quantum_source": "LLM"}
        if commit_revision(architecture, {"action": "LLM_QUANTUM_PROPOSED", "run_id": run["id"],
                                         "model": run["model"], "input_digest": run["input_digest"],
                                         "count": len(run["proposals"])}, view_updates=view):
            session.studio_quantum_run = run
            session.studio_quantum_reviews = {}
        else:
            session.studio_quantum_error = "Chưa lưu được checkpoint. Giữ raw run, chưa dùng để vẽ."
    except (ollama.OllamaError, ValueError, OSError) as exc:
        session.studio_quantum_error = str(exc)


def show_partition_controls(architecture, *, replay: bool = False) -> None:
    if replay:
        st.caption("Ca phát lại: phương án do bộ giải tạo từ fixture, không phải phân hoạch do LLM sinh.")
        return
    st.html('<span id="studio-quantum-llm" class="qs-anchor"></span>')
    with st.container(border=True):
        st.markdown("**Đề xuất Quantum trực tiếp từ sơ đồ**")
        st.caption("Tìm tối đa ba cách chia khác nhau qua tối đa năm lượt gọi model, kèm các nhóm trước để tránh lặp. Nhóm do LLM sinh; kiểm tra và điểm số do mã xác định.")
        model_panel, action_panel = st.columns([1, 2], vertical_alignment="bottom")
        model_panel.text_input("Model phân chia Quantum", value="qwen3:4b", max_chars=100, key="studio_quantum_model")
        if action_panel.button("Đề xuất Quantum bằng Ollama", type="primary", disabled=st.session_state.studio_pending):
            run_quantum_analysis(architecture)
            st.session_state.studio_analyzed = True
            st.rerun()
        st.radio("Nguồn phương án Quantum", ["SOLVER", "LLM"], horizontal=True, key="studio_quantum_source",
                 format_func=lambda value: "Bộ giải · exhaustive / CP-SAT" if value == "SOLVER" else "LLM đề xuất nhóm · kiểm tra và tính điểm")
        if error := st.session_state.get("studio_quantum_error"):
            st.error(error)
        run = st.session_state.get("studio_quantum_run")
        if run:
            state = "Cùng phiên bản sơ đồ" if run_is_current(architecture, run) else "Sơ đồ đã đổi / cần chạy lại"
            st.caption(f"{run['model']} · {len(run['proposals'])} bản nháp nhóm · {run['tokens']} token · {state} · {run['id']}")
            with st.expander("Prompt và nguồn của lượt phân chia Quantum"):
                st.write("Đầu vào gửi model gồm component, characteristics, requirement, SYNC/ASYNC, kho, hard constraints và ưu tiên hiện hành.")
                st.caption(f"{run['prompt_version']} · input SHA-256 {run['input_digest']} · response SHA-256 {run['response_sha256']}")
                if run.get("stages"):
                    st.dataframe([{"Lượt": stage["stage"], "Ưu tiên khám phá": stage["focus"],
                                   "Nguồn ưu tiên": stage["focus_provenance"], "Token": stage.get("tokens"),
                                   "Trạng thái": stage["status"]} for stage in run["stages"]], hide_index=True, width="stretch")
                st.download_button("Tải bản ghi phân chia LLM", json.dumps(run, ensure_ascii=False, indent=2),
                                   file_name=f"{run['id']}.json", mime="application/json")
        elif st.session_state.studio_quantum_source == "SOLVER":
            st.caption("Chưa chạy LLM phân chia Quantum trong phiên này. Kết quả của bộ giải được ghi riêng, không nhận là LLM sinh.")
        if st.session_state.studio_pending:
            st.caption("Sơ đồ đang sửa: bấm Phân tích Quantum bằng LLM ngay trên canvas để gửi đúng bản đang chỉnh.")


def show_partition_review(architecture) -> None:
    run = st.session_state.get("studio_quantum_run")
    if not run or not run_is_current(architecture, run):
        return
    with st.expander("Review cách chia Quantum do LLM đề xuất"):
        st.caption("Các nhóm đang vẽ là giả thuyết. Kiểm tra cấu trúc/hard constraints không xác nhận lập luận đúng nghĩa.")
        rows = {item["id"]: item for item in run["proposals"]}
        if not rows:
            st.info("Model trả danh sách rỗng; không thêm phương án từ fixture để đủ ba.")
            return
        identifier = st.selectbox("Proposal Quantum cần review", list(rows), key=f"quantum_review_picker_{run['id']}")
        row = rows[identifier]
        decision = st.session_state.get("studio_quantum_reviews", {}).get(identifier, {})
        payload = decision.get("applied") or row["payload"]
        if not isinstance(payload, dict):
            st.warning("Proposal không có cấu trúc object hợp lệ. Chạy lại LLM để lấy đề xuất mới.")
            return
        for key, label in (("title", "Tên phương án"), ("rationale", "Vì sao nhóm như vậy"), ("tradeoff", "Đánh đổi LLM nêu")):
            st.write(f"**{label}**")
            st.write(str(payload.get(key, "UNKNOWN")))
        for issue in row["issues"]:
            st.warning(issue)
        source_map = {item["id"]: item for item in diagram_sources(architecture)}
        for source_id in payload.get("evidence_ids", []):
            if source_id in source_map:
                with st.expander(f"Căn cứ {source_id}"):
                    data = source_map[source_id]["data"]
                    st.dataframe([{"Trường đầu vào": key, "Giá trị": json.dumps(value, ensure_ascii=False)} for key, value in data.items()],
                                 hide_index=True, width="stretch")
        groups = payload.get("groups", [])
        occurrences = Counter(item for group in groups if isinstance(group, list) for item in group if isinstance(item, str)) if isinstance(groups, list) else Counter()
        assigned = {item: f"Q{index}" for index, group in enumerate(groups, 1) if isinstance(group, list)
                    for item in group if isinstance(item, str) and occurrences[item] == 1} if isinstance(groups, list) else {}
        choices = ["Chưa gán", *[f"Q{index}" for index in range(1, len(architecture.components) + 1)]]
        with st.form(f"quantum_partition_review_{run['id']}_{identifier}"):
            mapping = st.data_editor([
                {"ID": component.id, "Component": component.name, "Quantum": assigned.get(component.id, "Chưa gán")}
                for component in architecture.components],
                disabled=["ID", "Component"], hide_index=True, width="stretch",
                column_config={"Quantum": st.column_config.SelectboxColumn(options=choices, required=True)})
            explanation = st.text_area("Giải thích cách nhóm Quantum sau review", value=str(payload.get("rationale", "")), max_chars=2000)
            tradeoff = st.text_area("Đánh đổi Quantum sau review", value=str(payload.get("tradeoff", "")), max_chars=2000)
            citations = st.multiselect("Căn cứ của phương án Quantum", list(source_map),
                                       default=[item for item in payload.get("evidence_ids", []) if item in source_map])
            actor = st.text_input("Người review Quantum", value="LOCAL_INTERACTIVE_REVIEWER", max_chars=100)
            rationale = st.text_area("Lý do quyết định Quantum", max_chars=1000)
            confirmed = st.checkbox("Tôi đã review cách nhóm, căn cứ và trade-off Quantum")
            action = st.selectbox("Quyết định Quantum", ["DEFER", "APPROVE", "CORRECT", "REJECT"],
                                  format_func=lambda value: {"DEFER": "Giữ lại để làm rõ", "APPROVE": "Đồng ý các nhóm LLM gốc",
                                                             "CORRECT": "Áp dụng các nhóm tôi đã sửa", "REJECT": "Từ chối phương án"}[value])
            submitted = st.form_submit_button("Lưu review Quantum và vẽ lại")
        if submitted:
            try:
                corrected_groups = [[item["ID"] for item in mapping if item["Quantum"] == group] for group in choices[1:]]
                corrected_groups = [group for group in corrected_groups if group]
                corrected = {**payload, "groups": corrected_groups, "evidence_ids": citations,
                             "rationale": explanation, "tradeoff": tradeoff}
                if action == "APPROVE" and (any(item["Quantum"] == "Chưa gán" for item in mapping)
                        or canonical_groups(architecture, corrected_groups) != canonical_groups(architecture, row["payload"]["groups"])
                        or citations != row["payload"].get("evidence_ids")
                        or explanation != row["payload"].get("rationale") or tradeoff != row["payload"].get("tradeoff")):
                    raise ValueError("Bạn đã chỉnh nhóm/căn cứ. Chọn Áp dụng các nhóm tôi đã sửa.")
                event = decide_partition(architecture, run, identifier, action=action, actor=actor,
                                         rationale=rationale, semantic_confirmed=confirmed, corrected=corrected)
                reviews = {**st.session_state.get("studio_quantum_reviews", {}), identifier: event}
                if commit_revision(architecture, event, view_updates={"quantum_reviews": reviews}):
                    st.session_state.studio_quantum_reviews = reviews
                    st.rerun()
            except (ValueError, KeyError) as exc:
                st.error(str(exc))
