# Hệ thống và vận hành trên Windows

Bạn sẽ lần được một câu hỏi từ trang trò chuyện đến các tiến trình chạy mô hình và trở lại màn hình.
Bạn sẽ biết dữ liệu nào rời máy, dữ liệu nào còn trên đĩa và nguyên nhân phải chờ.
Bạn cũng có thể kiểm tra một bản tải từ Git để biết phần nào chạy được ngay khi có môi trường Python phù hợp.

## Một câu hỏi đi qua những chương trình nào?

Nếu mỗi cửa sổ trò chuyện nạp riêng mô hình và kho luật, máy sẽ cần thêm bộ nhớ.
Dự án tách giao diện khỏi dịch vụ xử lý. Giao diện hỏi, dịch vụ giữ tài nguyên và trả kết quả.

- **Gradio** là thư viện Python dựng giao diện web. Trình duyệt hiển thị trang, mã Python của Gradio gửi yêu cầu.
- **API** là giao diện để các chương trình gọi nhau. **FastAPI** là thư viện Python dựng API cho dự án.
- **HTTP** là giao thức gửi yêu cầu và nhận phản hồi. **Route** là cặp phương thức và đường dẫn mà máy chủ xử lý.
- **Pipeline** là chuỗi bước xử lý câu hỏi, từ chọn hành động đến kiểm tra và trả lời.

**Ví dụ minh họa.** Hai cửa sổ cùng gửi câu hỏi. Trong cùng một tiến trình, dịch vụ có thể nhận cả hai yêu cầu. Khóa trong `answer()` chỉ cho một lượt gọi `run_turn()` tại một thời điểm.
Cửa sổ còn lại đợi, không cần tự nạp một bản mô hình khác.

`build()` gắn nút Gửi với [`ask()`](../../app/gradio_app.py) để nhận văn bản rồi gọi dịch vụ.
[`create_app()`](../../api/main.py) dựng ứng dụng. Hàm con `lifespan()` mở [`pipeline()`](../../api/engine.py) lúc khởi động.
[`Baseline.run_turn()`](../../src/rag/baseline.py) xử lý từng lượt, còn `Response.user_reply` chọn lời hiển thị.
Khi đóng dịch vụ, `ExitStack` trong `pipeline()` đóng các tài nguyên đã đăng ký theo thứ tự ngược với lúc mở.
Dùng chung giúp giảm việc nạp lại. Đổi lại, một yêu cầu chậm có thể làm các yêu cầu khác chờ.

## Hợp đồng giữa trang và dịch vụ

Một **session** là phiên trò chuyện giữ các dữ kiện liên quan giữa các lượt.
**JSON** là cách biểu diễn dữ liệu bằng các trường có tên, danh sách và giá trị.
Mỗi yêu cầu có thể mang **header**, trường thông tin đi kèm như mã xác thực, và **body**, phần nội dung.

**Ví dụ minh họa.** Sau đây là 4 yêu cầu nghiệp vụ cho một cuộc trò chuyện gồm 2 câu.
Trang mở phiên, gửi câu đầu, gửi câu bổ sung rồi đóng phiên. Hai câu dùng cùng mã phiên.

| Route nghiệp vụ | Hàm trong [`create_app()`](../../api/main.py) | Đọc phản hồi thế nào |
|---|---|---|
| `GET /health` | `health()` | Xem trạng thái, ngày xác minh ghi trong danh mục, cảnh báo và cờ bật bước viết |
| `POST /sessions` | `open_session()` | Nhận `session`, `token` và thời hạn `expires_in` |
| `POST /sessions/{key}/messages` | `message()` | Nhận một đối tượng `Answer` hoàn chỉnh |
| `POST /sessions/{key}/stream` | `stream()` | Nhận tiến độ rồi kết quả hoặc lỗi |
| `DELETE /sessions/{key}` | `close_session()` | Đóng phiên đúng chủ, thành công thì không có nội dung trả về |

`{key}` là chỗ thay bằng giá trị `session` đã nhận. **Bearer token** là chuỗi bí mật mà bên gọi phải xuất trình để dùng phiên.
[`owner()`](../../api/main.py) đọc `Authorization: Bearer …`. Biết riêng đường dẫn phiên chưa đủ.
Khi dịch vụ khởi động với biến môi trường `ACCESS_KEY` khác rỗng, khi mở phiên phải gửi `X-Access-Key` tương ứng.
Khóa mở phiên và token của từng phiên có hai mục đích riêng. [`connect()`](../../app/gradio_app.py) đọc khóa mở phiên từ môi trường của tiến trình giao diện.

