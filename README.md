# Temporal and Evidence-Aware Legal RAG — Vietnamese Labor Law QA

> **Trạng thái hiện tại:** Đã hoàn tất **Ngày 2 / 45** — Đối chiếu trực tiếp nguồn pháp luật chính thống (`vanban.chinhphu.vn`), phê duyệt `configs/legal_manifest.yaml` (17 văn bản hiện hành/lịch sử/sắp có hiệu lực) và hoàn thiện Annotation Guideline sơ bộ.  
> **Repository:** https://github.com/TruongTrikhai/AIChatbot  
> **Cảnh báo phạm vi pháp lý:** Đây là **prototype nghiên cứu / hỗ trợ tra cứu thông tin**; nếu chưa có chuyên gia pháp lý thẩm định độc lập, hệ thống **không phải** dịch vụ tư vấn pháp luật được chứng nhận.

---

## 1. Mục tiêu dự án

Xây dựng hệ thống **Temporal and Evidence-Aware Retrieval-Augmented Generation (RAG)** cho bài toán hỏi-đáp **Luật Lao động, BHXH và Việc làm Việt Nam** dưới ràng buộc tài nguyên **Kaggle Free (`T4 x2`) + Google Colab (`200 Compute Units`)**:

- **Đúng căn cứ (`Evidence-Aware`):** Tách biệt nguyên văn pháp luật (`verbatim_text`) khỏi chuỗi embedding, hỗ trợ đa điều khoản (Luật + Nghị định + ngoại lệ) và kiểm chứng trích dẫn cấp nhận định (Claim-Level Citation Verifier L1–L4).
- **Đúng thời điểm (`Temporal-Aware`):** Quản lý phiên bản cấp Điều/Khoản (`provision_id` vs `version_id`), phân biệt 3 mốc `event_date / query_date / applicable_date`, xử lý mốc thay đổi luật 2025–2027 và quy định chuyển tiếp.
- **An toàn & Minh bạch (`Safety-Gated`):** Biết hỏi bổ sung khi thiếu dữ kiện (`clarify`), ngừng kết luận khi thiếu bằng chứng (`abstain`), tính toán xác định bằng `Decimal` qua Tool Calling và chống Prompt Injection / lộ PII.

## 2. Stack công nghệ ổn định

| Thành phần | Lựa chọn |
| :--- | :--- |
| **Base LLM** | `Qwen/Qwen2.5-7B-Instruct` *(QLoRA có điều kiện theo Decision Gates; GGUF cho Ollama/llama.cpp)* |
| **Dense Embedding** | `BAAI/bge-m3` |
| **Lexical Retrieval** | `BM25` tiếng Việt độc lập *(benchmark 3 tokenizer trên Dev set)* |
| **Reranker** | `BAAI/bge-reranker-v2-m3` |
| **Vector Store** | `Qdrant` *(Point ID = `UUIDv5(version_id + ":" + chunk_id)`)* |
| **Reference Graph** | JSON / SQLite adjacency lookup *(resolve `target_version_id` động theo thời điểm)* |
| **Serving & UI** | `FastAPI` backend + `Gradio` client demo |

## 3. Cấu trúc thư mục

```text
D:\Chatbot\
├── .github/workflows/
│   ├── ci.yml                          # CI tự động chạy ruff + pytest
│   └── weekly_source_check.yml         # Job kiểm tra nguồn luật định kỳ (chỉ snapshot/diff, không auto-publish)
├── configs/
│   ├── settings.py                     # Cấu hình trung tâm & trần ngân sách 200 CU
│   ├── legal_manifest.yaml             # Danh mục 17 văn bản đã đối chiếu gốc & topic coverage
│   └── release_criteria.yaml           # Tiêu chí 3 cấp phát hành (đóng băng trước Blind Test)
├── data/                               # Dữ liệu local (raw/processed không commit lên Git)
├── docs/
│   ├── annotation_guideline.md         # Hướng dẫn gán nhãn Golden Dataset (v0.1-draft)
│   └── source_verification_d2.md       # Báo cáo đối chiếu trực tiếp 17 văn bản trên vanban.chinhphu.vn
├── logs/
│   └── compute_budget.csv              # Sổ theo dõi ngân sách 200 CU & Kaggle GPU hours
├── notebooks/                          # Kaggle & Colab notebooks (auto GPU check + checkpoint)
├── src/
│   ├── ingestion/                      # Manifest validator, crawler, parser, chunker, ref graph, updater
│   ├── rag/                            # Hybrid retriever, reranker, router, verifier, calculator
│   ├── training/                       # Synthetic data, hard negatives, evaluator
│   └── utils/                          # Compute ledger & logging tiện ích
├── api/                                # FastAPI backend
├── app/                                # Gradio demo client
└── tests/                              # Unit, manifest, parser, temporal, calculator & security tests
```

## 4. Cài đặt nhanh (Local CPU)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-lock.txt
copy .env.example .env
pytest -q
```

## 5. Tài liệu kỹ thuật đã phát hành

- [configs/legal_manifest.yaml](configs/legal_manifest.yaml) — Danh mục 17 văn bản hiện hành/lịch sử/sắp có hiệu lực & phạm vi thời gian 6 chủ đề
- [docs/source_verification_d2.md](docs/source_verification_d2.md) — Báo cáo đối chiếu nguồn chính thống (`vanban.chinhphu.vn`)
- [docs/annotation_guideline.md](docs/annotation_guideline.md) — Hướng dẫn gán nhãn Golden Dataset sơ bộ (`v0.1-draft`)
