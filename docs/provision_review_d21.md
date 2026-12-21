# Ngày 21 · Hiệu lực điều khoản, dẫn chiếu và chuyển tiếp

Đối chiếu ngày 21/12/2026. Đã hiệu chỉnh 28 khoảng truy xuất trong kho v1, kiểm tra 43 đoạn chuyển tiếp và mở được phần xem trước cho 66 dẫn chiếu có bản theo ngày. Kho chứa 7.540 phiên bản, 7.584 mảnh. Việc kiểm hết mã và thời điểm trong kho không xác nhận toàn bộ lịch sử pháp lý của 7.540 phiên bản.

## Hiệu lực từng phần

[Bảng quy tắc](../src/ingestion/amendments.py) dùng khoảng có ngày đầu, loại ngày cuối. Áp dụng cho BM25, Dense trước top-K, tra cứu chính xác, đồ thị và bộ kiểm chứng. Chỉ mục gốc giữ nguyên.

| Nguồn đối chiếu | Hiệu chỉnh |
|---|---|
| [Luật 41/2024, Điều 139–140](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm) | Từ 01/07/2025, tra đúng sáu phần sửa đổi ở các điều 42, 43, 44, 49 và 53 Luật 84/2015 cùng một điểm ở Điều 57 Luật 38/2013 đã xử lý trước đó. Trả mã nguồn sửa đổi thật, dừng khi thiếu bản thay thế. |
| [Bộ luật Lao động hợp nhất 18/VBHN-VPQH](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-18-vbhn-vpqh-468971.htm) | Ngừng dùng bản cũ của điểm a khoản 2 Điều 59 và khoản 3 Điều 61 từ 01/01/2026, khoản 1 Điều 139 từ 01/07/2026. Thêm vị trí tra khoản 8a Điều 154. Bản hợp nhất chỉ dùng để đọc. |
| [Nghị định 283/2026, Điều 66](https://xaydungchinhsach.chinhphu.vn/nghi-dinh-283-2026-nd-cp-quy-dinh-xu-phat-vi-pham-hanh-chinh-linh-vuc-lao-dong-bhxh-119260717170445787.htm) và [311/2026](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-311-2026-nd-cp-470244.htm) | Giữ riêng 7 phiên bản thuộc khoản 2 Điều 61 và khoản 11 Điều 63 trước 26/09/2026. Khoản 2 Điều 61 có hai chức danh chung một đoạn. Hệ thống dừng với cả đoạn trong khoảng chưa tách được, có thể bỏ sót phần áp dụng riêng cho Cục trưởng Cục Việc làm. |
| [Nghị định 371/2026](https://vanban.chinhphu.vn/?docid=219635&pageid=27160) | Dùng mốc 15/11/2026 cho 11 phiên bản ở điểm e, g, h khoản 2 Điều 7 và Điều 14 Nghị định 283/2026. |

## Phần chưa đủ căn cứ tự động

- [Luật 52/2026](https://vanban.chinhphu.vn/?docid=220665&orggroupid=1&pageid=27160) và [Luật 57/2026](https://vanban.chinhphu.vn/?classid=1&docid=220671&pageid=27160&typegroupid=3) có mốc 01/03/2027. Trước khi có bản mới được kiểm tra, từ mốc này tạm giữ 183 phiên bản đang truy xuất được hôm trước, gồm các phần bị sửa, lời trích cũ và một số tiêu đề có danh sách thay đổi. Đây là số phiên bản bị giữ trong hệ thống. Đã kiểm lại 8 điều OCR, 4 khối siêu dữ liệu và 1 biểu mẫu. Không dùng 13 khối làm trích dẫn. Khi truy vấn từ mốc này, Dense đọc thêm các mã phiên bản để áp dụng bộ lọc trên chỉ mục cũ.
- [209 lượt dẫn chiếu](reference_windows_d20.csv) có 50 lượt nguồn không còn hiệu lực, 36 lượt đích hết hiệu lực, 57 lượt quan hệ ngữ cảnh và 66 lượt có bản đọc. Trong báo cáo cũ 18 lượt của Luật 84/2015 đã được tính vào nhóm đích hết hiệu lực. Nay dừng ở chính phiên bản nguồn cũ.
- `Expander.review_sources(result)` trả liên kết và đoạn xem trước tối đa 500 ký tự từ đúng vị trí trên văn bản đã kiểm mã băm. 66 lượt trên và 5 lượt đến bản hợp nhất Bộ luật Lao động cho 74 đoạn xem trước vì hai lượt phải ghép nhiều nguồn. Xem trước có thể dừng giữa câu hoặc chứa số chú thích. Không đưa các đoạn này vào ngữ cảnh sinh hay lấy làm chứng cứ tự động. Nếu cần căn cứ bổ sung, Baseline có thể trả `review_urls` kèm lý do dừng.
- [300 nhãn đánh giá](freeze_d18.md) vẫn do AI rà. Kiểm tra tính toàn vẹn bằng SHA-256 không thay thế chuyên gia duyệt độc lập. Giữ nguyên các tập khóa, không gửi nội dung ra ngoài.

## Xử lý chuyển tiếp

[Sổ 43 đoạn](transition_rules_d21.csv) gồm 6 tiêu đề và 37 đoạn nội dung. Kiểm tra nguồn, mã, văn bản, ngày và mảnh theo đúng phiên bản. Có thể yêu cầu trích trực tiếp một khoản, chẳng hạn “Trích nguyên văn khoản 14 Điều 141 Luật Bảo hiểm xã hội 2024”. Hệ thống chỉ trả nội dung khi xác nhận được trọn đoạn.

[Quy tắc](../src/rag/transitions.py) dùng dữ kiện do bên gọi xác nhận cho chín dạng tình huống. Phân biệt thời điểm nộp, trạng thái hồ sơ ở mốc đổi luật, thời điểm hành vi kết thúc, thời điểm ra quyết định và thời điểm xem xét. Trường hợp trợ cấp thất nghiệp có thể cần cả [Điều 55 Luật Việc làm 2025](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-viec-lam-119250711173403835.htm) và [Điều 43 Nghị định 374/2025](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-374-2025-nd-cp-468724.htm). Chỉ trả nguyên văn khi yêu cầu trích. Khi người dùng cần kết luận cá nhân, giữ riêng `transition_citations`, không tự quyết định quyền hưởng. Dữ kiện thiếu dẫn tới hỏi lại hoặc dừng.

```python
from datetime import date
from src.rag.query_router import Facts
from src.rag.transitions import Case

facts = Facts(transition=Case(
    "unemployment_claim", occurred_on=date(2025, 12, 18), pending_at_change=True
))
# Với Baseline đã nạp kho cục bộ
result = pipeline.run("Trích quy định chuyển tiếp về trợ cấp thất nghiệp",
                      date(2026, 12, 21), facts=facts)
```

Các nhánh trên chưa bao phủ mọi cách diễn đạt hoặc tự suy ra toàn bộ điều kiện của 37 đoạn. Đoạn không có quy tắc riêng vẫn cần người xem khi áp dụng cho hồ sơ.

## Rà lại nguồn theo từng bản

[Sổ rà nguồn](../configs/reference_reviews.json) theo dõi 24 mã bản. Workflow hằng tuần kiểm tra mã băm danh mục và cảnh báo quá hạn. Sổ ban đầu có mốc 21/12/2026. Một bản chỉ được chọn cho ngày áp dụng đến hết mốc đã rà. Với nguồn ghép, lấy mốc sớm nhất của các thành phần. Ngày tải tệp và ngày chạy CI không kéo dài mốc này.

Sau khi đối chiếu nội dung từng điều và quyết định không có thay đổi, dùng `python -m src.ingestion.reference_reviews --record path/to/reviews.json` với danh sách JSON. Mỗi phần tử ghi `edition`, `previous`, `reviewed_on`, `source` là đường dẫn Chính phủ, `reviewer`, `basis` và `outcome` bằng `unchanged_after_provision_review`. Lệnh kiểm tra cấu trúc, thứ tự, ngày và mã băm, không tự xác thực kết luận của người rà. Nếu nguồn thay đổi, cập nhật lịch sử điều khoản và kiểm thử trước khi dùng lại. Khởi động lại tiến trình đang chạy để nạp sổ mới.

## Kết quả và cách tái lập

- 683 kiểm thử đạt. 10 cặp câu hỏi thử với dữ kiện xác nhận đã kiểm tra cả trả nguyên văn và dừng kết luận. 14 lượt tra chính xác trước và đúng ngày thay đổi cho 7 cặp mới/cũ đều đạt.
- Đối chiếu 20 PDF, 36 nguồn chuẩn hóa, 209 lượt qua mở rộng và 1.795 tổ hợp dẫn chiếu với ngày. Hai tệp Công báo bổ sung là phần đầu [Nghị định 142/2025](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-142-2025-nd-cp-45154.htm) và [Nghị định 104/2022](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-104-2022-nd-cp-38392.htm). Lưu ở `outputs/ref20` với tên `n142cb.pdf` và `n104cb.pdf`. Dùng `pdftotext -layout -enc UTF-8` để xuất tệp .txt cùng tên. Mã băm nằm trong chương trình kiểm tra. Cần bộ nguồn cục bộ các ngày trước để chạy các phép kiểm tích hợp.
- E6a đạt 180/180 lượt đúng khoảng theo kho, phục hồi 7/7 lượt vượt ngân sách. Quét 14 mốc cho 24.840 lượt có đích và 1.680 lượt bị chặn, gồm 1.634 lượt để đối chiếu, 15 lượt hiệu lực riêng và 31 lượt liên quan văn bản tương lai. Không so trực tiếp với lần quét 10 mốc. Số liệu không đo độ đúng về nội dung câu trả lời hoặc mức tăng Recall trên Dev. Hai lần chạy lại dùng RTX 3050 Laptop, 0 CU Colab và 0 giờ Kaggle.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.ingestion.reference_reviews --warn
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_dated_references --pdf-dir outputs/ref20
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_provisions
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_ocr_review data/processed/day5/20261220T112146Z-d27032bfb0 data/raw/20261220T063505Z-021080f772 data/processed/backlog/ocr_review.jsonl
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
.\.venv\Scripts\python.exe -X utf8 -m pytest -q
```

Lệnh E6a và yêu cầu môi trường nằm trong [báo cáo Ngày 20](temporal_d20.md).
