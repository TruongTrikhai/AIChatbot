# Bản đồ mã nguồn

Bạn sẽ biết mở tệp nào để lần theo câu hỏi, kiểm tra một đoạn luật hoặc tìm chương trình tạo ra số liệu.
Bạn sẽ phân biệt mã phục vụ người hỏi với mã thí nghiệm và biết cách chạy các kiểm thử phù hợp trên máy cá nhân.

## Bắt đầu từ hành vi quan sát được

Trong dự án này, một **module** thường là một tệp Python có thể nhập vào chương trình khác. **Package** là gói gom các module liên quan.
Dùng tên thư mục để tìm nhóm chức năng. Khi mở một hàm, hãy xem nó nhận gì và trả về gì.
Một **pipeline** là chuỗi bước nối nhau. Dự án dùng **RAG**, tức tìm văn bản liên quan rồi dùng văn bản đó để trả lời.

**Ví dụ minh họa.** So sánh hai câu “Tôi làm thêm bao nhiêu giờ?” và “Tôi làm thêm 2 giờ, được bao nhiêu tiền?”.
Câu sau cho biết số giờ nhưng chưa nêu lương giờ. Nếu hệ thống hỏi lại, hãy xem bộ định tuyến đã chọn hành động nào và còn thiếu dữ kiện gì trước khi kiểm tra phép nhân.
Nhìn riêng công thức không cho biết chương trình đã hiểu câu hỏi thế nào.

| Điều cần giải thích | Điểm vào | Theo tiếp |
|---|---|---|
| Người dùng vừa bấm Gửi | [`ask()`](../../app/gradio_app.py) | Mở phiên bằng `connect()` nếu cần. Khi nhận câu hỏi, `message()` gọi [`answer()`](../../api/main.py) |
| Câu bổ sung có dùng dữ kiện cũ không | [`Baseline.run_turn()`](../../src/rag/baseline.py) | [`Conversations.turn()`](../../src/rag/conversation.py) |
| Chạy một câu độc lập | [`Baseline.run()`](../../src/rag/baseline.py) | `run()` gọi bộ định tuyến rồi chuyển quyết định cho `_execute()` |
| Vì sao lấy bản luật này | [`Decision.retrieve()`](../../src/rag/query_router.py) | [`VectorStore.search()`](../../src/rag/vector_store.py) hoặc `VectorStore.lookup()` rồi [`lookup()`](../../src/rag/exact.py) |
| Vì sao hỏi lại dù đã có con số | [`ModelRouter.route()`](../../src/rag/model_router.py) | Với phép tính, `_calculation()` gọi [`inputs()`](../../src/rag/calc_routing.py). Hàm này gọi [`read()`](../../src/rag/calc_inputs.py) |
| Một kết quả được tính điểm thế nào | [`score()`](../../src/training/pipeline_score.py) | `outcomes()` gọi `assess()`. Sau đó `score()` gọi [`summarize()`](../../src/training/evaluator.py) |

Khi đọc, ghi lại câu gốc, ngày áp dụng, hành động, lý do và mã đoạn qua từng bước.
Một hàm có trong kho chưa chắc được gọi trong cấu hình đang chạy. Hãy đối chiếu nơi tạo đối tượng và các nhánh điều kiện.

## Thư mục gốc và những gì Git giữ lại

**Git** quản lý lịch sử tệp. Một thư mục trống vẫn có thể là nơi mã chờ dữ liệu dung lượng lớn.
**Artifact** là tệp do một bước tạo ra cho bước khác dùng, chẳng hạn chỉ mục tìm kiếm.
**Ví dụ minh họa.** Nếu một bước sinh 3 tệp chỉ mục nhưng chỉ mã tạo tệp được đưa lên Git, tải kho về vẫn thiếu cả 3 đầu vào.

