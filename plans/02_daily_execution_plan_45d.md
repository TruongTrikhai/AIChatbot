# Kế hoạch Triển khai 45 Ngày v2.1: Temporal and Evidence-Aware Legal RAG

> **Phiên bản:** v2.1 (19/12/2026 — Đã tích hợp `F01`–`F17` và bản vá `V21-01`–`V21-08`)  
> **Thư mục làm việc:** `D:\Chatbot`  
> **Stack ổn định:** `Qwen/Qwen2.5-7B-Instruct` + `BAAI/bge-m3` + `BAAI/bge-reranker-v2-m3` + `VN BM25` + `Qdrant` + `FastAPI` + `Gradio`  
> **Tài nguyên:** Kaggle Free (`T4 x2` — 2 GPU 16GB độc lập, `fp16`, có weekly budget) + Google Colab (`200 Compute Units`, nguồn ngân sách chuẩn duy nhất bên dưới)

> [!IMPORTANT]
> **Quy tắc khi trễ tiến độ (Scope-Cut Order — V21-08):**
> Bỏ theo thứ tự: `(1) QLoRA v2` → `(2) Unified BGE tuning / experiment phụ (E11d)` → `(3) Fine-tuning không chứng minh cần thiết` → `(4) Thu hẹp chủ đề (giữ lõi contract, wage/OT, leave, termination; BHXH/BHTN chỉ mở khi đủ nguồn)` → `(5) Giảm deployment nâng cao`.
> **TUYỆT ĐỐI KHÔNG CẮT:** Blind test độc lập, kiểm chứng nguồn (`V21-03`), temporal correctness (`V21-05`), privacy & safety gate (`F16`, `V21-08`). Nếu vẫn không đủ 45 ngày → công bố prototype giới hạn hoặc kéo dài tiến độ thay vì hạ tiêu chuẩn an toàn.

---

## 1. Sơ đồ Tổng quan 45 Ngày & Nguồn Ngân sách Chuẩn Duy nhất (V21-07)

```mermaid
flowchart LR
    B1["D1-D10<br/>Sources, Parser, Temporal<br/>& Gán nhãn Block 1<br/>(0 CU - Local)"] --> B2["D11-D19<br/>Baseline, VN BM25, Early Local GGUF<br/>Gán nhãn Block 2 & Khóa Split<br/>(0 CU - Kaggle)"]
    B2 --> B3["D20-D25<br/>Temporal Edge Tests, Ablation<br/>Verifier Prototype & Gate A<br/>(0 CU - Kaggle)"]
    B3 --> B4["D26-D30<br/>Teacher Pilot, Audit & Gate B<br/>(Pool: Pilot + Emb≤20 + Rerank≤20)"]
    B4 --> B5["D31-D35<br/>Gate C, SFT, QLoRA v1/v2 & Export<br/>(Pool: Pilot + v1≤45 + v2≤25 + Export)"]
    B5 --> B6["D36-D42<br/>Verifier Hardening, Tools, FastAPI<br/>Weekly Update & Release Criteria<br/>(0 CU - Local/Kaggle)"]
    B6 --> B7["D43-D45<br/>Freeze Baseline+Final, Blind Eval<br/>Report & Tiered Release<br/>(Từ Pool Eval/Export≤20)"]
```

### Bảng Trần 200 CU Duy nhất (Single Source of Truth — Không Double-Count)

