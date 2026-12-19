# Temporal and Evidence-Aware Legal RAG — Vietnamese Labor Law QA

> **Trạng thái hiện tại:** Đang triển khai **Ngày 1 / 45** theo kế hoạch [02_daily_execution_plan_45d.md](plans/02_daily_execution_plan_45d.md) (v2.1).  
> **Repository:** https://github.com/TruongTrikhai/AIChatbot  
> **Cảnh báo phạm vi pháp lý:** Đây là **prototype nghiên cứu / hỗ trợ tra cứu thông tin**; nếu chưa có chuyên gia pháp lý thẩm định độc lập, hệ thống **không phải** dịch vụ tư vấn pháp luật được chứng nhận.

---

## 1. Mục tiêu dự án

Xây dựng hệ thống **Temporal and Evidence-Aware Retrieval-Augmented Generation (RAG)** cho bài toán hỏi-đáp **Luật Lao động, BHXH và Việc làm Việt Nam** dưới ràng buộc tài nguyên **Kaggle Free (`T4 x2`) + Google Colab (`200 Compute Units`)**:

- **Đúng căn cứ (`Evidence-Aware`):** Tách biệt nguyên văn pháp luật (`verbatim_text`) khỏi chuỗi embedding, hỗ trợ đa điều khoản (Luật + Nghị định + ngoại lệ) và kiểm chứng trích dẫn cấp nhận định (Claim-Level Citation Verifier L1–L4).
- **Đúng thời điểm (`Temporal-Aware`):** Quản lý phiên bản cấp Điều/Khoản (`provision_id` vs `version_id`), phân biệt 3 mốc `event_date / query_date / applicable_date`, xử lý mốc thay đổi luật 2025–2026 và quy định chuyển tiếp.
- **An toàn & Minh bạch (`Safety-Gated`):** Biết hỏi bổ sung khi thiếu dữ kiện (`clarify`), ngừng kết luận khi thiếu bằng chứng (`abstain`), tính toán xác định bằng `Decimal` qua Tool Calling và chống Prompt Injection / lộ PII.

## 2. Stack công nghệ ổn định (v2.1)

| Thành phần | Lựa chọn |
| :--- | :--- |
| **Base LLM** | `Qwen/Qwen2.5-7B-Instruct` *(QLoRA có điều kiện theo Gate C/D; GGUF cho Ollama/llama.cpp)* |
| **Dense Embedding** | `BAAI/bge-m3` |
| **Lexical Retrieval** | `BM25` tiếng Việt độc lập *(benchmark tokenizer ở D12–D23)* |
| **Reranker** | `BAAI/bge-reranker-v2-m3` |
| **Vector Store** | `Qdrant` *(Point ID = `UUIDv5(version_id + ":" + chunk_id)`)* |
| **Reference Graph** | JSON / SQLite adjacency lookup *(resolve `target_version_id` động theo thời điểm)* |
| **Serving & UI** | `FastAPI` backend + `Gradio` client demo |

## 3. Cấu trúc thư mục

```text
D:\Chatbot\
├── .github/workflows/
│   ├── ci.yml                          # CI tự động chạy pytest
│   └── weekly_source_check.yml         # Job kiểm tra nguồn luật định kỳ (chỉ snapshot/diff, không auto-publish)
├── configs/
│   ├── settings.py                     # Cấu hình trung tâm & trần ngân sách 200 CU
│   ├── legal_manifest.yaml             # Danh mục văn bản hiện hành/lịch sử & topic coverage
│   └── release_criteria.yaml           # Tiêu chí 3 cấp phát hành (đóng băng trước D43)
├── data/                               # Dữ liệu local (raw/processed không commit lên Git)
├── docs/                               # Annotation guideline, gate decisions, teacher selection, reports
├── logs/
│   └── compute_budget.csv              # Sổ theo dõi ngân sách 200 CU & Kaggle GPU hours
├── notebooks/                          # Kaggle & Colab notebooks (auto GPU check + checkpoint)
├── plans/                              # Kiến trúc v2.1, lịch 45 ngày v2.1 & backlog traceability
├── src/
│   ├── ingestion/                      # Crawler, parser, chunker, reference graph, updater
│   ├── rag/                            # Hybrid retriever, reranker, router, verifier, calculator
│   ├── training/                       # Synthetic data, hard negatives, evaluator
│   └── utils/                          # Compute ledger & logging tiện ích
├── api/                                # FastAPI backend
├── app/                                # Gradio demo client
└── tests/                              # Unit, parser, temporal, calculator & security tests
```

## 4. Cài đặt nhanh (Local CPU)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lock.txt
copy .env.example .env
pytest -q
```

## 5. Tài liệu kế hoạch (v2.1)

- [00_review_backlog_v2.md](plans/00_review_backlog_v2.md) — Bảng đối chiếu toàn bộ `F01`–`F17` và `V21-01`–`V21-08`
- [01_architecture_and_data_strategy.md](plans/01_architecture_and_data_strategy.md) — Kiến trúc hệ thống & chiến lược dữ liệu v2.1
- [02_daily_execution_plan_45d.md](plans/02_daily_execution_plan_45d.md) — Lộ trình triển khai 45 ngày chi tiết v2.1