| Đường dẫn | Vai trò và tệp nên mở |
|---|---|
| `.github/workflows/` | [`ci.yml`](../../.github/workflows/ci.yml) và [`weekly_source_check.yml`](../../.github/workflows/weekly_source_check.yml) |
| `api/` | API, giao diện gọi giữa chương trình, do [`create_app()`](../../api/main.py) dựng |
| `app/` | Trang trò chuyện và ô xem căn cứ trong [`build()`](../../app/gradio_app.py) |
| `configs/` | [`settings.py`](../../configs/settings.py), danh mục luật, điều kiện chấm và kịch bản nghiên cứu |
| `data/raw/` | Bản nguồn nguyên trạng do [`crawl()`](../../src/ingestion/crawler.py) lưu |
| `data/processed/` | [`corpus.py`](../../src/ingestion/corpus.py), bản tách, đồ thị và [`bm25.py`](../../src/rag/bm25.py) |
| `data/eval/` | Dữ liệu đánh giá giữ riêng. [`load_dev()`](../../src/training/eval_data.py) chỉ đọc hai tập phát triển `dev` và `dev_adversarial` |
| `data/train/` | Nơi dành cho dữ liệu huấn luyện. [`freeze_d18.md`](../freeze_d18.md) ghi rằng lúc khóa đề, thư mục chỉ có tệp giữ chỗ |
| `data/qdrant_storage/`, `data/snapshots/`, `data/releases/` | Chỉ mục, bản lưu và bộ kho theo phiên bản, đều được liệt kê trong [`.gitignore`](../../.gitignore) |
| `docs/` và `docs/guide/` | [`research_report.md`](../research_report.md) và [`README.md`](README.md) |
| `logs/` | Sổ [`compute_budget.csv`](../../logs/compute_budget.csv) ghi mức sử dụng tài nguyên của các lượt chạy được theo dõi |
| `notebooks/` | [`d12_bge.py`](../../notebooks/d12_bge.py) là tập lệnh tạo vector đoạn luật, có thể chạy trên máy có GPU (bộ xử lý đồ họa) tại chỗ hoặc trên máy thuê |
| `outputs/` | Kết quả trung gian, mô hình, môi trường phụ, tệp tạm và dữ liệu riêng của thí nghiệm. Xem [`.gitignore`](../../.gitignore) |
| `checkpoints/` | Thư mục cho bản lưu trạng thái huấn luyện, được bỏ qua theo [`.gitignore`](../../.gitignore) |
| `src/` | [`__init__.py`](../../src/__init__.py) gồm `ingestion/`, `rag/`, `training/`, `utils/`, tra theo bảng bên dưới |
| `tests/` | Kiểm thử và cấu hình thư mục tạm trong [`conftest.py`](../../tests/conftest.py) |
| `tests/fixtures/` | Fixture là dữ liệu dựng sẵn cho kiểm thử, ví dụ [`legal_parser.json`](../../tests/fixtures/legal_parser.json) |

Ở thư mục gốc, [`pyproject.toml`](../../pyproject.toml) quy định môi trường và công cụ kiểm tra.
[`.gitattributes`](../../.gitattributes) ấn định kiểu xuống dòng LF cho `split_manifest.json` và `split_manifest.sha256` trong `configs/` để tránh đổi mã băm khi chuyển hệ điều hành.
[`.env.example`](../../.env.example) liệt kê biến môi trường mẫu. [`.gitignore`](../../.gitignore) bỏ qua `.env` và một số kiểu tệp chứa khóa. Nó không tự phát hiện mọi khóa ghi trong mã.
[`README.md`](../../README.md) trình bày kết quả tổng quát. Đối chiếu với phép đo và hàm cụ thể trước khi gán kết quả cho mã hiện tại.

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
| [`reference_reviews.py`](../../src/ingestion/reference_reviews.py) | `reviewed_dates()` | Kiểm tra lịch sử rà và lấy ngày đã rà đến cho từng ấn bản. |
| [`dated_references.py`](../../src/ingestion/dated_references.py) | `DatedGraph.resolve()` | Tìm đích của dẫn chiếu theo ngày. Liên kết đọc thêm không tự trở thành căn cứ. |
| [`reference_reader.py`](../../src/ingestion/reference_reader.py) | `Reader.previews()` | Tạo đoạn xem trước để rà, không tự đưa vào chỉ mục. |
| [`amendments.py`](../../src/ingestion/amendments.py) | `corrected_interval()` | Hiệu chỉnh khoảng hiệu lực theo sửa đổi đã rà, giữ nguyên mã phiên bản trong kho. |
| [`unemployment_history.py`](../../src/ingestion/unemployment_history.py) | `build()` | Dựng văn bản lịch sử bảo hiểm thất nghiệp phục vụ so sánh riêng. |
| [`updater.py`](../../src/ingestion/updater.py) | `compare()` | So hai bản đã tách để tạo danh sách thay đổi cần duyệt. |
| [`releases.py`](../../src/ingestion/releases.py) | `Releases.promote()` | Kiểm tra bộ kho và chạy kiểm thử hồi quy trước khi đổi con trỏ `current.json`. Có thể gọi `rollback()` để quay lại. |

### Đọc SQL ở đâu?

**SQL** là ngôn ngữ khai báo cách lưu và truy vấn dữ liệu dạng bảng. **SQLite** là bộ máy cơ sở dữ liệu làm việc với tệp.
Kho đặt các câu SQL ngay trong Python. Hãy phân biệt việc đăng ký phiên bản với việc lập chỉ mục từ.

