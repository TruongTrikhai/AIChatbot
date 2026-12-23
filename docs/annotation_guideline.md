# Hướng dẫn gán nhãn dữ liệu chuẩn v1.0

> **Áp dụng sau Ngày 33.5.** Theo [kế hoạch v2.2](ai_review_plan.md), Codex rà từng nhãn nghiên cứu theo mục 5.1, lưu quyết định AI riêng và giữ `human_approved=false`. Nhãn Silver có thể dùng cho nghiên cứu mà không cần phiếu người thật. Không sửa bộ đánh giá đã khóa. Mục 7 ghi quy trình pilot Ngày 3.

> **Bản chính thức ngày 20/12/2026 (D10)** áp dụng cho [corpus v1](corpus_d10.md) và các nhãn trước vòng khóa tập đánh giá. Sau [pilot 22 câu](annotation_pilot_d3.md), ba thay đổi chính là tách phép tính khỏi tra cứu, kiểm tra đến cấp điểm và ghi đúng khoảng sự kiện. Phiên bản này quy định cách gán nhãn. Các nhãn vẫn cần duyệt riêng.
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
| **Tổng Golden Suite** | **~300 câu** | Ước tính ~40 giờ ở mức giả định 8 phút/câu, chưa tính duyệt. Chưa có số đo của người gán nhãn. | Nếu không đủ nguồn lực duyệt 300 câu → thu hẹp quy mô có kiểm soát, **tuyệt đối không gộp `dev` và `blind_test`** |

### Kế hoạch rải đều Block Gán nhãn (D3 – D18)

- **D3 (Pilot):** 20–30 câu trải đều nhiều dạng để đo `minutes_per_sample`, tỷ lệ sửa nhãn và tinh chỉnh guideline.
- **D4 – D15 (11 blocks):** Mỗi ngày 25–35 câu theo chủ đề/nhóm hành động (`contract_probation`, `wage_overtime`, `leave`, `termination`, `social_insurance` nếu bật, `unemployment_insurance` & historical, multi-evidence, clarify & out-of-scope, adversarial, temporal/chuyển tiếp, bù tầng thiếu).
- **D17 – D18 (Audit & Freeze):** Gán `scenario_group_id`, kiểm tra phân tầng tối thiểu, audit exact + semantic duplicate, chia split theo nhóm và khóa `split_manifest.json` + SHA-256 trước khi sinh bất kỳ dữ liệu train nào.

---

## 2. Phân tầng Bắt buộc (Stratification Matrix)

Mỗi tập `dev` (120) và `blind_test` (120) cần đảm bảo phân bổ tối thiểu trên 5 trục sau theo [mức tối thiểu đã chốt ở D11](../configs/heldout_provisions.json). Dùng nhóm `standard` cho từng tập 120 và `adversarial` cho từng tập 30. Trên mỗi trục, mỗi mẫu chỉ được tính một lần. Các mức dưới đây mô tả cách xếp nhóm:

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
   - `missing_date`: câu hỏi thiếu mốc thời gian và đáp án **thay đổi** theo thời điểm → chọn `clarify` và để `applicable_date` trống đến khi xác định được phiên bản. Nếu đã biết phiên bản và chỉ thiếu số ngày hoặc số tháng để tính, giữ chế độ thời gian của phiên bản đó.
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
  - Với `[[A,B],[C,D]]`, cần cả A và B hoặc cả C và D. A và D không tạo thành phương án đủ. Kiểm tra từng phương án độc lập, bỏ bản lặp và tập lớn chứa trọn một tập nhỏ đã đủ. Khi có phương án riêng lẻ và phương án nhiều căn cứ, ghi `single` theo phương án ngắn nhất và giữ cả hai để chấm.
  - Nếu có cách chứng minh thay thế hợp lệ đã đối chiếu hiệu lực từng điều khoản, thêm vào như phần tử thứ hai trong `required_evidence_sets`.
- **Phân biệt Negative rõ ràng:** Không đánh dấu một điều khoản cha/con hoặc điều khoản liên quan hỗ trợ là hard negative; chỉ dùng `confirmed_negative` cho văn bản/điều khoản cùng từ khóa nhưng sai chủ thể, sai loại hợp đồng, hoặc sai phiên bản hiệu lực.

