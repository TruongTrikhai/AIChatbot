# Ngày 16 · Xác minh trích dẫn và chạy RAG với Qwen

Ngày 21/12/2026. [Baseline v0](../src/rag/baseline.py) dùng Qwen2.5-7B-Instruct gốc, bản GGUF Q4_K_M đã chạy ở Ngày 11. Hệ thống chỉ trả một đoạn trích. Kết quả `supported` ở bản này xác nhận đoạn đã được chép đúng và vượt qua các điều kiện kiểm tra hiện có. Độ liên quan đến câu hỏi và khả năng áp dụng trong một vụ việc vẫn cần đánh giá riêng.

## Hai lượt chạy cục bộ

| Câu thử độc lập | Đường truy xuất | Kết quả ở cả hai lượt |
| --- | --- | --- |
| Tiền lương thử việc ít nhất bằng bao nhiêu phần trăm lương? | E4, BM25 và BGE-M3, hợp nhất rồi xếp hạng lại | Chọn đúng Điều 26 của văn bản 45/2019/QH14 |
| Điều 23 Bộ luật Lao động 2019 | Tra cứu theo số điều và văn bản | Chọn đúng Điều 23 của cùng văn bản |

Đây là phép thử tích hợp trên hai câu, chưa đủ để ước lượng chất lượng hỏi đáp. Mỗi lượt có hai lần gọi Qwen với tổng 944 token đầu vào và 52 token đầu ra theo máy chủ. Cả bốn lần đều qua kiểm tra ngay lần chọn đầu tiên. Các tiến trình CUDA chạy lần lượt trước khi nạp Qwen để dùng được RTX 3050 Laptop 4 GB. [Sổ tài nguyên](../logs/compute_budget.csv) ghi cả thời gian khởi động. Đỉnh VRAM của Qwen chưa đo trong lượt này. Không sử dụng Kaggle hay CU Colab.

## Cách quyết định hiển thị

1. [Bộ định tuyến](../src/rag/query_router.py) xác định hành động và ngày áp dụng. Ngày hỏi dùng để kiểm tra độ mới của nguồn. Ngày sự kiện có thể khác ngày hỏi. Các yêu cầu cần máy tính chuyển sang `calculator_pending`.
2. Lọc theo danh mục nguồn đã xác minh. Qwen nhận câu hỏi và tối đa năm đoạn, chọn một `chunk_id` hoặc `NONE` bằng JSON có ràng buộc. Đầu ra sai cấu trúc hoặc mã ngoài danh sách chỉ được thử lại một lần. Lựa chọn không vượt qua kiểm tra căn cứ sẽ bị chặn.
3. [Pydantic và bộ xác minh](../src/rag/verifier.py) tạo `claim_id`, `claim_text`, `evidence_version_ids` và từng trích dẫn từ dữ liệu nguồn. Ứng dụng gán `verdict`, `reason_code` và `level`. L1 đối chiếu toàn bộ mã phiên bản, mảnh đã truy xuất, số văn bản, đường dẫn điều khoản, mã băm nội dung và chuỗi trích nguyên văn. Khoảng trắng giữa các từ và xuống dòng được giữ nguyên.
4. L2 yêu cầu đúng một phiên bản hiệu lực theo `valid_from <= ngày áp dụng < valid_to`. Mốc kết thúc trống cho phép khoảng mở. Nếu có xung đột hoặc cần diễn giải chuyển tiếp thì dừng. Corpus v1 chỉ có hiệu lực cấp văn bản, chưa xác nhận riêng lịch sử sửa đổi từng điều khoản.
5. L3 có giao diện cho bộ chấm nhận câu hỏi, dữ kiện, nhận định và các đoạn nguồn. Hiện chỉ chấp nhận bản chép đầy đủ của một đoạn. L4 kiểm tra mảnh thiếu, mục con, căn cứ bắt buộc và mở rộng đồ thị một bước, tối đa 1.200 token. Khi thiếu căn cứ ngoại lệ, còn đích chưa đọc hoặc phải dựa vào mục cha, bản này từ chối. Tra cứu chính xác cần nhiều đoạn cũng bị chặn. Chỉ `Response.answer` từ nhận định đã qua kiểm tra được hiển thị.

