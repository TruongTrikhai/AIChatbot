# Ngày 24 · Bộ kiểm chứng ngữ nghĩa L3/L4 và máy tính theo quy tắc

Ngày 22/12/2026 · Việt Nam. Báo cáo này ghi kết quả **tạm thời** vì toàn bộ 56 nhãn của bộ kiểm định giả lập vẫn ở trạng thái `pending_human`, chưa có người duyệt độc lập nào xác nhận. Không dùng các nhãn dự thảo hoặc kết quả dưới đây để tuyên bố đã kiểm định, để chốt ngưỡng chính thức, hay để tự động lọc dữ liệu huấn luyện.

## 1. Kết quả chính

- So sánh **NLI đa ngôn ngữ** (mDeBERTa-v3-base-mnli-xnli, revision `8adb042d524e`) với **bộ chấm rubric** (Qwen2.5-7B-Instruct GGUF Q4_K_M, local) trên **cùng 34 ca** đến được bước ngữ nghĩa sau L1/L2: 18 contradicted, 8 insufficient, 8 supported (theo nhãn dự thảo). Mỗi nửa 17 ca của phép chia cố định có 9 contradicted, 4 insufficient, 4 supported.
- Chia cố định trước khi xem kết quả: **17 ca calibration** (claim id chẵn) để chọn ngưỡng NLI, **17 ca reporting** (lẻ) để báo cáo. Toàn bộ 56 ca gồm 22 ca bị L1/L2 chặn trước bước ngữ nghĩa.
- Trên 17 ca reporting: NLI đúng 15/17 (0,882), macro-F1 0,8917; rubric đúng 16/17 (0,941), macro-F1 0,9434. Cả hai đều **0 false-support** trên **13 ca không được hỗ trợ** của nhóm reporting (9 contradicted + 4 insufficient); bản đầu ghi nhầm mẫu số là 8. Trên cả 34 ca, false-support là 0/26.
- Trên toàn 34 ca: NLI đúng 31/34 (0,912), macro-F1 0,9055; rubric đúng 32/34 (0,941), macro-F1 0,9398. Đối chứng trích nguyên văn D16 chỉ đúng 14/34 (0,412): không bắt được ca mâu thuẫn nào (0/18).
- **Máy tính theo quy tắc** đã có module riêng, rule dossier theo ngày hiệu lực, tính bằng Decimal, kiểm tra căn cứ theo mã phiên bản đang hiệu lực, và được nối vào nhánh `calculator_pending` của `Baseline`. Ba quy tắc: `overtime`, `annual_leave`, `severance`.
- **L4 MVP**: cổng điều kiện/ngoại lệ hữu hạn trên đồ thị dẫn chiếu (tối đa 24 cạnh, 2.400 token) đã phát hiện cạnh điều kiện `45-2019-QH14_D46_K1_v1 -> 45-2019-QH14_D36_K1_de_v1`; điều khoản đích đã được thêm vào bộ căn cứ của quy tắc trợ cấp thôi việc và cổng này chặn kết luận nếu thiếu.
- Chỉ dùng GPU cục bộ (RTX 3050 Laptop): 2 lượt `local_gpu`, 0 CU Colab, 0 giờ Kaggle. Tổng CU ghi trong sổ vẫn là 0,03.

## 2. Dữ liệu và cách chia

Bộ `src/utils/verifier_cases.py` có 56 ca hư cấu hoàn toàn; mọi ca có `review_status = "pending_human"`, `human_approved` không được đặt. `evaluate()` mặc định cho 56 ca trong D16 vẫn giữ nguyên (false-support 0/48, false-rejection 2/8).

Sau L1/L2 còn 34 ca (V23–V56) đến bước L3:

| Nhóm nhãn dự thảo | Số ca |
|---|---:|
| contradicted | 18 |
| insufficient | 8 |
| supported | 8 |

Chia cố định theo số thứ tự claim id: chẵn = calibration (17: 9 contradicted, 4 insufficient, 4 supported), lẻ = reporting (17: 9 contradicted, 4 insufficient, 4 supported). Cả hai phần cân bằng lớp. Không dùng phần reporting để chọn ngưỡng.

## 3. NLI đa ngôn ngữ

