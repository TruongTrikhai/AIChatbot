# Ngày 27 · Kiểm tra nguy cơ gán nhầm đoạn đúng thành mẫu âm

**Ngày áp dụng 22/12/2026. Gate B đóng.** Có 60 câu dự thảo, 35 câu cách ly và 25 câu đủ điều kiện đưa cho người duyệt. Chưa có mẫu âm được người duyệt xác nhận. Chưa huấn luyện. [Số liệu máy đọc được](false_negative_audit.json).

## Phạm vi

[Pilot Ngày 26](teacher_selection.md) chưa chọn được teacher. Codex soạn thủ công bằng AI một bộ nhỏ từ văn bản công khai trong corpus v1. Không sử dụng 200 câu trả lời của pilot làm nhãn. Phạm vi là truy xuất căn cứ cho câu dạng `answer` tại một ngày, không sinh đáp án pháp lý, không tính toán, không kiểm định trường hợp chuyển tiếp. Bộ này chưa đạt mục tiêu 2.000–5.000 mẫu hoặc độ phủ để huấn luyện. Chưa có người độc lập xác nhận câu hỏi, tính đầy đủ của căn cứ hoặc đoạn âm. Lượt rà AI do cùng tác nhân soạn câu thực hiện.

- Đầu vào đã kiểm tra bằng `freeze_splits --before-training`. Lọc 15 gốc held-out cùng hậu duệ ở cả hai phía trước xếp hạng. Kiểm phiên bản, hiệu lực theo đồ thị sửa đổi, nguồn chính thức, ngày xác minh và hash đoạn. Hai căn cứ L61.3 và L139.1 bị loại sau kiểm tra sửa đổi. Đã soạn lại hai câu và mã hóa lại.
- Trên 6.072 đoạn đủ điều kiện, lấy 50 kết quả BM25 whitespace và 50 kết quả cosine BGE-M3, hợp nhất bằng RRF với k = 60. BM25 dùng thống kê chung của chỉ mục đã khóa. Khử lặp theo phiên bản và xét 20 vị trí đầu mỗi câu. Tất cả dẫn chiếu có đích trong đồ thị D8 đều được bảo vệ hai chiều ở cấp điều, kể cả liên kết lịch sử. Không thể bảo đảm bao phủ dẫn chiếu thiếu đích hoặc quan hệ ngầm.
- Trong 1.200 lượt, loại 95 căn cứ đã biết, 75 trường hợp cùng điều, 118 trường hợp có dẫn chiếu và 11 đoạn ngắn dưới 60 ký tự. Còn 901 lượt chưa gán nhãn. Chọn ứng viên cao nhất còn lại cho từng câu. Nếu tìm thấy căn cứ thay thế hoặc bổ trợ thì bảo vệ thêm, lọc lại và rà ứng viên kế tiếp.
- Hai lượt mã hóa bằng RTX 3050 Laptop tại máy dùng tổng cộng khoảng 29 giây, đỉnh 1.092 MiB, 0 CU. Số dư 199,73 CU lấy theo sổ lần trước. Không cấp máy Kaggle hoặc Colab.

## Kết quả rà AI

| Lượt | Cặp đã rà | Thay thế | Bổ trợ | Mơ hồ | Có thể là âm |
|---|---:|---:|---:|---:|---:|
| Đầu | 60 | 3 | 6 | 16 | 35 |
| Thay lần 1 | 9 | 1 | 2 | 2 | 4 |
| Thay lần 2 | 3 | 0 | 0 | 0 | 3 |

Nếu dùng ngay ứng viên đầu tiên thì 9/60 cặp (15%) có nguy cơ gán âm sai theo AI. Qua ba lượt đã chuyển 12/72 cặp (16,7%) sang căn cứ thay thế hoặc bổ trợ. Mẫu được chọn theo thứ hạng và có lần rà lại cùng câu nên không ngoại suy các tỷ lệ này ra toàn bộ kho. Chưa đo được tỷ lệ sai theo người duyệt.

Ví dụ, với câu hỏi về bên ký hợp đồng và bên điều hành người lao động thuê lại, Điều 12 và Điều 14 Nghị định 145/2020 đều có thể trả lời thay cho căn cứ ban đầu. Cả hai được giữ trong danh sách phương án đầy đủ để người duyệt kiểm tra. Với câu so sánh hai khoản trợ cấp, quy định về thời gian đóng BHTN chỉ hỗ trợ một phần nên được xếp riêng.

