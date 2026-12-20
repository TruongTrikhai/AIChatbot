# Ngày 9 · Phát hiện thay đổi và rà bảo hiểm thất nghiệp

Ngày 20/12/2026. Đã chạy [bộ so sánh](../src/ingestion/updater.py) trên hai lần phân tích Ngày 5. Đầu vào mỗi lượt có 17 văn bản, 8.600 khối điều, khoản và điểm. Phạm vi bao gồm bản hợp nhất và các khối đang giữ riêng, rộng hơn tập truy xuất Ngày 7. Mọi kết quả chỉ dùng để kiểm duyệt.

## So sánh và hàng đợi

| Thử nghiệm | Kết quả |
|---|---|
| So một bản với chính nó | Hàng đợi trống |
| Hai lần phân tích cùng nguồn | 8 khối đổi ranh giới, 0 sửa đổi nội dung toàn văn |
| Mô phỏng thay đổi khoản 3 Điều 39 Luật Việc làm 2025 | Đúng 1 khoản được đánh dấu `modified` |
| Lặp lại mô phỏng | Cùng mã băm hàng đợi, thư mục độc lập |

[Bảng kết quả và mã băm](update_checks_d9.csv) ghi bốn lượt cuối. Kiểm tra khác biệt của hai lần phân tích cho thấy dòng xác nhận thông qua luật đã chuyển từ điều hoặc khoản cuối sang phần ký tên của bốn văn bản. Các khối được ghi `resegmented` vì toàn văn của từng tài liệu vẫn khớp theo SHA-256. Đây là kết quả so sánh hai lần tách cùng nguồn, không phải kết luận về các thay đổi pháp luật mới ngoài kho.

Bộ so sánh kiểm tra mã băm tệp, số khối, vị trí, nội dung và khả năng dựng lại văn bản. Mỗi `provision_id` được so bằng `content_hash` trước khi chia mảnh. Sửa một điểm không tự tạo thêm bản sửa cho phần dẫn của khoản và điều cha. Những khối không có mã điều khoản như phụ lục có khóa cấu trúc riêng. Dịch chuyển số trang hoặc vị trí ký tự đơn thuần không sinh yêu cầu duyệt nội dung. Nếu đổi số điều, hệ thống có thể báo một lần mất mã cũ và một lần xuất hiện mã mới. Người duyệt xác định quan hệ kế thừa.

Mỗi lần chạy tạo thư mục riêng trong `data/processed/day9`. Tệp `review_queue.jsonl` lưu mã đích, kiểu thay đổi, vị trí, mã băm và phần chữ thay đổi nếu có. Báo cáo `report.json` ghi mã băm đầu vào, số lượng theo loại và mã băm hàng đợi. Tất cả mục bắt đầu ở `pending_human_review`. Chế độ mô phỏng chỉ chèn dấu thử vào bản sao trong bộ nhớ. Công cụ không tự gán ngày hiệu lực, tạo phiên bản chính thức hoặc ghi vào chỉ mục truy xuất.

## Nguồn lịch sử

Đã kiểm tra [Nghị định 28/2015/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-28-2015-nd-cp-8733.htm) và [Nghị định 61/2020/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-61-2020-nd-cp-31455.htm) từ Công báo. [Danh sách nguồn](unemployment_sources_d9.csv) lưu mã băm của PDF và văn bản trích. Poppler có cảnh báo khôi phục bảng tham chiếu PDF. Lần trích lại cho cùng mã băm và đủ chuỗi số điều.

Chỉ mục đối chiếu có 42 và 4 điều, loại phần biểu mẫu đánh số lại, kèm 16 liên kết sửa đổi tới cấp điều và 7 liên kết bãi bỏ tới cấp khoản. Khoảng hiệu lực cấp văn bản có cận trên loại trừ là 01/01/2026 theo Điều 45 [Nghị định 374/2025/NĐ-CP](https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-374-2025-nd-cp-468724.htm). Điều 41 Nghị định 28 phân biệt ngày có hiệu lực và ngày thực hiện chế độ. Chỉ mục này chưa hợp nhất các lần sửa đổi theo từng khoản và chưa được bật truy xuất. Danh mục chính giữ nguyên 17 văn bản.

## Bộ nhãn thứ sáu

25 câu giả lập thuộc 22 nhóm tình huống, gồm 17 câu hiện hành, 7 câu lịch sử, 1 câu ngoài phạm vi thời gian. Trong đó có 22 câu trả lời trực tiếp, 2 câu cần hỏi lại và 1 câu cần từ chối. Các cặp cùng tình huống dùng chung mã nhóm. Bộ kiểm tra xác nhận 34 mã căn cứ riêng của đợt này, kể cả điểm con và hai phía mốc 01/01/2026. Các câu lịch sử chỉ sử dụng căn cứ trực tiếp từ [Luật Việc làm 2013](https://vanban.chinhphu.vn/?docid=171410&pageid=27160). Câu chuyển tiếp đối chiếu Điều 54 và Điều 55 [Luật Việc làm 2025](https://congbao.chinhphu.vn/van-ban/luat-so-74-2025-qh15-45562.htm).

Gemini và Claude qua Antigravity trả đủ 50 nhận xét và không gắn cờ câu mới. Tổng cộng có 155 nhãn với 175 mã căn cứ bắt buộc. Kết quả vẫn ở `ai_reviewed`, chưa duyệt pháp lý độc lập và chưa chia tập. Câu hỏi, nội dung rà chéo và tệp nguồn nằm cục bộ. Bài kiểm tra công khai dùng dữ liệu giả lập. Không dùng CU Colab hoặc GPU Kaggle.

## Chạy lại trên máy có dữ liệu

Chạy từ thư mục gốc. Cần Poppler trong PATH cho bước trích nguồn lịch sử. Thêm `--download` vào lệnh lịch sử nếu chưa có bản lưu.

```powershell
$old = "data/processed/day5/20261220T111803Z-9001e4db71/report.json"
$base = "data/processed/day5/20261220T112146Z-d27032bfb0/report.json"
python -m src.ingestion.updater $base --after $base
python -m src.ingestion.updater $old --after $base
python -m src.ingestion.updater $base --simulate-clause 74-2025-QH15_D39_K3
python -m src.ingestion.unemployment_history
$drafts = (Get-ChildItem data/eval/block_0*.jsonl | Sort-Object Name).FullName
$chunks = "data/processed/day7/20261220T114303Z-2abf2a441e/report.json"
python -m src.utils.check_contract_block $base $drafts[0] data/eval/pilot_d3/self_reviewed.jsonl --wages $drafts[1] --leave $drafts[2] --termination $drafts[3] --chunks $chunks --social-insurance $drafts[4] --unemployment-insurance $drafts[5]
python -m src.utils.check_ai_review data/processed/backlog/reference_graph.json data/eval/review_d9/ai_reviewed.jsonl @drafts
python -m pytest -q
```

Hai trang xem kết quả cục bộ của đợt này là `data/processed/day9/review.html` và `data/eval/review_d9/review.html`. Các lệnh kiểm tra không gửi lại dữ liệu cho mô hình.
