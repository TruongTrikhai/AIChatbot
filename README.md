# Temporal and Evidence-Aware Legal RAG — Vietnamese Labor Law QA

> **Trạng thái hiện tại:** **Ngày 2 / 45**, đã rà lại ngày 20/12/2026. Danh mục 17 văn bản sẵn sàng để nhập liệu. Có bản chữ cho 15 văn bản. Xem [nguồn và giới hạn](docs/source_verification_d2.md) trước khi tách điều khoản.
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
│   └── weekly_source_check.yml         # Kiểm tra manifest và hạn xác minh hằng tuần
├── configs/
│   ├── settings.py                     # Cấu hình trung tâm & trần ngân sách 200 CU
│   ├── legal_manifest.yaml             # Danh mục 17 văn bản đã đối chiếu gốc & topic coverage
│   └── release_criteria.yaml           # Tiêu chí 3 cấp phát hành (đóng băng trước Blind Test)
├── data/                               # Dữ liệu local (raw/processed không commit lên Git)
├── docs/
│   ├── annotation_guideline.md         # Hướng dẫn gán nhãn Golden Dataset (v0.1.1-draft)
│   └── source_verification_d2.md       # Báo cáo đối chiếu trực tiếp 17 văn bản trên vanban.chinhphu.vn
├── logs/
│   └── compute_budget.csv              # Sổ theo dõi ngân sách 200 CU & Kaggle GPU hours
├── notebooks/                          # Dự kiến cho Kaggle và Colab
├── src/
│   ├── ingestion/                      # Manifest validator. Các bước nhập liệu khác sẽ triển khai sau
│   ├── rag/                            # Dự kiến cho retrieval và kiểm chứng
│   ├── training/                       # Dự kiến cho huấn luyện và đánh giá
│   └── utils/                          # Compute ledger & logging tiện ích
├── api/                                # Dự kiến cho FastAPI
├── app/                                # Dự kiến cho Gradio
└── tests/                              # Kiểm thử cấu hình, ngân sách, manifest và hồi quy
```

## 4. Cài đặt nhanh (Local CPU)

Đã kiểm thử trên Windows với Python 3.12.10. CI dùng Python 3.11. Bản khóa CPU gồm các thư viện trực tiếp và gián tiếp. Môi trường GPU dùng tệp riêng và cần kiểm tra phiên bản CUDA tại runtime.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
if (-not (Test-Path -LiteralPath .env)) { Copy-Item -LiteralPath .env.example -Destination .env }
.\.venv\Scripts\ruff.exe check configs src api app tests
.\.venv\Scripts\python.exe -m pytest -q
```

Cấu hình đọc `.env` ở thư mục dự án, ưu tiên biến môi trường đã đặt. Giữ dữ liệu đánh giá trong `data/eval/` ngoài Git. Không ghi khóa hay URL có token vào sổ chi phí.

### Theo dõi tài nguyên

Dùng `check_planned_run(stage, estimated_cu)` trong `src/utils/compute_logger.py` trước khi bật runtime. Hàm chỉ kiểm tra dự toán theo sổ cục bộ. Số dư tài khoản và việc dừng runtime phải kiểm tra riêng. Gọi `append_run(record)` sau khi chạy với mã duy nhất và `cu_used = cu_before - cu_after`. Với `local_cpu` và `kaggle_free` ghi 0 CU. Với `buffer` ghi lý do trong `status`, ví dụ `success | reason=khôi phục checkpoint`. Không dùng chung nhiều bản sao CSV để quyết định chi tiêu đồng thời.

## 5. Tài liệu kỹ thuật

- [configs/legal_manifest.yaml](configs/legal_manifest.yaml) — Danh mục 17 văn bản hiện hành/lịch sử/sắp có hiệu lực & phạm vi thời gian 6 chủ đề
- [docs/source_verification_d2.md](docs/source_verification_d2.md) — Báo cáo đối chiếu nguồn chính thống (`vanban.chinhphu.vn`)
- [docs/source_checks_d2.csv](docs/source_checks_d2.csv) — Nguồn, SHA-256 và mức trích xuất chữ của từng PDF
- [docs/annotation_guideline.md](docs/annotation_guideline.md) — Hướng dẫn gán nhãn Golden Dataset sơ bộ (`v0.1.1-draft`)
