# Bản đồ mã nguồn

Bạn sẽ biết mở tệp nào để lần theo câu hỏi, kiểm tra một đoạn luật hoặc tìm chương trình tạo ra số liệu.
Bạn sẽ phân biệt mã phục vụ người hỏi với mã thí nghiệm và biết cách chạy các kiểm thử phù hợp trên máy cá nhân.

## Bắt đầu từ hành vi quan sát được

Một **module** là tệp Python có thể nhập vào chương trình khác. **Package** là gói gom các module liên quan.
Tên thư mục giúp định vị trách nhiệm. Tên hàm cho biết chỗ cần đặt câu hỏi về đầu vào và đầu ra.
Một **pipeline** là chuỗi bước nối nhau. Dự án dùng **RAG**, tức tìm văn bản liên quan rồi dùng văn bản đó để trả lời.

**Ví dụ minh họa.** Có 2 câu “tôi làm thêm bao nhiêu giờ” và “tôi làm thêm 2 giờ, được bao nhiêu tiền”.
Nếu câu sau không đến bước tính, hãy tìm quyết định định tuyến trước khi kiểm tra phép nhân.
Nhìn riêng công thức không cho biết chương trình đã hiểu câu hỏi thế nào.

| Điều cần giải thích | Điểm vào | Theo tiếp |
|---|---|---|
| Người dùng vừa bấm Gửi | [`ask()`](../../app/gradio_app.py) | [`message()` rồi `answer()`](../../api/main.py) |
| Câu bổ sung có dùng dữ kiện cũ không | [`Baseline.run_turn()`](../../src/rag/baseline.py) | [`Conversations.turn()`](../../src/rag/conversation.py) |
| Chạy một câu độc lập | [`Baseline.run()`](../../src/rag/baseline.py) | `_execute()` trong cùng lớp |
| Vì sao lấy bản luật này | [`Decision.retrieve()`](../../src/rag/query_router.py) | [`VectorStore.search()`](../../src/rag/vector_store.py) hoặc [`lookup()`](../../src/rag/exact.py) |
| Vì sao hỏi lại dù đã có con số | [`ModelRouter.route()`](../../src/rag/model_router.py) | [`inputs()`](../../src/rag/calc_routing.py) rồi [`read()`](../../src/rag/calc_inputs.py) |
| Một kết quả được tính điểm thế nào | [`score()`](../../src/training/pipeline_score.py) | [`assess()` và `summarize()`](../../src/training/evaluator.py) |

Khi đọc, ghi lại câu gốc, ngày áp dụng, hành động, lý do và mã đoạn qua từng bước.
Một hàm có trong kho chưa chắc được gọi trong cấu hình đang chạy. Hãy đối chiếu nơi tạo đối tượng và các nhánh điều kiện.

## Thư mục gốc và những gì Git giữ lại

**Git** quản lý lịch sử tệp. Một thư mục trống vẫn có thể là nơi mã chờ dữ liệu dung lượng lớn.
**Artifact** là tệp do một bước tạo ra cho bước khác dùng, chẳng hạn chỉ mục tìm kiếm.
**Ví dụ minh họa.** Nếu một bước sinh 3 tệp chỉ mục nhưng chỉ mã tạo tệp được đưa lên Git, tải kho về vẫn thiếu cả 3 đầu vào.

| Đường dẫn | Vai trò và tệp nên mở |
|---|---|
| `.github/workflows/` | [Kiểm thử tự động](../../.github/workflows/ci.yml) và [kiểm tra nguồn định kỳ](../../.github/workflows/weekly_source_check.yml) |
| `api/` | API, giao diện gọi giữa chương trình, do [`create_app()`](../../api/main.py) dựng |
| `app/` | Trang trò chuyện và ô xem căn cứ trong [`build()`](../../app/gradio_app.py) |
| `configs/` | [Đường dẫn và tham số](../../configs/settings.py), danh mục luật, điều kiện chấm và kịch bản nghiên cứu |
| `data/raw/` | Bản nguồn nguyên trạng do [`crawl()`](../../src/ingestion/crawler.py) lưu |
| `data/processed/` | [Kho luật](../../src/ingestion/corpus.py), bản tách, đồ thị và [chỉ mục từ](../../src/rag/bm25.py) |
| `data/eval/` | Dữ liệu đánh giá giữ riêng. [`load_dev()`](../../src/training/eval_data.py) chỉ cho đọc nhãn phát triển |
| `data/train/` | Nơi dành cho dữ liệu huấn luyện. [Biên bản khóa đề](../freeze_d18.md) giải thích kiểm tra thư mục này |
| `data/qdrant_storage/`, `data/snapshots/`, `data/releases/` | Chỉ mục, bản lưu và bộ kho theo phiên bản, đều [nằm ngoài Git](../../.gitignore) |
| `docs/` và `docs/guide/` | [Hồ sơ nghiên cứu](../research_report.md) và [lộ trình học](README.md) |
| `logs/` | [Sổ chi phí](../../logs/compute_budget.csv) ghi tài nguyên cho từng lần chạy |
| `notebooks/` | [`d12_bge.py`](../../notebooks/d12_bge.py) là tập lệnh tạo vector đoạn luật, có thể dùng trong môi trường máy thuê |
| `outputs/` | Kết quả trung gian, mô hình, môi trường phụ, tệp tạm và dữ liệu riêng của thí nghiệm. Xem [quy tắc loại tệp](../../.gitignore) |
| `checkpoints/` | Bản lưu trạng thái học để khôi phục, [không đưa lên Git](../../.gitignore) |
| `src/` | [Gói mã nguồn](../../src/__init__.py) gồm `ingestion/`, `rag/`, `training/`, `utils/`, tra theo bảng bên dưới |
| `tests/` | Kiểm thử và [cấu hình thư mục tạm](../../tests/conftest.py) |
| `tests/fixtures/` | Fixture là dữ liệu dựng sẵn cho kiểm thử, ví dụ [mẫu tách điều khoản](../../tests/fixtures/legal_parser.json) |

