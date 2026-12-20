# Ngày 6 · Parser Completeness Report

Ngày 20/12/2026, quy trình kiểm định đã dựng lại đủ **17/17 văn bản**, gồm 939 trang và 2.020.997 ký tự Unicode trong bản chữ đã chuẩn bị. Số điều và thứ tự khớp kỳ vọng trên từng văn bản. **252 đoạn của 4 văn bản còn cần rà soát** và đã được loại khỏi phần tạo văn bản truy xuất.

## Phạm vi kiểm định

[Bảng kết quả theo văn bản](parser_checks_d6.csv) dùng [bản lưu ngày 3](source_checks_d3.csv) và [kết quả ngày 5](parser_d5.md). Báo cáo chi tiết tại máy nằm trong `data/processed/day6/20261220T113251Z-a2b9aecde9/completeness.json`.

| Phép kiểm | Kết quả |
| --- | --- |
| Danh mục và nguồn | Đủ 17 số hiệu, có đúng các tệp nguồn và thứ tự PDF đã chọn |
| Số điều, tính liên tục, thiếu hoặc trùng | 1.170/1.170 điều, trong đó 220 điều thuộc bản hợp nhất chỉ dùng đối chiếu |
| Ranh giới, phân cấp, mã băm, vị trí trang | 8.872 đoạn khớp với lần tách lại từ bản chữ, không có khoảng trống hoặc chồng lấn |
| Tái dựng | 17/17 chuỗi ghép khớp toàn bộ bản chữ đã chuẩn bị |
| Bảng lương và phụ lục địa bàn | 12 dòng, 24 giá trị tiền và 72 mục địa bàn khớp khi trích lại |
| Dấu hiệu chuyển tiếp | 7 tiêu đề điều, 43 đoạn tính cả các đoạn con |
| Phần dùng cho truy xuất | 7.237 đoạn có `embedding_text`, chưa tạo vector |
| Phần cần duyệt | 239 đoạn có cảnh báo đánh số và 13 đoạn chứa OCR, tất cả có `embedding_text=null` |

Lệnh kiểm tra xác minh chỉ mục gốc với manifest và mã băm từng tệp. Sau đó chương trình dựng lại bản chữ từ kết quả trích PDF và OCR đã lưu, đối chiếu bản đồ trang, kiểm tra các đoạn theo thứ tự, rồi tách lại để so sánh ranh giới và bảng. Lần kiểm định này còn đối chiếu riêng SHA-256 của 17 bản chữ, 17 tệp đoạn và 3 tệp bảng với [bảng ngày 5](parser_checks_d5.csv). Tất cả trùng khớp.

## Những giới hạn còn lại

- NĐ 145/2020 có hai tiêu đề khác nhau cùng ghi Chương XI. 234 đoạn liên quan được giữ lại để rà cùng một đoạn phụ lục chứa hai trang biểu mẫu OCR. NĐ 283/2026 có 5 đoạn ở Điều 1 cần kiểm tra do các điểm a–c đứng trước khoản 2 mà chưa thấy mốc khoản 1.
- Hai luật 52 và 57 năm 2026 được nhận dạng đến cấp điều. Cả 12 đoạn của chúng cần đối chiếu bản ảnh. Kết quả ghép chữ không đo độ chính xác ký tự OCR, bố cục ô gộp hay hiệu lực pháp lý từng khoản.
- Chạy lại cùng parser giúp phát hiện sai khác khi lưu và đọc dữ liệu. Để kiểm tra độc lập quy tắc tách, [ba mẫu chuẩn viết tay](../tests/fixtures/legal_parser.json) chỉ rõ loại đoạn, đường dẫn và nội dung mong đợi, bao gồm điều bổ sung, trích dẫn sửa đổi, đầu mục lặp ở phần tiếp theo, bảng, phụ lục và ngắt dòng CRLF. Các mẫu giả này chưa đại diện mọi bố cục trong 939 trang.

## 25 câu dự thảo về nghỉ và phép năm

Đợt `leave` có 22 nhóm tình huống, 9 câu dễ, 12 trung bình và 4 khó. Trong đó có 20 câu trả lời trực tiếp, 2 phép tính, 2 câu cần hỏi thêm và 1 câu ngoài thời gian hỗ trợ. Có 15 câu dùng một căn cứ, 7 câu cần nhiều căn cứ và 3 câu không yêu cầu truy xuất. Đã kiểm tra 23 mã căn cứ tạm theo đường dẫn và hiệu lực cấp văn bản.

Nguồn đối chiếu gồm [Bộ luật Lao động 2019](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=43), [Nghị định 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm) và [hướng dẫn tính phép khi làm chưa đủ 12 tháng](https://chinhsachonline.chinhphu.vn/lam-viec-chua-du-12-thang-tinh-ngay-nghi-phep-the-nao-84866.htm). Hai phép tính dùng `Decimal`, chỉ xét năm đầu chưa có ngày tăng thêm và kết quả nguyên ngày. Bộ kiểm tra không tự làm tròn.

Ba đợt có tổng cộng 75 câu dự thảo, tách riêng 22 câu thử. Đã so trùng văn bản chuẩn hóa và mã mẫu, đồng thời kiểm tra mã nhóm và họ diễn đạt giữa các đợt. Codex soạn nhãn. Gemini Web và Antigravity chỉ nhận tình huống giả về kiểm thử parser. Dữ liệu đánh giá vẫn được lưu riêng, chưa chia tập, chưa duyệt pháp lý hoặc kiểm tra trùng ngữ nghĩa toàn bộ.

## Chạy lại

CI dùng các mẫu giả. Kiểm định toàn bộ tại máy cần cả thư mục bản lưu và đầu ra ngày 5. Lệnh thứ ba cần thêm ba tệp nhãn và bản thử đã rà.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -X utf8 -m src.ingestion.completeness data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/raw/20261220T063505Z-021080f772/index.json
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_contract_block data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/eval/block_01_contract_probation.jsonl data/eval/pilot_d3/self_reviewed.jsonl --wages data/eval/block_02_wage_overtime.jsonl --leave data/eval/block_03_leave.jsonl
```

Bộ kiểm tra dừng khi phát hiện sai khác về cấu trúc hoặc dữ liệu. Các cảnh báo đã được đánh dấu đúng vẫn xuất hiện trong báo cáo. Ngày 6 chạy bằng CPU tại máy, tiêu thụ 0 CU Colab và 0 giờ GPU Kaggle.
