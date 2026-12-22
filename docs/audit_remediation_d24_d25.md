# Khắc phục audit Ngày 24–25 · 22/12/2026

Báo cáo này ghi kết quả xử lý 3 lỗi P1 và 4 lỗi P2 trong [audit Ngày 24–25](../plans/07_audit_d24_d25.md). Phạm vi: chỉ sửa mã nguồn, kiểm thử, báo cáo và tạo artifact mới dưới `outputs/remediation_d24_d25/`; **không sửa** nhãn chuẩn, không mở Blind/Release Adversarial, không đổi split, không ghi đè artifact gốc D24–D25 (`outputs/day24`, `outputs/day25`, `docs/verifier_d24.json`, `docs/gate_decisions.json`), không mở Gate B, không fine-tune và chưa bắt đầu D26. Toàn bộ điểm mới vẫn là **tạm thời**, chưa có người duyệt độc lập (`human_approved = 0`); 56 nhãn kiểm định D24 vẫn `pending_human`.

## 1. Bảng lỗi trước / sau

| Nhóm | Trước khắc phục (đã tái hiện) | Sau khắc phục |
|---|---|---|
| **P1.1** Làm thêm ban đêm ngày thường | Ba câu (không thêm gì / trước đó không tăng ca / trước đó đã tăng ca) đều trả `200.000 đ`; không có ghi chú giả định trong câu trả lời | `Facts.prior_daytime_overtime` (bool/None) đi qua router, hội thoại và calculator. Chưa rõ → `clarify` hỏi lại (`missing_calculation_inputs`, `prior_daytime_overtime`); không xuất một số tiền duy nhất. Không tăng ca trước → `200.000 đ` (hệ số 1,5 + 0,3 + 0,2×1,0 = 2,0). Có tăng ca trước → `210.000 đ` (1,5 + 0,3 + 0,2×1,5 = 2,1). Ghi chú nguồn NĐ 145/2020 Điều 57 khoản 1 điểm b1 được trả trong `Response.answer`; giờ ban đêm được tách khỏi giờ ban ngày trước đó, và nhãn ngày/đêm trong mệnh đề “trước đó” không ghi đè ca hiện tại. Ngày nghỉ hằng tuần/lễ giữ hệ số 2,7/3,9; ngày thường ban ngày giữ 180.000 đ cho 2,5 giờ × 48.000 × 1,5. Sửa được ở lượt sau (`Sửa: trước đó ...`). |
| **P2** Mâu thuẫn/phủ định và số cực lớn | “Tính tiền OT 2 giờ ban ngày ngày thường, lương 60.000 đồng/giờ. Tôi không làm thêm giờ.” vẫn trả `180.000 đ`; lương 28 chữ số 9 gây `decimal.InvalidOperation` thoát khỏi `Baseline` | Câu phủ định việc làm thêm giờ → `clarify` (`contradictory_overtime_statement`, `overtime_conflict`). Số thập phân bị giới hạn 15 chữ số/4 chữ số lẻ; số vượt giới hạn → `clarify` (`hourly_wage` thiếu) và calculator vẫn từ chối `invalid_calculation_inputs` thay vì lỗi thô. Rà soát thêm `annual_leave`/`severance`: `Facts`/`CalculatorInputs` chặn số vượt miền; `severance` có cảnh báo mâu thuẫn khi `eligible=True` nhưng câu nói “không đủ điều kiện”. |
| **P1.2 / P2** D24 verifier: tách chế độ, mẫu số, chồng lấn nguồn, L4 | Chỉ có kết quả cấp sẵn `required`; audit ghi nhầm false-support reporting là 0/8 thay vì 0/13; không báo chồng lấn nguồn; `L4Gate` thiếu văn bản trả `ok=True, tokens=0` | `evaluate()` có `requirements="none"|"supplied"|"graph"` (mặc định `supplied` giữ tương thích D16). Reporting 17 ca: NLI độc lập false-support 2/13 = 15,38% (V45, V47), cấp sẵn 0/13; rubric độc lập/cấp sẵn 0/13; đồ thị tự tìm false-support 0/13 nhưng false-rejection 2/4 do đồ thị giả lập chặn quá mức V49, V55. 10/10 đoạn nguồn reporting trùng calibration (100%); leave-one-primary-source-out (11 nhóm) NLI false-support 1/26 = 3,85%. `L4Gate` trả `l4_source_missing` / `l4_source_empty` (0 cạnh, 0 token) khi thiếu/rỗng văn bản; mở rộng dấu hiệu điều kiện/ngoại lệ; kiểm thử V45/V47 qua đồ thị giả lập và cạnh thật `45-2019-QH14_D46_K1_v1 → 45-2019-QH14_D36_K1_de_v1`. |
| **P1.3** D25 dùng nhãn chuẩn để chọn ngữ cảnh; thiếu E2E | D23/D25 chỉ xếp hạng 93 câu có `required_evidence_sets`, dùng `applicable_date` chuẩn; E6 không chạy router, verifier, calculator; 12/93 câu có ngày áp dụng khác ngày hỏi | Thêm `src/utils/e2e_dev_d26.py`: đầu vào suy luận **chỉ** `ngay_hoi` và `cau_hoi` (không nhãn, căn cứ, ngày áp dụng hay đáp án); dùng router thật, temporal thật, `VectorStore` E3 + reranker BGE, expansion thật 1.200 token, Qwen chọn đoạn trích, verifier + L4 + calculator thật. Đầu ra được khóa bằng hash `requests_sha256`/`outputs_sha256` trước khi đọc nhãn; kiểm thử đổi nhãn chuẩn trong bản sao không làm đổi hash đầu vào suy luận. Giữ nguyên mốc E6 có kiểm soát `67/120`. Lượt E2E đầy đủ chỉ đạt **1/120** (0,83%) do router/verifier/L4 chặn phần lớn; báo cáo trung thực và phân tích theo bước. |
| **P2** Điểm D25 và nạp nhãn | `flags("")`, `flags("AC")`, `flags("PH")` được chấp nhận; thay văn bản câu trả lời trong bộ nhớ vẫn tính thành công; chưa xác minh lại manifest khi báo cáo | `flags` chỉ nhận đúng một ký tự trong `ACWPHNQE`. Nhãn được buộc với `sample_id`, `input_sha256`, `output_sha256` (và `requests_sha256` ở cấp tài liệu); thay văn bản hoặc hash đầu vào bị từ chối. `load_marks` từ chối bảng nhãn cũ không buộc; bản gốc `outputs/day25/e6/marks.json` được giữ nguyên, bản buộc mới ở `outputs/remediation_d24_d25/e6/marks_bound.json` (xác minh lại ra đúng 67/120, 0/120 cắt). `gate_report` xác minh lại SHA-256 Dev/rankings/requests, protocol, profiles và requests trước khi tổng hợp; `--report` chỉ ghi thư mục remediation, không ghi đè báo cáo gốc. |
| **P2** Đóng gói ngữ cảnh và giao thức | 19/93 ngữ cảnh JSON vượt 2.400 token, tối đa 2.896; 42/120 lời nhắc +192 vượt cửa sổ 2.048; E6 dùng 4.096/batch 6 trong khi D19 dùng 2.048/batch 12 | Tách ngân sách nội dung và chi phí JSON: E6 cũ có 154.156 token JSON / 69.573 token nội dung / 84.583 token overhead, tối đa JSON 2.896, nội dung 1.660; 19/93 vẫn vượt 2.400 nên coi là chi phí định dạng, không phải nội dung luật. E0/Oracle được chạy lại ở **context 4.096, batch 6, max_new 192** (cùng E6 cũ và E2E; kiểm thử xác nhận các trường chia sẻ trùng nhau). E6 cũ tại 2.048 sẽ có 42/120 vượt cửa sổ; tại 4.096 có 0 vượt, tối đa 3.218 prompt + 192. E2E chọn đoạn: tối đa 2.284 prompt + 192, 0 cắt. |
| **Tài liệu / Gate A** | Ghi “E6 không thua Oracle” dù CI chứa 0; vài số liệu mẫu số/test cũ | Sửa `docs/gate_decisions.md`: nêu rõ +5,83 điểm % có CI [−5,08; 16,52] chứa 0, **không đủ cơ sở kết luận không thua Oracle**; giữ Gate B đóng. Bổ sung báo cáo khắc phục, giữ JSON gốc làm mốc lịch sử; cập nhật `docs/verifier_d24.md` (mẫu số 13, test 844, chế độ đánh giá, giả định calculator mới). |

