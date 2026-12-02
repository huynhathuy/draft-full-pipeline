# Quantum do LLM đề xuất trực tiếp từ component diagram

## Thay đổi so với đường chạy cũ

Trước mốc này, Ollama trích xuất characteristic/quan hệ/quy tắc từ requirement. `quantum_tradeoff.analyze()` mới là nơi tạo các phân hoạch bằng exhaustive hoặc CP-SAT. Vì vậy, gọi extraction thật chưa chứng minh chính các nhóm Quantum do model sinh.

Đường mới nhận trực tiếp sơ đồ đang chỉnh, gọi `qwen3:4b` để trả về **danh sách component trong từng Quantum**, rồi kiểm tra và chấm điểm các nhóm đó bằng mã hiện có. Giao diện giữ riêng nguồn **LLM đề xuất nhóm** và **Bộ giải · exhaustive / CP-SAT**. Không đổi prompt extraction, công thức chi phí hoặc hard constraints của đường cũ.

## Cách chạy trên web

1. Chỉnh component, characteristics, requirement, SYNC/ASYNC và kho trên canvas.
2. Bấm nút chính **Phân tích Quantum bằng LLM** trên sơ đồ. Canvas gửi chính bản đang chỉnh; ứng dụng kiểm tra, lưu đầu vào và mới gọi model. Không gửi lại một bản Ticket cố định. Khi không còn chỉnh sửa chờ lưu, cũng có thể bấm **Đề xuất Quantum bằng Ollama** ở đầu vùng kiến trúc.
3. Chờ phản hồi. Nguồn phương án tự chuyển sang **LLM đề xuất nhóm · kiểm tra và tính điểm**. ID `LLM-…`, run ID, số token, số bản nháp và số nhóm qua kiểm tra xuất hiện trên trang.
4. Chọn A/B để xem canvas, characteristics theo component, đường tương tác và hồ sơ tương ứng. Tối đa ba cách chia khác nhau được đưa ra; nếu model trả ít hơn, UI chỉ hiển thị số thực có.
5. Mở **Review cách chia Quantum do LLM đề xuất**. Xem căn cứ, chỉnh bảng component → Quantum, giải thích và trade-off. Chọn quyết định, nhập lý do, xác nhận review rồi bấm **Lưu review Quantum và vẽ lại**. Chỉnh nhóm là `HUMAN_DECISION`, có liên kết trở lại proposal/model gốc; không nhận nhóm đã sửa là nguyên văn LLM.

Nút phụ **Phân tích sơ đồ** vẫn tính bằng bộ giải cũ. Nó không gọi LLM và được ghi bằng nguồn riêng. Các fixture/oracle nghiên cứu vẫn phát lại qua đường cũ, không mang nhãn LLM sinh phân hoạch mới.

## Hợp đồng nhân quả và provenance

| Công đoạn | Đầu vào → đầu ra | Nguồn của kết quả |
|---|---|---|
| Chụp sơ đồ | `Architecture` hiện tại → digest toàn bộ đầu vào và `input.json` | Source requirement / đầu vào component diagram; giữ `input_origin`, kể cả `PREPARED_FIXTURE` |
| Tạo context | Component, profiles đã gán, cạnh, kho, yêu cầu, hard constraints → source catalog có ID | Deterministic transformation |
| Chọn hướng khám phá | Ưu tiên hiện hành, dữ liệu/SYNC, characteristics/ASYNC, rồi hai hướng bổ sung nếu còn thiếu cách chia khác nhau | Architectural policy; không phải ràng buộc cứng mới |
| Gọi `/api/chat` | Context + các nhóm đã có → `groups`, rationale, tradeoff, evidence IDs | LLM proposal; tối đa năm call, dừng khi có ba nhóm riêng qua kiểm tra |
| Kiểm tra | Payload → lỗi thiếu/trùng/sai ID, nguồn không tồn tại, vi phạm hard rule, phân hoạch trùng | Deterministic transformation; chỉ kiểm cấu trúc/citation tồn tại, chưa xác nhận nghĩa |
| Chấm điểm | Chính các nhóm qua kiểm tra → năm chi phí, thứ tự, Pareto trong pool | Deterministic transformation theo chính sách chi phí hiện hành |
| Render | Candidate → assignment, interaction routing, characteristic/requirement theo Quantum, quality profile có điều kiện | Deterministic transformation; group lineage giữ run/proposal ID và origin |
| Review | Giữ/từ chối/đồng ý/sửa nhóm → event, checkpoint, recompute | Human decision; không phải expert reference label hoặc phép đo |

