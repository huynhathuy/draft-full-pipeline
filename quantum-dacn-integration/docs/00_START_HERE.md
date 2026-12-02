# 00 — Bắt đầu tại đây

Tài liệu này hướng dẫn đọc những gì checkout hiện thực sự triển khai. [README](../README.md) có quickstart; [AGENTS.md](../AGENTS.md) nêu quy tắc thay đổi.

[Phạm vi chốt ngày 29/11](research/DEMO_RESEARCH_SCOPE.md): hoàn thành demo/công cụ nghiên cứu, không yêu cầu deploy hay xác thực danh tính. G5 được chấp nhận là giới hạn nghiên cứu; thiếu nhãn độc lập không chặn demo và vẫn không được báo semantic accuracy.

[Báo cáo LaTeX tiếng Việt](report/README.md) tổng hợp bài toán, mười bước logic của Studio, công thức đầy đủ, constraints, phép tính từ các ca chạy và 31 tài liệu tham khảo. Đây là bản tổng hợp kết quả theo snapshot, không phải một lượt đánh giá LLM mới.

[Kiểm chứng demo theo phạm vi đã chốt](demo/STUDIO_RESEARCH_DEMO_VALIDATION.md) ghi lượt Ollama thật mới, correction trên UI, P031 5→7, chọn B vẽ đúng ISO/nguồn ở Q1/Q2, nhập thêm requirement và tải lại. Có checklist D1–D9 và cách mở phiên chờ người dùng tự review.

Giao diện mặc định là Quantum Studio. Xem [pipeline và kịch bản Ticket Support](demo/QUANTUM_STUDIO.md) để chạy từ component đến Human Review và trade-off. Phần đọc bên dưới mô tả pipeline nghiên cứu lưu trữ.

[Giao diện Studio ngày 30/11](demo/STUDIO_UI_REDESIGN.md) sắp xếp lối đi đầu vào → LLM/review → Quantum; ghi cách chọn phương án, xem phản hồi Ollama thật và các kiểm tra trình bày đã chạy.

[LLM phân chia Quantum trực tiếp](demo/STUDIO_LLM_QUANTUM_PARTITION.md) nhận sơ đồ component, gọi Ollama trả các group, kiểm ràng buộc và vẽ theo đúng group. Tách rõ với extraction yêu cầu và phương án do bộ giải tạo; có raw run thật, lỗi trùng và giới hạn chưa đủ ba cách chia riêng.

[Kế hoạch benchmark LLM và toán](research/LLM_VS_MATH_BENCHMARK_PLAN.md) ghi protocol và giới hạn; [báo cáo benchmark mẫu](research/LLM_VS_MATH_BENCHMARK_RESULTS.md) có kết quả development và ba test case, số prompt thực, so sánh objective, raw-run IDs và telemetry GPU. Đã ghi nhận 48 prompt sinh kết quả cùng ba warm-up. Lượt đầu chạm ngưỡng dừng 82°C nên tác vụ L5 cho N50 bị hủy trước prompt; sau khi GPU hạ nhiệt, F2-N08 chạy riêng và đạt tối đa 74°C. Chỉ 3/24 test đã chạy, chưa chạy validation/diagnostic; không có nhãn ngữ nghĩa độc lập nên không báo accuracy. Các bản LaTeX tiếng Việt và tiếng Anh đã được bổ sung kết quả cùng provenance và giới hạn mẫu; xem hướng dẫn build tại [báo cáo tiếng Việt](report/README.md), [báo cáo kết hợp tiếng Việt](integrated-report/README.md) và [bản tiếng Anh](integrated-report-en/README.md).

Rà soát hiện tại của Studio, các phép đối chứng và hướng nghiên cứu nằm trong [gap analysis ngày 26/11/2026](research/STUDIO_GAP_ANALYSIS_2026-11-26.md).

[Tiến độ từng gap](research/STUDIO_COMPLETION_STATUS.md), [bảng đối chiếu nguồn](research/STUDIO_SOURCE_LEDGER.md), [quality scenario có điều kiện](research/STUDIO_QUALITY_SCENARIOS.md) và [hợp đồng boundary/ownership cùng probe cục bộ](research/STUDIO_BOUNDARY_EVIDENCE.md) ghi các mốc triển khai tiếp theo và giới hạn đã kiểm tra.

[Target NFR tham gia tối ưu](research/STUDIO_TARGET_OPTIMIZATION.md) mô tả mode tùy chọn, tìm kiếm exhaustive/CP-SAT, case 900→9.000 ms và ba thẻ trade-off. Mốc C3 có 370 tests qua; dữ liệu thời gian/case là PREPARED_FIXTURE, chưa đo chất lượng vận hành.

[Review mệnh đề, phủ định và vai trò component](research/STUDIO_CLAUSE_REVIEW.md) mô tả prompt @2, các guard, proposal do reviewer bổ sung và phản hồi Ollama còn lỗi đã quan sát; không coi structured output là semantic accuracy.

[Backend Studio 9–50 component](research/STUDIO_LARGE_BACKEND.md) ghi mã hóa bảo toàn năm trục, giới hạn thời gian, sửa xung đột có bảo vệ và benchmark tổng hợp. Các số lượng/Pareto cỡ lớn chỉ nói về tập đã tìm.

[Báo cáo phản hồi LLM hiện có](research/STUDIO_LLM_OUTPUT_EVALUATION.md) đối chiếu snapshot @1/@2 gồm chín run thật/19 proposal, citation, lỗi nghĩa và tác động sau correction; @3 có báo cáo riêng bên dưới. Không có semantic accuracy khi thiếu nhãn độc lập.