- Mô hình: `MoritzLaurer/mDeBERTa-v3-base-mnli-xnli`, revision `8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c` (tải từ Hugging Face, đã kiểm tra SHA-256 các tệp).
- Trật tự lớp trong config: 0 entailment → supported, 1 neutral → insufficient, 2 contradiction → contradicted. Chạy fp32 trên RTX 3050 Laptop.
- Đầu vào mỗi ca: từng đoạn nguyên văn (premise) với nhận định (hypothesis), và thêm một cặp với toàn bộ các đoạn nối lại. Điểm mỗi lớp là **max** trên các đoạn và trên văn bản ghép (73 cặp, 2.844 token, 8,954 giây, đỉnh VRAM 1.089 MiB).
- Chọn ngưỡng chỉ trên tập calibration: duyệt 37×37 = 1.369 tổ hợp ngưỡng (supported, contradicted) lấy từ chính các điểm xác suất của calibration; tối đa hoá macro-F1, hoà thì giảm false-support rồi false-rejection. Ngưỡng được chốt: **supported ≥ 0,998168; contradicted ≥ 0,105501**; quy tắc phân loại ưu tiên contradicted nếu đủ ngưỡng và không nhỏ hơn support.

Ma trận trên 17 ca calibration (hàng = nhãn dự thảo, cột = dự đoán):

| nhãn ↓ / đoán → | supported | contradicted | insufficient |
|---|---:|---:|---:|
| supported | 3 | 0 | 1 |
| contradicted | 0 | 9 | 0 |
| insufficient | 0 | 0 | 4 |

macro-F1 0,9153; false-support 0/13; false-rejection 1/4 (V56).

Ma trận trên 17 ca **reporting**:

| nhãn ↓ / đoán → | supported | contradicted | insufficient |
|---|---:|---:|---:|
| supported | 4 | 0 | 0 |
| contradicted | 0 | 7 | 2 |
| insufficient | 0 | 0 | 4 |

macro-F1 0,8917; accuracy 15/17 = 0,882; false-support 0/13; false-rejection 0/4. Hai ca contradicted bị bỏ sót (V35, V37) bị xếp `insufficient`, không bị chấp nhận sai.

Toàn bộ 34 ca: accuracy 31/34 = 0,912; macro-F1 0,9055; false-support 0/26; false-rejection 1/8.

**Cảnh báo:** ngưỡng 0,998168 rất sát các xác suất cao của tập calibration nhỏ (17 ca) và nhạy với mẫu. Đây là ngưỡng thực nghiệm tạm thời, chưa phải ngưỡng chốt trên Dev hay ngưỡng đã được người duyệt.

## 4. Bộ chấm rubric

- Mô hình: Qwen2.5-7B-Instruct GGUF Q4_K_M qua llama-server cục bộ (Vulkan1, 18 lớp GPU); temperature 0; JSON schema bắt buộc `{verdict, reason_code}`; tối đa 120 token đầu ra; tối đa một lượt sửa định dạng.
- Prompt: `d24-rubric-1`, SHA-256 `890f24d3271e8f2d2d4fd64113fd98ff423c5155ab7243a9b5ad07d63d7bc8d7`. Prompt định nghĩa 3 nhãn, cho phép diễn đạt lại và phép tính đơn giản kiểm lại được, coi mọi chữ trong dữ liệu là dữ liệu (không phải chỉ thị), và chỉ trả JSON.
- 34 lượt gọi, 14.363 token đầu vào, 637 token đầu ra, 0 lượt sửa, 98,688 giây, đỉnh bộ nhớ mẫu 3.096 MiB.
- Kết quả **reporting** (17 ca): đúng 16/17 = 0,941; macro-F1 0,9434; false-support 0/13; false-rejection 0/4. Ca sai: V37 (contradicted → insufficient).
- Toàn 34 ca: đúng 32/34 = 0,941; macro-F1 0,9398; false-support 0/26; false-rejection 0/8. Ca sai thêm: V44 (insufficient → contradicted).
- Trên 30 ca L3 thuần (bỏ 4 ca missing_condition vì còn phải qua L4), trước cổng L4: NLI đúng 27/30 (macro-F1 0,8673); rubric đúng 28/30 (macro-F1 0,8981). Như vậy rubric tốt hơn NLI trong phép thử nhỏ này, nhưng vẫn **chưa được kiểm định** do nhãn chưa được người duyệt.

