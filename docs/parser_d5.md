# Ngày 5 · Tách đủ danh mục và gán nhãn lương, làm thêm giờ

Ngày 20/12/2026, lượt `20261220T112146Z-d27032bfb0` xử lý **17/17 văn bản** từ 19 PDF, tổng cộng 939 trang của [bản lưu ngày 3](source_checks_d3.csv). Cả 17 bản đều ghép lại đúng từng ký tự của `prepared.txt`. Phép thử này kiểm tra quá trình tách và lưu đoạn. Độ chính xác khi đọc PDF, nhất là chữ OCR, cần được đánh giá riêng.

## Phạm vi và kết quả

[Bảng kiểm tra từng văn bản](parser_checks_d5.csv) ghi số lượng và SHA-256. Có 8.872 đoạn, gồm 1.170 điều (trong đó có 220 điều của bản hợp nhất dùng để đối chiếu), 4.061 khoản, 3.369 điểm, 15 phụ lục và các đoạn tiêu đề, mở đầu, chữ ký. Bốn luật có lớp chữ bổ sung 351 điều.

| Văn bản bổ sung | Điều | Khoản | Điểm | Điều có tiêu đề chuyển tiếp |
| --- | ---: | ---: | ---: | --- |
| BHXH 2024 | 141 | 543 | 359 | 141 |
| Việc làm 2025 | 55 | 200 | 142 | 55 |
| Việc làm 2013 | 62 | 171 | 99 | 60 |
| An toàn, vệ sinh lao động 2015 | 93 | 358 | 201 | — |
| 52/2026/QH16 | 6 | Chưa tách | Chưa tách | — |
| 57/2026/QH16 | 2 | Chưa tách | Chưa tách | — |

- Đã nhận diện khoản 1 Điều 7 Luật ATVSLĐ dù PDF thiếu khoảng trắng sau số. Quy tắc chỉ áp dụng ở đúng vị trí đó và giữ nguyên chữ nguồn. Phần xác nhận Quốc hội thông qua luật được tách khỏi điều cuối.
- Cờ `transition` nhận diện 7 điều có tiêu đề “Quy định chuyển tiếp” hoặc “Điều khoản chuyển tiếp” và các đoạn con. Bốn điều còn lại thuộc NĐ 283/2026, 12/2022, 159/2025 và 374/2025. Cần đọc riêng các ngoại lệ nằm trong điều có tên khác trước khi quyết định hiệu lực từng khoản.
- Ba tệp `tables.json` của NĐ 74/2024, 293/2025 và 399/2026 lưu 12 dòng lương tháng và giờ từ khoản 1 Điều 3, cùng khoảng hiệu lực cấp văn bản. Kiểm tra đủ bốn vùng theo thứ tự, đơn vị, cách phân tách hàng nghìn và thứ tự giảm của từng cột. Phụ lục được giữ thành 4 mục theo vùng và hai nhóm 34 mục theo địa bàn. Mỗi dòng và mục có chữ gốc, mã băm, khoảng ký tự và chỉ mục trang theo [quy ước ngày 4](parser_d4.md). Chưa tự động xác định vùng từ địa chỉ.

## Các đoạn cần đối chiếu

**252 đoạn** có `needs_review=true` và `embedding_text=null`. Hai cảnh báo đánh số ngày 4 vẫn ảnh hưởng 239 đoạn ở NĐ 145/2020 và 283/2026. 13 đoạn còn lại chứa kết quả OCR.

- Hai luật dạng ảnh có 9 trang mỗi luật. Đã đối chiếu vị trí bắt đầu của 6 điều Luật 52 trên các trang 1, 4, 6, 8, 8, 9 và 2 điều Luật 57 trên các trang 1, 9. Văn bản sửa đổi có trích nguyên điều khác. OCR sai một số dấu tiếng Việt, dấu ngoặc và số khoản nên chỉ tách đến cấp điều. Cả 12 đoạn của hai luật gồm cả mở đầu và chữ ký được giữ để rà.
- Hai biểu mẫu ở trang PDF 16–17 phần Công báo thứ hai của NĐ 145/2020 được xoay 90° theo chiều kim đồng hồ trước khi đọc. Cả hai nằm trong một đoạn Phụ lục I. Cần đối chiếu ảnh gốc để xác nhận ô gộp và quan hệ giữa các cột.

