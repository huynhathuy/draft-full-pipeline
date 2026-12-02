# Báo cáo LaTeX tiếng Việt

`quantum_studio_research_report_vi.tex` là bản thảo đầy đủ, `references.bib` là thư mục tài liệu tham khảo. Hai file đủ để biên dịch; hình pipeline và biểu đồ được vẽ bằng TikZ/PGFPlots, không phụ thuộc ảnh hoặc raw run cục bộ. Bản ngày 30/11/2026 giữ phần giải thích kiến trúc theo snapshot `0937b31` và thêm benchmark LLM-vs-toán từ runner `11b1390`.

Báo cáo trình bày bài toán và phạm vi, input/output, mười bước logic của Studio, prompt/LLM/guard/review, ba hard constraints, năm chi phí thiết kế, Pareto và ranking, UNKNOWN/minimax, MCS/protected repair, enumerator/CP-SAT, scenario/target, LLM thật, before/after, 12 prepared oracle, benchmark tổng hợp và benchmark mẫu LLM-vs-toán trên ba test case. Phụ lục đối chiếu công thức với module và toàn bộ S01–S24; bổ sung QuickXplain và nguồn thuật ngữ architectural quantum. Citation ghi rõ phần tham khảo và phần repo tự thiết kế.

Benchmark mới chạy qwen3:4b/Ollama thật trên 6 development và 3/24 test; raw manifests ghi 48 prompt sinh kết quả và 3 warm-up (51 API request). N06 và N50 được chọn trước inference; N08 được thêm sau khi xem kết quả đầu nên pilot không phải holdout mù. GPU đạt stop cap 82°C trong run đầu và L5 cho N50 bị hủy trước prompt; lượt riêng N08 sau khi hạ nhiệt hoàn tất ở tối đa 74°C. Không chạy validation, 21 test còn lại hoặc diagnostic; không có reviewer decision hay nhãn độc lập, không báo semantic accuracy. Sáu development chạy trước khi thêm temperature telemetry nên nhiệt độ phần đó là `NOT_MEASURED`. Kết quả/các khoảng cách objective chỉ áp dụng cho fixtures và policy đã khai báo; G5 vẫn là giới hạn nghiên cứu được chấp nhận, deploy và xác thực danh tính ngoài phạm vi.

## Biên dịch

Cần XeLaTeX và Biber (MiKTeX hoặc TeX Live), các package nêu trong preamble. Từ thư mục gốc:

```powershell
.\docs\report\build_report.ps1
```

Script biên dịch XeLaTeX → Biber → XeLaTeX hai lượt, kiểm log không còn unresolved citations/references, mất glyph hoặc overfull box, rồi xuất `output/pdf/quantum_studio_research_report_vi.pdf`.

File phụ nằm trong `build/latex-report/` đã được Git bỏ qua; PDF sinh ra không stage. Nếu thiếu package, cài dependency được compiler nêu bằng package manager của MiKTeX/TeX Live.

Trên Overleaf: tải hai file nguồn cùng thư mục, chọn XeLaTeX và file chính `quantum_studio_research_report_vi.tex`; dùng Biber cho biblatex. Nếu thiếu Times New Roman/Arial/Consolas, bản thảo có fallback TeX Gyre/Latin Modern.

## Kiểm tra PDF

Sau khi sửa, cần đọc bản render; script không thay thế kiểm tra trực quan:

```powershell
pdfinfo output/pdf/quantum_studio_research_report_vi.pdf
pdftotext -layout output/pdf/quantum_studio_research_report_vi.pdf build/latex-report/report.txt
pdftoppm -r 90 -png output/pdf/quantum_studio_research_report_vi.pdf build/latex-report/page
```

Kiểm font tiếng Việt, công thức, bảng qua trang, hình/legend, TOC và bibliography. Các số liệu phải đối chiếu code/artifacts; không chạy lại Ollama chỉ để lấy output thuận lợi hơn. Không gộp raw local runs vào gói nguồn LaTeX hoặc biến chúng thành reference labels độc lập.

## Kết quả kiểm bản xuất ngày 30/11/2026

- XeLaTeX/Biber biên dịch thành công: **29 trang A4**, 296.828 byte; 34/34 entry bibliography được cite, không thiếu key.
- Log cuối không còn overfull box, undefined citation/reference, missing glyph, font warning hoặc ignored error. Sáu font được nhúng, có Unicode mapping; trích text không có replacement glyph.
- Đã render toàn bộ 29 trang và đọc hình tổng quan; kiểm riêng cụm benchmark mới (trang 17–19), bảng N08, trang công thức target, input, kết quả và bibliography. Hình/bảng không chồng lấn hoặc tràn lề.
- Tính lại 64 vector của tám input benchmark D2 bằng mã hiện tại: mọi vector, tám điểm best-found và hard constraints khớp artifact lịch sử. Ca nhỏ, before/after, OC-10 và các bảng target được đối chiếu riêng; không suy phép kiểm này thành semantic accuracy hoặc benchmark runtime mới.
- Benchmark mới dùng corpus SHA-256 `9b29f5d055ce668b2f20a54fd6aeac2afb092e1d32cbda10966d73b796847436`, runner/model commit `11b1390`; summary và provenance được đối chiếu với raw run local. N06/N08 có exhaustive oracle; N50 có CP-SAT primary-objective certificate. Trên ba test, evidence ID tồn tại ở 3/3 L1 và 9/9 L5 payloads; đây không xác nhận semantic entailment. Mọi proposal LLM vẫn `REVIEW_REQUIRED`.
- Regression của code commit `11b1390`: [CI 46441854942](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46441854942) success; local full suite 394 tests và compileall qua. Mốc tài liệu này không đổi ứng dụng, prompt, corpus hay raw run.

SHA-256 của PDF đã kiểm:

```text
fd317d97895297e1f7322af199d35398b890172d026771cd282e60f0adaa1c90
```

Hash nhận diện đúng bản local đã kiểm; biên dịch lại có thể đổi metadata/PDF hash dù nội dung nguồn không đổi. PDF/build logs/ảnh render không đưa vào Git.