Trong [`main.py`](../../api/main.py), kiểu `Ask` yêu cầu trường `text`. Có thể gửi thêm `follow_up` để báo câu có tiếp ý trước hay không và `expected_revision` để kiểm tra phiên bản trạng thái.
Không được gửi trường tùy ý, chẳng hạn tự khai chủ phiên.
Phản hồi `Answer` có các trường dưới đây. Hàm [`passages()`](../../api/main.py) thu thập các đoạn luật đi kèm.

| Trường | Dùng để kiểm tra |
|---|---|
| `request_id`, `action`, `reply` | Lần gọi nào, hệ thống làm gì, hiển thị câu gì |
| `query_date`, `applicable_date` | Ngày hỏi do dịch vụ lấy theo giờ Việt Nam và ngày dùng để chọn luật |
| `written_by_ai` | Chỉ đúng khi có cả `response.written` và lời đáp `response.answer` khác rỗng. Cờ sai vẫn có thể đã gọi mô hình để định tuyến hoặc hỏi thêm |
| `passages` | Nguyên văn, mã phiên bản, số văn bản, đường dẫn, hiệu lực và lần kiểm tra nguồn |
| `calculation` | Quy tắc, công thức, đầu vào, kết quả, đơn vị và cách làm tròn nếu có |
| `revision`, `missing_facts` | Phiên bản mới của trạng thái và dữ kiện còn thiếu |
| `stale_warning`, `disclaimer` | Cảnh báo nguồn cũ và giới hạn của bản nghiên cứu |

Hàm `passages()` loại trùng theo mã đoạn. Một phiên bản điều khoản gồm nhiều đoạn có thể hiện nhiều lần.
Với lời đáp do mô hình viết, hàm lấy mọi đoạn của từng phiên bản được liệt kê trong nguồn. Khi `response.answer` rỗng, danh sách nguồn cũng rỗng, dù `reply` có thể chứa câu hỏi bổ sung và các trường hợp do mô hình nêu.
`/health` báo trạng thái ứng dụng và cấu hình bước viết. Nó không chạy thử một câu hỏi qua mọi mô hình.

## Vì sao phiên có cả chủ, thời hạn và số phiên bản?

Một câu như “tôi làm ở đây từ tháng trước” cần đúng bối cảnh. Ghép nhầm phiên có thể làm lộ dữ kiện và đổi câu trả lời.
Trong [`conversation.py`](../../src/rag/conversation.py), `ConversationState` giữ ý định, dữ kiện có kiểu, ngày áp dụng, điều còn thiếu và loại phép tính.

**Ví dụ minh họa.** Hai cửa sổ cùng đọc trạng thái số 3. Cửa sổ A cập nhật xong lên 4.
B vẫn gửi `expected_revision=3`. Dịch vụ từ chối lượt cũ để B khỏi ghi đè câu của A.

`Conversations.open()`, `turn()` và [`finish()`](../../src/rag/conversation.py) ràng buộc chủ phiên, kiểm tra trạng thái trước khi ghi và chặn kết quả về muộn.
Theo [`conversation.py`](../../src/rag/conversation.py), mặc định có tối đa 512 phiên. **TTL** là thời gian sống của phiên, mặc định 1.800 giây từ khi mở. Mỗi lần `turn()` ghi trạng thái thành công, thời hạn được tính lại. Đọc trạng thái và gọi `finish()` không gia hạn phiên. Dữ liệu phiên nằm trong bộ nhớ tiến trình, khởi động lại sẽ mất.
Xóa một phiên cũng làm mất ngữ cảnh cho câu tiếp theo.
Trong phần nội dung, [`ask()`](../../app/gradio_app.py) chỉ gửi `text`, nên trang chưa dùng `expected_revision` như ví dụ trên.

### Nhận diện lỗi từ phản hồi

Bảng này áp dụng trực tiếp cho các yêu cầu thông thường. Với luồng đã mở, lỗi của tác vụ nằm trong sự kiện `error`.

