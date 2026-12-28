# Hệ thống và vận hành trên Windows

Bạn sẽ lần được một câu hỏi từ trang trò chuyện đến các tiến trình chạy mô hình và trở lại màn hình.
Bạn sẽ biết dữ liệu nào rời máy, dữ liệu nào còn trên đĩa và nguyên nhân phải chờ.
Bạn cũng có thể kiểm tra một bản tải từ Git để biết phần nào chạy được ngay khi có môi trường Python phù hợp.

## Một câu hỏi đi qua những chương trình nào?

Nếu mỗi cửa sổ trò chuyện tự nạp mô hình và kho luật, các cửa sổ sẽ tranh nhau bộ nhớ.
Dự án tách giao diện khỏi dịch vụ xử lý. Giao diện hỏi, dịch vụ giữ tài nguyên và trả kết quả.

- **Gradio** là thư viện Python dựng giao diện web. Trình duyệt hiển thị trang, mã Python của Gradio gửi yêu cầu.
- **API** là giao diện để các chương trình gọi nhau. **FastAPI** là thư viện Python dựng API cho dự án.
- **HTTP** là giao thức gửi yêu cầu và nhận phản hồi. **Route** là cặp phương thức và đường dẫn mà máy chủ xử lý.
- **Pipeline** là chuỗi bước xử lý câu hỏi, từ chọn hành động đến kiểm tra và trả lời.

**Ví dụ minh họa.** Hai cửa sổ cùng gửi câu hỏi. Dịch vụ có thể nhận cả 2 yêu cầu nhưng chỉ cho 1 lượt chạy mô hình tại một thời điểm.
Cửa sổ còn lại đợi, không cần tự nạp một bản mô hình khác.

[`build()` và `ask()`](../../app/gradio_app.py) nhận văn bản rồi gọi dịch vụ.
[`create_app()`](../../api/main.py) dựng ứng dụng. Hàm con `lifespan()` mở [`pipeline()`](../../api/engine.py) lúc khởi động.
[`Baseline.run_turn()`](../../src/rag/baseline.py) xử lý từng lượt, còn `Response.user_reply` chọn lời hiển thị.
Khi đóng dịch vụ, `ExitStack` trong `pipeline()` lần lượt đóng các tài nguyên đã mở.
Dùng chung giúp giảm việc nạp lại. Đổi lại, một yêu cầu chậm có thể làm các yêu cầu khác chờ.

## Hợp đồng giữa trang và dịch vụ

Một **session** là phiên trò chuyện giữ các dữ kiện liên quan giữa các lượt.
**JSON** là cách biểu diễn dữ liệu bằng các trường có tên, danh sách và giá trị.
Mỗi yêu cầu có thể mang **header**, trường thông tin đi kèm như mã xác thực, và **body**, phần nội dung.

**Ví dụ minh họa.** Một cuộc trò chuyện gồm 2 câu có thể cần 4 yêu cầu.
Trang mở phiên, gửi câu đầu, gửi câu bổ sung rồi đóng phiên. Hai câu dùng cùng mã phiên.

| Route nghiệp vụ | Hàm trong [`create_app()`](../../api/main.py) | Đọc phản hồi thế nào |
|---|---|---|
| `GET /health` | `health()` | Xem trạng thái, ngày kiểm tra nguồn, cảnh báo và cờ bật bước viết |
| `POST /sessions` | `open_session()` | Nhận `session`, `token` và thời hạn `expires_in` |
| `POST /sessions/{key}/messages` | `message()` | Nhận một đối tượng `Answer` hoàn chỉnh |
| `POST /sessions/{key}/stream` | `stream()` | Nhận tiến độ rồi kết quả hoặc lỗi |
| `DELETE /sessions/{key}` | `close_session()` | Đóng phiên đúng chủ, thành công thì không có nội dung trả về |

`{key}` là chỗ thay bằng giá trị `session` đã nhận. **Bearer token** là chuỗi bí mật mà bên gọi phải xuất trình để dùng phiên.
[`owner()`](../../api/main.py) đọc `Authorization: Bearer …`. Biết riêng đường dẫn phiên chưa đủ.
Nếu đặt biến môi trường `ACCESS_KEY`, khi mở phiên phải gửi `X-Access-Key` tương ứng.
Khóa mở phiên và token của từng phiên có hai mục đích riêng. [`connect()`](../../app/gradio_app.py) đọc khóa mở phiên từ môi trường của tiến trình giao diện.

