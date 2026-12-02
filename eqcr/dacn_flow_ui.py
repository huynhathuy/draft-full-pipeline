"""Compact Quantum Studio page for a DACN package: review round (steps 2–5) → candidates (step 6) → next round.

Each round: the local LLM suggests mapping, SYNC/ASYNC and quality (prefilled, never applied by
itself), the reviewer records the round, the solver (exhaustive / CP-SAT) and the LLM partition
proposals are combined into one candidate table, and the reviewer can loop back to step 2 with
the round's result as context for the next suggestions.
"""

from __future__ import annotations

from datetime import datetime, timezone

import streamlit as st

from . import ollama
from .dacn_bridge import optimizer_summary, read_receipt, write_receipt
from .dacn_handoff import HandoffError, can_start_quantum_review
from .dacn_handoff_ui import handoff_id_of, reset_to_example, show_package_picker
from .dacn_llm_assist import AssistError, edge_key, suggest
from .dacn_style import export_reviewed_partition, optimization_digest
from .quantum_tradeoff import Architecture, Preferences, analyze, hard_constraints
from .studio_evidence import evidence_blockers
from .studio_hybrid import combine, options, rows, tied_with_leader
from .studio_quality import ISO_EDITION, QualityCharacteristic
from .studio_quantum_llm import architecture_digest, propose_quanta

MAX_ROUNDS = 5
MAX_FEEDBACK_CHARS = 1500
NOT_SET = "Chưa xác nhận"


def _cross_sync(architecture: Architecture, groups) -> list[str]:
    where = {component: index for index, group in enumerate(groups) for component in group}
    return [f"{edge.source}→{edge.target}" for edge in architecture.interactions
            if edge.mode == "SYNC" and where.get(edge.source) != where.get(edge.target)]


def show_dacn_flow(commit_revision) -> None:
    session = st.session_state
    handoff = session.studio_dacn_handoff
    source = handoff["source"]
    round_no = session.setdefault("studio_dacn_round", 1)
    architecture: Architecture = session.architecture
    names = {item.id: item.name for item in architecture.components}

    st.markdown(f"### Quantum · ca **{source.get('case_id')}** · DACN rev {source.get('model_revision', '?')} · vòng {round_no}")
    st.caption(f"Gói {handoff_id_of(handoff) or 'tải lên'} · SHA-256 {handoff['package_sha256'][:16]}… · "
               f"{len(architecture.components)} component · {len(architecture.requirements)} requirement · "
               f"{len(architecture.interactions)} dependency · {len(handoff['quality_proposals'])} đề xuất chất lượng")
    with st.expander("Đổi gói DACN"):
        show_package_picker()
        if st.button("Về mẫu Ticket"):
            reset_to_example()
            st.rerun()
    if not can_start_quantum_review(handoff):
        st.error("DACN chưa chấp nhận đúng revision này. Accept ở DACN 4.4 rồi gửi lại.")
        return
    receipt = read_receipt(handoff_id_of(handoff))
    if receipt and receipt.get("package_sha256") == handoff["package_sha256"] and (receipt.get("round") or 0) > round_no:
        st.warning("Gói đã được xử lý ở vòng mới hơn. Tiếp tục từ phiên đang mở hoặc gửi gói mới từ DACN.")
        return

    review = session.get("studio_dacn_review")
    if review is None or review.get("round") != round_no:
        _review_round(architecture, handoff, round_no, names, commit_revision)
        return
    st.success(f"Bước 2–5 · vòng {round_no} đã review bởi {review['actor']} · "
               f"{review['changed_modes']} mode tương tác đổi · {review['approved_quality_count']} ánh xạ chất lượng áp dụng.")
    _candidates(architecture, handoff, round_no, names)