## Tái lập tại máy

Cài các gói CPU trong `requirements-lock.txt`. Cần có `pdftotext`, `pdftoppm` và `tesseract` trên PATH. Lượt này dùng Tesseract 5.5.2, ảnh xám 260 dpi, PSM 6 cho luật và 11 cho biểu mẫu. Đặt [mô hình tiếng Việt của Tesseract](https://github.com/tesseract-ocr/tessdata_best/blob/main/vie.traineddata) vào `outputs/day5/vie.traineddata`. Mã băm yêu cầu là `b6b49293d95d0b6dbd8780174627e82c75be957b6f4ed9862155540d6b00bb45`.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.ingestion.parse_snapshot data/raw/20261220T063505Z-021080f772/index.json --ocr-dir outputs/day5
```

Cần bản lưu có `--supplements`. Bỏ `--ocr-dir` để chạy lại phạm vi ngày 4. Khi chạy đủ danh mục, chỉ dùng thư mục có `report.json` trong `data/processed/day5/`. Mỗi lần chạy tạo mã mới. Tệp `*.ocr.txt` lưu kết quả đọc từng trang, còn `pages.json` đánh dấu trang OCR. Nếu PDF ảnh đổi mã băm, phải rà lại vị trí trang trước khi dùng quy tắc này. Hai lần chạy tại máy cho cùng mã băm bản chữ đã chuẩn bị ở cả 17 văn bản. Lượt sau điều chỉnh ranh giới chữ ký của bốn luật có lớp chữ.

## 25 nhãn dự thảo về lương và làm thêm giờ

Codex soạn 25 tình huống giả lập thuộc 25 nhóm, gồm 9 dễ, 12 trung bình, 4 khó. Có 21 câu trả lời trực tiếp, 1 phép tính, 2 câu cần hỏi thêm và 1 câu ngoài phạm vi thời gian. Căn cứ gồm [Bộ luật Lao động](https://congbao.chinhphu.vn/tai-ve-van-ban-so-45-2019-qh14-30232-29070?format=pdf#page=39), [Nghị định 145/2020](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732.htm) và hai bảng lương vùng đúng kỳ trong [danh mục](../configs/legal_manifest.yaml).

- Đã kiểm tra 27 ID căn cứ tạm khác nhau về đường dẫn và hiệu lực cấp văn bản. Có 15 câu dùng một căn cứ, 7 câu dùng nhiều căn cứ và 3 câu không yêu cầu truy xuất. Phép tính dùng `Decimal` để kiểm tra tiền làm thêm ban ngày vào ngày nghỉ hằng tuần cho người hưởng lương thời gian.
- Cả hai đợt có 50 câu, không tính 22 câu thử. Không phát hiện trùng câu sau chuẩn hóa hoặc trùng mã mẫu giữa các đợt. Cần duyệt nội dung pháp lý và rà trùng ngữ nghĩa trước khi chia tập. Tất cả còn ở trạng thái `draft`, `unassigned`.
- Gemini Web và Antigravity góp ý ca kiểm thử bằng đề bài giả. Các câu đánh giá và dữ liệu trích xuất lưu ngoài Git. Hai lần chạy parser dùng CPU tại máy, tổng 0 CU Colab và 0 giờ GPU Kaggle.

Kiểm tra cả hai đợt bằng lệnh sau. Nếu chạy lại parser, thay đường dẫn báo cáo bằng đường dẫn mới.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_contract_block data/processed/day5/20261220T112146Z-d27032bfb0/report.json data/eval/block_01_contract_probation.jsonl data/eval/pilot_d3/self_reviewed.jsonl --wages data/eval/block_02_wage_overtime.jsonl
```
