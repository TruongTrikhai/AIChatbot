# Hỏi đáp pháp luật lao động Việt Nam theo thời điểm và căn cứ

**Temporal and Evidence-Aware Legal RAG** là dự án nghiên cứu hệ thống hỏi đáp tiếng Việt về lao động, bảo hiểm xã hội và việc làm. Với mỗi câu hỏi, hệ thống cần xác định thời điểm áp dụng, tìm đúng phiên bản văn bản và kiểm tra căn cứ của từng nhận định. Khi thiếu dữ kiện hoặc nguồn, hệ thống có thể hỏi lại hoặc dừng kết luận.

**Cập nhật 23/12/2026 · Sau Ngày 33/45.** Đã chốt cấu hình truy xuất E6-best và thử khôi phục checkpoint QLoRA trên dữ liệu giả lập. Đợt mới nhất có **39/101 tình huống qua kiểm tra tự động**. Chưa có mẫu SFT được người duyệt xác nhận. Gate C chỉ cho phép thử nghiệm, **chưa chạy QLoRA v1 Ngày 34**.

> Đây là nguyên mẫu nghiên cứu. Các điểm số dưới đây dựa trên nhãn và đánh giá AI, chưa có thẩm định pháp lý độc lập. Hãy đối chiếu văn bản gốc và hỏi người có chuyên môn trước khi dùng kết quả cho trường hợp thực tế. FastAPI và Gradio vẫn nằm trong kế hoạch.