Mã chính: `eqcr/studio_quantum_llm.py`, `eqcr/studio_partition_ui.py`, nhánh LLM trong `app.py`, `submitAnalysis("analyze_llm")` ở canvas. Nhánh này **không gọi enumerator/CP-SAT để tạo hoặc sửa các nhóm model trả**. Hàm chấm điểm dùng `explain_candidate()` và `hard_constraints()` của cơ chế hiện có. Các công cụ oracle độc lập vẫn có thể tính kết quả bộ giải trong phần kiểm chứng, nhưng không đưa chúng vào pool LLM.

Mỗi thành phần phải xuất hiện đúng một lần trong một nhóm không rỗng. `KEEP_SHARED`, `LOCAL_TRANSACTION`, `KEEP_APART` được kiểm nguyên trạng; SYNC thường vẫn là chi phí mềm. Không thiếu proposal rồi lấy thêm Pxxx, không tự sửa group sai, không bỏ thành phần để hợp lệ hóa JSON. Bản trùng/không hợp lệ vẫn có trong raw manifest để review.

## Stale, lỗi và việc tải lại

- Model không tồn tại, timeout, JSON hỏng, phản hồi chưa hoàn tất/sai model: ghi lỗi và raw đã nhận; không thay bằng bộ giải hoặc run cũ. Một lỗi giữa các stage làm run thất bại; không nhận các stage còn lại là đã chạy.
- Không có nhóm hợp lệ là `NO_VALID_PROPOSALS`, **không chứng minh INFEASIBLE**. Chỉ liệt kê/giải bài toán ràng buộc theo đường riêng mới có thể có chứng minh tương ứng.
- Sửa sơ đồ, requirement, quan hệ, characteristics hay căn cứ làm digest đầu vào thay đổi: pool cũ không được dùng cho sơ đồ mới. Cần chạy lại LLM. Thay trọng số chỉ chấm lại pool hiện có; request vẫn giữ trọng số lúc inference để đối chiếu.
- Review cách chia giữ raw response bất biến, ghi event mới. Sửa nhóm tính lại assignment, chi phí, characteristics, tương tác và hồ sơ ngay; không cần một inference để hợp thức hóa quyết định của người dùng.
- Checkpoint chứa run/review/source mode và khôi phục được cùng sơ đồ. Export so sánh có `partition_generation`, `partition_lineage`, `review_decision` và `search.backend=LLM_PROPOSAL_POOL`.

## Chạy thật ngày 30/11/2026

Các lượt dưới chạy từ browser trên sơ đồ Ticket Support hiện có: sáu component, hai cạnh, ba kho và sáu requirement. Đầu vào này là **PREPARED_FIXTURE**; các nhóm mới dưới đây là **LLM_PROPOSAL**, không phải nhóm dựng sẵn. Không có human approval/correction mới trong lượt browser kiểm chứng.

| Run | Prompt | Kết quả thực nhận |
|---|---|---|
| `studio-quantum-d9146f7534e541f48481c9d84063293c` | PARTITION@1, một call | 559 token, ba payload nhưng cùng một phân hoạch; một cách chia qua kiểm tra, hai bản trùng giữ để review |
| `studio-quantum-138e32e44ad344f8a8b68994a10a7f35` | PARTITION@2, ba call | 686 token, hai phân hoạch riêng, một bản trùng |
| `studio-quantum-602814f180b34ec4b5e7f51545931966` | PARTITION@3, tối đa năm call | Năm call thực tế, 996 token; hai phân hoạch riêng, ba bản trùng; không tự thêm phương án thứ ba |

