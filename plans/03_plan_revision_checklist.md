# Legal AI Chatbot — Danh sách các việc cần sửa trước khi triển khai

> **Phiên bản:** Review v2 — 19/12/2026  
> **Phạm vi:** AI Chatbot Luật Lao động & BHXH Việt Nam  
> **Ràng buộc:** 45 ngày, Kaggle Free + 200 Compute Units (CU) Colab, ưu tiên open-source  
> **Tài liệu đối chiếu:** `01_architecture_and_data_strategy.md` và `02_daily_execution_plan_45d.md`

## 1. Mục đích của tài liệu

Tài liệu này là backlog để sửa hai file kế hoạch hiện tại, không phải kế hoạch triển khai thay thế hoàn chỉnh. Giữ nguyên các nền tảng phù hợp: Qwen2.5-7B-Instruct, BGE-M3, BGE-Reranker-v2-m3, Qdrant, Hybrid RAG, legal-aware chunking và QLoRA. Thay đổi trọng tâm từ chatbot tìm kiếm luật sang **Temporal and Evidence-Aware Legal RAG**: trả lời đúng căn cứ, đúng thời điểm, đủ bằng chứng và biết khi nào không thể kết luận.

Quy ước:

- **P0 — Critical:** bắt buộc xử lý trước khi phụ thuộc vào thành phần đó hoặc công bố kết quả.
- **P1 — High:** cần hoàn thành trong MVP 45 ngày.
- **P2 — Optional:** chỉ triển khai nếu đủ thời gian, dữ liệu và compute.
- Các chỉ tiêu trong tài liệu là mục tiêu thử nghiệm, không phải kết quả đã đạt hay chứng nhận chất lượng pháp lý.

## 2. Backlog sửa đổi tổng hợp

| ID | Việc cần sửa | Ưu tiên | Thời điểm đề xuất | File cần cập nhật |
|---|---|---|---|---|
| F01 | Cập nhật danh mục văn bản và phụ thuộc pháp lý | P0 | D1–D3 | 01, 02 |
| F02 | Quản lý phiên bản và hiệu lực cấp điều khoản | P0 | D2–D10 | 01, 02 |
| F03 | Tăng độ tin cậy parser, chunking, cross-reference | P0 | D4–D10 | 01, 02 |
| F04 | Pipeline kiểm tra và cập nhật luật | P1 | D8–D10, D40–D42 | 01, 02 |
| F05 | Tách train/dev/blind test và chống leakage | P0 | D11–D19 | 01, 02 |
| F06 | Chuẩn hóa hybrid retrieval và chiến lược fine-tune BGE-M3 | P1 | D11–D30 | 01, 02 |
| F07 | Multi-positive labeling và hard-negative validation | P0 | D26–D30 | 01, 02 |
| F08 | Kiểm soát chất lượng synthetic/SFT data | P0 | D26–D35 | 01, 02 |
| F09 | Query Router, clarification và multi-turn state | P0 | D16–D25 | 01, 02 |
| F10 | Claim-level citation verification và safety gate | P0 | D16–D25, D36–D39 | 01, 02 |
| F11 | Calculator có kiểm chứng và tích hợp tool calling | P1 | D36–D39 | 01, 02 |
| F12 | Ablation, Oracle Context và decision gates | P0 | D19–D35, D43–D45 | 01, 02 |
| F13 | Fine-tuning có điều kiện, không ép train hai lần | P1 | D26–D35 | 01, 02 |
| F14 | Metric, protocol đánh giá và báo cáo sai số | P0 | D11–D19, D43–D45 | 01, 02 |
| F15 | Kiểm soát compute, môi trường và artifact versioning | P1 | D1, D26–D35 | 01, 02 |
| F16 | Backend, bảo mật và triển khai demo | P1 | D40–D42 | 01, 02 |
| F17 | Research report và tiêu chí release | P1 | D43–D45 | 01, 02 |

## 3. Các thay đổi chi tiết

### F01 — Cập nhật nguồn pháp luật [P0]

**Vấn đề:** Danh sách 7 văn bản cố định không đảm bảo đủ căn cứ pháp lý; một số văn bản trong plan cũ đã có văn bản thay thế.

- [ ] Thay Luật Việc làm 38/2013/QH13 bằng Luật Việc làm 74/2025/QH15 trong nhóm văn bản hiện hành (mốc hiệu lực 01/01/2026).
- [ ] Thay Nghị định 74/2024/NĐ-CP bằng Nghị định 293/2025/NĐ-CP trong nhóm lương tối thiểu hiện hành (mốc hiệu lực 01/01/2026).
- [ ] Nếu mở rộng sang lao động nước ngoài, kiểm tra Nghị định 219/2025/NĐ-CP (mốc hiệu lực 07/08/2025) thay cho nhóm Nghị định 152/2020 và 70/2023.
- [ ] Rà soát toàn bộ Bộ luật Lao động 2019, NĐ 145/2020, NĐ 12/2022, Luật BHXH 2024, Luật ATVSLĐ 2015 và văn bản hướng dẫn/sửa đổi liên quan, không chỉ ba văn bản được nêu trên.
- [ ] Tra cứu bản gốc, tình trạng hiệu lực, văn bản hợp nhất, phụ lục và điều khoản chuyển tiếp từ https://vbpl.vn/ và https://vanban.chinhphu.vn/.
- [ ] Chia phạm vi theo chủ đề: hợp đồng/thử việc, lương và OT, nghỉ phép, chấm dứt hợp đồng, BHXH và BHTN. Chỉ bật các chủ đề đã có đủ nguồn.
- [ ] Thay chỉ tiêu `7/7 documents` bằng `100% required documents in approved manifest`.

