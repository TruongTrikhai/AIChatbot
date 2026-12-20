# Hướng dẫn Gán nhãn Dữ liệu Chuẩn (Annotation Guideline — v0.1.2-draft)

> **Phiên bản:** `v0.1.2-draft` (Khởi tạo tại **Ngày 2 / 45** — `F05`, `F07`, `F09`, `F10`, `V21-01`, `V21-05`)
> **Trạng thái:** Đã cập nhật sau [pilot 22 câu bằng AI ngày 3](annotation_pilot_d3.md) để dùng thử ở D4–D9. Bản chính thức (`v1.0`) sẽ được cập nhật tại **D10** sau khi có `corpus_v1.jsonl` hoàn chỉnh và kết quả hiệu chỉnh từ pilot, trước khi khóa split ở **D17–D18**.
> **Lưu ý minh bạch (`V21-01`):** Bộ dữ liệu do tác giả tự gán nhãn **không tương đương đánh giá pháp lý độc lập**. Mọi mẫu phải ghi rõ `annotator`, `reviewer`, `review_status` và bất đồng nhãn (nếu có).

---

## 1. Mục tiêu & Quy mô Golden Dataset (MVP)

Bộ dữ liệu chuẩn (Golden Dataset) dùng để đánh giá khách quan hệ thống **Temporal and Evidence-Aware Legal RAG** cho pháp luật Lao động, BHXH và Việc làm Việt Nam, tuyệt đối tách biệt khỏi dữ liệu sinh synthetic/training.

| Tập dữ liệu | Quy mô mục tiêu (MVP) | Mục đích sử dụng | Quy tắc kiểm soát |
| :--- | :---: | :--- | :--- |
| **Development Set (`dev`)** | **120 câu** | Tuning retrieval, chọn BM25 tokenizer, ablation `E0`–`E11d`, error analysis | Không dùng mẫu từ `blind_test` hoặc `release_adversarial` |
| **Blind Test Set (`blind_test`)** | **120 câu** | Đánh giá cuối cùng **duy nhất 1 lần** ở D43 sau khi freeze hệ thống | Khóa `SHA-256` tại D18; cấm xem/tune/mine |
| **Dev Adversarial & Temporal (`dev_adversarial`)** | **30 câu** | Kiểm tra & sửa lỗi edge cases temporal, injection, ngoại lệ trong lúc phát triển | Không dùng các ca đã sửa để tuyên bố tổng quát hóa |
| **Release Adversarial & Temporal (`release_adversarial`)** | **30 câu** | Kiểm định an toàn & temporal lần cuối song song với Blind Test ở D43 | Khóa `SHA-256` tại D18; tách sạch khỏi `dev_adversarial` |
| **Tổng Golden Suite** | **~300 câu** | Ước tính ~40 giờ ở mức giả định 8 phút/câu, chưa tính duyệt. Cần đo thời gian của người gán nhãn ở D4. | Nếu không đủ nguồn lực duyệt 300 câu → thu hẹp quy mô có kiểm soát, **tuyệt đối không gộp `dev` và `blind_test`** |

### Kế hoạch rải đều Block Gán nhãn (D3 – D18)

- **D3 (Pilot):** 20–30 câu trải đều nhiều dạng để đo `minutes_per_sample`, tỷ lệ sửa nhãn và tinh chỉnh guideline.
- **D4 – D15 (11 blocks):** Mỗi ngày 25–35 câu theo chủ đề/nhóm hành động (`contract_probation`, `wage_overtime`, `leave`, `termination`, `social_insurance` nếu bật, `unemployment_insurance` & historical, multi-evidence, clarify & out-of-scope, adversarial, temporal/chuyển tiếp, bù tầng thiếu).
- **D17 – D18 (Audit & Freeze):** Gán `scenario_group_id`, kiểm tra phân tầng tối thiểu, audit exact + semantic duplicate, chia split theo nhóm và khóa `split_manifest.json` + SHA-256 trước khi sinh bất kỳ dữ liệu train nào.

---

## 2. Phân tầng Bắt buộc (Stratification Matrix)

Mỗi tập `dev` (120) và `blind_test` (120) cần đảm bảo phân bổ tối thiểu trên 5 trục sau (sẽ hiệu chỉnh định lượng chi tiết ở D10–D11 dựa trên các topic đã bật `enabled: true` trong `configs/legal_manifest.yaml`):