[`Ask`](../../api/main.py) nhận `text`, tùy chọn `follow_up` để báo tiếp ý và `expected_revision` để kiểm tra phiên bản trạng thái.
Không được gửi trường tùy ý, chẳng hạn tự khai chủ phiên.
[`Answer` và `passages()`](../../api/main.py) cho biết các phần sau.

| Trường | Dùng để kiểm tra |
|---|---|
| `request_id`, `action`, `reply` | Lần gọi nào, hệ thống làm gì, hiển thị câu gì |
| `query_date`, `applicable_date` | Ngày hỏi do dịch vụ lấy theo giờ Việt Nam và ngày dùng để chọn luật |
| `written_by_ai` | Có câu trả lời được mô hình viết hay không. Cờ sai vẫn có thể đã dùng mô hình để định tuyến |
| `passages` | Nguyên văn, mã phiên bản, số văn bản, đường dẫn, hiệu lực và lần kiểm tra nguồn |
| `calculation` | Quy tắc, công thức, đầu vào, kết quả, đơn vị và cách làm tròn nếu có |
| `revision`, `missing_facts` | Phiên bản mới của trạng thái và dữ kiện còn thiếu |
| `stale_warning`, `disclaimer` | Cảnh báo nguồn cũ và giới hạn của bản nghiên cứu |

Hàm `passages()` loại trùng theo mã đoạn. Một phiên bản điều khoản gồm nhiều đoạn có thể hiện nhiều lần.
Khi `response.answer` rỗng, danh sách nguồn trả về rỗng, kể cả nếu trước đó mô hình đã đọc luật để hỏi thêm.
`/health` báo trạng thái ứng dụng và cấu hình bước viết. Nó không chạy thử một câu hỏi qua mọi mô hình.

## Vì sao phiên có cả chủ, thời hạn và số phiên bản?

Một câu như “tôi làm ở đây từ tháng trước” cần đúng bối cảnh. Ghép nhầm phiên có thể làm lộ dữ kiện và đổi câu trả lời.
[`ConversationState`](../../src/rag/conversation.py) giữ ý định, dữ kiện có kiểu, ngày áp dụng, điều còn thiếu và loại phép tính.

**Ví dụ minh họa.** Hai cửa sổ cùng đọc trạng thái số 3. Cửa sổ A cập nhật xong lên 4.
B vẫn gửi `expected_revision=3`. Dịch vụ từ chối lượt cũ để B khỏi ghi đè câu của A.

[`Conversations.open()`, `turn()` và `finish()`](../../src/rag/conversation.py) ràng buộc chủ phiên, kiểm tra trạng thái trước khi ghi và chặn kết quả về muộn.
Giới hạn mặc định là [512 phiên và 1.800 giây tính lại sau khi ghi lượt mới](../../src/rag/conversation.py).
**TTL** là thời gian sống trước khi hết hạn. Dữ liệu phiên nằm trong bộ nhớ tiến trình, khởi động lại sẽ mất.
Xóa một phiên cũng làm mất ngữ cảnh cho câu tiếp theo.
Trang hiện [chỉ gửi `text`](../../app/gradio_app.py), nên chưa tận dụng kiểm tra phiên bản tường minh như ví dụ trên.

### Nhận diện lỗi từ phản hồi

| Mã HTTP | Khi nào cần kiểm tra | Nguồn |
|---|---|---|
| 401 | Sai khóa mở phiên hoặc thiếu thông tin xác thực hợp lệ | [`open_session()`, `owner()`](../../api/main.py) |
| 404 | Phiên hết hạn, không tồn tại hoặc không thuộc token đó | [`answer()`, `close_session()`](../../api/main.py) |
| 409 | Trạng thái đã đổi khi xử lý lượt cũ | [`answer()`](../../api/main.py) |
| 413 | Khai kích thước không hợp lệ, quá 16.384 byte hoặc gửi body kiểu `chunked`, tức chia khối | [`small_requests()`](../../api/main.py) |
| 422 | Sai cấu trúc, câu trắng, quá 2.000 ký tự hoặc dữ liệu không hợp lệ | [`Ask` và kiểm thử](../../tests/test_api.py) |
| 429 | Vượt mức mặc định 10 yêu cầu trong cửa sổ 60 giây | [`Limits.take()`](../../api/main.py) |
| 503 | Hết chỗ cho phiên hoặc có quá nhiều lượt đang xử lý và chờ | [`answer()`](../../api/main.py) |
| 500 | Lỗi ngoài dự kiến. Xem loại lỗi trong nhật ký dịch vụ | [`failed()`](../../api/main.py) |