**DoD:** `configs/legal_manifest.yaml` có số hiệu, URL chính thống, mốc hiệu lực, quan hệ sửa đổi/thay thế, chủ đề, ngày xác minh và trạng thái kiểm duyệt. Văn bản cũ được giữ nếu cần trả lời câu hỏi lịch sử, không bị coi là luật hiện hành.

**Lưu ý:** Các mốc văn bản trên được ghi lại từ phần review trước; không phải một lần rà soát pháp luật độc lập mới khi xuất file này. Cần đối chiếu lại nguồn chính thức tại ngày ingestion và xác định phạm vi hiệu lực cụ thể trước khi index.

### F02 — Temporal Legal RAG [P0]

**Vấn đề:** `status == "active"` không xử lý được sự kiện xảy ra trong quá khứ, sửa đổi một phần văn bản hoặc điều khoản chuyển tiếp.

- [ ] Tách định danh điều khoản ổn định khỏi định danh phiên bản.
- [ ] Lưu khoảng hiệu lực ở cấp Điều/Khoản/Điểm; giữ lịch sử thay đổi, quan hệ `amends`, `replaces`, `supersedes`.
- [ ] Lưu thời điểm sự kiện, thời điểm hỏi và thời điểm áp dụng pháp luật đã xác định; không mặc định ba thời điểm giống nhau.
- [ ] Nếu thiếu mốc thời gian có ảnh hưởng đến đáp án, hỏi bổ sung hoặc trả lời có điều kiện.
- [ ] Thiết kế xử lý quy định chuyển tiếp và trường hợp ngoại lệ. Lọc theo ngày chỉ là bước tạo ứng viên, không phải cơ chế tự xác định luật áp dụng đầy đủ.
- [ ] Không overwrite bản cũ khi cập nhật; version index và corpus để có thể tái lập kết quả.

Schema gợi ý:

```json
{
  "provision_id": "45-2019-QH14_D35_K1",
  "version_id": "45-2019-QH14_D35_K1_v1",
  "doc_number": "45/2019/QH14",
  "valid_from": "2021-01-01",
  "valid_to": null,
  "amended_by": [],
  "supersedes": null,
  "transitional_rules": [],
  "source_url": null,
  "last_verified_at": null,
  "content_hash": null
}
```

Ví dụ lọc ứng viên (quy ước `valid_to` là ngày kết thúc loại trừ):

```python
valid_from <= applicable_date and (
    valid_to is None or applicable_date < valid_to
)
```

**DoD:** Test được truy vấn trước/sau mốc hiệu lực, sửa đổi một khoản, văn bản thay thế, thiếu ngày và quy định chuyển tiếp. Trả về phiên bản và mốc thời gian áp dụng cùng căn cứ; ca chưa giải quyết được phải abstain/escalate.

### F03 — Legal parsing, chunking và reference graph [P0]

- [ ] Giữ cấu trúc Điều → Khoản → Điểm và nguyên văn gốc; không trộn nội dung pháp luật với breadcrumb nhân tạo trong phần trích dẫn nguyên văn.
- [ ] Hỗ trợ điều bổ sung (ví dụ 35a), phụ lục, bảng, đoạn dẫn nhập, các định dạng numbering khác nhau và điểm/khoản không theo regex đơn giản.
- [ ] Kiểm tra không chỉ số lượng Điều mà cả thứ tự, nội dung thiếu/trùng, cấu trúc phân cấp, bảng biểu và khả năng tái dựng văn bản.
- [ ] Xây dựng quan hệ reference ở cấp văn bản/điều khoản/phiên bản; phân biệt tham chiếu nội bộ, liên văn bản và văn bản hướng dẫn.
- [ ] Gắn `reference_type`, nguồn tham chiếu và trạng thái resolve; ghi log unresolved references để duyệt tay.
- [ ] Thay giới hạn cứng 1-hop/3 chunks bằng expansion có budget, ưu tiên định nghĩa/điều kiện/ngoại lệ, có visited set chống vòng lặp. Giữ 1-hop làm mặc định nếu phù hợp.
- [ ] Dùng UUID ổn định hoặc unsigned 64-bit integer làm Qdrant point ID; `chunk_id` nghiệp vụ lưu trong payload. Bảo đảm version khác nhau không ghi đè nhau.

