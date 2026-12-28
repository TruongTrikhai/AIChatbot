# Từ câu hỏi đến căn cứ pháp luật

Bạn sẽ theo một câu hỏi qua các bước chọn ngày, tìm luật và kiểm tra câu trả lời.
Bạn sẽ biết khi nào hệ thống cần hỏi thêm, tính bằng Python hoặc dừng lại.
Bạn cũng sẽ đọc được bảng kết quả và giải thích vì sao một câu trích đúng từng chữ vẫn có thể gây hại.

## Câu hỏi có thể đúng về chữ nhưng sai về người

Người hỏi cần biết hạn nộp hồ sơ của chính mình.
Hai đoạn luật cùng nói về thai sản có thể quy định hạn khác nhau vì chúng áp dụng cho các nhóm khác nhau.
Khi đọc một câu trả lời, hãy tách các việc sau.

- Xác định người hỏi thuộc nhóm nào.
- Xác định sự việc xảy ra khi nào.
- Tìm quy định và cả điều kiện đi kèm.
- Kiểm tra xem có thể rút ra kết luận từ những điều kiện đó không.

Báo cáo [`blind_d43.md`](../blind_d43.md) ghi một lỗi về hạn nộp hồ sơ thai sản.
Hệ thống nêu hạn **45 ngày** của chế độ bắt buộc cho người tham gia tự nguyện.
Theo [`evaluation_report.md`](../evaluation_report.md), máy đã dùng sai đoạn luật. Đáp án trong bài thi là **60 ngày**.
Đây là mô tả lỗi trong bài thi, chưa có chuyên gia pháp luật xác nhận đáp án.

Trong mã, [`Baseline._execute`](../../src/rag/baseline.py) nhận kế hoạch xử lý rồi quyết định có đi tìm luật hay không.
Khi mô hình chọn một đoạn để trích, [`verify_evidence`](../../src/rag/evidence.py) kiểm tra đoạn đó và các căn cứ liên quan.
Nếu chỉ đối chiếu mặt chữ, người đọc rất dễ tin vào hạn của nhóm khác.
Ngay cả khi máy kiểm tra được nguồn, nó vẫn có thể hiểu sai nhóm của người hỏi.

## RAG giúp mô hình đọc gì?

Một **LLM** (large language model) là mô hình ngôn ngữ lớn.
Nó dự đoán phần văn bản tiếp theo dựa trên những gì đã đọc.
Một câu lưu loát thường khó phân biệt với một câu có căn cứ nếu người đọc không được xem nguồn.

**RAG** (retrieval-augmented generation) là cách tìm tài liệu liên quan rồi dùng chúng khi tạo câu trả lời.
Hãy hình dung người làm bài được mở sách nhưng phải tự tìm trang.
**Retrieval** là bước chọn trang. **Generation** là bước viết dựa trên các trang đã chọn.
Ở đây còn có cách trả lời đơn giản hơn là chọn sẵn một đoạn để phần mềm chép lại.

**Ví dụ minh họa.** Kho có 100 đoạn. Câu hỏi cần cả đoạn A về đối tượng và đoạn B về mức hưởng.
Máy lấy 5 đoạn, trong đó có A nhưng thiếu B.
Giả sử 4 đoạn còn lại đều không liên quan. Máy chỉ tìm thấy 1 trong 2 căn cứ cần dùng, nên chưa biết mức hưởng.

Trong dự án, [`Decision.retrieve`](../../src/rag/query_router.py) gọi tra cứu theo địa chỉ hoặc tìm theo nội dung.
[`Baseline._execute`](../../src/rag/baseline.py) chuyển các đoạn tìm được cho nhánh trả lời thích hợp.
Nếu không thấy nguồn, người đọc khó kiểm tra mô hình dựa vào điều luật nào.
Ngay cả khi có nguồn, máy vẫn có thể tìm thiếu hoặc đọc sai.

Để xem mô hình đọc luật tốt đến đâu, thí nghiệm **Oracle** đưa thẳng căn cứ chuẩn cho mô hình.
**Dev** là tập câu hỏi mà nhóm dùng trong lúc phát triển.
Báo cáo Ngày 19 trong [`evaluation_report.md`](../evaluation_report.md) so hai cách chạy trên cùng tập Dev.

| Đầu vào | Số câu thành công trọn vẹn |
|---|---|
| Không cấp luật | 13/120 |
| Cấp sẵn căn cứ chuẩn khi câu hỏi cần nguồn | 60/120 |

