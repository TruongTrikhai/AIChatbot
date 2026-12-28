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

[Bài thi cuối](../blind_d43.md) ghi một lỗi cụ thể.
Hệ thống nêu hạn **45 ngày** của chế độ bắt buộc cho người tham gia tự nguyện.
Đáp án của bài thi là **60 ngày** theo [cùng hồ sơ](../blind_d43.md).
Đây là mô tả lỗi trong bài thi, chưa có chuyên gia pháp luật xác nhận đáp án.

Trong mã, [`Baseline._execute`](../../src/rag/baseline.py) nhận kế hoạch xử lý rồi quyết định có đi tìm luật hay không.
Khi chọn cách trích, [`verify_evidence`](../../src/rag/evidence.py) kiểm tra đoạn đã chọn và căn cứ liên quan.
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
Máy tìm thấy 1 trong 2 căn cứ cần dùng. Đọc thêm 4 đoạn không liên quan vẫn chưa biết mức hưởng.

Trong dự án, [`Decision.retrieve`](../../src/rag/query_router.py) gọi tra cứu theo địa chỉ hoặc tìm theo nội dung.
[`Baseline._execute`](../../src/rag/baseline.py) chuyển các đoạn tìm được cho nhánh trả lời thích hợp.
Không cấp nguồn khiến người đọc khó kiểm tra điều luật mà mô hình dựa vào.
Cấp nguồn vẫn để lại hai khả năng sai riêng biệt là tìm thiếu và đọc sai.

Có thể tách chúng bằng **Oracle**, thí nghiệm đưa thẳng căn cứ chuẩn cho mô hình.
**Dev** là tập câu hỏi mà nhóm dùng trong lúc phát triển.
[Báo cáo Ngày 19](../evaluation_report.md) ghi kết quả trên cùng tập Dev như sau.

| Đầu vào | Số câu thành công trọn vẹn |
|---|---|
| Không cấp luật | [13/120](../evaluation_report.md) |
| Cấp sẵn căn cứ chuẩn | [60/120](../evaluation_report.md) |

Phép so sánh này cho thấy giá trị của nguồn tốt trong lần thử ấy.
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
| Một câu nằm trong danh sách ngoại lệ | [`Expander.expand`](../../src/rag/expansion.py) lấy thêm phần cha và đoạn được dẫn | Dẫn chiếu quá xa hoặc chưa rõ đích |
| Kết quả phụ thuộc loại hợp đồng | [`ModelRouter.route`](../../src/rag/model_router.py) tìm dữ kiện thiếu | Mô hình tự chọn trường hợp phổ biến |
| Đáp án nằm trong giấy riêng | [`ModelRouter.route`](../../src/rag/model_router.py) xét khả năng trả lời bằng luật | Nhầm câu hỏi về quy tắc chung với yêu cầu đọc giấy riêng |
| Cần nhân tiền với thời gian | [`Calculator.calculate`](../../src/rag/calculator.py) áp dụng quy tắc đã viết bằng Python | Câu hỏi có thể không đến được hàm tính |

**Corpus** là tập văn bản đã xử lý để máy tìm kiếm.
[Thống kê corpus v1](../corpus_d10.md) ghi **7.584 đoạn**, **7.540 phiên bản** từ **14 văn bản**.
Một phiên bản dài có thể chiếm nhiều đoạn.
[Phạm vi nghiên cứu](../research_report.md) không bao gồm án lệ, thực tiễn địa phương, nội quy công ty và thỏa ước tập thể.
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
| `calculate` | Nhận ra phép tính và kiểm tra được đầu vào cùng căn cứ | Kết quả và cách tính |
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
- [`QueryRouter.route`](../../src/rag/query_router.py) nhận ra chủ đề tiền lương. Câu không yêu cầu tính một số tiền cụ thể.
- [`Decision.retrieve`](../../src/rag/query_router.py) đi tìm theo nội dung. Câu hỏi không chỉ đích danh điều luật.
- [Hàm `pipeline` trong kiểm thử](../../tests/test_baseline.py) cho hàm tìm trả về đúng đoạn mẫu đã đặt vào kho.

Trên máy chạy dịch vụ, [`pipeline`](../../api/engine.py) nối các mô hình thật với kho.
Nếu câu này đi tới [`VectorStore.search`](../../src/rag/vector_store.py), nhánh theo từ tìm các tiếng như “lương”, “thử”, “việc”.
Nhánh theo nghĩa tìm cả cách diễn đạt gần với câu hỏi. Máy gộp các thứ hạng rồi chấm lại từng cặp câu và đoạn.
Kiểm thử trên bỏ qua chất lượng của bước tìm này.

