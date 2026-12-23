# Rà dự thảo SFT trước Ngày 34 · 23/12/2026

**Giữ Gate C ở bước thử nghiệm.** Chưa có phiếu của người duyệt. Có 1.500 mẫu tra cứu được tách để rà, **0 mẫu được cấp phép huấn luyện**. Chưa chạy QLoRA v1 hay phát hành dữ liệu lên Hugging Face. Bốn lượt tính NLI và BGE trên RTX 3050 tại máy dùng 0 CU Colab.

[Số liệu và mã băm](sft_recovery.json) · [Kiểm tra chặt hơn](sft_sensitivity.json) · [Quyết định](gate_decisions.md)

## 1. Năm bất đồng của teacher

Đối chiếu bản khóa với nhận xét AI độc lập. Giữ ba phản hồi, sửa một phản hồi để nói rõ thiếu nội dung ngoại lệ. Tạm loại một câu thiếu đồng thời mức tối thiểu và kết quả đối chiếu. Tách tình huống đó thành hai câu thử, một câu cần hỏi thêm và một câu thiếu quy định trong tài liệu. Sáu đề xuất ở `outputs/sft_recovery/teacher.html` chờ duyệt. Xem [lý do từng trường hợp](../configs/sft_recovery.json). Không cộng đề xuất vào [điểm đã khóa 97/100](teacher_staged.md). Các đầu ra này chỉ dùng đánh giá.

## 2. Kiểm định lại 160 mẫu Ngày 32

Phát lại báo cáo Ngày 31–32 và kiểm tra mã băm. Thử chín cách viết lại các nhận định từng trượt. Chỉ thay khi toàn bộ nhận định đạt ngưỡng NLI cũ và không phát sinh lỗi khác. Năm mẫu thay đổi, số câu qua NLI tăng từ 60 lên 65 trên 78 câu áp dụng. Hai mẫu sạch thêm về mặt kiểm tra tự động, nâng số chờ duyệt lên **44/160**.

Giữ nguyên 116 cảnh báo trùng theo nhóm. Có 86 mẫu liên quan bộ Ngày 17 và 30 mẫu chỉ liên quan Ngày 26–27. Trong 116 mẫu này, 13 mẫu đồng thời trượt NLI. Bốn phép tính đạt kiểm tra công cụ vẫn bị giữ do trùng nhóm. Bản gốc và bản sửa có mã liên kết, nằm ngoài hai tập mới.

## 3. Phạm vi bộ tra cứu dự thảo

Dùng mẫu câu cố định, trích từ các phiên bản trong ảnh chụp dữ liệu Ngày 31 với ngày hỏi 22/12/2026. Không dùng đầu ra teacher. Tách phần văn bản được yêu cầu khỏi câu hỏi bằng cách chỉ cho một cụm ngắn. Kiểm tra số đoạn khớp, ngày áp dụng và ngữ cảnh. Với câu hỏi lại, người dùng cần xác định đoạn muốn đọc. Chỉ dẫn hệ thống riêng đã ghi rõ phạm vi này. Đây là bài tập tra cứu hẹp, chưa đo khả năng tư vấn theo tình huống, tính toán hoặc giải quyết xung đột căn cứ.

| Kiểm tra | Đạt trên số áp dụng |
|---|---:|
| ChatML, ngân sách token, thời điểm và hành động, từng tiêu chí | 3.063/3.063 |
| Nguồn trích | 1.700/1.700 |
| Khớp nguyên văn và qua trình kiểm tra trích dẫn | 1.697/1.700 |
| Đồ thị dẫn chiếu | 1.660/1.700 |
| Kiểm tra trùng và phân nhóm | 1.657/3.063 |
| Đồng thời qua các kiểm tra áp dụng | 1.629/3.063 |

Cách ly 1.434 ứng viên, dự phòng 129, chọn 1.500 mẫu. Với 775 câu trả lời có trích dẫn, từng đoạn phải khớp toàn văn sau chuẩn hóa khoảng trắng, qua nhánh `verified_extract` và qua kiểm tra đồ thị. Ghi riêng kết quả NLI Ngày 24 trên 835 đoạn trích. Chỉ 68 đoạn đạt ngưỡng, 767 đoạn được đánh giá thiếu bằng chứng. Việc chép đúng văn bản chưa chứng minh chất lượng suy luận pháp lý. Không áp dụng cách kiểm tra trích nguyên văn cho các câu diễn giải.

## 4. Chia tập và kiểm tra rò rỉ

| Loại | Train dự thảo | Val dự thảo |
|---|---:|---:|
| Trích một đoạn | 572 | 143 |
| Trích hai đoạn | 48 | 12 |
| Hỏi lại khi cả hai đoạn cùng khớp | 116 | 29 |
| Không thấy cụm được yêu cầu | 252 | 63 |
| Chưa có hiệu lực vào ngày được hỏi | 212 | 53 |
| **Tổng** | **1.200** | **300** |