**Chọn cấp trích dẫn.** Đọc `verbatim_text` của từng `version_id`. Một khoản có thể chỉ chứa câu dẫn. Nếu quy tắc nằm ở điểm, chọn chính điểm đó và thêm câu dẫn khi cần xác định chủ thể hoặc điều kiện. Ghép các mảnh cùng phiên bản theo `start`, không tính số mảnh thành số căn cứ. Không dùng tiêu đề trong `embedding_text` để chứng minh kết luận.

**Căn cứ bổ trợ.** Ghi vào `supporting_version_ids` các nguồn giúp hiểu ngữ cảnh nhưng bỏ đi vẫn chứng minh đủ kết luận. Không tính các ID này vào `evidence_cardinality` hay thay cho căn cứ bắt buộc. Nếu bỏ một ID làm thay đổi kết luận, chuyển nó sang nhóm bắt buộc sau khi duyệt lại. Mỗi ID chỉ giữ một vai trò trong cùng một mẫu. Với các hành động ngoài `answer` và `calculate`, dùng hai danh sách trống và `none`.

### 4.2. Quy ước 3 Mốc Thời gian (`F02`, `V21-05`)
- `query_date`: ngày người dùng đặt câu hỏi (ISO `YYYY-MM-DD`).
- `event_date` (hoặc `event_start` & `event_end`): ngày/khoảng thời gian sự kiện pháp lý xảy ra (VD: ngày ký HĐLĐ, ngày làm thêm giờ, ngày chấm dứt HĐLĐ).
- `applicable_date`: mốc ngày dùng để lọc hiệu lực pháp luật theo quy tắc nửa mở:
  `valid_from <= applicable_date` và (`valid_to is None` hoặc `applicable_date < valid_to`).
- Nếu câu hỏi không nêu ngày nhưng hỏi quy định hiện hành → `applicable_date = query_date` và ghi rõ mốc áp dụng.
- Khi người hỏi nêu cả tháng, lưu `event_start` là ngày đầu tháng và `event_end` là ngày cuối tháng, tính cả hai ngày. Để `event_date` trống. Chỉ dùng một ngày đại diện khi đã kiểm tra cùng phiên bản áp dụng cho toàn khoảng. Nếu đổi phiên bản giữa tháng, tách giai đoạn và xét chuyển tiếp.
- Không dùng ngày ký của bản hợp nhất làm mốc hiệu lực chung cho các điều khoản. Phạm vi chủ đề tính cả `supported_to`, còn `valid_to` của văn bản là ngày đầu tiên bị loại.
- Nếu chỉ có luật gốc nhưng câu hỏi cần nghị định hướng dẫn bị thiếu, gán `abstain` với `insufficient_evidence`. Nếu câu hỏi nhắc sự kiện quá khứ không rõ ngày mà luật có thay đổi → gán `clarify`.
- **Chuyển tiếp.** Nếu đã biết hồ sơ bắt đầu trước mốc thay đổi và câu hỏi xoay quanh tình trạng xử lý tại mốc đó, gán `transitional`. Nếu chưa biết kết quả giải quyết tại mốc, hỏi lại (`clarify`). Khi trả lời, đưa điều khoản chuyển tiếp vào từng phương án cần nó. Ghi các mốc và tình trạng hồ sơ trong `notes`. Nếu mỗi giai đoạn cần phiên bản riêng, tách thành các mẫu cùng nhóm hoặc chuyển chuyên gia khi không thể tách. Không chọn một ngày đại diện để bỏ qua thay đổi.
- Hiệu lực cấp văn bản chỉ là bộ lọc đầu tiên. Đọc điều khoản sửa đổi, quy định riêng về hiệu lực và ngoại lệ trước khi kết luận. Cờ `requires_interpretation` yêu cầu đọc lại. Cạnh `located` chỉ giúp tìm nguồn, không đủ để gán căn cứ.

---

## 5. Schema JSON Chuẩn cho Một Mẫu Golden Dataset