| Nhóm ngân sách | Trần CU | Giai đoạn rút quỹ |
| :--- | :---: | :--- |
| **Pilot pool (mọi pilot & dry-run cộng lại)** | **10 CU** | D28 pilot throughput/VRAM + D33 dry-run 50 steps *(không cộng lại vào training)* |
| **Embedding training** *(Gate B)* | **20 CU** | D28 *(chỉ chạy nếu Gate B mở cho Embedding)* |
| **Reranker training** *(Gate B)* | **20 CU** | D29 *(chỉ chạy nếu Gate B mở cho Reranker)* |
| **QLoRA v1** *(Gate C)* | **45 CU** | D34 *(chỉ chạy nếu Gate C mở)* |
| **QLoRA v2** *(Gate D — P2, Tùy chọn)* | **25 CU** | D35 *(chỉ chạy nếu Gate D mở)* |
| **Eval & Export** *(bao gồm merge/GGUF D35)* | **20 CU** | D35 export/verify quantize + eval Colab nếu cần |
| **Tổng chủ động (Active Cap)** | **140 CU** | Trần mặc định cho toàn dự án |
| **Buffer (Dự phòng)** | **60 CU** | Chỉ rút khi có quyết định ghi log lý do |
| **TỔNG CỘNG** | **200 CU** | Ghi log từng run vào `logs/compute_budget.csv` |

*Schema bắt buộc cho `logs/compute_budget.csv`:*  
`run_id, day, stage, model_revision, hardware, started_at, ended_at, gpu_hours, input_tokens, output_tokens, tokens_per_second, peak_vram_mb, cu_before, cu_after, cu_used, artifact_path, status`

*Quản lý Kaggle Weekly Budget:* Theo dõi số giờ GPU còn lại thực tế đầu mỗi tuần (dự trù cả prefill, reranking, upload, eval & retries); giảm mẫu synthetic hoặc bỏ experiment phụ nếu gần chạm trần tuần.

---

## Giai đoạn 1 (D1 – D10): Nguồn Pháp luật, Temporal Schema, Parser & Block Gán nhãn 1
*Môi trường: Local (`D:\Chatbot`) — Tiêu tốn: **0 CU Colab***