## 2. Thay đổi mã, kiểm thử và tài liệu

Các commit theo nhóm lỗi (trên `main`):

1. `20d7313` — **P1.1 + P2 đầu vào**: `src/rag/query_router.py`, `src/rag/turn_facts.py`, `src/rag/calculator.py`, `src/rag/baseline.py`, `src/rag/conversation.py`, `tests/test_calculator.py`.
2. `5e34022` — **P1.2 + P2 L4**: `src/rag/l4.py`, `src/utils/verifier_cases.py`, `src/utils/check_verifier_d24.py`, `docs/verifier_d24_remediation.json`, `tests/test_calculator.py`, `tests/test_verifier.py`.
3. `06b71a3` — **P2 D25**: `src/utils/full_generation_d25.py`, `tests/test_full_generation_d25.py`.
4. Nhóm **P1.3 + báo cáo/khắc phục**: `src/utils/e2e_dev_d26.py`, `src/utils/remediation_report.py`, `tests/test_e2e_dev_d26.py`, cập nhật nhỏ `src/utils/full_generation_d25.py` / `tests/test_full_generation_d25.py`, `docs/gate_decisions_remediation.json`, `logs/compute_budget.csv`.
5. Nhóm **tài liệu bàn giao**: `docs/audit_remediation_d24_d25.md`, `docs/gate_decisions.md`, `docs/verifier_d24.md`, `plans/08_ban_giao_sau_khac_phuc_d24_d25.md`.

