# Checklist bản vá v2.1 — Temporal and Evidence-Aware Legal RAG

**Mục đích:** Bổ sung các điểm còn thiếu sau khi review hai tài liệu v2 ngày 19/12/2026. Đây là bản vá, không thay thế toàn bộ kiến trúc hoặc timeline 45 ngày.

**Tài liệu áp dụng:** `01_architecture_and_data_strategy(1).md`, `02_daily_execution_plan_45d(1).md`.

**Ràng buộc giữ nguyên:** 45 ngày mục tiêu; Kaggle Free + 200 CU Colab; Qwen2.5-7B-Instruct, BGE-M3, BGE-Reranker-v2-m3, BM25, Qdrant, FastAPI, Gradio. Fine-tuning có điều kiện theo thực nghiệm. Sản phẩm là prototype nghiên cứu nếu chưa được chuyên gia pháp lý thẩm định.

## 1. Backlog cần sửa

| ID | Hạng mục | Ưu tiên | Vị trí sửa chính |
|---|---|---|---|
| V21-01 | Phân bổ lại việc tạo Golden Dataset | P0 | Architecture §4; Daily D2–D19 |
| V21-02 | Teacher model và kiểm duyệt độc lập | P1 | Architecture §4.3; Daily D26–D32 |
| V21-03 | Semantic Verifier cụ thể và sửa thứ tự phụ thuộc | P0 | Architecture §5.3; Daily D16–D26, D32, D36–D37 |
| V21-04 | Ablation cô lập thành phần và blind comparison | P1 | Architecture §6.1–6.4; Daily D23–D24, D39, D43 |
| V21-05 | Temporal edge cases và độ phủ lịch sử | P1 (P0 nếu mở hỗ trợ lịch sử) | Architecture §2–3, §5.1; Daily D2, D8, D20–D21 |
| V21-06 | BM25 tiếng Việt và exact lookup | P1 | Architecture §5.1; Daily D12–D13, D23 |
| V21-07 | Đồng bộ ngân sách và kiểm soát throughput | P1 | Architecture §7; Daily sơ đồ, bảng CU, D26–D35 |
| V21-08 | Release Gate và cập nhật pháp luật định kỳ | P0 cho gate; P1 cho lịch cập nhật | Architecture §3.5, §9; Daily D1, D41, D43–D45 |

P0: cần chốt thiết kế trước khi thực hiện bước phụ thuộc hoặc release. P1: cần hoàn thiện trong quá trình triển khai. Không cần trì hoãn Day 1 để hoàn thành mọi P1.

## 2. V21-01 — Golden Dataset và tính khả thi của gán nhãn

**Vấn đề:** D17–D18 dự kiến tạo 350–500 câu trong hai ngày. Với giả định 8 phút/câu, riêng việc biên soạn và rà soát ban đầu cần khoảng 47–67 giờ, chưa gồm kiểm duyệt độc lập. Đây là giả định lập kế hoạch, không phải throughput đã đo.

### Việc cần sửa

- [ ] Tạo annotation guideline sơ bộ ngay D2–D3; hoàn thiện sau khi có corpus pilot, trước khi sinh training data.
- [ ] Bắt đầu viết câu hỏi và nhãn theo từng chủ đề ngay khi nguồn tương ứng được xác minh; dành các block thời gian từ D4–D18 thay vì dồn cuối giai đoạn.
- [ ] Pilot 20–30 câu để đo thời gian/câu, mức độ khó và tỷ lệ nhãn phải sửa; điều chỉnh workload theo số đo thực tế.
- [ ] Đặt quy mô MVP tham khảo: Dev 120, Blind 120, Adversarial/Temporal 60 (tổng 300). Ở 8 phút/câu cần khoảng 40 giờ. Giảm phạm vi hoặc quy mô có kiểm soát nếu không đủ người duyệt; không gộp Dev và Blind.
- [ ] Phân tầng theo topic, độ khó, single/multi-evidence, phiên bản luật và expected action; quy định số lượng tối thiểu từng nhóm trước khi đánh giá.
- [ ] Chốt scenario group, paraphrase family và held-out provisions trước synthetic generation; khóa hash và version của blind suite. Chỉ sử dụng dữ liệu Dev cho tuning.
- [ ] Tách adversarial development cases dùng sửa lỗi khỏi adversarial release cases giữ kín. Không dùng cùng các ca đã sửa để tuyên bố khả năng tổng quát hóa.
- [ ] Blind test do chính tác giả xây dựng không tương đương đánh giá độc lập. Ghi rõ ai gán nhãn, ai duyệt, trạng thái review và các hạn chế.
- [ ] Nếu có người am hiểu luật hỗ trợ, ưu tiên duyệt các ca chuyển tiếp, tính toán, ngoại lệ và tranh chấp; ghi nhận bất đồng nhãn.

