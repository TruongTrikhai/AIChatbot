# Kiến trúc & Chiến lược Dữ liệu v2.1: Temporal and Evidence-Aware Legal RAG

> **Tên dự án đề xuất:** *Temporal and Evidence-Aware Retrieval-Augmented Generation for Vietnamese Labor Law Question Answering*  
> **Phiên bản tài liệu:** v2.1 (19/12/2026 — Đã tích hợp đầy đủ `F01`–`F17` và bản vá `V21-01`–`V21-08`)  
> **Thư mục làm việc:** `D:\Chatbot`  
> **Ràng buộc:** 45 ngày mục tiêu | Kaggle Free (`T4 x2`) + Google Colab (`200 Compute Units`) | Open-Source (`Qwen/Qwen2.5-7B-Instruct`, `BAAI/bge-m3`, `BAAI/bge-reranker-v2-m3`, `BM25`, `Qdrant`, `FastAPI`, `Gradio`)

> [!IMPORTANT]
> **Định vị cốt lõi:** Hệ thống là **Temporal and Evidence-Aware Legal RAG** — trả lời đúng căn cứ pháp luật, đúng thời điểm hiệu lực, đủ bằng chứng liên kết (luật + nghị định + ngoại lệ), biết hỏi bổ sung khi thiếu dữ kiện và biết **ngừng kết luận (abstain)** khi bằng chứng không đủ.
>
> **Cảnh báo phạm vi pháp lý:** Nếu không có chuyên gia pháp lý thẩm định độc lập, hệ thống là **prototype nghiên cứu / hỗ trợ tra cứu thông tin**, không phải dịch vụ tư vấn pháp luật được chứng nhận.

---

## 1. Kiến trúc hệ thống v2.1 (F02, F03, F04, F09, F10, F11, F16, V21-03, V21-06)

```mermaid
flowchart TD
    subgraph Offline["1. Offline Knowledge Pipeline (Versioned & Atomic)"]
        A["Official Legal Sources<br/>(vbpl.vn, vanban.chinhphu.vn)"] --> B["Scheduled Check (GitHub Actions)<br/>Crawl, Raw Snapshot & Provision Diff"]
        B --> C["Human Legal Review Gate &<br/>Provision Version Resolution"]
        C --> D["Legal-Aware Parser<br/>(verbatim_text tách biệt breadcrumb)"]
        D --> E["Chunking (UUIDv5: version_id+chunk_id)<br/>& Dynamic Reference Graph (JSON/SQLite)"]
        E --> F[("Atomic Versioned Stores:<br/>Doc Store + Qdrant Dense + BM25 + Graph + Calc Rules")]
    end

    subgraph Online["2. Online Inference Pipeline (FastAPI Backend + Gradio UI)"]
        Q["User Query &<br/>Typed Conversation State"] --> R["Query Router:<br/>Intent & Missing Facts Detection"]
        R -->|Thiếu dữ kiện| CL["Clarification<br/>(Hỏi bổ sung / Trả lời có điều kiện)"]
        R -->|Ngoài phạm vi / Coverage| OOS["Out-of-Scope / Abstain"]
        R -->|Đủ dữ kiện| T["Original + Rewritten Query,<br/>Exact Legal Lookup & Temporal Resolution"]
        T --> H["Pre-Filtered Hybrid Retrieval<br/>(Temporal Filter -> Dense BGE-M3 + VN BM25 + RRF)"]
        F --> H
        H --> RR["Cross-Encoder Reranker<br/>(BGE-Reranker-v2-m3) &<br/>Budgeted Dynamic Expansion"]
        RR --> L["Grounded LLM (Qwen2.5-7B-Instruct)<br/>+ Validated Calculator Tool Calling"]
        L --> V["Claim-Level Citation Verifier<br/>(L1 ID -> L2 Version -> L3 Support -> L4 Exceptions)"]
        V --> S{"Safety Gate"}
        S -->|Supported| AN["Render from Verified Claims + Verbatim Sources<br/>+ Applicable Date + Stale-Source / Scope Disclaimer"]
        S -->|Repairable (max 1x)| L
        S -->|Missing Facts| CL
        S -->|Insufficient Evidence| AB["Abstain / Escalate"]
    end
```

*Ghi chú hạ tầng MVP:* **Chưa cần Graph Database riêng** (như Neo4j). Reference graph được lưu bằng JSON/SQLite + adjacency lookup; chỉ nâng cấp hạ tầng nếu thực nghiệm chứng minh cần thiết.

---

## 2. Nguồn pháp luật & Quản lý phạm vi lịch sử (F01, V21-05)

### 2.1. Danh mục văn bản cần kiểm chứng tại ngày Ingestion

> [!WARNING]
> Các mốc văn bản bên dưới cần được **đối chiếu trực tiếp lại trên nguồn chính thống** (`https://vbpl.vn/` và `https://vanban.chinhphu.vn/`) tại ngày ingestion để xác nhận bản gốc, văn bản hợp nhất, phụ lục, văn bản sửa đổi/bổ sung mới nhất và điều khoản chuyển tiếp trước khi index.