Run @3: Ollama `0.40.18`, `qwen3:4b`, digest `359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`. Bắt đầu `2026-11-30T09:40:43.403674+00:00`, hoàn tất `09:41:08.917267+00:00`, khoảng 25,51 giây. Đây là thời gian một lượt local, chưa phải benchmark latency. Cả năm raw response ghi đúng model, `done=true`, `done_reason=stop`; hash request/response của từng stage khớp manifest.

Input digest: `704b188f1af0a6d777abcb0fc44efe902c6a911569ed3b2154353083d32fb859`. Các file nằm ở `runs/quantum-studio/partitions/<run-id>/`: `input.json`, `manifest.json`, request/response của từng stage. Hash dùng canonical JSON đã ghi rõ trong manifest. Raw artifacts được giữ local, không commit Git.

Hai cách chia @3 qua kiểm tra hard constraints:

| ID do app gắn | Q1 | Q2 | Q3 | Vector chi phí | Điểm |
|---|---|---|---|---|---|
| LLM-01 | LOGIN, PROFILE | CREATE, ROUTE, COMPLETE | REPORT | (0, 0, 1, 1, 1) | 5 |
| LLM-03 | LOGIN, PROFILE | CREATE, COMPLETE | ROUTE, REPORT | (2, 1, 0, 2, 2) | 20 |

Các group là từ raw response, app chỉ chuẩn hóa thứ tự để so trùng. Vector theo thứ tự SYNC cut, data split, ASYNC giữ chung, characteristic spread, characteristic mix. Trọng số `(3, 6, 1, 2, 2)`, mode WEIGHTED. `5 = 0 + 0 + 1 + 2 + 2`; `20 = 6 + 6 + 0 + 4 + 4`. Hai nhóm đều giữ LOGIN/PROFILE chung và LOGIN/ROUTE khác Quantum. LLM-03 giảm ASYNC giữ chung nhưng tăng bốn chi phí khác; các con số là chi phí thiết kế tính lại, không phải model tự đo.

Browser xác nhận chọn B làm canvas và hồ sơ đổi sang `B · LLM-03`. Form review mở được bảng assignment, căn cứ và hai trường giải thích/trade-off; checkbox vẫn chưa chọn, quyết định mặc định giữ lại để làm rõ. Chưa lưu quyết định thay người dùng.

## Kiểm tra và giới hạn

Toàn bộ 386 tests qua sau khi nối nhánh LLM. Sau điều chỉnh số lượt có giới hạn và form review, 35 tests Studio/partition/extraction liên quan qua; compileall qua. [CI 46393879610](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46393879610) trên implementation `21f0e23d26404f8e6e1da7e99c372c03bd1e589f` success, 386 tests và compile qua. Tests mới dùng phản hồi **chuẩn bị sẵn, TEST_ONLY**, không gọi daemon: kiểm coverage/duplicate/unknown IDs, hard constraints, citation IDs, stale input, lỗi API/phản hồi, 50 component không enumerate, correction thay nhóm/điểm, event canvas gửi bản mới, checkpoint restore và lỗi sau run thành công không dùng lại nhóm cũ.

Những kết quả này chứng minh kết nối nhân quả từ raw group LLM đến đầu ra demo, chưa chứng minh model phân chia kiến trúc tốt. Sau năm call, model vẫn không tạo đủ ba cách chia riêng. Có lời giải thích không khớp group và suy diễn quan hệ SYNC/thời gian đáp ứng. Ví dụ LLM-03 tách ROUTE/COMPLETE nhưng giải thích là đảm bảo nhất quán; kiểm cấu trúc không thể xác nhận lập luận đó. Các proposal vẫn `REVIEW_REQUIRED`, citation chỉ là reference có thật, không có semantic accuracy vì chưa có labels độc lập. Các call có điều kiện theo nhóm trước, không phải năm thí nghiệm độc lập. Không gọi chi phí thấp nhất trong pool là tối ưu toàn cục, hoặc quality profile là chất lượng production đã đo.