def _review_round(architecture: Architecture, handoff: dict, round_no: int, names: dict, commit_revision) -> None:
    session = st.session_state
    key = f"{handoff['package_sha256'][:10]}_r{round_no}"
    assist_all = session.setdefault("studio_dacn_assist", {})
    assist = assist_all.get(round_no)
    st.html('<span id="dacn-review" class="qs-anchor"></span>')
    st.markdown(f"#### Bước 2–5 · Rà soát (vòng {round_no})")
    left, right = st.columns([3, 2], vertical_alignment="center")
    left.caption("LLM gợi ý mapping, SYNC/ASYNC và đặc tính chất lượng; gợi ý chỉ điền sẵn vào form, bạn quyết định."
                  + (" Vòng này có kết quả vòng trước làm ngữ cảnh." if round_no > 1 else ""))
    if right.button("LLM gợi ý lại (Ollama)" if assist else "LLM gợi ý (Ollama)", type="primary", key=f"dacn_assist_{key}"):
        history = session.get("studio_dacn_history", [])
        with st.spinner("Ollama đang đọc requirement và component…", show_time=True):
            try:
                assist_all[round_no] = suggest(architecture, handoff, history[-1] if history else None,
                                               session.get("studio_quantum_model", "qwen3:4b"))
                session.studio_dacn_assist_error = None
            except (AssistError, ollama.OllamaError) as exc:
                session.studio_dacn_assist_error = str(exc)
        st.rerun()
    if error := session.get("studio_dacn_assist_error"):
        st.error(f"LLM chưa gợi ý được: {error}")
    hints = (assist or {}).get("suggestions", {"mapping": {}, "interactions": {}, "quality": {}})
    # Widgets keep what they showed first; a new suggestion gets fresh widgets so it can prefill them.
    form_key = f"{key}_{assist['id']}" if assist else key
    if assist:
        st.caption(f"Gợi ý từ {assist['model']} · {assist['elapsed_seconds']} s · {len(assist['issues'])} mục bị code loại"
                   + (f" · cảnh báo đầu vào: {', '.join(assist['input_flags'])}" if assist['input_flags'] else "")
                   + (f" · {hints.get('notes')}" if hints.get("notes") else ""))

    with st.form(f"dacn_round_{form_key}"):
        st.markdown("**2 · Requirement → component**")
        mapping = {}
        for requirement in architecture.requirements:
            hint = hints["mapping"].get(requirement.id)
            default = hint["component_ids"] if hint else requirement.component_ids
            mapping[requirement.id] = st.multiselect(f"{requirement.id} · {requirement.text}", list(names), default=default,
                                                     format_func=lambda c: f"{c} · {names[c]}", key=f"map_{form_key}_{requirement.id}",
                                                     help=f"LLM: {hint['rationale']}" if hint else None)
        st.markdown("**3 · SYNC / ASYNC**")
        modes = {}
        for index, edge in enumerate(architecture.interactions):
            hint = hints["interactions"].get(edge_key(index))
            default = hint["mode"] if hint else edge.mode
            modes[index] = st.radio(f"{edge_key(index)} · {names.get(edge.source)} → {names.get(edge.target)}", ["UNKNOWN", "SYNC", "ASYNC"],
                                    index=["UNKNOWN", "SYNC", "ASYNC"].index(default), horizontal=True, key=f"mode_{form_key}_{index}",
                                    help=(f"LLM ({', '.join(hint['evidence_ids']) or 'không căn cứ'}): {hint['rationale']}" if hint else edge.basis[:300]))
        st.markdown(f"**4 · Đặc tính chất lượng · {ISO_EDITION}**")
        quality = {}
        iso_options = [NOT_SET, *[item.value for item in QualityCharacteristic]]
        nfr_ids = {item.id for item in architecture.requirements if item.kind == "NFR"}
        for record in handoff["quality_proposals"]:
            qid = str(record.get("id"))
            hint = hints["quality"].get(qid)
            iso_default = hint["iso"] if hint and hint["iso"] in iso_options else NOT_SET
            cols = st.columns([2, 2, 1])
            iso = cols[0].selectbox(f"{qid} · {record.get('name', record.get('quality'))}", iso_options, index=iso_options.index(iso_default),
                                    key=f"iso_{form_key}_{qid}", help=f"LLM: {hint['rationale']}" if hint else record.get("goal"))
            comps = cols[1].multiselect("Component", list(names), key=f"qc_{form_key}_{qid}",
                                        default=(hint["component_ids"] if hint and hint["component_ids"] else [c for c in record.get("componentIds", []) if c in names]),
                                        format_func=lambda c: names[c])
            # A complete LLM suggestion (ISO characteristic + components + an NFR source) is pre-ticked so it reaches
            # the optimizer; without quality allocations every grouping costs 0 and the solver can only tie-break.
            # The reviewer can untick it; nothing is applied before the round is recorded.
            complete = bool(hint and hint["iso"] in iso_options[1:] and hint["component_ids"]
                            and any(str(s) in nfr_ids for s in record.get("sourceRequirementIds", [])))
            apply = cols[2].checkbox("Áp dụng", key=f"qa_{form_key}_{qid}", value=complete,
                                     help="LLM gợi ý đủ căn cứ nên được chọn sẵn; bỏ chọn để giữ UNRESOLVED." if complete else None)
            quality[qid] = (record, iso, comps, apply)
        rules = hard_constraints(architecture)
        st.markdown("**5 · Ràng buộc cứng**")
        st.caption(f"{len(rules)} ràng buộc cứng hiện hành; không suy ra từ dependency DACN. {len(evidence_blockers(architecture))} căn cứ cần review lại.")
        actor = st.text_input("Người review", key=f"actor_{form_key}", max_chars=100)
        rationale = st.text_area("Lý do", key=f"why_{form_key}", max_chars=1000, height=70)
        attested = st.checkbox("Tôi đã kiểm tra mapping, mode tương tác và đặc tính phía trên", key=f"attest_{form_key}")
        submitted = st.form_submit_button(f"Ghi review vòng {round_no} · chạy bộ giải", type="primary")
    if submitted:
        _apply_round(architecture, handoff, round_no, mapping, modes, quality, actor, rationale, attested, hints, commit_revision)


