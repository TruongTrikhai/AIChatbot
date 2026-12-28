# Trích luật, viết câu trả lời và kiểm chứng

Bạn sẽ lần theo hai đường trả lời từ cùng danh sách kết quả tìm kiếm.
Bạn sẽ phân biệt bước hỏi thêm trước khi viết, bước soát bản nháp và bước kiểm chứng một đoạn trích.
Bạn cũng sẽ biết chính xác một câu đã qua kiểm tra còn có thể sai ở đâu.

## Chọn cách trả lời

Người hỏi có thể cần xem nguyên văn để tự đối chiếu hoặc cần một câu giải thích tổng hợp từ nhiều khoản.
Chép đúng chữ giúp truy nguồn. Viết lại giúp nối ý nhưng cũng tạo cơ hội thêm điều luật không nói.

**Ví dụ minh họa.** Một khoản ghi mức chung 10 ngày. Khoản khác dành 15 ngày cho nhóm B.
Trích khoản chung giữ đúng số 10 nhưng gây hiểu nhầm nếu người hỏi thuộc B.
Một câu viết lại có thể nêu cả hai mức. Nếu đảo nhóm, câu vẫn dùng đúng các số có trong nguồn.

[`Baseline.__init__` và `_execute`](../../src/rag/baseline.py) chọn đường theo cấu hình và loại yêu cầu.
**Writer** là mô hình viết câu tự do. **Fallback** là cách xử lý dự phòng khi đường chính không cho kết quả dùng được.

| Điểm so sánh | Trích nguyên văn | Viết lời giải thích |
|---|---|---|
| Mô hình làm gì? | Chọn mã đoạn hoặc từ chối chọn | Viết câu từ phần luật được cấp |
| Ai tạo chữ cuối? | Python lấy chữ của các đoạn đã kiểm | Mô hình viết, mã thêm nguồn và cảnh báo |
| Kiểm chính | [`verify_evidence`](../../src/rag/evidence.py) và [`Verifier.check`](../../src/rag/verifier.py) | [`problem` và `AnswerWriter.fault`](../../src/rag/answer_writer.py) |
| Nếu thất bại | Có thể hỏi lại hoặc dừng tùy nguyên nhân | Có thể chuyển sang chọn đoạn |
| Rủi ro | Đúng chữ nhưng sai phạm vi | Suy diễn, bỏ điều kiện hoặc gộp sai trường hợp |

[Hồ sơ bản thi](../../configs/release_manifest.json) ghi Qwen2.5-7B chạy cục bộ và Qwen3-14B làm nhiệm vụ viết.
[`pipeline`](../../api/engine.py) chỉ tạo đường viết khi được cấu hình.
Tra đích danh và phép tính đã nhận diện đi theo nhánh riêng.
Nếu đã có dữ kiện chuyển tiếp có cấu trúc, [`Baseline._execute`](../../src/rag/baseline.py) cũng xử lý chúng trước đường viết thông thường.

## Chuẩn bị phần luật mô hình thực sự đọc

**Context** là toàn bộ thông tin mô hình được thấy trong một lần gọi.
Một kết quả tìm kiếm có thể là điểm giữa danh sách. Nếu chỉ đưa điểm đó, mô hình không thấy câu dẫn xác định đối tượng.
Dự án dùng thứ hạng để chọn khoản, rồi cố gắng trình bày chữ theo thứ tự pháp lý.

**Ví dụ minh họa.** Điểm b đứng đầu kết quả. Cả điều dài 800 token và phần còn trống là 1.000 token.
**Token** là đơn vị chữ do bộ tách của mô hình đếm.
Nếu ngưỡng lấy cả điều là 900 token, máy thử đưa nguyên điều vào.
Nếu chỉ còn 300 token, nó có thể phải thu về khoản, tiêu đề kèm điểm b hoặc riêng điểm b.

[`_ranked`](../../src/rag/answer_writer.py) ưu tiên những đoạn đứng đầu vừa chỗ, thêm cha và dẫn chiếu, rồi nối những ứng viên còn lại và bỏ trùng.
[`AnswerWriter.evidence`](../../src/rag/answer_writer.py) đối chiếu kết quả với kho và lọc phần chủ đề bị loại khi cần.
[`Library.select`](../../src/rag/answer_context.py) thực hiện lần lượt các lựa chọn sau.