| Nhóm văn bản | Văn bản hiện hành (cần đối chiếu gốc) | Mốc hiệu lực dự kiến | Văn bản lịch sử giữ lại cho Temporal Queries |
| :--- | :--- | :---: | :--- |
| Bộ luật gốc | **Bộ luật Lao động 2019** (`45/2019/QH14`) & văn bản sửa đổi/hợp nhất (nếu có) | `01/01/2021` | Lưu điều khoản bị sửa đổi theo `version_id` |
| Hướng dẫn quan hệ LĐ | **Nghị định `145/2020/NĐ-CP`** & các NĐ sửa đổi liên quan | `01/02/2021` | Lưu phiên bản trước sửa đổi nếu có |
| Xử phạt hành chính | **Nghị định `12/2022/NĐ-CP`** & các NĐ sửa đổi liên quan | `17/01/2022` | Lưu phiên bản trước sửa đổi nếu có |
| Lương tối thiểu vùng | **Nghị định `293/2025/NĐ-CP`** *(thay thế NĐ 74/2024)* | `01/01/2026` | **Nghị định `74/2024/NĐ-CP`** (`01/07/2024` – `31/12/2025`) |
| Bảo hiểm xã hội | **Luật Bảo hiểm xã hội 2024** (`41/2024/QH15`) & NĐ hướng dẫn | `01/07/2025` | Luật BHXH 2014 (`58/2014/QH13`) *(chỉ bật nếu khai báo coverage trước 07/2025)* |
| Việc làm & BHTN | **Luật Việc làm 2025** (`74/2025/QH15`) *(thay thế 38/2013/QH13)* | `01/01/2026` | **Luật Việc làm 2013** (`38/2013/QH13`, đến hết `31/12/2025`) |
| An toàn, VSLĐ | **Luật ATVSLĐ 2015** (`84/2015/QH13`) & NĐ hướng dẫn trọng yếu | `01/07/2016` | Theo phiên bản sửa đổi |
| Lao động nước ngoài *(P2 — Tùy chọn)* | **Nghị định `219/2025/NĐ-CP`** *(thay thế 152/2020 & 70/2023)* | `07/08/2025` | `152/2020/NĐ-CP`, `70/2023/NĐ-CP` |

### 2.2. Quản lý phạm vi theo Chủ đề & Khoảng thời gian hỗ trợ (Topic & Historical Coverage — F01, V21-05)

- Thay chỉ tiêu cứng *"7/7 văn bản"* bằng **`100% required documents in approved manifest`**.
- Chia phạm vi thành 6 chủ đề nghiệp vụ; **mỗi chủ đề khai báo rõ `enabled`, `supported_from`, `supported_to` (hoặc danh sách khoảng coverage)** trong `configs/legal_manifest.yaml`:
  1. `contract_probation` (Hợp đồng & thử việc — ưu tiên lõi)
  2. `wage_overtime` (Tiền lương, lương tối thiểu, làm thêm giờ — ưu tiên lõi)
  3. `leave` (Nghỉ phép năm, nghỉ lễ, nghỉ việc riêng — ưu tiên lõi)
  4. `termination` (Đơn phương chấm dứt, kỷ luật, sa thải, trợ cấp — ưu tiên lõi)
  5. `social_insurance` (BHXH 2024 — chỉ bật khi đã xác minh đủ văn bản hướng dẫn)
  6. `unemployment_insurance` (Luật Việc làm 2025/2013 & BHTN — chỉ bật khi đủ nguồn)
- **Xử lý ngoài coverage & câu đa chủ đề (V21-05):**
  - Nếu câu hỏi rơi vào khoảng thời gian nằm ngoài `[supported_from, supported_to]` của chủ đề → bắt buộc `abstain` / `escalate` và giải thích giới hạn dữ liệu lịch sử.
  - Với câu hỏi **đa chủ đề** (VD: vừa hỏi chấm dứt HĐLĐ vừa hỏi thuế TNCN hoặc chủ đề chưa bật) → chỉ trả lời phần có đủ căn cứ và nêu rõ phần chưa hỗ trợ; không dùng phần trả lời hợp lệ để suy ra toàn bộ tình huống hợp lệ.

---

## 3. Xử lý dữ liệu, Temporal Schema & Pipeline cập nhật (F02, F03, F04, V21-05, V21-08)

### 3.1. Legal-Aware Parsing & Tách nguyên văn (F03)

- **Tách biệt nguyên văn và chuỗi embedding:**
  - `verbatim_text`: Giữ **100% nguyên văn pháp luật** (dùng để hiển thị trích dẫn và kiểm chứng Claim Verifier). Không trộn breadcrumb nhân tạo vào phần trích dẫn nguyên văn.
  - `embedding_text`: Ghép Breadcrumb Header (`[Văn bản | Chương | Mục | Điều | Hiệu lực]`) + `verbatim_text` chỉ dùng cho bước tạo embedding/indexing.