def _apply_round(architecture, handoff, round_no, mapping, modes, quality, actor, rationale, attested, hints, commit_revision) -> None:
    session = st.session_state
    if not actor.strip() or not rationale.strip() or not attested:
        st.error("Cần người review, lý do và xác nhận đã kiểm tra.")
        return
    kinds = {item.id: item.kind for item in architecture.requirements}
    data = architecture.model_dump(mode="json")
    for requirement in data["requirements"]:
        requirement["component_ids"] = list(dict.fromkeys(mapping[requirement["id"]]))
    changed_modes = 0
    for index, edge in enumerate(data["interactions"]):
        if modes[index] != edge["mode"]:
            changed_modes += 1
            hint = hints["interactions"].get(edge_key(index))
            cited = f" (LLM gợi ý, căn cứ {', '.join(hint['evidence_ids'])})" if hint and hint["mode"] == modes[index] else ""
            edge["mode"] = modes[index]
            edge["basis"] = f"{edge['basis']} | Vòng {round_no}: reviewer chọn {modes[index]}{cited}."[-600:]
            if modes[index] != "SYNC":
                edge["local_transaction"] = False
    approved = 0
    for qid, (record, iso, comps, apply) in quality.items():
        if not apply:
            continue
        nfr = [s for s in map(str, record.get("sourceRequirementIds", [])) if kinds.get(s) == "NFR"]
        if iso == NOT_SET or not comps or not nfr:
            st.error(f"{qid}: cần đặc tính ISO, component và một nguồn NFR để áp dụng; bỏ chọn Áp dụng để giữ UNRESOLVED.")
            return
        for requirement in data["requirements"]:
            if requirement["id"] in nfr:
                existing = next((a for a in requirement["quality_allocations"] if a["characteristic"] == iso), None)
                if existing:
                    existing["component_ids"] = list(dict.fromkeys([*existing["component_ids"], *comps]))
                else:
                    requirement["quality_allocations"].append({"characteristic": iso, "component_ids": comps, "source_quote": requirement["text"]})
        approved += 1
    try:
        changed = Architecture.model_validate(data)
    except ValueError as exc:
        st.error(f"Không áp dụng được: {exc}")
        return
    record = {"round": round_no, "actor": actor.strip(), "rationale": rationale.strip(), "recorded_at": datetime.now(timezone.utc).isoformat(),
              "decision": "APPROVED" if approved == len(quality) else "APPROVED_WITH_DEFERRED_ITEMS", "provenance": "HUMAN_DECISION",
              "changed_modes": changed_modes, "approved_quality_count": approved, "deferred_quality_count": len(quality) - approved,
              "llm_assist_used": bool(hints.get("mapping") or hints.get("interactions") or hints.get("quality")),
              "package_sha256": handoff["package_sha256"]}
    if not commit_revision(changed, {"action": "DACN_ROUND_REVIEW", **record, "before": architecture.model_dump(mode="json"),
                                     "after": changed.model_dump(mode="json")}, view_updates={"dacn_handoff": handoff, "dacn_handoff_review": record}):
        return
    session.architecture = changed
    session.studio_dacn_review = record
    session.studio_quantum_run = None
    write_receipt(handoff_id_of(handoff), "REVIEWED", package_sha256=handoff["package_sha256"], round=round_no,
                  actor=record["actor"], decision=record["decision"],
                  review={k: record[k] for k in ("actor", "decision", "recorded_at", "approved_quality_count", "deferred_quality_count", "changed_modes", "round")})
    st.rerun()