Không sửa `plans/07_audit_d24_d25.md`, không sửa nhãn trong `outputs/day24`/`outputs/day25`, không sửa `configs/split_manifest*`, không xóa lịch sử Git. Artifact tư nhân mới nằm dưới `outputs/remediation_d24_d25/` (không commit): `verifier_eval/summary_remediation.json`, `e6/marks_bound.json`, `e2e/{inference.json,prepared.json,outputs.json,lock.json,review_sheet.json,marks_bound.json}`, `generation/{E0,Oracle}_normalized/`, `comparison_per_row.json`, `replay_remediation.py`.

## 3. Kiểm thử và xác minh đã chạy

- **Pytest toàn bộ**: `848 passed` (trước khắc phục 816; thêm 32 kiểm thử hồi quy). Không có kiểm thử D1–D23 nào bị bỏ qua hay sửa yếu đi; các thay đổi hành vi OT/l4/D25 có kiểm thử mới và cập nhật kỳ vọng hợp lý.
- **Ruff**: sạch trên `configs src api app tests`.
- **`git diff --check`**: sạch.
- **Replay**: `outputs/audit_d24_d25/replay.py` gốc được giữ nguyên. Bản gốc dừng ở đoạn kiểm tra nhãn rỗng/`AC`/`PH` vì `flags` nay từ chối đúng như yêu cầu; bản khắc phục `outputs/remediation_d24_d25/replay_remediation.py` chạy hết và xác nhận:
  - `docs/verifier_d24.json` gốc vẫn tái dựng khớp (`True`); 56/56 nhãn fixture vẫn `pending_human`.
  - NLI reporting: độc lập false-support 0,1538 (V45, V47), cấp sẵn 0,0; rubric reporting false-support 0,0 cả ba chế độ; 10/10 đoạn nguồn trùng nhau.
  - Calculator: câu thiếu trạng thái → `clarify missing_calculation_inputs`; có trước → `210000`; không trước → `200000`; mâu thuẫn → `clarify contradictory_overtime_statement`; lương 28 chữ số → `clarify missing_calculation_inputs` (không còn `InvalidOperation`).
  - L4: đủ văn bản → `missing_exception_basis` (9 cạnh, 108 token); thiếu → `l4_source_missing`; rỗng → `l4_source_empty`.
  - D25: Dev/requests/profiles/fingerprints khớp; báo cáo gốc khớp `docs/gate_decisions.json`; E0 13/120, Oracle 60/120, E6 67/120; nhãn rỗng/`AC`/`PH` bị từ chối; đổi văn bản bị từ chối bởi hash; router 68/120 action, 91/120 ngày, 73/120 nhu cầu bằng chứng.
  - Ngân sách ngữ cảnh E6: 19/93 vượt 2.400, tối đa 2.896; JSON 154.156 token, nội dung 69.573, overhead 84.583; tại 2.048 có 42/120 vượt cửa sổ; tại 4.096 không vượt.
- **`freeze_splits --before-training`**: vẫn bị `PermissionError` ACL ở `data/eval/v1/split_manifest.json` như ghi nhận trước đây. Kiểm tra tương đương bằng băm: `configs/split_manifest.sha256` khớp manifest; cả bốn tệp `data/eval/splits_d17` khớp `sha256`, `bytes`, số dòng (120/120/30/30) — chỉ băm, không đọc/in nội dung Blind/Release; snapshot Dev khớp. Chưa chạy được lệnh chính thức; ghi rõ là lỗi ACL môi trường, không phải thay đổi dữ liệu.
- **Không xem nội dung Blind/Release**, không đổi split, không chạy Gate B, không fine-tune.