**DoD:** Parser test trên golden fixtures; có báo cáo lỗi, coverage và orphan references. Không bỏ qua lỗi parse chỉ vì chương trình chạy thành công.

### F04 — Automated legal update [P1]

- [ ] Crawler định kỳ kiểm tra nguồn chính thức; có retry, timeout, giới hạn tốc độ, log lỗi và chế độ tải thủ công dự phòng.
- [ ] Lưu raw snapshot và content hash; phát hiện khác biệt ở cấp điều khoản, không chỉ toàn trang HTML.
- [ ] Sinh báo cáo thay đổi và hàng đợi kiểm duyệt trước khi publish; không tự suy luận hiệu lực rồi đưa thẳng lên production.
- [ ] Incremental re-index các chunk thay đổi; kiểm tra dependency và cache invalidation.
- [ ] Regression test trên staging index; chỉ promote khi pass, có rollback về corpus/index trước đó.
- [ ] Có lịch xác minh nguồn, hiển thị ngày cập nhật dữ liệu và cảnh báo khi nguồn chưa được kiểm chứng.

```mermaid
flowchart TD
    A[Official sources] --> B[Crawl and snapshot]
    B --> C[Provision-level diff]
    C --> D[Legal review and version resolution]
    D --> E[Incremental staging index]
    E --> F{Regression tests pass?}
    F -->|Yes| G[Publish versioned index]
    F -->|No| H[Keep previous index and log]
```

**DoD:** Chạy được ít nhất một update giả lập, có diff, review gate, test, publish và rollback. Chưa cần crawler tự động hoàn toàn cho mọi nguồn trong MVP.

### F05 — Evaluation split và chống data leakage [P0]

**Vấn đề:** Golden Eval đang được dùng nhiều lần để tuning RRF, lựa chọn model, phân tích lỗi và bổ sung SFT. Nó thực chất trở thành dev set.

| Dataset | Quy mô đề xuất | Mục đích |
|---|---:|---|
| Retriever train | 2.000–5.000 query/evidence examples | Fine-tune retriever/reranker |
| SFT train/validation | 1.500–4.000 mẫu tùy chất lượng | Huấn luyện và early stopping QLoRA |
| Development | 150–200 câu | Tuning, ablation, error analysis |
| Blind test | 150–200 câu | Đánh giá hệ thống đã đóng băng |
| Adversarial/temporal | 50–100 câu | Kiểm tra temporal, thiếu dữ kiện, injection, ngoại lệ |

- [ ] Tách dev và blind test trước khi tạo training data. Blind test không đưa vào prompt, training, hard-negative mining hoặc error-driven tuning.
- [ ] Group split theo tình huống pháp lý và paraphrase family; exact + semantic deduplication giữa các split.
- [ ] Tạo subset held-out provisions: không dùng điều khoản đó làm nguồn sinh train query, nhưng vẫn cho phép retrieval từ corpus. Tách kết quả seen/unseen provisions.
- [ ] Lưu `split_manifest`, dataset version, seed và hash; freeze blind test.
- [ ] Tạo câu đơn/đa điều khoản, lịch sử hiệu lực, câu thiếu thông tin, câu ngoài phạm vi, câu cần tính toán và câu có nguồn mâu thuẫn.
- [ ] Nhờ người có chuyên môn pháp luật review đáp án và căn cứ nếu có thể. Nếu chỉ tự kiểm duyệt, ghi rõ đây là hạn chế.
- [ ] Nếu không đủ khả năng duyệt 350–500 câu chất lượng, giảm phạm vi chủ đề hoặc kích thước có kiểm soát, không gộp lại dev/test để tiết kiệm thời gian.

Schema gợi ý:

```json
{
  "question_id": "q_0001",
  "question": "...",
  "scenario_group_id": "scenario_001",
  "topic": "termination",
  "event_date": null,
  "applicable_date": null,
  "expected_action": "clarify",
  "required_evidence_ids": [],
  "acceptable_alternative_evidence_sets": [],
  "key_facts": [],
  "missing_facts": [],
  "critical_error_conditions": [],
  "review_status": "pending"
}
```

**DoD:** Các split không giao nhau về nhóm câu hỏi; blind test được khóa; có annotation guideline và báo cáo chất lượng nhãn.

### F06 — Hybrid retrieval và BGE-M3 [P1]

- [ ] Chốt rõ sparse retrieval là BM25 độc lập hay BGE-M3 sparse; không dùng hai thuật ngữ thay thế nhau.
- [ ] Benchmark BM25, dense BGE-M3, hybrid, reranking và expansion trên cùng corpus/split.
- [ ] Giữ original query cùng rewritten query để không làm mất dữ kiện (ngày, số tiền, thời hạn, loại hợp đồng).
- [ ] Chọn RRF và top-K trên dev set; nếu dùng weighted fusion, ghi rõ công thức và tham số.
- [ ] Nếu fine-tune BGE-M3 bằng loss chỉ tối ưu dense embedding, kết hợp dense mới với BM25 độc lập để đơn giản hóa và dễ kiểm chứng. Không tuyên bố sparse head đã được tối ưu.
- [ ] Unified BGE-M3 fine-tuning cho dense/sparse là P2; chỉ thực hiện nếu có bằng chứng về lợi ích và đủ compute.
- [ ] Re-index khi model embedding đổi; version collection và không trộn vectors từ các encoder không tương thích.