def _start_next_round(architecture: Architecture, handoff: dict, round_no: int, entry: dict, feedback: str) -> None:
    """Close this round with the reviewer's feedback, open the next one at step 2 and let the LLM suggest again."""
    session = st.session_state
    entry["reviewer_feedback"] = feedback.strip()[:MAX_FEEDBACK_CHARS]
    next_round = round_no + 1
    session.studio_dacn_round = next_round
    session.studio_dacn_review = None
    session.studio_quantum_run = None
    session.studio_dacn_assist_error = None
    write_receipt(handoff_id_of(handoff), "ROUND_STARTED", package_sha256=handoff["package_sha256"], round=next_round,
                  reason=(entry["reviewer_feedback"][:300] or None))
    with st.spinner(f"Ollama đang rà soát lại cho vòng {next_round}…", show_time=True):
        try:
            session.setdefault("studio_dacn_assist", {})[next_round] = suggest(
                architecture, handoff, entry, session.get("studio_quantum_model", "qwen3:4b"))
        except (AssistError, ollama.OllamaError) as exc:
            session.studio_dacn_assist_error = str(exc)
    st.rerun()


def _candidates(architecture: Architecture, handoff: dict, round_no: int, names: dict) -> None:
    session = st.session_state
    preferences: Preferences = session.get("studio_weights", Preferences())
    ranking = session.get("studio_ranking", "SYNC_FIRST")
    st.html('<span id="dacn-candidates" class="qs-anchor"></span>')
    st.markdown(f"#### Bước 6 · Phương án Quantum (bộ giải + LLM) · vòng {round_no}")
    solver_key = (architecture_digest(architecture), preferences.vector, ranking)
    try:
        cached = session.get("studio_dacn_solver")
        if cached is None or cached[0] != solver_key:
            cached = (solver_key, analyze(architecture, preferences, ranking=ranking))
            session.studio_dacn_solver = cached
        solver = cached[1]
    except ValueError as exc:
        st.error(f"Bộ giải dừng: {exc}")
        return
    run = session.get("studio_quantum_run")
    cols = st.columns([3, 2], vertical_alignment="center")
    cols[0].caption("Bộ giải (vét cạn ≤8 component, CP-SAT 9–50) cho đảm bảo tìm kiếm; LLM thêm cách nhóm có giải thích. Cùng một hàm chấm điểm cho cả hai.")
    if cols[1].button("Thêm phương án từ LLM (Ollama)", key=f"dacn_llm_partition_r{round_no}", disabled=bool(run)):
        with st.spinner("Ollama đang đề xuất cách nhóm Quantum…", show_time=True):
            try:
                session.studio_quantum_run = propose_quanta(architecture, preferences, ranking, session.get("studio_quantum_model", "qwen3:4b"))
                session.studio_quantum_error = ""
            except (ollama.OllamaError, ValueError, OSError) as exc:
                session.studio_quantum_error = str(exc)
        st.rerun()
    if error := session.get("studio_quantum_error"):
        st.warning(f"LLM chưa đề xuất được: {error}")
    result = combine(architecture, preferences, ranking, solver, session.get("studio_quantum_run"), session.get("studio_quantum_reviews", {}))
    if not result.analysis.ranked:
        st.error("Không có phương án thỏa mọi ràng buộc cứng (INFEASIBLE trong tập đã xét).")
        return
    leader = result.analysis.ranked[0]
    origin = result.origins.get(leader.id, {}).get("origin", "SOLVER")
    crossing = _cross_sync(architecture, leader.groups)
    st.success(f"Đề xuất vòng {round_no}: **{leader.id}** · " + " | ".join(", ".join(names[c] for c in g) for g in leader.groups)
               + f" · điểm {leader.score(preferences)} · nguồn {origin}" + (f" · SYNC qua ranh giới: {', '.join(crossing)}" if crossing else ""))
    tied = tied_with_leader(result)
    if tied > 1:
        st.warning(f"{tied} phương án hòa chi phí với phương án dẫn đầu (vector {dict(zip(('SYNC', 'dữ liệu', 'ASYNC', 'rải', 'trộn'), leader.vector))}); "
                   "bộ giải chỉ chọn theo số nhóm ít hơn. Hãy áp dụng đặc tính chất lượng hoặc chỉ định ASYNC ở bước 3–4 để toán phân biệt được.")
    st.dataframe(rows(result, preferences, names), hide_index=True, width="stretch")
    llm = result.summary
    st.caption(f"Tìm kiếm: {result.analysis.search['backend']} · {result.analysis.search.get('status')} · phạm vi {result.analysis.search['frontier_scope']} · "
               f"LLM: {llm['llm_valid']}/{llm['llm_proposed']} cách nhóm hợp lệ, {len(llm['agreements'])} trùng bộ giải, {len(llm['llm_only'])} chỉ LLM tìm thấy. "
               "Điểm là chi phí thiết kế, chưa phải số đo vận hành.")

    comparison = {"status": "PROPOSED_NOT_VERIFIED", "comparison": [{"id": item.id, "groups": [list(g) for g in item.groups]} for item in result.analysis.ranked],
                  "feasible_found": len(result.analysis.feasible), "pareto": len(result.analysis.frontier),
                  "recommended_candidate": leader.id, "search": result.analysis.search}
    round_review = session.studio_dacn_review
    summary = {**optimizer_summary(comparison), "round": round_no, "leader_origin": origin, "llm_valid": llm["llm_valid"],
               "llm_agrees_with_leader": llm["llm_agrees_with_leader"], "cross_quantum_sync": crossing,
               "tied_with_leader": tied, "options": options(result, preferences, names, ranking=ranking),
               "reviewed_at": round_review["recorded_at"]}
    summary["style_source_sha256"] = optimization_digest(architecture, summary)
    receipt = write_receipt(handoff_id_of(handoff), "OPTIMIZED", package_sha256=handoff["package_sha256"], round=round_no,
                            recommended_candidate=leader.id, candidates=summary["candidates"], optimizer=summary)
    if receipt and receipt.get("round") == round_no:
        _select_for_style(architecture, handoff, receipt, round_review["actor"], summary["options"])

    history = session.setdefault("studio_dacn_history", [])
    entry = {"round": round_no, "leading_candidate": {"id": leader.id, "groups": [list(g) for g in leader.groups],
             "score": leader.score(preferences), "origin": origin}, "cross_quantum_sync_edges": crossing,
             "reviewer_rationale": session.studio_dacn_review.get("rationale")}
    history[:] = [item for item in history if item["round"] != round_no] + [entry]
    if len(history) > 1:
        st.dataframe([{"Vòng": h["round"], "Dẫn đầu": h["leading_candidate"]["id"], "Điểm": h["leading_candidate"]["score"],
                       "Nguồn": h["leading_candidate"]["origin"], "SYNC qua ranh giới": ", ".join(h["cross_quantum_sync_edges"]) or "–"}
                      for h in history], hide_index=True, width="stretch")
    if round_no < MAX_ROUNDS:
        with st.form(f"dacn_loop_form_{round_no}"):
            st.markdown(f"**↻ Góp ý cho vòng {round_no + 1}** · quay lại bước 2: LLM đọc góp ý và kết quả này, gợi ý lại; bạn chỉnh tiếp trong form.")
            feedback = st.text_area("Ý kiến của bạn", key=f"dacn_feedback_{round_no}", max_chars=MAX_FEEDBACK_CHARS, height=90,
                                    placeholder="Ví dụ: REL1 nên ASYNC vì thông báo có thể gửi sau; tách Kiểm soát truy cập khỏi Quản lý lịch hẹn.")
            again = st.form_submit_button(f"↻ Vòng {round_no + 1}: LLM rà soát lại theo góp ý", type="primary")
        if again:
            _start_next_round(architecture, handoff, round_no, entry, feedback)
    if round_no >= MAX_ROUNDS:
        st.caption(f"Đã đạt {MAX_ROUNDS} vòng; kết quả vòng này là bản cuối.")


def _select_for_style(architecture: Architecture, handoff: dict, receipt: dict, actor: str, candidates: list[dict]) -> None:
    round_no = receipt["round"]
    if selection := receipt.get("selection"):
        st.success(f"Đã gửi phương án {selection['candidate_id']} sang DACN 4.6.")
    labels = {item["id"]: f"{item['id']} · {len(item['groups'])} Quantum · điểm {item['score']}" for item in candidates}
    with st.form(f"dacn_style_selection_{round_no}"):
        candidate = st.selectbox("Phương án duyệt để chọn style", list(labels), index=None, format_func=labels.get)
        rationale = st.text_area("Lý do chọn phân hoạch", max_chars=1500, key=f"dacn_style_rationale_{round_no}")
        submit = st.form_submit_button("Duyệt phân hoạch và gửi sang Style")
    if submit:
        if candidate is None:
            st.error("Hãy chọn một phương án và nhập lý do.")
            return
        try:
            export_reviewed_partition(architecture, handoff, round_no=round_no, candidate_id=candidate, actor=actor, rationale=rationale)
        except HandoffError as exc:
            st.error(str(exc))
        else:
            st.rerun()