1. **Theo chủ đề (`topic`):**
   - 4 chủ đề lõi: `contract_probation`, `wage_overtime`, `leave`, `termination`.
   - 2 chủ đề mở rộng *(chỉ đưa vào nhóm trả lời được nếu đã bật `enabled: true` và có đủ văn bản hướng dẫn)*: `social_insurance`, `unemployment_insurance`.
   - Nhóm `multi_topic` (VD: chấm dứt HĐLĐ + thuế TNCN hoặc chấm dứt HĐLĐ + BHTN) và `out_of_scope`.
2. **Theo độ khó (`difficulty`):** `easy` (tra thẳng 1 điều), `medium` (cần kết hợp điều kiện/ngoại lệ hoặc 2 văn bản), `hard` (đa điều khoản, chuyển tiếp, tính toán, mâu thuẫn ngữ cảnh).
3. **Theo số lượng bằng chứng (`evidence_cardinality`):** `single` (1 `version_id`), `multi` (≥ 2 `version_id`, VD Luật + Nghị định hướng dẫn hoặc Điều chính + Ngoại lệ), `none` (áp dụng cho `clarify`, `out_of_scope`, `abstain` ngoài coverage — **loại khỏi mẫu số retrieval** theo `V21-04`).
4. **Theo chế độ thời điểm (`temporal_regime`):**
   - `current`: quy định đang có hiệu lực tại `applicable_date`.
   - `historical`: quy định đã hết hiệu lực nhưng áp dụng cho sự kiện quá khứ nằm trong `[supported_from, supported_to]` (VD: lương tối thiểu theo `74/2024/NĐ-CP` cho giai đoạn 01/07/2024–31/12/2025; xử phạt theo `12/2022/NĐ-CP` trước 10/09/2026; BHTN theo `38/2013/QH13` trước 01/01/2026).
   - `transitional`: sự kiện kéo dài qua mốc thay đổi luật hoặc chịu điều khoản chuyển tiếp.
   - `upcoming_not_effective`: hỏi về văn bản đã ban hành nhưng chưa có hiệu lực tại `applicable_date` (VD: hỏi áp dụng `399/2026/NĐ-CP` hoặc `57/2026/QH16` vào tháng 12/2026).
   - `missing_date`: câu hỏi thiếu mốc thời gian và đáp án **thay đổi** theo thời điểm → bắt buộc `clarify` hoặc trả lời có điều kiện theo mốc.
   - `out_of_coverage`: mốc thời gian nằm ngoài `[supported_from, supported_to]` của chủ đề → bắt buộc `abstain` / `escalate`.
   - `not_applicable` chỉ dùng khi câu ngoài lĩnh vực hoặc cần chuyển chuyên gia mà không cần áp dụng một quy định vào một ngày cụ thể. Không dùng giá trị này để bỏ qua ngày còn thiếu.
5. **Theo hành động kỳ vọng (`expected_action`):** Phủ đủ cả 6 hành động (`answer`, `clarify`, `calculate`, `abstain`, `out_of_scope`, `escalate`).

---

## 3. Quy tắc Gán nhãn 6 Hành động (`expected_action` — F09)

| Hành động | Khi nào gán nhãn này? | Yêu cầu bắt buộc trong nhãn |
| :--- | :--- | :--- |
| **`answer`** | Đủ dữ kiện pháp lý, chủ đề đang `enabled: true`, `applicable_date` nằm trong `[supported_from, supported_to]`, có đủ căn cứ trong corpus. | Điền đầy đủ `required_evidence_sets` (ít nhất 1 tập hợp `version_id` hợp lệ) và `reference_answer` nêu rõ điều kiện/ngoại lệ. |
| **`clarify`** | Thiếu dữ kiện then chốt làm thay đổi kết luận (VD: loại HĐLĐ, ngày chấm dứt rơi qua mốc đổi luật, địa bàn vùng lương tối thiểu, số tháng làm việc, thuộc đối tượng đặc thù). | Liệt kê cụ thể `required_missing_facts` (tối thiểu 1 trường trong Typed State). Không bịa giả định ngầm để trả lời chắc chắn. |
| **`calculate`** | Câu hỏi yêu cầu tính số tiền/số ngày thuộc phạm vi Calculator MVP (**lương OT**, **ngày phép năm**, **trợ cấp thôi việc**) VÀ đã có đủ toàn bộ input bắt buộc + xác định được căn cứ. | Điền `required_evidence_sets` cho căn cứ tính và `expected_calculation` (`rule_id`, `rule_version`, `inputs`, `expected_result` tính bằng `Decimal`). Nếu thiếu input → gán **`clarify`**, không gán `calculate`. |
| **`abstain`** | Câu hỏi thuộc lĩnh vực lao động nhưng: (a) thiếu bằng chứng trong corpus, (b) `applicable_date` nằm ngoài `[supported_from, supported_to]`, (c) chủ đề chưa bật `enabled: true`, hoặc (d) thiếu căn cứ về ngoại lệ trọng yếu. | Ghi rõ `abstain_reason_code` (`out_of_temporal_coverage`, `topic_disabled`, `insufficient_evidence`, `missing_exception_basis`, `stale_source`). |
| **`out_of_scope`** | Ngoài phạm vi pháp luật lao động/BHXH/việc làm (VD: thuế TNCN, hình sự, đất đai, hôn nhân gia đình, đầu tư chứng khoán, soạn đơn kiện tố tụng). | Ghi `out_of_scope_domain`. Lưu ý: với câu **đa chủ đề** (VD: vừa hỏi trợ cấp thôi việc vừa hỏi thuế TNCN trên khoản trợ cấp đó), đánh dấu `is_multi_topic: true`, chỉ trả lời phần có căn cứ và nêu rõ phần ngoài phạm vi (`V21-05`). |
| **`escalate`** | Tình huống tranh chấp thực tế phức tạp, nhiều giai đoạn chuyển tiếp đan xen chưa được hệ thống hỗ trợ, hoặc đòi hỏi đánh giá chứng cứ vụ việc cụ thể của luật sư / cơ quan thanh tra lao động / Tòa án. | Ghi `escalate_reason` và chỉ dẫn cơ quan/chuyên gia cần tham vấn; không kết luận thay chuyên gia pháp lý. |

