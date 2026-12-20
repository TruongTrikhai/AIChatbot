# Rà soát tồn đọng sau Ngày 8

Ngày 20/12/2026. Đầu vào là [đồ thị Ngày 8](reference_graph_d8.md) và 5 bộ nhãn cục bộ. Bản rà riêng giữ nguyên dữ liệu gốc để có thể so sánh trước và sau.

## Dẫn chiếu

Mỗi dòng trong [190 quyết định](reference_decisions_d8.csv) gắn với mã nguồn, vị trí và SHA-256 của chính lượt nhận diện. Trong 114 lượt chưa rõ đích và 76 lượt mơ hồ, **186 lượt đã có đích** và 4 lượt là tiêu đề được trích lại trong văn bản sửa đổi. Bốn tiêu đề được lưu dấu trong báo cáo, không tạo cạnh. Một lượt có thể nêu nhiều điều, khoản hoặc điểm.

| Căn cứ định vị | Lượt gốc | Liên kết sau tách |
|---|---:|---:|
| Kho chính | 25 | 34 |
| Đoạn được trích trong điều sửa đổi | 5 | 9 |
| Văn bản bổ sung | 156 | 200 |
| Tiêu đề trích lại | 4 | 0 |

[176 vị trí đích duy nhất](reference_anchors_d8.csv) có 26 mã trong kho, 9 vị trí trong lời trích và 141 vị trí trong [36 văn bản đối chiếu](reference_sources_d8.csv). Phần đối chiếu gồm cả 16 văn bản thiếu ban đầu. Cột `offset` tính bằng ký tự từ 0 trong văn bản đã chuẩn hóa của nguồn bổ sung hoặc chuỗi ghép từ các mảnh gốc của lời trích. Ví dụ, xem [Luật BHXH 2014](https://congbao.chinhphu.vn/van-ban/luat-so-58-2014-qh13-15355.htm) và [Bộ luật Lao động 2012](https://congbao.chinhphu.vn/van-ban/luat-so-10-2012-qh13-2771.htm) đối với các dẫn chiếu lịch sử. Hai điều lệ kèm nghị định năm 1995 được phân biệt với thân nghị định.

Đồ thị mới có 3.138 cạnh `resolved` trong kho và 209 cạnh `located` để tra cứu. Các cạnh `located` chỉ dẫn tới vị trí trong nguồn. Chúng không trả về `target_version_id` vì chưa xác nhận khoảng hiệu lực ở cấp điều khoản. Bảng mã cũ và văn bản chuyển từ PDF cũng có thể làm thay đổi cách trình bày. Không dùng bản tra cứu để trích nguyên văn tự động. Việc ánh xạ dựa trên bản gốc, tên, năm và ngữ cảnh sửa đổi, có thể cần hiệu chỉnh khi có bản hợp nhất hoặc lịch sử sửa đổi chi tiết hơn.

Ngày 20/12/2026, sau khi lọc nguồn còn hiệu lực theo danh mục, có 2.645 liên kết chọn được phiên bản, 177 liên kết chỉ để tra cứu và 1 liên kết bị chặn. Liên kết cuối đã có trong đồ thị gốc, từ khoản 2 Điều 139 Luật BHXH 2024 đến điểm e khoản 3 Điều 57 Luật Việc làm 2013. Danh mục không có phiên bản đích phù hợp ngày này. Hai lần dựng cho cùng SHA-256 `5af8449b7667b7e46487571ec9887050165674f14f66e724107663c02ceb60c1`.

## OCR

[Nhật ký 20 ảnh](ocr_review_d8.csv) ghi mã băm ảnh, phương pháp đọc và mã băm bản rà. Cột độ tương đồng đo sự trùng khớp chuỗi từ giữa Tesseract và bản chép mới bằng SequenceMatcher. Chỉ số này không đo độ chính xác pháp lý. Đã xem từng ảnh và kiểm tra số hiệu, mốc ngày, thứ tự điều và các danh sách sửa đổi.

- [Luật 52/2026/QH16](https://vanban.chinhphu.vn/?docid=220665&orggroupid=1&pageid=27160) và [Luật 57/2026/QH16](https://vanban.chinhphu.vn/?classid=1&docid=220671&pageid=27160&typegroupid=3) có 18 trang. Bản rà lưu 8 điều cùng 4 phần mở đầu hoặc ký tên. Mốc hiệu lực đọc trên hai ảnh cuối là 01/03/2027.
- Phụ lục I Nghị định 145/2020 có trang mục lục và hai trang biểu mẫu xoay ngang. Đã lưu nội dung và cấu trúc 27 cột của mẫu 01/PLI và 14 cột của mẫu 02/PLI.

13 khối được gắn `ai_image_checked`. Chúng được lưu riêng với `retrieval_eligible=false`. Các điều chưa đến ngày áp dụng, phần mở đầu và chữ ký thuộc siêu dữ liệu, biểu mẫu cần giữ bố cục bảng. Bản rà chưa được con người xác nhận từng chữ.

## Nhãn và căn cứ

Gemini và Claude qua Antigravity đã nhận lần lượt từng nhóm câu giả lập, đáp án và đoạn căn cứ. Mỗi mô hình trả đủ 130 nhận xét. Có 52 câu bị ít nhất một mô hình đánh dấu. Đã ghi lý do xử lý từng cảnh báo, bổ sung ngữ cảnh cho 48 câu, làm rõ 3 đáp án và kiểm tra lại 53 câu. Một cảnh báo liên quan đến giới hạn thời gian được kiểm tra bằng danh mục phạm vi của dự án.

Các nhãn gốc dùng mã cấp điều hoặc khoản. Bản rà thêm `supporting_version_ids` để hiển thị các điểm con hoặc câu dẫn, giữ nguyên tiêu chí tính điểm gốc. Có 141 mã bắt buộc và 64 mã hỗ trợ, tổng cộng 204 mã khác nhau. Đã kiểm tra đủ mã theo ngày áp dụng. Trạng thái `ai_reviewed` và `human_approved=false` phân biệt rà bằng mô hình với duyệt pháp lý độc lập.

## Chạy lại

Chạy từ thư mục gốc với Python, Poppler và Pandoc. Giữ bản Ngày 5, 7, 8 cùng bộ nhãn và bản rà tại máy. Tùy chọn `--download` ở lệnh đầu dùng cho bộ nhớ đệm trống. Khi dùng dữ liệu đã lưu, bỏ tùy chọn đó. Bộ kiểm tra từ chối tệp khác SHA-256, kể cả khi HTML nguồn thay đổi.

```powershell
python -m src.ingestion.reference_sources outputs/backlog data/processed/backlog/sources --download
python -m src.ingestion.review_references data/processed/day8/20261220T115701Z-849f51d67f/reference_graph.json data/processed/day7/20261220T114303Z-2abf2a441e/chunks.jsonl data/processed/backlog
python -m src.utils.check_ocr_review data/processed/day5/20261220T112146Z-d27032bfb0 data/raw/20261220T063505Z-021080f772 data/processed/backlog/ocr_review.jsonl
$drafts = (Get-ChildItem data/eval/block_0*.jsonl | Sort-Object Name).FullName
python -m src.utils.check_ai_review data/processed/backlog/reference_graph.json data/eval/review_d8/ai_reviewed.jsonl @drafts
python -m pytest -q
```

Lệnh kiểm tra nhãn và OCR xác minh các bản rà đã có. Chúng không gọi mô hình hoặc tái tạo nội dung riêng tư. Trang `data/eval/review_d8/review.html` tại máy hiển thị từng câu, đoạn căn cứ và lịch sử cảnh báo. Mở đồ thị bằng `ReferenceGraph.load(Path("data/processed/backlog/reference_graph.json"))`. Các phép thử công khai sử dụng dữ liệu giả lập. Sổ ngân sách ghi lượt kiểm tra CPU cuối, không sử dụng GPU Kaggle hoặc CU Colab.
