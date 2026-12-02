# Kế hoạch benchmark Quantum: LLM và tối ưu toán học

Ngày lập: 30/11/2026. Snapshot ứng dụng được khảo sát: `a5ffc2372deb95efeaca3a3ceffd55d5db43555f`.

**Trạng thái: protocol, corpus, oracle và runner đã triển khai; đã chạy development pilot và ba test mẫu.** Tổng lượng inference được đối chiếu từ raw manifests là 48 prompt sinh kết quả và ba warm-up. Run đầu chạm ngưỡng dừng 82°C; sau khi GPU hạ nhiệt, một case F2-N08 được thêm và hoàn tất ở tối đa 74°C. Chỉ 3/24 test đã chạy; validation/diagnostic và nhãn tham chiếu ngữ nghĩa chưa có. Case F2-N08 được chọn sau khi đã thấy hai kết quả đầu, nên kết quả này là pilot mô tả chứ không phải sample mù. Ticket đã xem trước đây vẫn chỉ là development. Kết quả đo và giới hạn xem ở [báo cáo benchmark](LLM_VS_MATH_BENCHMARK_RESULTS.md).

## 1. Câu hỏi cần trả lời

| Hướng | Câu hỏi | Có thể trả lời khi chưa có nhãn ngữ nghĩa độc lập? |
|---|---|---|
| Toán | Mã hóa ràng buộc, năm chi phí và thứ tự ưu tiên có đúng không? | Có, bằng oracle toán độc lập |
| Toán | Độ lớn nào còn chứng minh được tối ưu, trong bao lâu? | Có, ghi đúng phạm vi certificate và timeout |
| LLM | Nhóm trả về có đủ component, hợp lệ, không trùng và cách tối ưu bao xa? | Có, nếu input typed graph và objective đã khóa |
| LLM | Có tạo được nhiều cách chia có trade-off, với chi phí inference bao nhiêu? | Có, bằng số phân hoạch/vector khác nhau và thời gian/token thực |
| LLM | Giải thích, ánh xạ ISO hoặc nhận định nghiệp vụ có đúng nghĩa không? | Chưa; cần track annotation độc lập riêng |

Với cùng miền khả thi và cùng hàm mục tiêu, nghiệm tối ưu đã được chứng minh là mốc dưới mà LLM không thể đạt điểm tốt hơn. Mục đích là đo chất lượng xấp xỉ, độ tin cậy và tài nguyên; điểm thấp không tự chứng minh kiến trúc tốt trong thực tế. Lợi ích về hiểu requirement/giải thích cần đánh giá riêng, không suy ra từ điểm thiết kế. Ý tưởng dùng LLM tạo ứng viên và bộ kiểm bên ngoài có liên hệ với LLM-Modulo [S1]; benchmark này không coi bộ kiểm cấu trúc là bộ kiểm nghĩa hoàn chỉnh.

## 2. So sánh trên cùng bài toán đã khóa

Một case là một `Architecture` JSON cùng requirement text, component scope, characteristics/ISO allocations đã xác nhận hoặc ghi rõ fixture, cạnh SYNC/ASYNC/UNKNOWN, kho và hard rules. Hai hướng nhận cùng snapshot; không cho một bên dùng constraint đã sửa mà bên kia dùng bản cũ.

- Track chính: `WEIGHTED`, `Preferences(sync=3, data=6, async_seam=1, characteristics=2)`, tức vector trọng số `(3,6,1,2,2)`.
- Khóa input, code, exact model digest, Ollama/OR-Tools/Python version, prompt/schema, recipe, số lượt, timeout, seed, worker và thứ tự chạy trước khi mở test.
- Các mode `SYNC_FIRST`, `CHARACTERISTIC_FIRST`, conservative và `QUALITY_TARGETS` là track bổ sung có mục tiêu riêng. Không lấy scalar-gap của WEIGHTED làm bằng chứng tối ưu cho tuple lexicographic hoặc target mode.
- Đầu vào test và lời giải oracle không xuất hiện trong prompt mẫu. Không dùng bài giải toán làm few-shot, không sửa prompt/trọng số sau khi xem output test.
- Hướng tạo Quantum trực tiếp là đối tượng chính. Extraction NFR → ISO/mode là thí nghiệm khác; ban đầu dùng cùng typed graph để không trộn lỗi extraction với lỗi phân nhóm.