| Ngày | Backlog | Công việc chi tiết | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :--- |
| **D1** | F01, F15, V21-07, V21-08 | Khởi tạo cấu trúc repo `D:\Chatbot`, lockfile/pin versions, `.gitignore` (cấm secrets), `logs/compute_budget.csv` (đủ schema V21-07), GitHub CI (unit test) và skeleton workflow kiểm tra nguồn định kỳ (GitHub Actions). | Repo sạch trên GitHub, môi trường tái lập được, có cost ledger & CI skeleton. |
| **D2** | F01, F02, V21-01, V21-05 | Đối chiếu trực tiếp nguồn chính thống (`vbpl.vn`, `vanban.chinhphu.vn`) cho danh mục văn bản hiện hành + lịch sử (`BLLĐ 2019`, `NĐ 145/2020`, `NĐ 12/2022`, `NĐ 293/2025` + `74/2024`, `Luật BHXH 2024`, `Luật Việc làm 74/2025` + `38/2013`, `ATVSLĐ 2015`). Khai báo `supported_from`, `supported_to` theo từng chủ đề trong `legal_manifest.yaml`. **Soạn Annotation Guideline sơ bộ (`docs/annotation_guideline.md`).** | Manifest có URL gốc, mốc hiệu lực, khoảng coverage từng topic, ngày xác minh thực tế; có guideline sơ bộ. |
| **D3** | F01, F04, V21-01 | Xây dựng `src/ingestion/crawler.py` (retry, timeout, rate limit, raw snapshot, `content_hash`, manual fallback) và tải **100% required documents in approved manifest**. Chạy **Annotation Pilot 20–30 câu** đầu tiên để đo thời gian/câu, độ khó và tỷ lệ sửa nhãn. | Đủ raw snapshots kèm hash + báo cáo Annotation Pilot để hiệu chỉnh workload D4–D18. |
| **D4** | F03, V21-01 | Xây dựng `src/ingestion/legal_parser.py` tách `Phần -> Chương -> Mục -> Điều -> Khoản -> Điểm`, tách riêng `verbatim_text` khỏi `embedding_text`, hỗ trợ điều bổ sung (`35a`), đoạn dẫn nhập & đa dạng numbering. **Block gán nhãn 1 (~25 câu nhóm `contract_probation`).** | Parse thành công nhóm BLLĐ 2019 & Nghị định; có 25 câu gán nhãn đầu tiên. |
| **D5** | F03, V21-01 | Mở rộng parser cho Luật BHXH 2024, Luật Việc làm 2025/2013, Luật ATVSLĐ (bảng biểu, phụ lục mức lương tối thiểu, điều khoản chuyển tiếp). **Block gán nhãn 2 (~25 câu nhóm `wage_overtime`).** | Parse thành công 100% văn bản trong manifest; hoàn tất ~50 câu gán nhãn. |
| **D6** | F03, V21-01 | Tạo **golden parser fixtures** & `tests/test_legal_parser.py` (số Điều, thứ tự liên tục, thiếu/trùng, phân cấp, bảo toàn bảng biểu, tái dựng văn bản). **Block gán nhãn 3 (~25 câu nhóm `leave`).** | `pytest` pass 100% + Parser Completeness Report; hoàn tất ~75 câu gán nhãn. |
| **D7** | F02, F03, V21-01, V21-05 | Xây dựng `src/ingestion/chunker.py` áp dụng Temporal Schema (`provision_id`, `version_id`, `chunk_id`, `valid_from`, `valid_to` loại trừ, `transitional_rules`, `last_verified_at` thực tế) và sinh **Qdrant Point ID bằng `UUIDv5(version_id + ":" + chunk_id)`**. **Block gán nhãn 4 (~30 câu nhóm `termination`).** | Chunker không bao giờ ghi đè chunk anh em hay version cũ; hoàn tất ~105 câu gán nhãn. |
| **D8** | F03, V21-01, V21-05 | Xây dựng `src/ingestion/reference_graph.py` (JSON/SQLite): trỏ tới `target_provision_id` để **resolve `target_version_id` động theo thời điểm & quy tắc chuyển tiếp**, gắn `reference_type` & `resolve_status`. **Block gán nhãn 5 (~25 câu nhóm `social_insurance` nếu bật).** | Reference graph + báo cáo `unresolved`/orphan references; hoàn tất ~130 câu. |
| **D9** | F04, V21-01 | Xây dựng `src/ingestion/updater.py` (provision-level diff theo `content_hash`, báo cáo review queue) và test mô phỏng sửa 1 Khoản. **Block gán nhãn 6 (~25 câu nhóm `unemployment_insurance` & historical).** | Update diff simulation pass; hoàn tất ~155 câu. |
| **D10** | F02, F15, V21-01 | Xuất `data/processed/corpus_v1.jsonl` (versioned + hash), chạy EDA lỗi font/token, upload lên HF Dataset (Private)/Kaggle. Hoàn thiện **Annotation Guideline bản chính thức** sau khi đã có corpus hoàn chỉnh. | Corpus `v1` sạch trên Cloud; guideline hoàn chỉnh trước giai đoạn khóa split. |

---

## Giai đoạn 2 (D11 – D19): Baseline Hybrid RAG, VN BM25, Early Local Benchmark & Khóa Split
*Môi trường: Local + Kaggle Free (`T4` / `T4 x2`, `fp16`, kiểm soát VRAM 16GB/GPU) — Tiêu tốn: **0 CU Colab***