Giới hạn mở phiên tính theo địa chỉ máy gọi. Giới hạn hỏi tính theo token. Nhiều lượt từ trang có thể dùng chung địa chỉ.
[`WAITING = 5`](../../api/main.py) dễ đọc nhầm. Bộ đếm tăng trước khi lấy khóa và giảm sau xử lý.
Nó tính cả lượt đang chạy. [Bản phân tích rủi ro](../threat_model.md) mô tả 5 lượt chờ, rộng hơn điều kiện trong mã.
Mã chung cho sai chủ và phiên không có giúp hạn chế việc dò phiên. Người giữ được cả mã phiên và token vẫn có thể dùng phiên.

## Streaming báo điều gì?

**Streaming** là gửi phản hồi thành nhiều đợt. Đưa từng chữ ra ngay sẽ để lộ cả kết luận sau đó bị kiểm tra bác bỏ.
**SSE** (*Server-Sent Events*) cho phép máy chủ gửi các sự kiện liên tiếp trên cùng kết nối HTTP.

**Ví dụ minh họa.** Nếu xử lý mất 7 giây và cứ 3 giây báo tiến độ, có thể nhận `working` ở giây 0, 3, 6 rồi `answer` ở giây 7.
Đây là ví dụ về thứ tự. Thời điểm thực phụ thuộc lịch chạy.

[`stream()` và `events()`](../../api/main.py) tạo tác vụ xử lý, chờ từng đợt tối đa 3 giây và chỉ gửi nội dung sau khi tác vụ hoàn tất.
Khi tác vụ thất bại, chương trình nhận luồng phải đọc cả sự kiện `error` và trường `status` trong đó.
[Kiểm thử luồng](../../tests/test_api.py) kiểm tra rằng các sự kiện trước kết quả không chứa đoạn luật.
Cách này tránh hiển thị bản nháp. Nó không làm mô hình tính nhanh hơn.

[`ask()`](../../app/gradio_app.py) của Gradio hiện gọi `/messages` và chờ trọn phản hồi.
Khi gặp [404, trang thay phiên và thử lại một lần](../../app/gradio_app.py). Lịch sử trên màn hình có thể còn dù ngữ cảnh dịch vụ đã mất.
`gr.State` giữ thông tin phiên ở phía máy chủ Gradio. `forget()` cố đóng phiên rồi xóa giao diện, kể cả khi việc đóng gặp lỗi kết nối.
[`reply_text()` và `law_text()`](../../app/gradio_app.py) hiển thị ngày áp dụng, cảnh báo và ô căn cứ riêng.
Trang đổi ký tự đặc biệt thành văn bản an toàn và chỉ dựng liên kết nguồn dùng HTTPS, tức HTTP qua kết nối mã hóa.
[Kiểm thử giao diện](../../tests/test_gradio_app.py) dùng phản hồi giả để thử hiển thị và thay phiên.

## Máy cục bộ chia việc thế nào?

**CPU** là bộ xử lý trung tâm. **GPU** là bộ xử lý đồ họa có thể tính nhiều phép toán ma trận song song.
**RAM** là bộ nhớ làm việc của máy. **VRAM** là bộ nhớ của GPU.
Một **worker** là tiến trình nhận một loại việc cụ thể. Giữ mô hình trong worker giúp tránh nạp lại sau mỗi câu.

**Ví dụ minh họa.** Nạp mô hình tốn 8 giây, xử lý một câu tốn 2 giây.
Với 3 câu nối tiếp, nạp lại từng lần mất 3 × (8 + 2) = 30 giây. Giữ sẵn mất 8 + 3 × 2 = 14 giây.