Trong 93 câu cần căn cứ, số câu đạt tăng từ 12 lên 58. Cả hai cách đều không cấp luật cho 27 câu còn lại.
Ta chưa biết máy tự tìm có lấy được những nguồn đó hay không.
Ngay cả với nguồn chuẩn, mô hình còn bỏ điều kiện và chọn sai cách phản hồi.

## Luật đòi hỏi thêm những gì?

Tìm văn bản giống câu hỏi chỉ giải quyết một phần công việc.
Một khoản có thể hết hiệu lực, dẫn sang điều khác hoặc để ngỏ một chi tiết chỉ có trong hợp đồng.

**Ví dụ minh họa.** Bản A hết hiệu lực từ ngày 01/07/2025. Bản B bắt đầu đúng hôm ấy.
Một người hỏi ngày 05/07/2025 về việc xảy ra ngày 30/06/2025.
Nếu quy tắc áp dụng dùng ngày xảy ra sự việc, phải đọc A trước.
Nếu hồ sơ đang giải quyết dở, còn phải xem quy định chuyển tiếp.

| Khó khăn | Cách dự án xử lý | Điều còn có thể sai |
|---|---|---|
| Nhiều bản cùng điều | [`Decision.retrieve`](../../src/rag/query_router.py) truyền ngày áp dụng sang kho tìm kiếm | Chọn sai ngày từ đầu |
| Một điểm thuộc danh sách ngoại lệ | [`Expander.expand`](../../src/rag/expansion.py) có thể lấy thêm khoản chứa điểm đó và đoạn được dẫn chiếu | Dẫn chiếu quá xa hoặc chưa rõ đích |
| Kết quả phụ thuộc loại hợp đồng | [`ModelRouter.route`](../../src/rag/model_router.py) tìm dữ kiện thiếu | Mô hình tự chọn trường hợp phổ biến |
| Đáp án nằm trong giấy riêng | [`ModelRouter.route`](../../src/rag/model_router.py) xét khả năng trả lời bằng luật | Nhầm câu hỏi về quy tắc chung với yêu cầu đọc giấy riêng |
| Cần nhân tiền với thời gian | [`Calculator.calculate`](../../src/rag/calculator.py) áp dụng quy tắc đã viết bằng Python | Câu hỏi có thể không đến được hàm tính |

**Corpus** là tập văn bản đã xử lý để máy tìm kiếm.
Theo [`corpus_d10.md`](../corpus_d10.md), kho v1 có **7.584 đoạn** thuộc **7.540 phiên bản** điều, khoản, điểm hoặc mục địa bàn từ **14 văn bản**.
Một phiên bản dài có thể chiếm nhiều đoạn.
Theo [`research_report.md`](../research_report.md), kho thiếu các quyết định của tòa án, thực tiễn địa phương, nội quy công ty và thỏa ước tập thể.
Máy không thể suy ra nội dung một thỏa thuận riêng chỉ từ luật chung.

## Sáu cách phản hồi

Một câu cần thêm dữ kiện vẫn có thể rất dễ tìm tài liệu.
**Router** là phần chọn hướng xử lý trước khi tìm. **Action** là mã cho biết hệ thống làm gì.
Người đọc cần phân biệt dự định lúc đầu với kết quả cuối cùng.

**Ví dụ minh họa.** Có 2 văn bản cùng có Điều 8.
Nếu người dùng chỉ gõ “Điều 8”, chọn văn bản đứng đầu sẽ âm thầm thay họ ra quyết định.
Hỏi tên văn bản giải quyết đúng phần còn thiếu.

| Action | Khi nào dùng | Người hỏi nhận được gì |
|---|---|---|
| `answer` | Có thể trả lời từ luật | Trích đoạn hoặc lời giải thích kèm nguồn |
| `calculate` | Bộ định tuyến nhận ra phép tính và thấy đủ dữ kiện | Kết quả và cách tính nếu bộ tính kiểm tra được đầu vào và căn cứ |
| `clarify` | Người hỏi có thể bổ sung chi tiết quyết định | Câu hỏi cụ thể về điều còn thiếu |
| `abstain` | Không đủ căn cứ để kết luận | Lý do dừng, chẳng hạn cần xem giấy riêng |
| `out_of_scope` | Chủ đề nằm ngoài phạm vi | Thông báo phần không hỗ trợ |
| `escalate` | Vụ việc cần người đánh giá chứng cứ | Đề nghị tìm người có chuyên môn |