| Chủ đề | Câu | Cần nhiều căn cứ chính | Cách ly | Chờ duyệt | Trong đó AI còn phân vân |
|---|---:|---:|---:|---:|---:|
| Hợp đồng | 10 | 8 | 3 | 7 | 4 |
| Lương | 10 | 4 | 4 | 6 | 2 |
| Nghỉ ngơi | 10 | 6 | 8 | 2 | 0 |
| Chấm dứt và kỷ luật | 10 | 6 | 6 | 4 | 3 |
| BHXH | 10 | 7 | 7 | 3 | 2 |
| BHTN | 10 | 5 | 7 | 3 | 2 |
| Tổng | 60 | 36 | 35 | 25 | 13 |

Cả bộ có 46 nhóm tình huống, 7 phương án thay thế và 11 liên kết bổ trợ. Phiếu người duyệt có 22 nhóm, 17 câu nhiều căn cứ, 3 phương án thay thế. Trong 25 câu này AI tạm đánh giá 12 cặp có thể là âm, 13 cặp chưa rõ. Các quyết định và lý do từng lượt được khóa bằng SHA-256 của phiếu tương ứng trong [cấu hình rà](../configs/retriever_review_d27.json).

## Kiểm tra trùng lặp và trong lô

Dùng chuẩn hóa, Dice 4 ký tự che chữ số ≥ 0,45 và cosine của D17 giữa các câu mới (≥ 0,78) và với 100 câu đầu vào D26 (≥ 0,75). Ghép nhóm theo tín hiệu nội bộ hoặc cùng điều trong căn cứ. Đối với D17 chỉ so cosine ≥ 0,75 với 400 + 16 vector ẩn danh có kiểm hash, gồm cả câu kiểm soát và bản nháp. Không mở câu hay nhãn Blind/Release để khai thác, không dùng điểm đối chiếu để xếp hạng. Không kiểm trùng nguyên văn riêng trên văn bản đã khóa. Cách ly cả nhóm khi có cảnh báo bên ngoài. Có 30 câu mang cờ D17, 11 mang cờ cosine D26, 1 mang cờ Dice D26, các cờ có thể chồng lấn. Cảnh báo có thể bắt nhầm và bỏ sót.

Xét đủ 25 câu trong một lô giả định. Trong 1.824 lượt ghép với các phiên bản từ câu khác có 12 cùng điều, 3 liên quan qua dẫn chiếu và 1.809 chưa xác nhận. Chặn toàn bộ. Ma trận `batch_mask.json` có cột theo phiên bản đã khử lặp. Mỗi hàng chỉ được phép nhận đúng ứng viên của câu đó khi người duyệt xác nhận. Không dùng cơ chế mặc định coi các đoạn của câu khác là âm.

## Tái lập và duyệt

Từ thư mục dự án có corpus v1, đồ thị, chỉ mục BM25, môi trường CUDA và vector cục bộ D12, D17 cùng snapshot D18, chạy trong PowerShell.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.training.retriever_mining
Start-Process .\outputs\day27\draft\review.html
```

Tệp `outputs/day27/draft/retriever_triplets.jsonl` chứa cả 60 bản ghi chẩn đoán, mọi dòng có `training_enabled=false`. SHA-256 sau hai lần xuất là `6af13b40a8d0922a826019a084d23ee5705e329543723d975a1277bbf82dc70b`. Tệp `confirmed_only.jsonl` đang rỗng. Không nạp bản dự thảo vào trainer.

Người duyệt đọc từng phương án, đoạn hỗ trợ và ứng viên, chọn kết luận, ghi lý do, xác nhận và xuất JSON. Phiếu không hiện kết luận AI. Cất tệp đã tải vào `outputs/day27/review_d27.json` rồi nhập bằng lệnh sau.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.training.retriever_mining --human-review outputs/day27/review_d27.json
```

Bản nhập phải khớp mã phiếu, đủ 25 quyết định và có người đứng tên. Đây là tự xác nhận, không xác thực danh tính. Kết quả nằm trong `outputs/day27/human/<hash>/`. Chỉ trường hợp người duyệt xác nhận đủ căn cứ và sai chủ thể hoặc sai loại hợp đồng mới vào `confirmed_only.jsonl`. Nếu có bất đồng cần đối chiếu và sửa nguồn trước khi mở rộng. Gate B vẫn cần quyết định riêng dựa trên chất lượng tập dữ liệu và bằng chứng về điểm yếu của dense hoặc reranker. Chưa có căn cứ để chi CU cho D28.
