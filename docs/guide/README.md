# Hướng dẫn đọc dự án hỏi đáp luật lao động Việt Nam

Chọn một chương để lần theo cách hệ thống nhận câu hỏi, xử lý và hiển thị căn cứ.
Bạn cũng có thể lần từ kết quả nghiên cứu về mã đã chạy và nhận ra những gì chưa được kiểm chứng.

## Dự án làm gì?

Dự án dùng **RAG** (*retrieval-augmented generation*), tức tìm văn bản liên quan rồi dùng phần tìm được để trả lời câu hỏi về lao động, bảo hiểm xã hội và việc làm.
[`Baseline._execute()`](../../src/rag/baseline.py) nhận quyết định từ bộ định tuyến, gồm hướng xử lý và ngày áp dụng nếu đã xác định được. Tùy trường hợp, hàm có thể trích luật, gọi mô hình viết lời giải thích hoặc giao phép tính cho mã Python.
Khi thiếu thông tin hoặc không thể kết luận, hệ thống có thể hỏi thêm, dừng, báo ngoài phạm vi hoặc đề nghị gặp người có chuyên môn.
Theo [`blind_d43.md`](../blind_d43.md), bản được đánh giá ở Ngày 43 chưa đạt điều kiện mở cho người khác dùng. Trí tuệ nhân tạo (AI) soạn câu hỏi, lập đáp án và chấm điểm. Chưa có chuyên gia pháp lý xác nhận.

## Chọn chương theo điều muốn giải thích

| Chương | Đọc để trả lời câu hỏi nào? |
|---|---|
| [`01-tong-quan.md`](01-tong-quan.md) | Vì sao câu trích đúng từng chữ vẫn có thể áp dụng nhầm đối tượng? Một câu hỏi đi qua hệ thống thế nào? |
| [`02-du-lieu-luat.md`](02-du-lieu-luat.md) | Tệp gốc trở thành điều, khoản, điểm và đoạn tìm kiếm thế nào? Làm sao cập nhật các kho cùng lúc? |
| [`03-thoi-gian-va-dinh-tuyen.md`](03-thoi-gian-va-dinh-tuyen.md) | Hệ thống chọn ngày nào, giữ dữ kiện nào từ lượt trước và khi nào cần hỏi lại? |
| [`04-tim-kiem.md`](04-tim-kiem.md) | Vì sao phải tìm theo cả từ lẫn nghĩa, gộp thứ hạng rồi đọc thêm khoản chứa điểm đang xét và dẫn chiếu? |
| [`05-tra-loi-va-kiem-chung.md`](05-tra-loi-va-kiem-chung.md) | Trích luật và viết lời đáp khác nhau thế nào? Mỗi phép kiểm ngăn được lỗi gì? |
| [`06-tinh-toan.md`](06-tinh-toan.md) | Câu chữ trở thành đầu vào tính tiền làm thêm, ngày nghỉ và trợ cấp thôi việc thế nào? |
| [`07-danh-gia.md`](07-danh-gia.md) | Thế nào là thành công trọn vẹn? Tại sao điểm tăng mà hệ thống vẫn trượt điều kiện phát hành? |
| [`08-huan-luyen.md`](08-huan-luyen.md) | Phần nào mới chạy thử, phần nào đã học thật và vì sao dự án giữ mô hình gốc? |
| [`09-he-thong-va-van-hanh.md`](09-he-thong-va-van-hanh.md) | Cần gì để chạy trên Windows? Khi nào câu hỏi rời máy và dữ liệu còn ở đâu? |
| [`10-ban-do-code.md`](10-ban-do-code.md) | Tệp nào xử lý từng việc? Nên mở hàm, cấu hình, kiểm thử và báo cáo nào cùng nhau? |
| [`11-thuat-ngu.md`](11-thuat-ngu.md) | Một tên tiếng Anh trong mã có nghĩa gì và chương nào giải thích cách dùng? |

## Lộ trình 30 phút

**Ví dụ minh họa.** Đây là cách phân bổ thời gian đọc, không phải thời lượng đã đo.