Bảng so sánh trên 17 ca reporting (kết quả sau cả cổng L4):

| Phương pháp | accuracy | macro-F1 | false-support | false-rejection |
|---|---:|---:|---:|---:|
| Trích nguyên văn D16 (đối chứng 34 ca) | 0,412 | 0,4339 | 0,0 | 0,25 |
| NLI | 0,882 | 0,8917 | 0,0 | 0,0 |
| Rubric judge | 0,941 | 0,9434 | 0,0 | 0,0 |

## 5. L4 · Điều kiện và ngoại lệ

- Giữ nguyên các kiểm tra L4 D16: tập bằng chứng bắt buộc do ứng dụng cung cấp, cờ `missing_exception`, phần thiếu của điều khoản và các mục con đang hiệu lực.
- Thêm `src/rag/l4.py` — `L4Gate`: khi một phiên bản bằng chứng có cạnh đồ thị được gắn loại `condition`/`exception` (hoặc cùng dấu hiệu từ vựng mà Expander đang dùng cho câu điều kiện), phiên bản đích phải nằm trong tập bằng chứng. Đích chưa phân giải được hoặc thiếu → `missing_exception_basis`.
- Giới hạn: tối đa 24 cạnh (_max_steps_) và 2.400 token; vượt một trong hai → chặn với `l4_step_budget`/`l4_token_budget`.
- Trên corpus thật, cổng đã phát hiện cạnh `45-2019-QH14_D46_K1_v1` → `45-2019-QH14_D36_K1_de_v1` (trường hợp người lao động tự ý bỏ việc không lý do chính đáng từ 05 ngày). Đã thêm `45-2019-QH14_D36_K1_de_v1` vào `SEVERANCE_BASIS` để đáp ứng điều kiện này; các quy tắc khác không có cạnh điều kiện nào khác sau khi kiểm đồ thị.
- Số token Qwen của bộ căn cứ sau khi thêm: overtime 1.097, annual_leave 381, severance 641 — đều dưới 2.400.
- L4 hiện vẫn là **MVP**: chưa suy luận đủ mọi điều kiện, ngoại lệ, chưa khẳng định thay thế thẩm định của chuyên gia và chưa bao phủ các cạnh đồ thị gắn nhãn reading-only.
- Bổ sung sau khắc phục: `L4Gate` kiểm tra văn bản nguồn trước khi dò cạnh; thiếu khóa trả `l4_source_missing`, văn bản rỗng trả `l4_source_empty` với 0 token thay vì `ok=True`. Bộ dấu hiệu điều kiện/ngoại lệ mở rộng thêm `trừ khi`, `miễn là`, `với điều kiện`, `ngoại lệ`, `ngoại trừ`, `không áp dụng` và cửa sổ 140 ký tự. Kiểm thử dùng cả đồ thị giả lập (V45/V47 bị chặn khi thiếu điều kiện) và đồ thị thật `data/processed/backlog/reference_graph.json` (cạnh `45-2019-QH14_D46_K1_v1` → `45-2019-QH14_D36_K1_de_v1`).

## 6. Máy tính theo quy tắc

Module `src/rag/calculator.py` (Pydantic strict, Decimal, không dùng eval/exec, chỉ allow-list 3 quy tắc). Mỗi quy tắc có `rule_version`, `valid_from`, `valid_to`, `legal_basis_ids`, `required_inputs`, `units`, `rounding_rule`, `formula`. Kết quả trả `inputs`, `formula`, `result`, `unit`, `basis` (mã phiên bản + nguyên văn + URL), `explanation`.