Ví dụ minh họa cách tách câu dẫn và [điểm b khoản 1 Điều 35](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=14). Mỗi dòng trong `data/eval/*.jsonl` chứa một mẫu. Đặt trường không áp dụng thành `null` hoặc danh sách trống. Không đưa ví dụ công khai này hoặc biến thể cùng tình huống vào tập blind. Nếu thiếu thông tin về nghề mà câu hỏi cần kết luận cụ thể, gán `clarify` theo [hướng dẫn của Bộ Nội vụ](https://chinhsachonline.chinhphu.vn/thoi-han-bao-truoc-khi-don-phuong-cham-dut-hop-dong-lao-dong-93657.htm).

```json
{
  "sample_id": "EXAMPLE-TERM-001",
  "scenario_group_id": "SG-TERM-001",
  "paraphrase_family_id": "PF-TERM-001",
  "split": "unassigned",
  "pilot_only": false,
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
      "45-2019-QH14_D35_K1_db_v1"
    ]
  ],
  "supporting_version_ids": ["45-2019-QH14_D35_K2_v1", "45-2019-QH14_D35_K1_dd_v1"],
  "human_approved": false,
  "required_missing_facts": [],
  "expected_calculation": null,
  "abstain_reason_code": null,
  "out_of_scope_domain": null,
  "escalate_reason": null,
  "reference_answer": "Theo dữ kiện đã nêu, bạn cần báo trước ít nhất 30 ngày theo điểm b khoản 1 Điều 35 Bộ luật Lao động 2019. Câu hỏi đã loại trừ công việc đặc thù và trường hợp được nghỉ ngay.",
  "notes": "event_date là ngày gửi thông báo. Mốc bắt đầu hợp đồng là dữ kiện riêng.",
  "annotator": "author_primary",
  "reviewer": null,
  "review_status": "draft",
  "disagreement_notes": null,
  "created_at": "2026-12-20"
}
```

### 5.1. Kiểm tra trước khi nhận một nhãn

1. Ghi nguồn gốc, nhóm tình huống và họ diễn đạt ngay khi tạo. Đặt `split=unassigned`, `review_status=draft`, `human_approved=false`. Lưu nháp gốc. Ví dụ công khai, pilot và các biến thể cùng tình huống phải nằm ngoài cả bốn tập chấm và tập train.
2. Đọc lại câu hỏi mà chưa xem đáp án. Kiểm tra phạm vi, ngày, ngoại lệ, hành động và từng kết luận. Nếu thiếu dữ kiện mà người hỏi có thể bổ sung, chọn `clarify`. Nếu thiếu nguồn đã kiểm chứng dù có đủ dữ kiện, chọn `abstain`. Nếu phải đánh giá chứng cứ cụ thể, chọn `escalate`.
3. Tra trực tiếp ID trong `corpus_v1.jsonl`, kiểm tra hiệu lực ở cả hai đầu khoảng và mọi mốc đổi phiên bản bên trong. Kiểm tra mọi nhóm thay thế. Không suy ra ID từ số điều hay tự thêm hậu tố phiên bản. Ghi chú rõ điều kiện, ngoại lệ và cách làm tròn nếu có.
4. Đối chiếu độc lập với nháp. Lưu mã băm nháp, người hoặc mô hình rà, nhận xét, thay đổi và kết quả rà lại trong nhật ký. Chỉ ghi `ai_reviewed` khi đã giải quyết mọi cờ kiểm tra của lượt AI. Nếu sửa sau rà, giữ nguyên lịch sử và ghi rõ trường nào được ai sửa. Bất đồng chưa giải quyết phải cách ly khỏi tập khóa. Chỉ người duyệt có danh tính và biên bản xác nhận mới được đặt `human_approved=true`.
5. Trước khi khóa, đếm theo năm trục và theo nhóm tình huống. Báo riêng số nhãn được người duyệt, số chỉ do AI rà, số bị loại và lý do. Kiểm tra ID thành công không chứng minh điều khoản đủ để trả lời.

---

## 6. Chống Data Leakage & Quy tắc Split (`F05`, `V21-01`)

1. **Group Split bắt buộc:** Mọi câu hỏi diễn đạt lại (paraphrase), đổi tên nhân vật, hoặc biến thể số liệu của cùng một tình huống pháp lý phải mang cùng `scenario_group_id` và chỉ được xuất hiện trong **đúng 1 split** (`dev` HOẶC `blind_test` HOẶC `dev_adversarial` HOẶC `release_adversarial`).
2. **Điều khoản giữ riêng.** [Danh sách D11](../configs/heldout_provisions.json) bao gồm toàn bộ khoản, điểm, phiên bản và mảnh con của 15 điều. Loại các điều này khỏi nguồn huấn luyện, kể cả mẫu âm. Khi một phương án hoặc căn cứ bổ trợ chạm danh sách, chỉ xếp cả nhóm tình huống và họ diễn đạt vào `blind_test`. Giữ toàn bộ nguồn trong chỉ mục truy xuất. Xem [cách kiểm tra](local_d11.md).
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