| Ngày | Backlog | Công việc chi tiết | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :--- |
| **D11** | F05, V21-01, V21-07 | Chốt `configs/heldout_provisions.json` & danh sách phân tầng tối thiểu từng nhóm. **Early Local Benchmark (V21-07):** Kiểm tra RAM/VRAM/CPU/Disk máy local và chạy thử GGUF của **`Qwen2.5-7B-Instruct` gốc** (Ollama/llama.cpp) để biết sớm tốc độ thực tế. **Block gán nhãn 7 (~25 câu multi-evidence).** | Báo cáo năng lực máy local chạy 7B GGUF; ~180 câu gán nhãn. |
| **D12** | F06, V21-05, V21-06 | Tạo Qdrant collection versioned (`UUIDv5` point IDs) với Dense `BAAI/bge-m3` (`fp16` trên Kaggle). Dựng riêng **BM25 tiếng Việt** (thử 3 tokenizer: whitespace, word segmentation, word/char n-grams; không bỏ dấu mặc định; chuẩn hóa số hiệu văn bản). **Block gán nhãn 8 (~25 câu clarify & out-of-scope).** | Dense Qdrant + 3 biến thể BM25 sẵn sàng benchmark; ~205 câu gán nhãn. |
| **D13** | F06, V21-06 | Xây dựng `src/rag/vector_store.py` (hỗ trợ `E1` BM25, `E2` Dense, `E3` Hybrid RRF) và **Exact Legal Lookup** (tra chính xác số hiệu văn bản, Điều/Khoản/Điểm; `clarify` nếu mơ hồ; vẫn áp dụng temporal filter). **Block gán nhãn 9 (~30 câu adversarial dev vs release).** | Chạy được E1/E2/E3 + Exact Lookup tests pass; ~235 câu. |
| **D14** | F03, F06 | Xây dựng `src/rag/reranker.py` (`BAAI/bge-reranker-v2-m3`, `fp16` — `E4`) và **Budgeted Adaptive Expansion** (`E5b`/`E5c`: tách riêng parent expansion & dynamic reference expansion, có `visited` set). **Block gán nhãn 10 (~30 câu temporal/chuyển tiếp).** | Reranker + expansion chạy ổn trong giới hạn 16GB/GPU T4; ~265 câu. |
| **D15** | F06, F09, V21-06 | Xây dựng Query Router v1 (6 actions) + Query Rewriter **giữ song song `original_query` + `rewritten_query`**, glossary đời thường nhỏ, đo tỷ lệ rewrite làm rơi ngày/số tiền/điều kiện. **Block gán nhãn 11 (~35 câu bù nhóm thiếu → đạt mục tiêu ~300 câu MVP).** | Đủ ~300 câu thô trải đều các tầng; router v1 & query rewrite preservation test pass. |
| **D16** | F10, V21-03 | Tích hợp **Citation Verification L1 & L2** (full ID, quote, version & temporal validity) + Structured Output Pydantic (`claim_id`, `evidence_version_ids`, `verdict`, `reason_code`) vào Baseline RAG với `Qwen2.5-7B-Instruct` gốc. **Chuẩn bị skeleton Prototype L3/L4 Verifier & Verifier Validation Set (40–60 ca lỗi mẫu).** | Baseline RAG v0 chạy end-to-end; có bộ ca kiểm định riêng cho Verifier. |
| **D17** | F05, V21-01 | Rà soát, gán `scenario_group_id` / paraphrase family, kiểm tra phân tầng tối thiểu và audit exact + semantic duplicate trên toàn bộ ~300 câu. Tách **Dev (120)**, **Blind Test (120)**, **Adversarial/Temporal (60: tách rõ Dev Adv vs Release Adv)**. *(Giảm quy mô có kiểm soát nếu chất lượng chưa đạt — không gộp Dev và Blind).* | Phân tầng đạt chuẩn; tách sạch Dev Adv và Release Adv. |
| **D18** | F05, V21-01 | **ĐÓNG BĂNG Blind Test & Release Adversarial** (`split_manifest.json` + SHA-256 hash + seed). Ghi rõ ai gán nhãn/duyệt, `review_status` và hạn chế (blind test tự gán nhãn ≠ đánh giá độc lập; không tuyên bố 0% semantic leakage từ 1 ngưỡng đơn lẻ). | Blind suite bị khóa hoàn toàn trước khi sinh bất kỳ dữ liệu train nào. |
| **D19** | F12, F14, V21-04 | Xây dựng `src/training/evaluator.py` (tách rõ `Evidence Recall@k` vs `Hit@k`, `All-Required-Evidence@10`, loại câu không cần evidence khỏi mẫu số retrieval, báo cáo song song Answer Coverage & Overall Success, paired bootstrap CI theo scenario group, P50/P95 latency). Chạy **E0 (No RAG)** và **Oracle Context (Gold Evidence + Base LLM)** trên Dev. | Có chẩn đoán rõ ràng biên độ lỗi **Retrieval** vs **Base Generator (Oracle)**. |

---