Ở thư mục gốc, [`pyproject.toml`](../../pyproject.toml) quy định môi trường và công cụ kiểm tra.
[`.gitattributes`](../../.gitattributes) giữ kiểu xuống dòng cho hồ sơ chia tập để tránh đổi mã băm khi đổi hệ điều hành.
[`.env.example`](../../.env.example) liệt kê biến môi trường mẫu. [`.gitignore`](../../.gitignore) loại tệp chứa khóa thật.
[Giới thiệu dự án](../../README.md) trình bày kết quả tổng quát. Đối chiếu với phép đo và hàm cụ thể trước khi gán kết quả cho mã hiện tại.

## Từ văn bản đến kho tra cứu

**Ingestion** là quá trình thu nhận, tách, kiểm tra và chuẩn bị dữ liệu.
Một **snapshot** là bản lưu đầu vào tại một lần lấy. **Manifest** là danh mục mô tả nguồn, thời điểm và điều kiện được dùng.

| Tệp trong `src/ingestion/` | Điểm đọc | Nhiệm vụ |
|---|---|---|
| [`__init__.py`](../../src/ingestion/__init__.py) | Gói hoặc điểm chạy | Đánh dấu gói nhập dữ liệu, không tự tải văn bản. |
| [`manifest.py`](../../src/ingestion/manifest.py) | `load_legal_manifest()` | Đọc danh mục nguồn, kiểm tra cấu trúc, ngày và phạm vi chủ đề. |
| [`crawler.py`](../../src/ingestion/crawler.py) | `crawl()` | Lấy tệp từ nguồn đã chọn vào thư mục riêng để còn đối chiếu bằng `verify()`. |
| [`parse_snapshot.py`](../../src/ingestion/parse_snapshot.py) | `build()` | Tạo lớp văn bản từ bản nguồn đã kiểm tra, gọi các bước tách cấu trúc. |
| [`scan_pages.py`](../../src/ingestion/scan_pages.py) | `recognize()` | Dùng OCR, nhận dạng chữ từ ảnh, cho trang quét và biểu mẫu xoay. |
| [`legal_parser.py`](../../src/ingestion/legal_parser.py) | `parse_legal_text()` | Tách các phần theo vị trí gốc để có thể ghép lại nguyên văn. |
| [`wage_tables.py`](../../src/ingestion/wage_tables.py) | `extract_tables()` | Lấy vùng chữ của bảng lương theo tháng, giờ và phụ lục địa bàn. |
| [`completeness.py`](../../src/ingestion/completeness.py) | `audit_document()` | Đối chiếu kết quả tách với đầu vào và các lớp chữ lưu sẵn. |
| [`chunker.py`](../../src/ingestion/chunker.py) | `chunk_block()` | Tạo chunk, tức đoạn có mã, vị trí, nguyên văn và phiên bản. |
| [`corpus.py`](../../src/ingestion/corpus.py) | `build()` | Chốt corpus, tức kho đoạn luật dùng chung, và kiểm tra đầu vào. |
| [`publish_corpus.py`](../../src/ingestion/publish_corpus.py) | `publish()` | Đưa đúng bản đã chốt lên kho dữ liệu riêng khi được gọi, tách khỏi luồng hỏi đáp. |
| [`reference_graph.py`](../../src/ingestion/reference_graph.py) | `assemble()` | Dựng đồ thị dẫn chiếu, trong đó cạnh nối nơi dẫn với nơi được dẫn. |
| [`review_references.py`](../../src/ingestion/review_references.py) | `review()` | Áp quyết định đã rà cho từng chỗ dẫn mà không đổi bản nguồn. |
| [`reference_sources.py`](../../src/ingestion/reference_sources.py) | `materialize()` | Dựng lại văn bản chỉ dùng để đọc đối chiếu từ tệp đã định trước. |
| [`reference_reviews.py`](../../src/ingestion/reference_reviews.py) | `reviewed_dates()` | Đọc lịch sử rà theo ngày để xác định thời điểm đã kiểm tra. |
| [`dated_references.py`](../../src/ingestion/dated_references.py) | `DatedGraph.resolve()` | Giải dẫn chiếu theo ngày và phân biệt liên kết đọc thêm với căn cứ. |
| [`reference_reader.py`](../../src/ingestion/reference_reader.py) | `Reader.previews()` | Tạo đoạn xem trước để rà, không tự đưa vào chỉ mục. |
| [`amendments.py`](../../src/ingestion/amendments.py) | `corrected_interval()` | Hiệu chỉnh khoảng hiệu lực theo sửa đổi đã rà mà vẫn giữ mã nguồn. |
| [`unemployment_history.py`](../../src/ingestion/unemployment_history.py) | `build()` | Dựng văn bản lịch sử bảo hiểm thất nghiệp phục vụ so sánh riêng. |
| [`updater.py`](../../src/ingestion/updater.py) | `compare()` | So hai bản đã tách để tạo danh sách thay đổi cần duyệt. |
| [`releases.py`](../../src/ingestion/releases.py) | `Releases.promote()` | Kiểm tra tính nhất quán rồi đổi bản đang dùng, có `rollback()` để quay lại. |