## 3. Bộ dữ liệu đề xuất

### 3.1. Core: 36 case khả thi mới

Sáu cỡ `n = 4, 6, 8, 12, 20, 50`; mỗi cỡ sáu case, tổng 18 nhỏ và 18 lớn. Mỗi case có một partition witness để chứng minh khả thi; witness không mặc nhiên là lời giải đúng duy nhất hoặc tối ưu và không gửi model.

| Họ ca | Điểm khó phải có | Điều cần quan sát |
|---|---|---|
| F1 — Luồng và topology | Chain, fork/join, vòng gọi, mật độ cạnh khác nhau | SYNC cut, tính đúng hướng cạnh, phụ thuộc xa |
| F2 — SYNC/ASYNC đối nghịch | Chuỗi mixed mode, giao dịch cục bộ ở một phần chuỗi | Soft SYNC khác hard transaction; ASYNC không bắt buộc tách |
| F3 — Dữ liệu | Kho chồng lấn, KEEP_SHARED và SPLITTABLE | Closure, số kho bị tách, chi phí theo số Quantum dùng kho |
| F4 — Characteristics/NFR | Một component nhiều đặc tính, một target nhiều owner, hai NFR cùng nhãn khác scope | Spread/mix và truy vết đúng target, không ép ánh xạ 1:1 |
| F5 — Ràng buộc cứng | Must-link gián tiếp qua nhiều kho/giao dịch, keep-apart và quy tắc protected | Không tự nới rule để lấy nghiệm đẹp |
| F6 — Bất định/degeneracy | UNKNOWN, mode theo điều kiện đã review, thiếu characteristic, nghiệm đồng tối ưu | Giữ UNKNOWN; khoảng L/U; không chọn một partition tùy ý làm gold duy nhất |

Tạo nội dung mới ở các miền như đặt phòng, xử lý mẫu xét nghiệm, giữ chỗ tồn kho, phê duyệt hồ sơ, bảo trì thiết bị và hỗ trợ khóa học. Chưa có các case này trong repo; không nhận bộ chain/pressure hiện có là đủ đại diện các miền đó.

Chia **6 development / 6 validation / 24 test**, phân tầng theo cỡ và họ. Mỗi cỡ có 1 dev, 1 validation, 4 test; mỗi họ cũng có 1 dev, 1 validation, 4 test. Dùng phân bổ cân bằng định trước; các biến thể của cùng một parent/workflow phải cùng split. Không chỉ đổi tên Ticket hoặc tạo biến thể cùng parent rồi rải sang test.

Các input tổng hợp ghi `PREPARED_FIXTURE` hoặc provenance tác giả phù hợp; structured quality allocation dựng sẵn không phải nhãn chuyên gia. Nếu dùng LLM để soạn input, lưu run/digest riêng và ghi LLM_GENERATED_INPUT; vẫn cần người kiểm input và freeze, không dùng LLM đó tự tạo gold semantic labels.

### 3.2. Diagnostic: sáu case không khả thi

Mỗi cỡ thêm một case có chuỗi cùng-Quantum mâu thuẫn với keep-apart. JSON vẫn hợp lệ. Chứng minh bằng closure độc lập; case nhỏ đối chiếu exhaustive. Chạy riêng với core, không đưa vào mẫu số optimality-gap của các case khả thi.

Các ca malformed JSON, source ID không tồn tại, protected rule, zero weights, đổi thứ tự/ID và đổi tên Quantum được giữ thành bộ guard/metamorphic tests. Bắt đầu bằng tests hiện có rồi bổ sung case mới; không gộp số tests thành số hệ thống thực nghiệm.

### 3.3. Dữ liệu đã có

Ticket/PetClinic, 12 oracle tricky cases và các lượt model đã xem: development/regression. Hai họ `chain`/`pressure` ở `studio_scale_cases.py`: synthetic scale baseline. Bộ nguồn extraction/P2 có protocol riêng: giữ trạng thái hiện tại, không mở model run qua gate blind chỉ vì lập benchmark phân hoạch.