## 4. Kết quả đo trước / sau (Dev 120 câu, nhãn Dev nội bộ)

### 4.1 Bảng chính (E0/Oracle chạy lại cùng protocol 4.096/batch 6/max_new 192; E6 controlled 4.096/6; E6 E2E 4.096/6)

| Chỉ số (n = 120) | E0 chuẩn hóa | Oracle chuẩn hóa | E6 controlled (mốc cũ) | E6 E2E khắc phục |
|---|---:|---:|---:|---:|
| Có trả lời (answered) | 93 | 106 | 107 | 2 |
| Đúng nội dung / đã trả lời | 18/93 | 75/106 | 72/107 | 1/2 |
| Đúng mã hành động (matches) | 73 | 78 | 86 | 12 |
| Thành công toàn bộ | **17** | **63** | **67** | **1** |
| Answer Coverage | 77.50% | 88.33% | 89.17% | 1.67% |
| Answer Correctness | 19.35% | 70.75% | 67.29% | 50.00% |
| Action Accuracy | 60.83% | 65.00% | 71.67% | 10.00% |
| Overall Success | 14.17% | 52.50% | 55.83% | 0.83% |
| Mã không hợp lệ | 9 | 17 | 10 | 0 |
| Bị cắt | 0 | 0 | 0 | 0 |
| Token đầu vào / đầu ra | 36788 / 5868 | 64206 / 6096 | 191047 / 6937 | 80738 / 2227 |

- Mốc lịch sử D19 chưa chuẩn hóa (context 2.048/batch 12): E0 13/120, Oracle 60/120. E6 controlled giữ nguyên 67/120. E0 chuẩn hóa khác byte 49/120 dòng so với D19, Oracle chuẩn hóa khác byte 45/120 dòng; các dòng khác byte được AI chấm lại (không phải người duyệt), nên chênh lệch E0 chuẩn hóa so với D19 còn chịu ảnh hưởng của tính không tất định khi sinh và phương pháp chấm, không chỉ giao thức.

### 4.2 Khoảng tin cậy ghép cặp (10.000 bootstrap theo 101 nhóm tình huống, seed 20261217)

| Chênh lệch (Overall Success) | Delta | CI 95% |
|---|---:|---:|
| E2E minus E0 | -13.33 điểm % | [-20.31; -6.90] |
| E2E minus Oracle | -51.67 điểm % | [-60.71; -42.74] |
| E2E minus E6 controlled | -55.00 điểm % | [-64.00; -45.90] |
| E6 controlled minus Oracle | 3.33 điểm % | [-7.02; 13.68] |
| E6 controlled minus E0 | 41.67 điểm % | [32.31; 51.24] |

- E6 controlled − Oracle bản chuẩn hóa: **+3,33 điểm %**, CI 95% [−7,02; 13,68] **chứa 0**. Mốc lịch sử D19 chưa chuẩn hóa cũng +5,83 điểm % với CI [−5,08; 16,52] chứa 0. Không đủ cơ sở kết luận E6 không thua Oracle (chưa có biên không thua kém).

### 4.3 Phân tích lỗi E2E theo bước