**Ví dụ minh họa.** Mã điều khoản P có bản A dùng từ ngày 1 đến trước ngày 10 và bản B từ ngày 10.
Đăng ký B là hợp lệ vì khoảng không chồng nhau. Nếu cho B bắt đầu ngày 9, hai bản cùng có hiệu lực ngày 9.
Với hai khoảng ban đầu, khi tra riêng ngày 10, chỉ B qua điều kiện thời gian. Nếu tra từ ngày 9 đến hết ngày 10, không bản nào bao trọn cả hai ngày.

`init_registry()` tạo các bảng `versions` và `points`. Hàm [`register()`](../../src/ingestion/chunker.py) kiểm tra mã phiên bản và phát hiện khoảng hiệu lực chồng nhau trong cùng một điều khoản.
Bảng `points` nối mã điểm trong kho vector với mã đoạn duy nhất.
Với mã phiên bản đã có, hàm chỉ chấp nhận đăng ký lại khi mã điều khoản, hai mốc thời gian và mã băm của danh sách cặp `chunk_id`, `content_hash` theo thứ tự đều khớp.

[`build()`](../../src/rag/bm25.py) tạo bảng `docs` lưu mã đoạn, mã phiên bản, hai mốc hiệu lực và số đơn vị sau khi tách từ. Bảng này không lưu nguyên văn đoạn luật.
`postings` ghi một từ xuất hiện bao nhiêu lần trong từng đoạn. `frequencies` đếm số đoạn có từ đó. `meta` giữ cấu hình và thống kê.
[`search()`](../../src/rag/bm25.py) nối bảng qua mã nội bộ bằng câu lệnh sau.

```sql
                SELECT d.chunk,d.version,d.length,p.tf FROM postings p JOIN docs d ON p.doc=d.id
                WHERE p.term=? AND d.start<=? AND d.stop>?
```

Ba dấu `?` nhận lần lượt từ đang xét, số thứ tự của ngày đầu và số thứ tự của ngày cuối. Nếu chỉ tra một ngày, `bounds()` dùng cùng một số cho cả hai mốc.
Khoảng cần tra tính cả hai đầu. Bản luật phải bắt đầu chậm nhất vào ngày đầu và còn hiệu lực hết ngày cuối. Vì `stop` là ngày đầu tiên hết hiệu lực, nó phải lớn hơn ngày cuối cần tra.
Nếu chỉ lấy các dòng chứa từ, bản đã hết hiệu lực vẫn có thể xếp cao.
Sau khi đọc các dòng từ SQL, `search()` còn loại các phiên bản bị loại trừ do sửa đổi và các đoạn ngoài danh sách cho phép nếu có. [`resolve()`](../../src/rag/temporal.py) có thể đã hiểu sai thời điểm từ câu gốc.

## Từ câu hỏi đến phản hồi