## Giai đoạn 3 (D20 – D25): Temporal Edge Cases, Verifier Prototype, Ablation & Gate A
*Môi trường: Local + Kaggle Free (`T4` / `T4 x2`) — Tiêu tốn: **0 CU Colab***

| Ngày | Backlog | Công việc chi tiết | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :--- |
| **D20** | F02, V21-05 | Cài đặt **Temporal Resolution** (`event_date` hoặc khoảng `event_start → event_end`, `query_date`, `applicable_date`), **Pre-filtered Temporal Retrieval** trước Top-K ở cả **Dense lẫn BM25**, dynamic target version trong Reference Graph, kiểm tra `[supported_from, supported_to]` và xử lý câu đa chủ đề. | `E6a` (Temporal filter ON) nhất quán trên Dense, BM25 & Expansion. |
| **D21** | F02, V21-05 | Chạy trọn bộ **Temporal Edge-Case Regression Suite**: trước/đúng/sau mốc hiệu lực, sửa 1 khoản, luật ban hành chưa hiệu lực, lịch sử thiếu dữ liệu, sự kiện kéo dài nhiều phiên bản, cross-ref thay đổi, thiếu ngày, quy định chuyển tiếp, câu đa chủ đề. | 100% temporal edge-case tests pass (hoặc abstain/escalate an toàn). |
| **D22** | F09 | Nâng cấp **Typed Multi-Turn Conversation State** (`contract_type`, `event_start/end`, `applicable_date`, `tenure`, `salary`, `worker_group`, `missing_facts`) cho phép người dùng sửa dữ kiện, bảo toàn temporal constraints và cách ly session. | Multi-turn & 6-action router tests pass. |
| **D23** | F06, F12, V21-04, V21-06 | Chạy **Retrieval-Only Ablation** trên Dev: benchmark 3 tokenizer BM25 (chọn tokenizer tối ưu gắn vào index version), chạy **E1, E2, E3, E4, E5a (Fixed-size vs Legal-aware trên cùng gold provision IDs & budget), E5b (Parent OFF/ON), E5c (Ref expansion OFF/ON), E6a (Temporal OFF/ON)**. | Bảng Retrieval Ablation đầy đủ (trả lời định lượng cho RQ1 & RQ2); chọn RRF/top-K trên Dev. |
| **D24** | F10, F11, V21-03 | **Hoàn thiện Prototype Semantic Verifier L3/L4** (thử NLI đa ngôn ngữ vs Rubric Judge; L4 rule MVP + ref graph) và **Calculator Rule tối thiểu** (OT / phép năm / trợ cấp) **TRƯỚC D26/D32**. Chạy kiểm định Verifier trên Verifier Validation Set (confusion matrix, false-support rate, false-rejection rate) và chốt ngưỡng trên Dev. | **Prototype L3/L4 & Calculator rule tối thiểu sẵn sàng làm validator** cho giai đoạn sinh dữ liệu. |
| **D25** | F12, V21-07 | Chạy full generation cho cấu hình E6 tốt nhất trên Dev, đối chiếu `E0` & `Oracle`, làm Dev Error Analysis và sửa lỗi corpus/rewrite/prompt nếu có. Lập **Biên bản Gate A** xác định hướng xử lý bottleneck (đánh giá khả thi SFT/calculator trước D26). | `docs/gate_decisions.md` hoàn thiện Gate A có bằng chứng số liệu. |

---

## Giai đoạn 4 (D26 – D35): Teacher Pilot, Conditional Fine-Tuning (Gate B, C, D) & Export
*Môi trường: Kaggle (`T4` / `T4 x2`, kiểm soát weekly quota) + Colab (`L4`/`A100`) — Rút từ Active Cap theo bảng chuẩn mục 1*