### Đọc SQL ở đâu?

**SQL** là ngôn ngữ khai báo cách lưu và truy vấn dữ liệu dạng bảng. **SQLite** là bộ máy cơ sở dữ liệu làm việc với tệp.
Kho đặt các câu SQL ngay trong Python. Có hai việc dễ nhầm, đăng ký phiên bản và lập chỉ mục từ.

**Ví dụ minh họa.** Mã điều khoản P có bản A dùng từ ngày 1 đến trước ngày 10 và bản B từ ngày 10.
Đăng ký B là hợp lệ vì khoảng không chồng nhau. Nếu cho B bắt đầu ngày 9, hai bản cùng có hiệu lực ngày 9.
Khi tìm vào ngày 10, chỉ B được qua điều kiện thời gian.

[`init_registry()` và `register()`](../../src/ingestion/chunker.py) tạo bảng `versions`, kiểm tra mã đã tồn tại và khoảng chồng lấn.
Bảng `points` nối mã điểm trong kho vector với mã đoạn duy nhất.
Nếu sửa chữ nhưng vẫn dùng mã phiên bản cũ, chữ ký nội dung có thể đổi và bước đăng ký sẽ từ chối.

[`build()`](../../src/rag/bm25.py) tạo `docs` chứa đoạn, phiên bản, khoảng ngày và chiều dài.
`postings` ghi một từ xuất hiện bao nhiêu lần trong từng đoạn. `frequencies` đếm số đoạn có từ đó. `meta` giữ cấu hình và thống kê.
[`search()`](../../src/rag/bm25.py) nối bảng qua mã nội bộ bằng câu lệnh sau.

```sql
                SELECT d.chunk,d.version,d.length,p.tf FROM postings p JOIN docs d ON p.doc=d.id
                WHERE p.term=? AND d.start<=? AND d.stop>?
```

Các dấu `?` nhận lần lượt từ đang xét, ngày đầu và ngày cuối của khoảng cần tra ở dạng số.
Điều kiện cuối loại bản hết hiệu lực ngay đầu ngày cuối cần tra.
Nếu chỉ lấy các dòng chứa từ, bản đã hết hiệu lực vẫn có thể xếp cao.
SQL chỉ áp dụng ngày được truyền vào. [`resolve()`](../../src/rag/temporal.py) có thể đã hiểu sai thời điểm từ câu gốc.

## Từ câu hỏi đến phản hồi

Đọc theo thứ tự luồng bên dưới. Một lượt có thể kết thúc sau bước định tuyến.
Mô hình viết chỉ tham gia khi [`pipeline()`](../../api/engine.py) truyền hàm viết cho `Baseline`.

