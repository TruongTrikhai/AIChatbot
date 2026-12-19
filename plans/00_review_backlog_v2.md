# Legal AI Chatbot — Backlog Review & Traceability Matrix (v2 + v2.1)

> **Ngày cập nhật:** 19/12/2026  
> **Trạng thái:** Đã tích hợp 100% cả **v2 (`F01`–`F17`)** và **bản vá v2.1 (`V21-01`–`V21-08`)** vào `01_architecture_and_data_strategy.md` (v2.1) và `02_daily_execution_plan_45d.md` (v2.1).  
> **Trọng tâm:** *Temporal and Evidence-Aware Retrieval-Augmented Generation for Vietnamese Labor Law Question Answering*.

---

## Phần A — Backlog v2 (`F01`–`F17`)

| ID | Hạng mục sửa đổi | Ưu tiên | Vị trí trong Plan 01 | Vị trí trong Plan 02 |
| :--- | :--- | :---: | :--- | :--- |
| F01 | Cập nhật danh mục văn bản hiện hành (2025–2026) & phạm vi theo chủ đề | P0 | §2.1, §2.2 | D1–D3 |
| F02 | Temporal Legal RAG: phiên bản cấp điều khoản, 3 mốc thời gian, chuyển tiếp | P0 | §1, §3.2, §3.3 | D2, D7–D10, D20–D21 |
| F03 | Legal parser tin cậy, tách `verbatim_text`, reference graph JSON/SQLite, Qdrant UUID | P0 | §3.1, §3.4 | D4–D10 |
| F04 | Pipeline cập nhật luật: snapshot, provision diff, review gate, staging & rollback | P1 | §3.5 | D9, D41 |
| F05 | Tách Train / Dev / Blind Test / Adversarial, group split, held-out provisions | P0 | §4.1 | D2–D19, D43 |
| F06 | Tách bạch BM25 độc lập vs BGE-M3 sparse, giữ original + rewritten query | P1 | §5.1 | D12–D13, D23, D28–D30 |
| F07 | Multi-positive labeling & hard-negative validation (chống false negatives) | P0 | §4.2 | D26–D27 |
| F08 | Kiểm soát chất lượng Synthetic & SFT data (pilot, provenance, stratified audit) | P0 | §4.3 | D26–D27, D31–D32 |
| F09 | Query Router (6 actions), Clarification & Typed Multi-turn State | P0 | §5.2 | D15, D22 |
| F10 | Claim-level Citation Verification (4 levels) & Safety Gate (Pydantic) | P0 | §5.3 | D16, D23–D25, D36–D37 |
| F11 | Deterministic Legal Calculator tích hợp Tool Calling (`Decimal`, versioned rules) | P1 | §5.4 | D24–D25, D38–D39 |
| F12 | Ablation E0–E11, Oracle Context & 4 Decision Gates (A, B, C, D) | P0 | §6.1, §6.2 | D19, D23–D35, D39, D43 |
| F13 | Conditional Fine-tuning (`Qwen2.5-7B-Instruct`), không ép train 2 lần | P1 | §6.3 | D28–D35 |
| F14 | Evaluation Metrics, Protocol, Paired Bootstrap CI & Error Severity | P0 | §6.4 | D17–D19, D43–D44 |
| F15 | Compute Budget trần 200 CU, đặc thù T4 x2 (2×16GB, FP16), reproducibility | P1 | §7 | D1, D11–D16, D26–D35 |
| F16 | FastAPI + Gradio, Privacy/PII Redaction, Prompt Injection, Safety-Gated Streaming | P1 | §8 | D40–D42 |
| F17 | Research Report (RQ1–RQ4), Limitations & Release Criteria | P1 | §9 | D42–D45 |

---

## Phần B — Bản vá v2.1 (`V21-01`–`V21-08`)

| ID | Hạng mục vá lỗi | Ưu tiên | Đã cập nhật trong Plan 01 | Đã cập nhật trong Plan 02 |
| :--- | :--- | :---: | :--- | :--- |
| **V21-01** | Phân bổ gán nhãn Golden Dataset đều từ D2–D18, pilot 20–30 câu, MVP 300 câu (120/120/60), tách adversarial dev vs release, ghi rõ hạn chế tự gán nhãn | P0 | §4.1 | D2–D19 |
| **V21-02** | Teacher selection (`docs/teacher_selection.md`), phân tách vai trò student/teacher/validator/gold, ghi nhận self-training, dùng calculator/rule cho mẫu tính toán | P1 | §4.3 | D26–D27, D31–D32 |
| **V21-03** | Thiết kế cụ thể L1–L4 (`claim_id`, `verdict`, `reason_code`), verifier validation set, **đưa prototype L3/L4 + calculator rule tối thiểu lên trước D26/D32** | P0 | §5.3 | D16, D23–D25, D32, D36–D37 |
| **V21-04** | Bổ sung cặp ablation cô lập (`E5a`–`E5c`, `E6a`, `E11a`–`E11d`), định nghĩa rõ Recall@k/Coverage, freeze cả baseline + final trước D43, đánh dấu `not run` | P1 | §6.1, §6.4 | D19, D23–D24, D39, D43 |
| **V21-05** | `supported_from/to` theo topic, temporal filter trước Top-K ở cả Dense & BM25, dynamic target version trong reference graph, `event_start/end`, **UUIDv5 từ `version_id + chunk_id`** | P1 (P0 nếu mở lịch sử) | §2.2, §3.2–§3.4, §5.1 | D2, D7–D8, D12, D20–D21 |
| **V21-06** | Benchmark tokenizer BM25 tiếng Việt, không bỏ dấu mặc định, glossary nhỏ, **exact lookup** số hiệu/Điều/Khoản, re-index chọn lọc | P1 | §5.1 | D12–D13, D23, D28–D29 |
| **V21-07** | Đồng bộ duy nhất bảng 200 CU (140 active + 60 buffer, xóa double-counting), thêm Kaggle weekly budget, **benchmark GGUF local sớm (D11–D16)**, sửa thứ tự Gate B/C, log schema chi tiết | P1 | §7 | Sơ đồ, Bảng CU, D11–D16, D25–D35 |
| **V21-08** | `configs/release_criteria.yaml` khóa trước D43, phân biệt 3 cấp release, holdout mới nếu sửa sau blind test, job kiểm tra nguồn định kỳ (GitHub Actions), **atomic promotion** & **stale-source policy** | P0 (gate) / P1 (lịch) | §3.5, §9 | D1, D41–D45 |