- Nếu tổng nguyên văn còn hiệu lực của điều không quá [900 token](../../src/rag/answer_writer.py), thử lấy cả điều.
- Nếu không vừa, thử tiêu đề cùng khoản chứa điểm, kể cả các điểm cùng khoản.
- Sau đó thử tiêu đề cùng đoạn được chọn, cuối cùng thử riêng đoạn.
- Trừ các đoạn đã chọn trước khi tính phần mới. Giới hạn chọn nguyên văn là [3.600 token](../../src/rag/answer_writer.py).

[`Library.select`](../../src/rag/answer_context.py) còn bỏ các nghị định xử phạt [283/2026/NĐ-CP và 12/2022/NĐ-CP](../../src/rag/answer_context.py) nếu câu không có dấu hiệu hỏi phạt.
`Library.render` nhóm theo điều, sắp các dòng theo vị trí nguồn và rút gọn khoảng trắng.
Nó không đưa ngày hiệu lực trong tiêu đề tìm kiếm vào phần chữ này.
Hàm [`_usable`](../../src/rag/answer_writer.py) kiểm đường dẫn nguồn, ngày xác minh và tuổi nguồn của từng dòng sẽ đưa vào.
Nếu một dòng đã chọn không đạt, `evidence` trả danh sách rỗng.

[`_question`](../../src/rag/answer_writer.py) giữ dữ kiện từ hội thoại nhưng bỏ các thuật ngữ nối thêm chỉ để tìm kiếm.
[`renderer`](../../src/rag/answer_writer.py) đưa phần luật, ngày hỏi và câu hỏi vào lời yêu cầu.
Ngày trong trường `ngay_hoi` là ngày hỏi. Việc chọn luật theo ngày áp dụng đã diễn ra trước đó.
Nếu bộ tìm thiếu hẳn ngoại lệ hoặc phần chứa nó không còn chỗ, mô hình không tự biết cần đọc thêm gì.

## Hỏi lại sau khi đọc luật

Bộ định tuyến chỉ thấy câu hỏi. Có những chi tiết chỉ trở nên quan trọng sau khi nhìn thấy quy định.
**Answer gap** là dữ kiện còn thiếu có thể làm đổi kết quả cho chính người hỏi.

[`test_cases_are_listed_only_when_clear_and_in_the_law`](../../tests/test_answer_writer.py) dùng quy định giả cho người từ **18 tuổi** được **60 ngày**, dưới **18 tuổi** được **30 ngày**.
Nếu thiếu tuổi, có thể hỏi tuổi và kèm các trường hợp.
Nếu mô hình nêu [45 ngày](../../tests/test_answer_writer.py), mã bỏ danh sách vì số ấy không có trong nguồn giả, nhưng vẫn có thể hỏi tuổi.
Đây là dữ liệu kiểm thử cơ chế hiển thị.

[`AnswerWriter.gap`](../../src/rag/answer_writer.py) làm việc trước khi viết câu trả lời.

- [`answer_gap.render`](../../src/rag/answer_gap.py) đưa luật và câu hỏi cho mô hình. Lượt này tìm xem có nhiều kết quả khác nhau không.
- [`read`](../../src/rag/answer_gap.py) đọc dòng bắt đầu bằng `nhiều|`, tách tên dữ kiện và các trường hợp.
- Muốn hiển thị danh sách phải có ít nhất [2 trường hợp](../../src/rag/answer_gap.py), từng trường hợp phải có dấu hiệu nêu điều kiện và các số phải có trong luật đã đưa.
- [`render_second`](../../src/rag/answer_gap.py) chỉ đưa câu hỏi, dữ kiện định hỏi và các trường hợp cho lượt xét tiếp.
- Nếu người hỏi đã nói rõ hoặc chỉ hỏi quy tắc chung, dự kiến máy tiếp tục viết. Nếu thiếu thật, máy trả `Gap` để hỏi thêm.