## 4. Các phương pháp đối chứng

| Mã | Phương pháp | Phạm vi | Trạng thái trong repo |
|---|---|---|---|
| H0 | Chỉ các heuristic seed hiện có, canonicalize và kiểm ràng buộc | 4–50 | Có `seed_partitions`; cần adapter benchmark |
| E0 | Exhaustive oracle độc lập | 4/6/8 | Có enumerator sản phẩm; oracle độc lập mới cần viết |
| C0 | CP-SAT cùng objective | Tất cả cỡ, force CP trên case nhỏ để đối chiếu E0 | Có `analyze_cpsat`; harness cần gọi trực tiếp cho n≤8 |
| L1 | Một call LLM, tối đa một candidate, focus hiện hành | Tất cả cỡ đủ context | Chưa có runner riêng; dùng request stage đầu cùng schema/prompt, khóa recipe ablation |
| L5 | Recipe hiện tại PARTITION@3: tối đa năm call, dừng khi có ba nhóm riêng qua kiểm tra | Tất cả cỡ đủ context | Có `propose_quanta`, raw artifacts và UI; chưa có benchmark hàng loạt |
| H1, tùy chọn sau | LLM làm hint/seed cho CP-SAT | Khi cần đánh giá hybrid | Chưa triển khai; không nhận nhánh chấm điểm LLM hiện tại là hybrid search |

H0 rất cần thiết: CP hiện giữ các seed hợp lệ ngay cả khi search chưa tìm được nghiệm. Phải tách phần cải thiện do CP search với chất lượng seed ban đầu. Ghi số nghiệm/chi phí seed, trạng thái objective REQUESTED và các attempt; không gọi seed là nghiệm CP vừa tìm.

E0 không tái sử dụng `hard_constraints()`, `explain_candidate()`, `_cost_drivers()` hoặc enumerator sản phẩm để làm cả hai vế đối chiếu. Viết bộ kiểm tối giản từ raw fields, công thức trong protocol và enumeration độc lập. Đối chiếu Bell(4)=15, Bell(6)=203, Bell(8)=4.140 trước lọc; rồi kiểm toàn bộ feasible partitions, năm chi phí, L/U và tập optimum. Cần mutation tests làm sai từng rule/chi phí để chứng minh oracle phát hiện được sai lệch. Tests hiện có đối chiếu CP với Python là nền tảng, chưa thay thế hoàn toàn oracle này.

Oracle phải giữ đúng danh tính characteristic hiện hành: nhãn thủ công, ISO gắn NFR/source scope, canonical requirement và alias `duplicate_of`; không gộp mọi NFR cùng tên ISO thành một mục tiêu. Chi phí mix dùng `max(0, số nhãn trong nhóm − 1)`; UNKNOWN và các tập mode theo điều kiện phải được xử lý theo chính sách L/U đã khóa, không coi là cạnh miễn phí hoặc tự gán SYNC. Mô hình hard rules hiện có cho phép kiểm khả thi bằng closure; benchmark tối ưu phải khó cả về chi phí, không chỉ có case closure dễ.

## 5. Chỉ số cho LLM

Một episode là một lần chạy L1 hoặc L5 trên một case; các call bên trong L5 có điều kiện theo nhóm trước, không phải các mẫu độc lập. Giữ tất cả raw response, kể cả trùng/sai/failed; không retry ngoài recipe rồi chỉ chọn lượt đẹp.

