# Ngày 22 · Hội thoại nhiều lượt

Ngày 21/12/2026, bản thử nghiệm đã tích hợp trạng thái từng phiên vào [Baseline](../src/rag/baseline.py). Mỗi lượt đều chạy lại bộ định tuyến, xác định thời điểm áp dụng và yêu cầu bằng chứng mới trước khi trả lời.

## Ví dụ

| Lượt | Tin nhắn giả lập | Kết quả mong đợi |
|---|---|---|
| 1 | Tôi nghỉ ngang hôm qua cần báo trước mấy ngày? Tôi làm 2 năm, lương 10 triệu. | Lưu ngày cụ thể theo ngày hỏi và 24 tháng làm việc. Hỏi loại hợp đồng. |
| 2 | HĐLĐ không xác định thời hạn. | Giữ nguyên ngày sự kiện kể cả khi sang ngày mới. Bắt đầu tìm căn cứ. |
| 3 | Nhầm, lương là 12 triệu. | Truy vấn mới chỉ chứa mức 12 triệu. |
| 4 | Bỏ ngày đó đi. | Xóa mốc cũ và hỏi ngày sự kiện. Chờ xác nhận trước khi truy xuất. |

## Tích hợp

Tạo một kho phiên dùng chung trong tiến trình qua `pipeline.conversations()`. Máy chủ xác thực chủ phiên và cung cấp ngày hỏi. Ví dụ dưới đây dùng dữ liệu giả lập với một đối tượng `Baseline` đã khởi tạo.

```python
from datetime import date

sessions = pipeline.conversations()
owner = "example-user"
key = sessions.open(owner)
day = date(2026, 12, 21)
try:
    first = pipeline.run_turn(
        sessions, owner, key, "Tôi nghỉ ngang cần báo trước mấy ngày?", day,
        expected_revision=0,
    )
    assert first.missing_facts == ("contract_type",)
    print(first.clarification)
    result = pipeline.run_turn(
        sessions, owner, key, "HĐLĐ không xác định thời hạn", day,
        expected_revision=1,
    )
finally:
    sessions.close(owner, key)
```

- [Conversations](../src/rag/conversation.py) giữ một câu hỏi đã tách dữ kiện, các giá trị có kiểu, những trường còn thiếu và số phiên bản. Mã phiên ngẫu nhiên gắn với chủ phiên. Kho mặc định có tối đa 512 phiên trong RAM, hết hạn sau 30 phút không hoạt động và dọn phiên hết hạn khi truy cập. Khởi động lại tiến trình sẽ mất phiên.
- Dùng `state(owner, key)` để lấy bản chụp bất biến. Gửi `expected_revision` để phát hiện lượt sửa dựa trên dữ liệu cũ. Nếu gặp `StaleTurn`, đọc bản mới trước khi sửa tiếp. Gọi `reset` để bắt đầu lại hoặc `close` khi kết thúc. Kết quả sinh chậm không được ghi đè phiên đã đổi.
- [Bộ tách dữ kiện](../src/rag/turn_facts.py) nhận một số mẫu tiếng Việt. Câu hỏi độc lập mặc định mở vụ việc mới. Ứng dụng có thể chỉ rõ `follow_up=True` khi người dùng tiếp tục cùng vụ hoặc `False` khi đổi vụ. Cách nói ngoài các mẫu đã kiểm thử vẫn có thể bị phân loại sai.
- Dùng `updates` cho dữ kiện đã xác nhận qua biểu mẫu. Đặt giá trị `None` để xóa trường. Máy chủ kiểm soát `applicable_date` và hồ sơ chuyển tiếp. Không chuyển thẳng tham số tùy ý từ người dùng vào các trường này. Khi đổi mốc sự kiện, hệ thống bỏ mốc áp dụng cũ và kiểm tra lại các giai đoạn hiệu lực.
- `Turn.utterance` giữ tin nhắn hiện tại. Khi người dùng bổ sung một dữ kiện, truy vấn dùng câu hỏi gốc đã tách các giá trị có thể sửa và bản viết lại chứa dữ kiện hiện hành. Nội dung câu hỏi có thể chứa dữ liệu riêng tư. Không ghi nhật ký phiên hoặc gửi hồ sơ thật ra dịch vụ ngoài.
- `salary_vnd` và `tenure_months` không tự xác lập đơn giá giờ, lương bình quân, thời gian đủ điều kiện hoặc quyền hưởng. `calculate` chỉ đánh dấu yêu cầu tính. Baseline dừng ở `calculator_pending` khi đầu vào đã đủ. Kiểm chứng căn cứ và thực thi công thức thuộc Ngày 24.

## Kết quả kiểm thử

Cả 729 kiểm thử của dự án và Ruff đều đạt tại máy. Trong đó 46 kiểm thử mới bao gồm sửa dữ kiện, ngày tương đối, khoảng qua mốc thay đổi, mất phiên, hai lượt sửa đồng thời, cách ly phiên và dữ liệu thực sự đi vào lời nhắc cho mô hình.

| Kiểm tra | Kết quả |
|---|---|
| 22 câu giả lập qua bộ định tuyến | 10 answer, 4 clarify, 2 calculate, 2 abstain, 2 out_of_scope, 2 escalate |
| 6 hội thoại trên chỉ mục cục bộ | 60/60 kết quả BM25, 60/60 Dense và 60/60 Hybrid đúng hiệu lực tại hai đầu khoảng |
| Mã hóa lần chạy cuối bằng BGE-M3 trên RTX 3050 Laptop | 12 chuỗi truy vấn, 220 token, đỉnh bộ nhớ 1.092 MiB, 0 CU Colab |

Kết quả truy xuất đo hiệu lực theo kho dữ liệu. Độ liên quan và chất lượng câu trả lời cần đánh giá riêng. Hai mô hình Claude Sonnet 5.5 Medium và Gemini Neon Medium qua Antigravity đề xuất tổng cộng 16 tình huống từ mô tả giả lập. Nhóm kiểm thử chọn các tình huống phù hợp với phạm vi, bao gồm yêu cầu xác nhận lại khi đổi sang ngoại tệ. Không dùng nhãn đánh giá kín.

## Chạy lại trên máy có chỉ mục và môi trường CUDA đã chuẩn bị

```powershell
.\.venv\Scripts\ruff.exe check configs src api app tests
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
$env:PYTHONPATH = "outputs/day10/vendor"
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_conversation
```

[Bộ kiểm tra truy xuất](../src/utils/check_conversation.py) ghi số liệu tổng hợp vào `outputs/day22/conversation.json`. Hai lượt GPU được ghi tại [nhật ký tài nguyên](../logs/compute_budget.csv).