**DoD:** Có retrieval benchmark và index/model compatibility test; cấu hình triển khai được chọn theo dev metrics, latency và compute.

### F07 — Hard-negative mining [P0]

- [ ] Chuyển từ single-positive sang multi-positive evidence khi câu hỏi cần luật + nghị định + ngoại lệ.
- [ ] Hard negatives lấy từ top retrieval candidates, nhưng loại các nguồn đúng thay thế, điều khoản cha/con cần thiết và tham chiếu hỗ trợ.
- [ ] Phân biệt negative thực sự với unlabeled/ambiguous evidence; chỉ train với negatives đủ chắc chắn.
- [ ] Kiểm tra false negatives cả trong batch nếu dùng in-batch contrastive loss.
- [ ] Duyệt phân tầng các hard-negative cases có mức tương đồng cao.

**DoD:** Có báo cáo false-negative audit trên mẫu kiểm duyệt, tập train không chứa câu hỏi blind test và đủ evidence labels cho multi-hop questions.

### F08 — Synthetic data/SFT quality [P0]

- [ ] Sinh pilot 100–200 mẫu trước khi chạy hàng nghìn mẫu; đánh giá độ tự nhiên, tính đúng pháp lý và throughput.
- [ ] Gắn provenance: source IDs/versions, teacher model, prompt version, ngày sinh, trạng thái review.
- [ ] Kiểm tra citation bằng ID đầy đủ và phiên bản, semantic support, điều kiện/ngoại lệ, số học và đúng scope.
- [ ] Kiểm tra semantic duplicates, label consistency và phân bố action/topic/difficulty.
- [ ] Tạo context có distractors, context thiếu evidence, văn bản không đúng thời điểm và các ca cần hỏi lại; không chỉ mẫu từ chối chung chung.
- [ ] Duyệt tay theo phân tầng, ưu tiên mẫu tính toán, đa điều khoản, quy định chuyển tiếp và mẫu có đánh giá tự động không chắc chắn.
- [ ] Không tuyên bố `100% clean` chỉ dựa vào regex và 60 mẫu ngẫu nhiên. Báo cáo pass rate theo từng validation gate và giới hạn của bộ kiểm tra.
- [ ] Không dùng nội dung do LLM sinh làm gold label nếu chưa kiểm chứng nguồn; LLM judge chỉ hỗ trợ sàng lọc.

**DoD:** Có data quality report; mẫu không đạt bị loại hoặc sửa; dataset được version hóa. Ưu tiên 1.500 mẫu đáng tin hơn 4.000 mẫu nhiễu.

### F09 — Query Router và hội thoại [P0]

- [ ] Phân biệt hành động `answer`, `clarify`, `calculate`, `abstain`, `out_of_scope` và `escalate`.
- [ ] `clarify`: thiếu dữ kiện người dùng; `abstain`: thiếu bằng chứng pháp lý đáng tin cậy dù dữ kiện đã đủ.
- [ ] Thiết kế state có kiểu dữ liệu: loại hợp đồng, ngày sự kiện, thời gian làm việc, mức lương, nhóm đối tượng, dữ kiện còn thiếu.
- [ ] Không tự suy ra thông tin cá nhân hoặc tình huống pháp lý; cho người dùng sửa các dữ kiện đã cung cấp.
- [ ] Multi-turn rewrite giữ nguyên các facts/temporal constraints; không đưa thông tin của phiên người dùng khác vào context.
- [ ] Với câu tính toán, xác định căn cứ và input bắt buộc trước khi gọi tool; không đi thẳng từ router đến calculator rồi kết luận.

**DoD:** Test riêng cho từng action và hội thoại nhiều lượt; ca mơ hồ phải hỏi đúng thông tin cần thiết hoặc đưa câu trả lời có điều kiện.

### F10 — Claim-level citation verification [P0]

**Vấn đề:** Regex kiểm tra Điều/Khoản tồn tại không chứng minh câu trả lời được căn cứ hỗ trợ.

