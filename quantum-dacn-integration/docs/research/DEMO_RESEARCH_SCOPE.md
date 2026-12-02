# Phạm vi chốt: demo và công cụ nghiên cứu phân chia Quantum

Ngày 29/11/2026, người dùng xác nhận mục tiêu là **hệ thống demo chạy ổn và công cụ nghiên cứu giải bài toán**, không phải hệ thống production hoàn chỉnh. Phạm vi này thay tiêu chí hoàn thành trong gap analysis ngày 26/11; lịch sử triển khai và kết quả cũ được giữ nguyên.

## Bài toán cần giải

Đầu vào là component cùng characteristics, requirement có ID, quan hệ SYNC/ASYNC/UNKNOWN, kho dữ liệu và policy. Ollama đề xuất ánh xạ ISO/component hoặc quan hệ; người dùng review rồi optimizer tạo ứng viên Quantum và giải thích trade-off. Sửa quyết định, đổi ưu tiên và chọn A/B/C phải cập nhật đúng sơ đồ, characteristics và truy vết.

Hệ thống hỗ trợ nghiên cứu ba câu hỏi có thể kiểm bằng mã và chạy demo:

1. Quyết định review thay đổi đầu vào optimizer và đầu ra nào? Proposal chưa review có giữ nguyên đầu vào không?
2. Các phương án có thỏa hard constraints, tính đúng chi phí đã công bố và giữ UNKNOWN khi thiếu căn cứ không?
3. Các ưu tiên SYNC, characteristics, trọng số và target giả định tạo trade-off gì; tại sao người dùng chọn một phương án?

Phản hồi LLM thật được dùng để phân tích lỗi và minh họa review. Chưa có reference độc lập thì không tính semantic precision/recall/F1 hoặc tuyên bố LLM tự xác định đúng kiến trúc.

## Tiêu chí hoàn thành demo

| ID | Yêu cầu | Bằng chứng cần đọc/kiểm |
|---|---|---|
| D1 | App cục bộ mở và thao tác được, nhập/chỉnh component, characteristics, requirement và quan hệ | UI 8501, canvas và regression UI; [hướng dẫn](../demo/QUANTUM_STUDIO.md) |
| D2 | Ollama nhận nguồn hiện tại; raw request/response, model và proposal được lưu đúng provenance | Lượt local thật và manifest; không gọi fixture là LLM output |
| D3 | Review approve/correct/reject/defer; proposal chưa duyệt hoặc không đủ căn cứ không âm thầm thành evidence | Guard/tests, checkpoint trước–sau và [đánh giá LLM](STUDIO_LLM_OUTPUT_EVALUATION.md) |
| D4 | Constraints từ input/review đi vào optimizer; mọi ứng viên xuất ra thỏa hard rules | Enumerator/CP-SAT, oracle và regression; [backend](STUDIO_LARGE_BACKEND.md) |
| D5 | So sánh tối đa ba cách chia khác nhau, chọn đúng hình và giải thích điểm/trade-off | A/B/C, chi phí, characteristics → component → Quantum và nguồn; ít nghiệm thì ghi rõ |
| D6 | Sửa một quyết định rồi tính lại, giải thích thay đổi hoặc kết quả giữ nguyên | Revision/checkpoint; ca P035→P011 theo target và correction LLM có truy vết |
| D7 | UNKNOWN/INFEASIBLE/timeout/provenance/Pareto hiển thị đúng; tải lại giữ input và quyết định | Tests và hồ sơ JSON; không tự nới hard constraint |
| D8 | Có tài liệu tiếng Việt, công thức, citation đúng phạm vi, kết quả LLM và giới hạn nghiên cứu | README, source ledger, báo cáo hiện tại và publish log |
| D9 | Regression pass; thay đổi được commit/push trên feature, không tác động main/P0 | Test output, Git remote và CI của milestone |

Các phép review do agent thao tác để kiểm kỹ thuật phải ghi `PREPARED_FIXTURE` cùng actor, không đổi thành quyết định chuyên gia hoặc nhãn độc lập. Người dùng demo có thể tự review trực tiếp trên UI.

## Các mục không chặn hoàn thành

- **Xác thực danh tính:** ngoài phạm vi. Actor là tên/biệt danh của phiên để đọc lịch sử; không cần tài khoản, đăng nhập, chứng thực danh tính hoặc chữ ký. Không phát triển authentication cho demo.
- **G8 triển khai production:** ngoài phạm vi. Không yêu cầu triển khai nghiệp vụ Ticket/Tutor, broker, cloud, TLS, build/deploy độc lập, migration, kiểm tải hoặc chứng minh bất biến production. Hợp đồng/ownership và probe mẫu đã có chỉ là thông tin/minh họa tùy chọn. Không mở rộng một target application mới để đóng G8.
- **G5:** giới hạn nghiên cứu được chấp nhận. ISO/component/Quantum, scenario và dự đoán có điều kiện phục vụ bài toán. Không yêu cầu đo runtime, hiệu chuẩn bound/trọng số, hỗ trợ mọi metric ISO hoặc quality PASS. Giữ `NOT_MEASURED` và `UNSUPPORTED` đúng dữ liệu.
- **Nhãn độc lập và nghiên cứu xác nhận:** là điều kiện cho semantic metrics hoặc claim khái quát hóa trong một nghiên cứu tiếp theo, không là điều kiện mở khóa demo. Source-only/lock-first vẫn áp dụng nếu chạy thí nghiệm blind đã đăng ký; không bypass gate đó. P2 Tutor blind và các báo cáo lịch sử giữ trạng thái riêng.

Chấp nhận một giới hạn không biến nó thành kết quả đã đo/chứng minh. Demo có thể hoàn thành trong phạm vi D1–D9 dù các hướng nghiên cứu này còn mở.

## Cơ sở phương pháp và cách đọc kết quả

Xem [source ledger](STUDIO_SOURCE_LEDGER.md) để đối chiếu từng nguồn: ISO dùng cho vocabulary chất lượng; SEI dùng cho scenario/đánh giá trade-off; CP-SAT dùng cho giải integer; nghiên cứu oracle dùng cho kiểm đặc tính khi thiếu nhãn nghĩa. Công thức năm trục, trọng số mặc định, chính sách gộp/tách và positive target excess là thiết kế của repo. Không lấy thành tích của bài báo làm kết quả dự án.

[Báo cáo tiến độ](STUDIO_COMPLETION_STATUS.md) phân loại các gap theo phạm vi này. [Target optimization](STUDIO_TARGET_OPTIMIZATION.md) giữ cả run thành công và run chưa chứng minh tối ưu; [báo cáo LLM](STUDIO_LLM_OUTPUT_EVALUATION.md) giữ lỗi đã quan sát. Số test qua là bằng chứng phần mềm, không phải số mẫu hoặc semantic accuracy.

[Audit demo D1–D9](../demo/STUDIO_RESEARCH_DEMO_VALIDATION.md) ghi lần kiểm thực tế sau chốt phạm vi: Ollama trên UI, correction có provenance, 37 nghiệm thỏa hard rules, điểm/characteristics đúng, nhập requirement và tải lại. Kết luận hoàn thành chỉ áp dụng phạm vi demo/công cụ nghiên cứu này; các protocol blind và giới hạn đo lường giữ riêng.