**DoD:** Có annotation guideline, split manifest, thống kê phân tầng, audit trùng lặp, review status và lịch gán nhãn khả thi. Không tuyên bố 0% semantic leakage chỉ dựa trên một ngưỡng similarity.

## 3. V21-02 — Teacher model và chất lượng synthetic data

**Vấn đề:** v2 đã quy định provenance và validation gates nhưng chưa chọn cách sinh dữ liệu và validator đủ độc lập. Dùng cùng một model để sinh, chấm và học lại có thể củng cố lỗi.

### Việc cần sửa

- [ ] Chốt vai trò: student = Qwen2.5-7B-Instruct; teacher = model sinh dữ liệu được chọn qua pilot; validator = NLI/LLM judge hoặc rule engine được kiểm định; gold label = người duyệt.
- [ ] Thử 100–200 mẫu với teacher khả dụng trên Kaggle; nếu chấp nhận API bên ngoài, ghi rõ đây là phụ thuộc tùy chọn, không mặc định miễn phí hay full open-source end-to-end.
- [ ] So sánh teacher theo factual correctness, evidence completeness, citation validity, clarify/abstain, độ tự nhiên, tokens/s, GPU hours và chi phí.
- [ ] Nếu chỉ có student làm teacher, ghi nhận đây là self-training, tăng tỷ lệ kiểm duyệt độc lập và không coi self-judgment là ground truth.
- [ ] Gắn `teacher_model_revision`, `generation_config`, `prompt_version`, `source_version_ids`, `validation_scores`, `review_status` và seed khi phù hợp.
- [ ] Dùng calculator/reference rules đã kiểm chứng cho mẫu tính toán hoặc hoãn loại mẫu này đến khi rule sẵn sàng; không dùng phép tính LLM làm đáp án chuẩn.
- [ ] Chia SFT train/val theo scenario group, audit các positive/negative và loại paraphrase gần trùng giữa splits; giữ cả nguồn bằng chứng thay thế.
- [ ] Với API tùy chọn, chỉ gửi văn bản công khai và tình huống giả lập, không gửi hồ sơ thật; kiểm tra điều khoản sử dụng dữ liệu đầu ra.

**DoD:** `docs/teacher_selection.md`, báo cáo pilot, dữ liệu có provenance và pass rate từng gate. Chỉ mở full generation khi pilot đạt tiêu chí đã chốt; không bắt buộc sinh đủ hàng nghìn mẫu nếu chất lượng hoặc quota không đáp ứng.

## 4. V21-03 — Claim Verifier và thứ tự phụ thuộc

**Vấn đề:** D32 cần kiểm tra semantic support và ngoại lệ nhưng D36 mới xây dựng Semantic Verifier. L3/L4 hiện chỉ mô tả chức năng, chưa có phương pháp và bộ kiểm định cụ thể.

### Thiết kế đề xuất

```mermaid
flowchart TD
    A[Structured claims and evidence IDs] --> B[L1-L2 deterministic checks]
    B --> C[L3 semantic support prototype]
    C --> D[L4 conditions and exceptions checks]
    D --> E{Safety gate}
    E -->|Supported| F[Render verified answer]
    E -->|Repairable| G[One bounded repair and reverify]
    E -->|Missing facts| H[Clarify]
    E -->|Insufficient evidence| I[Abstain or escalate]
```