- **Xử lý trường hợp biên:** Điều bổ sung (`Điều 35a`), đoạn dẫn nhập trước Khoản 1, đa dạng kiểu numbering, bảng biểu (bảng lương tối thiểu vùng, phụ lục), điều khoản chuyển tiếp.
- **Kiểm định chất lượng Parser (Structural Validation):** Test trên **golden fixtures**; kiểm tra số lượng Điều, thứ tự liên tục, điều thiếu/trùng, phân cấp `Chương -> Mục -> Điều -> Khoản -> Điểm`, bảo toàn bảng biểu và khả năng tái dựng văn bản (completeness report).

### 3.2. Temporal Legal Schema cấp Điều khoản & Uniqueness của Point ID (F02, V21-05)

Tách rõ **`provision_id`** (ổn định), **`version_id`** (phiên bản hiệu lực) và **`chunk_id`** (ổn định theo từng mảnh nếu 1 phiên bản điều khoản bị tách thành nhiều chunk):

```json
{
  "qdrant_point_id": "uuid5(NAMESPACE, version_id + ':' + chunk_id)",
  "provision_id": "45-2019-QH14_D35_K1",
  "version_id": "45-2019-QH14_D35_K1_v1",
  "chunk_id": "45-2019-QH14_D35_K1_v1_c01",
  "doc_number": "45/2019/QH14",
  "doc_title": "Bộ luật Lao động 2019",
  "topic_tags": ["termination"],
  "hierarchy_path": ["Chương III", "Mục 3", "Điều 35", "Khoản 1"],
  "verbatim_text": "1. Người lao động có quyền đơn phương chấm dứt...",
  "embedding_text": "[Bộ luật Lao động 2019 | Điều 35 | Hiệu lực từ 2021-01-01]\n1. Người lao động...",
  "valid_from": "2021-01-01",
  "valid_to": null,
  "amended_by": [],
  "replaces": null,
  "supersedes": null,
  "transitional_rules": [],
  "source_url": null,
  "last_verified_at": null,
  "content_hash": null
}
```

> [!CAUTION]
> **Sửa lỗi ghi đè Point ID (V21-05):** Nếu một `version_id` dài sinh ra nhiều chunk, **bắt buộc sinh `qdrant_point_id` bằng `UUIDv5(version_id + ":" + chunk_id)`** (không dùng mình `version_id`) để các chunk con không ghi đè lẫn nhau. Ngoài ra, tách biệt `last_verified_at` thực tế khỏi `valid_from` (chỉ điền ngày xác minh sau khi thực sự đối chiếu nguồn chính thức).

### 3.3. Xử lý Mốc thời gian, Sự kiện kéo dài & Quy định chuyển tiếp (F02, V21-05)

- Tách biệt 3 mốc: `event_date` (hoặc khoảng `event_start` → `event_end` khi sự kiện kéo dài qua nhiều giai đoạn hiệu lực), `query_date` và `applicable_date` (hoặc danh sách khoảng áp dụng).
- **Quy ước ngày hiệu lực (`valid_to` loại trừ, dùng kiểu `date` rõ ràng):**
  ```python
  valid_from <= applicable_date and (valid_to is None or applicable_date < valid_to)
  ```
- **Xử lý edge cases (V21-05):**
  - Văn bản đã ban hành nhưng chưa có hiệu lực (`applicable_date < valid_from`).
  - Sự kiện kéo dài qua nhiều phiên bản luật (VD: ký hợp đồng năm 2024, nghỉ việc năm 2026) → MVP có thể trả lời tách theo từng giai đoạn nếu đủ căn cứ, hoặc `abstain` / `escalate` với trường hợp nhiều giai đoạn chưa hỗ trợ thay vì đoán.
  - Thiếu mốc ngày có ảnh hưởng đáp án → `clarify` hoặc trả lời có điều kiện kèm mốc hiệu lực.
  - Quy định chuyển tiếp: luôn giữ nguồn chuyển tiếp liên quan kể cả khi bộ lọc ngày thông thường loại văn bản cũ.

### 3.4. Dynamic Reference Graph & Budgeted Expansion (F03, V21-05)

- Lưu quan hệ tham chiếu trong JSON/SQLite với `source_version_id`, `target_provision_id`, `reference_type` (`internal_clause`, `cross_document`, `implementing_guideline`, `exception`, `definition`, `transitional`), `resolve_status` (`resolved` | `unresolved` | `ambiguous`).
- **Dynamic Target Version Resolution (V21-05):** Reference graph trỏ tới `target_provision_id` và **resolve `target_version_id` động theo `applicable_date` + quy tắc chuyển tiếp tại thời điểm truy vấn** (không hardcode một `target_version_id` cố định cho mọi query).
- **Adaptive Expansion theo Token Budget:** Mặc định 1-hop, có `visited` set chống vòng lặp; ưu tiên: `(1) Ngoại lệ & Điều kiện` → `(2) Quy định chuyển tiếp` → `(3) Định nghĩa` → `(4) Văn bản hướng dẫn` → `(5) Điều cha/con`.

### 3.5. Cập nhật Pháp luật định kỳ, Atomic Promotion & Stale-Source Policy (F04, V21-08)