1. [`SearchModels.__init__()`](../../api/engine.py) gọi Python riêng có CUDA, nền tảng chạy tính toán trên GPU NVIDIA, rồi đợi tín hiệu `ready`.
2. [Khối `__main__` của worker](../../src/rag/gpu_worker.py) nạp BGE-M3 để biến câu thành vector, tức dãy số biểu diễn nghĩa, và reranker để xếp lại cặp câu và đoạn.
3. [`SearchModels._ask()`](../../api/engine.py) gửi từng dòng JSON qua đầu vào chuẩn, đọc một dòng trả lời. Khóa giữ cho hai lượt khỏi đọc nhầm kết quả.
4. [`VectorStore.search()`](../../src/rag/vector_store.py) kết hợp BM25, cách tìm theo từ, với Qdrant, kho tìm vector gần nhau. Dịch vụ mở kho cục bộ ngay khi bắt đầu.
5. [`qwen()`](../../src/utils/check_baseline.py) mở `llama-server.exe` của llama.cpp, phần mềm chạy mô hình ngôn ngữ trên máy. Mô hình đọc câu và có thể chọn đoạn để trích.

**GGUF** là định dạng tệp chứa trọng số và thông tin mô hình cho llama.cpp.
**Quantization** là lượng tử hóa, lưu gần đúng trọng số bằng ít bit hơn.
**Ví dụ minh họa.** Một mảng 100 giá trị ở 16 bit cần 1.600 bit. Nếu mỗi giá trị dùng 4 bit thì riêng mảng cần 400 bit.
Tệp thật còn lưu hệ số và thông tin khác. Không thể suy thẳng dung lượng VRAM từ phép nhân này.

[Bản cục bộ](../local_d11.md) dùng Qwen2.5-7B-Instruct Q4_K_M chia thành 2 tệp GGUF.
[`qwen()`](../../src/utils/check_baseline.py) dùng Vulkan1, thiết bị đồ họa được chọn trên máy dự án, với 8 luồng CPU và ngữ cảnh 4.096 token.
Token ở đây là đơn vị văn bản mô hình đọc, khác mã xác thực phiên.
[`pipeline()`](../../api/engine.py) truyền 8 lớp lên GPU thay cho [mặc định 18 lớp của `qwen()`](../../src/utils/check_baseline.py).
Phần còn lại chạy trên CPU để chừa chỗ cho tìm kiếm. Chỉ số thiết bị có thể khác khi đổi máy.

## Bật mô hình viết làm thay đổi những gì?

Trích nguyên văn có thể thiếu phần giải thích kết nối các khoản. **Writer** là mô hình soạn lời đáp từ các đoạn được cấp.
Máy chạy dịch vụ có thể nhờ Colab, dịch vụ thuê máy có GPU, thực hiện bước này.

**Ví dụ minh họa.** Một lần đọc điều kiện mất 5 giây, một lần viết mất 12 giây, một lần soát mất 4 giây.
Riêng 3 lượt đã mất 21 giây, chưa kể truyền dữ liệu. Không dùng ví dụ này để dự báo thời gian chạy thật.