| Mã HTTP | Khi nào cần kiểm tra | Nguồn |
|---|---|---|
| 401 | Sai khóa mở phiên, thiếu Bearer hoặc token dài ngoài khoảng 20 đến 200 ký tự | [`main.py`](../../api/main.py) |
| 404 | Token đúng định dạng nhưng phiên đã hết hạn, không tồn tại hoặc thuộc chủ khác | [`main.py`](../../api/main.py) |
| 409 | Số phiên bản gửi lên không khớp hoặc trạng thái đã đổi trong lúc xử lý | [`answer()`](../../api/main.py) |
| 413 | `Content-Length` không phải chuỗi chữ số hoặc vượt 16.384 byte, hay `Transfer-Encoding` chứa `chunked` (chia khối) | [`small_requests()`](../../api/main.py) |
| 422 | Sai cấu trúc, câu trắng, quá 2.000 ký tự hoặc dữ liệu không hợp lệ | [`test_api.py`](../../tests/test_api.py) |
| 429 | Đã có 10 yêu cầu được tính trong 60 giây vừa qua theo mặc định. Lượt cách đúng 60 giây không còn được tính | [`Limits.take()`](../../api/main.py) |
| 503 | Hết chỗ cho phiên hoặc có quá nhiều lượt đang xử lý và chờ | [`answer()`](../../api/main.py) |
| 500 | Lỗi ngoài dự kiến. Xem loại lỗi trong nhật ký dịch vụ | [`failed()`](../../api/main.py) |

Giới hạn mở phiên tính theo địa chỉ máy gọi. Giới hạn hỏi tính theo token. Nhiều lượt từ trang có thể dùng chung địa chỉ.
Trong [`main.py`](../../api/main.py), `WAITING = 5` dễ gây hiểu nhầm. Bộ đếm tăng trước khi lấy khóa và giảm sau xử lý.
Nếu một lượt đang chạy thì chỉ còn chỗ cho 4 lượt chờ. [`threat_model.md`](../threat_model.md) mô tả 5 lượt chờ. Hàng đợi của trang Gradio là hàng đợi riêng.
Trả cùng mã 404 cho phiên sai chủ và phiên không tồn tại giúp hạn chế việc dò phiên. Người giữ được cả mã phiên và token vẫn có thể dùng phiên.

## Streaming báo điều gì?

**Streaming** là gửi phản hồi thành nhiều đợt. Đưa từng chữ ra ngay sẽ để lộ cả kết luận sau đó bị kiểm tra bác bỏ.
**SSE** (*Server-Sent Events*) cho phép máy chủ gửi các sự kiện liên tiếp trên cùng kết nối HTTP.

**Ví dụ minh họa.** Nếu xử lý mất 7 giây và cứ 3 giây báo tiến độ, có thể nhận `working` ở giây 0, 3, 6 rồi `answer` ở giây 7.
Đây là ví dụ về thứ tự. Thời điểm thực phụ thuộc lịch chạy.

`stream()` và hàm con [`events()`](../../api/main.py) tạo tác vụ xử lý, chờ từng đợt tối đa 3 giây và chỉ gửi nội dung sau khi tác vụ hoàn tất.
Khi tác vụ thất bại, chương trình nhận luồng phải đọc cả sự kiện `error` và trường `status` trong đó.
Kiểm thử trong [`test_api.py`](../../tests/test_api.py) dùng dữ liệu giả để xác nhận các sự kiện trước kết quả không chứa đoạn luật.
Cách này tránh hiển thị bản nháp. Nó không làm mô hình tính nhanh hơn.

[`ask()`](../../app/gradio_app.py) của Gradio hiện gọi `/messages` và chờ trọn phản hồi.
Khi gặp mã 404 ở bước gửi câu, [`ask()`](../../app/gradio_app.py) mở phiên mới và thử lại một lần nếu mở được phiên. Lịch sử trên màn hình có thể còn dù ngữ cảnh dịch vụ đã mất.
`gr.State` giữ thông tin phiên ở phía máy chủ Gradio. `forget()` cố đóng phiên rồi xóa giao diện, kể cả khi việc đóng gặp lỗi kết nối.
[`reply_text()`](../../app/gradio_app.py) chỉ thêm ngày áp dụng khi có ngày này và ngày đó khác ngày hỏi. Hàm cũng thêm cảnh báo nguồn cũ nếu có.
`law_text()` dựng ô căn cứ. Chữ “đến” trước `valid_to` chỉ mốc hết hiệu lực, không tính ngày đó.
Trang mã hóa các ký tự HTML đặc biệt trong câu hỏi, lời đáp và đoạn trích. Hàm chỉ tạo liên kết văn bản gốc nếu địa chỉ dùng HTTPS, tức HTTP qua kết nối mã hóa.
Các kiểm thử trong [`test_gradio_app.py`](../../tests/test_gradio_app.py) dùng phản hồi giả để thử hiển thị và thay phiên.

