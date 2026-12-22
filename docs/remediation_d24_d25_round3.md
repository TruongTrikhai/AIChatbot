# Ngày 24–25 sau audit vòng 2

Ngày 22/12/2026, lượt `d24-d25-final`. [Báo cáo tổng hợp](gate_decisions_round3.json) chỉ chứa số liệu và thông tin tái lập. Dữ liệu theo câu được giữ cục bộ.

## Kết quả Dev

| Chỉ số | Vòng 2 | Sau sửa |
|---|---:|---:|
| Số câu thành công R4 | 83/120 | 72/120 |
| Đã trả lời hoặc tính toán | 85/120 | 68/120 |
| Đúng trong số đã trả lời | 59/85 | 48/68 |
| Đã trả lời nhưng sai hoặc thiếu ý | 26 | 20 |
| Chưa thành công ở nhánh không trả lời | 11 | 28 |
| Đủ bộ căn cứ trong số đã trả lời | 42/85 | 38/68 |
| Tỷ lệ từ chối nhầm theo evaluator | 4,30% | 22,58% |

R4 có 36 đầu ra thay đổi. Trong đó, 18 câu chuyển từ trả lời sang từ chối vì sai phạm vi (13) hoặc chưa có văn bản bao quát các chủ đề (5). Một câu chuyển chiều ngược lại. Tỷ lệ đúng trong số câu đã trả lời tăng từ 69,41% lên 70,59% nhưng số câu trả lời đúng giảm. Cần ưu tiên xử lý 20 câu thiếu hoặc sai nội dung và rà những câu bị từ chối nhầm trước khi mở rộng sử dụng.

Kiểm tra kỹ thuật nguồn đạt 68/68, gồm 66 phản hồi mang mã `verified_*` và 2 phép tính. Có 38/93 câu cần căn cứ đủ bộ tham chiếu. Hai phép tính đều đúng, 12/13 câu cần hỏi lại đạt. Tổng số câu thành công trên 120 câu Dev lần lượt là R0 1, R1 28, R2 36, R3 3 và R4 72.

Đã chạy 908 kiểm thử, Ruff, kiểm tra khoảng trắng Git và `freeze_splits --before-training` thành công. Phát lại khớp 120/120 phản hồi và 80/80 yêu cầu chọn đoạn, gồm 76 yêu cầu dùng lại và 4 yêu cầu sinh mới ở lượt cuối. GPU tại máy chạy các bước nhúng, xếp hạng và chọn đoạn. Không dùng thêm CU Colab hay chạy job Kaggle. Các dòng `D26R` trong sổ tính toán là mã nhật ký của chương trình đo lại. Thời gian chọn đoạn trong sổ cộng theo từng yêu cầu có thể chạy song song.

Đây là điểm AI tạm thời trên Dev đã dùng để tìm và sửa lỗi. R0 giữ nguyên điểm lịch sử đã kiểm tra hash. Với R1–R4, Codex dùng điểm AI cũ làm tham khảo cho cặp trùng mã mẫu, hash đầu vào và hash đầu ra, rà các thay đổi rồi lập phiếu mới gắn với toàn bộ lượt chạy. Khi đáp án phải so sánh số liệu hoặc xác định một mốc hiệu lực, chỉ chép bảng hay điều kiện chung mà thiếu kết luận được tính là chưa đủ. Điểm vòng trước và vòng này khác cả tiêu chí chấm lẫn hành vi bot. Không suy ra chất lượng trên tập độc lập từ chênh lệch này.

## Thay đổi