Bảng dưới nhóm các tệp theo nhiệm vụ. Một lượt có thể kết thúc ngay sau bước định tuyến. Các hàm trong bảng không nhất thiết chạy lần lượt.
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
| [`exact.py`](../../src/rag/exact.py) | `lookup()` | Tra theo văn bản, vị trí và ngày. Kết quả có thể gồm cả các mục con. Nếu tìm thấy nhiều đoạn, `Baseline._execute()` dừng với `multi_passage_lookup`. |
| [`bm25.py`](../../src/rag/bm25.py) | `search()` | Tìm theo từ bằng BM25, cách chấm dựa trên độ hiếm, số lần gặp từ và độ dài đoạn. |
| [`dense.py`](../../src/rag/dense.py) | `build()` | Lập kho vector trong Qdrant, phần mềm lưu và tìm các dãy số biểu diễn nghĩa. |
| [`encode_queries.py`](../../src/rag/encode_queries.py) | `BGEEncoder` | Dùng mô hình BGE-M3 chuyển câu hỏi thành vector cùng loại với đoạn luật. |
| [`vector_store.py`](../../src/rag/vector_store.py) | `VectorStore.search()` | Gọi tìm theo từ, theo nghĩa, kết hợp thứ hạng hoặc xếp lại theo chế độ. |
| [`reranker.py`](../../src/rag/reranker.py) | `rerank()` | Dùng reranker, mô hình đọc chung câu và đoạn, để sắp lại ứng viên. |
| [`gpu_worker.py`](../../src/rag/gpu_worker.py) | Gói hoặc điểm chạy | Khối `__main__` nạp hai mô hình tìm kiếm lên GPU rồi nhận từng yêu cầu. |
| [`expansion.py`](../../src/rag/expansion.py) | `Expander.expand()` | Bổ sung khoản cha và dẫn chiếu trong giới hạn độ dài. |
| [`answer_context.py`](../../src/rag/answer_context.py) | `Library.render()` | Gom đoạn theo điều, giữ thứ tự chọn điều lần đầu và sắp các đoạn trong từng điều theo vị trí gốc. |
| [`answer_gap.py`](../../src/rag/answer_gap.py) | `needed()` | Sau lần đọc thứ hai, kiểm tra phần sau dấu `</think>` cuối cùng có chứa chữ “cần” hay không. |
| [`answer_writer.py`](../../src/rag/answer_writer.py) | `AnswerWriter.run()` | Gọi mô hình viết, kiểm tra đầu ra và trả lý do nếu không dùng được. |
| [`answer_cases.py`](../../src/rag/answer_cases.py) | `note()` | Nêu điều kiện mà kết quả còn phụ thuộc khi người hỏi chưa nói rõ. |
| [`answer_check.py`](../../src/rag/answer_check.py) | `read()` | Đọc kết quả soát lời đáp. Nếu phát hiện lỗi, hàm trả về lý do. |
| [`verifier.py`](../../src/rag/verifier.py) | `Verifier.check()` | Đối chiếu trích dẫn với đoạn gốc và thời điểm dùng. |
| [`evidence.py`](../../src/rag/evidence.py) | `verify_evidence()` | Kiểm tra quan hệ giữa nhiều căn cứ và giới hạn phần được bổ sung. |
| [`l4.py`](../../src/rag/l4.py) | `L4Gate.review_evidence()` | Kiểm tra điều kiện và ngoại lệ liên quan trên đồ thị ở tầng L4. |
| [`semantic.py`](../../src/rag/semantic.py) | `classify_scores()` | Dùng điểm suy luận ngôn ngữ tự nhiên (NLI) để xét nguồn ủng hộ, bác bỏ hay chưa đủ căn cứ. Nếu hai điểm bằng nhau và điểm bác bỏ đạt ngưỡng, chọn bác bỏ. |
| [`calc_inputs.py`](../../src/rag/calc_inputs.py) | `read()` | Đọc đầu vào phép tính từ cách diễn đạt có quy tắc. |
| [`calc_model.py`](../../src/rag/calc_model.py) | `facts()` | Nhận kết quả mô hình đã chép, đối chiếu với câu hỏi rồi chuyển thành dữ kiện có kiểu. |
| [`calc_routing.py`](../../src/rag/calc_routing.py) | `inputs()` | Đọc theo mẫu trước. Nếu đủ điều kiện, `second()` dùng thêm mô hình để đọc số. Hàm `decide()` được gọi trong thí nghiệm `calc_fresh.py`. |
| [`calculator.py`](../../src/rag/calculator.py) | `Calculator.calculate()` | Chọn quy tắc theo mã, kiểm tra thời điểm và đầu vào. Trả kết quả kèm căn cứ hoặc báo lý do từ chối. |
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
Chẳng hạn, lớp `LLMConfig` trong [`settings.py`](../../configs/settings.py) có trường `lora_adapter_path` để chỉ đường dẫn tới adapter, tức phần trọng số học thêm.
Hàm [`qwen()`](../../src/utils/check_baseline.py) khởi động máy chủ với tệp mô hình gốc và không truyền đường dẫn này. Tương tự, dịch vụ không tự đọc `current.json` khi đổi bộ kho.

## Nhóm thí nghiệm trong `src/training/`

Thư mục này có cả chương trình đo mà không cập nhật trọng số.
**Ví dụ minh họa.** Chạy một mô hình 100 lần để lấy 100 phản hồi vẫn có thể là 0 lần học.
[`execute()`](../../src/training/pipeline_eval.py) chạy các nhánh so sánh. [`run()`](../../src/training/qlora_v1.py) chứa vòng cập nhật tham số. Ngoài chế độ thăm dò, hàm yêu cầu quyết định cho phép học và kiểm tra mã băm của cấu hình cùng dữ liệu.
Nếu đếm tên tệp để suy ra dự án đã huấn luyện thành công, ta sẽ nhầm mã chuẩn bị với thí nghiệm thực chạy.

- **Gói**
  [`__init__.py`](../../src/training/__init__.py).
- **Đọc tập khóa và tính chỉ số**
  [`eval_data.py`](../../src/training/eval_data.py), [`evaluator.py`](../../src/training/evaluator.py).
- **Đánh giá cả luồng, tách nhánh và chấm mù**
  [`blind_eval.py`](../../src/training/blind_eval.py), [`gap_eval.py`](../../src/training/gap_eval.py), [`pipeline_eval.py`](../../src/training/pipeline_eval.py), [`pipeline_report.py`](../../src/training/pipeline_report.py), [`pipeline_score.py`](../../src/training/pipeline_score.py).