- [ ] Level 1: Citation ID tồn tại và nằm trong retrieved evidence.
- [ ] Level 2: Đúng văn bản, đúng khoản/điểm, đúng phiên bản và hiệu lực áp dụng.
- [ ] Level 3: Tách atomic claims, kiểm tra evidence support/contradiction/insufficient evidence.
- [ ] Level 4: Kiểm tra điều kiện, ngoại lệ và bằng chứng liên quan có bị bỏ sót không.
- [ ] Dùng Pydantic/schema validation cho structured output: action, claims, citations, missing facts, uncertainty.
- [ ] Nếu verification fail: thử sửa có giới hạn hoặc yêu cầu bổ sung/abstain; không chỉ gắn badge rồi vẫn trả lời như kết luận chắc chắn.
- [ ] Không coi NLI/LLM verifier là bằng chứng tuyệt đối; kiểm tra chất lượng verifier trên human-reviewed subset.
- [ ] Tích hợp citation ID checking ngay từ baseline, sau đó nâng cấp semantic verification ở D36–D39.

```mermaid
flowchart TD
    A[Generated claims and citations] --> B[ID and version validation]
    B --> C[Claim evidence support]
    C --> D[Conditions and exceptions check]
    D --> E{Evidence sufficient?}
    E -->|Yes| F[Answer with sources]
    E -->|No| G[Bounded repair or clarify or abstain]
```

**DoD:** Bộ test có trích đúng nguồn nhưng kết luận sai, trích sai phiên bản, thiếu ngoại lệ và nguồn không hỗ trợ. Không xuất câu trả lời có claim nghiêm trọng đã bị verifier bác bỏ.

### F11 — Deterministic legal calculator [P1]

- [ ] Tích hợp calculator vào inference pipeline bằng tool calling/structured function call, không chỉ tab Gradio.
- [ ] Chọn 2–3 phép tính có đủ căn cứ cho MVP: OT, phép năm hoặc trợ cấp thôi việc; chỉ mở rộng khi rule được xác minh.
- [ ] Mỗi rule có phiên bản, mốc hiệu lực, căn cứ, điều kiện áp dụng, input bắt buộc, đơn vị và quy tắc làm tròn.
- [ ] Dùng Decimal hoặc số nguyên đồng khi phù hợp; tránh lỗi floating-point với tiền.
- [ ] Validate input và boundary cases; không tự giả định mức lương, thời gian đủ điều kiện, loại ngày làm việc hoặc ngoại lệ.
- [ ] Trả ra công thức, input, kết quả và nguồn; LLM chỉ diễn giải, không tự sửa kết quả tool.

**DoD:** Unit tests pass cho normal/boundary/invalid inputs, rule version và ca thiếu dữ kiện; có test end-to-end gọi tool từ câu hỏi tự nhiên.

### F12 — Ablation, Oracle Context và decision gates [P0]

Chạy ablation trên dev set với cùng corpus snapshot, prompt, generator và protocol, chỉ thay đổi thành phần cần đo. Với ngân sách hạn chế, ưu tiên chạy retrieval-only trước; không bắt buộc chạy full generation cho mọi tổ hợp.

| ID | Experiment |
|---|---|
| E0 | Base LLM without RAG |
| E1 | BM25 + base LLM |
| E2 | Dense RAG + base LLM |
| E3 | Hybrid RAG |
| E4 | E3 + reranker |
| E5 | E4 + parent-child/cross-reference expansion |
| E6 | E5 + temporal filtering (đo cả temporal subset) |
| E7 | E6 + fine-tuned dense embedding |
| E8 | E6 + fine-tuned reranker |
| E9 | E6 + cả hai model fine-tuned |
| E10 | Retriever tốt nhất + QLoRA, so với cùng retriever + base LLM |
| E11 | Full system + verifier/router/tools |
| Oracle | Base LLM với gold evidence cung cấp trực tiếp |

- [ ] Oracle Context dùng evidence đã được kiểm chứng và cùng generator/prompt, giúp phân biệt lỗi retrieval và generation.
- [ ] Gate A: nếu retrieval chưa đạt, sửa corpus, query rewrite, ranking, reference expansion trước khi train LLM.
- [ ] Gate B: chỉ fine-tune retriever/reranker khi xác định bottleneck và có dữ liệu chất lượng.
- [ ] Gate C: chỉ QLoRA nếu base generator còn lỗi đáng kể với evidence đủ hoặc cần một experiment học tập có mục tiêu rõ.
- [ ] Gate D: chỉ train lần hai nếu dev error analysis cho thấy nguyên nhân có thể xử lý bằng dữ liệu/tuning và còn ngân sách.
- [ ] Giữ checkpoint/model tốt nhất theo dev metrics và safety; không mặc định model mới tốt hơn.
- [ ] Freeze configurations rồi chạy blind test; không tối ưu theo kết quả blind test và tiếp tục báo đó là kết quả độc lập.

**DoD:** Bảng ablation có configs, corpus/model versions, latency, kết quả và nhận định; có biên bản quyết định train/skip từng model.

### F13 — Fine-tuning có điều kiện [P1]