| Thời gian | Việc cần làm |
|---|---|
| 5 phút đầu | Mở [`01-tong-quan.md`](01-tong-quan.md), đọc tới ví dụ giả lập về lương thử việc. Kể lại các cách hệ thống có thể phản hồi. |
| 5 phút tiếp | Tìm mã đoạn và mã phiên bản trong [`02-du-lieu-luat.md`](02-du-lieu-luat.md). Phân biệt ngày hỏi, ngày sự kiện và ngày áp dụng trong [`03-thoi-gian-va-dinh-tuyen.md`](03-thoi-gian-va-dinh-tuyen.md). |
| 5 phút tiếp | Đọc [`04-tim-kiem.md`](04-tim-kiem.md). Tìm một trường hợp đã tìm đúng một đoạn nhưng còn thiếu căn cứ. |
| 5 phút tiếp | So sánh trích luật và viết lời đáp trong [`05-tra-loi-va-kiem-chung.md`](05-tra-loi-va-kiem-chung.md). Xem một phép tính tiền làm thêm trong [`06-tinh-toan.md`](06-tinh-toan.md). |
| 5 phút tiếp | Xem bảng điểm và ngưỡng phát hành trong [`07-danh-gia.md`](07-danh-gia.md). Đọc [`08-huan-luyen.md`](08-huan-luyen.md) để phân biệt thay đổi cách xử lý với việc học thêm. |
| 5 phút cuối | Mở sơ đồ thư mục trong [`10-ban-do-code.md`](10-ban-do-code.md) và theo đường đi của dữ liệu trong [`09-he-thong-va-van-hanh.md`](09-he-thong-va-van-hanh.md). Giải thích điều gì thay đổi khi bật mô hình viết. |

## Lộ trình đọc đầy đủ

1. Đọc [`01-tong-quan.md`](01-tong-quan.md) rồi mở [`test_happy_path_uses_only_verified_text_and_metadata()`](../../tests/test_baseline.py). Tìm đoạn luật giả và các đối tượng thay thế bước tìm kiếm, mở rộng và chọn đoạn.
2. Đi theo thứ tự [`02-du-lieu-luat.md`](02-du-lieu-luat.md), [`03-thoi-gian-va-dinh-tuyen.md`](03-thoi-gian-va-dinh-tuyen.md), [`04-tim-kiem.md`](04-tim-kiem.md). Chọn một đoạn và lần ngược về văn bản, phiên bản và khoảng hiệu lực.
3. Đọc [`05-tra-loi-va-kiem-chung.md`](05-tra-loi-va-kiem-chung.md) cùng [`06-tinh-toan.md`](06-tinh-toan.md). Với mỗi nhánh, nói rõ dữ kiện nào cho phép đi tiếp và trường hợp nào buộc phải dừng.
4. Đọc [`07-danh-gia.md`](07-danh-gia.md) trước [`08-huan-luyen.md`](08-huan-luyen.md). Dùng [`gate_decisions.md`](../gate_decisions.md) để kiểm tra điều kiện nào đã đặt trước và thử nghiệm nào chưa chạy.
5. Đọc [`09-he-thong-va-van-hanh.md`](09-he-thong-va-van-hanh.md), sau đó dùng [`10-ban-do-code.md`](10-ban-do-code.md) để tìm một kiểm thử cho từng hành vi đã học. Tra [`11-thuat-ngu.md`](11-thuat-ngu.md) khi gặp từ chưa rõ.

Ở phần **Tự kiểm tra**, hãy thử trả lời thành tiếng trước khi mở đáp án.
Khi dẫn số liệu, tách kết quả của bản đã khóa trong [`blind_d43.md`](../blind_d43.md) khỏi hai phép đo sau phát hành. [`ask_back_d45.md`](../ask_back_d45.md) chấm cách chọn hành động. [`calculation_d45.md`](../calculation_d45.md) kiểm tra cách đọc dữ kiện và kết quả tính. Hai đợt này dùng bộ câu riêng, chưa đánh giá lại toàn hệ thống trên đề mới.

Bắt đầu với [`01-tong-quan.md`](01-tong-quan.md) | Tra nhanh trong [`11-thuat-ngu.md`](11-thuat-ngu.md)