Đọc [`QueryRouter.route`](../../src/rag/query_router.py) để thấy các nhánh và [`Response.user_reply`](../../src/rag/baseline.py) để thấy lời phản hồi.
[`test_skip_generation_for_closed_routes`](../../tests/test_baseline.py) kiểm tra cả trường hợp hỏi hộ chiếu và tranh chấp có chứng cứ mâu thuẫn.
Nếu mọi câu đều đi vào bước viết, máy dễ biến chỗ thiếu dữ liệu thành một giả định.
Nếu dừng quá sớm, người dùng mất cả câu trả lời về quy tắc chung mà kho có thể cung cấp.
Mã `escalate` tạo lời khuyên. Hàm này không tự chuyển hồ sơ cho chuyên gia.

## Theo một câu hỏi từ đầu đến cuối

**Pipeline** là chuỗi xử lý trong đó kết quả của bước trước làm đầu vào cho bước sau.
Để thấy từng bước mà không phải đoán mô hình sẽ sinh gì, ta theo một kiểm thử có đáp án cố định.

> Tôi hỏi về tiền lương thử việc.

Câu hỏi và ngày **21/12/2026** lấy từ [`test_baseline.py`](../../tests/test_baseline.py).
Hàm `pipeline` trong tệp này dựng **mock**, tức đối tượng giả lập một phần của hệ thống để kiểm tra phần còn lại.
Kiểm thử dùng một đoạn giả. Không dùng nội dung đoạn đó làm quy định về thử việc.

### Chuẩn bị và chọn đường đi

- [`Baseline.run`](../../src/rag/baseline.py) nhận câu hỏi và ngày hỏi. Hàm `_marked` giữ nguyên câu này vì kiểm thử không truyền mô hình đọc.
- [`QueryRouter.route`](../../src/rag/query_router.py) nhận ra cả chủ đề thử việc và tiền lương. Câu này không yêu cầu tính tiền.
- [`Decision.retrieve`](../../src/rag/query_router.py) đi tìm theo nội dung. Câu hỏi không chỉ đích danh điều luật.
- [`pipeline`](../../tests/test_baseline.py) cho hàm tìm trả về đúng đoạn mẫu đã đặt vào kho.

Trên máy chạy dịch vụ, [`pipeline`](../../api/engine.py) nối các mô hình thật với kho.
Nếu câu này đi tới [`VectorStore.search`](../../src/rag/vector_store.py), nhánh theo từ tìm các tiếng như “lương”, “thử”, “việc”.
Nhánh theo nghĩa tìm cả cách diễn đạt gần với câu hỏi. Máy gộp các thứ hạng rồi chấm lại từng cặp câu và đoạn.
Kiểm thử trên bỏ qua chất lượng của bước tìm này.

### Chọn căn cứ và trả lời

- [`selection_candidates`](../../src/rag/baseline.py) kiểm tra đoạn có đúng trong kho, nguồn còn phù hợp và đủ chỗ để đọc.
- Trong kiểm thử này, mô hình giả trả mã đoạn đã chuẩn bị.
- [`Baseline._verify`](../../src/rag/baseline.py) gọi [`verify_evidence`](../../src/rag/evidence.py). Lúc này hàm mới gọi bộ mở rộng giả để tìm thêm căn cứ. Bộ này trả về danh sách rỗng.
- [`Response.answer`](../../src/rag/baseline.py) lấy chữ từ các nhận định đã được xác nhận. `user_reply` đưa nội dung đó cho người dùng.

[`test_happy_path_uses_only_verified_text_and_metadata`](../../tests/test_baseline.py) đòi mã kết quả `verified_extract`.
Câu nhận được trong kiểm thử là “Đây là câu thử nghiệm về tiền lương thử việc.”
Theo [`test_baseline.py`](../../tests/test_baseline.py), lời đáp phải trùng lời trích. Mã phiên bản `45-2019-QH14_D99_v1` nằm trong dữ liệu căn cứ.
Điều kiểm thử chứng minh là đường đi của dữ liệu và cách gắn nguồn.
Nó không đo khả năng tìm đúng điều luật thật.

Nếu có mô hình viết và tìm được ứng viên theo nội dung, máy thử [`AnswerWriter.run`](../../src/rag/answer_writer.py) trước khi đi theo nhánh trích.
Theo mặc định, mô hình đọc luật và xét có cần hỏi thêm không. Nếu có thể trả lời, nó viết rồi soát lại. Nếu bản viết không dùng được, máy có thể quay về nhánh trích.
Không có kết quả chạy mô hình thật trong kiểm thử này để khẳng định nó sẽ chọn đoạn nào hoặc trả lời ra sao.