```mermaid
flowchart TD
    A["Weekly Scheduled Job<br/>(GitHub Actions + manual trigger)"] --> B["Crawl & Raw Snapshot<br/>(retry, rate-limit, manual fallback)"]
    B --> C["Provision-Level Diff<br/>(content_hash cấp Điều/Khoản)"]
    C --> D["Human Review Queue<br/>(Không tự quyết định hiệu lực)"]
    D -->|Approved| E["Incremental Staging Build<br/>(Dense + BM25 + Doc Store + Graph + Calc Rules)"]
    E --> F{"Regression Suite Pass?"}
    F -->|Yes| G["Atomic Promotion +<br/>Cache Invalidation"]
    F -->|No| H["Keep Previous Version &<br/>Atomic Rollback / Alert"]
```

- **Atomic Promotion & Consistent Rollback (V21-08):** Khi promote phiên bản mới hoặc rollback, đồng bộ nhất quán toàn bộ 5 kho: `Qdrant Dense`, `BM25 Index`, `Doc Store`, `Reference Graph` và `Calculator Rules`, kèm xóa cache liên quan.
- **Stale-Source Policy (V21-08):** Luôn hiển thị `last_verified_at` cho người dùng; nếu nguồn quá hạn xác minh hoặc không truy cập được để đối chiếu, hệ thống hạ mức khẳng định hoặc `abstain` với các câu hỏi phụ thuộc quy định mới/biến động (như lương tối thiểu).

---

## 4. Chiến lược Chia tập Dữ liệu, Teacher Selection & Chất lượng SFT (F05, F07, F08, V21-01, V21-02)

### 4.1. Golden Dataset khả thi & Chống Data Leakage (F05, V21-01)

- **Nguyên tắc phân bổ thời gian (V21-01):** Không dồn biên soạn nhãn vào 2 ngày cuối giai đoạn.
  - Soạn **Annotation Guideline sơ bộ ngay D2–D3**, hoàn thiện sau corpus pilot (trước sinh dữ liệu train).
  - Chạy **Annotation Pilot 20–30 câu** để đo thời gian/câu thực tế, độ khó và tỷ lệ sửa nhãn; điều chỉnh workload theo số đo thực tế.
  - Rải block gán nhãn đều từ **D4–D18** ngay khi văn bản từng chủ đề được xác minh.
- **Quy mô MVP tham khảo (~300 câu tổng, ~40 giờ ở mức giả định 8 phút/câu):**

| Tập dữ liệu | Quy mô MVP tham khảo | Ghi chú kiểm soát |
| :--- | :---: | :--- |
| **Retriever Train** | 2.000–5.000 mẫu *(tùy chất lượng & quota)* | Sinh sau khi khóa Dev/Blind & Held-out |
| **SFT Train / Val** | 1.500–3.500 mẫu *(ưu tiên sạch hơn nhiều)* | Chia train/val theo `scenario_group_id` |
| **Development Set (Dev)** | **120 câu** | Tuning, Ablation, Error Analysis |
| **Blind Test Set (Frozen)** | **120 câu** | Khóa SHA-256; không dùng để tune/mine |
| **Adversarial & Temporal** | **60 câu** *(tách rõ Dev Adv vs Release Adv)* | Không dùng các ca đã sửa lỗi để tuyên bố tổng quát hóa |

- **Phân tầng bắt buộc:** Đảm bảo số lượng tối thiểu theo `topic`, `difficulty`, `single/multi-evidence`, `legal version`, và `expected_action`.
- **Tách Held-out Provisions & Audit trùng lặp:** Group split theo `scenario_group_id` & paraphrase family; audit exact + semantic duplicate. **Không tuyên bố "0% semantic leakage"** chỉ dựa vào một ngưỡng cosine similarity đơn lẻ.
- **Minh bạch hạn chế (V21-01):** Blind test do chính tác giả xây dựng **không tương đương đánh giá độc lập**. Ghi rõ `annotator`, `reviewer`, `review_status`, bất đồng nhãn (nếu có người am hiểu luật hỗ trợ, ưu tiên duyệt ca chuyển tiếp, tính toán, ngoại lệ và tranh chấp). Nếu không đủ nguồn lực duyệt 300 câu, giảm phạm vi chủ đề/quy mô có kiểm soát — **tuyệt đối không gộp Dev và Blind**.

### 4.2. Multi-Positive Labeling & Hard-Negative Validation (F07)

- Hỗ trợ **multi-positive evidence** + `acceptable_alternative_evidence_sets` cho câu hỏi đa điều khoản.
- Lọc bỏ false negatives (nguồn đúng thay thế, điều khoản cha/con, tham chiếu hỗ trợ) và kiểm tra false negatives cả trong in-batch contrastive loss.
- Phân biệt `confirmed negative` vs `ambiguous/unlabeled`; duyệt tay phân tầng các hard negatives có điểm tương đồng cao → xuất **False-Negative Audit Report**.

### 4.3. Teacher Model Selection & Kiểm soát chất lượng Synthetic/SFT (F08, V21-02)

- **Phân tách rõ 4 vai trò (V21-02):**
  1. **Student:** `Qwen/Qwen2.5-7B-Instruct`.
  2. **Teacher:** Model sinh dữ liệu được chọn qua pilot 100–200 mẫu (lưu quyết định trong `docs/teacher_selection.md`).
  3. **Validator:** Verifier prototype (NLI / LLM judge có rubric / rule engine đã kiểm định trên tập người duyệt).
  4. **Gold Label:** Chỉ nhãn đã qua người duyệt.
