# Khắc phục audit vòng 2 Ngày 24–25 · 22/12/2026

Báo cáo kết quả xử lý các phát hiện còn lại của [audit lại D24–25](../plans/09_audit_lai_d24_d25.md) (mốc `c12a9e8`) và [audit gốc](audit_remediation_d24_d25.md). Phạm vi: sửa mã nguồn, kiểm thử, đánh giá lại trên Dev vì mục đích khắc phục trước Ngày 26; **không triển khai D26, không mở Gate B, không fine-tune, không đọc Blind/Release Adversarial, không sửa nhãn/split gốc**. Toàn bộ điểm mới là điểm AI tạm thời (`human_approved = 0`); 56/56 nhãn kiểm định D24 vẫn `pending_human`.

## 1. Nguyên nhân gốc và cách khắc phục

### P1.1 · Máy tính làm thêm ban đêm và phân tích ngôn ngữ

**Nguyên nhân gốc.** `find_prior_daytime()` dùng một phủ định cho cả cụm mệnh đề, không tách phủ định theo khoảng thời gian; coi “trước đó” là ban ngày kể cả khi mệnh đề nói ban đêm; không phân biệt cùng ngày/ngày khác; không nhận biết “có thể/giả định/đính chính”. Router và `turn_facts` có hai bộ trích xuất khác nhau; vòng lặp `RATE` của hội thoại không loại vùng văn bản sự kiện trước nên đơn giá cũ ghi đè đơn giá hiện tại. Đổi ngày trong `_merge()` không xóa `prior_daytime_overtime`.

**Đã sửa.**
- Thêm [src/rag/fact_extraction.py](../src/rag/fact_extraction.py): bộ trích xuất dùng chung cho `Baseline.run`, `QueryRouter.route`, `turn_facts.parse` và hội thoại.
- Tách mệnh đề theo dấu câu và liên từ đối lập; gán thời điểm ban ngày/ban đêm/buổi sáng/buổi chiều cho từng hành động với phủ định cục bộ. `prior_daytime_overtime` có ba trạng thái `True/False/None`; chỉ sự kiện cùng ngày mới có hiệu lực; sự kiện ban đêm không suy ra ban ngày; sự kiện ngày khác bị loại; câu hỏi, “có thể/có lẽ”, giả định (“nếu/giả sử”) và đính chính được xử lý theo mệnh đề.
- Loại toàn bộ vùng sự kiện trước khỏi trích xuất số giờ, đơn giá, loại ngày, ca đêm của sự kiện hiện tại; đơn giá/số giờ cũ không ghi đè sự kiện hiện tại; nếu thiếu đơn giá hiện tại thì hỏi lại, không dùng đơn giá cũ.
- `conversation._merge()` xóa `prior_daytime_overtime` khi ngày sự kiện/ngày áp dụng thay đổi (và vẫn xóa dữ kiện phép năm/trợ cấp phụ thuộc ngày cũ).
- Bổ sung trích xuất phép năm (số tháng, nhóm nghề, số năm tròn/thâm niên, số ngày tăng thêm) và trợ cấp thôi việc (eligible, net_months, lương bình quân 6 tháng nếu nêu rõ). Chỉ hỏi dữ kiện thực sự còn thiếu. Bổ sung nhóm `minor_or_disabled` = 14 ngày (cùng điểm b khoản 1 Điều 113 BLLĐ 2019).
- Đối chiếu công thức với nguồn công khai: BLLĐ 2019 Điều 46, 98, 113, 114; NĐ 145/2020/NĐ-CP Điều 8 khoản 3 điểm c, Điều 57 khoản 1 điểm b1, Điều 66 khoản 1 (Công báo/vbpl và bản văn bản trong `data/processed/corpus_v1.jsonl`). Xác nhận: làm thêm đêm ngày thường = `đơn giá × (150% + 30% + 20% × mức ban ngày) × giờ`, mức ban ngày 100% nếu trước đó không làm thêm ban ngày, 150% nếu có; phép năm 12/14/16 ngày, chưa đủ 12 tháng tỷ lệ theo tháng, cứ đủ 5 năm thêm 1 ngày; trợ cấp thôi việc 1/2 tháng lương bình quân 6 tháng cho mỗi năm, tháng lẻ ≤6 tháng = 1/2 năm, >6 tháng = 1 năm. Không thay đổi `rule_version` của công thức hiện có; phần mở rộng nhóm phép năm dùng chung căn cứ điểm b.