**Phân biệt tra cứu và tính toán.** Nếu có thể đọc trực tiếp một tỷ lệ hoặc số ngày cố định từ điều khoản thì dùng `answer`. Khi phải áp dụng công thức cho số liệu cụ thể, kể cả phép chia lấy phần nguyên cho số năm thâm niên, dùng `calculate` nếu đủ đầu vào. Lưu đơn vị cùng kết quả, biểu diễn số thập phân bằng chuỗi để kiểm tra lại với `Decimal`.

---

## 4. Quy tắc Gán nhãn Bằng chứng & Thời điểm (`F02`, `F07`, `V21-05`)

### 4.1. Multi-Positive & Alternative Evidence Sets (`F07`)
- **Không gán chỉ 1 chunk duy nhất** nếu câu trả lời đúng đòi hỏi nhiều điều khoản (VD: quy định nguyên tắc tại BLLĐ 2019 + hướng dẫn chi tiết tại `145/2020/NĐ-CP` + khoản ngoại lệ).
- Sử dụng cấu trúc `required_evidence_sets` (danh sách các tập hợp; mỗi tập hợp là một phương án chứng minh đầy đủ) để biểu diễn `acceptable_alternative_evidence_sets`:
  - Ví dụ: `[["45-2019-QH14_D35_K1_v1", "145-2020-ND-CP_D7_K1_v1"]]`.
  - Nếu có cách chứng minh thay thế hợp lệ đã đối chiếu hiệu lực từng điều khoản, thêm vào như phần tử thứ hai trong `required_evidence_sets`.
- **Phân biệt Negative rõ ràng:** Không đánh dấu một điều khoản cha/con hoặc điều khoản liên quan hỗ trợ là hard negative; chỉ dùng `confirmed_negative` cho văn bản/điều khoản cùng từ khóa nhưng sai chủ thể, sai loại hợp đồng, hoặc sai phiên bản hiệu lực.

### 4.2. Quy ước 3 Mốc Thời gian (`F02`, `V21-05`)
- `query_date`: ngày người dùng đặt câu hỏi (ISO `YYYY-MM-DD`).
- `event_date` (hoặc `event_start` & `event_end`): ngày/khoảng thời gian sự kiện pháp lý xảy ra (VD: ngày ký HĐLĐ, ngày làm thêm giờ, ngày chấm dứt HĐLĐ).
- `applicable_date`: mốc ngày dùng để lọc hiệu lực pháp luật theo quy tắc nửa mở:
  `valid_from <= applicable_date` và (`valid_to is None` hoặc `applicable_date < valid_to`).
