# Target NFR tham gia tìm và chọn Quantum

Mốc C3, 29/11/2026. Chế độ **Ưu tiên target dự đoán** dùng ngưỡng phản hồi/khôi phục đã được review để tìm ứng viên. Đây là tối ưu theo mô hình và giả định đã khai báo; không phải phép đo hoặc chứng nhận chất lượng vận hành.

Mã `6975cab8ee44b55987e2ffad3d160f9a70831cbd` đã push feature; [CI 46277613302](https://github.com/Achitechture-suggestive-system/quantumn-sync-char/actions/runs/46277613302) thành công. [Nhật ký publish](../development/GITHUB_PUBLISH_LOG.md) ghi SHA/CI đã tồn tại; runs, checkpoint và ảnh giữ local.

## Cách sử dụng trên UI

1. Mở **Quality scenario và dự đoán**, chọn NFR gốc và điền sáu phần, scope, đường đi, target cùng bound thời gian. Target dùng ở chế độ này phải là giới hạn tối đa (≤).
2. Chọn đúng nguồn giả định/quyết định và ghi actor/rationale. Bật **Dùng target dự đoán của scenario để xếp hạng**, rồi **Xác nhận scenario và tính lại**. Cờ này mặc định tắt cho record cũ. Lựa chọn gán ISO vào component là một quyết định riêng trong form.
3. Ở **So sánh phương án → Ưu tiên phân nhóm và trọng số**, bấm **Ưu tiên target dự đoán**. Các mode cũ vẫn dùng năm trục thiết kế hiện có.
4. Đối chiếu A/B/C: điểm thiết kế, bound/target và mức vượt của từng scenario. Radio chọn sơ đồ đang vẽ; phương án được khuyến nghị có nhãn Xếp đầu. Thay ưu tiên không ép mất lựa chọn sơ đồ đang còn hợp lệ của người dùng.
5. Lưu lựa chọn ở Human Review. Review JSON giữ architecture, ranking, source/scenario, target reports và phương án được chọn. Checkpoint của review scenario giữ cờ dùng target và các căn cứ để tải lại.

Chưa chọn scenario, thiếu bound, metric chưa hỗ trợ, nguồn/catalog cũ hoặc mode trên đường đi còn bất định thì hiện cảnh báo cần review. Không đổi UNKNOWN thành 0 và không gọi trường hợp thiếu căn cứ là INFEASIBLE. Các scenario không được chọn vẫn có profile riêng nhưng không góp vào mục tiêu này.

## Công thức và policy

Mô hình thời gian kế thừa [C1](STUDIO_QUALITY_SCENARIOS.md): tổng bound trên đường đi tuần tự và overhead qua Quantum; khôi phục toàn Quantum theo giả định tuần tự. Với bound có điều kiện `B_s(P)` và target tối đa `T_s > 0` của scenario được chọn:

```text
r_s(P) = ceil(10.000 × max(0, B_s(P) / T_s − 1))
key(P) = (max_s r_s(P), sum_s r_s(P), J_design(P), số Quantum, ID)
J_design = 3×SYNC + 6×data + 1×ASYNC + 2×spread + 2×mix  (trọng số mặc định)
```

Một đơn vị `r` là 0,01% mức vượt tương đối. Làm tròn lên chỉ áp dụng penalty này. Form từ chối số không hữu hạn hoặc không giữ được dạng thập phân khi lưu; mode dùng đúng dạng thập phân đã lưu và biểu diễn thời gian ở lưới 0,001 ms sau quy đổi đơn vị. Độ chính xác ngoài lưới hoặc integer không an toàn làm mode này chưa khả dụng. Tổng penalty cũng được kiểm overflow. Profile C1 thông thường vẫn có thể hiển thị độc lập với điều kiện của mode tối ưu này.

Profile cộng bound bằng phân số chính xác từ dạng thập phân đã lưu, tránh `0,1 + 0,2` bị báo vượt target `0,3` trong khi penalty integer bằng 0. Citation target kiểm bằng đúng token số: nguồn `10000000 ms` không xác nhận target `10000000.001 ms`. Các kiểm tra này bảo toàn phép tính và tham chiếu, chưa xác nhận comparator hoặc diễn giải nghĩa của NFR.

Giá trị dưới target có penalty 0, không được thưởng thêm. Vì vậy, đây là policy đáp ứng mục tiêu mềm theo thứ tự ưu tiên, không xếp hạng mọi cải thiện độ trễ bên dưới target. Dự đoán không thay điều kiện đo, phạm vi p95, semantics giao dịch hoặc review ý nghĩa comparator. Không cộng các quantile thành p95 của toàn luồng.

Năm chi phí thiết kế giữ nguyên. Mode mới không thêm/bỏ LOCAL_TRANSACTION, KEEP_SHARED hay KEEP_APART; target không làm nghiệm vi phạm hard rule trở nên hợp lệ. Nếu target quá chặt, các nghiệm hard-feasible vẫn tồn tại với penalty dương. Cờ chọn scenario là quyết định reviewer; formula, độ phân giải và thứ tự ưu tiên là ARCHITECTURAL_POLICY của repo.

## Tìm kiếm và phạm vi chứng minh

- **≤8 component:** liệt kê mọi phân hoạch và lọc hard constraints như trước. Pareto mới xét `(r_1,…,r_k, năm trục thiết kế)` rồi xếp key ở trên. ID Pxxx và vector năm trục không đổi do bật mode; metadata target được gắn riêng.
- **9–50 component:** CP-SAT mã hóa bound và penalty bằng integer, sử dụng cùng hard closure/biến phân hoạch. Giải tuần tự `max r → sum r → J_design/số nhóm`, chỉ khóa một prefix sau OPTIMAL. Không dùng một big-M khổng lồ để ghép mọi target. Mỗi nghiệm được tính lại penalty/vector bằng Python và kiểm hard rules.
- Các lần tìm riêng theo design, từng scenario và từng trục cung cấp lựa chọn ngoài nghiệm ưu tiên đầu. Pool/Pareto cỡ lớn vẫn **FOUND_POOL**, tổng số nghiệm toàn cục là null. Chỉ chứng minh các objective đã khai báo khi đủ ba tầng OPTIMAL; không chứng minh ID tie hoặc Pareto toàn cục.
- Hết thời hạn mà đã có seed/ứng viên hợp lệ giữ FEASIBLE. UNKNOWN của một lần solve không trở thành INFEASIBLE. Thời hạn solver không phải SLA wall-clock cho toàn bộ Python/serialization/UI.
- Mode target chưa ghép với chính sách minimax mode UNKNOWN; API báo không hỗ trợ tổ hợp, UI chỉ kích hoạt một chính sách. Với recovery, cần bound của mọi component để không chọn nhóm thuận lợi vì bỏ qua bound còn thiếu.

Nếu biên có ít hơn ba ứng viên, UI bổ sung ứng viên hard-feasible ngoài biên và ghi rõ Ngoài Pareto/dominator. Không tạo ba nhãn Pareto giả để đủ số thẻ.

## Ca kiểm chứng và revision

`scripts/check_studio_quality_goals.py` tạo input **PREPARED_FIXTURE**, không gọi Ollama. Hai NFR QLAT/QREC và scenario SC-LAT/SC-REC có source IDs/span/hash, actor và provenance. Timing là bound tác giả chuẩn bị; cạnh CREATE→ROUTE SYNC là giả định kiến trúc chuẩn bị sẵn. Factory giữ lựa chọn `allocate=False` để tách ảnh hưởng target số khỏi thay đổi scope ISO. Trên UI, reviewer có thể chọn gán ISO riêng.

Bound phản hồi: CREATE=250 ms, ROUTE=350 ms, RTT SYNC khác Quantum=400 ms. Bound khôi phục: detection=5.000 ms; CREATE=250.000, ROUTE=COMPLETE=200.000, LOGIN=PROFILE=REPORT=50.000 ms; component bổ sung=5.000 ms. Recovery target=10 phút. Những số này không phải observation runtime.

| Phương án sáu component | Nhóm quan trọng | Điểm thiết kế | Bound phản hồi | Bound khôi phục ROUTE | Target 900 ms / 10 phút |
|---|---|---:|---:|---:|---|
| P031 | CREATE/ROUTE/COMPLETE cùng Quantum | 4 | 600 ms | 655 s | Vượt recovery +9,17% theo penalty |
| P035 | CREATE/ROUTE cùng nhóm; COMPLETE riêng | 18 | 600 ms | 455 s | Cả hai bound trong target; xếp đầu |
| P011 | CREATE khác ROUTE/COMPLETE | 9 | 1.000 ms | 405 s | Vượt phản hồi +11,12% theo penalty |

Đổi nguồn QLAT từ **900→9.000 ms** làm record cũ bị chặn. Script lưu input stale, sau đó gọi cùng API `review_scenario` để tạo correction có provenance PREPARED_FIXTURE/actor AGENT_TECHNICAL_SMOKE_TEST. Sau correction, P011 thỏa cả hai target giả định và có điểm 9 thấp hơn P035=18 nên đứng đầu. Hai đầu vào vẫn có **37 nghiệm**, mọi vector năm trục và hard rules giữ nguyên. Đây là revision kỹ thuật, không phải người độc lập xác nhận labels hay chất lượng.

Run hiện tại **quality-goals-e96180927ca34f69bdede37c4257dfc0** giữ input, stale/review event, mọi candidate và report dưới `runs/quantum-studio/quality-goals/`; hash năm module trong report khớp mã đã kiểm. Hai run trước **quality-goals-a43dd9c09c5946dc896c3074893d7c8c** và **quality-goals-abf9031dc7ee423d91ec6f2c0620fa49** vẫn giữ. Sau run đầu đã bổ sung guard aggregate overflow; sau run thứ hai sửa phép cộng/citation số chính xác rồi chạy lại. Không ghi đè kết quả cũ.

| Component / target phản hồi | Leader | Điểm thiết kế | Nghiệm đã có | Thời gian quan sát | Proof objective chính |
|---|---|---:|---:|---:|---|
| 6 / 900 ms | P035 | 18 | 37 (toàn bộ) | 0,005 s | OPTIMAL trong mô hình khai báo |
| 6 / 9.000 ms | P011 | 9 | 37 (toàn bộ) | 0,002 s | OPTIMAL trong mô hình khai báo |
| 12 / 900 ms | CP-eb05e027a61aba2c | 18 | 13 | 0,236 s | OPTIMAL; Pareto chỉ pool |
| 12 / 9.000 ms | CP-e990404704e721ac | 9 | 11 | 0,229 s | OPTIMAL; Pareto chỉ pool |
| 50 / 900 ms | CP-a67a8ac89aca26a7 | 18 | 8 | 2,003 s | OPTIMAL; Pareto chỉ pool |
| 50 / 9.000 ms | CP-6231cb06a3bbb81a | 9 | 8 | 2,010 s | OPTIMAL; Pareto chỉ pool |

Thời hạn 2 giây/lượt CP-SAT, seed 611, một worker; bảng là một lượt cho mỗi input và không là benchmark tổng quát. Run đầu ở cỡ 50 chỉ FEASIBLE/primary UNKNOWN; run thứ hai và hiện tại đủ ba tầng OPTIMAL. Giữ cả các lần chưa có proof, không gộp thành chứng minh ổn định runtime hoặc chỉ công bố run thuận lợi. Timing, pool size, ID có thể thay đổi theo máy/tải. Mọi ứng viên xuất ra của cả sáu ca đã kiểm hard rules; không nhận xét deployability từ kết quả này.

Trên UI 8501, checkpoint sáu component target 900/9.000 cho đúng ba thẻ và leader P035/P011. Bấm C ở ca 900 vẽ P011 với tám requirement đầu vào còn nguyên. Khổ 400 px có scroll width 400, đủ ba thẻ và không exception. Ảnh/quan sát giữ local trong hai run trước; input hai ca trùng bytes giữa cả ba run. Mẫu Ticket Support được khôi phục sau smoke. Không tạo quyết định expert hoặc gọi LLM mới.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/check_studio_quality_goals.py --sizes 6 12 50 --time-limit 2 --checkpoints
```

Lệnh tạo ID mới và checkpoint có nhãn LOAD_PREPARED_QUALITY_GOALS. Trong Lịch sử, chọn checkpoint 6/900 có đuôi `471f4f24`, hoặc 6/9.000 có đuôi `5fe0bdc7` của run hiện tại, để mở lại minh họa. Các checkpoint trước vẫn tồn tại. Không stage runs, ảnh hoặc log vào Git.

## Kiểm chứng, nguồn và giới hạn

Full regression **370 tests** qua; 27 tests mới của target goals kiểm exhaustive/CP equivalence, nguồn cũ, UNKNOWN, precision/overflow, ASYNC caller/completion, thứ tự scenario, target mềm, timeout, hard conflict, số sát ngưỡng/citation chính xác, form không mất số và UI/review JSON. Test scenario cũ kiểm thêm cờ dùng target được lưu qua UI/checkpoint. Compileall và JavaScript syntax qua. Test/case/số bound là fixture, không phải semantic accuracy hoặc domain measurement.

Andrzej P. Wierzbicki, **The Use of Reference Objectives in Multiobjective Optimization**, trong *Multiple Criteria Decision Making Theory and Application*, LNEMS 177, 468–486, 1980, DOI `10.1007/978-3-642-48782-8_32`, là nguồn tham khảo về mục tiêu tham chiếu và scalarization. Đã đọc metadata/summary preview chính thức; không nhận là đã truy cập toàn văn. [Springer](https://link.springer.com/chapter/10.1007/978-3-642-48782-8_32)

Formula positive excess đã clip, ceil theo basis point, lexicographic max/sum/design và mã hóa CP-SAT ở đây là thiết kế repo. Không tuyên bố tái lập đầy đủ ASF của bài hoặc thừa hưởng định lý Pareto đối với mọi bound thời gian gốc. C1/S03 là nguồn cấu trúc scenario; S19/S20 là nguồn solver. [Source ledger](STUDIO_SOURCE_LEDGER.md).

Mốc C3 nối target số vào lựa chọn, chưa hiệu chuẩn các giả định hoặc trọng số bằng dữ liệu nghiệp vụ. Metric ngoài latency/recovery còn UNSUPPORTED, bằng chứng vận hành/ownership vẫn cần kiểm chứng, G2/G10 vẫn thiếu nhãn độc lập. Code thay đổi làm freeze X2 cũ không còn chạy trên cùng executable; đã giữ gói cũ và tạo [version C3](STUDIO_EVALUATION_PROTOCOL.md#freeze-lại-sau-c3--29112026) trên commit sạch. Không sửa hash hoặc tái sử dụng lock để bỏ gate.