| Tệp trong `src/rag/` | Điểm đọc | Nhiệm vụ |
|---|---|---|
| [`__init__.py`](../../src/rag/__init__.py) | Gói hoặc điểm chạy | Đánh dấu gói xử lý câu hỏi, không tự mở mô hình. |
| [`baseline.py`](../../src/rag/baseline.py) | `Baseline._execute()` | Điều phối các nhánh trả lời, hỏi thêm, tính, dừng và chọn đoạn thay thế. |
| [`accents.py`](../../src/rag/accents.py) | `Accents.restore()` | Đề xuất cách đặt lại dấu cho câu tiếng Việt thiếu dấu. |
| [`conversation.py`](../../src/rag/conversation.py) | `Conversations.turn()` | Gắn lượt mới với chủ phiên, bối cảnh và phiên bản trạng thái. |
| [`turn_facts.py`](../../src/rag/turn_facts.py) | `parse()` | Đọc dữ kiện có kiểu từ lượt bổ sung, không tự xác nhận đủ điều kiện hưởng. |
| [`fact_extraction.py`](../../src/rag/fact_extraction.py) | `extract_overtime()` | Đọc dữ kiện tăng ca theo từng vế, dùng chung cho hội thoại và định tuyến. |
| [`temporal.py`](../../src/rag/temporal.py) | `resolve()` | Phân biệt ngày hỏi, ngày xảy ra sự kiện và ngày áp dụng luật. |
| [`transitions.py`](../../src/rag/transitions.py) | `decide()` | Chọn hướng dẫn chuyển tiếp theo dữ kiện rõ ràng của trường hợp. |
| [`query_router.py`](../../src/rag/query_router.py) | `QueryRouter.route()` | Chọn hành động theo quy tắc và xác định thông tin còn thiếu. |
| [`model_router.py`](../../src/rag/model_router.py) | `ModelRouter.route()` | Kết hợp kết quả mô hình đọc câu với quy tắc và kiểm tra số liệu. |
| [`router_slots.py`](../../src/rag/router_slots.py) | `decide()` | Dùng slot, tức trường thông tin đã đọc, để xác định hành động và ngày. |
| [`router_checklist.py`](../../src/rag/router_checklist.py) | `route()` | Đối chiếu điều người hỏi muốn biết với danh sách nhu cầu và dữ kiện cần thiết. |
| [`router_private.py`](../../src/rag/router_private.py) | `render()` | Soạn yêu cầu phân biệt quy định chung với việc phải đọc hồ sơ riêng. |
| [`query_rewriter.py`](../../src/rag/query_rewriter.py) | `rewrite()` | Bổ sung từ phục vụ tìm kiếm và giữ riêng câu gốc. |
| [`exact.py`](../../src/rag/exact.py) | `lookup()` | Tra đúng một dẫn chiếu văn bản theo cấu trúc và ngày. |
| [`bm25.py`](../../src/rag/bm25.py) | `search()` | Tìm theo từ bằng BM25, cách chấm dựa trên độ hiếm, số lần gặp từ và độ dài đoạn. |
| [`dense.py`](../../src/rag/dense.py) | `build()` | Lập kho vector trong Qdrant, phần mềm lưu và tìm các dãy số biểu diễn nghĩa. |
| [`encode_queries.py`](../../src/rag/encode_queries.py) | `BGEEncoder` | Dùng mô hình BGE-M3 chuyển câu hỏi thành vector cùng loại với đoạn luật. |
| [`vector_store.py`](../../src/rag/vector_store.py) | `VectorStore.search()` | Gọi tìm theo từ, theo nghĩa, kết hợp thứ hạng hoặc xếp lại theo chế độ. |
| [`reranker.py`](../../src/rag/reranker.py) | `rerank()` | Dùng reranker, mô hình đọc chung câu và đoạn, để sắp lại ứng viên. |
| [`gpu_worker.py`](../../src/rag/gpu_worker.py) | Gói hoặc điểm chạy | Khối `__main__` giữ mô hình tìm kiếm trên GPU, bộ xử lý đồ họa, và nhận từng yêu cầu. |
| [`expansion.py`](../../src/rag/expansion.py) | `Expander.expand()` | Bổ sung khoản cha và dẫn chiếu trong giới hạn độ dài. |
| [`answer_context.py`](../../src/rag/answer_context.py) | `Library.render()` | Ghép các phần của khoản theo thứ tự luật để mô hình đọc liền mạch. |
| [`answer_gap.py`](../../src/rag/answer_gap.py) | `needed()` | Đọc kết quả kiểm tra xem có còn cần hỏi dữ kiện quyết định trước khi viết. |
| [`answer_writer.py`](../../src/rag/answer_writer.py) | `AnswerWriter.run()` | Gọi mô hình viết, kiểm tra đầu ra và trả lý do nếu không dùng được. |
| [`answer_cases.py`](../../src/rag/answer_cases.py) | `note()` | Nêu điều kiện mà kết quả còn phụ thuộc khi người hỏi chưa nói rõ. |
| [`answer_check.py`](../../src/rag/answer_check.py) | `read()` | Đọc kết quả soát lại câu viết dựa trên các đoạn đã cấp. |
| [`verifier.py`](../../src/rag/verifier.py) | `Verifier.check()` | Đối chiếu trích dẫn với đoạn gốc và thời điểm dùng. |
| [`evidence.py`](../../src/rag/evidence.py) | `verify_evidence()` | Kiểm tra quan hệ giữa nhiều căn cứ và giới hạn phần được bổ sung. |
| [`l4.py`](../../src/rag/l4.py) | `L4Gate.review_evidence()` | Kiểm tra điều kiện và ngoại lệ liên quan trên đồ thị ở tầng L4. |
| [`semantic.py`](../../src/rag/semantic.py) | `classify_scores()` | Phân loại điểm NLI, phép xét một nhận định được văn bản ủng hộ, bác bỏ hay chưa đủ căn cứ. |
| [`calc_inputs.py`](../../src/rag/calc_inputs.py) | `read()` | Đọc đầu vào phép tính từ cách diễn đạt có quy tắc. |
| [`calc_model.py`](../../src/rag/calc_model.py) | `facts()` | Nhờ mô hình chép cụm chữ rồi kiểm tra số liệu dựa trên chính câu hỏi. |
| [`calc_routing.py`](../../src/rag/calc_routing.py) | `decide()` | Quyết định chuyển sang tính hay hỏi thêm sau khi đọc dữ kiện. |
| [`calculator.py`](../../src/rag/calculator.py) | `Calculator.calculate()` | Áp dụng công thức đúng phiên bản, trả kết quả kèm đầu vào và căn cứ. |
| [`privacy.py`](../../src/rag/privacy.py) | `redact()` | Che các mẫu thông tin định danh trước khi dịch vụ gọi quy trình. |

## Dịch vụ và trang trò chuyện