- Phép năm và tăng ca dùng chung cách đọc dữ kiện ở truy vấn đơn và hội thoại. Phân biệt phủ định, ngưỡng thâm niên, tháng được tính phép, thời lượng 0 giờ, lời kể về người khác và dữ kiện chưa chắc chắn.
- Bước kiểm tra căn cứ giữ câu hỏi gốc tại máy. Các phần ngoài phạm vi vẫn được loại khỏi yêu cầu chọn đoạn. Bot kiểm tra điều kiện áp dụng, đọc tối đa hai cấp cha và hiển thị tiêu đề hoặc lời dẫn quyết định nghĩa của đoạn trích trước nội dung con. Nếu không xác định được phiên bản cha, bot dừng trả lời.
- Bot và chương trình đánh giá dùng chung hàm kiểm tra nguồn, mở rộng đoạn và giới hạn token. Một câu hỏi cụ thể sau phần kể bối cảnh có thể chỉ cần một chủ đề. Nhiều yêu cầu riêng vẫn phải được xét đồng thời. Câu hỏi về ngày hiệu lực phải qua bộ xử lý thời gian.
- R4 có một cặp đầu ra và tệp khóa tại thư mục gốc của lượt chạy. Các nhánh, phiếu chấm và báo cáo kiểm tra lại mã lượt, giao thức và hash tương ứng. Cache được đối chiếu với chỉ số câu, thứ tự ứng viên và toàn bộ nội dung yêu cầu. Mỗi lần thay đổi mã dùng một thư mục mới.

## Cách đọc các chỉ số

- `source_integrity_rate` kiểm tra mã đoạn và phiên bản, URL, hash nội dung, ngày kiểm tra nguồn và hiệu lực. Chỉ số này không xác nhận rằng trích dẫn giải quyết đúng tình huống. `verified_answer_outputs` chỉ đếm mã trạng thái.
- `evidence_completeness_on_answers` đếm các câu có đủ ít nhất một bộ phiên bản căn cứ tham chiếu trong số câu đã trả lời và có yêu cầu căn cứ. `evidence_completeness_all_required` dùng toàn bộ câu cần căn cứ làm mẫu số.
- `answer_risk` và `false_refusal_rate` là chỉ số cấp câu trả lời. Các phép đo của verifier Ngày 24 được giữ riêng với nguồn `historical_round2`.
- `selector_latency` lấy từ lúc chạy bộ chọn đoạn. Có tái sử dụng kết quả khớp yêu cầu nên `end_to_end_latency` để trống. Khi đối chiếu, chương trình phát lại kết quả xếp hạng và đầu ra thô của bộ chọn đoạn qua `Baseline.run`, kiểm tra cả lời nhắc, schema, hành động, lý do và nội dung hiển thị.

## Tái lập tại máy

Cần các tài nguyên mô hình, chỉ mục và kết quả lịch sử cục bộ của Ngày 24–25. Để kiểm tra lượt đã khóa, chạy hai lệnh đầu. Để tạo lượt mới, chọn tên thư mục chưa dùng rồi chạy các bước tiếp theo.

```powershell
$env:RAG_DEV_RUN = 'd24-d25-final'
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_dev_parity

$env:RAG_DEV_RUN = 'dev-' + (Get-Date -Format 'yyyyMMdd-HHmmss')
foreach ($phase in 'export','prepare','run','arms','review') {
    .\.venv\Scripts\python.exe -X utf8 -m src.utils.remediation_round2 --phase $phase
    if ($LASTEXITCODE) { throw $phase }
}
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_dev_parity
```

Đọc `grading/worksheet.json` trong `outputs/remediation_round2_d24_d25/runs/<tên lượt>/`. Tạo `grading/ai_marks.json` với `reviewer`, `sheet_sha256` do bước review in ra và `marks` ánh xạ đầy đủ từng khóa trong `items` sang nhãn chấm. Sau khi rà xong, chạy cùng mô-đun lần lượt với `--phase grade` và `--phase report`.

## Giới hạn

Bộ kiểm tra phạm vi dùng quy tắc ngôn ngữ và đồ thị. Nó vẫn có thể bỏ sót ngoại lệ, từ chối nhầm hoặc trả lời thiếu ý. Còn 56 nhãn verifier chờ người duyệt độc lập. Không dùng điểm AI làm nhãn huấn luyện tự động. Gate B vẫn đóng, chưa triển khai Ngày 26, chưa fine-tune và chưa đánh giá trên Blind hay Release.