| Chỉ số | Cách ghi và mẫu số |
|---|---|
| API completion | Episode/call thành công, timeout, wrong model, response bị cắt; giữ riêng từng lỗi |
| JSON/schema validity | Số response parse/schema hợp lệ / response nhận được; API không có response ghi riêng |
| Raw hard-feasibility | Số raw candidate đủ coverage và thỏa hard rules / raw candidate nhận được; không có candidate thì NA, không là 100% |
| Feasible episode rate | Số episode có ít nhất một candidate hợp lệ / toàn bộ episode yêu cầu, kể cả API failure |
| Unique feasible yield | Số phân hoạch riêng hợp lệ sau canonicalize; báo cả tỷ lệ episode đạt 3 cách chia |
| Duplicate rate | `(số candidate hard-feasible − số phân hoạch riêng hard-feasible) / số candidate hard-feasible`; đổi tên/thứ tự Q không tạo partition mới |
| Citation existence | Tỷ lệ evidence IDs trỏ đúng catalog; tên là kiểm reference, không gọi semantic precision |
| Objective quality | Best score trong pool, exact optimum hit/gap trên case nhỏ; không dùng score LLM tự viết |
| Diversity | Số partition riêng và số cost vector riêng; hai partition cùng vector vẫn khác cấu trúc |
| Cost/time | Client wall time, số call, input/output tokens, load duration và inference duration; tổng call của cả recipe |
| Stability | Biến thiên cấu trúc/vector/chi phí giữa các lần lặp; không yêu cầu mọi nghiệm đồng tối ưu có cùng nhóm |

Metric hậu kiểm sau human correction báo riêng: số component bị đổi Quantum, thời gian review thực đo, thay đổi chi phí và số proposal reject/defer. Không cộng kết quả đã được con người sửa vào tỷ lệ LLM tự giải đúng. Chưa có reviewer thật thì `review_time`, semantic labels và semantic accuracy đều null/NOT_MEASURED.

## 6. Chỉ số cho toán và đối chiếu hai hướng

Với tập khả thi \(\mathcal F_i\) của case nhỏ, oracle tính:

\[
J_i^*=\min_{P\in\mathcal F_i}J_i(P),\qquad
\Delta_i=\widehat J_i-J_i^*.
\]

Chỉ khi \(J_i^*>0\), báo thêm \(\mathrm{RelGap}_i=100\Delta_i/J_i^*\). Nếu optimum bằng 0, báo absolute gap và optimal-hit, relative gap để NA. Episode không có nghiệm ghi failure, không gán score 0; conditional median gap luôn đi kèm tỷ lệ failure và mẫu số để tránh chỉ báo các lượt thành công.

Ghi cho C0: coverage/hard violations của mọi candidate, vector mismatch với oracle, exact optimum hit ở cỡ nhỏ, thời gian build/search/validate, số nhóm, số candidate, incumbent cải thiện so H0, status và certificate scope. Tối ưu tuple lexicographic phải so đúng tuple primary; không dùng partition ID hoặc một gold partition tùy ý làm điều kiện đúng.

Với case lớn chưa có optimum được chứng minh, báo **best-known score** từ hợp các nghiệm đã kiểm của mọi phương pháp sau khi protocol khóa; chênh lệch tới best-known không gọi optimality gap. `FOUND_POOL` không phải toàn bộ miền khả thi/Pareto. FEASIBLE/UNKNOWN/OPTIMAL/INFEASIBLE phải phân biệt theo tài liệu OR-Tools [S2].

**Cảnh báo cho bộ thu số liệu:** `best_bound_numeric` hiện thuộc objective đã ghép radix cả tie-break, không phải luôn là cận dưới của scalar J. Không lấy nó trừ trực tiếp khỏi J. Chỉ báo solver gap khi adapter giải scalar J riêng hoặc giải mã bound được kiểm trên E0; nếu chưa làm, gap tới bound để NA và giữ certificate/status gốc.

Độ phủ Pareto chỉ có oracle toàn cục trên case nhỏ. Đặt \(V_i^*\) là tập **cost vector riêng** không trội toàn cục, \(H_i\) là pool trả về:

\[
\mathrm{ParetoCoverage}_i=
\frac{|\{v\in V_i^*: \exists P\in H_i,\ c(P)=v\}|}{|V_i^*|}.
\]

Báo riêng full pool và tối đa ba lựa chọn sau selector đã khóa. Case lớn chỉ báo không trội trong pool/hợp pool, không dùng mẫu số oracle không tồn tại. Có thể dùng performance profiles theo Dolan–Moré [S3] cho runtime tới một tiêu chí hoàn thành chung; không trộn thời gian tới feasible với thời gian tới proven optimum trên cùng biểu đồ.