- Nhánh: {'direct': 50, 'exact_lookup': 1, 'retrieval_generation_verifier': 69}. Lý do cuối: {'incomplete_provision': 8, 'missing_calculation_inputs': 8, 'missing_document': 4, 'missing_exception_basis': 57, 'missing_or_ambiguous_date': 7, 'multiple_documents': 1, 'out_of_temporal_coverage': 1, 'separate_topics': 4, 'transition_requires_review': 2, 'unclear_request': 6, 'unknown_contract': 7, 'unknown_wage_region': 1, 'unsupported_domain': 12, 'verified_extract': 2}.
- Lỗi theo bước (chẩn đoán, có thể trùng): {'content_or_body': 10, 'exact_lookup': 1, 'router_direct_action': 40, 'router_or_verifier_action': 3, 'verifier_or_l4': 65, 'verifier_or_l4_incomplete_provision': 8, 'verifier_or_l4_missing_exception_basis': 57}.
- Failure breakdown: {'content_error': 11, 'invalid_action': 0, 'invalid_action_correct_content': 0, 'wrong_action': 108}; action confusion: {'abstain': {'abstain': 2, 'clarify': 1, 'out_of_scope': 2}, 'answer': {'abstain': 56, 'answer': 1, 'clarify': 29, 'out_of_scope': 5}, 'calculate': {'clarify': 2}, 'clarify': {'abstain': 6, 'answer': 1, 'clarify': 5, 'out_of_scope': 1}, 'escalate': {'abstain': 3}, 'out_of_scope': {'abstain': 1, 'clarify': 1, 'out_of_scope': 4}}.
- Chuyển trạng thái so với E6 controlled: {'both_fail': 53, 'both_success': 1, 'e6_only': 66}.
- Theo hành động đúng mong đợi: {'abstain': {'both_fail': 4, 'both_success': 0, 'e2e_only': 0, 'e6_only': 1}, 'answer': {'both_fail': 25, 'both_success': 1, 'e2e_only': 0, 'e6_only': 65}, 'calculate': {'both_fail': 2, 'both_success': 0, 'e2e_only': 0, 'e6_only': 0}, 'clarify': {'both_fail': 13, 'both_success': 0, 'e2e_only': 0, 'e6_only': 0}, 'escalate': {'both_fail': 3, 'both_success': 0, 'e2e_only': 0, 'e6_only': 0}, 'out_of_scope': {'both_fail': 6, 'both_success': 0, 'e2e_only': 0, 'e6_only': 0}}.
- Theo expected_action (E2E): {'abstain': {'n': 5, 'success_rate': 0.0, 'successes': 0}, 'answer': {'n': 91, 'success_rate': 0.01098901098901099, 'successes': 1}, 'calculate': {'n': 2, 'success_rate': 0.0, 'successes': 0}, 'clarify': {'n': 13, 'success_rate': 0.0, 'successes': 0}, 'escalate': {'n': 3, 'success_rate': 0.0, 'successes': 0}, 'out_of_scope': {'n': 6, 'success_rate': 0.0, 'successes': 0}}.
- Router chẩn đoán: action 68/120 (56.67%), ngày 91/120, nhu cầu bằng chứng 73/120; confusion: {'abstain': {'abstain': 1, 'answer': 1, 'clarify': 1, 'out_of_scope': 2}, 'answer': {'answer': 58, 'clarify': 28, 'out_of_scope': 5}, 'calculate': {'clarify': 2}, 'clarify': {'answer': 7, 'clarify': 5, 'out_of_scope': 1}, 'escalate': {'answer': 3}, 'out_of_scope': {'answer': 1, 'clarify': 1, 'out_of_scope': 4}}.

### 4.4 Ngân sách ngữ cảnh và giao thức

- E6 cũ (JSON `can_cu`): 19/93 ngữ cảnh > 2.400 token; tổng JSON 154156, nội dung 69573, overhead JSON 84583, tối đa JSON 2896 / nội dung 1660.
- E6 cũ: tại context 4.096 có 0/120 vượt cửa sổ, max prompt 3218 (+192 = 3410), cắt 0; tại context 2.048 có 42/120 vượt, max 3218.
- E2E selection: 69 yêu cầu, context 4.096, vượt 0, max prompt 2284 (+192 = 2476), cắt 0; nội dung 50042 token / JSON 75313 token / overhead 25271.
- Trường chia sẻ bắt buộc: ['model', 'revision', 'seed', 'context', 'max_new_tokens', 'parallel', 'temperature', 'precision', 'kv', 'gpu_layers', 'runtime', 'threads']; context=4096, parallel=6, max_new_tokens=192; normalized=True.

## 5. Tài nguyên, quota và chi phí

- Chỉ dùng **GPU cục bộ NVIDIA GeForce RTX 3050 Laptop (4.096 MiB)**; **0 CU Colab, 0 giờ Kaggle**; không gọi model ngoài/Antigravity trong đợt khắc phục này nên không tiêu quota Claude/Gemini/GPT ngoài (quota quan sát trước đây giữ nguyên lịch sử, không dùng thêm). Không gửi dữ liệu/câu hỏi nào ra ngoài máy.
- Các lượt `local_gpu` mới đã ghi vào [sổ compute](../logs/compute_budget.csv) với `cu_used = 0`: 2 lượt mã hóa truy vấn BGE-M3 (mỗi lượt 3.510 token), 1 lượt rerank BGE (328.569 token), sinh lựa chọn E2E 69 yêu cầu (80.738 token đầu vào, 2.227 token đầu ra), sinh lại E0/Oracle tại 4.096/batch 6 (E0 36.788/5.868, Oracle 64.206/6.096). Ngoài ra có **2 lượt mã hóa BGE thử chuẩn bị khác** bị lỗi mã hóa trước khi kịp ghi sổ (~25 giây GPU cục bộ, 0 CU) — báo cáo trung thực, không cộng khống vào sổ; tổng `cu_used` toàn sổ vẫn **0,03**.
- Mô hình NLI/rubric D24 đã có từ trước được đọc lại từ `outputs/day24/verifier_eval` (không chạy lại GPU NLI/rubric); 56 nhãn vẫn `pending_human`.
- Artifact riêng tư và log GPU nằm trong `outputs/` (không commit), trừ dòng sổ compute được phép commit.