[`needed`](../../src/rag/answer_gap.py) kiểm xem phần trả lời sau dấu kết thúc suy nghĩ có chứa chữ “cần”.
Đây là phép tìm chuỗi. Câu ngoài mẫu như “không cần” vẫn chứa chữ đó.
Ngược lại, nếu lượt đầu không đọc ra dữ kiện thì mã tiếp tục viết.
Số có trong luật cũng chưa bảo đảm mô hình ghép số đúng đối tượng.

[`Baseline.run_turn`](../../src/rag/baseline.py) ghi nhận lượt trước có trường còn thiếu.
`_execute` không bật lại bước `gap` ngay lượt sau nếu vừa hỏi. Bộ định tuyến vẫn có thể yêu cầu bổ sung dữ kiện khác.
[`test_missing_fact_is_asked_for_once`](../../tests/test_answer_writer.py) kiểm trường hợp người dùng đã trả lời câu hỏi phụ.

[Báo cáo sau phát hành](../ask_back_d45.md) dùng **160 câu mới**. Hỏi đúng khi thiếu dữ kiện tăng từ **5 lên 13 trong 32 câu**.
Trên [96 câu trả lời được](../ask_back_d45.md), số câu bị hỏi thêm hoặc từ chối tăng từ **20 lên 21**.
Lần này chỉ chấm hành động. Chưa có điểm cho cách diễn đạt hay độ đúng của các trường hợp liệt kê.

## Viết câu và kiểm lỗi nhìn thấy được

Một mô hình có thể thêm liên kết, nhắc sai điều hoặc nhắc lại cả hướng dẫn.
**Prompt** là phần hướng dẫn và dữ liệu gửi cho mô hình.
Mã vừa giới hạn prompt vừa kiểm tra hình thức bản nháp sau khi nhận.

**Ví dụ minh họa.** Nguồn và câu hỏi chỉ nhắc Điều 8.
Bản nháp viện Điều 9 sẽ bị chặn. Nếu chính câu hỏi đã nhắc Điều 9 thì phép so số điều có thể cho qua.
Nó không xác nhận rằng nội dung Điều 9 thực sự hỗ trợ câu trả lời.

[`DIRECT` và `AnswerWriter.run`](../../src/rag/answer_writer.py) yêu cầu trả lời thẳng bằng tiếng Việt, tối đa **90 từ**, giữ các từ chỉ giới hạn như “ít nhất”, “không quá”.
Đây là yêu cầu trong prompt. [`problem`](../../src/rag/answer_writer.py) không đếm lại số từ để cưỡng chế.
Cửa sổ là [8.192 token, dành 3.000 token sinh và chừa 200 token](../../src/rag/answer_writer.py).
Hàm kiểm tổng phần chữ đã dựng trước khi gọi mô hình. Vượt trần thì trả `writer_context_budget`.

| Dấu hiệu trong [`problem`](../../src/rag/answer_writer.py) | Cách xử lý và giới hạn |
|---|---|
| Rỗng hoặc bị ngắt | [`run`](../../src/rag/answer_writer.py) viết lại một lần, tắt chế độ suy nghĩ, cho tối đa [600 token](../../src/rag/answer_writer.py) |
| Gặp ký tự thuộc các dải chữ Trung hoặc Nhật được liệt kê | Loại bản nháp. Đây chỉ là kiểm theo dải ký tự |
| Số điều không xuất hiện trong luật đã đưa hoặc trong câu hỏi | Loại bản nháp, không phát hiện nhầm khoản cùng điều |
| Lặp cụm [8 từ](../../src/rag/answer_writer.py) của hướng dẫn | Loại bản nháp, có thể bỏ lọt câu diễn đạt lại |
| Có liên kết hoặc dấu hiệu thẻ định dạng | Loại bản nháp, không đánh giá nghĩa của câu thuần chữ |

[`test_an_answer_lost_in_thinking_is_written_again_without_it`](../../tests/test_answer_writer.py) kiểm lần viết lại khi hết chỗ.
Đây là xử lý lỗi không có bản nháp hoàn chỉnh. Bản đã bị lượt soát nội dung bác bỏ đi sang đường dự phòng.

## Đọc lần nữa để tìm mâu thuẫn

Một câu có đủ từ khóa và số liệu thật vẫn có thể áp dụng nhầm khoản.
Bước **answer check** yêu cầu chính mô hình viết đọc lại câu hỏi, nguồn đã thấy và câu trả lời.
Nó tìm khoản quyết định rồi đối chiếu đối tượng, số, thời hạn và các ý được thêm.