## 7. Ngân sách và cách đo công bằng

Vòng test chính: 24 core cases × 5 lần lặp. L1 tối đa 120 call; L5 tối đa 600 call, tổng tối đa **720 generation calls**. Sáu diagnostic chạy một episode/method/case: thêm tối đa 36 call. Pilot dev và validation tính riêng, tối đa 72 call nếu mỗi case một episode ở mỗi method. Đây là ngân sách đề xuất, chưa tiêu thụ.

C0 thử deadline `1/5/15 giây` trên cùng 24 cases × 5 lần; tối đa 360 lượt, tổng giới hạn search 2.520 giây trước overhead, thực tế có thể dừng sớm. E0/H0 chạy cùng case và kiểm correctness; diagnostic không gộp vào runtime trung bình core.

- Panel **native recipe**: L1, L5, H0, C0-1s/5s/15s, E0-small. So cùng input nhưng công khai ngân sách khác nhau; không gọi đây là equal-compute comparison.
- Panel **matched wall time**, giai đoạn sau: cap 60 giây mỗi episode cho L5 và C0, process watchdog chung, lưu incumbent/candidate nhận trước deadline; response đến sau cap không tính. Chỉ chạy khi đã có timestamp/deadline instrumentation. Giữ native CP deadline lẫn wall time thật vì compile/IO/validation có overhead.
- Không chạy LLM/GPU và CP/CPU benchmark đồng thời. Ghi CPU, RAM, GPU, VRAM, OS, thread/worker, model digest, quantization, versions và options thực tế; không suy từ tên model.
- CP hiện seed 611, một worker; LLM @3 temperature 0, seed 713. Năm lần chạy với seed cố định chủ yếu đo runtime/độ ổn định, không mặc nhận năm sample reasoning độc lập. Sweep seed/temperature là ablation riêng, freeze trước test.
- Warm model: một warm-up riêng không tính vào score rồi chạy randomized block order theo case/method/repeat; randomization seed khóa trước. Cold start có bảng riêng, không trộn với warm latency. Ghi cả lỗi, số call thực và thời gian đã tiêu khi thất bại.
- Timer core bắt đầu sau khi có cùng snapshot typed graph, kết thúc sau validation/scoring/pool; timer end-to-end thêm load/serialize/report. Không chỉ dùng `total_duration` của một API response làm thời gian L5. Không giả định 25,51 giây của Ticket sáu component áp dụng cho case 50 component.
- Preflight context: request hiện từ chối trên 45.000 ký tự. Giữ case vượt giới hạn trong bảng capability/unsupported; không cắt nguồn âm thầm hoặc bỏ khỏi tổng số case đã đăng ký. Các số đo condition-on-supported ghi rõ mẫu số.

## 8. Phân tích và tiêu chí hoàn thành

1. Gate correctness: không candidate được chấp nhận nào vi phạm independent checker; mọi mismatch vector/oracle phải được điều tra. `all([])` không được tạo PASS: case có witness phải trả nghiệm hoặc báo failure. Case infeasible không lọt candidate được nhận; LLM trả rỗng/NO_VALID_PROPOSALS không là chứng minh nó nhận biết đúng INFEASIBLE.
2. Gate chứng minh toán: CP trên small cases khớp optimum primary của E0 khi chứng minh OPTIMAL; timeout vẫn giữ UNKNOWN/FEASIBLE đúng phạm vi. CP phát hiện INFEASIBLE phải có certificate/closure phù hợp. Seed có score tốt chưa tự biến trạng thái search thành OPTIMAL.
3. Bảng chính theo size/family/method: số case và failure trước, rồi feasible/unique yield, exact gap hoặc best-known deviation, Pareto coverage, median/IQR thời gian và token. Luôn có bảng từng case, không chỉ một số trung bình.
4. Đơn vị thống kê là case/parent case. Gộp repetitions trong từng case trước khi bootstrap khoảng tin cậy; paired comparisons dùng cùng case. Không lấy 120 episode hoặc 600 call làm 120/600 hệ thống độc lập. Nếu dùng Wilcoxon/Friedman và post-hoc, khóa comparison/hypotheses, kiểm điều kiện và điều chỉnh multiple testing; [S4] là tham khảo phương pháp, không tự chứng minh thiết kế này đủ power.
5. Không đặt sau khi xem test một ngưỡng “LLM phải đạt 90%”. Kết quả LLM kém vẫn là kết quả nghiên cứu hợp lệ; tiêu chí hoàn thành là protocol, dữ liệu và phân tích trung thực. Toán tối ưu J không chứng minh J mô tả đầy đủ kiến trúc tốt; chưa hiệu chuẩn weights/quality measurements giữ giới hạn G5.