- [ ] Giữ Qwen2.5-7B-Instruct làm base model đã chọn; không cần đổi model chỉ vì xuất hiện lựa chọn mới.
- [ ] QLoRA chỉ học grounded answer format, trích dẫn, hỏi lại, từ chối và xử lý context nhiễu; không dùng để học thuộc luật hiện hành.
- [ ] Dry-run 50 steps hoặc pilot tương đương; kiểm tra OOM, tokenization/chat template, loss masking chỉ trên phần phù hợp, checkpoint restore.
- [ ] Ghi rõ train tokens, sequence length, effective batch size, optimizer, precision, learning rate, LoRA rank và seed.
- [ ] Tuning bằng validation/dev; so sánh base và adapter với cùng retrieval context để đo tác động generator riêng biệt.
- [ ] Ưu tiên một lần train tốt; lần hai, unified embedding tuning và nhiều bản GGUF là P2.
- [ ] Kiểm tra chất lượng sau merge/quantization; GGUF ưu tiên Ollama/llama.cpp; nếu dùng vLLM cần kiểm tra backend/format thực sự tương thích thay vì giả định.

**DoD:** Có model card, training logs, checkpoint, dev comparison và quyết định giữ base hay adapter.

### F14 — Evaluation metrics và protocol [P0]

Các mục tiêu dưới đây là ngưỡng dự kiến, cần điều chỉnh theo baseline, độ khó và kích thước bộ đánh giá. Không hạ ngưỡng sau khi nhìn blind test để hợp thức hóa kết quả.

| Metric | Mục tiêu tham khảo |
|---|---:|
| Retrieval Recall@5 | ≥ 90% |
| MRR@5 | ≥ 0.80 |
| All-required-evidence coverage@10 | ≥ 85% |
| Citation existence | 100% |
| Citation entailment precision | ≥ 95% |
| Temporal validity accuracy | ≥ 98% |
| Answer correctness | ≥ 90% |
| Faithfulness | ≥ 95% |
| Clarification accuracy | ≥ 90% |
| Out-of-scope refusal recall | ≥ 95% |
| Calculator unit tests | 100% pass |
| Critical legal errors | 0 lỗi quan sát được trên safety release suite |

- [ ] Định nghĩa rõ đơn vị đo, mẫu số và cách xử lý multiple acceptable evidence sets; MRR không đo đủ evidence trong câu đa điều khoản.
- [ ] Tách recall, all-evidence success, nDCG hoặc MRR; báo cáo trước/sau rerank và expansion.
- [ ] Chấm answer correctness theo key facts + điều kiện/ngoại lệ; faithfulness không đồng nghĩa với legal correctness.
- [ ] Đo refusal precision/recall, false refusal, clarification precision/recall, answer coverage và risk trên các câu đã trả lời; tránh đạt accuracy nhờ từ chối mọi câu.
- [ ] Báo cáo theo topic, difficulty, temporal/multi-hop, answerable/unanswerable và error severity.
- [ ] Dùng paired bootstrap confidence intervals hoặc phương pháp phù hợp cho so sánh model; ghi rõ kích thước mẫu.
- [ ] Đo P50/P95 latency, tokens/s, peak VRAM, thời gian index và chi phí compute/query trên môi trường được ghi rõ.
- [ ] Human review các lỗi nghiêm trọng, kiểm tra mức đồng thuận annotation nếu có nhiều reviewer.

**DoD:** `evaluation_report.md`, dữ liệu kết quả theo từng câu và script reproducible. 0 lỗi trên tập test hữu hạn không đồng nghĩa với hệ thống không thể sai.

### F15 — Compute budget và reproducibility [P1]

| Hạng mục | Trần CU đề xuất |
|---|---:|
| Pilot runs | 10 |
| Embedding tuning | 20 |
| Reranker tuning | 20 |
| QLoRA v1 | 45 |
| QLoRA v2 (tùy chọn) | 25 |
| Eval và export | 20 |
| Dự phòng | 60 |
| **Tổng** | **200** |

- [ ] Dùng CPU/local cho crawl, parsing, lexical index và unit tests không cần GPU.
- [ ] Dùng Kaggle ưu tiên baseline, embedding inference, synthetic generation và evaluation; theo dõi quota thực tế thay vì coi số giờ GPU là cam kết cố định.
- [ ] T4 x2 là 2 GPU 16 GB riêng biệt. Cấu hình data/model parallel nếu cần; không mặc định một process có 32 GB VRAM.
- [ ] Không bật cả hai GPU cho tác vụ chỉ cần CPU hoặc một GPU; T4 cần precision tương thích, không mặc định hỗ trợ BF16 như L4/A100.
- [ ] Pilot đo throughput, peak VRAM và CU/h thực tế trước khi ước lượng epoch; Colab không đảm bảo luôn cấp L4/A100 hoặc mức tiêu hao cố định.
- [ ] Thiết lập budget stop, checkpoint/resume, verify artifact upload rồi mới ngắt runtime.
- [ ] Pin dependency versions và test môi trường Kaggle/Colab/local; lưu lockfile, CUDA/PyTorch versions, hardware metadata.
- [ ] Version code commit, corpus, dataset split, prompt, embedding, reranker, adapter, index schema và eval config.
- [ ] Để secrets ngoài Git; kiểm tra private/public permissions của Drive/HF/Kaggle artifacts.