[Ví dụ quy chế giả trong `answer_check.py`](../../src/rag/answer_check.py) đặt phí kho **500.000 đồng**, người từ **65 tuổi** trả **300.000 đồng**.
Nếu người thuê **70 tuổi** mà bản nháp chọn **500.000 đồng**, cả hai số đều nằm trong quy chế nhưng mức chung sai đối tượng.
Một bản nháp thêm miễn phí tháng đầu lại đưa ra quyền lợi mà quy chế không nói.

[`AnswerWriter.fault`](../../src/rag/answer_writer.py) gọi [`answer_check.render`](../../src/rag/answer_check.py).
Mô hình được yêu cầu trả **JSON**, dạng văn bản có các trường đặt tên để phần mềm đọc.
[`parsed` và `read`](../../src/rag/answer_check.py) tách khoản, lý do và kết luận.

| Kết luận mong đợi | Nghĩa | Hệ quả thông thường |
|---|---|---|
| `dung` | Mô hình thấy phù hợp | Giữ bản viết |
| `sai` | Có ý trái khoản quyết định | Bỏ bản viết |
| `khong_co_can_cu` | Thêm ý không có trong nguồn | Bỏ bản viết |
| Không đọc được cấu trúc | Không có kết quả kiểm dùng được | Ghi `writer_unchecked` rồi thử trích |

[Thử nghiệm ban đầu](../answer_check_d36.md) trên **141 câu mới** khiến **7 câu đúng** bị chặn theo mỗi người chấm.
Quy tắc bắt đoạn mô hình nêu phải trùng từng chữ đã chặn nhầm [3 câu đúng và không chặn được câu sai nào](../answer_check_d36.md).
Nhóm bỏ quy tắc ấy khỏi đường viết. Đường trích nguyên văn vẫn kiểm từng chữ.

| Lần đo tiếp trên [90 câu mới](../answer_check_d36.md) | Claude | Codex |
|---|---|---|
| [Sai hoặc thiếu căn cứ đến tay người dùng, tắt rồi bật](../answer_check_d36.md) | 3 → 2 | 10 → 9 |
| [Bản viết đúng bị chặn](../answer_check_d36.md) | 0/74 | 0/66 |
| [Bản viết sai vẫn qua kiểm](../answer_check_d36.md) | 1 | 8 |

[Lượt kiểm chặn 2 bản sai](../answer_check_d36.md) nhưng một trích đoạn thay thế cũng lạc đề.
Vì thế số câu sai đến tay người dùng chỉ giảm một theo mỗi bên chấm.
Cùng mô hình có thể lặp lại cách hiểu sai. Hai lượt đọc không độc lập.

## Ghi chú trường hợp và xếp nguồn sau khi viết

Người dùng dễ hiểu một con số là mức duy nhất.
**Answer cases** là bước thêm ghi chú về các trường hợp dẫn đến những mức khác nhau.
Nó chạy sau khi đã có bản viết được giữ lại.

[Quy chế giả của `answer_cases.py`](../../src/rag/answer_cases.py) đặt phí kho dưới **10 m²** là **200.000 đồng** mỗi tháng, từ **10 m²** là **500.000 đồng**.
Nếu chưa nêu diện tích, một mức phí đơn lẻ dễ gây nhầm.
Nếu người hỏi đã nói kho [25 m²](../../src/rag/answer_cases.py), lời nhắc chia theo diện tích có thể thừa.

[`AnswerWriter.note`](../../src/rag/answer_writer.py) chỉ gọi mô hình khi bản viết có chữ số.
[`answer_cases.note`](../../src/rag/answer_cases.py) kiểm các mức có khác nhau, điều kiện có phân biệt được, các chữ số có xuất hiện trong phần luật và người hỏi đã tự xác định trường hợp chưa.
`_stated` tìm từ đặc trưng hoặc đơn vị trong lời người dùng.
Nếu phần ghi chú lỗi, câu viết vẫn có thể được giữ.
[Đợt rà ghi chú](../answer_check_d36.md) thấy **1 ghi chú** trộn cả quy định dành cho người cha, gây hiểu lầm.