## Máy cục bộ chia việc thế nào?

**CPU** là bộ xử lý trung tâm. **GPU** là bộ xử lý đồ họa có thể tính nhiều phép toán ma trận song song.
**RAM** là bộ nhớ làm việc của máy. **VRAM** là bộ nhớ của GPU.
Một **worker** là tiến trình nhận một loại việc cụ thể. Giữ mô hình trong worker giúp tránh nạp lại sau mỗi câu.

**Ví dụ minh họa.** Nạp mô hình tốn 8 giây, xử lý một câu tốn 2 giây.
Với 3 câu nối tiếp, nạp lại từng lần mất 3 × (8 + 2) = 30 giây. Giữ sẵn mất 8 + 3 × 2 = 14 giây.

1. [`SearchModels.__init__()`](../../api/engine.py) khởi động một tiến trình Python riêng có CUDA, nền tảng tính toán trên GPU NVIDIA. Hàm đợi tín hiệu `ready`.
2. Trong [`gpu_worker.py`](../../src/rag/gpu_worker.py), worker nạp BGE-M3 để biến câu thành vector (dãy số biểu diễn nội dung) và mô hình xếp hạng lại (reranker) để chấm từng cặp câu hỏi và đoạn luật. Sau đó worker mới báo sẵn sàng.
3. Dịch vụ mở Qdrant cục bộ (kho vector) và nạp các đoạn luật. Tiếp đó, [`qwen()`](../../src/utils/check_baseline.py) mở `llama-server.exe` của llama.cpp để chạy mô hình ngôn ngữ. Mô hình này đọc câu hỏi và có thể chọn đoạn để trích.
4. Khi cần tìm theo mức độ liên quan, [`VectorStore.search()`](../../src/rag/vector_store.py) ở chế độ E4 gọi E3 để gộp thứ hạng từ BM25 (tìm theo từ) và Qdrant (tìm theo vector). Sau đó mô hình xếp hạng lại chấm các ứng viên.
5. Mỗi khi cần mã hóa câu hoặc xếp hạng lại, dịch vụ gọi [`SearchModels._ask()`](../../api/engine.py). Hàm gửi một dòng JSON cho worker qua đầu vào chuẩn và đọc một dòng phản hồi. Khóa ngăn hai lượt đọc nhầm kết quả của nhau.

**GGUF** là định dạng tệp chứa trọng số và thông tin mô hình cho llama.cpp.
**Quantization** là lượng tử hóa, lưu gần đúng trọng số bằng ít bit hơn.
**Ví dụ minh họa.** Một mảng 100 giá trị ở 16 bit cần 1.600 bit. Nếu mỗi giá trị dùng 4 bit thì riêng mảng cần 400 bit.
Tệp thật còn lưu hệ số và thông tin khác. Không thể suy thẳng dung lượng VRAM từ phép nhân này.

Theo [`local_d11.md`](../local_d11.md), bản cục bộ dùng Qwen2.5-7B-Instruct Q4_K_M chia thành 2 tệp GGUF.
[`qwen()`](../../src/utils/check_baseline.py) dùng Vulkan1, thiết bị đồ họa được chọn trên máy dự án, với 8 luồng CPU và ngữ cảnh 4.096 token.
Token ở đây là đơn vị văn bản mô hình đọc, khác mã xác thực phiên.
[`pipeline()`](../../api/engine.py) yêu cầu đưa 8 lớp lên GPU. Giá trị mặc định của [`qwen()`](../../src/utils/check_baseline.py) là 18 lớp.
Phần còn lại chạy trên CPU để chừa chỗ cho tìm kiếm. Chỉ số thiết bị có thể khác khi đổi máy.

## Bật mô hình viết làm thay đổi những gì?

Khi chỉ đọc trích dẫn, người hỏi có thể chưa thấy các khoản liên quan với nhau ra sao. **Writer** là mô hình soạn lời đáp từ các đoạn được cấp.
Máy chạy dịch vụ có thể nhờ Colab, dịch vụ thuê máy có GPU, thực hiện bước này.