| Tệp trong `api/` | Điểm đọc | Nhiệm vụ |
|---|---|---|
| [`__init__.py`](../../api/__init__.py) | Gói hoặc điểm chạy | Đánh dấu gói dịch vụ, không khởi động máy chủ khi nhập gói. |
| [`main.py`](../../api/main.py) | `create_app()` | Dùng FastAPI, thư viện dựng dịch vụ web, để mở phiên, nhận câu và trả kết quả. |
| [`engine.py`](../../api/engine.py) | `pipeline()` | Quản lý tiến trình tìm kiếm, kho Qdrant và các mô hình cục bộ hoặc từ xa. |

| Tệp trong `app/` | Điểm đọc | Nhiệm vụ |
|---|---|---|
| [`__init__.py`](../../app/__init__.py) | Gói hoặc điểm chạy | Đánh dấu gói giao diện, không tự mở trang. |
| [`gradio_app.py`](../../app/gradio_app.py) | `build()` | Dùng Gradio, thư viện tạo giao diện, để nối khung trò chuyện và ô căn cứ với dịch vụ. |

[`engine.pipeline()`](../../api/engine.py) là chỗ xác định mô hình thực sự được nạp.
Chẳng hạn [`LLMConfig`](../../configs/settings.py) có trường đường dẫn adapter, phần trọng số học thêm của mô hình ngôn ngữ.
Chỉ khai báo trường này không làm dịch vụ nạp adapter. Cần nhìn vào lời gọi [`qwen()`](../../src/utils/check_baseline.py).

## Nhóm thí nghiệm trong `src/training/`

Thư mục này có cả chương trình đo mà không cập nhật trọng số.
**Ví dụ minh họa.** Chạy một mô hình 100 lần để lấy 100 phản hồi vẫn có thể là 0 lần học.
[`execute()`](../../src/training/pipeline_eval.py) chạy các nhánh so sánh. [`run()`](../../src/training/qlora_v1.py) mới chứa vòng cập nhật tham số.
Nếu đếm tên tệp để suy ra dự án đã huấn luyện thành công, ta sẽ nhầm mã chuẩn bị với thí nghiệm thực chạy.

- **Gói**
  [`__init__`](../../src/training/__init__.py).
- **Đọc tập khóa và tính chỉ số**
  [`eval_data`](../../src/training/eval_data.py), [`evaluator`](../../src/training/evaluator.py).
- **Đánh giá cả luồng, tách nhánh và chấm mù**
  [`blind_eval`](../../src/training/blind_eval.py), [`gap_eval`](../../src/training/gap_eval.py), [`pipeline_eval`](../../src/training/pipeline_eval.py), [`pipeline_report`](../../src/training/pipeline_report.py), [`pipeline_score`](../../src/training/pipeline_score.py).
- **Thử phần đọc câu, mã hành động và tính toán**
  [`action_baseline`](../../src/training/action_baseline.py), [`calc_fresh`](../../src/training/calc_fresh.py), [`router_checklist`](../../src/training/router_checklist.py), [`router_e2e`](../../src/training/router_e2e.py), [`router_fresh`](../../src/training/router_fresh.py), [`router_llm`](../../src/training/router_llm.py), [`router_refine`](../../src/training/router_refine.py).
- **Thử nội dung, điều kiện và đọc lại**
  [`answer_content`](../../src/training/answer_content.py), [`answer_judge`](../../src/training/answer_judge.py), [`answer_refine`](../../src/training/answer_refine.py), [`answer_split`](../../src/training/answer_split.py).
- **Chạy mô hình tại máy và trên Colab, dịch vụ thuê máy**
  [`colab_notebook`](../../src/training/colab_notebook.py), [`colab_run`](../../src/training/colab_run.py), [`colab_worker`](../../src/training/colab_worker.py), [`dev_generate`](../../src/training/dev_generate.py).
- **Thử thay cách tìm và tạo ứng viên mẫu âm, tức đoạn dự kiến không phù hợp**
  [`retrieval_controls`](../../src/training/retrieval_controls.py), [`retriever_mining`](../../src/training/retriever_mining.py).
- **Thử teacher, mô hình viết mẫu cho mô hình khác học**
  [`sft_teacher_d32`](../../src/training/sft_teacher_d32.py), [`teacher_14b`](../../src/training/teacher_14b.py), [`teacher_candidate`](../../src/training/teacher_candidate.py), [`teacher_check_d33`](../../src/training/teacher_check_d33.py), [`teacher_colab`](../../src/training/teacher_colab.py), [`teacher_confirm`](../../src/training/teacher_confirm.py), [`teacher_filter_d33`](../../src/training/teacher_filter_d33.py), [`teacher_guard_d32`](../../src/training/teacher_guard_d32.py), [`teacher_pilot`](../../src/training/teacher_pilot.py), [`teacher_review`](../../src/training/teacher_review.py), [`teacher_revision`](../../src/training/teacher_revision.py), [`teacher_slots_d33`](../../src/training/teacher_slots_d33.py), [`teacher_staged`](../../src/training/teacher_staged.py), [`teacher_worker`](../../src/training/teacher_worker.py).
