# Temporal and Evidence-Aware Legal RAG — Vietnamese Labor Law QA

> **Ngày 25 / 45** · 22/12/2026. [Chạy E6-best + Qwen base trên 120 câu Dev](docs/gate_decisions.md): **67/120 (55,83%) thành công toàn bộ**, E0 13/120 và Oracle 60/120; chênh E6−Oracle +5,83 điểm % (CI 95% −5,08 đến +16,52). Lỗi còn lại chủ yếu ở mã hành động (10 invalid, nhóm không cần bằng chứng 1/27) và nội dung, không phải truy xuất. [Gate A](docs/gate_decisions.md) không mở Gate B. [Số liệu tổng hợp](docs/gate_decisions.json). Giữ kín Blind Test 120 và Release Adversarial 30 đến Ngày 43.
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
│   ├── annotation_guideline.md         # Hướng dẫn gán nhãn Golden Dataset (v1.0)
│   ├── annotation_pilot_d3.md         # Kết quả gán nhãn thử và dự toán công sức
│   ├── source_checks_d3.csv           # SHA-256 của 50 tệp đã thu thập
│   └── source_verification_d2.md       # Báo cáo đối chiếu trực tiếp 17 văn bản trên vanban.chinhphu.vn
├── logs/
│   └── compute_budget.csv              # Sổ theo dõi ngân sách 200 CU & Kaggle GPU hours
├── notebooks/                          # Dự kiến cho Kaggle và Colab
├── src/
│   ├── ingestion/                      # Kiểm tra nguồn, thu thập và tách cấu trúc pháp luật
│   ├── rag/                            # Dự kiến cho retrieval và kiểm chứng
│   ├── training/                       # Dự kiến cho huấn luyện và đánh giá
│   └── utils/                          # Theo dõi tài nguyên và tổng hợp pilot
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

### Tải và kiểm tra nguồn

Từ thư mục dự án, dùng bản [manifest](configs/legal_manifest.yaml) đã duyệt cùng [sổ nguồn ngày 2](docs/source_checks_d2.csv). Máy mới có thể tải trực tiếp 17 trang thông tin và 19 PDF gốc.

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.crawler
```

Mỗi lần chạy tạo một thư mục riêng trong `data/raw/`. Xem đường dẫn `index.json` ở dòng `Report`. Chỉ dùng bản lưu có `status=complete` và đã qua `--verify`. Lệnh tải tự kiểm tra lại sau khi ghi. Khi cần kiểm tra lại ngoại tuyến, thay đường dẫn dưới đây bằng đường dẫn thực tế trên máy.

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.crawler --verify data/raw/20261220T063505Z-021080f772/index.json
```

Nếu có thư mục bản tải ngày 2, đặt tệp theo cột `snapshot` trong sổ nguồn. Lệnh sau nhập thêm 14 PDF Công báo đã đối chiếu. Thêm `--offline` để dùng toàn bộ tệp từ máy.

```powershell
.\.venv\Scripts\python.exe -m src.ingestion.crawler --manual-dir outputs/d2_sources --supplements outputs/d2_sources
```

- Mỗi giây bắt đầu tối đa một yêu cầu. Thời gian chờ kết nối là 8 giây, chờ đọc 45 giây. Crawler thử lại tối đa hai lần với lỗi mạng tạm thời và một số mã HTTP như 429 hoặc 503. Không theo chuyển hướng.
- `--manual-dir` cho phép dùng bản tại máy khi không tải được, có ghi lý do trong chỉ mục. Nếu sai thông tin văn bản, sai liên kết, lỗi xác thực TLS hoặc PDF đổi SHA-256 thì kiểm tra nguồn trước khi duyệt lại. Crawler không tự sửa manifest hay công bố dữ liệu.
- `--supplements` đọc bản Công báo theo thứ tự từng phần, dùng riêng để hỗ trợ trích chữ. Các bản tải và nhãn thử nằm ngoài Git.

### Kết quả thu thập ngày 3

[Danh sách 50 tệp](docs/source_checks_d3.csv) ghi nhận 104.433.878 byte. Cả 36 yêu cầu HTTP thành công ngay lần đầu. 14 tệp bổ sung lấy từ máy. Cả 33 PDF trùng SHA-256 với ngày 2. Có 12 trang HTML đổi byte. Khi so sánh `stripped_strings` của BeautifulSoup và bỏ khoảng nhiệt độ hiển thị trên cổng, cả 17 trang khớp phần chữ. Phép so sánh này chỉ hỗ trợ rà soát. Bản gốc và mã băm giữ nguyên.

Ngày 5 đã nhận dạng chữ trên hai Luật 52 và 57 năm 2026 cùng hai trang biểu mẫu xoay ngang của Nghị định 145/2020. Các đoạn chứa chữ OCR vẫn cần người đối chiếu. Xem [giới hạn của nguồn](docs/source_verification_d2.md). Việc khớp mã băm chưa xác nhận chữ ký số hoặc hiệu lực của từng điều khoản.

### Tách cấu trúc pháp luật