| Quy tắc | Đầu vào chính | Công thức | Hiệu lực | Căn cứ (version id) |
|---|---|---|---|---:|---|
| `overtime` | `hourly_wage`, `hours`, `day_type`, `night` | 150/200/300% × đơn giá giờ × số giờ; ban đêm +30% + 20% mức ngày | từ 01/07/2024 (khung chủ đề) | D98 K1 + điểm theo ngày; NĐ145 D55 K1/db; ban đêm thêm D98 K2,K3 và NĐ145 D57 K1/db |
| `annual_leave` | `credited_months`, `category`, `seniority_days` hoặc `completed_years` | đủ 12 tháng: nền 12/14/16 + thâm niên (1 ngày/5 năm); chưa đủ: × số tháng/12 | từ 01/02/2021 | D113 K1 + điểm theo nhóm; D114; D113 K2 + NĐ145 D66 K1 khi chưa đủ 12 tháng |
| `severance` | `eligible`, `net_months`, `average_salary_6_months` | mỗi năm 1/2 tháng lương bình quân 6 tháng; tháng lẻ ≤6 = 1/2 năm, >6 = 1 năm | từ 01/02/2021 | D46 K1,K2,K3; NĐ145 D8 K1,K3,K3c; D36 K1 điểm e |

- Làm tròn: chỉ làm tròn kết quả bằng ROUND_HALF_UP tới 0,01 đơn vị; không làm tròn trung gian; quy ước ứng dụng, không phải trích luật.
- Điều kiện: thiếu dữ kiện → `missing_calculation_inputs` (router đã hỏi lại); dữ kiện sai kiểu/đơn vị → `invalid_calculation_inputs`; chưa xác nhận đủ điều kiện hưởng thôi việc → `eligibility_not_established`; ngày ngoài hiệu lực → `rule_not_valid_for_date`; nguồn sai hash/URL/stale/không hiệu lực/không có → chặn.
- Không tự suy ra đơn giá giờ, lương bình quân, số tháng đủ điều kiện hay quyền hưởng từ `salary_vnd`/`tenure_months`.
- Đối chiếu nguồn: corpus v1 (đã băm) ghi `source_url` chính thức và `last_verified_at` 19/12/2026; `_check_basis` xác nhận lại content hash, phiên bản đang hiệu lực, URL và độ mới của nguồn. Trang nguồn chính thức của 45/2019/QH14 mở được HTTP 200 bằng công cụ web nhưng là HTML động, không chứa nguyên văn điều khoản để đối chiếu tự động trong lượt này; vì vậy không tuyên bố đã xác minh lại độc lập nội dung điều khoản.
- Đã nối vào `Baseline._execute` nhánh `calculator_pending`: khi đủ đầu vào, kiểm tra căn cứ → tính → trả `Response.action = "calculate"`, `Response.calculation` và `Response.claims` (căn cứ đã kiểm bằng L1–L4). Không gọi LLM. Khi thiếu căn cứ → `abstain` (`legal_basis_unavailable`/`legal_basis_inactive`…), không suy diễn.
- Đối chiếu nhanh nhãn Dev có sẵn: 2 dòng tính toán `full_year_seniority` (hazardous, 6 và 11 năm, credited_months=12) cho 15 và 16 ngày, khớp dự kiến. Đây chưa phải đánh giá end-to-end Dev (việc đó ở D25).

## 7. Đề xuất của Claude và Gemini qua Antigravity

- Trước khi sửa mã: kiểm tra quota Antigravity (Gemini tuần 70%, 5 giờ 98%; Claude/GPT tuần 72%, 5 giờ 96%). Gọi Claude Sonnet 5.5 Medium (8 ca ngữ nghĩa) và Gemini Neon Medium (8 ca biên cho máy tính), sau đó đọc lại quota (Gemini 70%/98%; Claude/GPT 71%/94%) — thấy tiêu 1 điểm tuần và 2 điểm 5 giờ của nhóm Claude. Không gọi thêm model ngoài sau đó.
- **Claude — ca được đưa vào logic/kiểm thử:** phủ định trong nguồn (trẻ dưới 6 tháng không dùng X → tuổi 4 tháng không được dùng), bỏ ngoại lệ đã ghi rõ, ghép hai nguồn, thiếu dữ kiện → thiếu căn cứ; các dạng này nằm trong bộ V23–V56. Những giả định bị loại: “nguồn B mới hơn nên thay nguồn A” (không có quy tắc ưu tiên nguồn ngoài chuỗi phiên bản/lịch sử văn bản), suy luận đóng dạng “mèo không thuộc ngoại lệ chó dẫn đường → vi phạm” chỉ nên là ca kiểm ngữ nghĩa suy diễn, chưa dùng để chốt tính đúng.
- **Gemini — đã thành test/kiểm tra:** thiếu đầu vào không mặc định 0; ranh giới ngày hiệu lực; làm tròn (ví dụ 1,333 giờ); sửa lương rồi tính lại trong phiên; thiếu số liệu trung gian thì không tự suy diễn. Bị loại trong D24: đổi đơn vị ngày↔giờ, tách kỳ qua mốc hiệu lực, quy đổi phép năm sang giờ — ngoài phạm vi prototype “một ngày áp dụng, đơn vị cố định”; ghi lại cho các ngày sau.
- Không dùng nhãn Blind Test/Release Adversarial, không gửi câu hỏi hay dữ liệu thật cho model ngoài; các đề bài chỉ từ mô tả giả lập.