### P1.2 · Kiểm chứng nhiều căn cứ và E2E 1/120

**Nguyên nhân gốc.** `Baseline._verify()` tạo claim chỉ một `version_id`; mọi quan hệ mở rộng (kể cả `parent`) bị gộp vào `missing_exception_basis`, nên 57/69 câu dù đoạn được chọn có căn cứ và L4Gate riêng cho qua 54/57 vẫn bị chặn. `incomplete_provision` chặn 8 câu khi đoạn cha kết thúc bằng dấu hai chấm mà chưa nạp các điểm con. E2E tự viết lại vòng kiểm chứng và thêm L4Gate trên riêng đoạn chọn, lệch production; câu trả lời trực tiếp trả mã nội bộ (`unsupported_domain`, `missing_exception_basis`...).

**Đã sửa.**
- Thêm [src/rag/evidence.py](../src/rag/evidence.py): `verify_evidence()` dựng tập căn cứ nhiều loại với phân loại rõ `primary`, `parent`, `child`, `internal_clause`, `condition`, `exception`, `transitional`, `implementing_guideline`, `cross_document`, `definition`.
  - `parent` là ngữ cảnh cấu trúc, không mặc định là ngoại lệ; chỉ nạp kiểm tra và không bắt buộc xuất hiện trong câu trả lời.
  - `child` bổ sung các điểm con đang hiệu lực khi đoạn được chọn là điều khoản dẫn nhập kết thúc bằng `:`; sửa lỗi chỉ kiểm tra phần văn bản của một chunk.
  - `condition`/`exception` phải liên quan (dấu hiệu điều kiện trong văn bản nguồn hoặc trùng khớp câu hỏi/nội dung đích), được bổ sung có giới hạn từ kho/đồ thị rồi kiểm chứng lại; thiếu hoặc chưa phân giải trả mã riêng `missing_condition_basis`, `missing_exception_basis`, `unresolved_condition_reference`, `unresolved_exception_reference`.
  - `internal_clause` bắt buộc: thiếu/chưa phân giải trả `missing_internal_clause_basis`/`unresolved_internal_clause_reference`. `transitional` trả `transition_requires_review`; `cross_document` bắt buộc khi có dấu hiệu dẫn chiếu pháp lý, nếu thiếu trả `missing_cross_reference_basis`; `implementing_guideline`/`definition` là ngữ cảnh tùy chọn có ghi nhận, không tự chặn oan.
  - Kiểm tra lại toàn bộ nguồn: `store` khớp row, hash nội dung, `source_url`, `last_verified_at`, manifest hiệu lực/stale, phiên bản theo ngày; nội dung trích nguyên văn thực tế; chống trùng chunk; giới hạn 24 phiên bản, 2.400 token căn cứ, 48 bước đồ thị (L4Gate 64 bước), `visited`/`scanned` chống vòng lặp; vượt ngân sách trả `evidence_token_budget`/`l4_step_budget`/`l4_token_budget`.
  - `L4Gate` thêm `review_evidence()` có reason code riêng và kiểm tra tính liên quan; giữ `review_versions()` cho tương thích D24. Với ca kiểm định V49/V55 (chỉ trích nguyên văn, không có câu hỏi áp dụng) đồ thị không chặn oan; V45/V47 (câu hỏi áp dụng điều kiện/ngoại lệ) vẫn bị chặn.
- `Baseline._verify()` và `e2e_dev_d26._execute_row()` dùng cùng `verify_evidence()`; bỏ L4Gate riêng của E2E. Claim trả về mang tập `evidence_version_ids` nhiều căn cứ và các claim phần liên quan; câu trả lời chỉ render từ căn cứ đã kiểm chứng.
- Sự kiện đọc `reading_link` trả `reading_link_requires_review` kèm URL rà soát, không tự coi là căn cứ.
- `Verifier.check()` hỗ trợ `completeness_versions` và coi điều khoản con đã được trích dẫn là đủ phần; giữ kiểm tra cũ cho test fragment/child.