[`AnswerWriter.sources`](../../src/rag/answer_writer.py) gom các đoạn đã đưa theo điều, ưu tiên điều được nêu tên rồi xét số cặp từ liên tiếp trùng với bản viết.
[`Response.answer`](../../src/rag/baseline.py) hiển thị tên tối đa **3 nguồn** ở phần chữ, kèm cảnh báo do AI, tức trí tuệ nhân tạo, viết và chưa được người kiểm tra.
Danh sách nguồn cho biết mô hình đã đọc gì. Nó không ghép từng mệnh đề với bằng chứng riêng.
Ghi chú cũng được thêm sau lượt soát bản nháp.

## Khi phải trích nguyên văn

Không có mô hình viết, bản nháp không dùng được hoặc dịch vụ viết lỗi thì hệ thống cần một đường trả lời hẹp hơn.
Mô hình cục bộ chỉ chọn mã đoạn. Python lấy chữ từ kho để tránh mô hình tự sửa câu trích.

**Ví dụ minh họa.** Danh sách hợp lệ gồm A và B. Mô hình trả C thì mã không lấy C từ kho dù C có thật.
Nếu chọn A nhưng A thiếu ngoại lệ bắt buộc, mã dừng. Nó không chuyển sang B chỉ để vượt kiểm tra.

[`selection_candidates`](../../src/rag/baseline.py) kiểm đường dẫn nguồn, ngày xác minh, phạm vi và các đoạn bổ sung.
[`fit_candidates`](../../src/rag/baseline.py) bỏ dần đoạn cuối cho đến khi yêu cầu chọn vừa [3.500 token](../../src/rag/baseline.py).
[`Baseline._execute`](../../src/rag/baseline.py) giới hạn kết quả ở một trường `chunk_id`, tức mã đoạn, hoặc `NONE` để từ chối chọn.

- Đầu ra sai cấu trúc hoặc mã lạ có thể được thử lại, tổng cộng tối đa [2 lượt chọn](../../src/rag/baseline.py).
- `NONE` dẫn tới `insufficient_evidence`. Lỗi kết nối ở bước chọn cho `generator_unavailable`.
- Nếu đã chọn được đoạn mà kiểm chứng bác bỏ, mã dừng ngay và giữ lý do.
- Nếu đạt, [`Response.answer`](../../src/rag/baseline.py) ghép phần chữ của các nhận định đã được đánh dấu `supported`.

[`test_one_repair_only_and_no_unverified_prose`](../../tests/test_baseline.py) thử mô hình tự thêm trường câu trả lời hoặc tự nhận đã được kiểm chứng.
[`test_incomplete_exception_basis_suppresses_rendering`](../../tests/test_baseline.py) kiểm việc dừng sau khi thiếu căn cứ.
Dù vậy, [bài thi cuối](../blind_d43.md) ghi **4 trong 7 câu sai hoặc thiếu căn cứ theo Claude** đến từ đường trích dự phòng.

## Gom căn cứ trước khi kiểm

**Evidence** là phần nguồn dùng để hỗ trợ nhận định.
**Claim** là nhận định cần kiểm. **Citation** là lời trích gắn với mã đoạn và số hiệu văn bản.
Một claim có thể cần nhiều citation. Chọn một mã đầu tiên mới xác định nơi bắt đầu đọc.

**Ví dụ minh họa.** Khoản có câu dẫn “Cấm các hành vi sau” và 2 điểm a, b.
Nếu chỉ hiện điểm b, người đọc có thể hiểu một việc bị cấm thành một việc được phép.
Nếu chọn câu dẫn, phải xét cả 2 điểm để tránh đưa danh sách cụt.

[`verify_evidence`](../../src/rag/evidence.py) kiểm đoạn chính thuộc ứng viên và trùng bản lưu.
Hàm gom các mảnh của cùng phiên bản, tìm tối đa [2 cấp cha](../../src/rag/evidence.py) và bổ sung các phần con đang hiệu lực của đơn vị chính.
Hàm phân biệt tiêu đề chỉ giúp định vị với câu dẫn phải hiển thị.
[`test_prohibition_heading_precedes_list_item`](../../tests/test_evidence_round2.py) kiểm câu cấm đứng trước mục liệt kê.