- [ ] L1: validate full ID, evidence membership, source identity và exact quote nếu có.
- [ ] L2: validate version, khoảng hiệu lực và điều kiện áp dụng theo temporal resolution; không chỉ kiểm tra ngày hiện tại.
- [ ] L3: thử NLI đa ngôn ngữ hoặc LLM-as-a-Judge có rubric rõ. Input gồm atomic claim, facts và một hoặc nhiều đoạn nguyên văn; output `supported / contradicted / insufficient`. Không giả định NLI đã hiểu luật tiếng Việt.
- [ ] L4: rule-based checks cho một số điều kiện/ngoại lệ MVP + reference graph + retrieval bổ sung có giới hạn. Nếu thiếu chứng cứ về ngoại lệ quan trọng, abstain; không coi kiểm tra này là đầy đủ mọi ngoại lệ pháp lý.
- [ ] Thêm `claim_id`, `evidence_version_ids`, `verdict`, `reason_code` cho mỗi claim. Không để phần văn xuôi cuối cùng chứa claim mới chưa qua verifier; render từ claims đã kiểm chứng hoặc kiểm tra lại toàn bộ answer.
- [ ] Dùng tập verifier validation do người duyệt, gồm đúng nguồn sai kết luận, thiếu điều kiện, sai phiên bản, multi-evidence, số học và nguồn không liên quan. Báo cáo confusion matrix, false-support rate và false-rejection rate; chốt threshold trên Dev.
- [ ] Tách verifier dùng lọc synthetic data khỏi ground truth dùng chấm test. Tránh dùng duy nhất một judge để vừa chọn model vừa xác nhận chất lượng của nó.
- [ ] Đưa prototype L3/L4 và calculator rule tối thiểu lên trước D26/D32; D36–D37 dành cho tích hợp và hardening. Nếu không đủ thời gian, bỏ mẫu SFT phụ thuộc validator/rule chưa sẵn sàng hoặc skip SFT.
- [ ] Kiểm chứng lại sau một vòng repair; không stream kết luận pháp lý chưa được duyệt. Nếu vẫn fail, trả clarify/abstain/escalate.

**DoD:** Verifier prototype sẵn sàng trước sinh dữ liệu quy mô lớn; có test suite độc lập, policy khi không chắc chắn, evidence trace và kiểm thử end-to-end. Không quảng cáo verifier bảo đảm không hallucination.

## 5. V21-04 — Ablation và protocol đánh giá

**Vấn đề:** E5 gộp Parent-Child và Reference Expansion; E11 gộp Router, Verifier, Calculator. RQ2 chưa cô lập Legal-aware Chunking; RQ4 chưa đo riêng tác động của Verifier.

### Ma trận bổ sung (không thay thế E0–E11)

| ID | Cặp so sánh | Metric chính |
|---|---|---|
| E5a | Fixed-size vs legal-aware chunks; giữ encoder/retrieval cố định | Evidence coverage, Recall@k |
| E5b | Cùng legal-aware index: parent expansion off/on | Multi-evidence coverage, context tokens |
| E5c | Cùng E5b: reference expansion off/on | Coverage, latency |
| E6a | Temporal filter off/on trên cùng versioned corpus | Temporal accuracy, historical coverage |
| E11a/b | Full pipeline không/có verifier; giữ generator và input cố định | Critical errors, false refusal, answer coverage |
| E11c | Calculator off/on trên nhóm câu tính toán; giữ điều kiện đầu vào | Numerical correctness, latency |
| E11d (tùy chọn) | Router off/on trên nhóm thiếu dữ kiện và ngoài phạm vi | Action correctness, inappropriate answers |

- [ ] Chạy retrieval-only cho ablation retrieval để tiết kiệm GPU; chỉ chạy full generation cho cấu hình cần trả lời RQ.
- [ ] So sánh chunking với cùng corpus snapshot, cùng bộ gold provision IDs, budget context tương đương; không so theo chunk ID khác nhau giữa hai index.
- [ ] Định nghĩa rõ Recall@k là recall evidence hay hit rate; All-Required-Evidence Coverage là tỷ lệ câu có ít nhất một bộ evidence hợp lệ đầy đủ. Tách câu không yêu cầu evidence khỏi mẫu số tương ứng.
- [ ] Ghi lại prompt, seed/config, max context, model revision và retrieval parameters; report latency/tokens để tránh so sánh cấu hình có ngân sách context quá khác nhau.
- [ ] Freeze cả baseline so sánh và final system trước D43. Chạy trên cùng Blind Test nếu muốn paired bootstrap CI; không tune dựa trên kết quả blind. Nếu có nhóm paraphrase, bootstrap theo scenario group khi phù hợp.
- [ ] Đo answer coverage và correctness trên các câu đã trả lời, đồng thời báo cáo correctness/action success trên toàn tập để tránh model đạt precision cao chỉ bằng từ chối mọi câu.
- [ ] Chốt cách chấm key facts, citation entailment, critical errors và adjudication trước blind run; báo cáo kết quả âm và uncertainty.