### P1.3 · Router, trích xuất phép năm và phản hồi trực tiếp

**Nguyên nhân gốc.** `_calculation()` kích hoạt trên mọi câu chứa “tính + phép năm”, kể cả câu hỏi quy tắc chung; `unknown_contract` hỏi lại cả khi có căn cứ miễn báo trước/hủy thông báo; `missing_document` chặn mọi câu nhắc “Điều X” kể cả câu hỏi thực chất; topic/domain bỏ sót nhiều từ ngữ lao động và không xử lý “không hỏi chủ đề X”; router trả mã nội bộ làm thân câu trả lời trực tiếp; 2 câu Dev cần tính phép năm bị hỏi lại.

**Đã sửa.**
- Tách yêu cầu tính toán thực sự khỏi câu hỏi quy tắc (“khi tính…”, “căn cứ tính…”); nhận diện “tính OT/tăng ca/làm thêm”, “tổng cộng bao nhiêu ngày…”, “mấy ngày phép”.
- Trích xuất phép năm/trợ cấp thôi việc chung với hội thoại; câu Dev tính phép năm trả 15 và 16 ngày, không hỏi lại dữ kiện đã nêu.
- Mở rộng từ vựng chủ đề/ngoài phạm vi tổng quát (hợp đồng, tạm hoãn, ca làm việc, an toàn vệ sinh, hộ tịch, sở hữu trí tuệ, dân sự, giao thông, bảo hiểm thương mại...), che mệnh đề “không hỏi X”, ưu tiên miền ngoài khi câu hỏi thuần ngoài lao động, giữ câu hỏi hỗn hợp có phần lao động kèm ghi chú phạm vi.
- Chỉ hỏi lại khi thật sự thiếu: bổ sung kiểm tra nguồn báo trước (miễn báo trước theo luật, hủy thông báo, remedy khác), nhận diện lý do nghỉ ngay, tuổi con ốm, điều chuyển, ca đêm/giờ nghỉ, đi đường, tuổi hưu, nghĩa vụ công dân, thời hiệu kỷ luật, hồ sơ thất nghiệp, ốm BHXH, trợ cấp mất việc cũ; thiếu tài liệu riêng do người dùng chưa cung cấp → `abstain` thay vì đoán.
- `Response.user_reply` mới: phản hồi tiếng Việt tự nhiên cho `clarify`, `abstain`, `out_of_scope`, `escalate`, `calculate`, không đưa `reason_code` nội bộ làm nội dung; E2E dùng đúng `user_reply` để chấm nội dung người dùng nhận được.

### P2 · Gắn lại điểm cũ, protocol và giao thức

**Nguyên nhân gốc.** `bind_marks`/`bind_e2e_marks`/`bind_normalized_marks` nhận bảng điểm thuần theo `sample_id`; khi output đổi, gọi lại bước bind tạo hash mới cho điểm cũ. `migrate_marks` ghi đè bản đã buộc. `validate_output_lock` chỉ so các trường dùng chung, bỏ qua `system/task/retrieval`. Protocol thiếu tokenizer revision, prompt/schema version.

