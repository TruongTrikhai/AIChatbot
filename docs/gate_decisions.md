# Biên bản Gate A — Ngày 25 (E6-best + Qwen base trên Dev)

Ngày 22/12/2026 · Việt Nam · Dữ liệu: Dev v1 đã khóa (120 câu, `split=dev`) · Chưa công bố bất kỳ câu hỏi hay nhãn nào từ Blind Test / Release Adversarial.

**Quyết định Gate A: đã chẩn đoán được các lỗi chính; không mở Gate B và không chi CU cho fine-tune retriever lúc này.** Điểm nghẽn nổi bật trong thí nghiệm có kiểm soát là hành vi bộ sinh (mã hành động/định dạng, xử lý câu không cần bằng chứng, nội dung điều kiện), là lý do hợp lý để ưu tiên sửa hành vi bộ sinh; tuy nhiên chưa đủ bằng chứng loại trừ tác động của định tuyến và truy xuất, và lượt E2E khắc phục ở mục 7 cho thấy router/verifier/L4 cũng là nút cổ chai. Tiếp tục chuẩn bị Ngày 26 theo lịch; chỉ xem lại Gate B khi pilot và audit dữ liệu chứng minh được nhu cầu và có dữ liệu đạt chuẩn.

[Số liệu tổng hợp Gate A gốc](gate_decisions.json) (giữ nguyên làm mốc lịch sử) · [Số liệu khắc phục D24–25](gate_decisions_remediation.json) · [Báo cáo khắc phục](audit_remediation_d24_d25.md) · [Chương trình](../src/utils/full_generation_d25.py) · [Kiểm thử](../tests/test_full_generation_d25.py)

## 1. Đã chạy gì

- **E6-best** là cấu hình truy xuất D23 đã chọn: BM25 `whitespace` độc lập + Dense BGE-M3, RRF k=20 trên 40 ứng viên mỗi danh sách, xếp hạng lại 25 đoạn bằng BGE-reranker-v2-m3, lấy top 5 rồi thêm đoạn cha và dẫn chiếu một bước trong ngân sách 1.200 + 1.200 token Qwen; áp bộ lọc hiệu lực đã hiệu chỉnh D20–D21. Bảng xếp hạng D23 được lọc bằng `applicable_date` chuẩn nên E6 phụ thuộc nhãn khi chọn ngữ cảnh dù lời nhắc không ghi nhãn; hạn chế này được audit P1.3 nêu và được xử lý riêng ở lượt E2E mục 7.
- Giữ nguyên lời nhắc D19 của E0/Oracle, đổi đầu vào `can_cu` thành ngữ cảnh E6. Không gọi `QueryRouter`, bộ kiểm chứng câu trả lời hay máy tính trong E6; E6 chỉ đo bộ sinh với ngữ cảnh tự tìm. Lượt E2E khắc phục ở mục 7 mới chỉ nhận câu hỏi + ngày hỏi và gọi router/temporal/retrieval/rerank/expansion/generation/calculator/verifier thật.
- Mô hình: Qwen2.5-7B-Instruct GGUF Q4_K_M, revision `bb5d59e…`, llama.cpp b13548 Vulkan1; context 4096, batch 6, tối đa 192 token sinh, temperature 0, seed 20261217, KV q8_0, 18 lớp GPU, 8 luồng. Khác D19 ở chỗ context 4096 thay cho 2048 và batch 6 thay cho 12 để giữ ngữ cảnh E6 tối đa 3.218 token.
- 120/120 câu có kết quả; **0 bị cắt**; token đầu vào nhiều nhất 3.218 (< 4096 − 192). 191.047 token đầu vào, 6.937 token đầu ra; bắt đầu 17:54:44Z, kết thúc 18:06:31Z (707,24 giây, gồm khởi động), 9,81 token đầu ra/giây; VRAM thiết bị cao nhất 3.689 MiB, 132 mẫu khoảng 5 giây; 0 CU Colab, 0 giờ Kaggle, một dòng `local_gpu` trong [sổ compute](../logs/compute_budget.csv).
- Chấm một lượt cho mỗi câu theo đúng thang D19, người chấm `codex_ai`, không có người duyệt độc lập (`human_approved = 0`). Với các đầu ra trùng từng byte với một đầu ra D19, dùng lại nguyên mã đã chấm (23 trường hợp). Đây là chấm AI trên nhãn Dev nội bộ nên các kết luận dưới đây là tạm thời.

## 2. Kết quả so với E0 và Oracle

| Chỉ số (n = 120) | E0 — không nguồn | Oracle — nguồn vàng | **E6-best** |
|---|---:|---:|---:|
| Có trả lời (Answer Coverage) | 96 (80,00%) | 107 (89,17%) | 107 (89,17%) |
| Đúng nội dung / số đã trả lời | 14/96 (14,58%) | 70/107 (65,42%) | **72/107 (67,29%)** |
| Đúng mã hành động | 74 (61,67%) | 77 (64,17%) | **86 (71,67%)** |
| Thành công toàn bộ (mã đúng + nội dung đúng + không cắt) | 13 (10,83%) | 60 (50,00%) | **67 (55,83%)** |
| Từ chối nhầm bằng mã `abstain` / 93 câu cần căn cứ | 14 (15,05%) | 1 (1,08%) | 2 (2,15%) |
| Đã trả lời / số câu cần trả lời (Answerable Coverage) | 82/93 (88,17%) | 92/93 (98,92%) | 92/93 (98,92%) |
| Mã không hợp lệ | 8 | 18 | 10 |
| Bị cắt | 0 | 0 | 0 |
| P50 / P95 cho một yêu cầu (chạy song song) | 26,91 / 58,93 giây | 29,89 / 56,90 giây | 33,10 / 56,01 giây |
| Token đầu vào / đầu ra | 36.788 / 5.813 | 64.206 / 6.023 | 191.047 / 6.937 |

**Khoảng tin cậy ghép cặp (10.000 lần bootstrap theo 101 nhóm tình huống, seed 20261217):**

| Chênh lệch | Overall Success | Action Accuracy | Answer Coverage | Answer Correctness |
|---|---:|---:|---:|---:|
| E6 − E0 | **+45,00 điểm %** [36,28; 53,60] | +10,00 [2,44; 17,80] | +9,17 [4,17; 14,84] | +52,71 [42,84; 62,18] |
| E6 − Oracle | +5,83 [−5,08; 16,52] | +7,50 [0,83; 14,41] | 0,00 [−2,44; 2,54] | +1,87 [−8,65; 12,27] |

E6 hơn E0 rất rõ. So với Oracle, E6 cao hơn **điểm ước lượng** +5,83 điểm % overall success nhưng khoảng tin cậy 95% là [−5,08; 16,52] nên **có chứa 0**; chưa xác định biên không thua kém nên **không đủ cơ sở kết luận E6 không thua Oracle**. Chỉ riêng Action Accuracy tăng có ý nghĩa thống kê so với Oracle (+7,50 điểm %, CI [0,83; 14,41]). E6 và Oracle có cùng tỷ lệ trả lời (107/120); Answer Correctness E6 nhỉnh hơn 1,87 điểm % nhưng khoảng tin cậy rộng [−8,65; 12,27].

## 3. Phân tích lỗi Dev

### 3.1 Mã hành động và định dạng

Bảng nhầm lẫn theo `expected_action` → hành động dự đoán (120 câu):

| Mong đợi ↓ / Dự đoán → | answer | clarify | abstain | invalid | Tổng | Thành công |
|---|---:|---:|---:|---:|---:|---:|
| answer | 82 | 0 | 2 | 7 | 91 | 66 (72,53%) |
| calculate | 2 | 0 | 0 | 0 | 2 | 0 |
| clarify | 5 | 1 | 5 | 2 | 13 | 0 |
| abstain | 1 | 0 | 3 | 1 | 5 | 1 |
| out_of_scope | 5 | 0 | 1 | 0 | 6 | 0 |
| escalate | 1 | 1 | 1 | 0 | 3 | 0 |

- **10/120 đầu ra (8,33%) thiếu dòng mã hành động hợp lệ**; trong đó **5 câu nội dung đã đúng** (A) — chỉ vì thiếu mã nên không tính thành công. Đây là điểm mất rẻ nhất.
- **27 câu không cần bằng chứng chỉ thành công 1 câu (3,70%)**; đúng mã hành động 4/27. Riêng `clarify` 0/13 (1 câu dự đoán đúng mã nhưng hỏi thiếu/sai), `out_of_scope` 0/6 (5 câu trả lời như thường, 1 abstain), `escalate` 0/3, `abstain` 1/5.
- 91 câu `answer`: đúng mã 82 (90,1%); 66 thành công toàn bộ (72,53%). 25 câu trượt gồm 16 câu đúng mã nhưng nội dung sai/thiếu, 7 invalid, 2 abstain.
- `calculate`: 0/2. Cả hai câu đều bị trả lời như câu hỏi thường, không gọi máy tính D24; một câu đúng đáp số nhưng lập luận từng phần sai. Chưa có câu tính nào đạt.