### Chọn căn cứ và trả lời

- [`selection_candidates`](../../src/rag/baseline.py) kiểm tra đoạn có đúng trong kho, nguồn còn phù hợp và đủ chỗ để đọc.
- Bước mở rộng của kiểm thử không thêm đoạn. Mô hình giả trả mã đoạn đã chuẩn bị.
- [`Baseline._verify`](../../src/rag/baseline.py) chuyển đoạn sang [`verify_evidence`](../../src/rag/evidence.py).
- [`Response.answer`](../../src/rag/baseline.py) lấy chữ từ các nhận định đã được xác nhận. `user_reply` đưa nội dung đó cho người dùng.

[`test_happy_path_uses_only_verified_text_and_metadata`](../../tests/test_baseline.py) đòi mã kết quả `verified_extract`.
Câu nhận được trong kiểm thử là “Đây là câu thử nghiệm về tiền lương thử việc.”
Nội dung phải trùng lời trích, kèm mã phiên bản [`45-2019-QH14_D99_v1`](../../tests/test_baseline.py).
Điều kiểm thử chứng minh là đường đi của dữ liệu và cách gắn nguồn.
Nó không đo khả năng tìm đúng điều luật thật.

Nếu có mô hình viết, cùng câu hỏi còn đi qua [`AnswerWriter.run`](../../src/rag/answer_writer.py) sau khi tìm được ứng viên.
Mô hình đọc phần luật, xét có cần hỏi thêm, rồi mới viết và soát câu. Khi bản viết không dùng được, máy có thể trở về đường trích vừa mô tả.
Không có kết quả chạy mô hình thật trong kiểm thử này để khẳng định nó sẽ chọn đoạn nào hoặc trả lời ra sao.

Thử thay ngày để thấy vì sao không thể bỏ kiểm tra ở cuối.
[`test_event_time_and_freshness_use_different_clocks`](../../tests/test_baseline.py) đặt ngày áp dụng **31/12/2025** trước ngày bắt đầu **01/01/2026** của đoạn giả.
Kết quả là `inactive_version`. Đổi ngày hỏi thành **10/05/2027** trong [cùng kiểm thử](../../tests/test_baseline.py) lại gặp `stale_source`, tức nguồn đã quá lâu chưa kiểm tra.
Hai lỗi có cách sửa khác nhau.

## Từ Ngày 30 đến bản thi cuối

Muốn biết thay đổi có ích không, phải so các hệ thống trên cùng câu hỏi.
**Release** ở đây là phiên bản nghiên cứu được khóa để đánh giá.
**Hash** là chuỗi tính từ nội dung tệp để phát hiện thay đổi.
[`snapshot` và `verified`](../../src/training/blind_eval.py) lưu rồi so các dấu nhận dạng với [hồ sơ bản thi](../../configs/release_manifest.json).

**Ví dụ minh họa.** Nếu hệ A đạt 6/10 trên bộ dễ còn B đạt 5/10 trên bộ khó, chưa thể kết luận A tốt hơn.
Cho cả hai làm cùng 10 câu mới sẽ loại bớt khác biệt do đề.

| Thành phần | [Bản đối chứng Ngày 30](../../src/training/blind_eval.py) | [Bản thi cuối trong hồ sơ khóa](../../configs/release_manifest.json) |
|---|---|---|
| Đọc câu | Quy tắc | Khôi phục dấu và dùng Qwen2.5-7B để hỗ trợ định tuyến |
| Tìm luật | E6-best, tên cấu hình tìm đã chọn | Cùng cấu hình tìm |
| Trả lời văn bản | Qwen2.5-7B chọn đoạn cho mã chép lại | Qwen3-14B đọc các khoản, viết và đọc lại |
| Khi không viết được | Chỉ có đường trích | Có thể quay về đường trích |

Cả hai dùng lớp [`Baseline`](../../src/rag/baseline.py). Tên lớp không đủ để nhận biết bản chạy.
Hãy xem có truyền `read` và `write` không. Cả hai đối tượng đều có thể tạo bộ tính.
Dịch vụ hiện tại truyền `read` cả khi không cấu hình `write` theo [`pipeline`](../../api/engine.py).
Vì vậy chạy cục bộ ở chế độ trích vẫn khác bản đối chứng.

## Đọc kết quả mà không đổi mẫu số