**Đã sửa.**
- `full_generation_d25.py`: thêm `create_review_record()` tạo phiếu duyệt `d25-bound-marks-v2` gắn `sample_id`, `input_sha256`, `output_sha256`, `outputs_sha256`, `run_id`, `protocol`, `protocol_sha256`, `reviewer_type` (`ai`/`human`), `review_status`, `human_approved`, `history`. `bind_marks()`/`validate_marks()` từ chối bảng điểm thuần và từ chối protocol/run/output hash đổi; AI không thể khai `human_approved`; không ghi đè lịch sử. `migrate_marks()` không ghi đè bản đã có nếu output lệch; migration lần đầu cần `anchor_outputs_sha256` khớp output gốc. Bản v1 lịch sử vẫn đọc được nhưng bị khóa hash và không được nhận human approval.
- `e2e_dev_d26.py`: `selection_protocol()` mở rộng đủ system/task/retrieval/model revision/tokenizer revision/seed/context/batch/generation settings/prompt/schema/retrieval config; `validate_protocol()` kiểm tra đủ trường, revision cố định, kiểu dữ liệu; lock v2 gắn `run_id`, `protocol_sha256`, `outputs_sha256`, `requests_sha256`, `prepared_sha256`. `validate_output_lock()` kiểm tra **toàn bộ** protocol từng nhánh (v1 lịch sử kiểm tra đủ protocol legacy), không chỉ trường dùng chung. `bind_e2e_marks()` chỉ nhận phiếu duyệt v2 khớp lock/protocol/run; `bind_marks_phase()` từ chối `marks_plain.json` chưa buộc hash.
- `remediation_report.py`: `create_normalized_review_record()` buộc mỗi dòng thay đổi có `output_sha256` khớp; dòng trùng byte D19 mới được tái sử dụng điểm cũ; `bind_normalized_marks()` từ chối bảng điểm thuần và output hash lệch.
- Tách kiểm tra protocol từng nhánh khỏi so sánh tham số dùng chung: mỗi arm R1–R4 được validate đầy đủ với `selection_protocol()`; R0 lịch sử validate đủ protocol legacy; bảng `shared_parameters` chỉ dùng để so sánh công bằng giữa các arm.

### D24 · Verifier ngữ nghĩa và đồ thị

- Giữ ba chế độ `none`/`supplied`/`graph`. `L4Gate.review_evidence()` xét tính liên quan bằng dấu hiệu điều kiện trong nguồn và giao nhau câu hỏi/nội dung đích (không dùng `claim_id`). V49/V55 không còn bị loại nhầm ở chế độ đồ thị; V45/V47 vẫn bị chặn.
- Đánh giá lại đầy đủ trong [verifier_d24_round2.json](verifier_d24_round2.json) và `outputs/remediation_round2_d24_d25/verifier_eval/summary_round2.json`: ma trận nhầm lẫn, accuracy, macro-F1, false-support, false-rejection, chồng lấn nguồn 10/10, leave-one-primary-source-out (NLI accuracy 0,8529; false-support 1/26 = 3,85%). 56 nhãn vẫn `pending_human`, `human_approved = 0`.

## 2. File đã thay đổi (chính)

- `src/rag/fact_extraction.py` (mới), `src/rag/query_router.py`, `src/rag/turn_facts.py`, `src/rag/conversation.py`, `src/rag/calculator.py`, `src/rag/temporal.py`, `src/rag/l4.py`, `src/rag/verifier.py`, `src/rag/evidence.py` (mới), `src/rag/baseline.py`.
- `src/utils/full_generation_d25.py`, `src/utils/e2e_dev_d26.py`, `src/utils/remediation_report.py`, `src/utils/verifier_cases.py`, `src/utils/verifier_round2.py` (mới), `src/utils/remediation_round2.py` (mới).
- `tests/test_calculator.py`, `tests/test_query_router.py`, `tests/test_conversation.py`, `tests/test_baseline.py`, `tests/test_full_generation_d25.py`, `tests/test_e2e_dev_d26.py`, `tests/test_evidence_round2.py` (mới), `tests/test_review_binding_round2.py` (mới).
- `logs/compute_budget.csv`, `docs/gate_decisions_round2.json` (mới), `docs/verifier_d24_round2.json` (mới), `docs/gate_decisions.md`, `docs/verifier_d24.md`, `docs/audit_remediation_round2_d24_d25.md`, `plans/10_ban_giao_sau_remediation_round2.md`.
- Không sửa lịch sử Git, không sửa artifact gốc D24–D25, không đổi `.gitignore`.

## 3. Bảng trước / sau

### 3.1 Trường hợp audit máy tính (cả `Baseline.run` và `run_turn`)