Tiếp theo, hàm theo các cạnh của đồ thị và xét điều kiện, ngoại lệ, chuyển tiếp, dẫn nội bộ và quan hệ bổ sung.
Một căn cứ bắt buộc thiếu hoặc quá dài có thể làm hỏng toàn bộ kết quả.
Phần phụ có thể được bỏ và ghi lý do.
Giới hạn gom là [24 nút phiên bản, 48 bước đồ thị và 2.400 token](../../src/rag/evidence.py).
Các giới hạn này thuộc bước gom sau khi chọn, tách khỏi ngân sách tìm kiếm ban đầu.

## Verifier kiểm từng lớp

**Verifier** là bộ kiểm nhận định với căn cứ.
Một lỗi ở lớp trước có thể khiến phần còn lại không cần chạy.

**Ví dụ minh họa.** Nguồn ghi “không quá 30 ngày”. Trích “không quá 60 ngày” làm sai chữ.
Nếu trích nguyên câu rồi diễn giải “ít nhất 30 ngày”, phần trích vẫn đúng nhưng kết luận đã đảo chiều.
Vì vậy cần tách việc tìm thấy chữ khỏi việc chữ đó hỗ trợ kết luận.

| Lớp trong [`Verifier.check`](../../src/rag/verifier.py) | Cách kiểm | Lỗi có thể chặn |
|---|---|---|
| L1, nguồn | `_source` so mã đoạn, đường đi, phiên bản, số hiệu, mã băm và chuỗi trích | Đổi chữ, ghép nhầm nguồn, trích đoạn chưa lấy |
| L2, thời gian | `_temporal` kiểm khoảng ngày, phiên bản duy nhất và cờ chuyển tiếp | Hết hiệu lực, hai bản cùng hiệu lực |
| L3, hỗ trợ | Gọi hàm đánh giá được truyền vào | Mâu thuẫn hoặc chưa chứng minh được, tùy hàm đánh giá |
| L4, đầy đủ | Kiểm căn cứ yêu cầu, các mảnh còn thiếu và phần con có hiệu lực | Danh sách cụt, ngoại lệ chưa có nguồn |

Điểm cần đọc kỹ nằm ở [`_verify_composite` và `_composite_judge`](../../src/rag/evidence.py).
Đường trích yêu cầu nhận định chính trùng lời trích đầu và từng lời trích nằm trong đoạn tương ứng.
[`_answers_scope`](../../src/rag/evidence.py) còn xét một số dấu hiệu sai đối tượng, như hỏi “một hợp đồng” nhưng đoạn chính nói “nhiều hợp đồng”.
Đó là các phép so chữ có giới hạn. Chúng không tự chứng minh mọi suy luận.

[`Baseline._execute`](../../src/rag/baseline.py) trả bản viết đạt kiểm qua trường `written`, không đưa từng câu viết vào `Verifier.check`.
Phép tính cũng có cách kiểm căn cứ riêng trong [`Calculator.calculate`](../../src/rag/calculator.py).
Không thể nhìn tên lớp L3 rồi kết luận mọi câu trả lời đều qua một mô hình hiểu nghĩa.

## Cổng L4 cho điều kiện và ngoại lệ

**Gate** là điểm kiểm mà kết quả không đạt sẽ chặn bước tiếp.
Đủ các mảnh của một khoản vẫn chưa đủ nếu khoản đó dẫn sang điều kiện nằm ở nơi khác.

[Báo cáo Ngày 24](../verifier_d24.md) ghi cạnh từ `45-2019-QH14_D46_K1_v1` sang `45-2019-QH14_D36_K1_de_v1`.
Trong bài toán trợ cấp thôi việc, bỏ căn cứ đích làm bộ bằng chứng thiếu điều kiện.
Đây là lý do phải duyệt quan hệ ngoài quan hệ cha con.

[`L4Gate._kind`](../../src/rag/l4.py) xem loại cạnh và cụm chữ trước chỗ dẫn như “trừ” hoặc “nếu”.
`_relevant` xét tín hiệu chữ, câu hỏi, nhận định và nội dung đích.
`review_evidence` phân biệt đích chưa xác định với đích đã biết nhưng chưa có trong bộ căn cứ.
[`test_l4_gate_relevance_skips_pure_transcription_but_blocks_application`](../../tests/test_evidence_round2.py) phân biệt sao chép với áp dụng cho tình huống.
Bỏ qua một cạnh tưởng không liên quan vẫn có thể bỏ sót điều kiện.