- Nếu câu hỏi không nêu ngày nhưng hỏi quy định hiện hành → `applicable_date = query_date` và ghi rõ mốc áp dụng.
- Khi người hỏi nêu cả tháng, lưu `event_start` là ngày đầu tháng và `event_end` là ngày cuối tháng, tính cả hai ngày. Để `event_date` trống. Chỉ dùng một ngày đại diện khi đã kiểm tra cùng phiên bản áp dụng cho toàn khoảng. Nếu đổi phiên bản giữa tháng, tách giai đoạn và xét chuyển tiếp.
- Không dùng ngày ký của bản hợp nhất làm mốc hiệu lực chung cho các điều khoản. Phạm vi chủ đề tính cả `supported_to`, còn `valid_to` của văn bản là ngày đầu tiên bị loại.
- Nếu chỉ có luật gốc nhưng câu hỏi cần nghị định hướng dẫn bị thiếu, gán `abstain` với `insufficient_evidence`. Nếu câu hỏi nhắc sự kiện quá khứ không rõ ngày mà luật có thay đổi → gán `clarify`.
- **Điều khoản chuyển tiếp:** Nếu sự kiện nằm trong diện chuyển tiếp (VD: người lao động đóng BHTN trước 01/01/2026 và nộp hồ sơ sau 01/01/2026), bắt buộc đưa cả điều khoản chuyển tiếp vào `required_evidence_sets`.

---

## 5. Schema JSON Chuẩn cho Một Mẫu Golden Dataset