Ngày 4 sử dụng `pdftotext` với tùy chọn `-layout` và chỉ mục `index.json` có đủ PDF bổ sung. Xem [cách chạy, cấu trúc tệp và cảnh báo](docs/parser_d4.md). Mỗi lần chạy tạo một thư mục riêng trong `data/processed/day4/`. CI dùng ví dụ giả, không cần tải văn bản hay nhãn cá nhân.

Ngày 5 thêm `--ocr-dir` để chạy đủ 17 văn bản, trích ba bảng lương vùng, tách 72 mục địa bàn và nhận diện tiêu đề điều chuyển tiếp. Xem [cách chạy và giới hạn OCR](docs/parser_d5.md) cùng [kết quả từng văn bản](docs/parser_checks_d5.csv). Hai đợt gán nhãn đã có 50 câu dự thảo lưu riêng.

Ngày 6 đã kiểm tra 8.872 đoạn và tái dựng đủ 17 văn bản. Xem [Parser Completeness Report](docs/parser_completeness_d6.md) để chạy lại kiểm định, xem 252 đoạn cần đối chiếu và kết quả kiểm tra 75 câu dự thảo.

Ngày 7 đã tạo 7.584 mảnh văn bản có ID Qdrant, kiểm tra ghi lặp và đối chiếu mã căn cứ cho 105 câu dự thảo. Xem [quy tắc định danh, giới hạn hiệu lực và cách chạy](docs/chunker_d7.md) cùng [thống kê từng nguồn](docs/chunk_checks_d7.csv).

Ngày 8 đã dựng [đồ thị dẫn chiếu theo ngày áp dụng](docs/reference_graph_d8.md), kiểm tra 130 câu dự thảo và thống kê [190 lượt dẫn chiếu cần rà](docs/reference_issues_d8.csv).

[Rà soát sau Ngày 8](docs/backlog_review_d8.md) đã định vị 186 lượt, loại 4 tiêu đề trích lại, đối chiếu 13 khối OCR và rà chéo 130 câu bằng AI. Các đích ngoài kho chỉ dùng để tra cứu cho đến khi xác minh hiệu lực.

Ngày 9 đã kiểm tra [bộ so sánh điều khoản và hàng đợi duyệt](docs/update_d9.md) trên 17 văn bản. Mô phỏng sửa một khoản phát hiện đúng một thay đổi. Đã bổ sung 25 câu bảo hiểm thất nghiệp, nâng tổng số lên 155 câu được AI rà chéo.

Ngày 10 đã [xuất corpus v1 và đo độ dài token](docs/corpus_d10.md). Cả 238 mã căn cứ khác nhau trong sáu khối đều khớp bản xuất. Ba nhãn thời gian được hiệu chỉnh trong bản riêng, giữ nguyên lịch sử Ngày 9.

Ngày 11 đã [đo tốc độ GGUF trên CPU và RTX 3050](docs/local_d11.md), thêm 25 câu nhiều căn cứ và [giữ riêng 15 điều](configs/heldout_provisions.json) để kiểm tra khả năng trả lời trên các điều chưa dùng khi tạo dữ liệu huấn luyện.

Ngày 12 đã [kiểm tra Qdrant và ba bộ tách từ BM25](docs/indexes_d12.md) ở bốn mốc thời gian. Khối 8 thêm 15 câu cần hỏi lại và 10 câu ngoài phạm vi.

Ngày 13 đã [nối ba chế độ truy xuất và tra cứu Điều, Khoản, Điểm](docs/retrieval_d13.md). Khối 9 bổ sung 30 câu thử thách, chia thành hai nhóm dự kiến riêng cho phát triển và kiểm định.

Ngày 14 đã [đối chiếu xếp hạng trên RTX 3050 và Kaggle T4](docs/reranker_d14.md), kiểm tra mở rộng trên 7.540 phiên bản và bổ sung 30 câu về thời điểm áp dụng.

Ngày 15 đã [kiểm tra đủ 194 lượt vượt ngân sách trang đầu và bổ sung 35 câu](docs/router_d15.md). Hai nhóm câu thông thường có thể chia 120/120 theo các chỉ tiêu đã khai báo.

Ngày 16 đã [kiểm tra mã trích dẫn và mốc hiệu lực trên 7.584 đoạn](docs/verifier_d16.md). Bản đầu chỉ hiển thị một đoạn nguyên văn đã kiểm tra. Việc đánh giá diễn giải, điều kiện và ngoại lệ sẽ tiếp tục ở Ngày 24.

Ngày 17 đã [kiểm tra trùng lặp, cách ly và thay 16 câu](docs/splits_d17.md). Hai trăm năm mươi hai nhóm tình huống được giữ nguyên khi phân bổ. Bốn tệp câu hỏi, nhãn và nhật ký xét cặp chỉ lưu tại máy.

Ngày 18 đã [đối chiếu và khóa bốn tệp](configs/split_manifest.json) với seed `20261217`. Từ Ngày 19, dùng `src.training.eval_data.load_dev()` để đọc tập phát triển. Xem [kiểm tra SHA-256 và quy tắc sử dụng](docs/freeze_d18.md).