**DoD:** Mỗi RQ có ít nhất một cặp đối chứng phù hợp; các experiment chưa chạy được ghi `not run` kèm lý do thay vì điền số liệu giả định.

## 6. V21-05 — Temporal edge cases và historical scope

**Vấn đề:** Một `applicable_date` duy nhất không biểu diễn được mọi sự kiện kéo dài qua nhiều giai đoạn hiệu lực. Temporal filter cần nhất quán giữa Dense, BM25 và expansion.

- [ ] Khai báo `supported_from`, `supported_to` hoặc các khoảng coverage theo từng topic trong manifest; nếu hỏi ngoài coverage → abstain/escalate hoặc giải thích giới hạn.
- [ ] Giữ quy ước `valid_to` loại trừ. Dùng kiểu ngày rõ ràng, test cả giá trị null, ngày bắt đầu/kết thúc, văn bản chưa có hiệu lực và phiên bản thay thế.
- [ ] Áp dụng candidate filtering trước Top-K ở Dense và BM25; nếu thư viện lexical không hỗ trợ filter trực tiếp, xếp hạng trên tập ứng viên hợp lệ hoặc benchmark cách thay thế không làm mất recall.
- [ ] Reference graph resolve target version theo thời điểm và quy tắc chuyển tiếp; không dùng target version cố định cho mọi query. Giữ nguồn chuyển tiếp có liên quan dù quy tắc lọc thông thường không đủ.
- [ ] Cho phép biểu diễn `event_start`, `event_end` và danh sách khoảng áp dụng khi cần; MVP có thể abstain/escalate với trường hợp nhiều giai đoạn chưa hỗ trợ thay vì đoán.
- [ ] Với câu đa chủ đề, chỉ trả lời phần có đủ căn cứ và nêu rõ phần chưa hỗ trợ; không dùng phần trả lời hợp lệ để suy ra toàn bộ tình huống hợp lệ.
- [ ] Tách `last_verified_at` thực tế khỏi ngày hiệu lực. Giá trị ngày xác minh trong schema ví dụ không phải bằng chứng rằng nguồn đã được xác minh.
- [ ] Kiểm tra uniqueness của point IDs: nếu một provision version sinh nhiều chunk, tạo `chunk_id` ổn định và UUIDv5 từ `version_id + chunk_id` thay vì chỉ `version_id` để tránh ghi đè.

**Test tối thiểu:** trước/đúng/sau mốc hiệu lực; sửa một khoản; luật đã ban hành nhưng chưa hiệu lực; khoảng lịch sử thiếu dữ liệu; sự kiện kéo dài qua nhiều phiên bản; cross-reference thay đổi; thiếu ngày; quy định chuyển tiếp; query đa chủ đề; Dense/BM25/expansion không đưa nhầm phiên bản vào evidence.

**DoD:** Temporal regression tests và scope coverage manifest hoàn chỉnh cho chủ đề được bật. Những ca không giải quyết chắc chắn phải có hành vi an toàn.

## 7. V21-06 — BM25 tiếng Việt và exact legal lookup

- [ ] Benchmark whitespace, word segmentation tiếng Việt và word/character n-grams trên cùng Dev set; lưu tokenizer config theo index version.
- [ ] Chuẩn hóa Unicode, viết hoa/thường, ký hiệu số hiệu văn bản, viết tắt; giữ bản nguyên văn riêng. Không bỏ dấu tiếng Việt mặc định nếu chưa đo tác động.
- [ ] Tạo glossary nhỏ cho truy vấn đời thường (nghỉ ngang, tăng ca, đuổi việc, BHTN); không coi mọi từ đồng nghĩa là tương đương pháp lý trong mọi tình huống.
- [ ] Xây exact lookup cho số hiệu văn bản, Điều/Khoản/Điểm. Nếu số điều mơ hồ hoặc có nhiều văn bản tương ứng, clarify hoặc retrieve các ứng viên hợp lệ; vẫn áp dụng temporal rules.
- [ ] Giữ original query song song rewritten query, hợp nhất/dedup evidence IDs và đo tỷ lệ rewrite làm mất ngày, số tiền, điều kiện.
- [ ] Khi đổi dense encoder chỉ re-index dense collection tương ứng; nếu chỉ đổi reranker thì không cần tạo lại dense vectors. BM25 được tái tạo khi corpus/tokenizer thay đổi.