## 9. Track ngữ nghĩa và Human Review tùy chọn

Không chặn benchmark formal bởi việc chưa có nhãn. Nếu cần công bố chất lượng suy luận requirement, ISO, SYNC/ASYNC hoặc rationale entailment, lập study riêng: source-only worksheet, rubric cố định, hai annotation độc lập và adjudication theo protocol tương ứng trước inference. Không dùng model vừa đánh giá tự tạo gold hoặc gọi human approval trên UI là expert reference. Giữ `UNRESOLVED`, scope đa đáp án và provenance từng nhãn; không buộc một kiến trúc duy nhất nếu nguồn chấp nhận nhiều phương án.

Hiện `studio_evaluation.py` đánh giá extraction QUALITY/INTERACTION/SEPARATION, không phải runner benchmark partition/rationale. Không dùng khóa extraction cũ hoặc kết quả Ticket đã xem để nhận là một nghiên cứu blind mới. Actor chỉ là tên để truy lịch sử, không phát triển xác thực danh tính.

Human-in-the-loop có thể nghiên cứu riêng sau đó: cùng input, phân bổ thứ tự phương án trước, ghi thời gian thực, sửa assignment và rationale, rồi tính lại chi phí. Tách outcome trước/sau review và không gộp vào LLM-only. Không có người tham gia thì để chưa đo; không thêm labels giả để hoàn thành báo cáo.

## 10. Việc cần làm và thứ tự triển khai

| Mốc | Công việc | Đầu ra/điều kiện qua |
|---|---|---|
| B0 | Khóa protocol, objective, recipes, seed, split và chỉ số | Đã khóa manifest, objective WEIGHTED và recipe L1/L5; fixture hash trong corpus manifest |
| B1 | Tạo 36 core + 6 diagnostic, provenance và source IDs; kiểm witness/split | Đã tạo corpus PREPARED_FIXTURE, split 6/6/24, witness chỉ chứng minh khả thi |
| B2 | Oracle độc lập E0, force CP small, H0 và mutation tests | Đã thêm oracle/checker độc lập, đối chiếu ca nhỏ và mutation cost/hard rule |
| B3 | Batch runner L1/L5/C0, logging, resume, timeout/status; scorer chung độc lập | Đã thêm runner, raw artifacts, resume, CSV/JSON/Markdown và GPU telemetry; 8 test benchmark mới qua |
| B4 | Chạy 6 dev rồi 6 validation, sửa lỗi ở dev; khóa phiên bản cuối | Đã chạy đủ 6 dev một lượt; validation chưa chạy theo giới hạn prompt/nhiệt |
| B5 | Chạy 24 test + diagnostic, tổng hợp bảng/plots, error analysis | Đã chạy 3/24 test; hai ca chọn trước, thêm F2-N08 sau pilot đầu. L5-N50 bị hủy ở 82°C; case bổ sung đạt tối đa 74°C. Không chạy validation/diagnostic hoặc đủ holdout; 48 prompt + 3 warm-up |
| B6, tùy chọn | Equal-wall-time, sensitivity objective, hybrid hoặc semantic annotation | Protocol bổ sung riêng; không đổi số liệu primary |

Ước lượng ban đầu B0–B5 là 5–7 buổi; lượt demo/nghiên cứu này được thu nhỏ sau khi đo runtime GPU thật. Mỗi mốc code/test/docs → review staged diff/secret scan → Conventional Commit → push feature → kiểm SHA/CI. Không merge main, không stage hàng loạt `runs/`, không sửa artifacts lịch sử.