- **Nguyên tắc chọn Teacher:**
  - Thử pilot 100–200 mẫu với teacher khả dụng trên Kaggle; nếu sử dụng API bên ngoài, ghi rõ đây là **phụ thuộc tùy chọn** (không mặc định miễn phí hay "100% open-source end-to-end"), chỉ gửi văn bản luật công khai & tình huống giả lập, kiểm tra điều khoản sử dụng output.
  - So sánh teacher theo: factual correctness, evidence completeness, citation validity, clarify/abstain, độ tự nhiên, `tokens/s`, GPU hours và chi phí.
  - Nếu chỉ dùng chính Student làm Teacher → ghi rõ đây là **self-training**, tăng tỷ lệ duyệt tay độc lập và **không dùng self-judgment làm ground truth**.
- **Mẫu tính toán (V21-02):** Bắt buộc sinh đáp án số học bằng **Calculator / Reference Rules đã kiểm chứng** (hoặc hoãn mẫu tính toán đến khi rule sẵn sàng); cấm dùng phép tính của LLM làm gold answer.
- **Provenance đầy đủ:** Gắn `teacher_model_revision`, `generation_config`, `prompt_version`, `source_version_ids`, `validation_scores`, `review_status`, `seed`. Báo cáo pass rate từng validation gate (không tuyên bố "100% clean"); không ép sinh đủ hàng nghìn mẫu nếu pilot không đạt chất lượng hoặc thiếu quota.

---

## 5. Thành phần Online RAG, BM25 Tiếng Việt, Verifier & Calculator (F06, F09–F11, V21-03, V21-05, V21-06)

### 5.1. Hybrid Retrieval, BM25 Tiếng Việt & Exact Legal Lookup (F06, V21-05, V21-06)

- **Pre-Filtered Temporal Candidate Retrieval (V21-05):** Áp dụng bộ lọc thời gian (`valid_from <= applicable_date < valid_to`) **TRƯỚC Top-K ở cả Dense (Qdrant payload filter) và BM25** (chấm điểm trên tập ứng viên hợp lệ theo thời điểm, hoặc benchmark phương pháp lọc không làm mất recall).
- **BM25 tiếng Việt có kiểm chứng (V21-06):**
  - Benchmark 3 phương án tokenizer trên Dev set: `(a) whitespace`, `(b) Vietnamese word segmentation`, `(c) word/char n-grams`; lưu `tokenizer_config` gắn chặt với index version.
  - Chuẩn hóa Unicode, viết hoa/thường, số hiệu văn bản, viết tắt (giữ `verbatim_text` riêng); **không bỏ dấu tiếng Việt mặc định** nếu chưa đo tác động trên Dev.
  - Tạo glossary nhỏ cho từ đời thường (*nghỉ ngang, tăng ca, đuổi việc, BHTN*), không coi đồng nghĩa đời thường là tương đương pháp lý trong mọi ngữ cảnh.
- **Exact Legal Lookup (V21-06):** Tầng tra cứu chính xác theo số hiệu văn bản, `Điều / Khoản / Điểm`. Nếu số điều mơ hồ (VD: *"Điều 35"* không rõ văn bản nào) → `clarify` hoặc lấy tất cả ứng viên hợp lệ theo temporal rules.
- **Original + Rewritten Query:** Luôn giữ song song hai truy vấn, hợp nhất & dedup evidence IDs, và đo tỷ lệ rewrite làm rơi ngày tháng/số tiền/điều kiện.
- **Re-index chọn lọc (V21-06):** Đổi dense encoder → chỉ re-index dense collection mới; đổi reranker → **không** cần tạo lại dense vectors; chỉ rebuild BM25 khi corpus hoặc tokenizer thay đổi. (Dense BGE-M3 fine-tuned ghép với BM25 độc lập; unified BGE-M3 dense+sparse tuning là **P2**).

### 5.2. Query Router, Clarification & Multi-Turn State (F09)

- 6 hành động: `answer`, `clarify`, `calculate`, `abstain`, `out_of_scope`, `escalate`.
- Typed Conversation State (`contract_type`, `event_start`, `event_end`, `applicable_date`, `tenure_months`, `salary_vnd`, `worker_group`, `missing_facts`); người dùng sửa được dữ kiện; cách ly tuyệt đối giữa các session.
- Câu tính toán: xác định căn cứ + đủ input bắt buộc trước khi gọi calculator.

### 5.3. Claim-Level Citation Verifier (L1–L4) & Safety Gate (F10, V21-03)