**DoD:** Có lexical benchmark, tokenizer đã chọn dựa trên Dev, test truy vấn chính xác số hiệu/điều khoản và index compatibility.

## 8. V21-07 — Compute budget và throughput

### Nguồn ngân sách chuẩn duy nhất

| Nhóm | Trần CU |
|---|---:|
| Pilot (mọi pilot cộng lại) | 10 |
| Embedding training | 20 |
| Reranker training | 20 |
| QLoRA v1 | 45 |
| QLoRA v2 (tùy chọn) | 25 |
| Eval và export | 20 |
| Buffer | 60 |
| **Tổng** | **200** |

- [ ] Đồng bộ bảng trên giữa architecture, daily plan và sơ đồ Mermaid. Tổng các khoản ngoài buffer là 140 CU. D28/D33 pilot tính vào pilot pool, không cộng lại vào training; D35 export tính vào eval/export pool.
- [ ] Sửa các cap giai đoạn và D35 để không double count hoặc vượt trần. Buffer chỉ sử dụng khi có quyết định ghi log; số CU còn lại là số đo thực tế, không phải con số cố định.
- [ ] Xác nhận quota và tốc độ tiêu CU tại thời điểm chạy. T4 x2 không phải một GPU 32GB; fp16 trên T4, bf16 khi phần cứng hỗ trợ. Không giả định L4/A100 luôn sẵn có.
- [ ] Đo throughput pilot cho synthetic generation, training, verifier và inference; dự trù cả prompt/prefill, reranking, upload, checkpoint, eval và retries.
- [ ] Thêm budget Kaggle theo tuần; giảm số mẫu hoặc experiment tùy chọn khi không đủ GPU hours. Không mặc định Kaggle miễn phí đồng nghĩa tài nguyên vô hạn.
- [ ] Kiểm tra local RAM, VRAM, disk, CPU và benchmark GGUF sớm bằng model base (D11–D16 hoặc khi rảnh), tránh đến D42 mới phát hiện không chạy được.
- [ ] Sửa Gate B: audit dữ liệu diễn ra sau pilot D26–D27 và trước D28/D29; D25 chỉ quyết định hướng xử lý bottleneck. Chỉ mở Gate C sau khi có so sánh cùng retriever/context với base generator, kể cả khi bỏ E9.

Log đề xuất: `run_id, day, stage, model_revision, hardware, started_at, ended_at, gpu_hours, input_tokens, output_tokens, tokens_per_second, peak_vram_mb, cu_before, cu_after, cu_used, artifact_path, status`.

**DoD:** Có cost ledger thực tế, budget stop/checkpoint policy và dự báo số giờ còn lại. Tổng CU không vượt 200 trong phạm vi ngân sách đã xác định; nếu gói cấp CU theo tháng, ghi rõ chu kỳ nhưng không tự giả định có thêm CU.

## 9. V21-08 — Release Gate và cập nhật dữ liệu định kỳ

### Release protocol

- [ ] Trước D43, ghi `configs/release_criteria.yaml` với metric targets, minimum prototype gates, safety tests, scope và cách xử lý khi fail. Không đổi tiêu chí sau khi nhìn blind results.
- [ ] Phân biệt 3 cấp: (1) báo cáo nghiên cứu dù kết quả âm; (2) prototype có phạm vi giới hạn; (3) dịch vụ công khai. Không tự động chuyển từ (2) sang (3) chỉ vì benchmark tốt.
- [ ] Các gate kỹ thuật tối thiểu cho demo tương tác: citation IDs hợp lệ, temporal/critical safety suite pass theo tiêu chí định trước, tool deterministic tests pass, không lộ dữ liệu nhạy cảm và session isolation hoạt động. Zero observed critical errors không chứng minh rủi ro bằng 0.
- [ ] Các ngưỡng nghiên cứu trong v2 (Recall@5 ≥90%, entailment precision ≥95%, temporal accuracy ≥98%, correctness ≥90%...) là mục tiêu tham khảo. Chốt minimum thresholds riêng theo dữ liệu pilot trước blind test; ghi mẫu số và uncertainty.
- [ ] Nếu fail safety, không public interactive legal advice; có thể công bố code/report hoặc demo offline giới hạn, minh bạch lỗi. Public service cần thêm thẩm định pháp lý độc lập, vận hành và đánh giá bảo mật.
- [ ] Nếu sau blind test phải sửa lỗi, lưu kết quả release cũ và sử dụng bộ test holdout mới cho lần đánh giá xác nhận tiếp theo.