[Chạy thử](#quickstart) · [Kiến trúc](#architecture) · [Dữ liệu](#data) · [Kết quả Dev](#evaluation) · [Teacher và SFT](#sft) · [Tái lập](#replay) · [Tài nguyên](#compute) · [Lộ trình](#roadmap) · [Tài liệu](#docs)

<a id="quickstart"></a>

## 1. Chạy thử trên CPU

Bản Git có mã nguồn, cấu hình, bộ kiểm thử và báo cáo tổng hợp. Bạn có thể thử bộ định tuyến và chạy kiểm thử mà không cần GPU, khóa API, máy chủ Qdrant hay dữ liệu đánh giá riêng. Để phát lại kết quả trên corpus thật, xem [phần tái lập](#replay).

### Cài đặt

Dự án khai báo Python từ 3.10 trong [pyproject.toml](pyproject.toml). [CI](.github/workflows/ci.yml) dùng Ubuntu với Python 3.11. Máy phát triển dùng Windows với Python 3.12.10. Chạy các lệnh từ thư mục gốc dự án.

```bash
git clone https://github.com/TruongTrikhai/AIChatbot.git
cd AIChatbot
```

**Windows PowerShell**

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m pip check
.\.venv\Scripts\ruff.exe check configs src api app tests
& $py -X utf8 -m pytest -q -rs
```

**Linux hoặc macOS**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-lock.txt
python -m pip check
ruff check configs src api app tests
python -m pytest -q -rs
```

[requirements-lock.txt](requirements-lock.txt) khóa môi trường CPU. [requirements-d12.txt](requirements-d12.txt) bổ sung bộ tách từ tiếng Việt cho thí nghiệm BM25. [requirements-gpu.txt](requirements-gpu.txt) liệt kê thư viện cho các tác vụ GPU. Môi trường CUDA, PyTorch và Unsloth của từng thí nghiệm được ghi riêng trong báo cáo tương ứng.

### Thử một câu hỏi thiếu dữ kiện

Lưu ví dụ dưới đây thành `demo_router.py` ở thư mục gốc và chạy bằng Python trong môi trường vừa tạo. Trên Windows dùng `& $py -X utf8 demo_router.py`, trên Linux hoặc macOS dùng `python demo_router.py`.

```python
from datetime import date

from src.rag.query_router import QueryRouter

decision = QueryRouter().route(
    "Lương tối thiểu chỗ tôi bao nhiêu?",
    date(2026, 12, 22),
)
print(decision.action)
print(decision.reason)
print(decision.missing_facts)
```

Kết quả dự kiến khi chạy ví dụ

```text
clarify
unknown_wage_region
('work_region',)
```

Bộ định tuyến yêu cầu bổ sung vùng làm việc trước khi tra mức lương. Ví dụ này chỉ chạy bước định tuyến. Xem thêm [các ca kiểm thử](tests/test_query_router.py) và [cách lưu dữ kiện qua nhiều lượt](docs/conversation_d22.md).

### Cấu hình và lỗi thường gặp

- Chỉ tạo `.env` khi cần cấu hình dịch vụ. Sao chép [.env.example](.env.example) nếu chưa có tệp riêng. Xem [settings.py](configs/settings.py) để biết các biến cho Hugging Face, Qdrant, mô hình và teacher. Giữ token, tệp đăng nhập và đường dẫn có chữ ký ngoài Git.
- Nếu pytest báo `SKIPPED`, dùng `-rs` để xem lý do. Lần kiểm tra ngày 23/12 có **1.086 test đạt** trên máy đủ dữ liệu. Bản xuất bằng `git archive` đạt **1.082**, bỏ qua ba test cần dữ liệu riêng và một test cần metadata Git.
- Trên Windows, nếu `FileNotFoundError` xuất hiện khi ghi phiếu kiểm thử vào đường dẫn dài chứa hai mã băm, dùng thư mục dự án ngắn hoặc đặt `PYTEST_DEBUG_TEMPROOT` cho phiên PowerShell trước khi chạy lại pytest.

```powershell
$env:PYTEST_DEBUG_TEMPROOT = (New-Item -ItemType Directory -Path "$env:TEMP\rag-pt" -Force).FullName
& $py -X utf8 -m pytest -q -rs
```

<a id="architecture"></a>

## 2. Kiến trúc và phạm vi

Có hai luồng chính. Luồng nhập liệu tạo kho văn bản có thể truy nguyên. Luồng hỏi đáp dùng ngày áp dụng để chọn bằng chứng. Sơ đồ mô tả các thành phần đang nghiên cứu. [Baseline trích xuất](src/rag/baseline.py) và [thí nghiệm sinh câu trả lời trên Dev](docs/generator_gate_d30.md) được đo riêng.

```mermaid
flowchart TD
    M["Danh mục nguồn và PDF"] --> P["Tách Điều, Khoản, Điểm và bảng"]
    P --> C["Corpus có phiên bản"]
    C --> I["BM25 và chỉ mục BGE-M3 trên Qdrant"]
    C --> G["Đồ thị dẫn chiếu và quy định chuyển tiếp"]
    Q["Câu hỏi và dữ kiện phiên"] --> R["Định tuyến và xác định ngày áp dụng"]
    R -->|Thiếu dữ kiện hoặc ngoài phạm vi| S["Hỏi lại, từ chối hoặc chuyển chuyên gia"]
    R -->|Cần căn cứ| H["Lọc hiệu lực và truy xuất"]
    I --> H
    H --> K["Hợp nhất RRF và xếp hạng lại"]
    G --> E["Bổ sung điều cha và căn cứ liên quan"]
    K --> E
    E --> A["Trích đoạn hoặc sinh câu trả lời thử nghiệm"]
    R -->|Cần tính| T["Máy tính theo quy tắc"]
    G --> T
    A --> V["Kiểm tra nguồn, thời điểm, nội dung và điều kiện"]
    T --> V
    V -->|Đủ căn cứ| O["Phản hồi kèm nguồn"]
    V -->|Chưa đủ| S
```

| Thành phần | Cách triển khai |
|---|---|
| [Thời gian](src/rag/temporal.py) | Tách ngày hỏi `query_date`, ngày sự kiện `event_date` và ngày áp dụng `applicable_date`. Xét khoảng hiệu lực `valid_from ≤ applicable_date < valid_to`. Giá trị `valid_to` rỗng nghĩa là chưa có mốc kết thúc trong kho. |
| [Định tuyến](src/rag/query_router.py) | Sáu hành động gồm trả lời (`answer`), tính (`calculate`), hỏi thêm (`clarify`), dừng do thiếu căn cứ (`abstain`), ngoài phạm vi (`out_of_scope`) và chuyển chuyên gia (`escalate`). Phiên hội thoại lưu trong RAM, hết hạn sau 30 phút không hoạt động. |
| [Truy xuất E6-best](configs/best_retriever_d30.json) | Truy vấn gốc và bản viết lại, BM25 tách theo khoảng trắng và `BAAI/bge-m3`. Lấy 40 kết quả mỗi danh sách, hợp nhất theo thứ hạng với RRF `k=20`, xếp lại 25 ứng viên bằng `BAAI/bge-reranker-v2-m3`. |
| [Mở rộng căn cứ](src/rag/expansion.py) | Tối đa 5 đoạn đầu trong 1.200 token, thêm điều cha và dẫn chiếu một bước trong 1.200 token tiếp theo. [Tra cứu theo số điều](src/rag/exact.py) có đường xử lý riêng. |
| [Sinh câu trả lời](src/utils/generator_gate_d30.py) | Mô hình đối chứng `Qwen/Qwen2.5-7B-Instruct`. Khi chạy cục bộ, dự án đã đo bản GGUF Q4_K_M với llama.cpp. |
| [Kiểm chứng](src/rag/verifier.py) | L1 đối chiếu ID và trích dẫn, L2 kiểm tra thời điểm, L3 kiểm tra mức hỗ trợ của nguồn, L4 xét tính đầy đủ, điều kiện và ngoại lệ cùng [đồ thị dẫn chiếu](src/rag/l4.py). |
| [Tính toán](src/rag/calculator.py) | Dùng quy tắc có phiên bản và `Decimal` cho làm thêm giờ, nghỉ hằng năm và trợ cấp thôi việc. Lưu căn cứ và công thức cùng kết quả. |

<a id="data"></a>

## 3. Văn bản và dữ liệu đánh giá

[Danh mục nguồn](configs/legal_manifest.yaml) có 17 văn bản được đối chiếu ngày 19/12/2026. [Corpus v1](docs/corpus_d10.md) chứa **7.584 đoạn, 7.540 phiên bản và 14 văn bản nguồn**. Bản hợp nhất và hai luật chỉ có bản OCR được tách riêng. 13 khối OCR đã qua rà soát bằng AI vẫn nằm ngoài truy xuất.

Mỗi đoạn có `provision_id` cho đơn vị pháp luật, `version_id` cho phiên bản và `chunk_id` cho đoạn. Hệ thống giữ riêng `verbatim_text` để trích dẫn và `embedding_text` để truy xuất. Corpus v1 ghi hiệu lực ở cấp văn bản. Khi áp dụng cho từng điều khoản cần kiểm tra thêm [sửa đổi và quy định chuyển tiếp](docs/provision_review_d21.md).

Các mốc dưới đây là **giới hạn dữ liệu của dự án** theo danh mục.

| Chủ đề | Bắt đầu hỗ trợ |
|---|---|
| Hợp đồng, thử việc, thời giờ làm việc, nghỉ phép, kỷ luật và chấm dứt hợp đồng | 01/01/2021 |
| Tiền lương, lương tối thiểu vùng và làm thêm giờ | 01/07/2024 |
| Bảo hiểm xã hội | 01/07/2025 |
| Việc làm và bảo hiểm thất nghiệp | 01/01/2015. Giai đoạn 2015–2025 chỉ dùng phần có căn cứ trực tiếp. [Nguồn nghị định lịch sử](docs/update_d9.md) hiện dùng để đối chiếu riêng. |

### Tập đánh giá đã khóa

[Manifest v1](configs/split_manifest.json) dùng seed `20261217`. Các câu cùng nhóm tình huống được giữ chung khi chia tập. [15 điều khoản giữ riêng](configs/heldout_provisions.json) vẫn được lập chỉ mục để kiểm tra khả năng truy xuất.

| Tập | Số câu | Số nhóm | Mục đích |
|---|---:|---:|---|
| Dev | 120 | 101 | Chọn cấu hình và phân tích lỗi |
| Dev Adversarial | 30 | 30 | Kiểm tra tình huống khó trong quá trình phát triển |
| Blind Test | 120 | 91 | Đánh giá cuối sau khi khóa hệ thống |
| Release Adversarial | 30 | 30 | Kiểm tra tình huống khó trong cùng đợt đánh giá cuối |

Chỉ dùng [trình đọc Dev](src/training/eval_data.py) cho quá trình phát triển. Blind Test và Release Adversarial dành cho một đợt đánh giá Ngày 43. [Kiểm tra toàn vẹn](docs/freeze_d18.md) đọc byte để đối chiếu mã băm, không dùng nhãn của hai tập này để chọn cấu hình.

<a id="evaluation"></a>

## 4. Kết quả trên Dev và quyết định huấn luyện

### Truy xuất

Trong [thí nghiệm Ngày 29](docs/reranker_gate_d29.md), 93/120 câu Dev cần căn cứ. Với cùng ngân sách 2.400 token, số câu tìm đủ một bộ mã căn cứ là **63/93** khi tắt xếp hạng lại, **69/93** khi xếp lại 25 đoạn và **68/93** khi xếp lại 40 đoạn. Dự án giữ cấu hình 25 đoạn. Tìm đủ mã phiên bản chưa bảo đảm đoạn trích chứa đủ điều kiện để trả lời.

### Sinh câu trả lời

[Đối chứng Ngày 30](docs/generator_gate_d30.md) dùng cùng Qwen2.5-7B-Instruct gốc cho hai nhánh. E6-best cung cấp các đoạn tìm được. Oracle cung cấp căn cứ tham chiếu từ nhãn Dev. Một câu thành công toàn bộ khi đúng hành động, đủ nội dung và đầu ra không bị cắt.

| Chỉ số | E6-best + Qwen gốc | Oracle + Qwen gốc |
|---|---:|---:|
| Thành công toàn bộ | **51/120 (42,50%)** | **62/120 (51,67%)** |
| Đúng hành động | 85/120 (70,83%) | 77/120 (64,17%) |
| Đúng nội dung trong số đã trả lời | 55/106 (51,89%) | 75/106 (70,75%) |
| Mã hành động không hợp lệ | 10 | 18 |

Chênh lệch tỷ lệ thành công của E6-best so với Oracle là −9,17 điểm phần trăm. Khoảng tin cậy 95% từ −21,24 đến +2,59 bao gồm 0. Trong 69 câu tìm đủ mã, E6-best vẫn trượt 27 câu. Nhóm 27 câu không cần căn cứ chỉ có một câu thành công.

**Cách đọc kết quả.** Thí nghiệm dùng nhãn Dev để chọn câu cần nguồn và ngày lọc. Router, máy tính và bộ kiểm chứng nằm ngoài phép đo này. Hai nhánh dùng chung 27 đầu vào, tổng cộng 213 phản hồi được chấm cho 240 lượt so sánh. Mốc 67/120 [Ngày 25](docs/gate_decisions.json) dùng lượt sinh và phiếu chấm khác. Không thể suy ra mức thay đổi chất lượng chỉ từ hai điểm này. Xem [số liệu Ngày 30](docs/generator_gate_d30.json) và [thử nghiệm đầu cuối sau audit](docs/remediation_d24_d25_round3.md).

| Quyết định | Trạng thái và căn cứ |
|---|---|
| Gate A · Ưu tiên xử lý lỗi | Tiếp tục rà cả truy xuất, định tuyến và sinh câu trả lời. [Biên bản các lần đánh giá](docs/gate_decisions.md) ghi rõ thay đổi sau audit. |
| Gate B · Huấn luyện truy xuất | **Đóng.** [Rà mẫu âm](docs/false_negative_audit.md) chưa có mẫu được người duyệt xác nhận. Giữ embedding và reranker gốc. E7, E8, E9 chưa chạy. |
| Gate C · Huấn luyện bộ sinh | **Chỉ thử nghiệm.** Đã kiểm tra kỹ thuật QLoRA và tạo dự thảo SFT. Còn thiếu duyệt độc lập và bộ huấn luyện đáp ứng yêu cầu về chất lượng, độ phủ, cân bằng hành động. |

<a id="sft"></a>

## 5. Teacher, dữ liệu SFT và QLoRA

Teacher là quy trình tạo câu trả lời dự thảo để tinh chỉnh có giám sát (SFT). [Lượt so sánh 4B và 14B](docs/teacher_14b.md) cho kết quả tốt nhất 73/100 khi Qwen3-14B có thêm quy tắc hỗ trợ. Trên một bộ khác, [quy trình Gemini tách phân tích khỏi viết câu trả lời](docs/teacher_staged.md) đạt 89/100 ban đầu và 97/100 sau khi viết gọn bảy câu và đính chính một nhãn. Nếu giữ riêng cả năm câu còn bất đồng thì còn 95/100. Claude tham gia chấm và rà chéo. Các kết quả này vẫn cần người duyệt trước khi chọn teacher để sinh hàng loạt.

| Bộ dự thảo | Kết quả kiểm tra tự động | Giới hạn |
|---|---|---|
| [Pilot 160 mẫu](docs/sft_pilot_d31.md) | [Sau rà lại](docs/sft_recovery.md) có 44 mẫu đạt, 116 mẫu cách ly, trong đó 13 mẫu đồng thời trượt kiểm tra ngữ nghĩa | Bốn bài tính khớp công cụ nhưng có cảnh báo gần trùng. |
| [Tra cứu và trích nguyên văn](docs/sft_recovery.md) | 3.063 ứng viên, chọn 1.500 mẫu chia 1.200/300. Không có cảnh báo trong 360.000 cặp chéo. | Có 4.648 cặp gần nhau trong từng tập. [Lọc chặt hơn](docs/sft_sensitivity.json) còn 475 mẫu, trong đó 408 câu từ chối. |
| [Tình huống có đủ căn cứ](docs/sft_scenarios.md) | 22/101 câu đạt ban đầu. Viết lại 33 câu, thêm 17 câu đạt. Tổng **39 câu** thuộc 25 chủ đề, 36 điều, 6 văn bản, chia 28/11. | 62 câu bị giữ riêng. Cả 39 câu được chọn đều có hành động trả lời, sáu câu cần hai căn cứ. |

Lượt mới kiểm tra 45 nhận định. Khi bỏ căn cứ tương ứng, cả 69 phép thử với các đoạn còn lại đều không đạt ngưỡng hỗ trợ của mô hình kiểm tra ngữ nghĩa (NLI). Trong 741 cặp câu hỏi được giữ, không có cặp vượt ngưỡng gần trùng. [Báo cáo chi tiết](docs/sft_scenarios.json) ghi lại từng tiêu chí. Các kiểm tra này vẫn có thể bỏ sót ngoại lệ pháp lý và câu diễn đạt tương đương.

**Không cộng các tập trên thành số mẫu huấn luyện.** Bộ 475 là một phép lọc trên bộ 1.500. Các tập dự thảo lưu riêng với `training_allowed=false` và `review_status=pending_human`. Hiện có **0 mẫu được cấp phép huấn luyện**.

[Ngày 33](docs/dry_run_d33.md) đã chạy thử 50 bước QLoRA 4-bit, FP16 trên Colab T4 bằng dữ liệu mã hàng giả lập. Chỉ tính loss trên phần trả lời và token kết thúc. Đã ghi và khôi phục checkpoint bước 25 từ Drive, đối chiếu SHA-256. PyTorch cấp phát tối đa 8.886 MiB. L4 báo HTTP 503 nên chưa có số đo trên L4. Thử nghiệm này kiểm tra kỹ thuật trước khi huấn luyện trên dữ liệu pháp lý.

<a id="replay"></a>

## 6. Tái lập và duyệt dữ liệu

### Thu thập nguồn trên máy mới

Đọc [danh sách nguồn đã đối chiếu](docs/source_checks_d2.csv) trước khi tải. Crawler tạo thư mục mới trong `data/raw/`, có chỉ mục `index.json`. Đợt gốc gồm 17 trang thông tin, 19 PDF gốc và 14 PDF Công báo bổ sung từ máy. [Sổ nguồn Ngày 3](docs/source_checks_d3.csv) ghi mã băm của từng tệp.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.ingestion.crawler --help
& $py -X utf8 -m src.ingestion.crawler
```

Chỉ dùng bản thu thập `status=complete` đã qua kiểm tra. Để kiểm tra ngoại tuyến, thay đường dẫn trong ví dụ bằng chỉ mục thật ở dòng `Report`. Lệnh thứ hai bên dưới dành cho máy có đủ bản lưu nguồn Ngày 2.

```powershell
& $py -X utf8 -m src.ingestion.crawler --verify "data/raw/<snapshot>/index.json"
& $py -X utf8 -m src.ingestion.crawler --offline --manual-dir outputs/d2_sources --supplements outputs/d2_sources
```

Nếu PDF đổi mã băm hoặc thông tin văn bản không khớp, đối chiếu lại nguồn trước khi duyệt bản mới. Để dựng lại corpus cần thêm Poppler `pdftotext`, dữ liệu OCR và các bước rà soát trong [hướng dẫn parser](docs/parser_d5.md), [kiểm tra tính đầy đủ](docs/parser_completeness_d6.md), [tách đoạn](docs/chunker_d7.md), [đồ thị](docs/backlog_review_d8.md) và [xuất corpus](docs/corpus_d10.md).

### Phát lại phép đo trên máy có dữ liệu

Cần các tệp riêng đúng phiên bản. Trong đó có `data/processed/corpus_v1.jsonl`, đồ thị, các tệp `data/eval/`, chỉ mục, công cụ Ngày 10 và kết quả đã khóa của các đợt trước. [Hướng dẫn Ngày 30](docs/generator_gate_d30.md) liệt kê phụ thuộc cho phép so sánh. Chạy trong một phiên PowerShell riêng.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }

$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
& $py -X utf8 -m src.utils.generator_gate_d30 replay
if ($LASTEXITCODE) { throw "Retrieval mismatch" }
& $py -X utf8 -m src.utils.generator_gate_d30 final | Out-Null
if ($LASTEXITCODE) { throw "Evaluation mismatch" }
Get-FileHash outputs/day30/final.json, docs/generator_gate_d30.json
```

Để phát lại [đợt tình huống](docs/sft_scenarios.md), cần thêm hai tệp đầu vào riêng trong `data/train/scenario_v1/`, bản dự thảo [đợt trước](docs/sft_recovery.md) và bộ nhớ đệm NLI, BGE. Nếu thiếu kết quả tính, chương trình có thể gọi GPU cục bộ và ghi chi phí. Dùng thư mục phiên bản riêng khi đo mới để giữ nguyên kết quả đã khóa.

```powershell
& $py -X utf8 -m src.training.sft_scenarios
if ($LASTEXITCODE) { throw "Scenario replay failed" }
Get-FileHash outputs/sft_scenarios/v1/report.json, docs/sft_scenarios.json
```

### Phiếu duyệt tại máy

| Hàng đợi | Mở tệp HTML từ thư mục dự án |
|---|---|
| `teacher` · 6 đề xuất sau rà bất đồng | `outputs/sft_recovery/teacher.html` |
| `pilot` · 160 mẫu đã kiểm tra lại | `outputs/sft_recovery/pilot.html` |
| `strata` · 150 mẫu tra cứu phân tầng | `outputs/sft_recovery/strata.html` |
| `scenarios` · 39 tình huống, ưu tiên 6 câu nhiều căn cứ | `outputs/sft_scenarios/scenarios.html` |
| `scenario_holds` · 62 câu cần xử lý | `outputs/sft_scenarios/scenario_holds.html` |

Người duyệt kiểm tra câu hỏi, điều kiện, ngoại lệ, ngày áp dụng và từng căn cứ, ghi lý do rồi tải JSON. Lệnh đầu xem tình trạng hàng đợi. Chỉ chạy lệnh thứ hai sau khi có phiếu của đúng bộ câu.

```powershell
& $py -X utf8 -m src.training.sft_receipts scenarios
& $py -X utf8 -m src.training.sft_receipts scenarios "$HOME\Downloads\scenarios_marks.json"
```

[Sổ phiếu](src/training/sft_receipts.py) đối chiếu mã băm, báo phiếu lặp, mục còn thiếu và ý kiến mâu thuẫn. Tên người duyệt do người dùng nhập. Việc nhập phiếu không tự mở quyền huấn luyện.

<a id="compute"></a>

## 7. Phần cứng và ngân sách

- **Máy phát triển** dùng Intel Core i5-12500H, khoảng 16 GiB RAM và RTX 3050 Laptop 4 GiB. [Đo riêng Qwen GGUF](docs/local_d11.md) với 18 lớp trên GPU đạt trung bình 13,10 token/giây. Tốc độ này chỉ phản ánh bước sinh trong phép thử Ngày 11.
- **Kaggle** đã dùng T4 để [đối chiếu reranker](docs/reranker_d14.md). **Colab** dùng T4 cho các lượt thử, bao gồm [khôi phục checkpoint](docs/dry_run_d33.md). Cần kiểm tra GPU thực nhận, bộ nhớ, CUDA và chi phí trước mỗi phiên mới.
- **Ngân sách dự án** là 200 CU. [Sổ chi phí](logs/compute_budget.csv) ghi nhận 0,36 CU đã dùng cho thử nghiệm đến 23/12/2026. Số dư cuối ghi trong sổ là 199,29 CU, có thể khác số dư trực tuyến. Kiểm tra tài khoản trước khi cấp máy.

| Hạng mục theo [cấu hình](configs/settings.py) | Trần CU |
|---|---:|
| Thử nghiệm | 10 |
| Huấn luyện embedding / reranker | 20 / 20 |
| QLoRA v1 / v2 tùy chọn | 45 / 25 |
| Đánh giá và xuất mô hình | 20 |
| Dự phòng | 60 |

Dùng [compute_logger.py](src/utils/compute_logger.py) để kiểm tra dự toán bằng `check_planned_run` trước phiên và ghi `append_run` sau phiên. Máy cục bộ và Kaggle miễn phí ghi 0 CU. Sổ CSV không tự dừng runtime.

```powershell
& $py -X utf8 -c "from src.utils.compute_logger import summarize_cu_by_stage; print(summarize_cu_by_stage())"
```

<a id="roadmap"></a>

## 8. Lộ trình còn lại

| Mốc | Việc cần hoàn thành |
|---|---|
| Trước Ngày 34 | Duyệt độc lập teacher và các mẫu phân tầng, rà các nhóm gần trùng, tăng số câu có nhiều điều kiện và nhiều văn bản, kiểm tra lại phân tập. Chỉ mở Gate C cho huấn luyện khi có quyết định mới. |
| Ngày 34–35 | Nếu đủ điều kiện, huấn luyện QLoRA v1, so sánh E10 với mô hình gốc trên cùng ngữ cảnh Dev. Xem xét v2 theo phân tích lỗi và ngân sách, kiểm tra chất lượng sau lượng tử hóa. |
| Ngày 36–39 | Hoàn thiện phản hồi có cấu trúc, kiểm chứng độc lập, sửa có giới hạn và gọi công cụ tính. Đo riêng ảnh hưởng của các thành phần trên Dev. |
| Ngày 40–42 | Dựng API FastAPI và giao diện Gradio, kiểm thử riêng tư, cô lập phiên, chống chèn lệnh, cập nhật và khôi phục dữ liệu. Khóa tiêu chí phát hành và hai cấu hình đánh giá. |
| Ngày 43–45 | Chạy đợt đánh giá cuối, rà lỗi nghiêm trọng, báo cáo độ bất định và chi phí, chọn phạm vi phát hành. |

[Tiêu chí phát hành](configs/release_criteria.yaml) đang là bản dự thảo. Cấp 1 dành cho báo cáo nghiên cứu và mã nguồn. Cấp 2 là bản trình diễn giới hạn khi đạt các tiêu chí kỹ thuật. Dịch vụ tư vấn công khai nằm ngoài phạm vi kế hoạch 45 ngày.

<a id="docs"></a>

## 9. Bản đồ mã nguồn và tài liệu

| Đường dẫn | Nội dung |
|---|---|
| [configs/](configs/) | Danh mục nguồn, giới hạn chi phí, cấu hình thí nghiệm, mã băm tập đánh giá và tiêu chí phát hành |
| [src/ingestion/](src/ingestion/) | Tải và xác minh nguồn, tách cấu trúc pháp luật, tạo corpus, lập đồ thị và so sánh phiên bản |
| [src/rag/](src/rag/) | Định tuyến, quản lý phiên, truy xuất, tính toán và kiểm chứng |
| [src/training/](src/training/) | Đánh giá trên Dev, chuẩn bị dữ liệu, thử teacher, quản lý phiếu và thử QLoRA |
| [src/utils/](src/utils/) | Kiểm tra chia tập, thí nghiệm đối chứng, báo cáo và sổ chi phí |
| [tests/](tests/) · [notebooks/](notebooks/) | Kiểm thử hồi quy và mã tạo embedding |
| [api/](api/) · [app/](app/) | Thư mục dành cho hai thành phần phục vụ và giao diện, hiện chưa có ứng dụng để khởi động |
| [docs/](docs/) · [logs/compute_budget.csv](logs/compute_budget.csv) | Biên bản, thống kê tổng hợp và kết quả đã đo |
| `data/` · `outputs/` · `checkpoints/` | Dữ liệu riêng, đầu ra trung gian và trọng số được loại khỏi Git theo [.gitignore](.gitignore) |

[CI](.github/workflows/ci.yml) kiểm tra phụ thuộc, import, Ruff và pytest. [Kiểm tra nguồn hằng tuần](.github/workflows/weekly_source_check.yml) đọc danh mục, kiểm tra hạn xác minh và báo các phiên bản cần rà. Việc duyệt và phát hành bản dữ liệu mới là bước riêng.

### Tra cứu báo cáo theo giai đoạn

| Giai đoạn | Tài liệu chính |
|---|---|
| Ngày 1–6 · Nguồn và nhãn | [Xác minh nguồn](docs/source_verification_d2.md) · [Quy tắc gán nhãn](docs/annotation_guideline.md) · [Thử gán nhãn](docs/annotation_pilot_d3.md) · [Parser](docs/parser_d4.md) · [OCR](docs/parser_d5.md) · [Kiểm tra tái dựng](docs/parser_completeness_d6.md) |
| Ngày 7–12 · Kho và chỉ mục | [Tách đoạn](docs/chunker_d7.md) · [Đồ thị](docs/reference_graph_d8.md) · [Rà tồn đọng](docs/backlog_review_d8.md) · [Cập nhật](docs/update_d9.md) · [Corpus](docs/corpus_d10.md) · [GGUF](docs/local_d11.md) · [Chỉ mục](docs/indexes_d12.md) |
| Ngày 13–18 · Truy xuất và khóa tập | [Truy xuất](docs/retrieval_d13.md) · [Reranker](docs/reranker_d14.md) · [Router](docs/router_d15.md) · [Xác minh trích dẫn](docs/verifier_d16.md) · [Chia tập](docs/splits_d17.md) · [Đóng băng](docs/freeze_d18.md) |
| Ngày 19–23 · Đối chứng | [E0 và Oracle](docs/evaluation_report.md) · [Thời điểm](docs/temporal_d20.md) · [Rà dẫn chiếu](docs/reference_review_d20.md) · [Chuyển tiếp](docs/provision_review_d21.md) · [Hội thoại](docs/conversation_d22.md) · [So sánh cấu hình](docs/ablation_d23.md) |
| Ngày 24–25 · Kiểm chứng và audit | [NLI và máy tính](docs/verifier_d24.md) · [Gate A](docs/gate_decisions.md) · [Sửa vòng 1](docs/audit_remediation_d24_d25.md) · [Vòng 2](docs/audit_remediation_round2_d24_d25.md) · [Vòng 3](docs/remediation_d24_d25_round3.md) |
| Ngày 26–30 · Chọn mô hình | [Teacher](docs/teacher_selection.md) · [Mẫu âm](docs/false_negative_audit.md) · [Dense](docs/dense_gate_d28.md) · [Reranker](docs/reranker_gate_d29.md) · [E6-best và Oracle](docs/generator_gate_d30.md) |
| Ngày 31–33 và sau đó · SFT | [Pilot](docs/sft_pilot_d31.md) · [Chất lượng dữ liệu](docs/data_quality_d32.md) · [Qwen3-4B](docs/teacher_candidate_d32.md) · [Thử QLoRA](docs/dry_run_d33.md) · [Qwen3-14B](docs/teacher_14b.md) · [Teacher hai bước](docs/teacher_staged.md) · [Rà dự thảo](docs/sft_recovery.md) · [Tình huống có căn cứ](docs/sft_scenarios.md) |
