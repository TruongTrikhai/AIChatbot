# Ngày 33 · Chạy thử QLoRA và kiểm tra teacher

**Đạt thử nghiệm kỹ thuật trên Colab T4. Chưa đo được L4.** Colab trả HTTP 503 khi xin L4, kể cả lần thử lại qua API công khai. Dùng T4 với FP16 cho 50 bước giả lập. Gate C vẫn chỉ cho thử nghiệm. Chưa có tập SFT được duyệt để chạy Ngày 34.

## Kết quả chạy 50 bước

[Thông số và loss từng bước](dry_run_d33.json) · [Mã chạy](../src/training/dry_run_d33.py) · [Khôi phục từ Drive](../src/training/d33_colab_job.py) · [Sổ CU](../logs/compute_budget.csv)

| Phép kiểm tra | Kết quả thực đo |
|---|---|
| Mô hình | `unsloth/Qwen2.5-7B-Instruct-bnb-4bit`, revision `bdd404162d94997f390efbfa660eb3f21cbbc81d` |
| Chế độ | Unsloth, 4-bit, FP16, LoRA r=8, alpha=16, 7 phép chiếu, 20.185.088 tham số học |
| Cập nhật | AdamW, LR 0,00002, weight decay 0,01, gradient clipping 1, batch 1, seed 20261222 |
| Phần cứng | Tesla T4, 15.360 MiB, CUDA 13.0. Unsloth dùng attention của PyTorch do xFormers không tải được |
| Bộ nhớ | Không OOM. PyTorch cấp phát tối đa 8.886 MiB, dự trữ tối đa 9.232 MiB |
| ChatML | 50 mẫu hợp lệ. Độ dài tối đa quan sát 973 token trong giới hạn cấu hình 1.536 |
| Mask | 11.850 token bị bỏ qua. 350 token được tính loss, gồm câu trả lời và token kết thúc |
| Hiệu năng | 25 bước đầu 44,11 giây, 25 bước sau 42,49 giây. Tổng 86,60 giây trong vòng lặp, 0,577 bước/giây và 140,88 token/giây tính cả đầu vào |
| Checkpoint | Bước 25, 242.693.557 byte. SHA-256 trùng sau khi ghi vào Drive và đọc sang thư mục khác |
| CU | CLI báo 1,32 CU/giờ khi chạy. Số dư từ 199,62 xuống 199,58 CU sau khi dừng, chênh lệch quan sát 0,04 CU ghi một lần vào pilot |

Hai tiến trình độc lập trong cùng một máy ảo. Tiến trình thứ hai nạp lại đúng revision nền, kiểm tra mã băm, khôi phục từng tham số LoRA, trạng thái AdamW, GradScaler và RNG PyTorch rồi chạy từ bước 26 đến 50. Đã kiểm tra adapter thay đổi trong cả hai nửa, số bước optimizer và loss hữu hạn. Tệp checkpoint ở thư mục Drive riêng, kích thước trên Drive khớp biên nhận. Đã ngắt Drive và dừng phiên. Không lưu adapter cuối của bài giả lập.

Hai tiến trình cùng kiểm tra đủ 50 mẫu. Kiểm tra riêng bằng tokenizer Qwen đã khóa tại máy cũng cho mã băm token và nhãn `2c7ce73ddab075236a0a42b89255e29dc121c81296347b87349735d366b7d8aa`. Các vị trí system, user, tiền tố assistant và xuống dòng sau EOS nhận nhãn -100. Bài thử chỉ yêu cầu chép mã hàng giả lập, nên loss thấp không đánh giá năng lực trả lời pháp lý. Chưa thử khôi phục trên máy ảo khác hoặc ở chiều dài tối đa.

Khoảng thời gian trong sổ tính từ khi bắt đầu nạp mô hình ở tiến trình đầu đến khi hoàn tất tiến trình sau, có cả thời gian chờ giữa hai lần chạy. Số dư trực tuyến trước phiên thấp hơn mốc 199,73 trong sổ trước đó 0,11 CU. Không quy khoản lệch có trước này cho Ngày 33. Số dư hiển thị có thể cập nhật trễ. Phép đo trên T4 chỉ áp dụng cho cấu hình đã chạy.

## Tái hiện bài thử