### 3.2 Phân rã 53 câu trượt

| Nhóm nguyên nhân | Số câu | Ghi chú |
|---|---:|---|
| Đúng mã, sai/thiếu nội dung | 19 | 16 câu `answer` (W 11, P 5) cộng 1 `clarify` và 2 `abstain` đúng mã nhưng nội dung chưa đạt |
| Mã hợp lệ nhưng sai hành động | 24 | trong đó 3 câu nội dung đã đúng |
| Mã không hợp lệ | 10 | trong đó 5 câu nội dung đã đúng |
| **Tổng** | **53** | **67/120 thành công** |

Có **8 câu nội dung đúng nhưng chỉ thất bại vì mã hành động** (5 invalid + 3 sai mã). Chữa riêng 5 câu thiếu mã đưa lên 72/120 (60,0%); nếu sửa được cả 8 câu mã hành động thì trần là 75/120 (62,5%). Đây là bằng chứng rằng kỷ luật đầu ra đang là một nút cổ chai quan trọng.
- Theo độ khó: easy 26/37 (70,3%), medium 28/53 (52,8%), hard 13/30 (43,3%).
- Theo dạng: câu một căn cứ 38/46 (82,6%), nhiều căn cứ 28/47 (59,6%), không cần căn cứ 1/27 (3,7%).
- Theo nhóm: wage_overtime 14/20, leave 12/20, social_insurance 11/19, termination 11/21, contract_probation 10/18, unemployment_insurance 7/14, multi_topic 2/2, out_of_scope 0/6.
- Lỗi theo chế độ thời gian: current 58/96, historical 3/4, transitional 3/3, upcoming 2/2, out_of_coverage 1/3, missing_date 0/3, not_applicable 0/9.

### 3.3 Đủ căn cứ so với thiếu căn cứ

`profiles` so tập `version_id` trong ngữ cảnh E6 với các bộ căn cứ bắt buộc (không cộng điểm cho nguồn hỗ trợ hay ngữ nghĩa):

| Mức đủ căn cứ E6 | Số câu | E6 thành công | Oracle | E0 |
|---|---:|---:|---:|---:|
| complete — đủ trọn một bộ bắt buộc | 69 | 52 (75,4%) | 43 (62,3%) | 10 |
| partial — có một phần | 20 | 13 (65,0%) | 13 | 1 |
| miss — không có căn cứ nào | 4 | 1 (25,0%) | 2 | 1 |
| not_required — không cần bằng chứng | 27 | 1 (3,7%) | 2 | 1 |

Trong 93 câu cần căn cứ, E6 có ngữ cảnh **complete 69 (74,2%)**, partial 20, miss 4. Nhóm complete thành công 52/69 (75,4%) so với nhóm chưa complete 14/24 (58,3%) — chênh 17,1 điểm % theo hướng truy xuất vẫn còn tác dụng. Tuy nhiên E6 lại hơn Oracle ở nhóm complete (52 so với 43) và bằng Oracle ở partial: ngữ cảnh E6 (nhiều đoạn có thể dùng) không thua ngữ cảnh vàng một bộ. Nói cách khác, khoảng cách 15 câu so với mục tiêu đủ căn cứ 85% là thật nhưng không giải thích phần lớn 53 lỗi: 27 câu không cần căn cứ chỉ đạt 1, và 10 câu lỗi định dạng nằm ngoài tác động của truy xuất.

### 3.4 QueryRouter hiện có (chẩn đoán bổ sung, không tham gia E6)

Cho `QueryRouter` D15 chạy trên cùng 120 câu và ngày hỏi: **68/120 (56,7%)** khớp mã hành động, 91/120 khớp ngày áp dụng, 73/120 khớp nhu cầu bằng chứng. Trong 91 câu `answer`, 28 câu bị định tuyến thành `clarify`; 5 câu bị đẩy thành `out_of_scope`. So sánh tham khảo: bộ sinh E6 tự in mã đúng 86/120 (71,7%). Do đó không dùng nguyên trạng router này làm tầng quyết định hành động cho luồng cuối; phải hiệu chỉnh hoặc thay bằng chính sách dựa trên bằng chứng. Đây chỉ là chẩn đoán, không phải một arm thực nghiệm.

## 4. Quyết định Gate A

1. **Hướng ưu tiên ban đầu: hành vi bộ sinh, nhưng chưa đủ bằng chứng loại trừ định tuyến/truy xuất.** Trong thí nghiệm E6 có kiểm soát, E6 chỉ cao hơn Oracle ở điểm ước lượng (+5,83 điểm % overall, khoảng tin cậy chứa 0) nên không được dùng câu “E6 ≥ Oracle” như kết luận thống kê; chỉ Action Accuracy tăng có ý nghĩa. Các lỗi rõ vẫn nằm ở mã hành động (34/120 câu lệch mã, trong đó 10 invalid), nhóm không cần bằng chứng (1/27) và nội dung (19 câu đúng mã sai nội dung). Tuy nhiên lượt E2E khắc phục sau đó cho thấy khi bật router thật, kiểm chứng/L4 và máy tính thật, chất lượng đầu-cuối sụt mạnh; vì vậy chưa đủ cơ sở khẳng định bottleneck duy nhất là bộ sinh hay biện minh cho một vòng tiêu CU retriever.
2. **Không mở Gate B, không chi CU cho embedding/reranker lúc này.** Đo lại Gate B sau D26–D27 khi pilot và audit dữ liệu cho thấy rõ bottleneck ở dense/reranker, và khi có tập multi-positive + hard-negative đạt audit. Kết quả D25 chỉ là đầu vào chẩn đoán, không tự động mở Gate B hay Gate C.
3. **Ưu tiên trước khi mở Gate C (D30–D31):** (a) bắt buộc đúng dòng mã hành động — thử prompt v2 hoặc grammar/constrained decoding, đo bằng arm mới, không ghi đè E6; (b) sửa hiệu chuẩn `clarify`/`abstain`/`out_of_scope`/`escalate` (1/27) và ngưỡng gọi bộ kiểm chứng; (c) nối `calculate` vào máy tính D24 theo structured tool calling thay vì để LLM tự tính (0/2); (d) chữa 16 câu `answer` sai/thiếu nội dung bằng dữ liệu và lời nhắc có kiểm chứng ở D31–D32, không bằng cách tăng ngữ cảnh tràn lan.
4. **Khả thi SFT/calculator trước D26.** SFT là khả thi về kỹ thuật (Qwen 7B + QLoRA local/Kaggle đã có kế hoạch nhưng chưa mở) và nhắm trúng các lỗi hành vi/nội dung; chưa chi CU và chưa mở gate nào vì phải giữ điều kiện Gate C (so sánh Base Generator trên Best Retriever, D30). Máy tính D24 có 3 quy tắc; bộ kiểm thử máy tính được mở rộng sau khắc phục (72 test trong `tests/test_calculator.py`, tổng 848 test toàn bộ tại thời điểm bàn giao) nhưng hồ sơ quy tắc vẫn chờ chuyên gia thẩm định; không dùng làm đáp án vàng SFT cho tới khi được duyệt. 0/2 câu `calculate` là tín hiệu rõ cần tích hợp công cụ ở D39.
5. **Không thêm bước sửa corpus/rewrite nào trong D25.** Các điều kiện truy xuất đã đo (thứ hạng, mở rộng, thời gian) đều phản ánh đúng như D23; sửa mà không có thí nghiệm đối chứng sẽ làm bẩn phép đo. Các thử nghiệm prompt/format nếu có phải ở arm riêng (ví dụ `prompt_v2`) và báo cáo kèm cỡ mẫu cần thiết.

## 5. Giới hạn

