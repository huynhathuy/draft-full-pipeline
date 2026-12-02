"""Read-only presentations of the Studio's existing analysis and review data."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from html import escape


def constraint_subject(rule, architecture, names: dict[str, str]) -> str:
    if rule.kind == "KEEP_SHARED":
        return architecture.stores[rule.index].name
    separator = " → " if rule.kind == "LOCAL_TRANSACTION" else " / "
    return separator.join(names[item] for item in rule.components)


def conflict_evidence(conflict, architecture, names: dict[str, str]) -> str:
    kinds = {"KEEP_APART": "Bắt buộc tách", "LOCAL_TRANSACTION": "Giao dịch cục bộ", "KEEP_SHARED": "Kho giữ chung"}
    path = " ↔ ".join(names[item] for item in (conflict.path[0][0], *(edge[1] for edge in conflict.path)))
    rows = []
    for rule in (*dict.fromkeys(edge[2] for edge in conflict.path), conflict.separation):
        subject = constraint_subject(rule, architecture, names)
        rows.append(f'<li><strong>{escape(kinds[rule.kind])} · {escape(subject)}</strong><q>{escape(rule.basis)}</q></li>')
    return f"""
    <article class="qs-card">
        <h3>Chuỗi bắt buộc cùng Quantum</h3>
        <p>{escape(path)}</p>
        <ul class="qs-evidence-list">{"".join(rows)}</ul>
    </article>
    """


def tag(value: object, tone: str = "neutral") -> str:
    return f'<span class="qs-tag qs-tag--{tone}">{escape(str(value))}</span>'


def requirement_origin(requirement) -> str:
    provenance = requirement.generation
    if provenance is None:
        return ""
    state = "LLM giả lập" if requirement.matches_generated_input else "Đã chỉnh từ LLM"
    label = f"{state} · {provenance.model}"
    source = f"{provenance.case_id}/{provenance.proposal_number} · SHA-256 {provenance.response_sha256}"
    return f'<span class="qs-tag" title="{escape(source)}">{escape(label)}</span>'


def diagram_header(architecture, *, example: bool, analyzed: bool, pending: bool, feasible: bool,
                   replay: str | None = None, review_required: bool = False,
                   inference: dict | None = None, pending_proposals: int = 0, no_valid_proposals: bool = False) -> str:
    name = f"Mô phỏng {replay}" if replay else "Ticket Support" if example else "Sơ đồ đang chỉnh"
    status = "Chờ phân tích"
    if pending:
        status = "Có thay đổi chưa phân tích"
    elif review_required:
        status = "Cần review lại căn cứ nguồn"
    elif no_valid_proposals:
        status = "Chưa có đề xuất Quantum hợp lệ"
    elif analyzed:
        status = "Có kết quả phân tích" if feasible else "Không có phương án khả thi"
    status_tone = "warn" if pending or review_required or no_valid_proposals or analyzed and not feasible else "accent" if analyzed else "neutral"
    links = ['<a href="#studio-diagrams">Không gian kiến trúc</a>']
    if not replay:
        links.append('<a href="#studio-live">LLM & Human Review</a>')
    if analyzed and not pending:
        if any(item.kind == "NFR" for item in architecture.requirements):
            links.append('<a href="#studio-quality">Ánh xạ chất lượng</a>')
        if feasible:
            links.append('<a href="#studio-trace">Truy vết</a>')
    links.append('<a href="#studio-lab">Kiểm chứng & lịch sử</a>')
    counters = "".join(
        f'<div><dt>{label}</dt><dd>{value}</dd></div>'
        for label, value in (
            ("Component", len(architecture.components)), ("Kho", len(architecture.stores)),
            ("Requirement", len(architecture.requirements)),
        )
    )
    llm_note = f"{pending_proposals} đề xuất chờ review" if pending_proposals else "Chạy model trên yêu cầu của bạn"
    llm_state = tag(f"{inference['model']} · Đã nhận phản hồi", "accent") if inference else tag("LLM chưa chạy trong phiên", "neutral")
    return f"""
    <header class="qs-header">
        <div class="qs-header-context"><span class="qs-brand"><span class="qs-brand-mark" aria-hidden="true">Q</span> EQCR / QAME</span>
        <span class="qs-project">{escape(name)} {tag(status, status_tone)}</span></div>
        <div class="qs-header-main">
            <div><p class="qs-eyebrow">ARCHITECTURE WORKBENCH</p><h1>Quantum Studio<span>.</span></h1>
            <p>Từ component đến Quantum. Mỗi lựa chọn đều có căn cứ.</p></div>
            <dl class="qs-header-counts">{counters}</dl>
        </div>
        <nav class="qs-nav" aria-label="Đi tới phần">{"".join(links)}</nav>
    </header>
    <div class="qs-workflow" aria-label="Cách chạy demo">
        <a href="#studio-diagrams"><span class="qs-step">01</span><div><strong>Dựng đầu vào</strong><p>Component · requirement · SYNC / ASYNC</p></div></a>
        <a href="{'#studio-lab' if replay else '#studio-live'}"><span class="qs-step">02</span><div><strong>Phân tích & review</strong><p>{escape(llm_note)}</p></div></a>
        <a href="{'#studio-tradeoffs' if analyzed and not pending else '#studio-diagrams'}"><span class="qs-step">03</span><div><strong>Chọn Quantum</strong><p>So sánh chi phí và đánh đổi giữa các phương án</p></div></a>
    </div>
    <div class="qs-session-line">{llm_state}<span>Đề xuất kiến trúc cần review · Chất lượng vận hành chưa đo</span></div>
    """


def section_heading(number: str, title: str, description: str, *, anchor: str = "") -> str:
    identifier = f' id="{escape(anchor, quote=True)}"' if anchor else ""
    return f'<div class="qs-section"{identifier}><span class="qs-section-number">{escape(number)}</span><div><h2>{escape(title)}</h2><p>{escape(description)}</p></div></div>'


def inference_receipt(run: dict) -> str:
    """Present recorded inference metadata without implying semantic acceptance."""
    return f'''<article class="qs-inference">
        <div class="qs-card-top"><span class="qs-eyebrow">PHẢN HỒI OLLAMA</span>{tag("LLM_PROPOSAL · Bản gốc", "neutral")}</div>
        <div class="qs-inference-main"><strong>{escape(run['model'])}</strong><span>{len(run['proposals'])} đề xuất</span><span>{run['tokens']} token</span></div>
        <p>Ollama {escape(run['ollama_version'])} · {escape(run.get('prompt_version', 'LEGACY'))} · {escape(run['recorded_at'])}</p>
        <p class="qs-code">{escape(run['id'])}</p>
    </article>'''


def iso_evidence(requirement, suggestions, mentions, confirmed, names: dict[str, str], *, simulation: bool = False) -> str:
    signals = "".join(
        f'<li><strong>{escape(label.value)}</strong><q>{escape(quote)}</q></li>'
        for label, quote in suggestions.items()
    )
    named = "".join(f'<li><strong>{escape(names[item])}</strong><q>{escape(quote)}</q></li>'
                    for item, quote in mentions.items())
    scope = "".join(tag(names[item], "accent") for item in requirement.component_ids)
    allocations = "".join(
        f'<li><strong>{escape(label.value)}</strong><span class="qs-muted">'
        f'{escape(", ".join(names[item] for item in item_allocation.component_ids))}</span>'
        f'{f"<q>{escape(item_allocation.source_quote)}</q>" if item_allocation.source_quote else ""}</li>'
        for label, item_allocation in confirmed.items()
    )
    heading = "Ánh xạ trong mô phỏng" if simulation else "Ánh xạ đã xác nhận"
    state = tag("Đang áp dụng trong mô phỏng" if simulation else "Đã lưu ánh xạ", "accent") if confirmed else tag("Chờ xác nhận", "warn")
    model_suggestion = requirement.model_suggestion
    model_line = ""
    if model_suggestion:
        label, quote = model_suggestion
        model_line = (f'<h4>Đề xuất nhãn từ Ollama</h4><ul class="qs-evidence-list">'
                      f'<li><strong>{escape(label.value)}</strong><q>{escape(quote)}</q></li></ul>')
    elif requirement.matches_generated_input and requirement.generation.characteristic:
        model_line = (f'<h4>Nhãn Ollama cần kiểm tra</h4><p class="qs-muted">'
                      f'{escape(requirement.generation.characteristic.value)} · Đoạn trích không khớp requirement.</p>')
    return f"""
    <div class="qs-evidence-grid">
        <article class="qs-card qs-source">
            <div class="qs-card-top"><span class="qs-code">{escape(requirement.id)}</span><div class="qs-tags">{requirement_origin(requirement)}{state}</div></div>
            <h3>Requirement gốc</h3>
            <blockquote>{escape(requirement.text)}</blockquote>
            <h4>Phạm vi component khai báo</h4>
            {f'<div class="qs-tags qs-scope">{scope}</div>' if scope else '<p class="qs-muted">Chưa chọn trực tiếp trong requirement.</p>'}
            <h4>Component có tên trong nguồn</h4>
            {f'<ul class="qs-evidence-list">{named}</ul>' if named else '<p class="qs-muted">Văn bản chưa ghi tên hoặc mã component.</p>'}
        </article>
        <article class="qs-card">
            <h3>Đề xuất từ văn bản</h3>
            {model_line}
            <h4>Tín hiệu từ quy tắc văn bản</h4>
            {f'<ul class="qs-evidence-list">{signals}</ul>' if signals else '<p class="qs-muted">Chưa tìm thấy đoạn khớp. Bạn có thể chọn nhãn bên dưới.</p>'}
            <h4>{heading}</h4>
            {f'<ul class="qs-evidence-list">{allocations}</ul>' if allocations else '<p class="qs-muted">Xem tuyến bên dưới rồi xác nhận để đưa đặc tính vào phân nhóm.</p>'}
        </article>
    </div>
    """


def iso_route_preview(component_ids, names, plans, *, origin: str, applied: bool, simulation: bool = False) -> str:
    applied_label = "Đang dùng trong mô phỏng" if simulation else "Đã xác nhận"
    state = tag(applied_label if applied else "Xem trước", "accent" if applied else "warn")
    if not component_ids:
        body = '<p class="qs-muted">Chọn component phụ trách để xem Quantum chứa component đó.</p>'
    elif not plans:
        body = '<p class="qs-muted">Chưa có phân hoạch khả thi để xác định Quantum.</p>'
    else:
        headers = "".join(
            f'<th scope="col">{escape(" · ".join(plan["label"].split(" · ")[:2]))}</th>' for plan in plans
        )
        rows = []
        for component_id in component_ids:
            cells = "".join(f'<td>{tag(plan["assignment"].get(component_id, "Chưa xếp"), "accent")}</td>'
                            for plan in plans)
            rows.append(f'<tr><th scope="row">{escape(names[component_id])}</th>{cells}</tr>')
        body = f"""
        <div class="qs-scroll qs-scope" tabindex="0" role="region" aria-label="Bảng vị trí Quantum theo phương án">
            <table><thead><tr><th scope="col">Component phụ trách</th>{headers}</tr></thead>
            <tbody>{"".join(rows)}</tbody></table>
        </div>
        """
    explanation = "Vị trí theo các phương án đang xem."
    if not applied:
        explanation += " Xác nhận đặc tính sẽ tính lại cách phân nhóm."
    return f"""
    <div class="qs-matrix">
        <div class="qs-card-top"><h3>Tuyến ánh xạ component → Quantum</h3>{state}</div>
        <p class="qs-muted">{escape(origin)}. {escape(explanation)}</p>
        {body}
    </div>
    """


def cost_matrix(axes, weights, candidates, slots: str) -> str:
    headings = "".join(f'<th scope="col">{slot} <span>{escape(item.id)}</span></th>'
                       for slot, item in zip(slots, candidates, strict=True))
    rows = []
    baseline = candidates[0]
    for index, (name, weight) in enumerate(zip(axes, weights, strict=True)):
        cells = []
        for candidate in candidates:
            units = candidate.vector[index]
            diff = units - baseline.vector[index]
            change = tag(f"{diff:+d}", "better" if diff < 0 else "worse") if diff else ""
            cells.append(f"<td><span>{units}</span> {change}</td>")
        rows.append(f'<tr><th scope="row"><span aria-hidden="true" class="qs-dot qs-axis-{index}"></span>'
                    f'{escape(name)}</th><td>×{weight}</td>{"".join(cells)}</tr>')
    return f"""
    <div class="qs-matrix">
        <h3>Ma trận chi phí</h3>
        <p class="qs-muted">Mỗi ô ghi số đơn vị và chênh lệch so với A. Thanh trong từng thẻ biểu diễn số điểm sau khi nhân hệ số.</p>
        <div class="qs-scroll" tabindex="0" role="region" aria-label="Cuộn ma trận chi phí nếu cần">
            <table><thead><tr><th scope="col">Tiêu chí</th><th scope="col">Hệ số</th>{headings}</tr></thead>
            <tbody>{"".join(rows)}</tbody></table>
        </div>
    </div>
    """


def candidate_card(slot, candidate, *, baseline, axes, weights, points, plan, names, ranked, frontier, displayed, dominator, scale, interval=None, frontier_scope="GLOBAL"):
    profile = "".join(
        f'<li><span class="qs-code">{escape(group["id"])}</span><span>'
        f'{escape(", ".join(names[item] for item in group["components"]))}</span></li>'
        for group in plan["groups"]
    )
    weighted = [units * weight for units, weight in zip(candidate.vector, weights, strict=True)]
    total = sum(weighted)
    bars = "".join(
        f'<span class="qs-cost-segment qs-axis-{index}" style="flex-basis:{100 * value / scale:.2f}%"></span>'
        for index, value in enumerate(weighted) if value
    )
    bars_label = ", ".join(f"{axis} {value} điểm" for axis, value in zip(axes, weighted, strict=True))
    label = ("Không trội trong tập tìm" if frontier else "Đã có phương án trội") if frontier_scope == "FOUND_POOL" else "Pareto" if frontier else "Ngoài Pareto"
    status = tag(label, "accent" if frontier else "neutral")
    if ranked:
        status += tag("Xếp đầu", "accent")
    if displayed:
        status += tag("Đang vẽ", "accent")
    notes = ""
    if candidate.id != baseline.id:
        score_delta = total - sum(units * weight for units, weight in zip(baseline.vector, weights, strict=True))
        changes = "".join(
            tag(f"{axis} {delta:+d}", "better" if delta < 0 else "worse")
            for axis, before, after in zip(axes, baseline.vector, candidate.vector, strict=True)
            if (delta := after - before)
        )
        notes = f'<div class="qs-trade"><h4>So với A · {escape(baseline.id)} · {score_delta:+d} điểm</h4>'
        notes += f'<div class="qs-tags">{changes or tag("Cùng bộ chi phí")}</div></div>'
    if dominator:
        criteria = "các mức vượt target và năm trục thiết kế" if plan.get("target_goals") else "năm tiêu chí điểm thiết kế"
        notes += (f'<p class="qs-muted">Trong {criteria}, {escape(dominator)} có ít nhất một chi phí thấp hơn '
                  'và các chi phí còn lại bằng hoặc thấp hơn.</p>')
    if goals := plan.get("target_goals"):
        rows = "".join(f'<li><strong>{escape(row["scenario_id"])}</strong> · {row["bound_ms"]:g} / {row["target_ms"]:g} ms '
                       f'· vượt +{row["positive_excess_basis_points"] / 100:.2f}%</li>' for row in goals["scenarios"])
        notes += f'<div class="qs-trade"><h4>Target theo bound giả định</h4><ul>{rows}</ul><p class="qs-muted">Chưa đo vận hành.</p></div>'
    characteristics = [label for group in plan["groups"] for label in group["characteristics"]]
    if all(len(group["characteristics"]) == 1 for group in plan["groups"]) and len(set(characteristics)) == len(plan["groups"]):
        notes += '<p class="qs-muted">Ánh xạ đặc tính ↔ Quantum đạt 1:1.</p>'
    drivers = "".join(
        f'<li><strong>{escape(row["subject"])}</strong>'
        f'<span>{escape(row["axis"])} · {escape(" / ".join(row["quanta"]))}</span>'
        f'<span class="qs-code">{row["units"]} × {row["weight"]} = {row["weighted_cost"]} điểm</span>'
        f'<small>{escape(row["reason"])}</small></li>'
        for row in points
    )
    why = f'<ul class="qs-drivers">{drivers}</ul>' if drivers else '<p class="qs-muted">Tổng chi phí bằng 0 ở các tiêu chí đã khai báo.</p>'
    lineage = plan.get("partition_lineage")
    reasoning = ""
    if lineage:
        author_label = "Reviewer giải thích cách nhóm" if lineage["origin"] == "HUMAN_DECISION" else "LLM giải thích cách nhóm"
        reasoning = (f'<div class="qs-trade"><div class="qs-tags">{tag(lineage["origin"], "accent")}{tag(lineage["review_status"], "warn")}</div>'
                     f'<h4>{author_label}</h4><p>{escape(lineage["rationale"])}</p>'
                     f'<h4>Đánh đổi · {escape(lineage["origin"])}</h4><p>{escape(lineage["tradeoff"])}</p>'
                     f'<p class="qs-code">Căn cứ: {escape(", ".join(lineage["evidence_ids"]))}</p></div>')
    return f"""
    <article class="qs-card qs-candidate{' qs-candidate--first' if ranked else ''}{' qs-candidate--displayed' if displayed else ''}">
        <div class="qs-card-top"><span class="qs-code">{slot} · {escape(candidate.id)}</span><div class="qs-tags">{status}</div></div>
        <div class="qs-score"><strong>{f'{interval.lower}–{interval.upper}' if interval else total}</strong><span>{'khoảng điểm' if interval else 'điểm trọng số'}</span><span>{len(plan["groups"])} Quantum</span></div>
        <div class="qs-cost-bar" role="img" aria-label="{escape(bars_label)}">{bars}</div>
        <ul class="qs-groups">{profile}</ul>
        {reasoning}
        {notes}
        <details class="qs-details"><summary>Điểm phát sinh từ đâu</summary>{why}</details>
    </article>
    """


def quantum_cards(plan, names) -> str:
    cards = []
    for group in plan["groups"]:
        rows = []
        for label, owners in group["characteristic_requirements"].items():
            scope = []
            for owner, requirements in owners.items():
                chips = "".join(tag(requirement) for requirement in requirements) or '<span class="qs-muted">Chưa gắn</span>'
                scope.append(f'<li><span>{escape(names[owner])}</span><div class="qs-tags">{chips}</div></li>')
            rows.append(f'<div class="qs-characteristic"><h4>{escape(label)}</h4><ul>{"".join(scope)}</ul></div>')
        owner_list = ", ".join(names[owner] for owner in group["components"])
        count = tag(f"{len(group['components'])} component")
        body = "".join(rows) or '<p class="qs-muted">Chưa gắn đặc tính.</p>'
        cards.append(
            f'<article class="qs-card"><div class="qs-card-top"><h3>{escape(group["id"])}</h3>'
            f'{count}</div><p class="qs-muted">{escape(owner_list)}</p>{body}</article>'
        )
    return '<div class="qs-report-grid">' + "".join(cards) + "</div>"


def interaction_cards(plan, names) -> str:
    cards = []
    for edge in plan["interactions"]:
        mode = edge["mode"]
        route = " → ".join((edge["from_quantum"], edge["to_quantum"])) if edge["placement"] == "CROSS_QUANTUM" else edge["from_quantum"]
        tone = {"SYNC": "warn", "ASYNC": "accent", "UNKNOWN": "neutral"}[mode]
        locality = "Qua ranh giới" if edge["placement"] == "CROSS_QUANTUM" else "Nội bộ"
        follow_up = ""
        if mode == "UNKNOWN":
            follow_up = "Khoảng chi phí xét các mode theo điều kiện được review hoặc cả hai giả thuyết SYNC/ASYNC."
        elif locality == "Qua ranh giới":
            follow_up = ("Cần thiết kế giao nhận, retry và xử lý trùng."
                         if mode == "ASYNC" else "Cần xác định độ trễ, timeout và xử lý lỗi qua ranh giới.")
        conditions = "".join(
            f'<li>{tag(case["mode"])} <strong>{escape(case["condition"])}</strong>'
            f'<p>{escape(case["source_id"])} · {escape(case["source_quote"])}</p></li>'
            for case in edge.get("cases", [])
        )
        evidence = edge.get("evidence")
        citation = (f'<p>{tag(evidence["source_id"])} {escape(evidence["source_quote"])}</p>'
                    f'<p class="qs-muted">{escape(evidence["citation_provenance"])} · '
                    f'{escape(evidence["review_provenance"])} · {escape(evidence["review_actor"])}</p>') if evidence else ""
        cards.append(f"""
        <article class="qs-card qs-relation">
            <div class="qs-card-top"><div class="qs-tags">{tag(mode, tone)}{tag(locality)}</div><span class="qs-code">{escape(route)}</span></div>
            <h3>{escape(names[edge["source"]])} <span aria-hidden="true">→</span> {escape(names[edge["target"]])}</h3>
            <p class="qs-muted">Mức ảnh hưởng {edge["weight"]}{' · Giao dịch cục bộ' if edge["local_transaction"] else ''}</p>
            <p>{escape(edge["basis"] or "Chưa khai báo căn cứ.")}</p>
            {citation}
            {f'<p>{tag(edge.get("case_review_status", "NONE"))}</p><ul>{conditions}</ul>' if conditions else ''}
            {f'<p class="qs-muted">{follow_up}</p>' if follow_up else ''}
        </article>
        """)
    return '<div class="qs-report-grid">' + ("".join(cards) or '<p class="qs-muted">Đầu vào chưa có quan hệ giữa các component.</p>') + "</div>"


def constraint_cards(architecture, plan, names) -> str:
    assignment = plan["assignment"]
    cards = []
    for store in architecture.stores:
        quanta = sorted({assignment[member] for member in store.members})
        footprint = "Cần đồng bộ giữa các Quantum" if len(quanta) > 1 else "Dùng trong một Quantum"
        owners = ", ".join(names[item] for item in store.members)
        label = "Giữ chung" if store.policy == "KEEP_SHARED" else "Cho phép tách"
        cards.append(f"""
        <article class="qs-card">
            <div class="qs-card-top"><h3>{escape(store.name)}</h3>{tag(label)}</div>
            <p class="qs-muted">{escape(owners)}</p>
            <p><strong>{footprint}</strong> · {escape(" / ".join(quanta))}</p>
            <p>{escape(store.basis or "Chưa khai báo căn cứ.")}</p>
        </article>
        """)
    rules = [
        ("Bắt buộc tách", item.left, item.right, item.basis)
        for item in architecture.keep_apart
    ]
    rules.extend(("Giao dịch cục bộ", item.source, item.target, item.basis)
                 for item in architecture.interactions if item.local_transaction)
    for label, left, right, basis in rules:
        placement = f"{assignment[left]} · {assignment[right]}" if assignment[left] != assignment[right] else assignment[left]
        cards.append(f"""
        <article class="qs-card">
            <div class="qs-card-top">{tag(label, "warn")}<span class="qs-code">{escape(placement)}</span></div>
            <h3>{escape(names[left])} / {escape(names[right])}</h3><p>{escape(basis)}</p>
        </article>
        """)
    return '<div class="qs-report-grid">' + ("".join(cards) or '<p class="qs-muted">Chưa có kho hoặc ràng buộc riêng.</p>') + "</div>"


def requirement_cards(architecture, plan, names) -> str:
    traces = defaultdict(list)
    for group in plan["groups"]:
        for label, owners in group["characteristic_requirements"].items():
            for owner, requirement_ids in owners.items():
                for requirement_id in requirement_ids:
                    traces[requirement_id].append((label, names[owner], group["id"]))
    cards = []
    for requirement in architecture.requirements:
        links = traces[requirement.id]
        body = "".join(
            f'<li><span>{escape(label)}</span><span>{escape(owner)}</span>{tag(group, "accent")}</li>'
            for label, owner, group in links
        )
        kind = requirement.kind if requirement.kind != "UNSPECIFIED" else "Chưa phân loại"
        status = f"{len(links)} liên kết đặc tính" if links else "Chưa gắn đặc tính"
        canonical = tag(f"Cùng mục tiêu {requirement.duplicate_of}", "accent") if requirement.duplicate_of else ""
        scoped = "".join(tag(f"{names[item]} → {plan['assignment'][item]}")
                         for item in requirement.component_ids)
        cards.append(f"""
        <article class="qs-card qs-requirement">
            <div class="qs-card-top"><h3>{escape(requirement.id)}</h3><div class="qs-tags">{tag(kind)}{requirement_origin(requirement)}{canonical}{tag(status, "accent" if links else "warn")}</div></div>
            <p>{escape(requirement.text)}</p>
            {f'<div class="qs-tags qs-scope" aria-label="Phạm vi component khai báo">{scoped}</div>' if scoped else ''}
            {f'<ul class="qs-chain" aria-label="Đặc tính, component và Quantum">{body}</ul>' if body else ''}
        </article>
        """)
    return '<div class="qs-report-grid qs-requirements">' + ("".join(cards) or '<p class="qs-muted">Chưa có requirement trong mô hình.</p>') + "</div>"


def review_receipt(recorded) -> str:
    selection = recorded["selected_candidate"]
    item = next((candidate for candidate in recorded["comparison"] if candidate["id"] == selection), None)
    timestamp = datetime.fromisoformat(recorded["recorded_at"]).astimezone().strftime("%H:%M · %d/%m/%Y %Z")
    choice = f'Đã lưu lựa chọn {escape(selection)}' if selection else "Đã lưu yêu cầu chỉnh"
    cost = str(item["score"]) if item else ""
    if item and "score_interval" in item:
        interval = item["score_interval"]
        cost = f"{interval['lower']}–{interval['upper']}"
    return f"""
    <article class="qs-card qs-receipt" role="status">
        <div class="qs-card-top"><h3>{choice}</h3><span class="qs-muted">{escape(timestamp)}</span></div>
        {f'<p class="qs-muted">{cost} điểm trọng số · {len(item["groups"])} Quantum tại thời điểm lưu</p>' if item else ''}
        {f'<p class="qs-review-note">{escape(recorded["note"])}</p>' if recorded["note"] else ''}
    </article>
    """