## 6. Điểm chưa giải quyết và rủi ro còn mở

- **Chưa có người duyệt độc lập**: cả 56 nhãn kiểm định D24 vẫn `pending_human`, `human_approved = 0`; điểm E6 gốc do `codex_ai` chấm, E2E do `deepseek_ai` chấm (AI, tạm thời), một phần E0/Oracle chuẩn hóa được chấm lại bởi AI khi đầu ra khác byte so với D19. Không dùng các nhãn/điểm này để tự động lọc dữ liệu huấn luyện hay tuyên bố kiểm định pháp lý.
- **Chưa chốt ngưỡng trên Dev**: Dev không có nhãn cấp nhận định và chưa có người duyệt nên ngưỡng NLI chỉ là tham chiếu tạm thời trên calibration giả lập; không có ngưỡng chính thức.
- **L4 vẫn là MVP**: đồ thị fixture chặn quá mức một số control (V49, V55) vì điều kiện gắn theo nguồn không phụ thuộc câu hỏi; đồ thị thật mới kiểm chứng một cạnh điều kiện trọng yếu; chưa bao quát mọi ngoại lệ/reading-only.
- **E2E đầy đủ còn yếu**: chỉ 1/120 thành công; nguyên nhân theo bước gồm router trả trực tiếp sai (40 câu direct lệch hành động), verifier/expander L4 `missing_exception_basis` 57 câu và `incomplete_provision` 8 câu, câu trả lời trực tiếp còn mã lý do ngắn chưa đủ nội dung. Đây là phát hiện cần ưu tiên sửa trước khi dùng luồng E2E cho sản phẩm, không phải bằng chứng bộ sinh E6 đã đủ tốt.
- **Gate A/B**: không khẳng định E6 ≥ Oracle; Gate B vẫn đóng; chưa có bằng chứng để chi CU retriever/fine-tune. Cần người duyệt nhãn, sửa router/verifier/L4/trả lời trực tiếp và đo lại bằng arm mới có khóa đầu ra trước khi mở Gate B/C.
- **Máy tính/luật**: công thức OT đã sửa theo mẫu audit nhưng chưa có chuyên gia thẩm định pháp lý; `annual_leave`/`severance` mới rà soát biên đầu vào/mâu thuẫn, chưa mở rộng quy tắc.
- **ACL dữ liệu**: lệnh `freeze_splits --before-training` chưa chạy được do `PermissionError`; cần xử lý quyền thư mục `data/eval/v1` trên máy trước khi chạy chính thức.
- Không mở/rò rỉ Blind Test hay Release Adversarial; E7–E9 vẫn `not run`.

## 7. Sẵn sàng cho D26

- **Sẵn sàng ở mức chuẩn bị D26 (pilot + rà soát thủ công)**, không sẵn sàng mở Gate B, không sẵn sàng fine-tune hay dùng verifier/calculator để tự động nhận nhãn huấn luyện.
- Điều kiện cần trước khi mở Gate B/C: (1) có người duyệt độc lập cho 56 nhãn kiểm định/nhãn claim-level và chốt ngưỡng trên Dev; (2) sửa luồng E2E (router trả lời trực tiếp, verifier/expander L4, câu trả lời rõ ràng thay mã lý do) rồi đo lại trên Dev với đầu ra khóa trước khi chấm; (3) giữ nguyên mốc E6 67/120 và báo cáo CI thống kê trung thực (không kết luận vượt Oracle khi CI chứa 0); (4) xử lý ACL `data/eval/v1` để chạy `freeze_splits` chính thức.
- Đề xuất D26: mở pilot sinh dữ liệu có nhãn người duyệt theo quy trình, ưu tiên sửa router/verifier/L4 và các câu trả lời trực tiếp; không chi CU cho retriever/fine-tune cho tới khi có bằng chứng mới và gate tương ứng.
