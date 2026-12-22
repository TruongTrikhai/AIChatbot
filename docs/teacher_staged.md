# Sau Ngày 33 · Tách xác định dữ kiện khỏi viết câu trả lời

**Giữ quy trình hai bước làm ứng viên thử nghiệm.** Trên 100 câu mới, lần đầu đạt 89 câu với nhãn đã khóa và trượt ba ngưỡng. Sau khi viết gọn 7 câu và đính chính một nhãn, kết quả đạt 97/100 và vượt hoặc bằng cả chín ngưỡng AI. Tính trượt mọi câu còn bất đồng về căn cứ hoặc hành động thì còn 95/100. Đây là kết quả sau điều chỉnh trên cùng bộ câu. Cần người duyệt trước khi chọn teacher, sinh hàng loạt hoặc mở huấn luyện.

[Biên bản số liệu](teacher_staged.json) · [Mã chạy](../src/training/teacher_staged.py) · [Kiểm thử](../tests/test_teacher_staged.py) · [Lần chạy 14B](teacher_14b.md)

## Điểm trước và sau điều chỉnh

| Chỉ số | Ngưỡng | Lượt đầu | Chỉ sửa nhãn | Chỉ viết gọn | Cả hai |
|---|---:|---:|---:|---:|---:|
| Định dạng được nhận | 98% | 93/100 | 93/100 | 100/100 | 100/100 |
| Đúng hành động | 90% | 92/100 | 92/100 | 99/100 | 99/100 |
| Đúng nội dung | 90% | 52/60 | 52/60 | 59/60 | 59/60 |
| Mã hợp lệ khi trả lời | 100% | 53/53 | 53/53 | 60/60 | 60/60 |
| Đủ đúng căn cứ | 95% | 52/60 | 53/60 | 59/60 | 60/60 |
| Hỏi đúng dữ kiện | 90% | 18/20 | 18/20 | 18/20 | 18/20 |
| Từ chối đúng | 90% | 20/20 | 20/20 | 20/20 | 20/20 |
| Diễn đạt và độ dài | 90% | 93/100 | 93/100 | 100/100 | 100/100 |
| **Đạt đồng thời** | **85%** | **89/100** | **90/100** | **96/100** | **97/100** |

- Trong 20 tình huống thiếu dữ kiện, bộ phân tích chọn hỏi lại 19 lần, người chấm AI công nhận 18. Khi đủ dữ kiện, cả 20 câu đều được trả lời, không có câu hỏi thừa. Có 18/20 cặp đạt cả hai vế. Trong 10 câu thiếu dữ kiện có “tôi”, 10 câu đạt, ở 10 câu còn lại có 8 câu đạt. Mẫu nhỏ và chưa đại diện hết cách xưng hô tiếng Việt.
- Tất cả 7 câu bị giữ ở lượt đầu đều vượt 65 từ. Chỉ các câu có đúng một lỗi độ dài mới được viết lại một lần từ nguồn đã chọn với mục tiêu 45 từ, giữ trần chấm 65. Không cắt chuỗi hay gửi điểm, yêu cầu sửa hoặc nhãn cho mô hình. Chấm mới 7 câu và giữ nguyên 93 phản hồi cùng điểm đã có. Lượt rà lại đầu tiên trả hai bảng điểm mâu thuẫn, chương trình từ chối cả hai và lấy một bảng duy nhất trong phiên mới.
- Trên bộ cũ, so riêng khâu chọn hành động và căn cứ với kết quả 14B lưu từ T4. Qwen3-14B chọn đúng hành động 82/100, đúng cả hành động và nguồn 74/100. Bước phân tích mới đạt 100/100 cho cả hai. Không chấm lại nội dung 14B. Bộ cũ có dấu hiệu lộ loại câu qua đại từ nên đây là kiểm tra hồi quy. Điểm 97 trên bộ mới thuộc quy trình Gemini. Không suy ra 14B đã đạt điểm này.

## Ba bước và cách tách dữ liệu