- **Thử phần đọc câu, mã hành động và tính toán**
  [`action_baseline.py`](../../src/training/action_baseline.py), [`calc_fresh.py`](../../src/training/calc_fresh.py), [`router_checklist.py`](../../src/training/router_checklist.py), [`router_e2e.py`](../../src/training/router_e2e.py), [`router_fresh.py`](../../src/training/router_fresh.py), [`router_llm.py`](../../src/training/router_llm.py), [`router_refine.py`](../../src/training/router_refine.py).
- **Thử nội dung, điều kiện và đọc lại**
  [`answer_content.py`](../../src/training/answer_content.py), [`answer_judge.py`](../../src/training/answer_judge.py), [`answer_refine.py`](../../src/training/answer_refine.py), [`answer_split.py`](../../src/training/answer_split.py).
- **Chạy mô hình tại máy và trên Colab, dịch vụ thuê máy**
  [`colab_notebook.py`](../../src/training/colab_notebook.py), [`colab_run.py`](../../src/training/colab_run.py), [`colab_worker.py`](../../src/training/colab_worker.py), [`dev_generate.py`](../../src/training/dev_generate.py).
- **Thử thay cách tìm và tạo ứng viên mẫu âm, tức đoạn dự kiến không phù hợp**
  [`retrieval_controls.py`](../../src/training/retrieval_controls.py), [`retriever_mining.py`](../../src/training/retriever_mining.py).
- **Thử teacher, mô hình đề xuất lời đáp mẫu cho mô hình khác học**
  [`sft_teacher_d32.py`](../../src/training/sft_teacher_d32.py), [`teacher_14b.py`](../../src/training/teacher_14b.py), [`teacher_candidate.py`](../../src/training/teacher_candidate.py), [`teacher_check_d33.py`](../../src/training/teacher_check_d33.py), [`teacher_colab.py`](../../src/training/teacher_colab.py), [`teacher_confirm.py`](../../src/training/teacher_confirm.py), [`teacher_filter_d33.py`](../../src/training/teacher_filter_d33.py), [`teacher_guard_d32.py`](../../src/training/teacher_guard_d32.py), [`teacher_pilot.py`](../../src/training/teacher_pilot.py), [`teacher_review.py`](../../src/training/teacher_review.py), [`teacher_revision.py`](../../src/training/teacher_revision.py), [`teacher_slots_d33.py`](../../src/training/teacher_slots_d33.py), [`teacher_staged.py`](../../src/training/teacher_staged.py), [`teacher_worker.py`](../../src/training/teacher_worker.py).
- **SFT, tinh chỉnh có giám sát bằng phản hồi mẫu, gồm soạn, chia và rà**
  [`sft_balance.py`](../../src/training/sft_balance.py), [`sft_expansion.py`](../../src/training/sft_expansion.py), [`sft_judge.py`](../../src/training/sft_judge.py), [`sft_pilot_d31.py`](../../src/training/sft_pilot_d31.py), [`sft_quality_d32.py`](../../src/training/sft_quality_d32.py), [`sft_readiness.py`](../../src/training/sft_readiness.py), [`sft_receipts.py`](../../src/training/sft_receipts.py), [`sft_recovery.py`](../../src/training/sft_recovery.py), [`sft_scenarios.py`](../../src/training/sft_scenarios.py), [`sft_validation_d31.py`](../../src/training/sft_validation_d31.py), [`sft_web_review.py`](../../src/training/sft_web_review.py).
- **Silver, nhãn do trí tuệ nhân tạo (AI) rà cho nghiên cứu, gồm sàng lọc và ghép các đợt dữ liệu**
  [`silver_batch.py`](../../src/training/silver_batch.py), [`silver_cases.py`](../../src/training/silver_cases.py), [`silver_coverage.py`](../../src/training/silver_coverage.py), [`silver_critique.py`](../../src/training/silver_critique.py), [`silver_match.py`](../../src/training/silver_match.py), [`silver_merge.py`](../../src/training/silver_merge.py), [`silver_nli_recal.py`](../../src/training/silver_nli_recal.py), [`silver_pairs.py`](../../src/training/silver_pairs.py), [`silver_pilot100.py`](../../src/training/silver_pilot100.py), [`silver_points.py`](../../src/training/silver_points.py), [`silver_release.py`](../../src/training/silver_release.py), [`silver_repairs.py`](../../src/training/silver_repairs.py), [`silver_review.py`](../../src/training/silver_review.py), [`silver_screen.py`](../../src/training/silver_screen.py), [`silver_select.py`](../../src/training/silver_select.py), [`silver_wave.py`](../../src/training/silver_wave.py), [`silver_wave_merge.py`](../../src/training/silver_wave_merge.py), [`silver_wave_screen.py`](../../src/training/silver_wave_screen.py).