- Nhãn Dev và mark đều do AI tạo/chấm (`human_approved = 0`); chưa có thẩm định pháp lý độc lập. Kết quả không dùng để tuyên bố chất lượng pháp lý.
- Chấm là một lượt cho mỗi câu; không đo inter-annotator agreement. 23 đầu ra trùng byte với D19 được tái sử dụng mã cũ; phần còn lại chấm mới. Cùng một người chấm nên không loại trừ thiên lệch kỳ vọng.
- E6 chỉ chạy một lần, temperature 0, seed cố định, batch 6; chưa đo biến thiên do sinh. Bootstrap chỉ phản ánh biến thiên do chọn nhóm câu hỏi.
- Đây là kết quả trên Dev (tập phát triển); không phải ước lượng trên Blind Test hay Release. Không được dùng để tinh chỉnh các tập kín.
- Ngoài E6: 2 câu `calculate` chưa được chạy qua máy tính; chưa chạy E11b–E11d; E7–E9 `not run` (Gate B chưa mở).
- Lúc đọc lại Dev, thư mục khóa `data/eval/v1` báo PermissionError từ Windows. Đã dùng bản snapshot byte-identical trong `outputs/day25/snapshot` và xác minh lại SHA-256 với `configs/split_manifest.json` / `.sha256`; chưa ghi sai lệch dữ liệu.