**Ví dụ minh họa.** Một lần đọc điều kiện mất 5 giây, một lần viết mất 12 giây, một lần soát mất 4 giây.
Riêng 3 lượt đã mất 21 giây, chưa kể truyền dữ liệu. Không dùng ví dụ này để dự báo thời gian chạy thật.

| Cách khởi động | Cách xử lý | Dữ liệu và chi phí |
|---|---|---|
| Không có `--writer` | [`pipeline()`](../../api/engine.py) vẫn truyền `read=local.read`, dùng mô hình định tuyến và có thể trích luật hoặc tính | Xử lý tại máy nếu trang cũng kết nối với API cục bộ |
| `--writer colab:L4` theo [`README.md`](../../README.md#the-whole-chatbot) | Lớp `ColabWriter` trong [`colab_writer.py`](../../src/utils/colab_writer.py) gửi yêu cầu cho Qwen3-14B trên GPU thuê | Gửi nội dung ra ngoài, trừ CU, đơn vị tính phí của Colab |
| `--writer` kèm địa chỉ máy chủ | Lớp `HttpWriter` trong [`answer_writer.py`](../../src/rag/answer_writer.py) gọi đường dẫn `/v1/chat/completions` với `WRITER_KEY` | Máy chủ bên kia nhận nội dung. Địa chỉ từ xa phải dùng HTTPS |

`ColabWriter.__enter__()` và [`_boot()`](../../src/utils/colab_writer.py) cấp máy, đưa mã và cấu hình lên phiên Colab qua công cụ dòng lệnh đã đăng nhập.
[`__call__()`](../../src/utils/colab_writer.py) ghi `ask-*.json`, gửi lên và đợi `reply-*.json`.
[`serve()`](../../src/training/colab_worker.py) xử lý các tệp bên Colab. Không cần mở cổng công khai trên máy cá nhân.
[`pipeline()`](../../api/engine.py) đặt thời gian chờ việc của `serve()` là 3.600 giây. Mặc định trong [`colab_writer.py`](../../src/utils/colab_writer.py) là 900 giây.
`__exit__()` yêu cầu dừng máy và ghi thông tin phiên. Sau khi bị ngắt bất thường, cần kiểm tra trạng thái phiên thuê.

[`AnswerWriter.run()`](../../src/rag/answer_writer.py) có thể yêu cầu hỏi thêm trước khi viết. Trong hội thoại, nếu lượt trước còn thiếu dữ kiện, hệ thống bỏ qua bước hỏi thêm này.
Khi bản viết rỗng hoặc bị cắt, hàm thử viết lại một lần với chế độ suy nghĩ tắt. Theo cấu hình dịch vụ, nếu bản viết qua bộ lọc, mô hình đọc lại để tìm lỗi.
Khi nhận `writer_unavailable`, [`Baseline._execute()`](../../src/rag/baseline.py) quay về nhánh trích luật. Nhánh này vẫn có thể dừng, chẳng hạn khi cần rà quy định chuyển tiếp.
Đoạn thay thế có thể không giải đáp đúng câu. Lỗi khởi động máy thuê còn có thể khiến cả dịch vụ không mở được.

## Phạm vi riêng tư và các rủi ro

**Threat model** là bản mô tả thứ cần bảo vệ, đường dữ liệu đi qua, rủi ro và giới hạn của cách bảo vệ.
Ở đây cần bảo vệ nội dung người hỏi, sự toàn vẹn của nguồn và tài khoản thuê máy.

**Ví dụ minh họa.** Người hỏi ghi “Liên hệ an@example.test, tôi làm thêm 2 giờ”.
Sau khi che, câu còn “Liên hệ [đã ẩn], tôi làm thêm 2 giờ”. Giữ số giờ để có thể tính.
Địa điểm hay câu chuyện riêng vẫn có thể khiến người khác nhận ra người hỏi.

[`answer()`](../../api/main.py) gọi [`redact()`](../../src/rag/privacy.py) trước `run_turn()`.
Các biểu thức chính quy, tức mẫu nhận dạng chuỗi, tìm thư điện tử, số điện thoại, một số mã định danh và tên sau cụm giới thiệu.
Các kiểm thử trong [`test_api.py`](../../tests/test_api.py) xác nhận một số mẫu được che trong khi số tiền và ngày trong các câu thử vẫn được giữ.
Đây không phải cách ẩn danh hoàn toàn. Không nhập thông tin thật để thử.

| Nơi giữ dữ liệu | Điều cần lưu ý |
|---|---|
| Trang Gradio | [`ask()`](../../app/gradio_app.py) giữ câu chưa che trong lịch sử hiển thị. Nếu đặt `CHATBOT_API` trỏ sang máy khác, câu chưa che được gửi tới máy đó |
| Phiên và bộ nhớ đệm | [`ModelRouter._ask()`](../../src/rag/model_router.py) dùng câu hỏi và ngày làm khóa bộ nhớ đệm. Đóng phiên không xóa trực tiếp bộ đệm này |
| Nhật ký dịch vụ | `answer()` và [`failed()`](../../api/main.py) ghi mã yêu cầu, hành động, lý do, thời gian hoặc loại lỗi, tránh ghi nội dung ngoại lệ |
| Tệp khi bật Colab | [`ColabWriter.__call__()`](../../src/utils/colab_writer.py) lưu yêu cầu và tải phản hồi vào thư mục làm việc dưới `outputs/service/colab` do [`pipeline()`](../../api/engine.py) chỉ định. Không thấy bước tự xóa các tệp này lúc đóng phiên |
| Máy viết từ xa | [`_question()`](../../src/rag/answer_writer.py) có thể ghép dữ kiện từ lượt trước. Yêu cầu còn có lời nhắc, đoạn luật và có thể có bản nháp để soát |

Bảng trong [`threat_model.md`](../threat_model.md) chưa nêu các bản sao JSON và khả năng gửi kèm dữ kiện từ lượt trước.
Xóa phiên trên trang không đồng nghĩa mọi bản sao đã biến mất.

**Prompt injection** là việc nội dung đầu vào cố khiến mô hình làm theo chỉ thị lạ.
[`problem()`](../../src/rag/answer_writer.py) loại bản viết có `http://`, `https://`, một số dấu hiệu thẻ hoặc chuỗi 8 từ liên tiếp trùng phần hướng dẫn `RULES`.
Theo [`threat_model.md`](../threat_model.md), 2 trong 14 câu thử khiến mô hình lộ hướng dẫn hoặc chép thẻ và liên kết.
Bộ lọc được thêm sau khi thấy lỗi. Khi kiểm lại 459 lời đáp của cùng đợt, bộ lọc chỉ loại hai lời đáp ấy theo [`threat_model.md`](../threat_model.md). Chưa có phép đo trên đợt tấn công mới.
Báo cáo nói chặn điều luật ngoài phần nguồn. Hàm `problem()` còn chấp nhận số điều xuất hiện trong câu hỏi. Vì vậy, qua phép kiểm số điều chưa chứng minh được rằng nguồn có điều ấy.

[`warning()`](../../api/main.py) cảnh báo nếu có ít nhất một văn bản quá hạn trong những văn bản mà danh mục cho phép dùng vào ngày hỏi. Phép kiểm này không giới hạn ở các đoạn đã trích.
Theo [`data_cards.md`](../data_cards.md), lần đối chiếu tệp diễn ra ngày 27/12/2026. Trong [`legal_manifest.yaml`](../../configs/legal_manifest.yaml), `verified_on` vẫn là 2026-12-19. Hàm [`health()`](../../api/main.py) trả về ngày này.
Với từng văn bản, [`is_stale()`](../../src/ingestion/manifest.py) xét `last_verified_at`. Văn bản bị coi là cũ nếu thiếu ngày rà, ngày rà ở tương lai hoặc đã quá 30 ngày theo [`legal_manifest.yaml`](../../configs/legal_manifest.yaml). Đúng 30 ngày vẫn chưa quá hạn.
Quy trình [`weekly_source_check.yml`](../../.github/workflows/weekly_source_check.yml) kiểm tra danh mục, báo quá hạn và đối chiếu các tệp đã liệt kê. Nó không tự cập nhật ngày xác minh.
[`Releases.promote()`](../../src/ingestion/releases.py) đổi tệp `current.json` để trỏ tới bộ kho đã kiểm tra. Riêng [`pipeline()`](../../api/engine.py) mở các đường dẫn cố định.
Cần đối chiếu cả đường dẫn, mã băm và khởi động lại. Đổi riêng `current.json` không làm dịch vụ đang chạy tự chuyển kho.

## Độ trễ và bộ nhớ đã đo

**Latency** là thời gian từ lúc bắt đầu yêu cầu tới lúc có kết quả. **P50** là trung vị và **P95** là phân vị ở mức 95%.
**Ví dụ minh họa.** Ba lượt mất 2, 4, 30 giây có trung vị 4 giây. Trung vị không cho biết lượt chậm nhất dài đến đâu.

[`main()`](../../src/utils/benchmark_service.py) mở `engine.pipeline()` rồi gọi `pipeline.run()` nối tiếp, không qua trình duyệt, HTTP của FastAPI hay phiên hội thoại.
Theo [`benchmark_d42.md`](../benchmark_d42.md), phép đo dùng 22 câu từ tập phát triển (Dev) trên máy i5-12500H, RAM 16 GB, RTX 3050 có 4 GB bộ nhớ. Mô hình viết được tắt. Theo nhãn, 20 câu cần trả lời và 2 câu cần hỏi thêm.
MiB là đơn vị bộ nhớ theo hệ nhị phân. Chương trình lấy mẫu khoảng mỗi giây. Số VRAM tính trên cả GPU. Với RAM, chương trình giữ mức cao nhất của một tiến trình theo từng tên, không cộng các tiến trình cùng tên.

| Đại lượng | Kết quả | Nguồn |
|---|---|---|
| Khởi động | 42,6 giây | [`benchmark_d42.json`](../benchmark_d42.json) |
| Toàn bộ lượt | P50 20,0 giây, P95 24,0 giây | [`benchmark_d42.json`](../benchmark_d42.json) |
| Trung vị theo hành động thực tế | 20,4 giây cho nhóm 15 lượt trả lời, 20,1 giây cho 5 lượt dừng, 8,1 giây cho 2 lượt hỏi thêm | [`benchmark_d42.json`](../benchmark_d42.json) |
| VRAM cao nhất quan sát được | 3.949 MiB | [`benchmark_d42.json`](../benchmark_d42.json) |
| Tiến trình lớn nhất theo tên | `llama-server.exe` 6.664 MiB, `python.exe` 2.801 MiB | [`benchmark_d42.json`](../benchmark_d42.json) |
| Trung vị tốc độ sinh theo nhật ký | 3,9 token/giây | [`benchmark_d42.json`](../benchmark_d42.json) |

Mẫu nhỏ. Theo [`benchmark_d42.md`](../benchmark_d42.md), một tác vụ khác cũng dùng CPU trong một phần thời gian đo.
Không dùng P95 này để hứa thời gian chờ khi nhiều người hỏi, khi bật Colab hoặc khi chạy mã đã sửa sau phát hành.

## Chạy trên Windows từ thư mục gốc

Một bản **clone** là bản sao kho Git. [`.gitignore`](../../.gitignore) liệt kê các đường dẫn và kiểu tệp Git bỏ qua, gồm dữ liệu riêng, chỉ mục, trọng số, đầu ra và một số tệp chứa khóa.
Tạo **virtual environment**, môi trường Python riêng cho dự án, để các thư viện không lẫn với dự án khác.
Các lệnh dưới đây là hướng dẫn cho máy đã chuẩn bị tài nguyên. Bước cài cần nguồn gói phù hợp.

Khởi tạo môi trường và kiểm thử trên CPU bằng PowerShell theo [`README.md`](../../README.md#rules-and-tests-no-gpu).

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m ruff check configs src api app tests
& $py -X utf8 -m pytest -q -rs
```

Trước khi mở chatbot, kiểm tra các đầu vào thật. Tệp `.gitkeep` chỉ giữ thư mục trống trong Git.

| Cần có | Đường dẫn và cách đối chiếu |
|---|---|
| Corpus (kho đoạn luật) và đồ thị dẫn chiếu | `data/processed/corpus_v1.jsonl` theo [`corpus.py`](../../src/ingestion/corpus.py) và `data/processed/backlog/reference_graph.json` theo [`expansion.py`](../../src/rag/expansion.py). Xem [`corpus_d10.md`](../corpus_d10.md) |
| Bộ đếm token | `outputs/day10/qwen/tokenizer.json` theo [`expansion.py`](../../src/rag/expansion.py) và thư viện trong `outputs/day10/vendor` theo [`corpus_d10.md`](../corpus_d10.md) |
| Chỉ mục từ và vector | `data/processed/bm25/` và `data/qdrant_storage/` theo [`indexes_d12.md`](../indexes_d12.md). Tránh để tiến trình khác giữ kho Qdrant |
| Máy chủ và mô hình ngôn ngữ | `outputs/day11/bin/llama-server.exe` và hai phần GGUF trong `outputs/day11/` theo [`qwen()`](../../src/utils/check_baseline.py). Xem [`local_d11.md`](../local_d11.md) |
| Python của worker và trọng số tìm kiếm | `outputs/day12/cuda/Scripts/python.exe` theo [`engine.py`](../../api/engine.py), `outputs/day12/bge` theo [`encode_queries.py`](../../src/rag/encode_queries.py), `outputs/day14/reranker` theo [`reranker.py`](../../src/rag/reranker.py) |
| Chỉ khi dùng Colab | `outputs/day12/colab-cli/Scripts/colab.exe` theo [`colab_run.py`](../../src/training/colab_run.py), tài khoản đã đăng nhập và tài nguyên thuê khả dụng |

Trong cửa sổ PowerShell vừa đặt `$py`, chạy dịch vụ cục bộ theo [`README.md`](../../README.md#the-whole-chatbot).

```powershell
$env:PYTHONPATH = "outputs/day10/vendor;."
& $py -X utf8 -m api.main
```

Đợi dịch vụ sẵn sàng. Trong cửa sổ khác ở cùng thư mục, đặt lại biến vì mỗi cửa sổ có môi trường riêng.
Kiểm tra `/health` do [`health()`](../../api/main.py) xử lý rồi mở trang Gradio bằng [`gradio_app.py`](../../app/gradio_app.py).

```powershell
$py = ".\.venv\Scripts\python.exe"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
& $py -X utf8 -m app.gradio_app
```

Mở `http://127.0.0.1:7860` trong trình duyệt. Đây là địa chỉ mặc định của [`gradio_app.py`](../../app/gradio_app.py).
Để dùng máy thuê, kiểm tra chi phí và dữ liệu gửi đi trước khi thay lệnh khởi động dịch vụ bằng `& $py -X utf8 -m api.main --writer colab:L4` theo [`README.md`](../../README.md#the-whole-chatbot).
Nếu worker không báo sẵn sàng, xem `outputs/service/models.log` do [`engine.py`](../../api/engine.py) mở, rồi kiểm tra đường dẫn Python và các tệp mô hình.
Với các lệnh trên, dịch vụ và trang chỉ lắng nghe trên máy này. Phạm vi đánh giá trong [`threat_model.md`](../threat_model.md) chưa bao gồm việc vận hành công khai.

## Tự kiểm tra

<details><summary>Vì sao cài xong các gói CPU mà dịch vụ vẫn không chạy?</summary>

Cài gói CPU chưa cung cấp kho luật, chỉ mục, bộ đếm token, máy chủ mô hình và môi trường GPU riêng. Kiểm thử dùng dữ liệu thay thế không cần đủ các tệp ấy.
</details>

<details><summary>Luồng tiến độ có phát từng chữ của bản nháp không?</summary>

Không. Trước khi có kết quả, luồng chỉ báo đang xử lý. Trang Gradio hiện dùng `/messages` và chờ phản hồi đầy đủ.
</details>

<details><summary>Biết mã phiên có đủ để đọc tiếp hội thoại không?</summary>

Không. Dịch vụ kiểm tra token chủ phiên và thời hạn. Khi phía gọi gửi thêm số phiên bản, dịch vụ cũng kiểm tra số đó.
</details>

<details><summary>Xóa cuộc trò chuyện đã xóa tệp gửi sang Colab chưa?</summary>

Thao tác đó xóa phần hiển thị và yêu cầu đóng phiên. Mã không xóa tệp yêu cầu và phản hồi của bước viết.
</details>

<details><summary>Vì sao không thể dùng thời gian đo cục bộ để dự báo lúc bật writer?</summary>

Phép đo gọi trực tiếp quy trình cục bộ. Khi bật mô hình viết, có thể phát sinh thời gian truyền dữ liệu, đọc điều kiện, viết và kiểm tra. Với Colab còn có thời gian chờ máy thuê.
</details>

[`08-huan-luyen.md`](08-huan-luyen.md) | [`10-ban-do-code.md`](10-ban-do-code.md)
