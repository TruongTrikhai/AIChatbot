# Ngày 28 · Quyết định về BGE-M3

**Giữ BGE-M3 gốc. Gate B cho embedding đóng.** Bỏ qua pilot L4 và fine-tune dense theo điều kiện của [kế hoạch Ngày 28](../plans/02_daily_execution_plan_45d.md). E7 chưa chạy. Không tạo checkpoint, tải lên HF Hub hay lập lại chỉ mục. Ngày 29 đánh giá reranker riêng.

Có hai lý do cho quyết định này.

1. [Ngày 26](teacher_selection.md) chưa chọn được teacher. [Ngày 27](false_negative_audit.md) có 35 câu cách ly và 25 câu chờ duyệt, gồm 17 câu cần nhiều căn cứ. Có 0 mẫu âm đã xác nhận. Chưa đạt điều kiện dữ liệu.
2. BGE-M3 tìm đủ bộ cho 74/93 câu khi lấy 40 đoạn mỗi truy vấn. Sau hợp nhất với BM25 và giới hạn 25 đoạn, còn 62/93 câu. Chưa xác định phần thiếu chủ yếu do mô hình dense. Tăng riêng độ sâu dense cũng không cải thiện độ phủ ở ngưỡng 25.

## Kiểm tra lại Ngày 27

Đã đối chiếu căn cứ bắt buộc, phương án thay thế và bổ trợ với danh sách phiên bản tổng hợp. Quy trình từ chối khi các vai trò xung đột, đoạn thuộc nhóm giữ riêng, đoạn không khớp phiên bản, ID mẫu trùng hoặc phiếu JSON có khóa lặp. Khi dựng ma trận trong lô, nhãn âm phải có người duyệt và quyết định tương ứng. Việc tự khai tên người duyệt chưa xác minh danh tính.

Chạy lại quy trình cho cùng SHA-256 của 60 bản ghi. Cả 1.824 lượt ghép chéo trong lô 25 câu vẫn bị chặn. Các kiểm tra bổ sung không thay đổi kết luận dữ liệu. Khi có phiếu duyệt mới, cần đánh giá lại trước khi dùng quyết định này cho lần huấn luyện tiếp theo.

## Truy xuất trên Dev

[Chương trình](../src/utils/dense_gate_d28.py) và [báo cáo tổng hợp](dense_gate_d28.json) dùng 93 câu có căn cứ trong 120 câu Dev đã khóa, gồm 46 câu cần một căn cứ và 47 câu cần nhiều căn cứ. Có 116 truy vấn sau khi tính cả bản viết lại. Chỉ đọc nhãn Dev để đánh giá. Các tệp Blind và Release được kiểm tra bằng mã băm. Không dùng nhãn đánh giá để sinh hoặc khai thác mẫu huấn luyện.

Tính lại cosine chính xác trên 7.584 vector đoạn và truy xuất BM25 whitespace độc lập. Dùng ngày áp dụng theo nhãn, lọc hiệu lực trước xếp hạng. Dùng lại vector truy vấn và điểm reranker đã kiểm tra từ Ngày 23. Thứ tự ID của E1–E4 và cả bốn phương án mở rộng đều khớp [mốc Ngày 23](ablation_d23.md). Các số dưới đây đếm câu tìm trọn ít nhất một phương án căn cứ. Không ghép các phần thuộc hai phương án khác nhau.

| Phương án | Đủ bộ trong 10 đoạn | Đủ bộ trong 25 đoạn |
|---|---:|---:|
| BM25 độc lập | 49 | 52 |
| Dense độc lập | 52 | 66 |
| Hợp nhất RRF, k = 20 | 56 | 62 |
| Sau reranker | 56 | 62 |

Ở ngưỡng 25, hợp nhất giúp thêm 5 câu và làm mất 9 câu so với dense độc lập. Chênh lệch −4,30 điểm phần trăm, khoảng tin cậy 95% từ −12,36 đến +3,26 điểm theo 10.000 lần bootstrap ghép cặp trên 85 nhóm tình huống. Ở ngưỡng 10, hợp nhất giúp thêm 5 câu và làm mất 1 câu. Giữ cấu hình hiện tại. Các thống kê trên Dev chỉ có giá trị chẩn đoán vì bộ này cũng đã dùng để chọn tham số.

## Căn cứ bị thiếu ở đâu

Tính trên toàn bộ danh sách trước khi cắt còn 25 đoạn, mỗi nguồn lấy 40 đoạn cho từng dạng truy vấn. Hai nguồn cùng đủ căn cứ cho 56 câu, chỉ dense đủ cho 18 câu, cần kết hợp hai nguồn cho 1 câu và cả tập hợp vẫn thiếu ở 18 câu. Trong 31 câu thiếu ở ngưỡng 25, có 13 câu từng đủ trước khi cắt và 18 câu thiếu từ trước đó.

| Độ sâu dense mỗi dạng truy vấn | Đủ trong toàn bộ hợp hai nguồn | Sau RRF @25 | Sau RRF @10 |
|---|---:|---:|---:|
| 40, cấu hình hiện tại | 75 | 62 | 56 |
| 80 | 81 | 62 | 55 |
| 160 | 83 | 62 | 55 |

Hai lần thử thêm chỉ đổi độ sâu dense, giữ BM25 ở 40, RRF k = 20 và cùng bộ lọc. Trong 18 câu thiếu ban đầu, 6 câu tìm đủ khi tăng lên 80, thêm 2 khi tăng lên 160, còn 10 câu thiếu. Tại ngưỡng 25, không có câu nào chuyển giữa đủ và thiếu. Hai lần thử này dừng sau RRF, chưa chấm lại reranker hoặc đo độ trễ. Các con số 81 và 83 là độ phủ của tập ứng viên rộng, không phải chất lượng top 10.

Với cấu hình hiện tại, sau mở rộng điều cha và dẫn chiếu, top 10 đủ 65/93 câu, gồm 44/46 câu một căn cứ và 21/47 câu nhiều căn cứ. Trong 28 câu còn thiếu, có 5 câu từng đủ ở ngưỡng 25, 8 câu chỉ đủ trước khi cắt và 15 câu đã thiếu trong hợp hai nguồn. Nếu xét toàn bộ ngữ cảnh trong ngân sách 2.400 token, đủ 69/93 câu. Ưu tiên kiểm tra việc giữ đủ bộ nhiều căn cứ khi cắt danh sách trước khi kết luận cần đổi trọng số mô hình.

## Tài nguyên và tái lập

Ngày 28 chạy CPU với dữ liệu lưu tại máy, dùng 0 CU. Theo sổ tính tại lần chạy, pilot đã dùng 0,03/10 CU và embedding đã dùng 0/20 CU. Không có phiên GPU mới để ghi vào nhật ký. Không có số đo VRAM hay CU/giờ cho L4.

Từ thư mục dự án đã có dữ liệu riêng Ngày 10, 12, 17, 18, 23 và 27, dùng PowerShell. Bước đầu tái tạo bản dự thảo. Bước tiếp theo kiểm tra tệp và xuất số liệu tại `outputs/day28/dense_gate.json`.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.training.retriever_mining
if ($LASTEXITCODE) { throw "D27 failed" }
$oldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    .\.venv\Scripts\python.exe -X utf8 -m src.utils.dense_gate_d28
    if ($LASTEXITCODE) { throw "D28 failed" }
} finally {
    $env:PYTHONPATH = $oldPath
}
```