## 11. Công cụ hiện có và phần chưa có

Lệnh sau **đã có**, chỉ chạy synthetic scale backend; không phải toàn bộ benchmark hai hướng:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_studio_backend.py --sizes 9 12 20 50 --family chain pressure --seconds 6
```

Lệnh regression hiện có:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m compileall -q app.py research_app.py eqcr tests
```

Các thành phần mới nằm trong `eqcr/studio_benchmark_cases.py`, `eqcr/studio_benchmark_oracle.py`, `scripts/run_quantum_partition_benchmark.py` và `scripts/summarize_quantum_partition_benchmark.py`. `scripts/studio_evaluation.py` không thay thế benchmark phân hoạch; runner scale tổng hợp cũ vẫn là một đối chứng khác.

Artifacts đề xuất, **chưa tạo**:

```text
benchmarks/quantum-v1/                  # sources/schema/split khi đã review; input có provenance
runs/quantum-studio/benchmarks/<id>/
  frozen-manifest.json
  oracle/                              # không gửi model
  raw/<case>/<method>/<repeat>/         # input, requests, responses, solver attempts, review riêng
  episodes.csv
  candidates.csv
  failures.csv
  summary.json
  figures/
```

Mỗi episode lưu input/code/request/response hash, method/recipe/budget/repeat, model/solver version, stage count/tokens/timing, status, checker result, canonical partition, vector, cost, oracle/BKS scope, input/group/decision provenance. CSV tách episode và candidate để duplicate, empty và failure không mất khỏi mẫu số.

## 12. Nguồn phương pháp và phạm vi áp dụng

- **[S1] Kambhampati et al., 2024.** *Position: LLMs Can’t Plan, But Can Help Planning in LLM-Modulo Frameworks*, ICML, PMLR 235:22895–22907. Tham khảo tách candidate generator với external verifier; không dùng bài này suy ra accuracy của qwen3:4b hoặc tuyên bố repo đã có full LLM-Modulo planning. [PMLR chính thức](https://proceedings.mlr.press/v235/kambhampati24a.html).
- **[S2] Google OR-Tools, CP-SAT Solver.** Dùng định nghĩa trạng thái và giới hạn chứng minh; giữ version thực cài trong manifest. [Tài liệu chính thức](https://developers.google.com/optimization/cp/cp_solver). Cơ sở solver: Perron, Didier, Gay, *The CP-SAT-LP Solver*, CP 2023, DOI `10.4230/LIPIcs.CP.2023.3`; bài mô tả solver, không hiệu chuẩn objective kiến trúc của repo. [Dagstuhl](https://drops.dagstuhl.de/entities/document/10.4230/LIPIcs.CP.2023.3).
- **[S3] Dolan & Moré, 2002.** *Benchmarking optimization software with performance profiles*, Mathematical Programming 91:201–213, DOI `10.1007/s101070100263`. Tham khảo tổng hợp phân bố hiệu năng; profile chỉ có nghĩa khi tiêu chí hoàn thành/mẫu số thống nhất. [Nhà xuất bản](https://doi.org/10.1007/s101070100263), [bản tác giả](https://arxiv.org/abs/cs/0102001).
- **[S4] Demšar, 2006.** *Statistical Comparisons of Classifiers over Multiple Data Sets*, JMLR 7:1–30. Tham khảo so sánh paired qua nhiều dataset/case và kiểm định nhiều phương pháp; áp dụng cho benchmark này là thiết kế được đề xuất, không là bằng chứng power hoặc independence sẵn có. [JMLR](https://www.jmlr.org/papers/v7/demsar06a.html).

Các quy mô, splits, ngân sách và tiêu chí ở tài liệu này là lựa chọn thiết kế benchmark của dự án, không nhận là cấu hình chuẩn được các nguồn trên chứng minh tối ưu. Kết quả thực đo một mẫu nhỏ nằm ở [báo cáo benchmark](LLM_VS_MATH_BENCHMARK_RESULTS.md); không suy rộng từ ba test case hoặc báo semantic metric khi không có nhãn độc lập.