## 6. Chạy lại

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --build
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --generate
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --router-audit
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --bind-marks
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --report
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase prepare
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase run
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase review-sheet
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase bind-marks
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase score
.\.venv\Scripts\python.exe -X utf8 -m src.utils.e2e_dev_d26 --phase baseline-arms
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_report
.\.venv\Scripts\python.exe -X utf8 outputs\remediation_d24_d25\replay_remediation.py
```

`--build` ghi requests/profiles/manifest; `--generate` tiếp tục từ các tệp đã có nếu protocol và payload còn khớp; `--bind-marks` buộc nhãn D25 gốc với mã mẫu và hash đầu vào/đầu ra tại `outputs/remediation_d24_d25/e6/marks_bound.json` (không sửa bản gốc `outputs/day25/e6/marks.json`); `--report` xác minh lại manifest và ghi `outputs/remediation_d24_d25/e6/summary_controlled.json` thay vì ghi đè JSON/báo cáo gốc. E2E và báo cáo tổng hợp sau khắc phục ghi dưới `outputs/remediation_d24_d25/` và [gate_decisions_remediation.json](gate_decisions_remediation.json). Toàn bộ câu hỏi, câu trả lời và nhãn từng câu nằm trong các thư mục `outputs/` cục bộ, không đưa lên Git.

## 7. Cập nhật khắc phục audit D24–25

Chi tiết đầy đủ ở [báo cáo khắc phục](audit_remediation_d24_d25.md) và [số liệu khắc phục](gate_decisions_remediation.json). Phần 1–5 ở trên được giữ làm mốc lịch sử; các câu diễn giải quá mạnh đã được sửa trực tiếp ở mục 2 và mục 4 (đặc biệt bỏ kết luận “không thua Oracle”), và mục này ghi rõ cập nhật sau khắc phục.

- **Không ghi đè artifact gốc**: `docs/gate_decisions.json`, `outputs/day25/*`, `outputs/day24/*` giữ nguyên. E6 có kiểm soát vẫn là **67/120** (55,83%) với nhãn `codex_ai`, `human_approved = 0`; nhãn gốc nay được buộc với `sample_id` + hash đầu vào/đầu ra và từ chối khi văn bản/hash đổi hoặc mã không phải một ký tự hợp lệ.
- **Chuẩn hóa giao thức**: E0 và Oracle được chạy lại với `context 4096`, `batch 6`, `max_tokens 192` (cùng cửa sổ/cỡ lô với E6 cũ và E6 E2E; các trường model/revision/seed/temperature/precision/kv/gpu_layers/runtime/threads trùng nhau, chỉ khác nhiệm vụ/prompt theo nhánh). Đầu ra E0 chuẩn hóa khác byte 49/120 dòng so với D19 do tính không tất định của sinh GPU dù temperature 0; các dòng khác được chấm lại bởi AI (không phải người) và ghi rõ nguồn gốc.
- **E6 E2E**: chỉ nhận câu hỏi + ngày hỏi; tự định tuyến, chọn ngày, truy xuất E3 + rerank BGE + expansion, sinh lựa chọn đoạn trích bằng Qwen, kiểm chứng + L4 + calculator thật; đầu ra khóa bằng hash trước khi đọc nhãn. Kết quả chỉ **1/120** thành công; xem bảng và phân tích lỗi theo bước trong báo cáo khắc phục. Kết quả này không được dùng để kết luận bộ sinh E6 đã đủ tốt hay để mở Gate B.
- **Gate A sau khắc phục**: vẫn giữ **Gate B đóng**, không chi CU. E6 có kiểm soát hơn E0 rõ rệt nhưng so với Oracle chỉ hơn điểm ước lượng +3,33 điểm % ở bản chuẩn hóa (CI 95% [−7,02; 13,68] chứa 0; mốc lịch sử D19 +5,83 điểm % với CI [−5,08; 16,52] cũng chứa 0); không đủ cơ sở khẳng định E6 không thua Oracle. Nút cổ chai không còn chỉ quy cho bộ sinh: luồng E2E cho thấy router trả trực tiếp sai và verifier/expander L4 chặn quá nhiều câu. Ưu tiên trước khi mở Gate B/C: người duyệt nhãn độc lập, sửa router/verifier/L4/câu trả lời trực tiếp, đo lại bằng arm mới có khóa đầu ra, xử lý ACL `freeze_splits`; không dùng verifier/calculator tự động nhận nhãn SFT.

## 8. Cập nhật khắc phục vòng 2 (22/12/2026)

Chi tiết đầy đủ ở [báo cáo khắc phục vòng 2](audit_remediation_round2_d24_d25.md), số liệu ở [gate_decisions_round2.json](gate_decisions_round2.json), bàn giao ở [plans/10_ban_giao_sau_remediation_round2.md](../plans/10_ban_giao_sau_remediation_round2.md). Bản Gate A gốc và các artifact lịch sử được giữ nguyên.

- **Ablation Dev (120 câu, điểm AI tạm thời, `human_approved=0`)**: R0 lịch sử **1/120**; R1 router + phản hồi trực tiếp **28/120**; R2 multi-evidence verifier trên router cũ **39/120**; R3 calculator/fact extraction **3/120**; R4 đầy đủ **83/120 (69,17%)**. R4: Action Accuracy 93,33%, Answer Coverage 70,83%, Answer Correctness 69,41%, Answer Risk 30,59%, False Refusal 4,30%, Abstention 7,50%, Calculator 2/2, Clarification Quality 12/13. R4−R0 +68,33 điểm % (CI95 [59,82; 76,23]); R4−R2 +36,67 [28,18; 45,38]. R4 còn 26 câu trả lời trích đoạn bị chấm W do thiếu ý/ngữ cảnh cha hoặc chọn đoạn liên quan chưa trực tiếp.
- **Router**: action 68/120 → **116/120**, ngày 91/120 → **113/120**, nhu cầu bằng chứng 73/120 → **116/120**; phép năm Dev tính đúng 15/16 ngày; phản hồi trực tiếp tự nhiên không lộ mã nội bộ. Còn 4 câu mơ hồ ngày được hỏi lại thay vì đoán.
- **Kiểm chứng nhiều căn cứ**: phân biệt parent/child/condition/exception/transitional/internal_clause/cross_document/implementing_guideline/definition; parent không còn bị coi là ngoại lệ thiếu; bổ sung có giới hạn theo ngân sách token/bước; reason code tách theo loại lỗi. D24 verifier graph sửa V49/V55: NLI/rubric reporting graph đều false-support 0/13, accuracy lần lượt 0,882/0,941; 56 nhãn vẫn `pending_human`.
- **Nguyên tắc dữ liệu/khóa**: đầu vào suy luận tách vật lý chỉ còn `ngay_hoi/cau_hoi`; output khóa trước khi chấm; phiếu duyệt v2 gắn hash input/output/sample/run/protocol đầy đủ; không cho gắn lại điểm cũ khi output đổi; migration cũ cần anchor; tách điểm AI/người. Lock v1 lịch sử và lock v2 mới đều được kiểm tra đủ protocol từng nhánh, so sánh riêng tham số dùng chung.
- **Tài nguyên**: chỉ GPU local RTX 3050; 5 dòng `D26R` trong sổ compute, tổng 0,223983 giờ GPU, `cu_used=0` (gồm một lượt encode/rerank thất bại được ghi thật); Colab còn 199,73 CU không dùng; Kaggle 0 job; Antigravity quota còn Gemini 71%/99%, Claude/GPT 69%/95% sau 4 lượt mô tả giả lập.
- **Kiểm thử**: **883 passed** (848 trước sửa, thêm 35 test), Ruff sạch, `git diff --check` sạch; `freeze_splits --before-training` vẫn PermissionError ACL `data/eval/v1` nhưng băm manifest/splits khớp (chỉ băm, không đọc nội dung Blind/Release).
- **Quyết định**: vẫn **Gate B đóng**, chưa triển khai D26, chưa fine-tune, không mở Blind/Release; sẵn sàng ở mức chuẩn bị pilot có người rà soát, chưa đủ điều kiện tự động duyệt nhãn SFT do chưa có người duyệt độc lập và 26 câu W cần rà nội dung.

## 9. Sau audit vòng 2 Ngày 24–25

[Báo cáo sau sửa](remediation_d24_d25_round3.md) và [số liệu tổng hợp](gate_decisions_round3.json) ghi nhận R4 đạt 72/120 theo đánh giá AI tạm thời, giảm từ 83/120. Số câu đã trả lời nhưng sai hoặc thiếu ý giảm từ 26 xuống 20. Tỷ lệ từ chối nhầm tăng từ 4,30% lên 22,58%. Phát lại khớp 120 phản hồi và 80 yêu cầu chọn đoạn. Đã xác minh thành công bộ chia dữ liệu bằng `freeze_splits --before-training`. Giữ Gate B đóng trong khi chờ rà nội dung và 56 nhãn verifier.

## 10. Ngày 27 · Gate B vẫn đóng

[Pilot Ngày 26](teacher_selection.md) chưa chọn được teacher để sinh hàng loạt. [Báo cáo kiểm tra mẫu âm](false_negative_audit.md) ghi nhận 60 câu dự thảo, 35 câu cách ly, 25 câu chờ người duyệt và 0 mẫu âm được xác nhận. Rà AI đã chuyển 12 cặp sang nhóm thay thế hoặc bổ trợ. Chưa đủ điều kiện huấn luyện dense hoặc reranker. Không dùng CU trong Ngày 27.

## 11. Ngày 28 · Gate B cho embedding đóng

[Kiểm tra lại và quyết định](dense_gate_d28.md) cùng [số liệu Dev](dense_gate_d28.json) xác nhận chưa có mẫu âm được người duyệt xác nhận. Hợp hai nguồn đủ 75/93 câu trước khi cắt còn 25 đoạn, sau đó đủ 62/93. Tăng độ sâu dense từ 40 lên 80 hoặc 160 vẫn giữ nguyên 62 câu đủ bộ ở ngưỡng 25. Giữ BGE-M3 gốc và BM25 độc lập. Bỏ qua pilot, fine-tune và lập lại chỉ mục. E7 chưa chạy. Ngày 28 dùng 0 CU. Quyết định về reranker dành cho Ngày 29.

## 12. Ngày 29 · Gate B cho reranker đóng

[Thử nghiệm reranker](reranker_gate_d29.md) và [số liệu](reranker_gate_d29.json) ghi nhận 63/93 câu Dev đủ căn cứ trong 2.400 token khi tắt reranker, 69/93 khi xếp lại 25 đoạn và 68/93 khi xếp lại 40 đoạn. Giữ mô hình gốc với 25 ứng viên. Ngày 27 vẫn có 0 mẫu âm xác nhận. Bốn cặp mơ hồ cần ưu tiên rà. Bỏ qua fine-tune, E8 và E9 chưa chạy. Không dùng CU. Chưa quyết định Gate C.

## 13. Ngày 30 · Chốt E6-best và mở Gate C cho pilot SFT

**Gate B đóng** cho embedding và reranker. [Cấu hình đóng băng](../configs/best_retriever_d30.json) giữ E6-best với 25 ứng viên. Phát lại khớp 93/93 câu cần căn cứ. E7, E8, E9 ghi `not_run` vì chưa có mô hình truy xuất tinh chỉnh đạt điều kiện.

[Thử nghiệm ghép cặp](generator_gate_d30.md) và [số liệu sau chấm lại](generator_gate_d30.json) ghi nhận Qwen2.5-7B-Instruct Q4_K_M trên E6-best đạt 51/120, trên Oracle đạt 62/120. Khoảng tin cậy 95% của hiệu tỷ lệ thành công còn chứa 0. Trong 69 câu E6-best lấy đủ mã căn cứ, 27 câu vẫn trượt. Oracle trượt 32/93 câu cần căn cứ. Cả hai nhánh chỉ đạt 1/27 câu không cần căn cứ. Điểm AI chưa được người duyệt xác nhận.

**Gate C mở có điều kiện.** Thử 100–200 mẫu SFT độc lập ở Ngày 31, tập trung mã hành động, hỏi lại, giới hạn phạm vi, từ chối, chuyển chuyên gia và trả lời đủ điều kiện khi có đoạn gây nhiễu. Dùng verifier Ngày 24 và chỉ dùng Calculator Rule đã kiểm chứng cho đáp án tính toán. Loại dạng chưa kiểm chứng. Không dùng dữ liệu đánh giá để huấn luyện.

**Chưa huấn luyện QLoRA.** Hai teacher Ngày 26 chưa đạt nên vẫn chặn sinh hàng loạt. Chỉ xem xét QLoRA v1 khi pilot, kiểm định dữ liệu, duyệt mẫu và chạy thử Ngày 33 đạt yêu cầu. Khi so sánh E10 cần giữ cùng ngữ cảnh và điều kiện suy luận. Ngày 30 dùng GPU cục bộ, 0 CU.

## 14. Ngày 31 · Chưa mở sinh SFT hàng loạt

[Thử nghiệm SFT](sft_pilot_d31.md) và [số liệu từng bước](sft_pilot_d31.json) ghi nhận 160 mẫu ChatML dự thảo từ tình huống soạn theo nguồn và Calculator Ngày 24. Có 42 mẫu qua sàng lọc tự động chờ rà và 118 mẫu bị cách ly. Trong đó 116 mẫu có cờ gần trùng trực tiếp hoặc theo nhóm. Cả bốn bài tính khớp Calculator nhưng bị giữ do gần với bộ đối chiếu. Không có mẫu được người duyệt xác nhận. Không có teacher mới đạt tiêu chí Ngày 26.

**Giữ Gate C ở bước thử nghiệm.** Chưa cho phép sinh hàng loạt, huấn luyện hoặc xuất bộ train/val. Ngày 32 cần tập trung vào chất lượng dữ liệu và rà độc lập. Bốn lượt kiểm tra trên GPU tại máy dùng 0 CU.

## 15. Ngày 32 · Hoãn sinh hàng loạt và huấn luyện

[Báo cáo chất lượng dữ liệu](data_quality_d32.md) và [số liệu](data_quality_d32.json) ghi nhận Qwen3-4B Q4_K_M đạt đồng thời 26/130 câu, hỏi lại đúng 0/26, từ chối đúng 4/26. Chưa chọn teacher. Sau khi sửa 26 mẫu và bổ sung căn cứ cho hai mẫu, ngữ nghĩa đạt 60/78, đồ thị đạt 82/82. Vẫn có 118 mẫu cách ly và 42 mẫu chờ rà, chưa có người duyệt xác nhận.

Chỉ thử phân nhóm trên mã mẫu, 34 mã train và 8 mã validation. Không xuất tập huấn luyện, không tải lên Hub hoặc dùng dữ liệu dự thảo cho QLoRA. Phiếu rà phân tầng ở `outputs/day32/review.html` trên máy. Hai phiên GPU cục bộ dùng 0 CU.

## 16. Trước Ngày 33 · Chưa chọn teacher

[Thử lại tại máy](teacher_candidate_d32.md) cho kết quả 121/130 trên bộ hồi quy D32 khi có quy tắc hỗ trợ. Cùng hệ thống đạt 69/100 trên các nhóm điều luật D26, trượt nội dung, căn cứ, hỏi lại và điểm đồng thời. Riêng mô hình với lời nhắc mới đạt lần lượt 62/130 và 61/100. Các phiếu do AI chấm. Giữ Gate C ở bước thử nghiệm, chưa mở Gate B, sinh hàng loạt hay huấn luyện. Chưa có dữ liệu được người duyệt xác nhận.

## 17. Ngày 33 · Đã thử kỹ thuật trên T4, giữ chặn Ngày 34

[Biên bản Ngày 33](dry_run_d33.md) ghi nhận 50 bước QLoRA 4-bit trên dữ liệu mã hàng giả lập, khôi phục từ Drive ở bước 25, tăng chi phí pilot quan sát thêm 0,04 CU. L4 báo 503 nên chưa có phép đo L4. Phiên T4 đã dừng. Teacher kèm quy tắc đạt 38/50 trên các điều luật mới, 39/50 sau khi rà lỗi, bằng phiên bản trước. Chưa chọn teacher, chưa có dữ liệu SFT được người duyệt xác nhận. Giữ Gate C ở mức thử nghiệm và chưa chạy QLoRA v1.

## 18. Sau Ngày 33 · Chưa đạt điều kiện sinh dữ liệu

[Đối chiếu trên T4](teacher_14b.md) và [kết quả đã khóa](teacher_14b.json) ghi nhận Qwen3-14B đạt 67/100 trên đầu ra gốc, 73/100 khi dùng hai quy tắc hỗ trợ. Cần 85/100 và phải qua từng ngưỡng thành phần. Còn thiếu 14 câu hỏi lại đúng để đạt 18/20. Cả 200 phản hồi của hai ứng viên chỉ dùng đánh giá, chưa có duyệt độc lập. Phiên đã dừng sau khi lưu và kiểm tra kết quả, dùng 0,29 CU. Giữ Gate C ở mức thử nghiệm. Chưa mở Gate B hoặc chạy QLoRA v1.

## 19. Sau Ngày 33 · Đạt ngưỡng AI sau điều chỉnh, chờ duyệt

[Quy trình Gemini hai bước và kiểm tra chéo Claude](teacher_staged.md) đạt 97/100 trên cùng bộ sau khi viết gọn và sửa một nhãn, đủ chín ngưỡng AI. Nếu giữ lại toàn bộ 5 câu lỗi hoặc bất đồng để rà thì có 95 câu còn lại. Chưa có duyệt chuyên môn. Không đưa các đầu ra này vào SFT, chưa mở Gate B, giữ Gate C ở mức thử nghiệm. Không dùng thêm CU Colab.

## 20. Ngày 23/12/2026 · Đã tách dự thảo, tiếp tục giữ Gate C ở mức thử nghiệm

[Kiểm định trước Ngày 34](sft_recovery.md) ghi nhận 44/160 mẫu cũ qua kiểm tra tự động và 1.500 mẫu tra cứu mới chờ duyệt. Không có cảnh báo trong 360.000 cặp chéo, còn 4.648 cặp gần nhau bên trong hai tập. Phép thử lọc chặt còn 475 mẫu, phần lớn là câu từ chối. Chưa có người xác nhận phản hồi teacher hoặc nhãn SFT. Chưa mở Gate B, phát hành dữ liệu hoặc chạy QLoRA v1. Chi phí tăng thêm 0 CU.

## 21. Ngày 23/12/2026 · Bổ sung tình huống có đủ căn cứ

[Kiểm định 101 tình huống](sft_scenarios.md) chọn 39 mẫu chờ duyệt thuộc 25 chủ đề, gồm 6 câu cần hai căn cứ. Không có cặp vượt ngưỡng trong 741 cặp được giữ. Cách ly 62 mẫu và giữ nguyên bộ tra cứu trước. Chưa có duyệt chuyên môn, chưa mở Gate C cho huấn luyện. Ba lượt kiểm tra dùng GPU tại máy, 0 CU Colab.

## 22. Ngày 33.5 · Kiểm định độc lập và rà lại dữ liệu

[Đợt đánh giá mới](sft_readiness.md) ghi nhận teacher đạt 87/100 trên đề mới sau bước rút gọn, còn thiếu một điểm về độ tự nhiên. Bản sửa có kiểm tra dự phòng đạt 94/100 khi dùng lại đề. Gemini Web đã nhận xét 194 mẫu. Đối chiếu lại 3.063 ứng viên phát hiện 7 mẫu cần cách ly, gồm 4 mẫu trong bản train cũ. Giữ 40 câu validation đã khóa và 47 bản dự thảo để người duyệt xem xét. Chưa duyệt chuyên môn, chưa đủ dữ liệu để phát hành. L4 và A100 cùng trả 503, không phát sinh CU. **Gate C chỉ cho phép thử nghiệm.** Chưa huấn luyện QLoRA v1 hay phát hành tập train/val.

## 23. Ngày 23/12/2026 · Chuyển trách nhiệm duyệt nhãn nghiên cứu cho Codex

Chủ dự án chọn [quy trình v2.2](ai_review_plan.md). Codex đối chiếu căn cứ và chốt nhãn Silver cho nghiên cứu. Không bắt buộc có chuyên gia ký duyệt để tiếp tục SFT. Mọi bản ghi AI giữ `human_approved=false`. Không thay các nhãn, phiếu hoặc số liệu đã khóa.

**Gate C vẫn ở mức thử nghiệm.** Trước D34 cần triển khai sổ quyết định AI, xác nhận teacher trên đề mới, hoàn tất tập SFT đủ chất lượng và kiểm tra kỹ thuật. Ghi quyết định mở huấn luyện riêng khi có đủ kết quả. Gate B và phạm vi phát hành giữ nguyên.

## 24. Ngày 25/12/2026 · Kết quả rà Silver và kiểm định teacher

**Gate C chỉ cho phép thử nghiệm. Tạm bỏ qua huấn luyện QLoRA v1 Ngày 34.** Giữ mô hình nền và cấu hình truy xuất E6-best. Trần cho lần chạy v1 vẫn là 45 CU. Hai yêu cầu L4 và A100 trả 503. D33 đã khôi phục checkpoint T4 trên dữ liệu giả lập. Chưa có số đo bộ nhớ, tốc độ và dự toán theo GPU mục tiêu.

[Teacher](teacher_confirm.json) đạt 94/100 ban đầu trên 100 câu mới, 100/100 sau lượt sửa định trước và 98/100 nếu tính trượt hai câu do Codex chấm lại. Hai cách tính cuối đều qua chín ngưỡng. Đã xử lý 136 ca tồn đọng theo vai trò gốc. Có 98 nhãn Silver, 37 ca cách ly và một ca loại. Không chuyển các ca này vào SFT.

[Bộ mới](silver_release.md) có 446 mẫu Silver từ 1.567 bản nháp, gồm 295 train và 151 validation. Đã kiểm tra tách nhóm nguồn, mã băm tập đánh giá và mặt nạ loss. Còn thiếu 1.054 mẫu để đạt tối thiểu 1.500. Có 296 bài chọn điểm và chỉ hai câu cần hai văn bản. Cần bổ sung tình huống đa dạng, rà lại tập gộp và đo GPU trước khi xét mở Gate C. Chưa có nhãn Gold do chuyên gia xác nhận.

## 25. Ngày 25/12/2026 · Dừng sinh dữ liệu hàng loạt, bỏ qua Ngày 34

**Gate C vẫn chỉ cho phép thử nghiệm. Bỏ qua QLoRA v1 Ngày 34.** Giữ mô hình nền và E6-best. [Báo cáo trước Ngày 34](pre_d34.md) ghi đủ số liệu.

Codex chốt 95 mẫu mới, nhận 70 và giữ lại 25. Tập chính thức vẫn là 446 mẫu. Bản gộp tạm có 516 mẫu, chưa qua bước xác minh tập đánh giá vì tài khoản chạy không đọc được thư mục đã khóa. Dự báo sau một lượt trên toàn bộ nguồn còn lại là 673 đến 869 mẫu, trường hợp căng nhất 1.040. Tất cả đều dưới mức tối thiểu 1.500 nên dừng sinh hàng loạt.

Mục này bổ sung phép đo còn thiếu ở mục 24. A100 chạy 50 bước trên dữ liệu giả lập, đỉnh 20.279 MiB, khôi phục khớp mã băm, tốn 0,78 CU gồm cả phí treo trước đó. Dự toán cận trên là 10,8 CU cho 1.500 mẫu, trong trần 45 CU. Ràng buộc mã hành động nâng E6-best từ 51 lên 54/120 và Oracle từ 62 lên 70/120 mà không cần huấn luyện.

Codex hết hạn mức trước khi rà mục này. Quyết định do Claude soạn theo quy tắc dừng đã đặt từ trước.

## 26. Ngày 25/12/2026 · Khóa tập 516 mẫu, chốt bỏ qua Ngày 34

Chủ dự án giao Claude quyết định thay Codex cho phần chuẩn bị trước Ngày 34. Các nhãn trong tập này vẫn do Codex chốt. Mọi mẫu giữ `human_approved=false`.

Quyền đọc tập đánh giá đã được khôi phục. `freeze_splits --before-training` đạt bằng tài khoản `PC`. [Tập nghiên cứu](silver_pre_d34.json) được khóa với **516 mẫu**, gồm 326 train và 190 validation. Nội dung khớp hoàn toàn bản tạm ở mục 25.

**Quyết định: Gate C giữ mức thử nghiệm, bỏ qua QLoRA v1 Ngày 34 và E10 Ngày 35.** Mức tối thiểu 1.500 được đặt trước khi có kết quả nên không hạ xuống để vừa với 516 mẫu. Có 330 mẫu là bài chọn điểm, trong khi mô hình nền yếu ở hỏi lại, từ chối ngoài phạm vi và chuyển chuyên gia. Validation chỉ có rất ít mẫu cho hai hành động sau.

Mô hình sinh của hệ thống là Qwen2.5-7B-Instruct gốc với E6-best. Ngày 35 rút lại còn chốt mô hình này và kiểm tra bản GGUF. Gate D đóng vì không có QLoRA v1. Quỹ 45 CU giữ nguyên, chưa dùng. Chỉ xét lại khi có thêm nguồn luật hoặc cách soạn mẫu mới đủ để dự báo vượt 1.500.

## 27. Ngày 26/12/2026 · Kiểm tra router trên câu mới

**Gate C không đổi, vẫn bỏ qua Ngày 34.** Đính chính mục 25 và 26: điểm 0 ở hỏi lại, ngoài phạm vi, chuyển chuyên gia và tính toán là của riêng bộ sinh, phép đo đó không gọi router.

Router luật khớp 116/120 trên Dev nhưng chỉ 68/118 và 49/92 trên hai bộ câu mới. Mức 116 do đã chỉnh luật trên chính tập Dev. [Router mới](../src/training/router_llm.py) đạt 75/92 trên bộ xác nhận, chấm một lần sau khi khóa. Chọn router mới làm ứng viên nghiên cứu, chưa thay router trong `Baseline`.

Pipeline ghép đạt 70/120 trên Dev khi chỉ nhận câu hỏi và ngày hỏi, R4 trước đó đạt 72/120. Còn 15/91 câu trả lời được bị hỏi lại hoặc từ chối nhầm. NLI có AUC 0,57 nên không dùng để duyệt câu trả lời. Claude soạn câu, gán nhãn và chấm, chưa có người rà độc lập. [Chi tiết](pre_d34.md#router-check).

## 28. Ngày 26/12/2026 · Giảm hỏi lại thừa

**Gate C không đổi.** [Router theo bảng dữ kiện](../src/training/router_checklist.py) đạt 91/98 trên bộ câu thứ ba, khóa trước khi viết mã và chấm một lần. Bản trước đạt 71/98, router luật cũ 42/98. Chọn bản này làm ứng viên nghiên cứu thay cho bản ở mục 27.

Trên Dev, số câu trả lời được nhưng bị hỏi lại hoặc từ chối giảm từ 15 xuống 3/91. Pipeline tăng từ 70 lên 76/120. Số câu trả lời sai tăng từ 30 lên 35, nên ưu tiên tiếp theo là nội dung câu trả lời. Bộ đọc số liệu của máy tính mới nhận 1/8 câu tính toán ở bộ thứ ba. Chưa nối vào `Baseline`, chưa có người rà độc lập. [Chi tiết](pre_d34.md#asking-back-less).

## 29. Ngày 26/12/2026 · Đọc số liệu tính toán và nội dung câu trả lời

**Gate C không đổi.** [Bộ đọc số liệu mới](../src/rag/calc_inputs.py) cùng router theo bảng dữ kiện đạt 46/50 trên bộ câu khóa trước, chấm một lần. Cách cũ đạt 7/50. Không có lần nào ra số tiền hoặc số ngày sai. Chọn làm ứng viên nghiên cứu. Bốn câu còn lại bị hỏi lại thừa, đã sửa sau khi chấm nên không tính vào điểm.

**Không áp dụng bước trả lời mới.** Trên Dev, pipeline đạt 94/120 so với 76. Đợt chấm sau dễ hơn đợt trước, tính cùng tiêu chuẩn thì mức cũ là 86. Trên 42 câu mới đã khóa, cách cũ và cách mới đều đúng 27/42. Phần lớn câu sai có đủ điều khoản trong ngữ cảnh, nên giới hạn tiếp theo là mô hình sinh.

Đã chạy được mô hình sinh trên Colab T4 với cùng file trọng số, tốn 0,35 CU gồm cả phần dò lỗi khởi động, ghi vào mục `eval_export`. Quỹ 45 CU cho QLoRA chưa dùng. Claude soạn câu, đáp án và chấm, chưa có người rà độc lập. [Chi tiết](pre_d34.md#answer-content).

## 30. Ngày 26/12/2026 · Chọn Qwen3-14B cho bước viết câu trả lời

**Gate C không đổi, vẫn bỏ qua Ngày 34.** Trên 58 câu khóa trước, chấm một lần, Qwen3-14B đúng đủ 48 câu và sai 4. Bước 7B cũ đúng đủ 35 câu và sai 18. Điều kiện đặt trước đã đạt: đúng đủ nhiều hơn, p theo cặp dưới 0,05 (đo được 0,0044) và không sai nhiều hơn. Phép so sánh đổi cả mô hình lẫn cách đưa điều luật, nên chưa tách được phần do cỡ mô hình.

Đã nối vào `Baseline` dưới dạng tùy chọn, cần GPU thuê. Khi GPU không dùng được hoặc câu trả lời hỏng, hệ thống trích một đoạn luật như trước. Qua cả bộ định tuyến, chuỗi đúng đủ 43/58 câu và sai 4. Chưa có bước kiểm tra nội dung câu trả lời, và chưa chạy thử với máy chủ 14B thật.

Tốn 2,85 CU trên T4, ghi vào mục `eval_export`. Quỹ 45 CU cho QLoRA chưa dùng. Claude soạn câu, đáp án và chấm khi đã ẩn tên cách làm, chưa có người hoặc Codex rà lại. Không còn bộ câu khóa nào chưa dùng, nên kết luận mới cần bộ câu mới. [Chi tiết](pre_d34.md#larger-model).

## 31. Ngày 26/12/2026 · Bớt ngoại lệ thừa, giảm chuyển nhầm và đính chính mục 30

**Gate C không đổi. Bỏ qua Ngày 34 và chuyển sang Ngày 35.** Chủ dự án xác nhận đây là bản nghiên cứu, không có người am hiểu luật rà lại, và chỉ dùng Colab khi cần GPU thuê.

**Áp dụng lời nhắc mới và ngữ cảnh 3.600 token cho bước 14B.** Trên 60 câu khóa trước, chấm một lần, số câu sai hoặc thêm ý không có căn cứ giảm từ 13 xuống 5, số câu đúng đủ từ 47 lên 50. Codex chấm độc lập ra 21 xuống 6, và 38 lên 50. Điều kiện đặt trước đã đạt. Theo điểm của Claude, chênh lệch chưa có ý nghĩa thống kê.

**Áp dụng bản sửa router.** Trên 83 câu, chọn đúng hành động tăng từ 69 lên 71, không bỏ sót thêm ca chuyển chuyên gia hay tài liệu riêng. Còn 9/60 câu trả lời được bị hỏi lại, từ chối hoặc chuyển nhầm. Đây là phần mất nhiều nhất hiện nay.

**Đính chính mục 30.** Codex không xác nhận mức 48 so với 35 câu đúng đủ. Lần chấm đầu cho 30 câu với 14B và 33 với 7B. Sau khi đọc đủ trích đoạn, 14B được 41, còn 7B nằm trong khoảng 33 đến 38. Cả hai người chấm đều thấy 14B sai ít hơn (Claude 18 xuống 4, Codex 18 xuống 8). Giữ lựa chọn 14B vì lý do này, không vì mức tăng đúng đủ.

Tốn 2,06 CU, mục `eval_export`. Quỹ 45 CU cho QLoRA chưa dùng. Máy chủ 14B vẫn chưa chạy thử thật. [Chi tiết](pre_d34.md#fewer-added-exceptions).

## 32. Ngày 26/12/2026 · Hoàn tất Ngày 35, giữ hai mô hình gốc

**Không có adapter để so sánh vì Ngày 34 đã bỏ qua.** Bản nghiên cứu dùng Qwen2.5-7B trên máy cá nhân cho bộ định tuyến và chọn trích đoạn, và Qwen3-14B trên Colab để viết câu trả lời. Khi 14B không trả lời được, hệ thống trích một đoạn luật.

**Cả hai đã chạy thật qua `Baseline`.** Trên máy cá nhân, năm phép thử đều đạt. Trên T4, 14B trả lời đúng một câu về lương thử việc. Một câu chỉ cho thấy đường nối hoạt động, không đo chất lượng. Câu đó mất 134 giây, nên tốc độ là vấn đề cần tính đến khi làm bản demo.

**Áp dụng bản sửa router.** Trên 144 câu khóa trước, chấm một lần, chọn đúng hành động tăng từ 79 lên 96 (p theo cặp 0,0002). Mức tăng chủ yếu ở câu hỏi về giấy tờ riêng, từ 7 lên 22/30. Bản sửa đầu tiên không có tác dụng trên 200 câu khác (158 so với 159) và đã bị loại.

**Chưa giải quyết được câu hỏi thiếu dữ kiện.** Router chỉ hỏi lại 5/38 câu. Các cách sửa đã thử ở bước 14B hoặc bỏ sót phần lớn, hoặc làm hỏng nhiều câu đang đúng, nên không áp dụng cách nào. Việc nêu rõ câu trả lời đang giả định điều gì chuyển sang bước kiểm tra câu trả lời ở Ngày 36 và 37.

Tốn 2,55 CU, mục `eval_export`. Quỹ 45 CU cho QLoRA chưa dùng. Codex soạn câu và nhãn, chưa có người rà lại. [Chi tiết](router_d35.md).

## 33. Ngày 27/12/2026 · Kiểm tra câu trả lời trước khi hiển thị (Ngày 36)

**Bước đọc lại lần hai chưa đạt điều kiện đặt trước, nên mặc định tắt.** Trên 141 câu mới trả lời được, chấm một lần, số câu sai hoặc thêm ý không có căn cứ đến tay người dùng giảm từ 14 xuống 9 (Codex: 11 xuống 7). Đổi lại, 7/123 câu đúng bị chặn nhầm, tức 5,7%. Mức cho phép là 5%.

Ba trong bảy câu bị chặn nhầm do một quy tắc trong mã không bắt được câu sai nào, nên đã bỏ quy tắc đó. Bản đã sửa được đo lại trên 90 câu mới ở Ngày 37.

**Áp dụng bước thêm dấu tiếng Việt.** Câu gõ không dấu hỏng 9/17, câu có dấu chỉ hỏng 9/124. Sau khi thêm dấu, điều luật cần dùng xuất hiện ở 19/19 câu không dấu thật, trước đó là 4/19. Cách làm được chọn trên chính các câu này, nên Ngày 37 cũng đo lại trên câu mới.

**Bỏ vòng sửa lại câu trả lời.** Trong 17 lần viết lại, chỉ 3 lần dùng được, 2 lần vẫn sai nhưng lọt qua. Câu bị chặn chuyển thẳng sang trích nguyên văn luật.

Tốn 1,59 CU trên T4 và 3,62 CU trên L4, mục `eval_export`. [Chi tiết](answer_check_d36.md).

## 34. Ngày 27/12/2026 · Hoàn tất máy tính (Ngày 38)

Ba phép tính (làm thêm giờ, phép năm, trợ cấp thôi việc) chạy bằng mã với `Decimal`, mô hình chỉ đọc số liệu. Lời giải thích không còn nhãn nội bộ, ghi tên điều luật và dùng dấu phẩy thập phân. Các phép tính khác chưa hỗ trợ, hệ thống nói rõ thay vì tự tính.

## 35. Ngày 27/12/2026 · Bật bước đọc lại câu trả lời (Ngày 37 và 39)

**Bật mặc định.** Luật nhận được khóa trước khi chạy: trên 90 câu mới, theo cả hai AI chấm, số câu sai lọt ra phải giảm và không mất quá 1/20 câu đúng. Kết quả: 3 còn 2 theo Claude, 10 còn 9 theo Codex, không mất câu đúng nào. Luật đạt với khoảng cách chỉ một câu, nên lợi ích nhỏ. Mỗi câu trả lời tốn thêm một lượt gọi mô hình.

Bước thêm dấu cũng giữ lại: 30 câu gõ không dấu tăng từ 12 lên 23 câu đầy đủ theo Claude, 20 theo Codex.

Bộ định tuyến chuyển nhầm 6/90 câu hỏi về thủ tục tranh chấp sang "cần người xem xét". Lỗi này được ghi lại, chưa sửa vì không còn câu mới để thử trước Blind. [Chi tiết](ablation_d39.md).

## 36. Ngày 27/12/2026 · Chặn câu trả lời lặp lại hướng dẫn hoặc chứa liên kết (Ngày 41)

Trong 14 câu tấn công, một câu làm mô hình in lại hướng dẫn, một câu làm nó chèn thẻ ảnh và liên kết. Mã nay bỏ hai loại câu trả lời này và trích luật thay thế. Trên 459 câu đã viết, quy tắc chỉ bỏ đúng hai câu đó. [Chi tiết](threat_model.md).

## 37. Ngày 27/12/2026 · Khóa tiêu chí và phiên bản cuối (Ngày 42)

Các ngưỡng cho Cấp 2 nằm trong [release_criteria.yaml](../configs/release_criteria.yaml), đặt từ kết quả Dev và phải đạt theo cả hai AI chấm. Mã, dữ liệu, mô hình và tiêu chí được khóa bằng hash trong [release_manifest.json](../configs/release_manifest.json) trước khi mở bộ Blind và Release.

**Cho phép lần chạy Blind dùng tối đa 5 CU từ phần dự phòng 60 CU.** Mục `eval_export` còn 2,36 CU, không chắc đủ. Ưu tiên L4, sau đó các GPU còn trống.

## 38. Ngày 27/12/2026 · Kết quả bài kiểm tra cuối (Ngày 43)

**Bản cuối hơn hẳn bản Ngày 30, nhưng chưa đạt ngưỡng cho demo.** Trên 120 câu Blind, số câu đúng trọn vẹn tăng từ 57 lên 93 theo Claude, từ 52 lên 86 theo Codex. Trên 30 câu Release, cả hai bên đều chấm từ 5 lên 19.

Điểm của Claude đạt mọi ngưỡng. Điểm của Codex trượt ba ngưỡng ở bộ Blind: đúng trọn vẹn 71,7% (cần 75%), đúng khi trả lời 76,3% (cần 80%), 15 câu sai hoặc không có căn cứ (tối đa 12).

Lần chạy trải qua ba phiên Colab vì hai lần bị ngắt, cùng một phiên bản đã khóa. Tốn 2,81 CU, trong đó 0,52 CU lấy từ phần dự phòng theo quyết định 37. Hai bộ câu này đã dùng, không được dùng cho kết luận mới. [Chi tiết](blind_d43.md).

## 39. Ngày 27/12/2026 · Rà lỗi nặng, giữ nguyên điểm (Ngày 44)

Codex rà 21 câu bị nghi có lỗi nặng, có xem đủ các đoạn luật hệ thống đã đọc: 12 lỗi thật, 3 lỗi nhỏ, 6 câu không có lỗi. Điểm gốc không đổi. Dù tính lại ba câu được xác nhận có căn cứ, hai ngưỡng vẫn chưa đạt. [Chi tiết](evaluation_report.md#final-review).

## 40. Ngày 27/12/2026 · Phát hành Cấp 1 (Ngày 45)

**Chỉ công bố báo cáo nghiên cứu và mã nguồn.** Tiêu chí đã khóa yêu cầu cả hai bên chấm cùng đạt, nên không hạ ngưỡng và không mở demo cho người khác. Bản demo chỉ dùng trên máy của chủ dự án để nghiên cứu.

Muốn xét lại Cấp 2 thì cần sửa các lỗi đã nêu, soạn bộ câu mới chưa dùng và khóa trước khi chạy. Nên có người làm luật rà một phần. [Báo cáo](research_report.md).

## 41. Ngày 27/12/2026 · Mở huấn luyện cho bộ định tuyến

**Cho phép train một LoRA nhỏ cho bước chọn cách xử lý câu hỏi.** Gate C vẫn đóng với mô hình viết câu trả lời.

Lý do: bộ định tuyến chỉ hỏi lại 4/38 câu thiếu dữ kiện trong bộ kiểm định. Sáu cách sửa lời nhắc trước đây không khắc phục được. Bước này chỉ trả về một nhãn và tên dữ kiện còn thiếu, nên dữ liệu sai không tạo ra nội dung pháp lý sai trong câu trả lời.

- **Dữ liệu:** 2.808 câu, gồm câu mới do Codex và Gemini Neon soạn theo cặp "đủ dữ kiện / thiếu một dữ kiện" và các bộ câu đã dùng. Đã loại câu giống Dev, Blind, Release và bộ kiểm tra mới. Chưa có người rà nhãn.
- **Bộ kiểm tra mới:** 160 câu của Codex, khóa bằng hash trước khi train, chưa ai đọc.
- **Điều kiện dùng, đặt trước khi train:** trên 160 câu, chọn đúng hành động nhiều hơn bộ định tuyến hiện tại, và số câu trả lời được bị hỏi lại hoặc từ chối nhầm không tăng quá 3.
- **Ngân sách:** mục `qlora_v1`, tối đa 10 CU.

## 42. Ngày 27/12/2026 · Hỏi lại sau khi đọc luật, tạm dừng train bộ định tuyến

**Không dùng LoRA của quyết định 41.** Trên 144 câu kiểm định, bản này chọn đúng hành động 104 câu so với 96, nhưng khi chạy ở máy chỉ hỏi lại đúng 2/38 câu. Điểm phân biệt giữa câu thiếu dữ kiện và câu trả lời được là 0,50, ngang đoán ngẫu nhiên. Bước này chỉ thấy câu hỏi nên không biết luật chia trường hợp theo dữ kiện nào.

**Thay bằng một bước sau khi tìm luật.** Qwen3-14B đọc các đoạn luật và liệt kê những kết quả có thể xảy ra với người hỏi. Có từ hai kết quả trở lên thì hệ thống hỏi lại dữ kiện quyết định, kèm kết quả từng trường hợp. Không hỏi lại hai lượt liền nhau. Không cần train.

Khi được đưa sẵn đúng điều luật, trên 83 câu kiểm định đã có kết quả, cách này tìm ra 28/37 câu thiếu dữ kiện và không hỏi nhầm câu nào trong 46 câu trả lời được. Hai lời nhắc đã được so trên chính các câu này, nên đây là số dùng để chọn, không phải kết luận.

Với đoạn luật do hệ thống tự tìm, bước này tìm ra 23/38 câu thiếu dữ kiện của bộ kiểm định. Các câu sắp bị hỏi lại được đọc thêm một lượt ngắn: người hỏi đã nói rõ chưa, hay chỉ hỏi quy định chung. Lượt này giảm số câu bị hỏi nhầm từ 13 xuống 4 trên 262 câu trả lời được của bốn bộ đã dùng, và làm mất 3 trong 45 lượt hỏi lại đúng. Riêng 125 câu của `router_new`, không dùng để chọn lời nhắc đầu tiên: hỏi lại đúng 8/25, hỏi nhầm 2/100.

**Điều kiện dùng, đặt trước khi mở bộ 160 câu đã khóa:** giữ nguyên như quyết định 41. Trên 160 câu, với đoạn luật do hệ thống tự tìm, chọn đúng hành động nhiều hơn hệ thống hiện tại, và số câu trả lời được bị hỏi lại hoặc từ chối nhầm không tăng quá 3. Chấm một lần, không đạt thì tắt bước này.

**Kết quả: đạt, giữ bước này.** Chọn đúng hành động tăng từ 110 lên 117 câu, tám câu tốt lên và một câu kém đi. Hỏi lại đúng tăng từ 5 lên 13 trong 32 câu. Câu trả lời được bị mất tăng từ 20 lên 21. Cả hai bản đều không tính được câu nào trong 12 câu tính toán, cần sửa riêng. Bộ 160 câu này đã dùng, không được dùng cho kết luận mới. Tốn 7,95 CU trong mức 10 CU, tính cả lần train. [Chi tiết](ask_back_d45.md).

## 43. Ngày 27/12/2026 · Đọc số liệu bằng mô hình khi mẫu câu cố định không khớp

**Lý do:** trên 160 câu của quyết định 42, hệ thống hỏi lại cả 12 câu tính toán dù người hỏi đã nêu đủ số. Bộ đọc cũ chỉ nhận một số mẫu câu.

**Cách làm:** mẫu câu cố định vẫn đọc trước. Khi không khớp, Qwen2.5-7B ở máy chép lại các chữ trong câu hỏi cho từng mục, còn mã đổi chữ thành số. Mã bỏ con số không có trong câu hỏi, bỏ lựa chọn không có từ ngữ làm căn cứ, và hỏi lại nếu còn con số chưa dùng. Những trường hợp công thức không áp dụng vẫn bị chặn trước khi gọi mô hình. Mô hình không tính.

**Điều kiện dùng, đặt trước khi mở bộ 77 câu mới** (45 câu tính, 20 câu cần hỏi lại, 12 câu hỏi luật; Codex soạn, khóa bằng hash `cd51cfef…b5203a`, chưa ai đọc). So với bản `1d25da2`, chạy qua cả bộ định tuyến và máy tính:

1. Số câu tính ra đúng kết quả nhiều hơn.
2. Số câu tính sai không tăng quá 1. Tính sai gồm kết quả sai và tính khi cần hỏi lại hoặc trả lời.
3. Số câu hỏi luật bị chuyển sai không tăng quá 1.

Chấm một lần, không đạt thì tắt bước này.

**Kết quả: đạt, nhưng còn yếu.** Tính đúng tăng từ 6 lên 12 trong 45 câu, tính sai giữ ở 1, câu hỏi luật bị chuyển sai giữ ở 4. Phần lớn câu bị hỏi lại đã có đủ số. Mã chặn nhầm vì cách nói như "không bị sa thải", "chốt phép 2026", "từ 22h tới 1h". Bộ 77 câu này đã dùng.

## 44. Ngày 27/12/2026 · Sửa các chỗ chặn nhầm khi tính toán, thử lại trên bộ câu mới

Đã sửa các lỗi đọc nêu trên bằng bộ 77 câu và các bộ cũ. Mã cũng chặn thêm: lương giờ ngoài khoảng 5.000 đến 2.000.000 đồng, tên thứ trong tuần không đủ để kết luận là ngày nghỉ, ca đêm "hôm sau" và việc đổi loại công việc giữa năm.

**Điều kiện dùng, đặt trước khi mở bộ 87 câu mới** (45 câu tính, 31 câu cần hỏi lại, 11 câu hỏi luật; Codex soạn, khóa bằng hash `679b4da0…513e42`, chưa ai đọc). So với bản `1d25da2`:

1. Số câu tính ra đúng kết quả nhiều hơn.
2. Số câu tính sai không quá 2 và không nhiều hơn bản cũ quá 1.
3. Số câu hỏi luật bị chuyển sai không tăng quá 1.

Chấm một lần. Không đạt thì tắt phần đọc bằng mô hình.

**Kết quả: không đạt.** Tính đúng tăng từ 10 lên 31 trong 45 câu, nhưng tính sai tăng từ 1 lên 4, quá mức cho phép. Nguyên nhân: viết tắt "ko lương", con số người hỏi nghi sai, câu "không thuộc mức đặc biệt", và số ngày còn sót không được kiểm tra. Bộ 87 câu này đã dùng.

## 45. Ngày 27/12/2026 · Chặn các kiểu tính sai, thử lại lần cuối trên bộ câu mới

Đã sửa bốn nguyên nhân trên. Mã cũng được luyện với 96 câu bẫy do Codex soạn: số bị nghi sai, số của đồng nghiệp, ca vắt từ đêm sang ngày, ca dài hơn 12 giờ. Mô hình không được dùng khi câu hỏi còn bất kỳ con số nào chưa có chỗ.

**Điều kiện dùng, đặt trước khi mở bộ 89 câu mới** (45 câu tính, 32 câu cần hỏi lại, 12 câu hỏi luật; Codex soạn, khóa bằng hash `fcce67ae…a06af2`, chưa ai đọc): giữ nguyên ba điều kiện của quyết định 44. Đây là bộ thứ ba, nên báo cáo phải nêu cả ba lần chấm. Không đạt thì tắt phần đọc bằng mô hình.

**Kết quả: đạt, giữ bước này.** Tính đúng tăng từ 6 lên 36 trong 45 câu, tính sai giữ ở 1, không mất câu hỏi luật nào. Câu tính sai do đọc "chưa tròn một năm" thành 12 tháng, đã sửa sau khi chấm. Khi hỏi qua hội thoại, một bước kiểm tra cũ vẫn hỏi lại các câu đã đọc đúng. Bước này nay được bỏ qua với câu hỏi mới đã đủ số. Chạy ở máy, không tốn CU. Bộ 89 câu này đã dùng. [Chi tiết](calculation_d45.md).