Thử thay ngày để thấy vì sao không thể bỏ kiểm tra ở cuối.
[`test_event_time_and_freshness_use_different_clocks`](../../tests/test_baseline.py) đặt ngày áp dụng **31/12/2025** trước ngày bắt đầu **01/01/2026** của đoạn giả.
Kết quả là `inactive_version`. Lần thứ hai, [`test_baseline.py`](../../tests/test_baseline.py) đặt ngày áp dụng là **21/12/2026** và ngày hỏi là **10/05/2027**.
Lúc này đoạn đã bắt đầu có hiệu lực, nhưng nguồn quá lâu chưa được kiểm tra nên máy trả `stale_source`.

## Từ Ngày 30 đến bản thi cuối

Muốn biết thay đổi có ích không, phải so các hệ thống trên cùng câu hỏi.
**Release** ở đây là phiên bản nghiên cứu được khóa để đánh giá.
**Hash** là chuỗi tính từ nội dung tệp để phát hiện thay đổi.
[`snapshot`](../../src/training/blind_eval.py) tạo dữ liệu đối chiếu. `freeze` ghi dữ liệu vào [`release_manifest.json`](../../configs/release_manifest.json). `verified` tính lại và so với bản đã lưu.

**Ví dụ minh họa.** Nếu hệ A đạt 6/10 trên bộ dễ còn B đạt 5/10 trên bộ khó, chưa thể kết luận A tốt hơn.
Cho cả hai làm cùng 10 câu mới sẽ loại bớt khác biệt do đề.

| Thành phần | Đối chứng Ngày 30 trong [`systems`](../../src/training/blind_eval.py) | Bản thi cuối theo [`release_manifest.json`](../../configs/release_manifest.json) |
|---|---|---|
| Đọc câu | Quy tắc | Khôi phục dấu và dùng Qwen2.5-7B để hỗ trợ định tuyến |
| Tìm luật | E6-best, tên cấu hình tìm đã chọn | Cùng cấu hình tìm |
| Trả lời văn bản | Qwen2.5-7B chọn đoạn cho mã chép lại | Qwen3-14B đọc các khoản, viết và đọc lại |
| Khi không có bản viết dùng được | Chỉ có nhánh trích cho câu hỏi văn bản | Có thể quay về nhánh trích |

Cả hai dùng lớp [`Baseline`](../../src/rag/baseline.py). Tên lớp không đủ để nhận biết bản chạy.
Hãy xem có truyền hàm đọc `read` và hàm viết `write` không. Cả hai hệ thống đều khởi tạo bộ tính.
Dịch vụ hiện tại truyền `read` cả khi không cấu hình `write` theo [`pipeline`](../../api/engine.py).
Vì vậy chạy cục bộ ở chế độ trích vẫn khác bản đối chứng.

## Đọc kết quả mà không đổi mẫu số

**Blind Test** là bộ câu chưa dùng khi phát triển. **Release Adversarial** là bộ cố ý thử tình huống dễ gây lỗi.
**Full success** là thành công trọn vẹn. Máy phải chọn đúng hành động và được chấm đúng, đủ khi trả lời, hoặc xử lý phù hợp khi cần hỏi lại hay từ chối.
[`outcomes`](../../src/training/pipeline_score.py) và [`score`](../../src/training/pipeline_score.py) tổng hợp kết quả. Một lần hỏi lại đúng cũng có thể đạt.

**Ví dụ minh họa.** Trong 10 câu, máy trả lời 8 và đúng 6 trong số đó.
Tỷ lệ đúng khi có trả lời là 6/8. Nếu 2 câu còn lại đều cần hỏi lại và máy hỏi đúng, có thể đạt 8/10 trọn vẹn khi 6 câu kia cũng đúng hành động.

| Tập và bên chấm theo [`blind_d43.md`](../blind_d43.md) | Ngày 30 | Bản thi cuối |
|---|---|---|
| Blind Test, Claude | 57/120 | 93/120 |
| Blind Test, Codex | 52/120 | 86/120 |
| Release Adversarial, Claude | 5/30 | 19/30 |
| Release Adversarial, Codex | 5/30 | 19/30 |

Theo [`blind_d43.md`](../blind_d43.md), hai hệ thống AI (trí tuệ nhân tạo) Claude và Codex chấm riêng, không biết câu trả lời thuộc hệ thống nào.
Theo [`release_criteria.yaml`](../../configs/release_criteria.yaml), điểm của cả hai bên đều phải đạt ngưỡng.
Đối chiếu số đếm trong [`blind_d43.json`](../blind_d43.json), bản thi cuối trượt ba ngưỡng trên Blind theo điểm Codex.