## Kiểm tra mốc thời gian trên corpus v1

| Phép kiểm | Số lượt | Kết quả |
| --- | ---: | --- |
| Một ngày trước khi bắt đầu | 7.584 | Chặn toàn bộ |
| Đúng ngày hết hiệu lực với đoạn có mốc kết thúc | 1.398 | Chặn toàn bộ |
| Đúng ngày bắt đầu và ngày cuối còn hiệu lực nếu có | 8.982 | 8.933 qua L1–L2, 49 lượt cần rà chuyển tiếp |

49 lượt chuyển tiếp thuộc 43 đoạn riêng biệt. Phép quét kiểm tra tính nhất quán với dữ liệu đã nhập. Việc thẩm định nội dung pháp lý cần người duyệt độc lập.

## Bộ kiểm định riêng cho bộ xác minh

[Bộ tạo dữ liệu](../src/utils/verifier_cases.py) dùng quy tắc và văn bản giả lập. Không đọc bộ 300 câu, không sử dụng nhãn Blind Test. Có 48 ca lỗi gồm 14 ca mã, nguồn và trích dẫn, 8 ca thời gian hoặc chuyển tiếp, 9 ca sai kết luận, 4 ca nhiều căn cứ, 5 ca số học, 4 ca nguồn nhiễu và 4 ca thiếu điều kiện. Tám đối chứng đúng gồm sáu trích dẫn, một diễn giải và một suy luận từ hai nguồn.

| Nhãn dự thảo ↓ / Kết quả → | supported | contradicted | insufficient |
| --- | ---: | ---: | ---: |
| supported | 6 | 0 | 2 |
| contradicted | 0 | 0 | 18 |
| insufficient | 0 | 0 | 30 |

Tỷ lệ chấp nhận sai là **0/48** và tỷ lệ từ chối nhầm là **2/8 (25%)**. Cả 18 ca mâu thuẫn đều bị xếp vào nhóm thiếu căn cứ. Chế độ trích nguyên văn chưa phân biệt được mâu thuẫn với thiếu thông tin. Hai ca đúng bị từ chối cần diễn giải hoặc so sánh nhiều nguồn. Trong bốn ca thiếu điều kiện, mã căn cứ cần kiểm tra được khai báo trước. Bài thử này chưa đo khả năng tự phát hiện ngoại lệ.

Toàn bộ 56 nhãn mang trạng thái `pending_human`. Cần duyệt độc lập trước khi dùng làm chuẩn. Ngày 24 sẽ thử bộ chấm ngữ nghĩa, bổ sung quy tắc điều kiện và phép tính, rồi đo lại ma trận trên bộ đã duyệt. Chưa chốt ngưỡng hay dùng kết quả để lọc dữ liệu huấn luyện.

## Chạy lại từ thư mục dự án

Hai lệnh đầu chạy trên CPU với môi trường kiểm thử của dự án.

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_verifier.py tests/test_baseline.py
.\.venv\Scripts\python.exe -m src.utils.verifier_cases
```

Phép quét yêu cầu corpus v1 cục bộ. Phép thử Qwen cần thêm tokenizer Ngày 10, llama.cpp và GGUF Ngày 11, chỉ mục và môi trường CUDA Ngày 12 cùng mô hình xếp hạng Ngày 14. Cấu hình mặc định dùng Vulkan1 và 18 lớp GPU trên máy đã đo.

```powershell
.\.venv\Scripts\python.exe -m src.utils.check_baseline --audit-only
$env:PYTHONPATH = "outputs/day10/vendor"
.\.venv\Scripts\python.exe -m src.utils.check_baseline --output outputs/day16/replay
```

Trong `outputs/day16/`, xem `bounds.json` cho mốc thời gian, `verifier/cases.jsonl`, `sources.jsonl`, `predictions.jsonl` và `report.json` trong thư mục verifier cho bộ kiểm định, cùng `replay/smoke.json` cho lượt chạy lại. Thư mục này được giữ cục bộ.