```mermaid
flowchart TD
    A["Structured Claims & Evidence IDs<br/>(claim_id, evidence_version_ids)"] --> B["L1-L2 Deterministic Checks<br/>(ID, Quote, Version & Temporal Validity)"]
    B --> C["L3 Semantic Support Prototype<br/>(NLI / Rubric Judge -> supported/contradicted/insufficient)"]
    C --> D["L4 Conditions & Exceptions Checks<br/>(MVP Rules + Ref Graph + Bounded Retrieval)"]
    D --> E{"Safety Gate"}
    E -->|Supported| F["Render Final Answer ONLY from Verified Claims<br/>(hoặc kiểm tra lại toàn bộ văn xuôi cuối)"]
    E -->|Repairable| G["One Bounded Repair & Re-verify"]
    E -->|Missing Facts| H["Clarify"]
    E -->|Insufficient Evidence| I["Abstain or Escalate"]
```

- **Schema chi tiết mỗi claim (V21-03):** `claim_id`, `claim_text`, `evidence_version_ids[]`, `verdict` (`supported` | `contradicted` | `insufficient`), `reason_code`.
- **Chi tiết 4 cấp độ:**
  - **L1 (Deterministic):** Validate full ID, membership trong retrieved evidence, danh tính nguồn, và exact quote (nếu có).
  - **L2 (Temporal Deterministic):** Validate `version_id`, khoảng hiệu lực và điều kiện áp dụng theo temporal resolution (không chỉ kiểm tra ngày hiện tại).
  - **L3 (Semantic Support):** Thử nghiệm NLI đa ngôn ngữ hoặc LLM-as-a-Judge có rubric rõ (input: atomic claim + user facts + một/nhiều đoạn `verbatim_text`). **Không giả định NLI hiểu sẵn luật tiếng Việt** — phải đo thực nghiệm trên verifier validation set.
  - **L4 (Conditions & Exceptions):** Rule-based checks cho các điều kiện/ngoại lệ trọng yếu của MVP + reference graph + retrieval bổ sung có giới hạn. Nếu thiếu chứng cứ về ngoại lệ quan trọng → `abstain` *(không tuyên bố bao phủ mọi ngoại lệ pháp lý)*.
- **Chống lọt claim mới (V21-03):** Không để phần văn xuôi trả lời cuối cùng chứa thêm nhận định mới chưa qua verifier — hoặc render trực tiếp từ danh sách verified claims, hoặc re-verify toàn bộ văn bản cuối.
- **Kiểm định Verifier & Thứ tự phụ thuộc (V21-03):**
  - Xây **Verifier Validation Set** do người duyệt (gồm đúng nguồn sai kết luận, thiếu điều kiện, sai phiên bản, multi-evidence, số học, nguồn nhiễu); báo cáo **confusion matrix, false-support rate, false-rejection rate** và chốt ngưỡng trên Dev.
  - **Tách verifier dùng lọc synthetic data khỏi ground truth dùng chấm Blind Test** (tránh dùng 1 judge vừa chọn model vừa tự xác nhận chất lượng).
  - **Sửa thứ tự phụ thuộc:** Xây **Prototype L3/L4 + Calculator Rule tối thiểu TRƯỚC D26/D32** (chuẩn bị D16, pilot/calibrate D23–D25); D36–D37 dành cho tích hợp đầy đủ và hardening. Không quảng cáo verifier bảo đảm "0 hallucination".

### 5.4. Deterministic Legal Calculator qua Tool Calling (F11)

- Tích hợp trực tiếp qua **structured tool calling** (allowlist + Pydantic validation; cấm exec Python tùy ý).
- MVP 2–3 phép tính có căn cứ chắc chắn: **Lương OT**, **Phép năm**, **Trợ cấp thôi việc**.
- Mỗi rule gắn `rule_version`, `valid_from/valid_to`, `legal_basis_ids`, `required_inputs`, `rounding_rule`; dùng **`Decimal`** / số nguyên đồng; trả về `formula + inputs + result + legal_basis`; LLM chỉ diễn giải, cấm sửa con số.

---

## 6. Ablation Cô lập, Decision Gates & Metrics (F12–F14, V21-04)

### 6.1. Ma trận Ablation Đầy đủ (`E0`–`E11` + Cặp đối chứng cô lập V21-04)

Chạy trên **Dev set** (retrieval-only trước cho tầng tìm kiếm; chỉ chạy full generation cho các cấu hình phục vụ RQ). Mọi cấu hình chưa chạy ghi rõ `not run` kèm lý do, không điền số giả định.