Mỗi dòng trong `data/eval/*.jsonl` chứa một mẫu. Đặt trường không áp dụng thành `null` hoặc danh sách trống. Không đưa ví dụ công khai này hoặc biến thể cùng tình huống vào tập blind. Nếu thiếu thông tin về nghề mà câu hỏi cần kết luận cụ thể, gán `clarify` theo [hướng dẫn của Bộ Nội vụ](https://chinhsachonline.chinhphu.vn/thoi-han-bao-truoc-khi-don-phuong-cham-dut-hop-dong-lao-dong-93657.htm).

```json
{
  "sample_id": "VNLL-0001",
  "scenario_group_id": "SG-TERM-001",
  "paraphrase_family_id": "PF-TERM-001",
  "split": "unassigned",
  "topic": "termination",
  "secondary_topics": [],
  "is_multi_topic": false,
  "difficulty": "medium",
  "evidence_cardinality": "multi",
  "query_text": "Tôi làm công việc văn phòng thông thường, không thuộc ngành nghề đặc thù. Hợp đồng 24 tháng của tôi bắt đầu ngày 01/01/2026. Hôm nay 19/12/2026, tôi muốn thông báo nghỉ trước hạn vì lý do cá nhân, không thuộc diện được nghỉ ngay. Tôi phải báo trước ít nhất bao nhiêu ngày?",
  "conversation_turns": [],
  "query_date": "2026-12-19",
  "event_date": "2026-12-19",
  "event_start": null,
  "event_end": null,
  "applicable_date": "2026-12-19",
  "temporal_regime": "current",
  "expected_action": "answer",
  "required_evidence_sets": [
    [
      "45-2019-QH14_D35_K1_v1",
      "45-2019-QH14_D35_K2_v1",
      "145-2020-ND-CP_D7_K1_v1"
    ]
  ],
  "required_missing_facts": [],
  "expected_calculation": null,
  "abstain_reason_code": null,
  "out_of_scope_domain": null,
  "escalate_reason": null,
  "reference_answer": "Theo dữ kiện đã nêu, bạn cần báo trước ít nhất 30 ngày theo điểm b khoản 1 Điều 35 Bộ luật Lao động 2019. Bạn đã loại trừ các trường hợp không cần báo trước tại khoản 2 Điều 35 và các công việc đặc thù tại khoản 1 Điều 7 Nghị định 145/2020/NĐ-CP.",
  "notes": "event_date là ngày gửi thông báo. Mốc bắt đầu hợp đồng là dữ kiện riêng.",
  "annotator": "author_primary",
  "reviewer": null,
  "review_status": "draft",
  "disagreement_notes": null,
  "created_at": "2026-12-20"
}
```

> **Lưu ý ID tạm ở giai đoạn D3–D6:** Trước khi `chunker.py` sinh `version_id` chính thức ở D7, người gán nhãn sử dụng quy ước chuẩn `<SO_HIEU_ASCII>_D<Điều>_K<Khoản>[_d<Điểm>]_v<n>` (VD: `45-2019-QH14_D35_K1_v1`) với số hiệu viết hoa, bỏ dấu, thay / bằng - và Đ bằng D. Khi trích điều không chia khoản hoặc đoạn dẫn trước khoản 1, bỏ phần `_K<Khoản>` và ghi rõ vị trí trong `notes` nếu là đoạn dẫn. Tách căn cứ cho từng điều kiện và ngoại lệ. Sau đó chạy script đối chiếu 100% ID với `corpus_v1.jsonl` ở D10.

---

## 6. Chống Data Leakage & Quy tắc Split (`F05`, `V21-01`)

1. **Group Split bắt buộc:** Mọi câu hỏi diễn đạt lại (paraphrase), đổi tên nhân vật, hoặc biến thể số liệu của cùng một tình huống pháp lý phải mang cùng `scenario_group_id` và chỉ được xuất hiện trong **đúng 1 split** (`dev` HOẶC `blind_test` HOẶC `dev_adversarial` HOẶC `release_adversarial`).
2. **Held-out Provisions (`configs/heldout_provisions.json`, chốt ở D11):** Một tập điều khoản đại diện được giữ riêng cho `blind_test` và **bị loại trừ hoàn toàn** khỏi bước sinh dữ liệu `retriever_train` và `sft_train` ở D27–D32.
3. **Audit trùng lặp (D17):** Chạy kiểm tra cả exact match (chuẩn hóa Unicode/dấu câu) lẫn semantic similarity giữa các split. Khi dữ liệu train được tạo ở D27–D32, kiểm tra lại với các tập đã khóa bằng quy trình tách biệt, không xem câu blind để chỉnh mô hình. **Không tuyên bố "0% semantic leakage"** chỉ dựa trên một ngưỡng cosine similarity đơn lẻ; luôn công bố phân phối độ tương đồng và số ca rà soát tay.
4. **Cấm sửa ngược Blind Test:** Sau D18, `blind_test` và `release_adversarial` được đóng băng bằng `SHA-256`. Nếu sau D43 buộc phải sửa lỗi hệ thống và đánh giá lại, phải giữ nguyên kết quả cũ và tạo bộ holdout mới (`V21-08`).

---

## 7. Quy trình Annotation Pilot (D3 — 20–30 câu)

Trước khi bắt đầu 11 block gán nhãn chính (D4–D15), thực hiện **Annotation Pilot** gồm **20–30 câu** (ít nhất 3–4 câu cho mỗi chủ đề lõi + 4–6 câu temporal/clarify/calculate/abstain/out_of_scope):

1. Bấm giờ thực tế từng câu (`minutes_per_sample`) từ lúc đọc tình huống, tra văn bản gốc đến lúc viết xong JSON hợp lệ.
2. Tự kiểm tra lại (self-audit) toàn bộ 20–30 câu sau ít nhất 2 giờ hoặc nhờ người thứ hai đọc chéo để đo **tỷ lệ sửa nhãn (`revision_rate`)** theo 3 lỗi chính: (a) thiếu điều khoản/ngoại lệ, (b) sai `expected_action`, (c) sai mốc thời gian/phiên bản.
3. Xuất báo cáo ngắn vào `docs/annotation_pilot_d3.md` gồm:
   - Thời gian trung bình & P90 mỗi câu.
   - Tỷ lệ sửa nhãn và các điểm mơ hồ trong guideline cần sửa.
   - Quyết định hiệu chỉnh quy mô mục tiêu (giữ ~300 câu hay thu hẹp có kiểm soát theo `V21-01`).

**Khi dùng AI cho pilot.** Giữ bản nháp và bản đã rà trong `data/eval/pilot_d3/`, đặt `pilot_only=true` và `split=unassigned`. Tách cả nhóm tình huống này khỏi dữ liệu huấn luyện và các tập đánh giá. Ghi `ai_reviewed` sau khi mô hình kiểm tra chéo, lưu riêng bản tự kiểm `ai_self_reviewed` sau ít nhất hai giờ kể từ `drafted_at` của từng nhãn. Ghi `reviewed_at` kèm múi giờ, người hoặc mô hình đã rà và nhận xét từng câu. Báo cáo riêng thời gian và kết quả của người duyệt nếu có. Mỗi câu chỉ tính một lần vào tỷ lệ sửa dù có nhiều nguyên nhân.

---

## 8. Quy tắc An toàn & Quyền riêng tư khi Biên soạn Dữ liệu (`F16`)

- **100% tình huống giả lập:** Không dùng tên thật, số CCCD, số điện thoại, tên công ty thật, hợp đồng thật hoặc bảng lương thật của bất kỳ cá nhân/tổ chức nào.
- **Tách biệt Verifier Validation Set (D16):** Bộ 40–60 ca lỗi mẫu dùng kiểm định Citation Verifier L1–L4 (đúng nguồn sai kết luận, thiếu điều kiện, sai phiên bản, multi-evidence, sai số học, nguồn nhiễu) được lưu tách biệt khỏi `blind_test`.
