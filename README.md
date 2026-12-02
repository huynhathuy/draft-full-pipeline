# DACN Evidence-Driven Architecture Design Studio

Pipeline tích hợp từ yêu cầu và Component Discovery, qua review revision và phân hoạch Quantum đã duyệt, đến Style Selection và lưu quyết định theo revision trong PostgreSQL.

| Thư mục | Nội dung | Commit tích hợp |
| --- | --- | --- |
| [dacn](dacn/) | Component Discovery, handoff PR #9, Style Selection và PostgreSQL | `4bcf59977d6d19dd046443875531005268f25914` |
| [quantum-dacn-integration](quantum-dacn-integration/) | Nhập handoff, review phân hoạch, bộ giải và xuất dữ liệu cho Style | `aa0df7c1db5a51584fe95207fc408ca341a4fbc9` |

Hai cây mã được nhập dưới dạng Git subtree đã squash. Các commit nguồn và lịch sử gốc nằm trong [DACN](https://github.com/XuanSang2005/DACN_new/pull/9) và [Quantum](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/tree/feat/dacn-component-import).

## Chạy luồng tích hợp

1. Cài DACN với Node.js 24, pnpm, Java, Graphviz và PostgreSQL theo [hướng dẫn DACN](dacn/README.md). Cấu hình endpoint Ollama tương thích `/v1` bằng mẫu [`.env.example`](dacn/.env.example). Khởi tạo cơ sở dữ liệu bằng `pnpm db init`, rồi mở DACN với `pnpm ui` trong thư mục `dacn`.
2. Tạo môi trường Python, cài `requirements.txt`, rồi chạy `python -m streamlit run app.py` trong `quantum-dacn-integration`. Xem [hướng dẫn Quantum](quantum-dacn-integration/README.md).
3. Duyệt revision component trên DACN và xuất handoff. Trong Quantum Studio, nhập gói DACN, duyệt và xuất phân hoạch đã chọn. Quay lại Style trên đúng revision DACN để chấm và lưu review. Hai dịch vụ mặc định dùng thư mục `.runtime/quantum-handoff` ở gốc repo. Nếu đổi đường dẫn, đặt cùng một giá trị tuyệt đối cho `QUANTUM_HANDOFF_DIR` ở cả hai tiến trình.

## Evaluation

Chạy fixture Clinic trong thư mục `dacn` sau khi cài dependency của hai ứng dụng. Nếu Python mặc định và Python của Quantum khác nhau, đặt `DACN_EVAL_PYTHON` thành đường dẫn của Python trong virtual environment Quantum.

```sh
pnpm eval:integrated clinic-fixture
```

Chạy live theo từng ca bằng notebook [Clinic](evaluation/colab/DACN_Live_Evaluation_Clinic.ipynb), [Biking2](evaluation/colab/DACN_Live_Evaluation_Biking2.ipynb) hoặc [MaMa-CRM](evaluation/colab/DACN_Live_Evaluation_MaMa-CRM.ipynb). Tải file vào Google Colab, chọn runtime GPU T4 và chạy tất cả cell. Mỗi notebook dựng Ollama và PostgreSQL trong VM, sau đó xuất ZIP và báo cáo riêng. Mốc `1/1` xác nhận pipeline và việc đọc lại Style review trong ca đó. Chất lượng vận hành giữ trạng thái `NOT_MEASURED`.