- **SFT, tinh chỉnh có giám sát bằng phản hồi mẫu, gồm soạn, chia và rà**
  [`sft_balance`](../../src/training/sft_balance.py), [`sft_expansion`](../../src/training/sft_expansion.py), [`sft_judge`](../../src/training/sft_judge.py), [`sft_pilot_d31`](../../src/training/sft_pilot_d31.py), [`sft_quality_d32`](../../src/training/sft_quality_d32.py), [`sft_readiness`](../../src/training/sft_readiness.py), [`sft_receipts`](../../src/training/sft_receipts.py), [`sft_recovery`](../../src/training/sft_recovery.py), [`sft_scenarios`](../../src/training/sft_scenarios.py), [`sft_validation_d31`](../../src/training/sft_validation_d31.py), [`sft_web_review`](../../src/training/sft_web_review.py).
- **Silver, mẫu do AI duyệt cho nghiên cứu, gồm sàng lọc và ghép bản**
  [`silver_batch`](../../src/training/silver_batch.py), [`silver_cases`](../../src/training/silver_cases.py), [`silver_coverage`](../../src/training/silver_coverage.py), [`silver_critique`](../../src/training/silver_critique.py), [`silver_match`](../../src/training/silver_match.py), [`silver_merge`](../../src/training/silver_merge.py), [`silver_nli_recal`](../../src/training/silver_nli_recal.py), [`silver_pairs`](../../src/training/silver_pairs.py), [`silver_pilot100`](../../src/training/silver_pilot100.py), [`silver_points`](../../src/training/silver_points.py), [`silver_release`](../../src/training/silver_release.py), [`silver_repairs`](../../src/training/silver_repairs.py), [`silver_review`](../../src/training/silver_review.py), [`silver_screen`](../../src/training/silver_screen.py), [`silver_select`](../../src/training/silver_select.py), [`silver_wave`](../../src/training/silver_wave.py), [`silver_wave_merge`](../../src/training/silver_wave_merge.py), [`silver_wave_screen`](../../src/training/silver_wave_screen.py).
- **Biểu mẫu rà cục bộ**
  [`review_d27.html`](../../src/training/review_d27.html), [`review_d32.html`](../../src/training/review_d32.html).
- **Chạy thử, khôi phục, dự báo và chương trình học QLoRA, cách học phần bổ sung trên nền nén**
  [`d33_colab_job`](../../src/training/d33_colab_job.py), [`dry_run_d33`](../../src/training/dry_run_d33.py), [`pre_d34_forecast`](../../src/training/pre_d34_forecast.py), [`probe_d335`](../../src/training/probe_d335.py), [`qlora_probe_job`](../../src/training/qlora_probe_job.py), [`qlora_v1`](../../src/training/qlora_v1.py), [`report_d33`](../../src/training/report_d33.py).

AI là trí tuệ nhân tạo. Các quyết định nhận nhãn Silver thuộc phạm vi nghiên cứu trong [kế hoạch rà](../ai_review_plan.md).
Xem [chương huấn luyện](08-huan-luyen.md) trước khi diễn giải ý nghĩa của một tệp mang tên `release` hoặc `train`.

## Nhóm tiện ích trong `src/utils/`

- **Gói**
  [`__init__`](../../src/utils/__init__.py).
- **Kiểm nhãn, độ cân bằng, chủ đề và dữ kiện**
  [`annotation_pilot`](../../src/utils/annotation_pilot.py), [`check_ai_review`](../../src/utils/check_ai_review.py), [`check_balance`](../../src/utils/check_balance.py), [`check_contract_block`](../../src/utils/check_contract_block.py), [`check_holdout`](../../src/utils/check_holdout.py), [`check_routing`](../../src/utils/check_routing.py), [`check_temporal`](../../src/utils/check_temporal.py).
- **Rà trùng, chia nhóm và khóa đề**
  [`freeze_splits`](../../src/utils/freeze_splits.py), [`split_audit`](../../src/utils/split_audit.py), [`split_eval`](../../src/utils/split_eval.py).
- **Kiểm nguồn, dẫn chiếu và diễn tập đổi kho**
  [`check_dated_references`](../../src/utils/check_dated_references.py), [`check_ocr_review`](../../src/utils/check_ocr_review.py), [`check_provisions`](../../src/utils/check_provisions.py), [`check_release`](../../src/utils/check_release.py).
- **Kiểm chỉ mục, câu truy vấn, tìm kiếm và xếp lại**
  [`check_adversarial`](../../src/utils/check_adversarial.py), [`check_e6a`](../../src/utils/check_e6a.py), [`check_indexes`](../../src/utils/check_indexes.py), [`check_queries`](../../src/utils/check_queries.py), [`check_reranker`](../../src/utils/check_reranker.py), [`check_retrieval`](../../src/utils/check_retrieval.py).
- **Kiểm luồng thật, hội thoại và chạy lại**
  [`check_baseline`](../../src/utils/check_baseline.py), [`check_conversation`](../../src/utils/check_conversation.py), [`check_dev_parity`](../../src/utils/check_dev_parity.py), [`replay`](../../src/utils/replay.py).