- **Biểu mẫu rà cục bộ**
  [`review_d27.html`](../../src/training/review_d27.html), [`review_d32.html`](../../src/training/review_d32.html).
- **Chạy thử, khôi phục, dự báo và chương trình học QLoRA, cách học phần bổ sung trên nền nén**
  [`d33_colab_job.py`](../../src/training/d33_colab_job.py), [`dry_run_d33.py`](../../src/training/dry_run_d33.py), [`pre_d34_forecast.py`](../../src/training/pre_d34_forecast.py), [`probe_d335.py`](../../src/training/probe_d335.py), [`qlora_probe_job.py`](../../src/training/qlora_probe_job.py), [`qlora_v1.py`](../../src/training/qlora_v1.py), [`report_d33.py`](../../src/training/report_d33.py).

Theo kế hoạch rà trong [`ai_review_plan.md`](../ai_review_plan.md), một mẫu được nhận nhãn Silver chưa đủ để cho phép huấn luyện cả tập.
Xem chương huấn luyện trong [`08-huan-luyen.md`](08-huan-luyen.md) trước khi diễn giải ý nghĩa của một tệp mang tên `release` hoặc `train`.

## Nhóm tiện ích trong `src/utils/`

- **Gói**
  [`__init__.py`](../../src/utils/__init__.py).
- **Kiểm nhãn, độ cân bằng, chủ đề và dữ kiện**
  [`annotation_pilot.py`](../../src/utils/annotation_pilot.py), [`check_ai_review.py`](../../src/utils/check_ai_review.py), [`check_balance.py`](../../src/utils/check_balance.py), [`check_contract_block.py`](../../src/utils/check_contract_block.py), [`check_holdout.py`](../../src/utils/check_holdout.py), [`check_routing.py`](../../src/utils/check_routing.py), [`check_temporal.py`](../../src/utils/check_temporal.py).
- **Rà trùng, chia nhóm và khóa đề**
  [`freeze_splits.py`](../../src/utils/freeze_splits.py), [`split_audit.py`](../../src/utils/split_audit.py), [`split_eval.py`](../../src/utils/split_eval.py).
- **Kiểm nguồn, dẫn chiếu và diễn tập đổi kho**
  [`check_dated_references.py`](../../src/utils/check_dated_references.py), [`check_ocr_review.py`](../../src/utils/check_ocr_review.py), [`check_provisions.py`](../../src/utils/check_provisions.py), [`check_release.py`](../../src/utils/check_release.py).
- **Kiểm chỉ mục, câu truy vấn, tìm kiếm và xếp lại**
  [`check_adversarial.py`](../../src/utils/check_adversarial.py), [`check_e6a.py`](../../src/utils/check_e6a.py), [`check_indexes.py`](../../src/utils/check_indexes.py), [`check_queries.py`](../../src/utils/check_queries.py), [`check_reranker.py`](../../src/utils/check_reranker.py), [`check_retrieval.py`](../../src/utils/check_retrieval.py).
- **Kiểm tra tích hợp, thử hội thoại giả lập và chạy lại**
  [`check_baseline.py`](../../src/utils/check_baseline.py), [`check_conversation.py`](../../src/utils/check_conversation.py), [`check_dev_parity.py`](../../src/utils/check_dev_parity.py), [`replay.py`](../../src/utils/replay.py).
- **Đo bản gốc, thử thay từng thành phần và đo quy trình cục bộ**
  [`ablation_dev.py`](../../src/utils/ablation_dev.py), [`benchmark_dev.py`](../../src/utils/benchmark_dev.py), [`benchmark_service.py`](../../src/utils/benchmark_service.py).
- **Các tình huống giả lập và các vòng kiểm chứng**
  [`check_verifier_d24.py`](../../src/utils/check_verifier_d24.py), [`verifier_cases.py`](../../src/utils/verifier_cases.py), [`verifier_round2.py`](../../src/utils/verifier_round2.py).
- **Chẩn đoán bộ sinh, đo đầu cuối và đánh giá lại sau sửa**
  [`e2e_dev_d26.py`](../../src/utils/e2e_dev_d26.py), [`full_generation_d25.py`](../../src/utils/full_generation_d25.py), [`remediation_report.py`](../../src/utils/remediation_report.py), [`remediation_round2.py`](../../src/utils/remediation_round2.py).
- **Quyết định học và phát hành**
  [`dense_gate_d28.py`](../../src/utils/dense_gate_d28.py), [`generator_gate_d30.py`](../../src/utils/generator_gate_d30.py), [`release_gates.py`](../../src/utils/release_gates.py), [`reranker_gate_d29.py`](../../src/utils/reranker_gate_d29.py).