| Trường hợp | Trước (`c12a9e8`) | Sau |
|---|---:|---:|
| A. sáng cùng ngày nhưng không chiều | 200.000 đ | **210.000 đ** |
| A2. sáng nhưng không làm thêm chiều | 200.000 đ | **210.000 đ** |
| B. trước đó tăng ca 1 giờ ban đêm | 210.000 đ | **clarify `prior_daytime_overtime`** |
| C. “có thể đã tăng ca ban ngày” | 210.000 đ | **clarify `prior_daytime_overtime`** |
| D. không đêm nhưng có ngày | 200.000 đ | **210.000 đ** |
| E. sự kiện trước có đơn giá 40.000 đ/giờ | đơn 210.000 đ, hội thoại hỏi lại đơn giá | **cả hai 210.000 đ, giữ đơn giá hiện tại 50.000** |
| F. tăng ca ban đêm hôm qua | 210.000 đ | **clarify `prior_daytime_overtime`** |
| Phép năm Dev (2 câu) | clarify cả 2 | **calculate 15 và 16 ngày** |

Các biến thể bổ sung đã kiểm thử: đảo thứ tự mệnh đề, “sáng làm thêm, chiều thì không”, “không đêm nhưng có ngày”, “có tăng ca ban ngày nhưng không đêm”, phủ định kép, “có lẽ”, giả định “giả sử”, đính chính trong cùng lượt, “hôm qua”, ca đêm đơn thuần; sự kiện trước chỉ có đơn giá 40.000 đ/giờ không làm ghi đè đơn giá hiện tại và nếu thiếu đơn giá hiện tại thì hỏi lại.

### 3.2 Router (120 Dev, chẩn đoán không dùng nhãn trong inference)

| Chỉ số | Trước | Sau |
|---|---:|---:|
| Action khớp | 68/120 (56,67%) | **116/120 (96,67%)** |
| Ngày áp dụng khớp | 91/120 (75,83%) | **113/120 (94,17%)** |
| Nhu cầu bằng chứng khớp | 73/120 (60,83%) | **116/120 (96,67%)** |
| Clarify đúng action | 5/13 | **13/13**; 12/13 nội dung đúng |
| Out-of-scope / escalate | 4/6; 0/3 | **6/6; 3/3** |
| Calculate | 0/2 | **2/2** (máy tính đúng 15/16 ngày) |

Còn 4 câu `answer` bị `clarify` do mơ hồ ngày (2 mốc ngày, ngày lễ 1/5, giai đoạn lịch sử); giữ conservative thay vì đoán. Một số câu trả lời pháp lý trích đoạn còn thiếu ý phụ/ngữ cảnh điểm liệt kê; đã ghi nhận trong chấm Answer Correctness.

### 3.3 Ablation E2E trên toàn bộ 120 Dev (điểm AI tạm thời, `human_approved=0`)

| Nhánh | Thành công | Overall | Action Acc | Answer Cov | Answer Corr | Answer Risk | False Refusal | Abstain | Router (A/D/E) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| R0 lịch sử | 1/120 | 0,83% | 10,00% | 1,67% | 50,00% | 50,00% | 60,22% | 56,67% | 56,7/75,8/60,8% |
| R1 router + phản hồi trực tiếp | 28/120 | 23,33% | 26,67% | 4,17% | 80,00% | 20,00% | 88,17% | 72,50% | 96,7/94,2/96,7% |
| R2 multi-evidence verifier (router cũ) | 39/120 | 32,50% | 54,17% | 55,00% | 59,09% | 40,91% | 2,15% | 3,33% | 56,7/75,8/60,8% |
| R3 calculator + fact extraction | 3/120 | 2,50% | 11,67% | 3,33% | 75,00% | 25,00% | 60,22% | 56,67% | 56,7/75,8/60,8% |
| **R4 đầy đủ** | **83/120** | **69,17%** | **93,33%** | **70,83%** | **69,41%** | **30,59%** | **4,30%** | **7,50%** | **96,7/94,2/96,7%** |

