# Biên bản Gate A — Ngày 25 (E6-best + Qwen base trên Dev)

Ngày 22/12/2026 · Việt Nam · Dữ liệu: Dev v1 đã khóa (120 câu, `split=dev`) · Chưa công bố bất kỳ câu hỏi hay nhãn nào từ Blind Test / Release Adversarial.

**Quyết định Gate A: đã chẩn đoán xong. Không mở Gate B và không chi CU cho fine-tune retriever lúc này.** Điểm nghẽn chính của cấu hình tốt nhất hiện tại là hành vi bộ sinh (mã hành động/định dạng, xử lý câu không cần bằng chứng, nội dung điều kiện) chứ không phải coverage của truy xuất. Tiếp tục Ngày 26–27 theo lịch; chỉ xem lại Gate B khi pilot và audit dữ liệu chứng minh được nhu cầu và có dữ liệu đạt chuẩn.

[Số liệu tổng hợp Gate A](gate_decisions.json) · [Chương trình](../src/utils/full_generation_d25.py) · [Kiểm thử](../tests/test_full_generation_d25.py)

## 1. Đã chạy gì

- **E6-best** là cấu hình truy xuất D23 đã chọn: BM25 `whitespace` độc lập + Dense BGE-M3, RRF k=20 trên 40 ứng viên mỗi danh sách, xếp hạng lại 25 đoạn bằng BGE-reranker-v2-m3, lấy top 5 rồi thêm đoạn cha và dẫn chiếu một bước trong ngân sách 1.200 + 1.200 token Qwen; áp bộ lọc hiệu lực đã hiệu chỉnh D20–D21. Giống D23, không thêm ngày vàng hay nhãn nào vào đầu vào.
- Giữ nguyên lời nhắc D19 của E0/Oracle, đổi đầu vào `can_cu` thành ngữ cảnh E6. Không gọi `QueryRouter`, bộ kiểm chứng câu trả lời hay máy tính trong E6; E6 chỉ đo bộ sinh với ngữ cảnh tự tìm.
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

E6 hơn E0 rất rõ và **không thua Oracle**: chênh overall +5,83 điểm % nhưng khoảng tin cậy có 0. Chỉ riêng Action Accuracy tăng có ý nghĩa thống kê so với Oracle (+7,50 điểm %). Nói cách khác, truy xuất tự tìm không còn tạo khoảng trống lớn so với việc được cấp sẵn nguồn vàng trong phép đo này. E6 và Oracle có cùng tỷ lệ trả lời (107/120); Answer Correctness E6 nhỉnh hơn 1,87 điểm % nhưng khoảng tin cậy rộng.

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

1. **Hướng xử lý bottleneck: hành vi bộ sinh, không phải truy xuất.** Bằng chứng: E6 ≥ Oracle về overall success và action accuracy; chỉ 24/93 câu thiếu đủ căn cứ; phần lớn lỗi còn lại nằm ở mã hành động (34/120 câu lệch mã, trong đó 10 invalid), nhóm không cần bằng chứng (1/27) và nội dung (19 câu đúng mã sai nội dung). Không có lỗi hệ thống nào ở corpus, tokenizer, rewrite, temporal filter hay expansion đủ để biện minh cho một vòng tiêu CU retriever.
2. **Không mở Gate B, không chi CU cho embedding/reranker lúc này.** Đo lại Gate B sau D26–D27 khi pilot và audit dữ liệu cho thấy rõ bottleneck ở dense/reranker, và khi có tập multi-positive + hard-negative đạt audit. Kết quả D25 chỉ là đầu vào chẩn đoán, không tự động mở Gate B hay Gate C.
3. **Ưu tiên trước khi mở Gate C (D30–D31):** (a) bắt buộc đúng dòng mã hành động — thử prompt v2 hoặc grammar/constrained decoding, đo bằng arm mới, không ghi đè E6; (b) sửa hiệu chuẩn `clarify`/`abstain`/`out_of_scope`/`escalate` (1/27) và ngưỡng gọi bộ kiểm chứng; (c) nối `calculate` vào máy tính D24 theo structured tool calling thay vì để LLM tự tính (0/2); (d) chữa 16 câu `answer` sai/thiếu nội dung bằng dữ liệu và lời nhắc có kiểm chứng ở D31–D32, không bằng cách tăng ngữ cảnh tràn lan.
4. **Khả thi SFT/calculator trước D26.** SFT là khả thi về kỹ thuật (Qwen 7B + QLoRA local/Kaggle đã có kế hoạch nhưng chưa mở) và nhắm trúng các lỗi hành vi/nội dung; chưa chi CU và chưa mở gate nào vì phải giữ điều kiện Gate C (so sánh Base Generator trên Best Retriever, D30). Máy tính D24 có 3 quy tắc và 52 test nhưng hồ sơ quy tắc vẫn chờ chuyên gia thẩm định; không dùng làm đáp án vàng SFT cho tới khi được duyệt. 0/2 câu `calculate` là tín hiệu rõ cần tích hợp công cụ ở D39.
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
.\.venv\Scripts\python.exe -X utf8 -m src.utils.full_generation_d25 --report
```

`--build` ghi requests/profiles/manifest; `--generate` tiếp tục từ các tệp đã có nếu protocol và payload còn khớp; bước chấm dùng `outputs/day25/e6/review_sheet.json` (riêng tư) để điền `outputs/day25/e6/marks.json`, sau đó `--report` tạo lại [gate_decisions.json](gate_decisions.json) và `outputs/day25/summary.json`. Toàn bộ câu hỏi, câu trả lời và nhãn từng câu nằm tại `outputs/day25/`, không đưa lên Git.