[Báo cáo Ngày 24](../verifier_d24.md) ghi tối đa **24 cạnh**.
[`L4Gate.__init__` hiện tại](../../src/rag/l4.py) mặc định **64 bước kiểm cạnh và 2.400 token**.
Con số [24 trong `evidence.py`](../../src/rag/evidence.py) hiện là giới hạn nút phiên bản ở bước gom. Không dùng nó làm số cạnh của cổng.

## NLI là phép thử ngữ nghĩa riêng

**NLI** (natural language inference) là suy luận quan hệ giữa văn bản nguồn và một nhận định.
Ba khả năng là nguồn hỗ trợ, chưa đủ thông tin hoặc mâu thuẫn.
Nó giúp thử khả năng phát hiện câu diễn giải sai dù không chép nguyên văn.

**Ví dụ minh họa.** Một đoạn cho điểm hỗ trợ 0,8 và mâu thuẫn 0,1. Đoạn khác cho hỗ trợ 0,1 và mâu thuẫn 0,8.
Lấy cực đại từng loại cho hai điểm cùng 0,8.
Nếu ngưỡng mâu thuẫn giả định là 0,7, quy tắc phá hòa chọn mâu thuẫn.

[`softmax3`](../../src/rag/semantic.py) đổi các điểm thô thành xác suất có tổng bằng một.
`aggregate_nli_scores` lấy cực đại từng lớp qua từng đoạn và bản ghép nếu có. Sau khi gộp, các cực đại không nhất thiết cộng thành một.
[`classify_scores`](../../src/rag/semantic.py) ưu tiên mâu thuẫn khi đạt ngưỡng và không thấp hơn hỗ trợ.
[`test_threshold_classification_is_safety_first`](../../tests/test_semantic.py) kiểm tình huống hòa.

[Thử nghiệm Ngày 24](../verifier_d24.md) ghi NLI đúng **15/17** trên phần báo cáo, bộ chấm theo tiêu chí bằng mô hình đúng **16/17**.
Các ca giả lập chưa có người duyệt độc lập.
[Lần thử hiệu chỉnh ngưỡng khác](../nli_recalibration.json) không được nhận vì trên phần kiểm tra ngưỡng đề xuất chấp nhận **0 trong 40 ca có hỗ trợ**.
Trong [đường trích](../../src/rag/evidence.py) và [đường viết](../../src/rag/answer_writer.py) hiện tại, không thấy lời gọi `classify_scores` để quyết định có xuất câu hay không.

## Tự kiểm tra

<details><summary>Vì sao danh sách nguồn của bản viết chưa chứng minh từng câu đúng?</summary>

[`sources`](../../src/rag/answer_writer.py) xếp các điều đã cho mô hình xem theo tên và cặp từ chung. Hàm không kiểm từng suy luận.
</details>

<details><summary>Bước hỏi lại và ghi chú các trường hợp khác nhau thế nào?</summary>

Bước hỏi lại có thể dừng trước khi viết để lấy dữ kiện. Ghi chú chỉ bổ sung sau khi đã giữ bản viết có số.
</details>

<details><summary>Lượt soát bác bản viết thì người dùng luôn nhận được câu đúng hơn không?</summary>

Không. Đường trích có thể trả một đoạn lạc đề hoặc dừng nếu thiếu căn cứ.
</details>

<details><summary>Tại sao đã có đủ các điểm con vẫn phải xét cổng L4?</summary>

Điều kiện hoặc ngoại lệ có thể nằm ở điều khoản khác mà phần đang đọc dẫn tới.
</details>

<details><summary>Có thể gán điểm NLI của thí nghiệm cho mọi câu trả lời hiện tại không?</summary>

Không. Đường trích so nguyên văn và kiểm quan hệ. Đường viết dùng cùng mô hình đọc lại. Thí nghiệm NLI có dữ liệu và cách chấm riêng.
</details>

[Trước · Tìm kiếm](04-tim-kiem.md) | [Tiếp · Tính toán](06-tinh-toan.md)