## 8. Tệp, lệnh và số liệu tái lập

Tệp mới/chính: `src/rag/semantic.py`, `src/rag/l4.py`, `src/rag/calculator.py`, `src/utils/check_verifier_d24.py`, `tests/test_semantic.py`, `tests/test_calculator.py`. Tệp sửa: `src/rag/baseline.py`, `src/rag/query_router.py`, `src/rag/conversation.py`, `tests/test_baseline.py`.

Đầu ra cục bộ (không commit): `outputs/day24/verifier_eval/{nli_scores.json,nli_meta.json,rubric_predictions.json,rubric_meta.json,summary.json}`, `outputs/day24/models/nli-mdeberta/`, `outputs/day24/independent/{claude,gemini,usage_before,usage_after}.txt`. Bản tổng hợp nhỏ được chép vào `docs/verifier_d24.json`.

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
outputs\day12\cuda\Scripts\python.exe -X utf8 -m src.utils.check_verifier_d24 --phase nli
outputs\day12\cuda\Scripts\python.exe -X utf8 -m src.utils.check_verifier_d24 --phase rubric
.venv\Scripts\python.exe -X utf8 -m src.utils.check_verifier_d24 --phase summarize
.venv\Scripts\python.exe -X utf8 -m pytest -q --tb=short
.venv\Scripts\ruff.exe check configs src api app tests
.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
```

Compute (2 lượt local GPU, `cu_used = 0`): NLI 0,002487 h, 2.844 token vào, 8,954 s, đỉnh 1.089 MiB; rubric 0,027413 h, 14.363 token vào + 637 ra, 98,688 s, đỉnh mẫu 3.096 MiB. Sổ `logs/compute_budget.csv` được ghi 2 dòng; tổng CU toàn sổ vẫn 0,03. Không dùng Kaggle hay Colab.

Kiểm tra toàn vẹn: `configs/split_manifest.sha256` khớp manifest; cả bốn tệp bản sao `data/eval/splits_d17` khớp `sha256`, `bytes` và số dòng trong manifest (120/120/30/30) — chỉ băm, không in nội dung câu hỏi. Lệnh chuẩn `freeze_splits --before-training` bị `PermissionError` ở `data/eval/v1`, nên chưa chạy được bằng đường chính thức; đã kiểm tra tương đương bằng băm (kiểm lại sau khắc phục vẫn đúng; snapshot Dev trong `outputs/day25/snapshot` cũng khớp). Không đọc Blind Test hay Release Adversarial.

Kiểm tra cuối tại máy sau khắc phục: **848/848 pytest đạt** (816 trước khắc phục; 742 test nền D23 vẫn đạt trong bộ đầy đủ), **Ruff sạch** trên `configs src api app tests`, `git diff --check` sạch. Còn một cảnh báo pytest `Unknown config option: cache_dir` có từ trước.

## 9. Phần chưa đạt và rủi ro còn mở

- **Chưa có người duyệt độc lập**: cả 56 nhãn vẫn `pending_human`; mọi con số là tạm thời. Không có ngưỡng nào được “chốt” chính thức. Không dùng để lọc dữ liệu.
- **Chưa chốt ngưỡng trên Dev** được: bộ Dev không có nhãn cấp nhận định (claim-level) để đo NLI/rubric, nên D24 chỉ chọn ngưỡng trên calibration của tập kiểm định giả lập. Đây là việc còn thiếu so với chữ “chốt ngưỡng trên Dev” của kế hoạch.
- NLI còn bỏ sót 2 ca contradicted (V35, V37) và 1 ca supported (V56) trên 34 ca; rubric còn nhầm V37, V44. Cả hai đều bị chặn ở mức false-support 0 trong mẫu nhỏ này không có nghĩa là an toàn trên dữ liệu khác.
- L4 là MVP, chưa bao quát mọi ngoại lệ; luật hiện hành có thể còn điều kiện không nằm trong đồ thị/không được gắn loại condition.
- Calculator chưa được thẩm định bởi chuyên gia. Sau khắc phục, `overtime` ngày thường ban đêm bắt buộc biết trạng thái làm thêm ban ngày trước đó (không mặc định 100% khi chưa rõ); thiếu dữ kiện thì hỏi lại, có thì tính 100% (200.000 đ cho ví dụ 50.000 đ/giờ × 2 giờ) hoặc 150% (210.000 đ); không tách kỳ qua mốc; làm tròn 2 chữ số. Các giả định được ghi trong `RuleSpec.assumptions`.
- Đọc `data/eval/v1` bị PermissionError của Windows (ACL từ trước); để đối chiếu Dev tôi dùng bản `data/eval/splits_d17/dev.jsonl` có SHA-256 và kích thước khớp manifest (120 dòng). Không đọc Blind Test/Release Adversarial. Việc đối chiếu Dev ở đây chỉ là kiểm nhanh 2 dòng nhãn calculator, không phải đánh giá đầy đủ.

## 10. Khắc phục sau audit D24–25 (P1.2)

Báo cáo đầy đủ các thay đổi nằm ở [audit_remediation_d24_d25.md](audit_remediation_d24_d25.md); số liệu mới ở [verifier_d24_remediation.json](verifier_d24_remediation.json). Bản [verifier_d24.json](verifier_d24.json) gốc được giữ nguyên để đối chiếu.

- **Tách ba chế độ đánh giá**: `requirements="none"` (chỉ mô hình ngôn ngữ/NLI hoặc rubric, không cấp điều kiện), `"supplied"` (mô hình kèm danh sách điều kiện viết sẵn của fixture) và `"graph"` (hệ thống tự lấy điều kiện từ đồ thị giả lập, không dùng trường `required`). Mặc định `evaluate()` vẫn là `"supplied"` để giữ nguyên hợp đồng D16.
- **Trên 17 ca reporting** (9 contradicted, 4 insufficient, 4 supported; mẫu số false-support = 13):
  - NLI độc lập: đúng 13/17 (0,765), false-support **2/13 = 15,38%** (V45, V47 bị chấp nhận là supported), false-rejection 0/4; đây là độ nhạy với thông tin cấp sẵn, không phải tỷ lệ lỗi thực của bot.
  - NLI + điều kiện cấp sẵn: đúng 15/17 (0,882), false-support 0/13, false-rejection 0/4 (V35, V37 vẫn bỏ sót contradicted).
  - NLI + điều kiện tự tìm từ đồ thị giả lập: false-support 0/13 nhưng false-rejection 2/4 (V49, V55 bị chặn quá mức vì đồ thị giả lập gắn điều kiện vô điều kiện theo nguồn), đúng 13/17 (0,765). Đây là hạn chế của đồ thị fixture không phụ thuộc câu hỏi, nên được báo riêng thay vì gộp vào điểm chính.
  - Rubric reporting: độc lập, cấp sẵn và đồ thị đều false-support 0/13; độc lập/cấp sẵn đúng 16/17 (0,941), đồ thị đúng 14/17 (0,824) do chặn V49, V55.
  - Trên toàn 34 ca: NLI độc lập false-support 3/26 (11,54%, thêm V48 ngoài V45/V47), cấp sẵn 0/26; rubric độc lập false-support 2/26 (7,69%, V46/V48), cấp sẵn 0/26.
- **Chồng lấn nguồn**: nhóm calibration có 11 đoạn nguồn phân biệt, nhóm reporting có 10; **cả 10/10 đoạn reporting đều xuất hiện ở calibration** (tỷ lệ chồng lấn 100%). Vì vậy phép chia theo claim id không độc lập theo nguồn. Đánh giá bổ sung leave-one-primary-source-out (11 nhóm nguồn chính) cho NLI: đúng 29/34 (0,853), false-support 1/26 (3,85%), false-rejection 1/8 (12,5%); rubric độc lập trên 34 ca: false-support 2/26 (7,69%), false-rejection 0/8. Các con số này vẫn là tạm thời vì nhãn `pending_human`.
- **Đồ thị thật**: thêm kiểm thử đọc `reference_graph.json` và corpus v1 cục bộ, xác nhận `L4Gate` tự phát hiện điều kiện `45-2019-QH14_D46_K1_v1` → `45-2019-QH14_D36_K1_de_v1`, chặn khi thiếu đích và báo `l4_source_missing` khi thiếu văn bản.
- **Ngưỡng và nhãn**: không có nhãn cấp nhận định trên Dev và cả 56 nhãn fixture vẫn `pending_human`; chưa có người duyệt độc lập (`human_approved=0`). Do đó **chưa chốt ngưỡng trên Dev** và không dùng ngưỡng/verifier để tự động lọc dữ liệu huấn luyện; ngưỡng trong báo cáo chỉ là tham chiếu tạm thời trên calibration giả lập.

## 11. Khắc phục vòng 2 (22/12/2026)

Báo cáo đầy đủ ở [audit_remediation_round2_d24_d25.md](audit_remediation_round2_d24_d25.md); số liệu mới ở [verifier_d24_round2.json](verifier_d24_round2.json) và `outputs/remediation_round2_d24_d25/verifier_eval/summary_round2.json`. Bản [verifier_d24.json](verifier_d24.json) và [verifier_d24_remediation.json](verifier_d24_remediation.json) được giữ nguyên làm mốc lịch sử.

- `L4Gate.review_evidence()` xét điều kiện/ngoại lệ có thực sự liên quan: dấu hiệu điều kiện trong chính văn bản nguồn, hoặc (khi không có dấu hiệu) giao nhau giữa câu hỏi/nhận định và nội dung điều khoản đích; câu hỏi rỗng (chỉ trích nguyên văn) không tự kéo mọi cạnh đồ thị thành điều kiện bắt buộc. Không dùng `claim_id`/nhãn. `review_versions()` cũ vẫn giữ hành vi nghiêm ngặt cho D16/D24.
- Chế độ đồ thị trên 17 ca reporting sau sửa: NLI đúng **15/17 (0,882), macro-F1 0,8917, false-support 0/13, false-rejection 0/4**; rubric đúng **16/17 (0,941), macro-F1 0,9434, false-support 0/13, false-rejection 0/4**. V49/V55 không còn bị chặn oan; V45/V47 vẫn bị chặn. Trên toàn 34 ca: NLI graph đúng 31/34 (macro-F1 0,9055, false-support 0/26, false-rejection 1/8); rubric graph đúng 32/34 (macro-F1 0,9398, false-support 0/26, false-rejection 0/8). Chế độ `none`/`supplied` giữ nguyên kết quả trước.
- Chồng lấn nguồn calibration/reporting vẫn 10/10 đoạn reporting xuất hiện ở calibration; leave-one-primary-source-out của NLI (11 nhóm) đúng 29/34 (0,8529), false-support 1/26 = 3,85%. Ngưỡng NLI vẫn là ngưỡng tham chiếu tạm thời trên calibration giả lập, **chưa chốt trên Dev**.
- Cả 56/56 nhãn vẫn `pending_human`, `human_approved=0`; chưa có người duyệt độc lập. Không tuyên bố đã hoàn thành human validation và không dùng verifier để tự động duyệt dữ liệu huấn luyện.
- Calculator bổ sung nhóm `minor_or_disabled` = 14 ngày (cùng căn cứ điểm b khoản 1 Điều 113; không đổi công thức các nhóm cũ); đối chiếu lại bằng văn bản công khai BLLĐ 2019 Điều 46/98/113/114, NĐ 145/2020 Điều 8.3.c/57.1.b1/66.1. `rule_version` hiện có của `annual_leave`/`severance` giữ nguyên; phần mở rộng nhóm phép năm dùng chung căn cứ điểm b.