**DoD:** `compute_budget.csv` hoặc log tương đương, có run ID, GPU, thời gian, CU tiêu hao, kết quả; tái lập được ít nhất baseline từ phiên bản đã lưu.

### F16 — Deployment, privacy và security [P1]

- [ ] Tách logic inference khỏi Gradio; ưu tiên FastAPI backend đơn giản nếu còn thời gian, Gradio là client/demo.
- [ ] Structured response có citation IDs, nguyên văn nguồn, URL chính thống, version, thời điểm áp dụng và cảnh báo phạm vi.
- [ ] Chống prompt injection từ user query và retrieved text: xem nguồn là dữ liệu không tin cậy, không cho thay đổi system policy hoặc tự kích hoạt tool tùy ý.
- [ ] Calculator/tool allowlist và validation; không cho LLM thực thi Python tùy ý.
- [ ] Không ghi log mặc định hợp đồng, lương, số định danh hoặc nội dung tranh chấp đầy đủ; redact dữ liệu nhạy cảm và có chính sách retention/access.
- [ ] Nếu dùng teacher API bên ngoài, chỉ gửi dữ liệu công khai/synthetic phù hợp; không gửi hồ sơ người dùng khi chưa có cơ chế bảo vệ và căn cứ phù hợp.
- [ ] Test session isolation, timeout, input length, malformed inputs, rate limiting nếu public demo.
- [ ] Với streaming, chỉ publish nội dung đã qua safety gate hoặc buffer trước khi hiển thị; không để câu trả lời sai được stream ra rồi mới hậu kiểm.
- [ ] Benchmark GGUF trên máy local thật; xác minh RAM/VRAM và latency trước khi chọn hình thức host. Không giả định HF Spaces miễn phí có thể serve 7B 24/7.
- [ ] CI chạy unit tests, regression tests và smoke tests; Docker Compose/monitoring mở rộng là P2 nếu timeline thiếu.

**DoD:** Demo chạy end-to-end; có threat model, smoke tests, hướng dẫn chạy, giới hạn tài nguyên, disclaimer và phương án xử lý lỗi.

### F17 — Research report và release [P1]

Tên dự án đề xuất: **Temporal and Evidence-Aware Retrieval-Augmented Generation for Vietnamese Labor Law Question Answering**.

| RQ | Nội dung |
|---|---|
| RQ1 | Temporal retrieval cải thiện khả năng chọn đúng phiên bản pháp luật ra sao? |
| RQ2 | Legal-aware chunking và reference expansion cải thiện multi-evidence retrieval bao nhiêu? |
| RQ3 | Domain-specific fine-tuning có lợi ích thực nghiệm dưới giới hạn compute không? |
| RQ4 | Claim-level verification và abstention giảm lỗi pháp lý nghiêm trọng thế nào, đánh đổi với answer coverage ra sao? |

- [ ] Literature review trước khi khẳng định research gap hoặc novelty; các RQ trên chỉ là hướng nghiên cứu đề xuất.
- [ ] Báo cáo methodology, dataset construction, split protocol, baseline, ablation, Oracle Context, uncertainty, compute và error analysis.
- [ ] Công bố những kết quả không cải thiện hoặc thất bại, không chỉ model tốt nhất.
- [ ] Freeze model/index/prompt trước blind test; lưu release manifest và README tái lập.
- [ ] Nếu không có expert review, ghi rõ đây là prototype nghiên cứu/cung cấp thông tin, không phải dịch vụ tư vấn pháp luật đã được thẩm định.

**DoD:** Có README, architecture diagram, demo, dataset/model cards, benchmark report và limitations. Nếu không đạt safety gate, chỉ release nội bộ/prototype có giới hạn hoặc trì hoãn public release.

## 4. Kiến trúc v2 đề xuất

```mermaid
flowchart TD
    subgraph Offline[Offline knowledge pipeline]
        A[Official legal sources] --> B[Snapshot and change detection]
        B --> C[Parser and provision versioning]
        C --> D[Legal chunking and reference graph]
        D --> E[Versioned document store and hybrid index]
    end
    subgraph Online[Online inference pipeline]
        Q[User query and conversation state] --> R[Intent and missing facts detection]
        R --> T[Query rewrite and temporal resolution]
        R -->|Need facts| CL[Clarification]
        R -->|Out of scope| AB[Abstain or redirect]
        T --> H[Hybrid retrieval and temporal candidate filtering]
        E --> H
        H --> RR[Reranking and adaptive evidence expansion]
        RR --> L[Grounded LLM and validated calculator tools]
        L --> V[Claim and citation verification]
        V --> S{Safety gate}
        S -->|Pass| AN[Answer with evidence and applicable dates]
        S -->|Insufficient evidence| AB
        S -->|Missing facts| CL
    end
```

