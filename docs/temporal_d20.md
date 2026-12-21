# Ngày 20 · Chọn phiên bản theo thời điểm áp dụng

Ngày 21/12/2026 · E6a bật lọc thời gian trên kho v1. Sáu câu thử tự soạn cho ra **180/180 lượt truy xuất đúng khoảng hiệu lực đã ghi trong kho**. Kết quả kiểm tra việc chọn phiên bản. Độ liên quan, độ đủ căn cứ và chất lượng câu trả lời cần được đánh giá riêng.

> **Cập nhật sau rà soát** · Xem [kết quả chạy lại và kiểm thử Ngày 21](reference_review_d20.md). Một lượt trước đây trỏ nhầm về điểm cũ được chuyển sang tra cứu văn bản sửa đổi. Sau sửa có 14.633 lượt chọn được đích trong kho và 1.013 lượt giữ ngoài căn cứ tự động.

## Kết quả chạy tại máy trước khi rà soát

| Kiểm tra | Kết quả |
|---|---:|
| BM25 với tokenizer whitespace, 6 câu × top 10 | 60/60 |
| Dense BGE-M3 qua Qdrant, 6 câu × top 10 | 60/60 |
| Hybrid RRF, 6 câu × top 10 | 60/60 |
| Lượt bổ sung ở trang đầu, kiểm cả hai đầu khoảng | 143 |
| Lượt vượt ngân sách đã ghép lại đủ từ trang sau | 7/7 |
| Lượt dẫn chiếu có đúng đích và ngày trong phép quét đồ thị | 14.634 |
| Lượt không đủ điều kiện chọn phiên bản đích, đã chặn | 1.012 |

Các con số tính theo lượt. Cùng một đoạn hoặc quan hệ có thể xuất hiện nhiều lần. [Sáu câu thử](../src/utils/check_e6a.py) gồm hai cặp ngày ở ranh giới 2025–2026 và 2026–2027, một khoảng trong tháng 2/2026 và một câu hỏi BHTN cùng BHXH vào tháng 2/2025. Câu cuối chỉ giữ phần BHTN theo phạm vi [manifest](../configs/legal_manifest.yaml).

Đã quét các nguồn còn hiệu lực tại từng mốc trong 10 mốc thay đổi của kho gồm 7.584 đoạn và 7.540 phiên bản. Có hai lý do chặn.

- **1.009 lượt** thuộc [209 dẫn chiếu ngoài kho](backlog_review_d8.md) đã xác định vị trí nhưng chưa xác minh phiên bản theo thời gian. Các quan hệ `located` không cấp mã phiên bản làm căn cứ.
- **3 lượt** cùng liên quan đến cạnh từ `41-2024-QH15_D139_K2_v1` đến `38-2013-QH13_D57_K3_de`. Kho chỉ có một phiên bản đích với `valid_to = 2026-01-01`. Tại các mốc 01/01/2026, 10/09/2026 và 01/01/2027, hàm trả `no_effective_version`. Không tự gán điều khoản thay thế.

## Quy tắc xử lý

1. [Bộ phân giải thời gian](../src/rag/temporal.py) lưu riêng ngày hỏi, ngày sự kiện hoặc hai đầu sự kiện và ngày áp dụng. Nếu không có dấu hiệu hỏi về một thời điểm khác, hệ thống dùng ngày hỏi. Ngày áp dụng được xác nhận riêng qua `Facts` có thể khác ngày xảy ra sự kiện. Ngày không hợp lệ, mâu thuẫn hoặc thiếu dữ kiện quan trọng dẫn tới yêu cầu làm rõ. Ngày hỏi vẫn dùng để kiểm tra độ mới của nguồn.
2. Khoảng sự kiện và phạm vi hỗ trợ của từng chủ đề gồm cả hai đầu. Với một giai đoạn, ngày áp dụng là ngày đầu. [BM25](../src/rag/bm25.py) lọc trong SQL và [Dense](../src/rag/dense.py) lọc bằng payload trước top-K. Cùng điều kiện `valid_from <= event_start` và `valid_to is None or event_end < valid_to` áp dụng cho tra cứu chính xác. Một ngày đơn lẻ có hai đầu trùng nhau.
3. [Bộ định tuyến](../src/rag/query_router.py) nhận mốc từ manifest và từ các phiên bản trong kho khi chạy [Baseline](../src/rag/baseline.py). Nếu khoảng đi qua mốc thay đổi, trả danh sách giai đoạn. Với khoảng trích từ câu hỏi, yêu cầu chọn giai đoạn. Với khoảng đã xác nhận qua dữ kiện, tạm dừng kết luận chung. Cách làm thận trọng này có thể dừng cả khi thay đổi chỉ liên quan đến văn bản khác.
4. Mỗi chủ đề được kiểm tra riêng. Khi có phần ngoài phạm vi, chỉ gửi phần tách được để tìm nguồn. Với phần bị tắt hoặc ngoài thời gian hỗ trợ, lọc thêm nhãn chủ đề được giữ lại trước khi xếp hạng và khi mở rộng. Trả lý do trong `excluded_topics`, `excluded_domains` và `scope_note`. Nếu không tách được an toàn, hỏi lại. Bản trích một đoạn dừng nếu tài liệu không bao phủ các chủ đề cần trả lời.
5. [Đồ thị](../src/ingestion/reference_graph.py) chọn phiên bản theo mã điều khoản và ngày tại từng bước. Khi có quy tắc chuyển tiếp do bên gọi xác nhận, [bộ mở rộng](../src/rag/expansion.py) giữ nguyên văn quy tắc cùng đích lịch sử, ghi hai ngày và tính cả hai phần vào ngân sách. Nếu quá dài, cả hai được chuyển sang trang xem xét riêng. Baseline chưa tự giải thích quy tắc chuyển tiếp và sẽ dừng khi cần diễn giải.

## Giới hạn và tái lập

[Kho v1](corpus_d10.md) chủ yếu phản ánh hiệu lực cấp văn bản. Hiện mỗi mã điều khoản trong kho có một phiên bản. Kiểm thử đổi phiên bản của cùng một khoản và chuyển tiếp dùng dữ liệu giả lập. Bộ tách ngày và chủ đề dùng quy tắc tiếng Việt, chưa bao quát mọi cách diễn đạt. Đã chạy [bộ kiểm thử tình huống biên Ngày 21](reference_review_d20.md). So sánh bật và tắt lọc trên Dev thuộc Ngày 23.

Chạy từ thư mục dự án trên máy có chỉ mục Ngày 12, trọng số BGE-M3, môi trường CUDA riêng và tokenizer Qwen Ngày 10. Không cần đọc câu hỏi đánh giá đã khóa.

```powershell
.\.venv\Scripts\ruff.exe check configs src api app tests
.\.venv\Scripts\python.exe -X utf8 -m pytest -qq
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    .\.venv\Scripts\python.exe -X utf8 -m src.utils.check_e6a
} finally {
    $env:PYTHONPATH = $previous
}
```

Kết quả cục bộ ở `outputs/day20/temporal.json`. [Nhật ký tài nguyên](../logs/compute_budget.csv) ghi thời gian tiến trình mã hóa, gồm tải mô hình. Mỗi lần mã hóa 9 chuỗi gốc và viết lại khác nhau, 116 token, đỉnh cấp phát CUDA 1.092 MiB trên RTX 3050 Laptop. Ngày 20 dùng 0 CU Colab và 0 giờ GPU Kaggle.