- **Gọi mô hình viết trên máy thuê và ghi chi phí**
  [`colab_writer.py`](../../src/utils/colab_writer.py), [`compute_logger.py`](../../src/utils/compute_logger.py).

`check_*.py` thường đọc dữ liệu thật ở máy dự án. Đừng coi mọi tệp mang tên `check` là kiểm thử độc lập.
Ví dụ [`audit()`](../../src/utils/check_indexes.py) kiểm tra chỉ mục đã lập. [`test_indexes_and_analyzers.py`](../../tests/test_indexes_and_analyzers.py) là nơi đọc các ví dụ nhỏ.

## Hiểu hậu tố và tìm đúng hồ sơ

Hậu tố như `d24` trong tên tệp chỉ mốc công việc của thí nghiệm. Ngày áp dụng luật lại là dữ kiện của từng câu.
**Ví dụ minh họa.** Một phép thử chạy ở mốc 8 có thể hỏi về sự kiện xảy ra từ 5 năm trước.
Không dùng số trong tên tệp để chọn phiên bản điều luật.

[`check_verifier_d24.py`](../../src/utils/check_verifier_d24.py) đi cùng [`verifier_d24.md`](../verifier_d24.md).
[`dry_run_d33.py`](../../src/training/dry_run_d33.py) đi cùng [`dry_run_d33.md`](../dry_run_d33.md). Đây là lần thử trên dữ liệu giả lập.
[`pre_d34_forecast.py`](../../src/training/pre_d34_forecast.py) dự báo lượng dữ liệu và chi phí. Theo [`pre_d34.md`](../pre_d34.md), dự án đã bỏ qua đợt huấn luyện QLoRA v1 dự kiến cho Ngày 34.
Giữ hậu tố giúp lần ngược báo cáo về đúng thí nghiệm và giữ đường dẫn mà lệnh chạy đã dùng.
[`snapshot()`](../../src/training/blind_eval.py) còn ghi tên và mã băm của các tệp thuộc phạm vi khóa. Đổi tên tệp đã khóa có thể làm phép đối chiếu thất bại.

| Chủ đề | Đọc cấu hình trong `configs/` | Đọc hồ sơ trong `docs/` |
|---|---|---|
| Nguồn, dẫn chiếu | [`legal_manifest.yaml`](../../configs/legal_manifest.yaml), [`reference_reviews.json`](../../configs/reference_reviews.json) | [`source_verification_d2.md`](../source_verification_d2.md), [`parser_completeness_d6.md`](../parser_completeness_d6.md), [`reference_graph_d8.md`](../reference_graph_d8.md), [`provision_review_d21.md`](../provision_review_d21.md) |
| Kho và tìm kiếm | [`settings.py`](../../configs/settings.py), [`best_retriever_d30.json`](../../configs/best_retriever_d30.json) | [`corpus_d10.md`](../corpus_d10.md), [`indexes_d12.md`](../indexes_d12.md), [`reranker_d14.md`](../reranker_d14.md), [`ablation_d23.md`](../ablation_d23.md) |
| Định tuyến và thời gian | [`accent_samples.txt`](../../configs/accent_samples.txt), [`router_fresh.tsv`](../../configs/router_fresh.tsv) | [`temporal_d20.md`](../temporal_d20.md), [`conversation_d22.md`](../conversation_d22.md), [`router_d35.md`](../router_d35.md) |
| Trả lời và tính | [`answer_fresh.tsv`](../../configs/answer_fresh.tsv), [`check_fresh.tsv`](../../configs/check_fresh.tsv), [`calc_confirm.tsv`](../../configs/calc_confirm.tsv) | [`answer_check_d36.md`](../answer_check_d36.md), [`ask_back_d45.md`](../ask_back_d45.md), [`calculation_d45.md`](../calculation_d45.md) |
| Tập đánh giá | [`heldout_provisions.json`](../../configs/heldout_provisions.json), [`split_manifest.json`](../../configs/split_manifest.json) | [`splits_d17.md`](../splits_d17.md), [`freeze_d18.md`](../freeze_d18.md), [`data_cards.md`](../data_cards.md) |
| Học tìm kiếm | [`retriever_seeds_d27.tsv`](../../configs/retriever_seeds_d27.tsv), [`retriever_review_d27.json`](../../configs/retriever_review_d27.json) | [`false_negative_audit.md`](../false_negative_audit.md), [`dense_gate_d28.md`](../dense_gate_d28.md), [`reranker_gate_d29.md`](../reranker_gate_d29.md) |
| Học trả lời | [`teacher_pilot.json`](../../configs/teacher_pilot.json), [`sft_pilot_d31.tsv`](../../configs/sft_pilot_d31.tsv), [`silver_release.json`](../../configs/silver_release.json), [`qlora_v1.json`](../../configs/qlora_v1.json) | [`teacher_selection.md`](../teacher_selection.md), [`silver_release.md`](../silver_release.md), [`gate_decisions.md`](../gate_decisions.md) |
| Phát hành | [`release_criteria.yaml`](../../configs/release_criteria.yaml), [`release_manifest.json`](../../configs/release_manifest.json), [`release_run.json`](../../configs/release_run.json) | [`ablation_d39.md`](../ablation_d39.md), [`blind_d43.json`](../blind_d43.json), [`blind_d43.md`](../blind_d43.md), [`evaluation_report.md`](../evaluation_report.md) |
| Vận hành | [`attack_d41.tsv`](../../configs/attack_d41.tsv), [`settings.py`](../../configs/settings.py) | [`threat_model.md`](../threat_model.md), [`benchmark_d42.json`](../benchmark_d42.json), [`model_cards.md`](../model_cards.md) |