| Ngày | Backlog | Công việc chi tiết | Nền tảng & Pool CU | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :---: | :--- |
| **D26** | F07, F08, V21-02 | **Teacher Selection Pilot (100–200 mẫu):** So sánh teacher khả dụng trên Kaggle (hoặc API tùy chọn công khai, ghi rõ không mặc định open-source/free; nếu dùng student làm teacher thì ghi nhận self-training) theo factual correctness, citation validity, độ tự nhiên, `tokens/s`, GPU hours. Ghi quyết định vào `docs/teacher_selection.md`. | Kaggle (`T4 x2`, 0 CU) | `docs/teacher_selection.md` + kết quả pilot đạt ngưỡng mới mở full generation. |
| **D27** | F07, F08, V21-02 | Sinh tập **Retriever Train** (multi-positive, trừ `heldout_provisions`, giữ cả `acceptable_alternative_evidence_sets`) + đào **Hard Negatives** có lọc false negatives (cả in-batch) + duyệt tay phân tầng top hard negatives → **False-Negative Audit Report**. | Kaggle (`T4 x2`, 0 CU) | Tập `retriever_triplets.jsonl` đã audit xong *(điều kiện tiên quyết mở Gate B)*. |
| **D28** | F06, F12, V21-06, V21-07 | **[GATE B — Embedding]** Chỉ mở sau khi audit D27 pass và rõ bottleneck dense: chạy pilot VRAM/CU/h *(từ Pilot pool)*, rồi **Fine-tune Dense `BAAI/bge-m3`** (ghép BM25 độc lập, không tuyên bố sparse head được tối ưu). Chỉ re-index dense collection mới nếu train. | **Colab `L4`** *(Pilot pool + Emb ≤20 CU)* | Dense Embedding mới lưu HF Hub + log `compute_budget.csv` *(hoặc skip có lý do)*. |
| **D29** | F06, F12, V21-06, V21-07 | **[GATE B — Reranker]** Chỉ mở nếu reranker gốc yếu với hard negatives: **Fine-tune `BAAI/bge-reranker-v2-m3`** *(không cần re-index dense vectors khi chỉ đổi reranker)*. | **Colab `L4`** *(Rerank ≤20 CU)* | Reranker mới lưu HF Hub *(hoặc skip có lý do)*. |
| **D30** | F12, F14, V21-07 | Chạy Ablation **E7, E8, E9** (ghi `not run` nếu skip) trên Dev và **đóng băng Best Retriever**. **BẮT BUỘC chạy `Best Retriever + Base Qwen2.5-7B`** (kể cả khi bỏ E9) đối chiếu `Oracle` → lập **Biên bản Gate C** quyết định có train QLoRA không. | Kaggle (`T4`, 0 CU) | Freeze Best Retriever + `gate_decisions.md` chốt Gate B & Gate C. |
| **D31** | F08, V21-02, V21-03 | **[GATE C — SFT Pilot]** Nếu Gate C mở: sinh pilot 100–200 mẫu RAG-grounded ChatML (gồm distractors, thiếu evidence, sai thời điểm, clarify; **mẫu tính toán bắt buộc sinh đáp án bằng Calculator Rule đã kiểm chứng ở D24** — cấm dùng phép tính LLM làm gold). | Kaggle (`T4 x2`, 0 CU) | Pilot SFT pass các validation gates bằng Verifier Prototype D24. |
| **D32** | F08, V21-02, V21-03 | Sinh & lọc **1.500–3.500 mẫu SFT** (ưu tiên 1.500 mẫu sạch hơn 4.000 mẫu nhiễu; nếu validator/rule chưa đủ cho loại mẫu nào thì bỏ loại đó); gắn provenance đầy đủ; tách `sft_train` / `sft_val` theo `scenario_group_id`; duyệt tay phân tầng → **Data Quality Report** (pass rate từng gate). | Kaggle (`T4 x2`, 0 CU) | `sft_train.jsonl` & `sft_val.jsonl` versioned trên HF Dataset (Private). |
| **D33** | F13, V21-07 | **Dry-run 50 steps** Unsloth QLoRA 4-bit trên `Qwen2.5-7B-Instruct`: verify không OOM, ChatML template, **loss masking chỉ trên assistant completion**, tốc độ CU/h và test restore checkpoint từ Drive. | **Colab `L4`** *(từ Pilot pool)* | Xác nhận pipeline train không lỗi trước khi dùng quỹ QLoRA v1. |
| **D34** | F13, F15, V21-07 | **Fine-tune QLoRA v1 (`Qwen2.5-7B-Instruct`)** (`bf16` khi phần cứng hỗ trợ, log đầy đủ hyperparams + seed), lưu checkpoint liên tục, **verify artifact upload thành công trước khi `runtime.unassign()`**. | **Colab `L4`/`A100`** *(QLoRA v1 ≤45 CU)* | Adapter v1 + training logs + Model Card trên HF Hub. |
| **D35** | F12, F13, V21-07 | Chạy **E10** trên Dev (so sánh `Best Retriever + QLoRA v1` vs `Best Retriever + Base LLM` trên cùng context). **GATE D:** QLoRA v2 *(P2, ≤25 CU)* chỉ chạy nếu dev error analysis chứng minh cần & còn quỹ; ngược lại chốt Generator tốt nhất, merge/export **GGUF (`Q4_K_M`)** cho Ollama/llama.cpp và **kiểm tra lại chất lượng sau quantize** *(rút từ Eval/Export pool ≤20 CU)*. | Kaggle / **Colab** *(Eval/Export pool + v2 opt ≤25 CU)* | Generator tốt nhất đã chốt + bản GGUF đã kiểm chứng sau quantize. |

