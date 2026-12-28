# Rà dẫn chiếu Ngày 20 và kiểm thử thời gian Ngày 21

Ngày đối chiếu 21/12/2026. [Bảng kết quả](reference_windows_d20.csv) có 209 lượt, 150 đích khác nhau. Mỗi lượt được nhận diện bằng mã phiên bản nguồn, vị trí và mã điều khoản đích. Giữ nguyên [đồ thị Ngày 8](backlog_review_d8.md) và kho v1. [Bộ tra cứu](../src/ingestion/dated_references.py) chọn nguồn đối chiếu theo ngày khi mở rộng dẫn chiếu.

## Kết quả tại ngày đối chiếu

Sau khi áp dụng [hiệu chỉnh cấp điều khoản Ngày 21](provision_review_d21.md), 18 lượt chuyển từ nhóm đích hết hiệu lực sang nhóm nguồn đã hết hiệu lực. Bảng bên dưới và CSV đã cập nhật. Số liệu quét 10 mốc ở phần kiểm thử ghi lại lần chạy trước hiệu chỉnh.

| Tình trạng | Lượt | Cách xử lý |
|---|---:|---|
| Nguồn dẫn đã hết hiệu lực | 50 | Dừng trước khi tra đích |
| Có bản để đối chiếu theo ngày | 66 | Trả mã bản, đường dẫn, mốc ngày và vị trí nếu có |
| Đích hết hiệu lực theo lịch đã ghi | 36 | Để trống bản chọn, không tự đổi sang điều cùng số của văn bản mới |
| Bãi bỏ hoặc hết hiệu lực theo điều khoản nguồn | 20 | Ghi nhận thao tác bãi bỏ |
| Sửa đổi, bổ sung | 15 | Dẫn về phần sửa đổi |
| Ngoại lệ hoặc loại trừ | 15 | Giữ ngữ cảnh phủ định |
| Dẫn chiếu lịch sử | 4 | Giữ nguồn tra cứu lịch sử |
| Tên văn bản được nhắc lại | 3 | Giữ thông tin nhận diện |

Trong 209 lượt có 152 lượt cần chọn bản theo thời gian và 57 lượt chỉ nêu quan hệ hoặc ngữ cảnh. Tại 21/12, 159 lượt còn nguồn đang hoạt động. Các mốc trong bảng theo dạng [bắt đầu, kết thúc), kể cả ngày bắt đầu. Ô kết thúc trống nghĩa là chưa ghi nhận ngày kết thúc. Sau 21/12/2026, bộ tra cứu dừng chọn bản ngoài kho nếu chưa có lần rà mới. Các quan hệ bãi bỏ, sửa đổi hay ngoại lệ vẫn được mô tả theo chính nguồn.

Đã kiểm tra mã băm văn bản và dấu hiệu điều, khoản hoặc điểm của [36 nguồn cũ](reference_sources_d8.csv) cùng các lời trích trong kho. [Danh mục mới](reference_sources_d20.csv) ghi 18 PDF có SHA-256 và một bản HTML của Chính phủ. Đã kiểm tra thêm 11 vị trí trong bản hợp nhất và lời trích sửa đổi. Vị trí tính theo ký tự từ 0 của đúng bản văn dùng để đối chiếu. Một số bản chỉ dẫn đến văn bản điều chỉnh thẩm quyền hoặc nội dung sửa đổi, kèm liên kết gốc trong `related_urls`.