- R4 có 59 A, 24 C, 26 W, 11 Q; 83 thành công gồm 57 answer, 12 clarify, 6 out_of_scope, 3 abstain, 3 escalate, 2 calculate. 26 W là câu đã trả lời nhưng nội dung chưa đủ/sai ý phụ (ví dụ thiếu ngữ cảnh điều khoản cha hoặc chọn đoạn liên quan nhưng chưa trả lời trực tiếp); 11 Q gồm 4 clarify ngày, 4 abstain đúng/thiếu nội dung, 2 abstain generic và 1 clarify generic.
- Đính chính sau audit vòng 2. R4 có 85 câu trả lời, 83 câu mang mã `verified_*` và 2 câu tính toán. Tỷ lệ 83/85 (97,65%) chỉ đếm mã trạng thái. Bộ căn cứ đầy đủ ở 42/85 câu (49,41%). Calculator Accuracy 2/2 và Clarification Quality 12/13. [Báo cáo sau sửa](remediation_d24_d25_round3.md) tách riêng kiểm tra nguồn và mức độ đầy đủ.
- Chuyển trạng thái so với R0: R4 `before_wrong_after_correct=82`, `both_correct=1`, `both_wrong=37`, `before_correct_after_wrong=0`. R4−R0 delta +68,33 điểm % (CI95 [59,82; 76,23]); R4−R1 +45,83 [36,84; 54,69]; R4−R2 +36,67 [28,18; 45,38]; R3−R0 +1,67 [0,00; 5,22]. R1−R2 −9,17 [-3,42; 22,03] (CI chứa 0).
- Protocol: R0 khóa v1 kiểm tra đầy đủ protocol legacy; R1–R4 khóa v2 kiểm tra đủ 21 trường gồm system/task/retrieval/model revision/tokenizer revision/seed/context/batch/generation/prompt/schema; tham số dùng chung được so sánh riêng (khớp nhau). Đầu vào inference vật lý chỉ gồm `ngay_hoi`/`cau_hoi` (`outputs/remediation_round2_d24_d25/inputs.json`), nhãn chỉ đọc ở bước chấm sau khi khóa output.
- Cache mới: 85 yêu cầu chọn đoạn (54 tái sử dụng từ cache cũ sau khi xác minh tương đương protocol hiệu lực theo payload/hash; 31 yêu cầu sinh mới). Không dùng cache khi payload/candidate/model/protocol lệch.

### 3.4 Verifier ngữ nghĩa D24 (sau sửa đồ thị)

| Tập reporting (17 ca; 13 ca không được hỗ trợ) | Accuracy | Macro-F1 | False-support | False-rejection |
|---|---:|---:|---:|---:|
| NLI standalone (`none`) | 0,765 | 0,7250 | 2/13 = 15,38% | 0/4 |
| NLI + điều kiện cấp sẵn (`supplied`) | 0,882 | 0,8917 | 0/13 | 0/4 |
| NLI + điều kiện tự tìm (`graph`, đã sửa) | **0,882** | **0,8917** | **0/13** | **0/4** |
| Rubric standalone | 0,941 | 0,9434 | 0/13 | 0/4 |
| Rubric + điều kiện cấp sẵn | 0,941 | 0,9434 | 0/13 | 0/4 |
| Rubric + điều kiện tự tìm (`graph`, đã sửa) | **0,941** | **0,9434** | **0/13** | **0/4** |

Toàn 34 ca: NLI graph đúng 31/34 (macro-F1 0,9055, false-support 0/26, false-rejection 1/8); rubric graph đúng 32/34 (macro-F1 0,9398, false-support 0/26, false-rejection 0/8). V49/V55 được chấp nhận đúng ở graph; V45/V47 vẫn bị chặn; 56 nhãn vẫn `pending_human`, không tuyên bố human validation.

### 3.5 Đối chiếu ca audit P2

| Ca tấn công của Codex | Kết quả sau sửa |
|---|---|
| Sửa output E6 rồi gọi `e6_outcomes` với bản buộc cũ | Từ chối `Mark output hash mismatch` |
| Sửa output E6 rồi chạy lại `migrate_marks` | Từ chối (không ghi đè bản đã có; hash không khớp) |
| Sửa system/task/retrieval trong lock rồi chấm | Từ chối `Locked protocol mismatch` (kiểm tra đầy đủ protocol) |
| Sửa output E2E, tạo lock mới, dùng `marks_plain.json` cũ | Từ chối `A hash-bound review record is required; re-review the outputs` |
| Sửa output E2E, tạo lock mới, dùng approval v2 cũ | Từ chối (outputs/run/protocol không khớp) |
| Gọi `bind_normalized_marks` với bảng thuần | Từ chối yêu cầu phiếu duyệt gắn hash |
| AI khai `human_approved > 0` | Từ chối; tách `reviewer_type=ai/human`, `review_status` |
| Lock thiếu tokenizer/prompt/schema hoặc protocol digest sai | Từ chối |

