# Kiểm chứng demo nghiên cứu — 29/11/2026

Phạm vi theo [quyết định của người dùng](../research/DEMO_RESEARCH_SCOPE.md): demo/công cụ nghiên cứu chạy cục bộ, không yêu cầu deploy production hoặc xác thực danh tính; G5 được chấp nhận là giới hạn nghiên cứu. Báo cáo này kiểm luồng Studio đang chạy ở 8501, không tuyên bố hoàn tất P2 blind hoặc semantic accuracy.

Mã thực thi là C3 `6975cab8ee44b55987e2ffad3d160f9a70831cbd`; lúc chạy HEAD `1b9a5c6014ef0d202e938d6ce44c1747d8cc6622` chỉ thêm docs. Không đổi prompt, guard, optimizer hoặc fixture để làm kết quả đẹp hơn sau khi đọc phản hồi.

## Lượt Ollama thực tế và review trên UI

1. Từ mẫu Ticket Support sáu component, ba kho, sáu requirement, chọn NFR-01 và **Theo câu (@3)**, bấm **Phân tích bằng Ollama**. NFR gốc là PREPARED_FIXTURE đã biết, không phải held-out hoặc nguồn stakeholder độc lập:

   > Ở tải cao, luồng qua Ticket Creation và Ticket Router phải có thời gian phản hồi p95 tối đa 200 ms.

2. Run `studio-extraction-27a21d47af5946dabab49d96d2cf7ae3` gọi qwen3:4b thật, Ollama 0.40.18, exact digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. Hai call hoàn tất: claims 61 token, frame 64 token; tổng 125 generated token, không phải tổng prompt+output. Thời gian từ manifest khoảng 12,43 giây, một lượt, không phải benchmark/SLO.
3. Model đề xuất `Performance efficiency` cho CREATE/ROUTE. Frame chỉ nêu CREATE và dùng `must have response time`, `high load`, `must`; chúng không nguyên văn trong nguồn tiếng Việt. Guard giữ REVIEW_REQUIRED vì citation-text policy và scope/frame không khớp. Dịch tiếng Anh không tự chứng minh sai nghĩa, nhưng chưa đủ điều kiện áp dụng của protocol này. Đầu vào optimizer và điểm vẫn giữ nguyên.
4. Trên form review, sửa subject thành `luồng qua Ticket Creation và Ticket Router`, action thành `có thời gian phản hồi p95 tối đa 200 ms`, condition `Ở tải cao`, modality `phải`, subject IDs CREATE/ROUTE. Giữ ISO/scope claim, chọn **Áp dụng phần đã sửa**, nguồn quyết định **PREPARED_FIXTURE**, actor `AGENT_DEMO_SMOKE`, ghi rationale và lưu. Đây là thao tác thử kỹ thuật, không phải quyết định chuyên gia/nhãn độc lập.
5. Chọn radio B: sơ đồ vẽ đúng P011, characteristic Performance efficiency/NFR-01 nằm ở Q1 qua CREATE và Q2 qua ROUTE, có nhãn cùng phụ trách. Bấm **Chọn B · P011** lưu review `review-4f73eb8b5e4040b0a36f6806f8c70719`. App dùng actor cố định LOCAL_INTERACTIVE_REVIEWER; note ghi rõ PREPARED_FIXTURE/AGENT_DEMO_SMOKE, không xác thực danh tính hoặc coi record là expert acceptance.

Raw proposal và raw response không bị sửa. `payload`/`processing` gốc giữ riêng, correction nằm trong `applied` và event/checkpoint. Audit đối chiếu canonical JSON digest của từng request, SHA-256 response content và hash ba module validation với file hiện hành. Đây là kiểm integrity/lineage, không phải oracle ngữ nghĩa.

## Trước và sau review

Ranking WEIGHTED, trọng số mặc định; vector theo thứ tự SYNC/data/ASYNC/spread/mix:

| Trạng thái | P031 | P011 | P029 | Nghiệm hợp lệ |
|---|---:|---:|---:|---:|
| Proposal chưa review | 5 · (0,0,1,1,1) | 6 | 7 | 37 |
| Sau correction thử nghiệm | 7 · (0,0,1,1,2) | 12 | 9 | 37 |

P031 vẫn xếp đầu: thêm ISO vào CREATE/ROUTE làm Q2 thêm một đặc tính và tăng chi phí mix 1×2 điểm. P011 chịu thêm spread và mix nên tăng 6 điểm. Không có hard rule nào bị thêm/bỏ; mọi ứng viên của hai lần phân tích đều được kiểm bằng `violated_by`. Cách chia giữ nguyên ở vị trí đầu có lời giải thích chi phí, không bị trình bày thành model không tác động.

P029 là ứng viên ngoài Pareto và được ghi rõ; không nhận đủ ba Pareto khi thực tế chỉ có hai. Lựa chọn B của người dùng thử được lưu riêng với khuyến nghị P031; sơ đồ và JSON không ép theo khuyến nghị.

## Input, tải lại và ổn định