- **Đo bản gốc, tách thành phần, đo dịch vụ**
  [`ablation_dev`](../../src/utils/ablation_dev.py), [`benchmark_dev`](../../src/utils/benchmark_dev.py), [`benchmark_service`](../../src/utils/benchmark_service.py).
- **Bộ ca giả và các vòng kiểm chứng**
  [`check_verifier_d24`](../../src/utils/check_verifier_d24.py), [`verifier_cases`](../../src/utils/verifier_cases.py), [`verifier_round2`](../../src/utils/verifier_round2.py).
- **Chẩn đoán bộ sinh, đo đầu cuối và đánh giá lại sau sửa**
  [`e2e_dev_d26`](../../src/utils/e2e_dev_d26.py), [`full_generation_d25`](../../src/utils/full_generation_d25.py), [`remediation_report`](../../src/utils/remediation_report.py), [`remediation_round2`](../../src/utils/remediation_round2.py).
- **Quyết định học và phát hành**
  [`dense_gate_d28`](../../src/utils/dense_gate_d28.py), [`generator_gate_d30`](../../src/utils/generator_gate_d30.py), [`release_gates`](../../src/utils/release_gates.py), [`reranker_gate_d29`](../../src/utils/reranker_gate_d29.py).
- **Gọi mô hình viết trên máy thuê và ghi chi phí**
  [`colab_writer`](../../src/utils/colab_writer.py), [`compute_logger`](../../src/utils/compute_logger.py).

`check_*.py` thường đọc dữ liệu thật ở máy dự án. Đừng coi mọi tệp mang tên `check` là kiểm thử độc lập.
Ví dụ [`audit()`](../../src/utils/check_indexes.py) kiểm tra chỉ mục đã lập. [Kiểm thử bộ tách từ](../../tests/test_indexes_and_analyzers.py) là nơi đọc các ví dụ nhỏ.

## Hiểu hậu tố và tìm đúng hồ sơ

Ngày trong tên thí nghiệm là mốc công việc. Ngày áp dụng luật lại là dữ kiện của từng câu.
**Ví dụ minh họa.** Một phép thử chạy ở mốc 8 có thể hỏi về sự kiện xảy ra từ 5 năm trước.
Không dùng số trong tên tệp để chọn phiên bản điều luật.

[`check_verifier_d24.py`](../../src/utils/check_verifier_d24.py) đi cùng [báo cáo Ngày 24](../verifier_d24.md).
[`dry_run_d33.py`](../../src/training/dry_run_d33.py) đi cùng [biên bản chạy thử Ngày 33](../dry_run_d33.md).
[`pre_d34_forecast.py`](../../src/training/pre_d34_forecast.py) là dự báo trước [quyết định bỏ qua Ngày 34](../pre_d34.md).
Giữ hậu tố giúp lần ngược báo cáo về đúng thí nghiệm và giữ đường dẫn mà lệnh chạy đã dùng.
[`snapshot()`](../../src/training/blind_eval.py) còn ghi tên và mã băm của các tệp thuộc phạm vi khóa. Đổi tên tệp đã khóa có thể làm phép đối chiếu thất bại.

| Chủ đề | Đọc cấu hình trong `configs/` | Đọc hồ sơ trong `docs/` |
|---|---|---|
| Nguồn, dẫn chiếu | [Danh mục luật](../../configs/legal_manifest.yaml), [lịch sử rà](../../configs/reference_reviews.json) | [Xác minh](../source_verification_d2.md), [tách](../parser_completeness_d6.md), [đồ thị](../reference_graph_d8.md), [sửa đổi](../provision_review_d21.md) |
| Kho và tìm kiếm | [`RetrievalConfig`](../../configs/settings.py), [cấu hình đã chọn](../../configs/best_retriever_d30.json) | [Kho](../corpus_d10.md), [chỉ mục](../indexes_d12.md), [xếp lại](../reranker_d14.md), [thí nghiệm truy xuất](../ablation_d23.md) |
| Định tuyến và thời gian | [Câu thiếu dấu](../../configs/accent_samples.txt), [câu thử định tuyến](../../configs/router_fresh.tsv) | [Ngày](../temporal_d20.md), [hội thoại](../conversation_d22.md), [định tuyến](../router_d35.md) |
| Trả lời và tính | [Câu viết](../../configs/answer_fresh.tsv), [soát](../../configs/check_fresh.tsv), [tính](../../configs/calc_confirm.tsv) | [Đọc lại](../answer_check_d36.md), [hỏi thêm](../ask_back_d45.md), [đọc số](../calculation_d45.md) |
| Tập đánh giá | [Điều giữ riêng](../../configs/heldout_provisions.json), [bản chia](../../configs/split_manifest.json) | [Chia nhóm](../splits_d17.md), [khóa tập](../freeze_d18.md), [hồ sơ dữ liệu](../data_cards.md) |
| Học tìm kiếm | [Câu đầu vào](../../configs/retriever_seeds_d27.tsv), [phiếu rà](../../configs/retriever_review_d27.json) | [Mẫu âm](../false_negative_audit.md), [tìm theo nghĩa](../dense_gate_d28.md), [xếp lại](../reranker_gate_d29.md) |
| Học trả lời | [Teacher](../../configs/teacher_pilot.json), [SFT](../../configs/sft_pilot_d31.tsv), [Silver](../../configs/silver_release.json), [QLoRA](../../configs/qlora_v1.json) | [Chọn teacher](../teacher_selection.md), [duyệt tập](../silver_release.md), [quyết định](../gate_decisions.md) |
| Phát hành | [Tiêu chí](../../configs/release_criteria.yaml), [bản khóa](../../configs/release_manifest.json), [lần mở đề](../../configs/release_run.json) | [Thí nghiệm toàn luồng](../ablation_d39.md), [điểm](../blind_d43.json), [phân tích](../blind_d43.md), [rà lỗi](../evaluation_report.md) |
| Vận hành | [Câu thử gây nhiễu](../../configs/attack_d41.tsv), [cấu hình](../../configs/settings.py) | [Rủi ro](../threat_model.md), [tốc độ](../benchmark_d42.json), [mô hình](../model_cards.md) |