### Cập nhật luật

- [ ] Thêm job kiểm tra nguồn định kỳ (ví dụ hằng tuần bằng GitHub Actions; tần suất điều chỉnh theo nhu cầu và chính sách nguồn).
- [ ] Job chỉ tạo snapshot/diff và báo cáo chờ review; không tự quyết định hiệu lực hoặc tự publish. Có manual trigger và fallback tải thủ công.
- [ ] Khi approve: staging index + regression suite + atomic promotion (đồng bộ dense, BM25, doc store, graph, calculator rules) + cache invalidation. Rollback về cùng bộ version nhất quán.
- [ ] Có stale-source policy: hiển thị ngày kiểm tra gần nhất; nếu quá hạn xác minh hoặc nguồn không truy cập được, hạ mức khẳng định/abstain với câu phụ thuộc dữ liệu mới.

**DoD:** Có release criteria đóng băng trước test, biên bản quyết định release, workflow kiểm tra cập nhật và ít nhất một update/rollback simulation pass. Chưa cần production automation phức tạp.

## 10. Bản vá timeline 45 ngày (không tăng scope)

| Giai đoạn | Điều chỉnh so với v2 |
|---|---|
| D1–D3 | Repo, CI, manifest, scope history, guideline sơ bộ và budget ledger; pilot gán nhãn. |
| D4–D10 | Parser/versioning/graph; bắt đầu gán nhãn theo văn bản đã xác minh; theo dõi workload. |
| D11–D16 | Baseline, lexical benchmark, exact lookup, L1/L2, chuẩn bị prototype semantic verifier; tiếp tục gán nhãn. |
| D17–D19 | Hoàn tất và khóa splits, evaluator, E0/Oracle; không bắt buộc đạt số lượng nếu chất lượng nhãn không đảm bảo. |
| D20–D25 | Temporal edge tests, ablation retrieval, verifier pilot và Gate A; kiểm tra khả thi SFT/calculator. |
| D26–D30 | Teacher pilot, audit, Gate B theo từng model; train có điều kiện, re-index chỉ khi đổi encoder/corpus; so sánh base generator trên retriever tốt nhất. |
| D31–D35 | Gate C, SFT pilot/validation với verifier đã có; QLoRA v1 nếu cần; v2 là tùy chọn; export và kiểm tra quantization. |
| D36–D39 | Hardening verifier, calculator, safety gate và ablation full system. |
| D40–D42 | API/UI, privacy/security, update/rollback, local benchmark; chốt release criteria và các cấu hình đối chứng. |
| D43–D45 | Freeze baseline + final; blind evaluation, báo cáo, release theo gate. |

**Quy tắc khi trễ:** bỏ QLoRA v2 → bỏ unified tuning/experiment phụ → bỏ fine-tuning không chứng minh cần thiết → thu hẹp chủ đề (ưu tiên contract, wage/OT, leave, termination; BHXH/BHTN chỉ mở khi đủ nguồn) → giảm deployment nâng cao. Không cắt blind test độc lập, kiểm chứng nguồn, privacy hay safety gate. Nếu vẫn không đủ 45 ngày, báo cáo prototype giới hạn hoặc kéo dài tiến độ thay vì giảm tiêu chuẩn an toàn.

## 11. Checklist chốt trước khi bắt đầu

- [ ] Hai file v2 cập nhật tham chiếu V21-01–V21-08, không còn mâu thuẫn về dependency hoặc ngân sách.
- [ ] Phạm vi MVP và khoảng lịch sử dự kiến được khai báo; danh mục luật phải được xác minh khi ingestion.
- [ ] Timeline có block gán nhãn và pilot; verifier prototype xuất hiện trước synthetic validation.
- [ ] Teacher selection, split protocol, ablation và release gate có tiêu chí đo lường.
- [ ] Các hạng mục optional có điều kiện skip rõ ràng; không cố train chỉ để hoàn thành checklist.

## 12. Giới hạn của bản review

Bản vá dựa trên hai tài liệu thiết kế v2 và lần review trước, không phải kết quả audit code, benchmark thực tế hay xác nhận pháp lý. Các quy mô dataset, lịch chạy, metric targets và phân bổ công việc là đề xuất cần kiểm chứng bằng pilot. Không cần viết lại toàn bộ thành v3: có thể bắt đầu Day 1 và xử lý từng mục trước bước phụ thuộc tương ứng.