---

## Giai đoạn 5 (D36 – D42): Verifier Hardening, Tool Calculator, API/UI, Security & Release Criteria
*Môi trường: Local (`D:\Chatbot`) + Kaggle — Tiêu tốn: **0 CU (hoặc trích từ Eval/Export pool nếu cần)***

| Ngày | Backlog | Công việc chi tiết | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :--- |
| **D36** | F10, V21-03 | **Hardening Semantic Verifier (L1–L4):** Chuyển prototype D24 thành module hoàn chỉnh trong `src/rag/guardrails.py`, đảm bảo văn xuôi trả lời cuối cùng **chỉ render từ verified claims** (hoặc re-verify toàn bộ văn bản cuối) để không lọt claim mới. | Verifier hoàn chỉnh, không lọt unverified claims vào câu trả lời cuối. |
| **D37** | F10, V21-03 | Hoàn thiện **Safety Gate & Bounded Repair** (tối đa 1 vòng sửa + re-verify; vẫn fail → `clarify`/`abstain`/`escalate`); chạy bộ test độc lập (đúng nguồn sai kết luận, thiếu điều kiện, sai phiên bản, multi-evidence, số học, nguồn nhiễu); tách biệt verifier lọc data khỏi ground truth test. | Verifier independent test suite pass + báo cáo false-support / false-rejection rate. |
| **D38** | F11 | Hoàn thiện `src/rag/calculator.py` (OT, phép năm, trợ cấp thôi việc) với `Decimal`/số nguyên đồng, `rule_version`, `valid_from/to`, `legal_basis_ids`, `rounding_rule`, input/boundary validation. | 100% calculator unit tests pass (normal, boundary, invalid, thiếu input, rule version). |
| **D39** | F11, F12, V21-04 | Tích hợp Calculator qua **structured tool calling** (allowlist, xác định căn cứ & đủ input trước khi gọi, LLM không tự sửa số). Chạy ablation cô lập trên Dev: **E11a vs E11b (Verifier OFF/ON)**, **E11c (Calculator OFF/ON)** và **E11d tùy chọn (Router OFF/ON)**. | Bảng kết quả E11a–E11d trên Dev (trả lời định lượng cho RQ4). |
| **D40** | F16 | Xây dựng **FastAPI Backend (`api/main.py`)** tách khỏi UI; Structured Response đầy đủ (`verbatim_text`, `source_url`, `version_id`, `applicable_date`, `last_verified_at`, `disclaimer`); **Safety-Gated Streaming** (buffer/verify trước khi hiển thị kết luận). | FastAPI service + smoke tests + session isolation tests pass. |
| **D41** | F04, F16, V21-08 | Xây dựng **Gradio Client (`app/gradio_app.py`)**; hoàn thiện **Privacy & Security** (PII redaction trong log, prompt injection tests từ user & retrieved text, rate limit). Hoàn thiện **Weekly Source-Check GitHub Actions** (chỉ tạo snapshot/diff chờ review), **Stale-Source Policy** và test **1 chu trình Atomic Promotion (5 kho) + Rollback**. | Demo chạy end-to-end; security tests & atomic update/rollback simulation pass 100%. |
| **D42** | F16, V21-04, V21-08 | **Final Local GGUF Benchmark** (so với kết quả D11: RAM/VRAM, P50/P95 latency, tokens/s); viết Threat Model. **KHÓA `configs/release_criteria.yaml`** (chốt minimum prototype gates theo pilot, 3 cấp release, safety criteria) và **FREEZE cả Baseline đối chứng lẫn Final System** trước D43. | `release_criteria.yaml` & `release_manifest.json` đã đóng băng trước Blind Test. |