| Chỉ tiêu | Mức cần đạt | Kết quả |
|---|---|---|
| Thành công trọn vẹn | Ít nhất 75% | 86/120 ≈ 71,7% |
| Đúng khi có trả lời | Ít nhất 80% | 71/93 ≈ 76,3% |
| Sai, thêm ý thiếu căn cứ hoặc đáng lẽ không nên trả lời | Tối đa 12 | 6 + 4 + 5 = 15 |

Báo cáo [`blind_d43.md`](../blind_d43.md) ghi **1.040/1.040** lượt kiểm nguồn đạt, gồm 892 trên Blind và 148 trên bộ đối kháng. Hàm [`quotes`](../../src/training/pipeline_score.py) gộp hai phép kiểm.
Với lời trích và căn cứ phép tính, mã tìm đúng chuỗi chữ trong đoạn. Với nguồn của bản viết, mã chỉ kiểm danh sách phiên bản có nội dung và các mã đều tồn tại trong kho.
Trên Blind, [`blind_d43.md`](../blind_d43.md) ghi **89/92** câu đúng ngày. Trong 93 câu máy đã trả lời, 92 câu có nhãn ngày và 89 câu có ngày áp dụng khớp nhãn.
[`temporal`](../../src/training/pipeline_score.py) không đọc lại hiệu lực từng nguồn để tính chỉ số này.

Theo [`evaluation_report.md`](../evaluation_report.md), Codex rà lại **21** câu bị nghi trên cả hai bộ và xác định **12** lỗi thật, trong đó **6** lỗi dùng sai đoạn.
Codex được xem ghi chú chấm trước đó. Lần rà này không độc lập và có thể bỏ sót lỗi cả hai bên đều không phát hiện.
AI soạn câu hỏi, viết đáp án và chấm điểm. Chưa có chuyên gia pháp luật thẩm định.
Theo quyết định trong [`blind_d43.md`](../blind_d43.md), nhóm chỉ công bố mã và báo cáo.

## Đọc mã hiện tại theo đúng mốc

Sau bài thi, [`Baseline._execute`](../../src/rag/baseline.py) có thể hỏi thêm sau khi đọc luật.
Hai báo cáo [`ask_back_d45.md`](../ask_back_d45.md) và [`calculation_d45.md`](../calculation_d45.md) đo các thay đổi trên câu hỏi mới.
Không cộng những kết quả ấy vào điểm Blind.
Câu “No model was trained” trong [`research_report.md`](../research_report.md) nói về các thí nghiệm huấn luyện chính.
Sau phát hành, nhóm đã huấn luyện thử một bộ điều chỉnh cho bộ định tuyến. Theo [`ask_back_d45.md`](../ask_back_d45.md), nhóm chọn cách đọc luật trước khi hỏi lại.

## Tự kiểm tra

<details><summary>Vì sao cấp sẵn nguồn chuẩn vẫn có thể cho câu trả lời sai?</summary>

Mô hình còn phải đọc điều kiện, chọn đúng đối tượng và chọn hành động. Nó có thể làm sai từng việc dù nguồn đầy đủ.
</details>

<details><summary>Khi nào nên hỏi lại thay vì dừng vì thiếu căn cứ?</summary>

Hỏi lại khi người dùng có thể cung cấp chi tiết để chọn quy tắc. Dừng nếu kho không có căn cứ cho kết luận họ yêu cầu.
</details>

<details><summary>Kiểm thử tiền lương thử việc chứng minh được điều gì?</summary>

Nó kiểm tra cách chọn, xác minh và xuất nguyên văn từ đoạn giả. Bước tìm thật đã được thay bằng kết quả định sẵn.
</details>

<details><summary>Vì sao chạy dịch vụ không có mô hình viết vẫn khác bản Ngày 30?</summary>

[`pipeline`](../../api/engine.py) vẫn truyền hàm đọc để khôi phục dấu và định tuyến. Trong [`systems`](../../src/training/blind_eval.py), bản đối chứng chỉ nhận hàm chọn đoạn cùng với kho và bộ mở rộng.
</details>

<details><summary>Vì sao đạt hết các phép kiểm nguồn vẫn chưa đủ để mở bản dùng thử?</summary>

Mã phiên bản có thật hoặc lời trích đúng chữ chưa đảm bảo đoạn đó áp dụng cho người hỏi. Điểm của Codex còn trượt các ngưỡng về thành công, độ đúng và số câu sai hoặc thiếu căn cứ.
</details>

Trước Mục lục [`README.md`](README.md) | Tiếp Dữ liệu luật [`02-du-lieu-luat.md`](02-du-lieu-luat.md)