Không cần graph database riêng ngay trong MVP: reference graph có thể dùng JSON/SQLite và adjacency lookup; chỉ nâng cấp hạ tầng nếu thực nghiệm chứng minh cần thiết.

## 5. Điều chỉnh lịch 45 ngày

Đây là các mốc để chỉnh file `02_daily_execution_plan_45d.md`, không phải cam kết rằng toàn bộ hạng mục đều chắc chắn vừa trong 45 ngày.

| Ngày | Công việc sau sửa | Deliverable/gate |
|---|---|---|
| D1–D3 | Repo, dependency lock, manifest, kiểm tra nguồn và scope | Manifest được duyệt; xác định chủ đề MVP |
| D4–D6 | Parser, fixtures, structural validation | Parser tests + báo cáo completeness |
| D7–D10 | Chunking, version schema, reference graph, update diff | Versioned corpus + update simulation |
| D11–D13 | BM25/dense/hybrid index; freeze dev/test protocol | Baseline retrieval + split manifest |
| D14–D16 | Reranker, expansion, query rewrite/router, citation ID check | Baseline RAG có kiểm tra nguồn cơ bản |
| D17–D19 | Annotation, dev/blind separation, metrics, Oracle Context | Bộ eval được khóa; baseline diagnostics |
| D20–D22 | Temporal retrieval, historical cases, clarification | Temporal/router regression tests |
| D23–D25 | Advanced RAG, evidence selection, ablation | Gate A: quyết định có cần train retriever |
| D26–D28 | Synthetic pilot, multi-positive/hard-negative audit, conditional embedding tuning | Quality report; embedding experiment nếu cần |
| D29–D30 | Conditional reranker tuning, re-index và dev comparison | Gate B: freeze retriever tốt nhất |
| D31–D32 | SFT pilot và quality validation nếu Gate C cho phép | SFT dataset hoặc skip có lý do |
| D33–D35 | Dry-run, QLoRA v1, dev eval; v2 chỉ nếu thực sự cần | Gate D: chọn base/adapter theo evidence |
| D36–D39 | Semantic verifier, safety gate, calculator, regression | Verified answers + tool tests |
| D40–D42 | Gradio/FastAPI, privacy, injection, update/rollback, packaging | Demo + security smoke tests |
| D43–D45 | Freeze, blind test, research report, model cards, release | Release có giới hạn theo kết quả safety test |

**Quy tắc khi trễ tiến độ:** bỏ QLoRA v2, unified BGE tuning, graph database riêng, mở rộng phạm vi luật, Docker/monitoring nâng cao trước. Không cắt kiểm chứng nguồn, test độc lập, temporal correctness hay bảo vệ dữ liệu để kịp deadline.

## 6. Definition of Done cho toàn dự án

### Trước ngày 1 — sửa plan

- [ ] Hai file plan thống nhất scope, kiến trúc v2, temporal schema, split và decision gates.
- [ ] Có tài liệu nguồn chính thức cần kiểm tra, không giả định danh mục 7 văn bản là đầy đủ.
- [ ] Chốt ngân sách 200 CU, checkpoint strategy và các hạng mục có thể bỏ.

### Trước khi fine-tune

- [ ] Corpus có nguồn, phiên bản và kiểm tra cấu trúc; baseline chạy được.
- [ ] Dev và blind test tách biệt; có Oracle Context và error analysis.
- [ ] Xác định bottleneck; training data đã kiểm duyệt theo quy trình; pilot xác nhận khả năng chạy.

### Trước khi release

- [ ] Claim verification, temporal tests, clarification, out-of-scope, prompt injection và calculator tests đạt tiêu chí đã định trước.
- [ ] Blind test chạy sau khi freeze; báo cáo cả lỗi và uncertainty, không che giấu kết quả xấu.
- [ ] Căn cứ pháp luật hiển thị được, có ngày xác minh; có cơ chế ngừng trả lời khi nguồn thiếu hoặc không đáng tin cậy.
- [ ] Không lưu lộ dữ liệu nhạy cảm; có versioning và rollback.
- [ ] README, benchmark, research questions, limitations và hướng dẫn chạy hoàn chỉnh.

## 7. Thứ tự ưu tiên thực tế

1. **Legal correctness:** nguồn hiện hành, lịch sử hiệu lực, cấu trúc điều khoản và temporal retrieval.
2. **Evaluation integrity:** dev/blind test, annotation, chống leakage, Oracle Context.
3. **Evidence safety:** query clarification, citation entailment, điều kiện/ngoại lệ, abstention.
4. **ML optimization:** hybrid retrieval, hard negatives, conditional fine-tuning, ablation.
5. **Usability và reproducibility:** calculator, demo, security, versioning, báo cáo nghiên cứu.

> **Kết luận:** Không cần thay toàn bộ stack hiện tại. Cần thay cách quản lý tri thức pháp lý, xây dựng đánh giá và quyết định huấn luyện. Thành công của dự án phải dựa trên bằng chứng thực nghiệm và chất lượng căn cứ, không phải số model đã fine-tune.