1. Kiểm tra snapshot và ngân sách pilot. Trên một phiên Colab trống, cài `unsloth==2026.12.14` với phiên bản Torch tương thích, đối chiếu phiên bản thực tế trong JSON. Đưa hai tệp `dry_run_d33.py` và `d33_colab_job.py` vào `/content`. Không cần tải dữ liệu, repo hay khóa API lên Colab.
2. Mount Drive ở `/content/drive`. Chạy `python /content/d33_colab_job.py`. Chương trình tạo thư mục mới, kiểm tra bản sao và chạy tiếp trong tiến trình khác. Bản chạy mới tra revision lúc bắt đầu và dùng lại chính revision đó khi khôi phục. So sánh revision khi đối chiếu kết quả.
3. Giữ riêng `d33/start.json`, `d33-restored/receipt.json`, `d33-restored/resume.json` tại máy. Đồng bộ, ngắt Drive và xác nhận tệp trên Drive trước khi dừng phiên. Chỉ ghi số dư đã quan sát. Lệnh sau phát lại biên bản tại máy với số liệu của phiên này. Nếu chạy mới, dùng thư mục riêng để giữ lịch sử.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m src.utils.freeze_splits --before-training
& $py -X utf8 -m src.training.report_d33 --balances 199.62 199.58 --hourly 1.32
& $py -X utf8 -m pytest -q tests/test_teacher_and_dry_run.py --tb=short
```

## Teacher

[Điểm hồi quy](teacher_slots_d33.json) · [Phép kiểm tra mới](teacher_check_d33.json) · [50 câu và mã nguồn](../configs/teacher_check_d33.tsv)

Trên RTX 3050 tại máy, Qwen3-4B Q4_K_M được yêu cầu đề xuất thông tin còn thiếu cho 69 đầu vào từ hai bộ cũ. [Mã xử lý](../src/training/teacher_slots_d33.py) dùng câu hỏi, hai đoạn nguồn và kết quả sinh để xét lại cách hỏi, đơn vị và các ý cần dẫn chiếu. Phần lớn thay đổi đến từ mẫu hỏi theo điều kiện cụ thể. Không cập nhật trọng số teacher. Các chỉ số của bộ cũ phản ánh việc sửa theo lỗi đã quan sát.

| Bộ đã dùng để sửa | Tổng trước → sau | Hỏi lại đúng | Nội dung đúng | Đúng đủ nguồn |
|---|---:|---:|---:|---:|
| D32 | 121 → 122/130 | 25 → 26/26 | 71 → 71/78 | 76 → 76/78 |
| D26 | 69 → 87/100 | 4 → 20/20 | 51 → 53/60 | 53 → 55/60 |

Đã chấm lại 22 đầu ra thay đổi, giữ nguyên điểm AI cũ cho bản ghi trùng khớp. D26 còn thiếu tối thiểu 1 câu đúng nội dung và 2 câu đúng căn cứ để vượt riêng hai ngưỡng này. D26 đã được dùng để chỉnh quy tắc nên cần kiểm tra ngoài hai bộ trên.

### Kiểm tra trên nhóm điều luật mới

Đã khóa mã và câu hỏi trước khi sinh. [Mã đánh giá](../src/training/teacher_check_d33.py) kiểm tra 10 nhóm từ 20 đoạn, loại trừ điều luật và câu hỏi của hai bộ cũ, dùng cùng thang điểm và cùng đầu ra mô hình nền cho cả hai nhánh. Mỗi nhóm gồm 2 câu cần một đoạn, 1 câu cần cả hai, 1 câu hỏi lại và 1 câu thiếu quy định. Đây là phép thử nhỏ do AI soạn và chấm. Chưa có duyệt người thật và chưa đủ quy mô pilot chọn teacher.

| Chỉ số | D32 có hỗ trợ | D33 trước rà | Ngưỡng đã khóa |
|---|---:|---:|---:|
| Đúng hành động | 48/50 | 48/50 | 90% |
| Nội dung | 25/30 | 25/30 | 90% |
| Đúng đủ căn cứ | 27/30 | 26/30 | 95% |
| Hỏi đúng dữ kiện | 5/10 | 5/10 | 90% |
| Từ chối đúng | 9/10 | 9/10 | 90% |
| Đạt đồng thời | 39/50 | 38/50 | 85% |

**Chưa có bằng chứng teacher tốt hơn trên nhóm điều luật mới.** Nhánh D33 thêm một căn cứ thừa vào câu hỏi về hạn giải quyết hồ sơ. Khi cần biết người hỏi đã thỏa thuận nghỉ thêm hay chưa, mô hình lại hỏi về mốc kết thúc kỳ nghỉ đã có sẵn. Có câu đảo chiều nghĩa vụ và ngoại lệ. Không dùng các bản trả lời này làm nhãn huấn luyện.

[Bước rà sau thí nghiệm](../src/training/teacher_filter_d33.py) và [kết quả](teacher_filter_d33.json) được thực hiện sau khi xem lỗi. Nếu nguồn thêm vào không có đủ từ riêng chung với cả câu hỏi lẫn câu trả lời, quay lại đúng bản đã chấm trước đó. Nếu phát hiện phủ định có khả năng đảo chiều ngoại lệ, cách ly câu và tính là một lần trượt, giữ nguyên mẫu số. Hai cờ trên 50 câu đưa điểm sau rà về 39/50. Quy tắc chỉ nhận một số cấu trúc câu, chưa chứng minh khả năng phát hiện đầy đủ. Hai bộ cũ giữ nguyên điểm. Không tính kết quả sau rà là phép thử độc lập.

### Phát lại đánh giá

Cần đầu ra cục bộ của D32, hai thư mục `outputs/day33/teacher` và `outputs/day33/check`, cùng các phiếu AI đã gắn mã băm. Mỗi mô hình mới cần thư mục mới và chấm lại. Lệnh `generate` của hai module tương ứng chạy trên GPU tại máy nếu thiếu cache. Với lần chạy mới, dùng bước `review` trước `score`. Chấm lại các thay đổi trong `changes_review.json` và hai phiếu đầy đủ `previous_marks.json`, `candidate_marks.json` theo [quy ước D32](teacher_candidate_d32.md). Giữ dữ liệu chi tiết tại máy.

```powershell
$py = '.\.venv\Scripts\python.exe'
& $py -X utf8 -m src.training.teacher_slots_d33 score
& $py -X utf8 -m src.training.teacher_check_d33 score
& $py -X utf8 -m src.training.teacher_filter_d33
```

**Quyết định trước Ngày 34.** Giữ bản nền để so sánh. Ưu tiên thử teacher khác và kiểm tra khả năng giữ đúng ngoại lệ trên bộ mới 100–200 câu trước khi chọn. Dữ liệu SFT vẫn gồm 42 mẫu chờ rà, 118 cách ly, 0 được người duyệt xác nhận. Chưa sinh hàng loạt, chưa có train/val và chưa mở QLoRA v1.