| Cách khởi động | Cách xử lý | Dữ liệu và chi phí |
|---|---|---|
| Không có `--writer` | [`pipeline()`](../../api/engine.py) vẫn truyền `read=local.read`, dùng mô hình định tuyến và có thể trích luật hoặc tính | Xử lý câu hỏi tại máy |
| [`--writer colab:L4`](../../README.md#the-whole-chatbot) | [`ColabWriter`](../../src/utils/colab_writer.py) gửi việc cho Qwen3-14B trên GPU thuê | Gửi nội dung ra ngoài, trừ CU, đơn vị tính phí của Colab |
| `--writer` kèm địa chỉ máy chủ | [`HttpWriter`](../../src/rag/answer_writer.py) gọi đường dẫn `/v1/chat/completions` với `WRITER_KEY` | Máy chủ bên kia nhận nội dung. Địa chỉ từ xa phải dùng HTTPS |

[`ColabWriter.__enter__()` và `_boot()`](../../src/utils/colab_writer.py) cấp máy, đưa mã và cấu hình lên phiên đã đăng nhập.
[`__call__()`](../../src/utils/colab_writer.py) ghi `ask-*.json`, gửi lên và đợi `reply-*.json`.
[`serve()`](../../src/training/colab_worker.py) xử lý các tệp bên Colab. Không cần mở cổng công khai trên máy cá nhân.
[`pipeline()`](../../api/engine.py) đặt ngưỡng rỗi 3.600 giây, khác [mặc định 900 giây của lớp](../../src/utils/colab_writer.py).
`__exit__()` yêu cầu dừng máy và ghi thông tin phiên. Sau khi bị ngắt bất thường, cần kiểm tra trạng thái phiên thuê.

[`AnswerWriter.run()`](../../src/rag/answer_writer.py) có thể hỏi thêm trước khi viết và đọc lại sau khi viết.
Khi đầu ra rỗng hoặc bị cắt, mã thử viết lại với chế độ suy nghĩ tắt.
Nếu lỗi gọi được xử lý thành `writer_unavailable`, [`Baseline._execute()`](../../src/rag/baseline.py) thử chọn đoạn trích.
Đoạn thay thế có thể không giải đáp đúng câu. Lỗi khởi động máy thuê còn có thể khiến cả dịch vụ không mở được.

## Phạm vi riêng tư và các rủi ro

**Threat model** là bản mô tả thứ cần bảo vệ, đường dữ liệu đi qua, rủi ro và giới hạn của cách bảo vệ.
Ở đây cần bảo vệ nội dung người hỏi, sự toàn vẹn của nguồn và tài khoản thuê máy.

**Ví dụ minh họa.** Người hỏi ghi “Liên hệ an@example.test, tôi làm thêm 2 giờ”.
Sau khi che, còn “Liên hệ [đã ẩn], tôi làm thêm 2 giờ”. Giữ số giờ để có thể tính.
Địa điểm hay câu chuyện riêng vẫn có thể khiến người khác nhận ra người hỏi.

[`answer()`](../../api/main.py) gọi [`redact()`](../../src/rag/privacy.py) trước `run_turn()`.
Các biểu thức chính quy, tức mẫu nhận dạng chuỗi, tìm thư điện tử, số điện thoại, một số mã định danh và tên sau cụm giới thiệu.
[Kiểm thử riêng tư](../../tests/test_api.py) xác nhận vài mẫu được che và số liệu cần dùng được giữ.
Đây không phải cách ẩn danh hoàn toàn. Không nhập thông tin thật để thử.

| Nơi giữ dữ liệu | Điều cần lưu ý |
|---|---|
| Trang Gradio | [`ask()`](../../app/gradio_app.py) thêm câu gốc vào lịch sử hiển thị trước khi API che thông tin |
| Phiên và bộ nhớ đệm | [`ModelRouter._ask()`](../../src/rag/model_router.py) dùng câu hỏi và ngày làm khóa bộ nhớ đệm. Đóng phiên không xóa trực tiếp bộ đệm này |
| Nhật ký dịch vụ | [`answer()` và `failed()`](../../api/main.py) ghi mã yêu cầu, hành động, lý do, thời gian hoặc loại lỗi, tránh ghi nội dung ngoại lệ |
| Tệp khi bật Colab | [`ColabWriter.__call__()`](../../src/utils/colab_writer.py) lưu yêu cầu và tải phản hồi vào thư mục làm việc dưới [`outputs/service/colab`](../../api/engine.py). Không thấy bước tự xóa các tệp này lúc đóng phiên |
| Máy viết từ xa | [`_question()`](../../src/rag/answer_writer.py) có thể ghép dữ kiện từ lượt trước. Yêu cầu còn có lời nhắc, đoạn luật và có thể có bản nháp để soát |

[Bảng đường đi dữ liệu](../threat_model.md) chưa nêu các bản sao JSON và khả năng gửi kèm dữ kiện từ lượt trước.
Xóa phiên trên trang không đồng nghĩa mọi bản sao đã biến mất.

**Prompt injection** là việc nội dung đầu vào cố khiến mô hình làm theo chỉ thị lạ.
[`problem()`](../../src/rag/answer_writer.py) chặn liên kết, dấu hiệu thẻ và chuỗi lặp lại hướng dẫn.
[Báo cáo rủi ro](../threat_model.md) ghi 2/14 câu thử đã khiến mô hình lộ hướng dẫn hoặc chép thẻ và liên kết.
Bộ lọc được thêm sau khi thấy lỗi. [Kiểm lại trên 459 câu đã viết](../threat_model.md) chỉ loại đúng hai câu ấy. Chưa có phép đo trên đợt tấn công mới.
Báo cáo nói chặn điều luật ngoài phần nguồn. Mã `problem()` so cả số điều xuất hiện trong câu hỏi. Một số điều do người dùng nêu có thể qua riêng phép kiểm này.

[`warning()`](../../api/main.py) xét các văn bản hiệu lực vào ngày hỏi.
[Hồ sơ dữ liệu](../data_cards.md) ghi lần so tệp ngày 27/12/2026. [Danh mục nguồn](../../configs/legal_manifest.yaml) vẫn đặt `verified_on` là 2026-12-19. Đây là ngày [`health()`](../../api/main.py) trả về, vì lần so tệp không tự gia hạn xác minh.
[`is_stale()`](../../src/ingestion/manifest.py) coi nguồn quá hạn nếu thiếu ngày rà, ngày rà ở tương lai hoặc thời gian đã qua vượt [30 ngày](../../configs/legal_manifest.yaml).
[Quy trình kiểm tra hằng tuần](../../.github/workflows/weekly_source_check.yml) chỉ báo thay đổi trong danh sách nguồn.
[`Releases.promote()`](../../src/ingestion/releases.py) đổi đồng thời các kho đã kiểm tra, nhưng [`pipeline()`](../../api/engine.py) mở đường dẫn cố định.
Cần đối chiếu cả đường dẫn, mã băm và khởi động lại. Đổi riêng `current.json` không làm dịch vụ đang chạy tự chuyển kho.

## Độ trễ và bộ nhớ đã đo

**Latency** là thời gian từ lúc bắt đầu yêu cầu tới lúc có kết quả. **P50** là trung vị và **P95** là phân vị ở mức 95%.
**Ví dụ minh họa.** Ba lượt mất 2, 4, 30 giây có trung vị 4 giây. Trung vị không cho biết lượt chậm nhất dài đến đâu.

[`main()`](../../src/utils/benchmark_service.py) mở `engine.pipeline()` rồi gọi `pipeline.run()` nối tiếp, không qua trình duyệt, HTTP của FastAPI hay phiên hội thoại.
Phép đo dùng [22 câu Dev trên i5-12500H, RAM 16 GB, RTX 3050 bộ nhớ 4 GB](../benchmark_d42.md), không bật mô hình viết.
MiB là đơn vị bộ nhớ theo hệ nhị phân.

| Đại lượng | Kết quả | Nguồn |
|---|---|---|
| Khởi động | 42,6 giây | [Số liệu gốc](../benchmark_d42.json) |
| Toàn bộ lượt | P50 20,0 giây, P95 24,0 giây | [Số liệu gốc](../benchmark_d42.json) |
| Trung vị theo hành động thực tế | 15 trả lời mất 20,4 giây, 5 từ chối mất 20,1 giây, 2 hỏi thêm mất 8,1 giây | [Số liệu gốc](../benchmark_d42.json) |
| VRAM cao nhất | 3.949 MiB | [Số liệu gốc](../benchmark_d42.json) |
| Tiến trình lớn nhất theo tên | `llama-server.exe` 6.664 MiB, `python.exe` 2.801 MiB | [Số liệu gốc](../benchmark_d42.json) |
| Tốc độ sinh | 3,9 token/giây | [Số liệu gốc](../benchmark_d42.json) |

Mẫu nhỏ và có việc khác dùng CPU trong lúc đo theo [ghi chú thực nghiệm](../benchmark_d42.md).
Không dùng P95 này để hứa thời gian chờ khi nhiều người hỏi, khi bật Colab hoặc khi chạy mã đã sửa sau phát hành.

## Chạy trên Windows từ thư mục gốc

Một bản **clone** là bản sao kho Git. [`.gitignore`](../../.gitignore) loại dữ liệu riêng, chỉ mục, trọng số, đầu ra và khóa truy cập.
Tạo **virtual environment**, môi trường Python riêng cho dự án, để các thư viện không lẫn với dự án khác.
Các lệnh dưới đây là hướng dẫn cho máy đã chuẩn bị tài nguyên. Bước cài cần nguồn gói phù hợp.

Dùng PowerShell để [khởi tạo và kiểm thử trên CPU](../../README.md#rules-and-tests-no-gpu).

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
| Corpus, tức kho đoạn luật, và đồ thị dẫn chiếu | [`data/processed/corpus_v1.jsonl`](../../src/ingestion/corpus.py) và [`data/processed/backlog/reference_graph.json`](../../src/rag/expansion.py). Đọc [biên bản tạo kho](../corpus_d10.md) |
| Bộ đếm token | [`outputs/day10/qwen/tokenizer.json`](../../src/rag/expansion.py) và thư viện phù hợp trong [`outputs/day10/vendor`](../corpus_d10.md) |
| Chỉ mục từ và vector | [`data/processed/bm25/` và `data/qdrant_storage/`](../indexes_d12.md). Tránh để tiến trình khác giữ kho Qdrant |
| Máy chủ và mô hình ngôn ngữ | [`outputs/day11/bin/llama-server.exe` và các phần GGUF](../../src/utils/check_baseline.py), xem [cách chuẩn bị](../local_d11.md) |
| Python của worker và trọng số tìm kiếm | [`outputs/day12/cuda/Scripts/python.exe`](../../api/engine.py), [`outputs/day12/bge`](../../src/rag/encode_queries.py), [`outputs/day14/reranker`](../../src/rag/reranker.py) |
| Chỉ khi dùng Colab | [`outputs/day12/colab-cli/Scripts/colab.exe`](../../src/training/colab_run.py), tài khoản đã đăng nhập và tài nguyên thuê khả dụng |

Trong cửa sổ PowerShell vừa đặt `$py`, chạy [dịch vụ cục bộ](../../README.md#the-whole-chatbot).

```powershell
$env:PYTHONPATH = "outputs/day10/vendor;."
& $py -X utf8 -m api.main
```

Đợi dịch vụ sẵn sàng. Trong cửa sổ khác ở cùng thư mục, đặt lại biến vì mỗi cửa sổ có môi trường riêng.
Kiểm tra [`/health`](../../api/main.py) rồi mở [trang Gradio](../../app/gradio_app.py).

```powershell
$py = ".\.venv\Scripts\python.exe"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
& $py -X utf8 -m app.gradio_app
```

Mở [địa chỉ cục bộ `http://127.0.0.1:7860`](../../app/gradio_app.py) trong trình duyệt.
Để dùng máy thuê, thay lệnh khởi động dịch vụ bằng [`& $py -X utf8 -m api.main --writer colab:L4`](../../README.md#the-whole-chatbot) sau khi kiểm tra chi phí và dữ liệu gửi đi.
Nếu worker không báo sẵn sàng, xem [`outputs/service/models.log`](../../api/engine.py), đường dẫn Python và các tệp mô hình.
Dịch vụ và trang chỉ nghe trên máy này. [Bản đánh giá rủi ro](../threat_model.md) chưa bao gồm việc vận hành công khai.

## Tự kiểm tra

<details><summary>Vì sao cài xong các gói CPU mà dịch vụ vẫn không chạy?</summary>

Còn thiếu kho luật, chỉ mục, bộ đếm token, máy chủ mô hình và môi trường GPU riêng. Kiểm thử dùng dữ liệu thay thế không cần đủ các tệp ấy.
</details>

<details><summary>Luồng tiến độ có phát từng chữ của bản nháp không?</summary>

Không. Trước khi có kết quả, luồng chỉ báo đang xử lý. Trang Gradio hiện còn dùng đường nhận trọn phản hồi.
</details>

<details><summary>Biết mã phiên có đủ để đọc tiếp hội thoại không?</summary>

Không. Dịch vụ kiểm tra token chủ phiên và thời hạn. Khi phía gọi gửi thêm số phiên bản, dịch vụ cũng kiểm tra số đó.
</details>

<details><summary>Xóa cuộc trò chuyện đã xóa tệp gửi sang Colab chưa?</summary>

Thao tác đó xóa phần hiển thị và yêu cầu đóng phiên. Mã không xóa tệp yêu cầu và phản hồi của bước viết.
</details>

<details><summary>Vì sao không thể dùng thời gian đo cục bộ để dự báo lúc bật writer?</summary>

Phép đo gọi trực tiếp quy trình cục bộ. Khi bật writer còn có truyền tệp, chờ máy thuê, đọc điều kiện, viết và kiểm tra.
</details>

[Trước · Huấn luyện](08-huan-luyen.md) | [Tiếp · Bản đồ mã nguồn](10-ban-do-code.md)