Chia theo điều luật với seed 20261223 và tách mẫu câu theo tập. Đối chiếu 570 câu kiểm soát cùng 416 vector đã khóa Ngày 17. Với Ngày 17 chỉ dùng cosine, không đọc nhãn hoặc câu hỏi ẩn. Giữ lại để rà riêng các điều có cảnh báo bên ngoài và hàng xóm trực tiếp của mẫu khớp Ngày 17. Loại các cặp giống mạnh, cụm đích lặp, đáp án lặp và xung đột giữa hai tập. Nhóm các liên kết còn lại trên phần được giữ. Thống kê chỉ áp dụng cho hai tập đã chọn, phải kiểm tra lại khi thêm mẫu dự phòng hoặc khôi phục mẫu bị loại.

Không có giao nhau theo điều, phiên bản, đoạn nguồn, nội dung ngữ cảnh đã chuẩn hóa, câu hỏi, cụm đích, đáp án, mẫu câu hoặc nhóm liên kết. Trên 360.000 cặp chéo, cosine lớn nhất 0,779534 và Dice sau che số lớn nhất 0,448980, sát ngưỡng 0,78 và 0,45. Hai tập vẫn có văn bản luật chung ở các điều khác nhau.

### Độ lặp bên trong mỗi tập

Có 4.416 cặp gần nhau trong train và 232 cặp trong val. Nếu nối các mẫu cùng điều và các cặp gần nhau, nhóm lớn nhất chứa 1.173/1.200 và 264/300 mẫu tương ứng. Một nhóm có thể nối gián tiếp qua nhiều câu. Số lượng mẫu riêng lẻ vì vậy dễ làm người đọc đánh giá quá cao độ đa dạng.

Thử bỏ lần lượt mẫu có nhiều liên kết nhất đến khi không còn cặp cảnh báo nội bộ thì còn 865 mẫu. Nếu trước hết yêu cầu cả các trích dẫn nguyên văn đều qua ngưỡng NLI, 718 câu trả lời bị giữ lại. Tiếp tục lọc trùng còn **475 mẫu** (353 train, 122 val), trong đó 408 câu từ chối, 24 câu hỏi lại và 43 câu trả lời. Đây là phép thử độ nhạy theo một cách chọn xác định, chưa tối ưu số lượng và chưa được duyệt. Chỉ lưu danh sách mã trong `v1/strict_ids.json`.

**Trước khi mở Gate C**, cần người duyệt xác nhận phản hồi teacher, kiểm tra phân tầng, xử lý sai sót và kiểm tra lại bộ có tình huống thực tế đa dạng hơn. Ưu tiên bổ sung tình huống đủ căn cứ và diễn giải nhiều điều kiện. Không dùng tập 475 mẫu thiên về từ chối làm tập huấn luyện.

## Phiếu duyệt tại máy

Mở tệp HTML, nhập tên, đánh giá và ghi lý do cho từng mục đã rà. Tải JSON để lưu tiến độ. Có thể nạp lại tệp trên cùng trang. Trước khi nhập phiếu vào sổ theo dõi, hoàn tất cả nhãn và lý do của từng mục đã chỉnh.

| Hàng đợi | Tệp tương đối từ thư mục dự án | Nội dung |
|---|---|---|
| `priority` | `outputs/staged/fresh/short/priority.html` | 5 phản hồi ban đầu |
| `teacher` | `outputs/sft_recovery/teacher.html` | 6 đề xuất sau rà |
| `day32` | `outputs/day32/review.html` | 160 mẫu cũ |
| `pilot` | `outputs/sft_recovery/pilot.html` | 160 mẫu sau kiểm tra lại |
| `unresolved` | `outputs/sft_recovery/unresolved.html` | 30 mẫu kèm câu đối chiếu Ngày 26–27 |
| `strata` | `outputs/sft_recovery/strata.html` | 150 mẫu phân tầng theo tập, dạng và văn bản |

Lệnh nhập kiểm tra mã băm bộ câu, ID, nhãn, lý do, phiếu lặp và mâu thuẫn. Chạy không kèm đường dẫn để xem các mục còn thiếu. Mỗi bộ phiếu có sổ riêng. Tên người duyệt tự khai chưa xác thực và phiếu không cấp quyền huấn luyện.

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.training.sft_receipts teacher "$HOME\Downloads\teacher_marks.json"
& $py -X utf8 -m src.training.sft_receipts strata
```

## Phát lại

Cần dữ liệu Ngày 10–12, 17, 24, 26–27, 31–33 đã khóa tại máy cùng bộ nhớ đệm mô hình. Chạy từ thư mục dự án. Nếu chưa có kết quả tính NLI hoặc BGE cho đầu vào hiện tại, chương trình dùng mô hình tại máy và ghi chi phí. Kết quả đo mới có thời gian và mã lượt chạy riêng, cần tách phiên bản trước khi so sánh. Quy trình dừng khi nội dung khác với bản đã khóa.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }
& $py -X utf8 -m src.training.sft_recovery
if ($LASTEXITCODE) { throw "Draft replay failed" }
Get-FileHash outputs/sft_recovery/v1/report.json, docs/sft_recovery.json
```

Các tệp JSONL chi tiết ở `outputs/sft_recovery/v1` chỉ dùng để rà tại máy. Mọi mẫu đều có `training_allowed=false` và `review_status=pending_human`. Không đổi tên thành dữ liệu train chính thức.