- Trong canvas, đã bấm + Requirement, nhập REQ-04 loại NFR: `Operations Reporting must respond within 1 s under normal load.`, chọn REPORT và bấm Phân tích sơ đồ. Checkpoint `checkpoint-5c305b04d8ac48ebb6620ed16958a0ac` có bảy requirement, scope REPORT, allocation rỗng. Đây là văn bản agent chuẩn bị để kiểm nhập liệu, không do LLM sinh. Chưa review ISO nên phân tích giữ nguyên kết quả sau correction.
- Checkpoint trước review: `checkpoint-ca7994d55948402f85ed15093e7b816a`; sau correction: `checkpoint-bfb94996459b4a2b9dd3388a960ec4f1`. Đã dùng **Tải lại phiên đã chọn** để về checkpoint trước review: sáu requirement, proposal REVIEW_REQUIRED, P031=5, 37 nghiệm, không exception. Đây là trạng thái để người dùng tự bấm tiếp; correction và source thứ bảy vẫn giữ trong lịch sử.
- Ở viewport 400×900, document/body scroll width đều 400, không exception. Khôi phục 1440×1000. Đã xem ảnh sơ đồ input/output ở trạng thái B sau correction; ảnh và các lần chụp bị header che một phần đều giữ local, không stage.
- 370 tests cục bộ qua; compileall app/research_app/eqcr/scripts/tests và JavaScript syntax qua. 12/12 replay khớp **prepared oracle**, gồm OC-10 có 0/203 nghiệm hợp lệ. Đây là kiểm phần mềm với đáp án chuẩn bị, không phải 12/12 semantic accuracy của LLM. [Nguồn và cách đọc ca oracle](STUDIO_TRICKY_CASES_ORACLE.md).

## Audit D1–D9

| Tiêu chí | Kết quả trong phạm vi đã chốt | Bằng chứng |
|---|---|---|
| D1 · Input/UI | Đạt | REQ-04 nhập từ canvas và checkpoint; tests `test_canvas_edits_recompute_generic_groups_and_keep_layout_separate`, `test_declared_requirement_scope_feeds_iso_review_and_quantum_trace`; UI input/output thực tế |
| D2 · LLM thật | Đạt | Hai raw call/run/model digest/token/stage hashes nêu trên |
| D3 · Review và guard | Đạt | Raw sai protocol giữ REVIEW_REQUIRED; correction qua UI; tests extraction/semantics/evidence revisions kiểm approve/correct/reject/defer và stale |
| D4 · Optimizer/hard rules | Đạt | 37 nghiệm trước–sau không vi phạm; 12 prepared oracle; regression exhaustive/CP equivalence và protected repair |
| D5 · Trade-off/visualize | Đạt | A/B/C = P031/P011/P029, điểm 7/12/9, B vẽ P011 và ISO/sources đúng Q1/Q2; ngoài Pareto được ghi riêng |
| D6 · Revision có tác động | Đạt | Correction làm P031 5→7 với vector giải thích được; [C3](../research/STUDIO_TARGET_OPTIMIZATION.md) có target 900→9.000 ms đổi leader P035→P011 |
| D7 · Trạng thái/tải lại | Đạt | Restore trước review đúng điểm/input; tests UNKNOWN/INFEASIBLE/timeout/stale/protected policy và JSON; không nới hard rules |
| D8 · Docs/citation/giới hạn | Đạt | Scope, README, báo cáo này, [LLM evaluation](../research/STUDIO_LLM_OUTPUT_EVALUATION.md), [source ledger](../research/STUDIO_SOURCE_LEDGER.md) |
| D9 · Test/Git/CI | Đạt | Mốc scope/audit `2076489835edd65d3845dc236104318e298a4260` đã push feature, [CI 46280391973 thành công](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46280391973) với 370 tests/compile; local compile/JS/diff/secret scan qua. Main/P0 giữ nguyên; [publish log](../development/GITHUB_PUBLISH_LOG.md) ghi SHA/CI đã tồn tại |

Artifact local ở `runs/quantum-studio/demo-research-validation/demo-scope-20261129-27a21d47/`: `initial-evidence.json`, `verified-trace.json`, ảnh và các file quan sát. Lần audit request đầu dùng hash bytes không phù hợp với hash canonical của manifest; checker đã sửa đúng chính sách, không sửa raw. Registry tăng 64→66 request do hai call phát triển này; check không có exposure của hai nguồn held-out vẫn qua. Không gọi model trên bộ source-only và không tạo annotation/lock giả.

## Cách demo lại

Mở **Lịch sử và tải lại phiên Studio**, chọn phiên LLM_PROPOSED có đuôi `3e7b816a` để tự review từ đầu; hoặc CORRECT `960ec4f1` để xem đầu ra sau sửa. Trong **Phân tích yêu cầu hiện tại bằng Ollama**, mở NFR-01 và làm theo các trường ở trên. Nếu gọi model lại, giữ cả phản hồi lỗi mới, không giả phản hồi luôn giống lượt này. So sánh/đổi hình A/B/C và tải bản so sánh trong Human Review.

**Kết luận: D1–D9 đã được kiểm chứng, hoàn thành demo/công cụ nghiên cứu trong phạm vi người dùng chốt.** Không suy ra semantic accuracy, đáp ứng p95=200 ms, invariant nghiệp vụ production hoặc deployability. P2 blind và các hướng nghiên cứu xác nhận vẫn giữ trạng thái riêng; chúng không phải tiêu chí hoàn thành demo này.