| ID | Cấu hình / Cặp đối chứng | Metric trọng tâm |
| :---: | :--- | :--- |
| **E0** | Base `Qwen2.5-7B-Instruct` (không RAG) | Mức hallucination & sai luật gốc |
| **E1 / E2 / E3** | BM25 độc lập vs Dense BGE-M3 vs Hybrid RRF | Recall@k, Evidence Coverage |
| **E4** | E3 + `BGE-Reranker-v2-m3` | Ranking quality, latency |
| **E5a** *(V21-04)* | **Fixed-size chunks vs Legal-aware chunks** *(cùng corpus, gold provision IDs, cùng budget context)* | Evidence coverage, Recall@k *(trả lời RQ2)* |
| **E5b** *(V21-04)* | Cùng legal-aware index: **Parent expansion OFF vs ON** | Multi-evidence coverage, context tokens |
| **E5c** *(V21-04)* | Cùng E5b: **Reference expansion OFF vs ON** | Multi-evidence coverage, latency |
| **E6a** *(V21-04)* | **Temporal filter OFF vs ON** trên cùng versioned corpus | Temporal accuracy, historical coverage *(trả lời RQ1)* |
| **E7 / E8 / E9** | E6 + Fine-tuned Dense / Reranker / Cả hai *(nếu Gate B mở)* | Tác động riêng & gộp của retrieval fine-tuning *(RQ3)* |
| **E10** | Best Retriever + QLoRA vs **Best Retriever + Base LLM** *(cùng context)* | Tác động riêng của generator fine-tuning *(RQ3)* |
| **E11a / E11b** *(V21-04)* | **Full pipeline Verifier OFF vs ON** *(giữ generator & input cố định)* | Critical errors, false refusal, answer coverage *(RQ4)* |
| **E11c** *(V21-04)* | **Calculator tool OFF vs ON** trên nhóm câu tính toán | Numerical correctness, latency |
| **E11d** *(Tùy chọn)* | **Router OFF vs ON** trên nhóm thiếu dữ kiện & ngoài phạm vi | Action correctness, inappropriate answers |
| **Oracle** | Base LLM với **Gold Evidence** trực tiếp | Tách biên độ lỗi Retrieval vs Generator |

### 6.2. Bốn Decision Gates (Sửa đúng thứ tự — V21-07)

- **Gate A (D25 — Chẩn đoán bottleneck):** Nếu lỗi chủ yếu ở corpus, tokenizer, rewrite, temporal filter hay expansion → sửa pipeline RAG trước khi tiêu CU.
- **Gate B (D28 / D29 — Sau Pilot & Data Audit D26–D27):** Quyết định **riêng cho từng model** (Embedding, Reranker) chỉ khi rõ bottleneck + dữ liệu multi-positive & hard-negative vượt qua audit.
- **Gate C (D30–D31 — Sau khi có so sánh Base Generator trên Best Retriever):** Kể cả khi bỏ E9, bắt buộc đo `Best Retriever + Base LLM` đối chiếu `Oracle` rồi mới quyết định có train QLoRA không.
- **Gate D (D35 — P2, Tùy chọn):** Không ép QLoRA v2; chỉ chạy nếu dev error analysis chứng minh xử lý được bằng data/tuning và còn đủ CU.

### 6.3. Metrics & Protocol Đánh giá (F14, V21-04)

- **Định nghĩa rõ ràng (V21-04):**
  - `Evidence Recall@k` (tỷ lệ required evidence được tìm thấy) tách rõ với `Hit@k` (tìm được ít nhất 1 mảnh).
  - `All-Required-Evidence Coverage@10`: tỷ lệ câu tìm đủ ít nhất 1 tập hợp hợp lệ trong `acceptable_alternative_evidence_sets`. **Loại các câu không yêu cầu evidence (`clarify`, `out_of_scope`) khỏi mẫu số retrieval.**
  - Báo cáo song song **Answer Coverage & Correctness trên các câu đã trả lời** cùng **Overall Action/Answer Success trên toàn tập** (tránh model từ chối mọi câu để đạt precision ảo).
- **Freeze & Thống kê (V21-04):** Freeze **cả Baseline đối chứng lẫn Final System** trước D43; chạy trên cùng Blind Test để tính **paired bootstrap CI** (bootstrap theo `scenario_group_id` nếu có nhóm paraphrase).
- **Ngưỡng tham khảo nghiên cứu (không phải cam kết pháp lý; không hạ ngưỡng sau khi xem Blind Test):** Recall@5 ≥ 90%, MRR@5 ≥ 0.80, All-Required-Evidence@10 ≥ 85%, Citation L1 = 100%, Citation Entailment ≥ 95%, Temporal Accuracy ≥ 98%, Answer Correctness ≥ 90%, Faithfulness ≥ 95%, Clarification ≥ 90%, Out-of-Scope Refusal ≥ 95%, Calculator Tests = 100%, 0 observed critical legal errors trên safety suite.

---

## 7. Nguồn Ngân sách Chuẩn Duy nhất (200 CU) & Throughput (F15, V21-07)

### 7.1. Bảng Trần 200 CU (Single Source of Truth — Không Double-Count)

| Nhóm ngân sách | Trần CU | Quy tắc hạch toán |
| :--- | :---: | :--- |
| **Pilot pool (mọi pilot cộng lại)** | **10 CU** | Tính chung mọi pilot throughput/VRAM & dry-run D28/D33 — không cộng trùng vào training |
| **Embedding training** *(Gate B)* | **20 CU** | Chỉ rút khi Gate B mở cho Embedding |
| **Reranker training** *(Gate B)* | **20 CU** | Chỉ rút khi Gate B mở cho Reranker |
| **QLoRA v1** *(Gate C)* | **45 CU** | Chỉ rút khi Gate C mở |
| **QLoRA v2** *(Gate D — P2, Tùy chọn)* | **25 CU** | Chỉ rút khi Gate D mở |
| **Eval & Export** *(bao gồm merge/GGUF D35)* | **20 CU** | Tính chung eval trên Colab & export/verify GGUF |
| **Tổng chủ động (Active Cap)** | **140 CU** | Không vượt quá 140 CU nếu chưa kích hoạt buffer |
| **Buffer (Dự phòng)** | **60 CU** | Chỉ sử dụng khi có quyết định ghi log lý do |
| **TỔNG CỘNG** | **200 CU** | Theo dõi thực tế bằng `logs/compute_budget.csv` |