**Blind Test** là bộ câu chưa dùng khi phát triển. **Release Adversarial** là bộ cố ý thử tình huống dễ gây lỗi.
**Full success** đòi hành động đúng và phản hồi đầy đủ, đúng nội dung.
[`outcomes` và `score`](../../src/training/pipeline_score.py) tổng hợp kết quả. Một lần hỏi lại đúng cũng có thể đạt.

**Ví dụ minh họa.** Trong 10 câu, máy trả lời 8 và đúng 6 trong số đó.
Tỷ lệ đúng khi có trả lời là 6/8. Nếu 2 câu còn lại đều cần hỏi lại và máy hỏi đúng, có thể đạt 8/10 trọn vẹn khi 6 câu kia cũng đúng hành động.

| Tập và người chấm | Ngày 30 | Bản thi cuối |
|---|---|---|
| [Blind Test, Claude](../blind_d43.md) | 57/120 | 93/120 |
| [Blind Test, Codex](../blind_d43.md) | 52/120 | 86/120 |
| [Release Adversarial, Claude](../blind_d43.md) | 5/30 | 19/30 |
| [Release Adversarial, Codex](../blind_d43.md) | 5/30 | 19/30 |

[Claude và Codex chấm riêng](../blind_d43.md), không biết câu trả lời thuộc hệ thống nào.
Theo [ngưỡng đã khóa](../../configs/release_criteria.yaml), cả hai bên đều phải cho kết quả đạt.
[Điểm Codex trên Blind](../blind_d43.md) trượt ở các mục sau.

| Chỉ tiêu | Mức cần đạt | Kết quả |
|---|---|---|
| [Thành công trọn vẹn](../blind_d43.md) | Ít nhất 75% | 71.7% |
| [Đúng khi có trả lời](../blind_d43.md) | Ít nhất 80% | 76.3% |
| [Sai hoặc thiếu căn cứ](../blind_d43.md) | Tối đa 12 | 15 |

[Báo cáo](../blind_d43.md) gọi **1.040/1.040** là số trích dẫn khớp nguyên văn. [Hàm `quotes`](../../src/training/pipeline_score.py) thực tế gộp hai phép kiểm.
Với lời trích và căn cứ phép tính, mã tìm đúng chuỗi chữ trong đoạn. Với nguồn của bản viết, mã chỉ kiểm danh sách phiên bản có nội dung và các mã đều tồn tại trong kho.
Tương tự, [89/92 câu đúng ngày](../blind_d43.md) nghĩa là ngày áp dụng trong phản hồi khớp với nhãn ở các câu có trả lời và có nhãn ngày.
[Hàm `temporal`](../../src/training/pipeline_score.py) không đọc lại hiệu lực từng nguồn để tính chỉ số này.

[Đợt rà lỗi](../evaluation_report.md) xác nhận **12** lỗi thật trong **21** câu bị nghi, trong đó **6** lỗi dùng sai đoạn.
Đợt rà chỉ xem câu đã bị nghi nên có thể bỏ sót lỗi cả hai bên cùng mắc.
AI, tức trí tuệ nhân tạo, soạn cả câu hỏi, đáp án và điểm. Chưa có người làm luật duyệt.
Nhóm chỉ công bố mã và báo cáo theo [quyết định sau bài thi](../blind_d43.md).

## Đọc mã hiện tại theo đúng mốc

Sau bài thi, [`Baseline._execute`](../../src/rag/baseline.py) có thể hỏi thêm sau khi đọc luật.
[Báo cáo hỏi lại](../ask_back_d45.md) và [báo cáo tính toán](../calculation_d45.md) dùng câu mới để đo các thay đổi.
Không cộng những kết quả ấy vào điểm Blind.
Câu “No model was trained” trong [báo cáo nghiên cứu](../research_report.md) cần giới hạn ở các thí nghiệm huấn luyện chính.
[Nhật ký sau phát hành](../ask_back_d45.md) ghi đã huấn luyện rồi bỏ phần điều chỉnh cho router.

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

[Hàm `pipeline`](../../api/engine.py) vẫn truyền mô hình đọc để khôi phục dấu và định tuyến. [Bản đối chứng](../../src/training/blind_eval.py) chỉ truyền hàm chọn đoạn.
</details>

<details><summary>Vì sao đạt hết các phép kiểm nguồn vẫn chưa đủ để mở bản dùng thử?</summary>

Mã phiên bản có thật hoặc lời trích đúng chữ chưa đảm bảo đoạn đó áp dụng cho người hỏi. Điểm của Codex còn trượt các ngưỡng về thành công, độ đúng và số câu sai hoặc thiếu căn cứ.
</details>

[Trước · Mục lục](README.md) | [Tiếp · Dữ liệu luật](02-du-lieu-luat.md)