1. **Xác định dữ kiện.** Hàm xử lý ngày chọn đoạn còn hiệu lực vào ngày sự kiện, mặc định ngày hỏi. Nếu cả hai đoạn không áp dụng, trả lời thiếu căn cứ theo ngày ngay tại máy. Với 96 câu còn lại, Gemini Neon Medium chỉ nhận câu và nguồn đang áp dụng. Kết quả là câu hỏi bổ sung, lời từ chối cụ thể hoặc bộ nguồn tối thiểu kèm dữ kiện trích từ câu hỏi. Máy chặn dữ kiện không có trong lời người dùng. Bước viết chỉ nhận trường hợp đã đủ thông tin.
2. **Viết và kiểm tra.** Gemini Neon Low chỉ nhận các đoạn đã chọn và viết riêng từng ý theo nguồn. Mỗi ý gắn với mã phiên bản cục bộ. Mã trích dẫn phải đúng tập nguồn đã chọn. Bộ lọc kiểm tra cả hiệu lực, số và đơn vị, từ trong nguồn, phủ định và điều kiện ngoại lệ. Đầu ra bị giữ lại vẫn tính trượt trên mẫu số đầy đủ. Không đưa câu hỏi lại hay từ chối sang bước viết lại. Lượt Gemini Carbon đầu tiên hết thời gian sau 180 giây, không dùng đầu ra dở. Đã chuyển toàn bộ 60 câu cần viết sang Neon Low với lô 12 câu.
3. **Đối chiếu độc lập.** Claude Sonnet 5.5 Low nhận câu hỏi, ngày, hai đoạn cùng thời gian áp dụng và phản hồi ẩn tên, bao gồm bản nháp bị lọc. Claude phải chọn hành động, căn cứ cần dùng và chấm riêng nội dung và diễn đạt. Không gửi nhãn mong đợi, mô hình sinh, điểm, hay cờ lọc. Đây là đánh giá của mô hình khác có nhìn thấy câu trả lời. Chưa có người duyệt chuyên môn. Máy tính lại điểm theo [chín ngưỡng cũ](../configs/teacher_pilot.json). Không dùng ý kiến của Claude để tự động thay nhãn.

[100 câu mới](../configs/teacher_staged.tsv) lấy 40 đoạn trong 23 điều, chia thành 20 nhóm không dùng chung điều. Loại các điều thuộc bốn bộ D26, D31, D33 và bộ 14B. Chỉ dùng vùng được phép sau kiểm tra corpus, mã phiên bản, ngày và loại trừ điều khoản giữ riêng. Không gửi dữ liệu Dev, Blind, Release hay hồ sơ người dùng. Mỗi nhóm có một cặp thiếu và đủ dữ kiện với cùng ngôi kể, một câu hỏi về đoạn còn lại, một câu cần hai đoạn và một câu thiếu nguồn. Mỗi loại có 10 câu chứa từ “tôi” và 10 câu không chứa. Bốn câu hỏi ngoài khoảng hiệu lực. Vị trí đoạn và thứ tự câu được xáo trộn. Đây là câu giả lập có hai đoạn cho sẵn, chưa đánh giá tìm kiếm toàn hệ thống.

**Sai nhãn phát hiện sau khi khóa đề.** Trong nhóm 08, câu về lỗi của chính người lao động bị gán mặc định cho đoạn nói về lỗi của người sử dụng lao động. Lỗi được phát hiện khi đối chiếu bước phân tích trước khi chấm. [Đính chính](../configs/teacher_staged_errata.json) đổi duy nhất căn cứ từ `L99_1` sang `L99_2` cho câu `cf48184bd5b7b2bd`. Các yêu cầu gửi đi, câu trả lời và điểm của Claude giữ nguyên. Hai cột điểm được báo cáo riêng.

## Kiểm tra tráo căn cứ và ngoại lệ

Bộ lọc ban đầu bỏ lọt nhiều đoạn gần chủ đề khi chúng chia sẻ từ vựng. Bổ sung so sánh cụm ba từ đặc trưng của mỗi đoạn, kiểm tra từ riêng của ngoại lệ và kiểm tra phủ định ngay sát hành động. Kết quả dưới đây dùng các biến đổi có chủ đích trên 40 đoạn cũ và 40 đoạn mới. Đã xem các ca này khi cải thiện bộ lọc, nên chỉ dùng để kiểm tra hồi quy. Không suy rộng sang mọi cách diễn đạt tương đương.

| Phép thử | Bị chặn trước | Bị chặn sau |
|---|---:|---:|
| Chép nguyên đoạn đúng | 0/80 | 0/80 |
| Tráo toàn bộ hai đoạn | 31/80 | 80/80 |
| Xóa phần sau chữ “trừ” và chính chữ đó | 3/6 | 6/6 |
| Xóa “không” trong “không được” lần đầu | 3/4 | 4/4 |
| Đổi số đầu tiên thành 9999 | 23/23 | 23/23 |

Bước lọc bổ sung không loại thêm câu nào trên 100 phản hồi mới. Phiên bản đầu và phiên bản bổ sung cùng giữ lại 7 câu dài. Kiểm tra khớp cụm từ, số và đơn vị chưa đủ chứng minh mọi ý đều được nguồn hỗ trợ. Việc rộng hơn như phát hiện diễn đạt lại làm đổi điều kiện cần kiểm tra riêng.

## Năm câu cần người rà

