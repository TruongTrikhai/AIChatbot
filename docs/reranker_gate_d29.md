# Ngày 29 · Quyết định về BGE reranker

**Giữ `BAAI/bge-reranker-v2-m3` gốc với 25 ứng viên. Gate B cho reranker đóng.** Chưa có mẫu âm được người duyệt xác nhận, chưa đủ bằng chứng mô hình yếu khi phân biệt các đoạn dễ nhầm. Bỏ qua fine-tune theo [điều kiện Ngày 29](../plans/02_daily_execution_plan_45d.md). E8 và E9 chưa chạy. Không thay đổi cấu hình triển khai, không lập lại chỉ mục dense và không tải mô hình lên HF Hub.

[Chương trình đánh giá](../src/utils/reranker_gate_d29.py) · [Số liệu tổng hợp](reranker_gate_d29.json) · [Nhật ký tài nguyên](../logs/compute_budget.csv)

## Thử nghiệm trên Dev

Chỉ dùng nhãn Dev để đo truy xuất. Trong 120 câu có 93 câu yêu cầu căn cứ, gồm 47 câu cần nhiều căn cứ. Tính thành công khi tìm đủ ít nhất một phương án căn cứ, kể cả phương án thay thế. Giữ ngày theo nhãn và hai danh sách BM25, dense của [Ngày 23](ablation_d23.md). Mỗi nguồn lấy 40 đoạn cho từng dạng truy vấn, hợp nhất bằng RRF với k = 20. Kiểm tra mã băm hai danh sách, hiệu lực và thứ tự 25 đoạn đầu trước khi so sánh.

Chấm lại 93 × 40 cặp bằng cùng mô hình FP16. Dùng điểm của 25 đoạn đầu trong cùng lượt để so sánh công bằng với phương án 40. Nếu điểm bằng nhau, giữ thứ tự RRF. Với 25 ứng viên, toàn bộ thứ tự của 93 câu trùng lần chạy Ngày 23. Khi tắt reranker, dùng trực tiếp thứ tự RRF. Cả ba nhánh lấy tối đa 5 đoạn đầu trong 1.200 token rồi mở rộng điều cha và dẫn chiếu một bước với 1.200 token còn lại.

| Cấu hình | Đủ bộ @5 | Recall@5 | Đủ bộ @10 | Đủ bộ @10 sau mở rộng | Đủ bộ trong 2.400 token | Trong đó cần nhiều căn cứ |
|---|---:|---:|---:|---:|---:|---:|
| Tắt reranker | 48/93 | 66,85% | 56/93 | 61/93 | 63/93 | 19/47 |
| Xếp lại 25 đoạn | 51/93 | 71,33% | 56/93 | 65/93 | **69/93** | **24/47** |
| Xếp lại 40 đoạn | 52/93 | 70,97% | 58/93 | 65/93 | 68/93 | 23/47 |

**Ảnh hưởng của xếp hạng lại.** So với tắt reranker, ở top 10 trước mở rộng, phương án 25 giúp thêm 3 câu và làm mất 3 câu. Ở top 10 sau mở rộng, thêm 7 và mất 3, chênh +4,30 điểm phần trăm với khoảng tin cậy 95% từ −2,17 đến +11,11. Khi tính hết ngân sách, thêm 6 và mất 0, chênh +6,45 điểm với khoảng từ +2,08 đến +11,96. Đây là kết quả của truy xuất kết hợp mở rộng trên Dev. Chưa đo chất lượng câu trả lời cuối cùng.

**Ảnh hưởng của số ứng viên.** Trước khi xếp lại, có đủ bộ trong 62/93 danh sách 25 đoạn và 67/93 danh sách 40 đoạn. Chấm thêm 15 đoạn mỗi câu làm số cặp cần chấm tăng 60%. Ở top 10 sau mở rộng, không câu nào chuyển trạng thái. Trong toàn bộ ngân sách, phương án 40 mất 1 câu và không thêm câu nào so với 25. Chưa có lợi ích để tăng cấu hình mặc định. Không suy ra độ trễ tăng 60% từ số cặp.

Các khoảng tin cậy dùng 10.000 lần bootstrap ghép cặp theo 85 nhóm tình huống với seed 20261217. Dev từng được dùng để chọn cấu hình. Số liệu có giá trị chẩn đoán, chưa phải đánh giá độc lập trên Blind. Không dùng nhãn Dev để khai thác mẫu âm hoặc huấn luyện.

## Kiểm tra đoạn dễ nhầm từ Ngày 27

Dùng riêng 25 câu chưa có cảnh báo trùng trong [bản dự thảo](false_negative_audit.md). Loại 35 câu cách ly. Chấm 74 cặp câu hỏi và đoạn văn gồm các căn cứ chính, thay thế và đúng đoạn ứng viên đã khai thác. Bỏ qua nguồn bổ trợ khi tính độ đầy đủ. Mỗi phiên bản lấy điểm cao nhất trong các đoạn của nó. Mỗi phương án lấy điểm thấp nhất của các phiên bản bắt buộc. So điểm của phương án tốt nhất với điểm ứng viên. Không trộn hai phương án để ghép đủ bộ.

| Nhận định sơ bộ của AI | Số câu | Đủ một bộ xếp trên ứng viên | Bằng điểm | Ứng viên xếp trên ít nhất một phần cần thiết của mọi bộ |
|---|---:|---:|---:|---:|
| Có thể là đoạn âm | 12 | 12 | 0 | 0 |
| Còn mơ hồ | 13 | 9 | 0 | 4 |

Bốn câu cần ưu tiên đối chiếu trong `outputs/day27/draft/review.html` là số 2 (nguyên tắc giao kết), 5 (bồi dưỡng nghề), 19 (hình thức kỷ luật) và 22 (mai táng). Danh sách cục bộ `outputs/day29/priority_review.json` gắn với mã băm phiếu gốc. Giữ nguyên phiếu và nhãn, không hiện điểm AI trên phiếu. Vẫn cần người duyệt tất cả 25 câu. Kết quả 12/12 không phải độ chính xác trên mẫu âm đã xác nhận. Bốn câu mơ hồ cũng chưa thể tính là bốn lỗi.

## Tài nguyên và tái lập

Hai lượt trên RTX 3050 Laptop chấm 3.794 cặp, tổng 737.922 token đầu vào, đỉnh bộ nhớ GPU cấp phát 1.136 MiB. Không chạy Kaggle hoặc Colab. Ngày 29 tiêu thụ 0 CU, giữ nguyên ngân sách reranker 20 CU. Số dư trong sổ được chuyển từ lần ghi trước.

Chạy từ thư mục dự án có snapshot D18, chỉ mục và danh sách D23, bản nháp D27, bộ tách token D10, môi trường CUDA D12 và trọng số D14. Lần chạy lại kiểm tra đúng đầu vào, điểm và sổ tính trước khi dùng kết quả GPU cục bộ. Khi có phiếu người duyệt mới, cần đánh giá lại điều kiện dữ liệu.

```powershell
$oldPath = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    .\.venv\Scripts\python.exe -X utf8 -m src.utils.reranker_gate_d29
    if ($LASTEXITCODE) { throw "D29 failed" }
} finally {
    $env:PYTHONPATH = $oldPath
}
```

Ngày 30 cần chốt retriever và so sánh với Oracle bằng Qwen2.5-7B gốc theo kế hoạch. Các kết quả truy xuất trên đây chưa quyết định Gate C.
