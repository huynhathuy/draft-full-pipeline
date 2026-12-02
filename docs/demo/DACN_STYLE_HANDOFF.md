# Bàn giao phân hoạch đã duyệt sang DACN Style Selection

Chạy Quantum Studio và DACN với cùng thư mục QUANTUM_HANDOFF_DIR. Sau khi nạp gói của revision
đã accept và ghi review vòng Quantum, chọn một phương án trong danh sách tối ưu, nhập lý do,
rồi bấm **Duyệt phân hoạch và gửi sang Style**. DACN hiển thị nút tiếp tục ở bước 4.5.

Quantum ghi QUANTUM_STYLE_HANDOFF@1 vào style-handoffs dưới tên SHA-256 của bytes và cập nhật receipt
PARTITION_SELECTED. Artefact chứa mã gói, hash, review và revision của component, vòng và review
Quantum, phân hoạch, objective, evidence, constraints đã mã hóa và các constraint nguồn cần xem xét.
Deployment giữ UNKNOWN và chất lượng giữ NOT_MEASURED. Khi chọn một phân hoạch mới, chạy lại tối ưu
với snapshot mới, hoặc mở vòng review mới, lựa chọn hiện hành đổi. Các artefact cũ vẫn có thể truy xuất.

Test luồng này nằm trong tests/test_dacn_round_flow.py với Clinic fixture. Test chọn phương án khác
leader, kiểm bytes của artefact, mở vòng mới và kiểm rằng review cũ bị từ chối.
