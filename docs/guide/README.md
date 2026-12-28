# Hướng dẫn đọc dự án hỏi đáp luật lao động Việt Nam

Bạn sẽ biết nên mở chương nào để giải thích một câu trả lời từ lúc nhận câu hỏi đến lúc hiển thị căn cứ.
Bạn cũng có thể lần từ kết quả nghiên cứu về mã đã chạy và nhận ra những gì chưa được kiểm chứng.

## Dự án làm gì?

Dự án dùng **RAG** (*retrieval-augmented generation*), tức tìm văn bản liên quan rồi dùng phần tìm được để trả lời câu hỏi về lao động, bảo hiểm xã hội và việc làm.
[`Baseline._execute()`](../../src/rag/baseline.py) đi theo quyết định xử lý câu hỏi, chọn luật theo thời điểm, có thể trích nguyên văn, viết lời giải thích hoặc chuyển phép tính cho Python.
Khi thiếu thông tin hoặc không thể kết luận, hệ thống có thể hỏi thêm, dừng, báo ngoài phạm vi hoặc đề nghị gặp người có chuyên môn.
[Bản phát hành nghiên cứu](../blind_d43.md) chưa đạt điều kiện mở cho người khác dùng. AI, tức trí tuệ nhân tạo, soạn câu hỏi, đáp án và chấm điểm. Chưa có chuyên gia pháp lý xác nhận.

## Chọn chương theo điều muốn giải thích

| Chương | Đọc để trả lời câu hỏi nào? |
|---|---|
| [01 · Tổng quan](01-tong-quan.md) | Vì sao câu trích đúng từng chữ vẫn có thể trả lời sai người? Một câu hỏi đi qua hệ thống thế nào? |
| [02 · Dữ liệu luật](02-du-lieu-luat.md) | Tệp gốc trở thành điều, khoản, điểm và đoạn tìm kiếm thế nào? Làm sao cập nhật các kho cùng lúc? |
| [03 · Thời gian và định tuyến](03-thoi-gian-va-dinh-tuyen.md) | Hệ thống chọn ngày nào, giữ dữ kiện nào từ lượt trước và khi nào cần hỏi lại? |
| [04 · Tìm kiếm](04-tim-kiem.md) | Vì sao phải tìm theo cả từ lẫn nghĩa, gộp thứ hạng rồi đọc thêm khoản cha và dẫn chiếu? |
| [05 · Trả lời và kiểm chứng](05-tra-loi-va-kiem-chung.md) | Đường trích luật khác đường viết ở đâu? Mỗi phép kiểm ngăn được lỗi gì? |
| [06 · Tính toán](06-tinh-toan.md) | Câu chữ trở thành đầu vào tính tiền làm thêm, ngày nghỉ và trợ cấp thôi việc thế nào? |
| [07 · Đánh giá](07-danh-gia.md) | Thế nào là thành công trọn vẹn? Tại sao điểm tăng mà hệ thống vẫn trượt điều kiện phát hành? |
| [08 · Huấn luyện](08-huan-luyen.md) | Phần nào mới chạy thử, phần nào đã học thật và vì sao dự án giữ mô hình gốc? |
| [09 · Hệ thống và vận hành](09-he-thong-va-van-hanh.md) | Cần gì để chạy trên Windows? Khi nào câu hỏi rời máy và dữ liệu còn ở đâu? |
| [10 · Bản đồ mã nguồn](10-ban-do-code.md) | Tệp nào xử lý từng việc? Nên mở hàm, cấu hình, kiểm thử và báo cáo nào cùng nhau? |
| [11 · Thuật ngữ](11-thuat-ngu.md) | Một tên tiếng Anh trong mã có nghĩa gì và chương nào giải thích cách dùng? |

## Lộ trình 30 phút

**Ví dụ minh họa.** Đây là cách phân bổ thời gian đọc, không phải thời lượng đã đo.

| Thời gian | Việc cần làm |
|---|---|
| 5 phút đầu | Đọc [tổng quan](01-tong-quan.md), tới phần theo câu hỏi về lương thử việc. Thử nói lại các cách phản hồi có thể có. |
| 5 phút tiếp | Xem [mã đoạn và phiên bản](02-du-lieu-luat.md), rồi [phân biệt ngày hỏi, ngày sự kiện và ngày áp dụng](03-thoi-gian-va-dinh-tuyen.md). |
| 5 phút tiếp | Theo [cách tìm và xếp đoạn](04-tim-kiem.md). Tìm một trường hợp đã trúng một đoạn nhưng còn thiếu căn cứ. |
| 5 phút tiếp | So [trích luật với viết lời đáp](05-tra-loi-va-kiem-chung.md), rồi đọc một phép tính làm thêm giờ trong [chương tính toán](06-tinh-toan.md). |
| 5 phút tiếp | Đọc [bảng điểm và ngưỡng trượt](07-danh-gia.md). Dùng [quyết định huấn luyện](08-huan-luyen.md) để phân biệt cải tiến do đổi luồng với cải tiến do học thêm. |
| 5 phút cuối | Mở [sơ đồ thư mục](10-ban-do-code.md) và [đường đi của dữ liệu](09-he-thong-va-van-hanh.md). Tự giải thích điều gì thay đổi khi bật mô hình viết. |

## Lộ trình đọc đầy đủ

1. Đọc [tổng quan](01-tong-quan.md) rồi mở [`test_happy_path_uses_only_verified_text_and_metadata()`](../../tests/test_baseline.py). Xác định phần nào kiểm thử giả lập trước khi suy luận về chất lượng thật.
2. Đi theo thứ tự [dữ liệu](02-du-lieu-luat.md), [thời gian](03-thoi-gian-va-dinh-tuyen.md), [tìm kiếm](04-tim-kiem.md). Chọn một đoạn và lần ngược về văn bản, phiên bản và khoảng hiệu lực.
3. Đọc [kiểm chứng](05-tra-loi-va-kiem-chung.md) cùng [tính toán](06-tinh-toan.md). Với mỗi nhánh, nói rõ dữ kiện nào cho phép đi tiếp và trường hợp nào buộc phải dừng.
4. Đọc [đánh giá](07-danh-gia.md) trước [huấn luyện](08-huan-luyen.md). Dùng [biên bản quyết định](../gate_decisions.md) để kiểm tra điều kiện nào đã đặt trước và thử nghiệm nào chưa chạy.
5. Đọc [vận hành](09-he-thong-va-van-hanh.md), sau đó dùng [bản đồ mã](10-ban-do-code.md) để tìm một kiểm thử cho từng hành vi đã học. Tra [thuật ngữ](11-thuat-ngu.md) khi gặp từ chưa rõ.

Sau mỗi chương có câu hỏi, hãy thử trả lời thành tiếng trước khi mở đáp án.
Khi dẫn số liệu, tách [kết quả của bản đã khóa](../blind_d43.md) khỏi các thay đổi sau đó về [hỏi lại](../ask_back_d45.md) và [đọc số](../calculation_d45.md).
Các lần đo này dùng những bộ câu khác nhau.

[Bắt đầu với tổng quan](01-tong-quan.md) | [Tra nhanh một thuật ngữ](11-thuat-ngu.md)