## 4. Kiểm thử và nghiệm thu

- `pytest`: **883 passed** (trước sửa 848; thêm 35 test hồi quy; không xóa/skip/hạ tiêu chuẩn test cũ; có cập nhật test baseline cũ để kiểm tra các reason code mới chi tiết hơn). Chạy lại sau thay đổi cuối cùng.
- `ruff check configs src api app tests`: **sạch**.
- `git diff --check`: sạch (chỉ cảnh báo LF/CRLF của Git trên Windows, không lỗi whitespace).
- `freeze_splits --before-training`: vẫn `PermissionError` ACL trên `data/eval/v1/split_manifest.json` (lỗi môi trường có từ trước). Kiểm tra tương đương chỉ bằng băm: `configs/split_manifest.sha256` khớp SHA-256 manifest `97e421…`; `data/eval/splits_d17` khớp manifest về kích thước/hash/số dòng (dev 120, blind 120, dev_adv 30, release_adv 30); không đọc nội dung Blind/Release.
- Script audit mới `outputs/remediation_round2_d24_d25/recheck_round2.py`: xác nhận A–F, phép năm 15/16, chặn các ca gắn điểm/protocol, V45/V47/V49/V55, router 116/113/116. Script audit gốc `outputs/audit_d24_d25/recheck.py` được giữ nguyên; ca `migrate_marks` cũ nay bị chặn trước khi ghi. `outputs/remediation_d24_d25/replay_remediation.py` vẫn chạy và phản ánh router mới; không sửa script audit gốc.
- Rà soát độc lập qua Antigravity (mô tả giả lập, không gửi dữ liệu Dev): `outputs/remediation_round2_d24_d25/independent/{claude_router_audit,gemini_binding_audit,independent_review_round2,gemini_legal_check}.txt`; các rủi ro còn lại (ca qua nửa đêm, phủ định phức tạp, thiếu span/hash con, câu trả lời thiếu ngữ cảnh cha) được ghi ở mục 6.

## 5. Tài nguyên, quota thực tế

- GPU local RTX 3050 Laptop: 5 dòng `D26R` ghi vào `logs/compute_budget.csv`, tổng **0,223983 giờ GPU**, `cu_used = 0`; gồm 2 lượt encode/rerank (một lượt thất bại sau khi encode/rerank do lỗi tham chiếu `e2e.SYSTEM` đã sửa, vẫn ghi thật vào sổ: 0,015511 giờ) và lượt encode/rerank/sinh lựa chọn thành công (0,208472 giờ; 42.719 token vào + 951 token ra cho 31 yêu cầu mới). Tổng `cu_used` toàn sổ vẫn 0,03. Chi tiết token: encode 4.454 token; rerank 416.953 token (chạy 2 lần cho lần prepare thành công/thất bại); selection 31 request mới.
- Colab: kiểm tra `colab usage` trước và sau: còn **199,73 CU**, usage rate 0,00/hr, active assignments 0 — **không sử dụng CU nào**. Kaggle CLI 2.2.5 hiện diện; không chạy job Kaggle nào. Không dùng dịch vụ model ngoài để sinh/chấm dữ liệu; không gửi secrets/dữ liệu Dev ra ngoài.
- Antigravity: gọi 4 lượt tư vấn/rà soát độc lập bằng mô tả giả lập (2 lượt trước tích hợp, 2 lượt sau tích hợp; Claude Sonnet 5.5 Medium, Gemini 4 Neon Medium); quota quan sát: Gemini tuần 72%→71%, 5 giờ 100%→99%; Claude/GPT tuần 71%→69%, 5 giờ 100%→95%. Không dùng Gemini Web/MCP; không tiêu CU.