[Protocol đánh giá extraction Studio @2](research/STUDIO_EVALUATION_PROTOCOL.md) hỗ trợ DIRECT hoặc SENTENCE, khóa request/recipe nhiều stage, kiểm raw frame/lineage/cost và exposure. Source-only package, hai annotation độc lập và adjudication vẫn bắt buộc trước inference. Bộ nguồn mới chưa có reference hoặc inference.

[Trích xuất theo câu @3 và kết quả thật](research/STUDIO_SENTENCE_EXTRACTION.md) tách LLM claim/frame khỏi quote tra nguồn, ghi ba run/15 draft, lỗi còn lại và 37 probe thăm dò. Mốc A4 có 307 tests qua; X2 bổ sung đường protocol nhiều stage, chưa có semantic metrics cho @3.

## Thứ tự đọc

1. [Bài toán và phạm vi RQ1–RQ4](01_RESEARCH_PROBLEM_AND_SCOPE.md)
2. [Pipeline thực tế 01–10](02_PIPELINE_01_TO_10.md)
3. [Kiến trúc/luồng dữ liệu](03_ARCHITECTURE_AND_DATA_FLOW.md) và [schema/truy vết](04_DATA_SCHEMAS_AND_TRACEABILITY.md)
4. [Validation và giới hạn](05_VALIDATION_AND_RESEARCH_LIMITS.md)
5. [Human-in-the-loop](06_HUMAN_IN_THE_LOOP.md) và [giải thích PetClinic](07_CURRENT_SYSTEM_EXPLAINED_VI.md)
6. [Kịch bản demo offline năm phút](08_MVP_DEMO_SCRIPT.md)
7. [Roadmap](09_ROADMAP_AND_BACKLOG.md), [P0 verification](verification/P0_BASELINE_VERIFICATION.md), [P1 semantic evaluation](verification/P1_SEMANTIC_EVALUATION.md), changelog và publish log.
8. [P2 Tutor Support case](p2/NEW_CASE_STUDY.md), [source-only blind annotation](p2/P2_BLIND_ANNOTATION.md), [post-lock model review](p2/P2_MODEL_REVIEW.md), [Ollama-to-Quantum audit](p2/INPUT_TO_QUANTUM_TRACE.md), [P2.1 reviewer package](p2/SOURCE_ONLY_REVIEWER_GUIDE.md), [lock validator](p2/ANNOTATION_LOCK_VALIDATION.md), [actual experiment protocol](p2/ACTUAL_EXPERIMENT_PROTOCOL.md), [experiment status](p2/ACTUAL_TUTOR_EXPERIMENT.md), [before/after causal trace](p2/BEFORE_AFTER_CAUSAL_TRACE.md), [validity report](p2/P2_RESEARCH_VALIDITY_REPORT.md), và [research limitations](p2/P2_RESEARCH_LIMITATIONS.md). Worksheet tương thích nằm ở [HUMAN_REVIEW_WORKSHEET.md](p2/HUMAN_REVIEW_WORKSHEET.md) và [P2_MODEL_REVIEW_WORKSHEET.md](p2/P2_MODEL_REVIEW_WORKSHEET.md); trạng thái case thật nằm trong [P2 validation report](p2/P2_VALIDATION_REPORT.md).
9. [Repository capability audit](research/REPOSITORY_CAPABILITY_AUDIT.md), [pipeline gap matrix](research/PIPELINE_GAP_MATRIX.md), [P7 optimizer](research/PARTITION_OPTIMIZATION.md), [P8 graph/export](research/ARCHITECTURE_GRAPH_EXPORT.md), [interaction contracts](research/INTERACTION_CONTRACTS.md), [P9 QAME scenarios](research/QAME_SIX_PART_SCENARIOS.md), [P11 evaluation tracks](research/EVALUATION_TRACKS.md), [reproducibility bundle](research/REPRODUCIBILITY_BUNDLE.md), [final completion report](research/FINAL_RESEARCH_COMPLETION_REPORT.md) và [research-grade implementation plan](research/IMPLEMENTATION_PLAN.md) ghi trạng thái đã kiểm tra cho P0–P11; đây là audit snapshot, không phải claim hoàn tất research.
10. [Tutor exploratory demo walkthrough](demo/TUTOR_EXPLORATORY_DEMO_WALKTHROUGH.md), [MVP logic tiếng Việt](demo/CURRENT_MVP_LOGIC_VI.md), [demo so với blind research](demo/DEMO_VS_BLIND_RESEARCH.md), [E2E demo result](demo/TUTOR_E2E_DEMO_RESULT.md) và [acceptance matrix](demo/DEMO_ACCEPTANCE_MATRIX.md). Demo không được nạp như evidence cho blind P2.

## Chạy luồng xác định

Trong PowerShell tại thư mục gốc:

```powershell
.\.venv\Scripts\python.exe -m streamlit run research_app.py --server.port 8502
```

Nạp **PetClinic demo data** rồi chạy fixture offline. Ollama không bắt buộc. Cách cài môi trường nằm trong README.

## Kết quả tham chiếu

Đầu vào gồm C0, sáu FR, workflow dạng tường thuật, hai quality scenarios, sáu responsibility PRECOMPUTED và H1–H3 dạng what-if. Baseline: 203 phân hoạch được liệt kê, 10 đồng tối ưu với J=0, status REVIEW_REQUIRED. Thêm H4=MUST_LINK(R4,R6) khi H3 còn hiệu lực tạo 0 phương án khả thi và INFEASIBLE. Tắt H3 tạo 5 phương án khả thi/tối ưu, status REVIEW_REQUIRED.

Các con số là hành vi của fixture và constraint đã nhập, không phải kết luận về PetClinic thực tế. Runs thô được giữ local và loại khỏi Git; có thể tái tạo từ fixture.