Ví dụ, đối chiếu Điều 62 theo [bản hợp nhất 20 ngày 29/12/2022](https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-20-vbhn-vpqh-38891.htm) và [bản hợp nhất 171](https://datafiles.chinhphu.vn/cpp/files/vbpq/2026/10/171-vbhn-vpqh.signed.pdf) qua mốc 01/07/2025. Với bảy liên kết tới Nghị định 219/2025, dừng chọn bản cũ từ 05/12/2026 theo Điều 36 [Nghị định 393/2026](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-393-2026-nd-cp-470855.htm). Trường hợp có thể thuộc Điều 35 cần xem xét điều kiện chuyển tiếp riêng.

## Sửa lỗi điểm e khoản 3 Điều 57 Luật Việc làm 2013

Quan hệ này nằm trong kho, được kiểm tra riêng ngoài 209 lượt. Trước đây bản cũ có thể được chọn đến hết năm 2025. Đã áp dụng mốc sửa đổi ở khoản 2 Điều 139 và khoản 1 Điều 140 [Luật BHXH 2024](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm) cùng điều khoản thi hành và chuyển tiếp tại Điều 54–55 [Luật Việc làm 2025](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-viec-lam-119250711173403835.htm).

- Đến hết 30/06/2025, tra điểm cũ trong phạm vi luật có hiệu lực.
- Từ 01/07 đến hết 31/12/2025, tra chính xác điểm, khoản hoặc điều sẽ trả phần sửa đổi với mã và số văn bản thật. Khi thiếu nguồn sửa đổi, hệ thống dừng. BM25 loại bản cũ trước khi tính điểm, Qdrant lọc trước top-K, bộ kiểm chứng từ chối bản cũ. Đồ thị không tạo vòng từ văn bản sửa đổi tới chính nó.
- Từ 01/01/2026, không tự gia hạn điểm cũ hoặc suy diễn căn cứ chuyển tiếp.

Văn bản, vector và payload gốc không đổi. Quy tắc bổ sung chạy tại lúc truy vấn. Không cần tạo lại embedding cho bản v1. Mốc này là hiệu chỉnh riêng ở cấp điểm. Các điều khoản khác trong kho vẫn chủ yếu theo hiệu lực cấp văn bản.

## Kiểm thử và giới hạn trước hiệu chỉnh cấp điều khoản

- Đã đưa đủ 209 lượt qua bộ mở rộng với ngày bắt đầu hiệu lực tương ứng của từng nguồn. Đã kiểm tra 1.795 tổ hợp lượt và ngày, gồm các ngày sát mốc của nguồn và đích. Các phép thử kiểm tra việc thực thi bảng quy tắc. Nội dung pháp lý chưa được chuyên gia duyệt độc lập.
- Sáu câu thử E6a cho 180/180 kết quả đúng khoảng đã ghi ở BM25, Dense và Hybrid. Đã kiểm tra 143 lượt mở rộng, phục hồi 7/7 lượt vượt ngân sách. Sáu câu này không chạm liên kết ngoài kho nên phép kiểm tra 209 lượt được chạy độc lập.
- Trên 10 mốc của kho có 14.633 lượt chọn đích trong kho và 1.013 lượt chặn khỏi căn cứ tự động. So với [kết quả ban đầu](temporal_d20.md), một lượt từng chọn nhầm bản cũ được chuyển sang đối chiếu sửa đổi. Trong 1.013 lượt có 422 lượt tìm được bản để đọc, 204 lượt hết hiệu lực, 1 lượt chưa hiệu lực, 66 lượt vượt ngày rà và 320 lượt quan hệ ngữ cảnh. Đây là số lượt lặp qua nhiều ngày.
- `Expansion.reading_links` tách khỏi ngữ cảnh sinh câu trả lời. Nếu cần liên kết này để chứng minh nội dung, Baseline dừng trả lời. Để trích dẫn tự động cần kiểm tra nguyên văn, phạm vi và lịch sử điều khoản, rồi phát hành phiên bản kho có mã căn cứ tương ứng.
- 223 kiểm thử trong tám tệp liên quan đều đạt, gồm các ca trước, đúng và sau mốc, sửa riêng một điểm, văn bản chưa hiệu lực, lịch sử thiếu, khoảng qua nhiều phiên bản, đích thay đổi, thiếu ngày, chuyển tiếp và đa chủ đề. Toàn dự án đạt 650/650. Kiểm tra SHA-256 của các tập đánh giá v1 vẫn đạt.

## Tái lập

Từ thư mục dự án với kho và nguồn chuẩn hóa cục bộ, chạy các lệnh dưới đây. Thêm `--pdf-dir outputs/ref20` vào lệnh đầu để kiểm thêm PDF và vị trí trong bản hợp nhất nếu đã có các tệp cục bộ. Cần thêm hai tệp Công báo ghi trong [hướng dẫn Ngày 21](provision_review_d21.md). Ba tệp văn bản `l15c.txt`, `l15.txt` và `n112.txt` được tạo bằng `pdftotext -layout -enc UTF-8` từ phần Công báo 485 + 486 của bản 20, bản 171 và bản 08/BNV. Lệnh mặc định so sánh với CSV trong Git. Tùy chọn `--write` tái tạo CSV.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.utils.check_dated_references
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --tb=short tests/test_temporal_resolution.py tests/test_dated_references.py tests/test_reference_graph.py tests/test_reranker.py tests/test_baseline.py tests/test_indexes_and_analyzers.py tests/test_vector_store.py tests/test_verifier.py
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
```

Chạy E6a theo [hướng dẫn Ngày 20](temporal_d20.md). Hai lần chạy lại dùng RTX 3050 Laptop tại máy, đỉnh cấp phát 1.092 MiB, không tiêu CU Colab hay GPU Kaggle. Xem [nhật ký](../logs/compute_budget.csv).