## 6. Những việc chưa hoàn thành / rủi ro còn mở

- **Chưa có người duyệt độc lập**: 56/56 nhãn verifier vẫn `pending_human`; điểm R1–R4 do `deepseek_ai` chấm (AI, `human_approved=0`); R0 giữ điểm cũ đã xác minh hash. Không dùng các điểm này làm nhãn SFT hay tuyên bố kiểm định pháp lý.
- **Chưa chốt ngưỡng trên Dev**: không có nhãn claim-level trên Dev; ngưỡng NLI chỉ tham chiếu calibration giả lập.
- **Chất lượng nội dung R4 còn 26 câu trả lời có đoạn trích nhưng chưa đủ ý/ngữ cảnh** (đa số do trích điểm con/đoạn liên quan mà chưa có đoạn dẫn nhập hoặc điều khoản cha trong câu trả lời; một số do chọn đoạn chưa trả lời trực tiếp). Cần cải thiện render ngữ cảnh cha/điều kiện và người duyệt rà nội dung.
- **Router temporal còn 4 câu mơ hồ ngày** (nhiều ngày, ngày lễ 1/5, giai đoạn lịch sử) bị hỏi lại thay vì đoán; 3 câu retrieval còn chặn bởi `transition_requires_review` (2) và `reading_link_requires_review` (1).
- **L4 vẫn là MVP**; điều kiện/ngoại lệ ngoài đồ thị và ngữ cảnh cha/điểm con cần người rà; trường hợp ca qua nửa đêm và phủ định phức tạp chưa nằm trong phạm vi prototype.
- **ACL `data/eval/v1`**: `freeze_splits` chưa chạy chính thức do PermissionError; đã kiểm hash tương đương. Cần xử lý ACL trước khi chạy khóa chính thức.
- **Không mở Gate B, chưa D26, chưa fine-tune**, không xem Blind/Release, không sửa nhãn/split.

## 7. Đánh giá sẵn sàng cho Ngày 26

Sẵn sàng ở mức **chuẩn bị pilot có rà soát thủ công** và tiếp tục sửa lỗi chất lượng câu trả lời; **chưa sẵn sàng mở Gate B, chưa sẵn sàng tự động nhận nhãn SFT bằng verifier/calculator, chưa sẵn sàng công bố chất lượng pháp lý**. Điều kiện trước khi mở Gate B/C: (1) người duyệt độc lập 56 nhãn verifier/nhãn claim-level và chốt ngưỡng trên Dev; (2) cải thiện hiển thị ngữ cảnh cha/điều khoản để giảm 26 câu W; (3) xử lý ACL để chạy `freeze_splits`; (4) tiếp tục đo lại có khóa đầu ra và báo cáo trung thực false-support/false-rejection.

## 8. Hướng dẫn tái lập cho Codex

Các lệnh dưới đây ghi lại quy trình tại commit `e2f2541`. Với mã hiện tại, dùng [quy trình mới có bước review](remediation_d24_d25_round3.md).

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --tb=short
.\.venv\Scripts\ruff.exe check configs src api app tests
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase export
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase prepare
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase run
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase arms
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase grade
.\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase report
.\.venv\Scripts\python.exe -X utf8 -m src.utils.verifier_round2
.\.venv\Scripts\python.exe -X utf8 outputs\remediation_round2_d24_d25\recheck_round2.py
.\.venv\Scripts\python.exe -X utf8 outputs\audit_d24_d25\recheck.py
.\.venv\Scripts\python.exe -X utf8 outputs\remediation_d24_d25\replay_remediation.py
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
git diff --check
```

Lưu ý: `prepare` dùng GPU local và có thể tái sử dụng cache hợp lệ (54 yêu cầu) hoặc sinh mới 31 yêu cầu; không chạy lại GPU nếu không cần. Artifacts riêng tư nằm dưới `outputs/remediation_round2_d24_d25/` (không commit). Điểm R1–R4 cần `outputs/remediation_round2_d24_d25/grading/ai_marks.json`; nếu tạo lại điểm phải khóa đầu ra trước rồi mới tạo phiếu duyệt mới, không tái sử dụng phiếu cũ.