Tệp `.md` giải thích phương pháp. `.json` thường lưu trường và giá trị có cấu trúc.
`.csv` và `.tsv` lưu bảng lần lượt phân tách bằng dấu phẩy và dấu tab. `.yaml` lưu cấu hình dạng cây.
Hãy phân biệt cấu hình đã chọn trong một báo cáo với giá trị mà hàm thực thi nhận từ nơi gọi.

## Chạy kiểm thử và đọc kết quả

**Unit test** kiểm tra một đơn vị nhỏ. **Regression test** kiểm tra hành vi đã biết để phát hiện lỗi quay lại.
**pytest** là công cụ tìm và chạy kiểm thử Python. **Ruff** rà lỗi mã tĩnh, tức đọc mã mà không chạy luồng hỏi đáp.
**CI** là tích hợp liên tục. Quy trình [`ci.yml`](../../.github/workflows/ci.yml) chạy trên Ubuntu với Python 3.11 khi đẩy mã hoặc tạo yêu cầu hợp nhất vào `main` hay `master`. Tệp [`pyproject.toml`](../../pyproject.toml) yêu cầu từ 3.10.

Trong thư mục gốc, sau khi chuẩn bị môi trường Windows theo [`09-he-thong-va-van-hanh.md`](09-he-thong-va-van-hanh.md), chạy một nhóm trước rồi chạy toàn bộ.
Các lệnh gọi trực tiếp Python trong môi trường riêng, theo cấu hình pytest trong [`pyproject.toml`](../../pyproject.toml) và quy trình kiểm tra trong [`ci.yml`](../../.github/workflows/ci.yml).

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m pytest tests/test_pipeline_score.py tests/test_api.py
& $py -X utf8 -m pytest -q -rs
& $py -m ruff check configs src api app tests
```

`-rs` in lý do bỏ qua. **Ví dụ minh họa.** Có 12 kiểm thử, 10 đạt và 2 bỏ qua thì chỉ có bằng chứng cho 10 kiểm thử đã chạy.
[`pytest_configure()`](../../tests/conftest.py) đặt thư mục tạm riêng theo tài khoản trên Windows nếu chưa có biến `PYTEST_DEBUG_TEMPROOT`.
[`requirements-lock.txt`](../../requirements-lock.txt) phục vụ môi trường kiểm thử. [`requirements.txt`](../../requirements.txt) liệt kê các gói cơ sở. [`requirements-d12.txt`](../../requirements-d12.txt) bổ sung bộ tách từ tùy chọn. [`requirements-gpu.txt`](../../requirements-gpu.txt) liệt kê các gói cho máy có GPU trên Kaggle hoặc Colab.

Khi có lỗi, đọc dòng kiểm tra thất bại rồi xem dữ liệu đưa vào.
[`test_api.py`](../../tests/test_api.py) dùng đoạn luật giả và mô hình thay thế để kiểm tra hành vi của dịch vụ, trong đó có quyền sử dụng phiên.
[`test_releases.py`](../../tests/test_releases.py) thử đổi kho với dữ liệu nhỏ. Hàm [`main()`](../../src/utils/check_release.py) cần dữ liệu cục bộ để diễn tập cập nhật toàn bộ.
Vì vậy kết quả kiểm thử mã và điểm trên đề giữ kín trong [`blind_d43.md`](../blind_d43.md) trả lời hai câu hỏi khác nhau.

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

[`09-he-thong-va-van-hanh.md`](09-he-thong-va-van-hanh.md) | [`11-thuat-ngu.md`](11-thuat-ngu.md)