---

## Giai đoạn 6 (D43 – D45): Blind Evaluation, Research Report & Tiered Release
*Môi trường: Kaggle (`T4` / `T4 x2`) / Local — Tiêu tốn: **trích từ Eval/Export pool (≤20 CU tổng cả dự án)***

| Ngày | Backlog | Công việc chi tiết | Đầu ra hoàn thành (Definition of Done) |
| :---: | :---: | :--- | :--- |
| **D43** | F05, F12, F14, V21-04 | Chạy **duy nhất 1 lần** cả **Baseline đối chứng** và **Final System đã freeze** trên **Blind Test Set (120)** và **Release Adversarial/Temporal Set** (tuyệt đối không tune sau khi xem kết quả; nếu sau này phải sửa lỗi → lưu kết quả cũ và dùng bộ holdout mới). | Lưu predictions từng câu + tính toàn bộ metrics + paired bootstrap CI theo `scenario_group_id`. |
| **D44** | F14, F17, V21-04 | Duyệt tay toàn bộ critical errors trên Blind Test; tổng hợp **Ablation Table đầy đủ (`E0`–`E11d` + `Oracle`, ghi `not run` cho mục chưa chạy)**, trả lời **RQ1–RQ4**, tổng hợp **Cost Ledger (`compute_budget.csv`)**, công bố minh bạch kết quả âm/không cải thiện, hạn chế tự gán nhãn và uncertainty. | Hoàn thành `docs/evaluation_report.md`, `docs/research_report.md`, Model Cards & Dataset Cards. |
| **D45** | F17, V21-08 | Hoàn thiện `README.md` (kiến trúc v2.1, hướng dẫn tái lập, giới hạn phần cứng & pháp lý, disclaimer), chạy toàn bộ CI tests, đối chiếu `configs/release_criteria.yaml` để chọn đúng cấp phát hành (**Cấp 1: Research Report** / **Cấp 2: Scoped Prototype Demo**; không public legal service) → tag Release trên GitHub. | **Release minh bạch, có kiểm chứng & tái lập hoàn chỉnh.** |

---

## Checklist Chốt Trước Khi Bắt Đầu Ngày 1 (V21-01 – V21-08)

- [x] Hai file `01` và `02` đã đồng bộ hoàn toàn `V21-01`–`V21-08`, không còn mâu thuẫn thứ tự phụ thuộc (Verifier prototype có trước D26/D32) hay double-counting ngân sách 200 CU.
- [x] Đã khai báo khoảng lịch sử theo chủ đề (`supported_from/to`), Qdrant Point ID `UUIDv5(version_id + ":" + chunk_id)`, và dynamic reference resolution.
- [x] Đã rải đều block gán nhãn từ D2–D18 kèm pilot 20–30 câu và benchmark local GGUF sớm (D11–D16).
- [x] Đã chốt tiêu chí Teacher Selection, 4 Decision Gates, các cặp ablation cô lập (`E5a`–`E5c`, `E6a`, `E11a`–`E11d`) và 3 cấp Release Gate khóa trước D43.
- [x] Đã có quy tắc skip/cắt giảm rõ ràng cho các hạng mục optional (P2).