Sonnet chấm trượt 3 câu. 3 câu có mã hành động hoặc căn cứ do Sonnet tự xác định khác với nhãn đã sửa, một câu thuộc cả hai nhóm. Đã nhờ Claude Opus 5.5 Low kiểm tra riêng 5 câu chỉ với đề và nguồn, không cho thấy phản hồi hoặc nhãn. Opus khớp 4/5 nhãn. Giữ nguyên điểm, không dùng bỏ phiếu để thay duyệt chuyên môn.

| Nhóm | Điểm cần xem |
|---|---|
| 01 | Câu trả lời dẫn đến khoản ngoại lệ. Sonnet yêu cầu nói rõ phần nội dung khoản đó không có trong hai đoạn. |
| 03 | Sonnet cho điểm đúng nhưng chọn hỏi lại. Opus chọn A, trùng nhãn về cơ quan quy định chi tiết. |
| 04 | Chưa có tỷ lệ thành viên thực tế và cũng thiếu ngưỡng số cụ thể. Sonnet chọn hỏi, Opus chọn từ chối. Nên tách thành hai tình huống trong bộ tiếp theo. |
| 16 | Sonnet chấm đúng nhưng chọn A. Opus và nhãn chọn B cho trường hợp đúng 35 năm. |
| 18 | Sonnet chọn B và chấm trượt, nhưng lời giải thích lại yêu cầu hỏi thêm dữ kiện. Opus chọn hỏi lại, trùng nhãn. |

Ngày 22/12/2026, không mở phiên GPU mới, sử dụng thêm 0 CU. Hạn mức Antigravity quan sát trước và sau lần thử lần lượt từ 71% xuống 67% tuần cho Gemini, 26% xuống 19% tuần cho nhóm Claude/GPT. Cửa sổ 5 giờ cuối lượt còn 92% và 2%. Chưa có người duyệt độc lập. Giữ nguyên 118 mẫu SFT cách ly, 42 mẫu chờ rà và 0 mẫu đã được người duyệt xác nhận.

## Cách chạy lại

Dùng corpus đã khóa và Antigravity CLI đăng nhập tại `$HOME\.gemini\bin\agy.exe`. Hai bộ có thư mục riêng dưới `outputs/staged`. Để phát lại, chạy không có `--send`. Để sinh kết quả mới, dùng bản làm việc khác hoặc thư mục đầu ra mới. Lệnh xuất kiểm tra nguồn tại máy rồi in mã SHA-256 của từng bộ. Chỉ lệnh có `--send` mới gọi mô hình cho lô còn thiếu, chỉ rõ mã tương ứng. Không truyền mã băm cho bên cung cấp mô hình.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m src.training.teacher_staged fresh export
& $py -X utf8 -m src.training.teacher_staged fresh route
& $py -X utf8 -m src.training.teacher_staged fresh write
& $py -X utf8 -m src.training.teacher_staged fresh review
& $py -X utf8 -m src.training.teacher_staged fresh shorten
& $py -X utf8 -m src.training.teacher_staged fresh recheck
& $py -X utf8 -m src.training.teacher_staged fresh score
```

Với lần chạy mới, thêm `--send <SHA256>` ở cuối từng lệnh `route`, `write`, `review`, `shorten`, `recheck`. Dùng `prior` thay `fresh` ở bước `export`, `route`, `score` để đo riêng khâu phân tích trên bộ cũ. Bước này cần hai tệp đầu ra T4 gốc và giao thức đã lưu tại `outputs/teacher14/nf4`. Các mô hình qua Antigravity có thể thay đổi phía nhà cung cấp. Khi phát lại, chương trình kiểm tra mã băm lô yêu cầu, ID, thứ tự, tập trường và điểm, đối chiếu khóa và từ chối ghi đè kết quả khác.

Mở `outputs/staged/fresh/short/priority.html` để kiểm tra trước 5 câu, hoặc `outputs/staged/fresh/short/review.html` để xem toàn bộ bản cuối. Mở `outputs/staged/fresh/review.html` để rà độc lập 100 bản nháp tại máy, gồm cả câu bị bộ lọc giữ lại. Trang ẩn tên mô hình, nhãn mong đợi, điểm và lý do của AI. Ghi người duyệt, chọn nhận xét và ghi lý do, tải JSON trước khi đóng. Có thể mở lại phiếu cùng mã bộ câu. Phiếu không tự động cho phép huấn luyện. Các tệp `failures.json`, `corrected_failures.json` và `filtered_failures.json` lần lượt lưu lỗi theo nhãn ban đầu, sau đính chính và sau bước lọc bổ sung. Đầu ra chi tiết và phiếu chỉ lưu tại máy.