### 7.2. Thực tế Phần cứng, Kaggle Weekly Budget & Local Early Benchmark (V21-07)

- **Kaggle Weekly Budget:** Không mặc định Kaggle miễn phí là tài nguyên vô hạn — phân bổ ngân sách GPU hours theo từng tuần (kiểm tra quota thực tế mỗi đầu tuần), dự trù cả prompt/prefill, reranking, upload, eval & retries; giảm số mẫu hoặc bỏ experiment phụ nếu gần chạm trần tuần.
- **Đặc thù phần cứng:** Kaggle `T4 x2` là **2 GPU 16 GB độc lập** (không phải 1 GPU 32 GB) và dùng **`fp16`** (T4 không hỗ trợ native `bf16`); không giả định Colab luôn cấp L4/A100 hay đơn giá CU cố định.
- **Early Local Benchmark (D11–D16):** Kiểm tra RAM, VRAM, disk, CPU của máy local và chạy thử GGUF của **`Qwen2.5-7B-Instruct` gốc** sớm (từ D11–D16), tránh đến D42 mới phát hiện máy local không chạy nổi.
- **Schema Cost Ledger (`logs/compute_budget.csv`):**
  `run_id, day, stage, model_revision, hardware, started_at, ended_at, gpu_hours, input_tokens, output_tokens, tokens_per_second, peak_vram_mb, cu_before, cu_after, cu_used, artifact_path, status`

---

## 8. Triển khai, Bảo mật & Quyền riêng tư (F16)

- **Tách lớp:** FastAPI backend (`api/main.py`) + Gradio demo client (`app/gradio_app.py`).
- **Bảo mật & Privacy:** Chống prompt injection từ user query & retrieved text; tool allowlist (cấm exec Python); không log mặc định PII/hợp đồng/lương (redact PII); không gửi hồ sơ thật lên external API; kiểm thử session isolation, input validation, rate limiting.
- **Safety-Gated Streaming:** Buffer và verify trước khi hiển thị kết luận pháp lý (không stream nội dung chưa qua Safety Gate).
- **CI cơ bản:** Unit tests, parser tests, temporal tests, calculator tests và smoke tests. *(Docker Compose & monitoring nâng cao là P2)*.

---

## 9. Báo cáo Nghiên cứu & 3 Cấp Release Gate (F17, V21-08)

### 9.1. Research Questions (`RQ1`–`RQ4`)

| RQ | Nội dung nghiên cứu | Cặp đối chứng chính |
| :---: | :--- | :--- |
| **RQ1** | Temporal retrieval cải thiện chọn đúng phiên bản pháp luật ra sao? | `E6a` (Temporal filter OFF vs ON) |
| **RQ2** | Legal-aware chunking và adaptive expansion cải thiện multi-evidence retrieval bao nhiêu? | `E5a`, `E5b`, `E5c` |
| **RQ3** | Domain-specific fine-tuning mang lại lợi ích thực nghiệm gì dưới giới hạn 200 CU? | `E7/E8/E9` vs `E6`; `E10` vs `Best Retr + Base LLM` |
| **RQ4** | Claim-level verification & abstention giảm lỗi nghiêm trọng thế nào, đánh đổi gì với answer coverage? | `E11a` vs `E11b` |

### 9.2. Release Protocol & 3 Cấp Release (V21-08)

- **Khóa tiêu chí trước Blind Test:** Trước D43, đóng băng file `configs/release_criteria.yaml` (gồm metric targets, minimum prototype gates được hiệu chỉnh theo dữ liệu pilot, safety tests, phạm vi & hành động khi fail). **Không thay đổi tiêu chí sau khi nhìn kết quả Blind Test.**
- **Phân biệt 3 cấp phát hành:**
  1. **Cấp 1 — Research Report & Reproducible Code:** Được công bố ngay cả khi kết quả âm/không cải thiện (miễn minh bạch phương pháp, sai số, uncertainty và limitations).
  2. **Cấp 2 — Scoped Prototype Demo (tương tác giới hạn):** Yêu cầu pass tối thiểu các gate kỹ thuật (100% valid citation IDs, pass temporal & critical safety suite theo tiêu chí định trước, 100% deterministic calculator tests, không lộ PII, session isolation hoạt động). *0 lỗi quan sát được trên tập test hữu hạn không chứng minh rủi ro bằng 0.*
  3. **Cấp 3 — Public Legal Service:** **Ngoài phạm vi MVP 45 ngày**; không tự động chuyển từ Cấp 2 sang Cấp 3 chỉ vì benchmark tốt — đòi hỏi thẩm định pháp lý độc lập, quy trình vận hành và đánh giá bảo mật đầy đủ.
- **Nếu phải sửa lỗi sau Blind Test:** Lưu trữ kết quả release cũ và **dùng một bộ holdout test mới** cho lần đánh giá xác nhận tiếp theo.