Tệp `.md` giải thích phương pháp. `.json` thường lưu trường và giá trị có cấu trúc.
`.csv` và `.tsv` lưu bảng lần lượt phân tách bằng dấu phẩy và dấu tab. `.yaml` lưu cấu hình dạng cây.
Hãy phân biệt cấu hình đã chọn trong một báo cáo với giá trị mà hàm thực thi nhận từ nơi gọi.

## Chạy kiểm thử và đọc kết quả

**Unit test** kiểm tra một đơn vị nhỏ. **Regression test** kiểm tra hành vi đã biết để phát hiện lỗi quay lại.
**pytest** là công cụ tìm và chạy kiểm thử Python. **Ruff** rà lỗi mã tĩnh, tức đọc mã mà không chạy luồng hỏi đáp.
**CI** là kiểm tra tự động khi thay đổi mã. [Quy trình CI](../../.github/workflows/ci.yml) dùng Python 3.11, trong khi [khai báo dự án](../../pyproject.toml) yêu cầu từ 3.10.

Trong thư mục gốc, sau bước [chuẩn bị môi trường Windows](09-he-thong-va-van-hanh.md), chạy một nhóm trước rồi chạy toàn bộ.
Các lệnh gọi trực tiếp Python trong môi trường riêng, theo [cấu hình pytest](../../pyproject.toml) và [quy trình kiểm tra](../../.github/workflows/ci.yml).

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m pytest tests/test_pipeline_score.py tests/test_api.py
& $py -X utf8 -m pytest -q -rs
& $py -m ruff check configs src api app tests
```

`-rs` in lý do bỏ qua. **Ví dụ minh họa.** Có 12 kiểm thử, 10 đạt và 2 bỏ qua thì chỉ có bằng chứng cho 10 kiểm thử đã chạy.
[`pytest_configure()`](../../tests/conftest.py) tách thư mục tạm trên Windows theo tài khoản để giảm xung đột.
[Danh sách gói đã khóa](../../requirements-lock.txt) phục vụ môi trường kiểm thử. [Danh sách cơ sở](../../requirements.txt), [phần tách từ](../../requirements-d12.txt) và [gói máy thuê](../../requirements-gpu.txt) có vai trò riêng.

Khi có lỗi, đọc dòng kiểm tra thất bại rồi xem dữ liệu đưa vào.
[Kiểm thử API](../../tests/test_api.py) dùng mô hình thay thế nên có thể kiểm tra đúng quyền phiên mà chưa đo chất lượng luật.
[Kiểm thử chuyển kho](../../tests/test_releases.py) khác với [`main()` diễn tập cập nhật toàn bộ](../../src/utils/check_release.py), vốn cần dữ liệu cục bộ.
Vì vậy kết quả kiểm thử mã và [điểm trên đề giữ kín](../blind_d43.md) trả lời hai câu hỏi khác nhau.

## Tự kiểm tra

<details><summary>Muốn theo một câu hỏi qua nhiều lượt thì bắt đầu ở hàm nào?</summary>

Mở `Baseline.run_turn()` và theo `Conversations.turn()` để thấy dữ kiện nào được giữ lại.
</details>

<details><summary>Tại sao không tìm thấy một tệp SQL riêng cho BM25?</summary>

`bm25.py` tạo và truy vấn các bảng SQLite ngay trong hàm Python.
</details>

<details><summary>Có tệp trong training nghĩa là mô hình đã được học thêm chưa?</summary>

Chưa. Thư mục còn chứa mã sinh phản hồi, chấm, chia tập và rà dữ liệu. Phải xem biên bản chạy và sổ chi phí.
</details>

<details><summary>Hậu tố ngày có quyết định thời điểm áp dụng luật không?</summary>

Không. Đó là mốc của thí nghiệm. Bộ xử lý thời gian lấy ngày từ câu hỏi, sự kiện và bối cảnh.
</details>

<details><summary>Kiểm thử API đạt có chứng minh kho Qdrant thật mở được không?</summary>

Không. Cần kiểm tra đúng kho ở máy chạy dịch vụ. Kiểm thử thay thế có thể không mở kho đó.
</details>

[Trước · Hệ thống và vận hành](09-he-thong-va-van-hanh.md) | [Tiếp · Thuật ngữ](11-thuat-ngu.md)
