# Báo cáo kết hợp DACN và EQCR + QAME

Đây là báo cáo LaTeX kết hợp độc lập với `docs/report/`. Bản 30/11 ban đầu được bổ sung một mục benchmark mẫu ngày 30/11/2026 sau pilot qwen3:4b; phần clinic gold và PDF của báo cáo cũ vẫn tách biệt.

## Nội dung và nguồn

- Structured BA requirements → clarification → operation/data/rule/workflow → initial component, responsibility, mapping, dependency, quality và review trong [DACN_new](https://github.com/XuanSang2005/DACN_new/tree/06c7a24836fb2d2fbb7872d019aa5038ae761e31).
- Contract bàn giao giữ nguồn, revision, scope, assumption và review. Dependency chưa là SYNC/ASYNC; data logic chưa là policy kho; QualityKind chưa là vocabulary ISO đồng nhất.
- Toàn bộ công thức downstream: hard constraints, năm chi phí, ranking/Pareto, UNKNOWN, repair, CP-SAT, Quality Profiles và target integer. Giữ các kết quả R10, OC-10, C3 và D2 của báo cáo trước với provenance/phạm vi riêng.
- Một phép nối clinic gold chạy trên optimizer hiện tại: preview UNKNOWN có 5/5 nghiệm; policy thử để lại 3/5. Before có P004/P005/P002 với điểm 8/11/13; đổi REL2 ASYNC → SYNC làm P002 đứng đầu, ba điểm theo cùng thứ tự là 14/17/11.

DACN được pin ở `06c7a24836fb2d2fbb7872d019aa5038ae761e31`; downstream ở `3cde83c1aa8caa201d5b5ac1b1b4f0f288569e48`. Bản tổng hợp có 15 phần chính, ba phụ lục, 58 equation và 10 align environments. Phần benchmark mới bổ sung ba nguồn phương pháp (LLM-Modulo, performance profiles, so sánh thống kê) cùng một báo cáo kết quả nội bộ. Các số liệu mới là pilot mô tả: 48 generation prompts + 3 warm-ups, 3/24 test; N08 được thêm sau khi xem kết quả đầu, nên không phải holdout mù. Không có nhãn tham chiếu độc lập hoặc human decisions; không báo semantic accuracy. Nguồn và provenance được giữ riêng với kết quả clinic fixture.

## Phạm vi kết quả

Phép nối clinic là harness nghiên cứu offline, chưa là importer trong hai UI. Clinic gold và câu trả lời đi kèm tự khai là viết tay/minh họa. ISO allocations, mode, trọng số và isolation rule của phép thử có provenance **PREPARED_FIXTURE**; output là **DETERMINISTIC_TRANSFORMATION**. Phép nối clinic không có lời gọi LLM hoặc quyết định human mới. Một benchmark Quantum riêng có inference thật được tóm tắt trong mục mới; kết quả của nó không biến clinic fixture thành LLM-generated. REL3 thiếu source được giữ unresolved trong sidecar; R5 local/data residency chưa được bộ giải partition kiểm.

Số liệu biking2 trong README upstream là tác giả công bố từ LLM judges, chưa tái kiểm raw trong lần này. Không đổi chúng thành nhãn người hoặc accuracy của chuỗi kết hợp. Upstream CI [46265375094](https://github.com/XuanSang2005/DACN_new/actions/runs/46265375094) ghi 755 tests qua, 5 skipped, typecheck/build qua; downstream CI [46284862873](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46284862873) ghi 370 tests qua. Hai bộ kiểm có scope riêng.

## Biên dịch PDF

Hai file `integrated_dacn_quantum_report_vi.tex` và `references.bib` đủ để biên dịch; hình dùng TikZ/PGFPlots, không cần ảnh hoặc raw run. Cần XeLaTeX, Biber và các package trong preamble. Từ thư mục gốc:

```powershell
.\docs\integrated-report\build_report.ps1
```

Output: `output/pdf/integrated_dacn_quantum_report_vi.pdf`. File phụ ở `build/integrated-latex-report/`; cả hai nằm ngoài Git. Script chỉ ghi output mới, không gọi script hoặc ghi đè PDF của báo cáo cũ. Trên Overleaf, tải hai file nguồn, chọn XeLaTeX/Biber và file chính; font có fallback nếu không có Times New Roman/Arial/Consolas.

## Tái lập phép nối fixture

Chuẩn bị một checkout DACN riêng ở đúng SHA; không chuyển branch của một checkout đang có thay đổi:

```powershell
git clone https://github.com/XuanSang2005/DACN_new.git build/report-integration/DACN_new
git -C build/report-integration/DACN_new checkout --detach 06c7a24836fb2d2fbb7872d019aa5038ae761e31
.\.venv\Scripts\python.exe -X utf8 docs/integrated-report/reproduce_clinic_bridge.py --dacn-root build/report-integration/DACN_new
```

Nếu checkout riêng đã tồn tại ở đúng revision thì bỏ hai lệnh Git. Harness dùng môi trường Python hiện tại của ứng dụng; không cần Node, PostgreSQL, Ollama hoặc credential. Nó kiểm SHA, đọc bảy source files, ghi source hashes/input/result/sidecar/manifest ở `build/integrated-report-evidence/`. Không sửa dữ liệu upstream, raw LLM hoặc review history.

## Kiểm bản bàn giao

- XeLaTeX → Biber → XeLaTeX hai lượt qua, **39 trang A4**, 348.299 byte.
- 41/41 bibliography keys được cite; không undefined citation/reference, overfull box, missing glyph hoặc font warning. Sáu font đều nhúng và có Unicode mapping; text không chứa replacement glyph.
- Đã render toàn bộ 39 trang thành contact sheet và xem chi tiết trang benchmark, clinic handoff và công thức; không có bảng/hình chồng lấn hoặc tràn lề.
- Harness chạy qua các assertion của ba input; giữ đủ năm phân hoạch ở preview và ba nghiệm thỏa policy ở before/after. Các số tính tay trong bảng khớp vector/điểm output.
- Kiểm hash xác nhận báo cáo cũ và PDF cũ nguyên byte; không sửa ứng dụng, prompt hoặc fixture P0.

SHA-256 của PDF đã kiểm:

```text
DCCD5E6C795D416CBE28DFA0D0AAA6639017B29C55B682FE87BDB6218B160F36
```

Hash chỉ nhận diện bản PDF local này. Metadata khi biên dịch lại có thể đổi hash dù nội dung không đổi. Không stage PDF, source clone, build logs, ảnh render hoặc JSON kết quả sinh ra.
