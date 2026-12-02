# Giao diện Quantum Studio — 30/11/2026

Giao diện được sắp xếp lại trên ứng dụng Streamlit hiện có để người xem demo theo được đường đi từ component đến phương án Quantum. Phần trình bày dùng nền sáng, chữ xanh đậm, điểm nhấn xanh dương, cùng hệ màu và kiểu chữ giữa trang chính và canvas. Không thay prompt, mô hình dữ liệu, công thức tính điểm, hard constraints hoặc bộ giải.

## Cách bấm demo

1. Trong **Không gian kiến trúc**, kéo component, bấm node để sửa characteristics hoặc mở **Requirements** dưới sơ đồ để thêm FR/NFR và component phụ trách. Bấm **Phân tích sơ đồ** để cập nhật.
2. Sau khi có kết quả, các nút **Chia theo SYNC**, **Chia theo characteristics** và hai ưu tiên khác hiện ngay đầu vùng so sánh. Chọn ứng viên A/B/C, rồi chọn **Phương án hiển thị trên sơ đồ**. Thẻ đang vẽ có viền xanh; đây là lựa chọn xem, chưa phải quyết định Human Review.
3. Bấm **LLM & Human Review** ở đầu trang. Chọn tác vụ, nguồn, model và cách trích xuất rồi bấm **Phân tích bằng Ollama**. Nút này vẫn gọi Ollama thật qua đường extraction hiện có. Phần phản hồi hiện model, số proposal, token, phiên bản prompt, thời điểm và run ID.
4. Mở proposal để kiểm tra nguồn, mệnh đề và cảnh báo; sửa hoặc chọn quyết định, nhập căn cứ rồi bấm **Lưu quyết định và tính lại**. Các guard vẫn chặn proposal chưa đáp ứng điều kiện áp dụng.
5. Trong **Ánh xạ chất lượng**, xem đường NFR → ISO 25010 → component → Quantum theo các phương án. Mã requirement trên sơ đồ và hồ sơ bên dưới giữ khả năng truy vết.
6. Dưới sơ đồ, đọc ba thẻ trade-off; mở **Ma trận chi phí · đối chiếu năm tiêu chí** khi cần số liệu từng trục. **Kiểm chứng và lịch sử** chứa ca khó/oracle, phiên đã lưu và các requirement sinh sẵn từ lượt Ollama cũ.

## Phân biệt các trạng thái

| Thông tin trên UI | Căn cứ hiển thị |
|---|---|
| Số component, kho, requirement | Đếm từ architecture hiện tại; phép biến đổi xác định |
| Chưa chạy LLM trong phiên | Không có bản ghi inference trong session; không suy ra daemon đang tắt |
| Model đã nhận phản hồi | Metadata của run thực sự đã lưu trong session; không suy ra proposal đúng nghĩa |
| Proposal chờ review | Trạng thái proposal; không tự đưa thành evidence đã duyệt |
| Bản gốc LLM_PROPOSAL | Response metadata được giữ nguyên sau các quyết định review tiếp theo |
| Đang vẽ | Lựa chọn A/B/C dùng cho canvas và truy vết; không tạo human approval |
| Điểm, Pareto, nhóm Quantum | Kết quả của thuật toán và các chính sách đang chọn; không phải phép đo chất lượng vận hành |

Header có ba lối đi nhanh thay cho danh sách nhiều công cụ ngang hàng. Phần xử lý nguồn, tương tác và chính sách vẫn có các form cũ, được gom trong khung review nâng cao. Các điểm neo đến scenario, boundary và nguồn vẫn nằm ngoài expander tương ứng để liên kết dẫn tới được. Oracle và tải lại phiên được chuyển xuống khu vực kiểm chứng.

## Kiểm chứng đã thực hiện

- Toàn bộ regression: **370 tests passed**; compileall qua. Sau lần tinh chỉnh trình bày cuối, chạy lại ba nhóm kiểm tra Studio trade-off, extraction và semantics: **42 tests passed**.
- [CI 46389040335](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46389040335) trên implementation `48db4d4696f0756db8b3fa914fb528afb6102ad1`: success, 370 tests qua và compile qua.
- Browser ở 1440 × 1000: input/output nằm cạnh nhau; chọn B làm đầu ra, thẻ đang vẽ và hồ sơ truy vết đồng thời đổi sang **B · P011**. Bấm Ticket Creation ở đầu ra cho thấy **P011 → Q1** ở input và **Q1** trong truy vết.
- Browser ở 400 × 900: header, điều hướng và ba lối đi nhanh xếp lại; document width 400 px, main width 390 px, không có tràn ngang toàn trang. Canvas giữ cách xếp một cột ở màn hình hẹp. Đã khôi phục kích thước trình duyệt ban đầu sau kiểm tra.
- Phần Ollama hiển thị đúng run có sẵn trong phiên: `studio-extraction-34e8218440934beeabb7489a78c03727`, qwen3:4b, một proposal, 125 token. Proposal NFR-01 vẫn `REVIEW_REQUIRED`. Việc kiểm tra giao diện lần này không tạo lượt inference hoặc quyết định review mới.
- Không đổi dữ liệu đầu vào/constraint trong phiên demo; chỉ đổi phương án đang xem và phần tử đang chọn. Raw runs, checkpoints, lịch sử và báo cáo LaTeX được giữ nguyên, không đưa vào commit giao diện.

Đây là kiểm chứng chức năng và trình bày của demo, chưa phải nghiên cứu usability hoặc phép đánh giá độ đúng ngữ nghĩa của model.