Ngày 19 đã [so sánh E0 và Oracle](docs/evaluation_report.md) qua 240 lượt sinh cục bộ. BM25 top 10 tìm đủ căn cứ cho 49/93 câu cần nguồn. Xem [kết quả tổng hợp theo nhóm và khoảng tin cậy](docs/benchmark_d19.json).

Ngày 20 đã [tách ngày hỏi, ngày sự kiện và ngày áp dụng](docs/temporal_d20.md), xử lý khoảng nhiều giai đoạn và câu hỏi có phần nằm ngoài phạm vi. Đã kiểm tra đồ thị dẫn chiếu ở 10 mốc thay đổi phiên bản.

Ngày 21 đã [rà 209 dẫn chiếu và 43 đoạn chuyển tiếp](docs/provision_review_d21.md), [kiểm tra các mốc sửa đổi và dẫn chiếu](docs/reference_review_d20.md). Nguồn bổ sung dùng để đối chiếu riêng. Bản v1 và các tập đánh giá giữ nguyên.

Ngày 22 đã [tích hợp trạng thái hội thoại vào Baseline](docs/conversation_d22.md). Mỗi lần sửa đều chạy lại bộ định tuyến và bộ lọc thời gian. Phiên được lưu trong RAM và hết hạn sau 30 phút không hoạt động.

Ngày 23 đã [chọn cấu hình truy xuất trên Dev](docs/ablation_d23.md) dùng BM25 whitespace, 40 ứng viên mỗi nguồn, RRF 20, xếp hạng lại 25 đoạn. [Số liệu đầy đủ](docs/ablation_d23.json) gồm đối chứng cùng ngân sách và kiểm tra chéo theo nhóm.

Ngày 24 đã [đo NLI đa ngôn ngữ so với bộ chấm rubric](docs/verifier_d24.md) trên cùng 34 ca đến bước ngữ nghĩa, tách 17 ca chọn ngưỡng với 17 ca báo cáo; [số liệu tổng hợp](docs/verifier_d24.json) vẫn mang trạng thái `pending_human`. Đã nối máy tính theo quy tắc (OT, phép năm, trợ cấp thôi việc) vào nhánh `calculator_pending` và thêm cổng điều kiện L4 có giới hạn cạnh/token.

Ngày 25 đã [chạy E6-best + Qwen base trên Dev và lập Gate A](docs/gate_decisions.md): 67/120 thành công toàn bộ, so với 13/120 của E0 và 60/120 của Oracle; Action Accuracy 86/120 so với 77/120 của Oracle. [Số liệu tổng hợp](docs/gate_decisions.json) cho thấy 10 đầu ra thiếu mã hợp lệ và 27 câu không cần bằng chứng chỉ đạt 1; Gate A không mở Gate B hay chi CU cho retriever.

### Theo dõi tài nguyên

Dùng `check_planned_run(stage, estimated_cu)` trong `src/utils/compute_logger.py` trước khi bật runtime. Hàm chỉ kiểm tra dự toán theo sổ cục bộ. Số dư tài khoản và việc dừng runtime phải kiểm tra riêng. Gọi `append_run(record)` sau khi chạy với mã duy nhất và `cu_used = cu_before - cu_after`. Với `local_cpu`, `local_gpu` và `kaggle_free` ghi 0 CU. Với `buffer` ghi lý do trong `status`, ví dụ `success | reason=khôi phục checkpoint`. Không dùng chung nhiều bản sao CSV để quyết định chi tiêu đồng thời.

## 5. Tài liệu kỹ thuật

- [configs/legal_manifest.yaml](configs/legal_manifest.yaml) — Danh mục 17 văn bản hiện hành/lịch sử/sắp có hiệu lực & phạm vi thời gian 6 chủ đề
- [docs/source_verification_d2.md](docs/source_verification_d2.md) — Báo cáo đối chiếu nguồn chính thống (`vanban.chinhphu.vn`)
- [docs/source_checks_d2.csv](docs/source_checks_d2.csv) — Nguồn, SHA-256 và mức trích xuất chữ của từng PDF
- [docs/annotation_guideline.md](docs/annotation_guideline.md) — Hướng dẫn gán nhãn Golden Dataset (`v1.0`)
- [docs/source_checks_d3.csv](docs/source_checks_d3.csv) — Từng tệp, nguồn nhập và kết quả so sánh với ngày 2
- [docs/annotation_pilot_d3.md](docs/annotation_pilot_d3.md) — Thống kê gán nhãn, cách tính lại và kế hoạch ngày 4–18
- [docs/parser_d4.md](docs/parser_d4.md) — Tách chương, mục, điều, khoản, điểm và kiểm tra 25 nhãn dự thảo
- [docs/parser_checks_d4.csv](docs/parser_checks_d4.csv) — Số lượng, cảnh báo và mã băm của từng văn bản
- [docs/gate_decisions.md](docs/gate_decisions.md) — Biên bản Gate A Ngày 25, kết quả E6-best so với E0/Oracle và phân tích lỗi Dev
- [docs/gate_decisions.json](docs/gate_decisions.json) — Số liệu tổng hợp Gate A (không có câu hỏi hay nhãn từng câu)
