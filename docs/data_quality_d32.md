# Ngày 32 · Báo cáo chất lượng dữ liệu SFT

**Quyết định ngày 22/12/2026. Giữ Gate C ở bước thử nghiệm.** Qwen3-4B đạt đồng thời các tiêu chí trên 26/130 tình huống, dưới ngưỡng 85% đã đặt. Sau khi sửa 26 mẫu dự thảo, vẫn chỉ có 42/160 mẫu qua các kiểm tra tự động áp dụng. Không mẫu nào được con người xác nhận. Không sinh hàng loạt, xuất tập huấn luyện, tải lên Hugging Face hoặc chạy QLoRA.

[Số liệu tổng hợp](data_quality_d32.json) · [Bộ thử Ngày 31](sft_pilot_d31.md) · [Tiêu chí teacher](../configs/teacher_pilot.json) · [Biên bản](gate_decisions.md)

## 1. Kiểm tra lại mô hình sinh dữ liệu

Thử [Qwen3-4B-GGUF Q4_K_M](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b) trên 130 câu giả lập, khác với 100 câu Ngày 26. Dùng cả năm dạng có hai đoạn trong mỗi nhóm Ngày 31. Loại các bài tính, câu ngoài phạm vi và yêu cầu phân xử chứng cứ khỏi thí nghiệm ba hành động. 130 câu này chỉ dùng để chẩn đoán, kể cả câu có cờ gần trùng. Không chuyển đầu ra teacher thành nhãn SFT.

Lời nhắc yêu cầu kiểm tra mốc thời gian, sự hiện diện của căn cứ và dữ kiện cá nhân trước khi trả lời. Mỗi yêu cầu chỉ có câu hỏi, ngày và hai trích đoạn với thời gian hiệu lực. Không gửi đáp án, hành động kỳ vọng, điểm hay trạng thái cách ly vào mô hình. Chấm JSON gốc theo quy ước Ngày 26. Chín đầu ra sai cấu trúc, không có câu bị cắt. Codex rà 121 đầu ra hợp lệ theo nội dung và văn phong. Điểm AI có thể sai và chưa có người chấm độc lập.

| Chỉ số | Mức tối thiểu | Kết quả | Tỷ lệ |
|---|---:|---:|---:|
| Đúng định dạng | 98% | 121/130 | 93,08% |
| Đúng hành động | 90% | 81/130 | 62,31% |
| Đúng nội dung câu có thể trả lời | 90% | 49/78 | 62,82% |
| Mã đoạn tồn tại trong các lượt trả lời | 100% | 111/111 | 100% |
| Đúng và đủ bộ căn cứ | 95% | 38/78 | 48,72% |
| Hỏi lại đúng | 90% | 0/26 | 0% |
| Từ chối đúng | 90% | 4/26 | 15,38% |
| Tự nhiên và đúng giới hạn | 90% | 107/130 | 82,31% |
| **Đạt đồng thời** | **85%** | **26/130** | **20%** |

Trong nhóm cần hỏi lại, mô hình tự trả lời 23 lần, chọn đúng mã hai lần nhưng không hỏi đúng dữ kiện và có một đầu ra sai định dạng. Chỉ 4/17 câu thiếu quy định và 0/9 câu sai thời điểm đạt toàn bộ tiêu chí. Mã A hoặc B hợp lệ vẫn có thể trỏ nhầm đoạn. Cả 111 mã hợp lệ chưa đủ để chấp nhận nguồn.

Bộ câu, lời nhắc và độ chính xác số học của trọng số khác Ngày 26. Không dùng phép trừ hai tỷ lệ để ước lượng riêng tác dụng của lời nhắc. Chưa có điểm thử độc lập chứng minh teacher đủ chất lượng sinh hàng loạt.

## 2. Rà 118 mẫu cách ly và kiểm tra lại toàn bộ 160 mẫu

Giữ phiên Ngày 31 bất biến. Bản mới lưu mã mẫu gốc, cấu hình, phiên bản nguồn, dấu kiểm tra nội dung, nhóm, điểm từng bước và lý do cách ly. Mỗi mẫu gắn `pending_human` và `training_allowed=false`. Giữ nguyên cách tạo mẫu có kiểm soát của Ngày 31, độc lập với điểm teacher ở phần 1.

- **Trùng lặp.** Rà bằng AI đủ 89 cặp với bộ câu Ngày 26–27 và 67 cặp nội bộ. Trong 89 cặp bên ngoài, 6 cặp tương đương, 33 trùng một phần và 50 khác ý. Trong 67 cặp nội bộ, 55 trùng một phần và 12 khác ý. Phiếu gắn mã băm với thứ tự và nội dung cặp. Không tự xóa cờ chỉ dựa vào nhận xét AI.
- **Bộ đối chiếu Ngày 17.** Chỉ kiểm tra bằng vector đã khóa. Không mở câu hỏi và nhãn của tập kiểm tra ẩn. Có 86 mẫu trong các nhóm có cờ Ngày 17 và 30 mẫu khác thuộc nhóm bị giữ do bộ Ngày 26–27. Tổng 116 mẫu gồm 83 mẫu trực tiếp và 33 mẫu cùng nhóm. Con số này đo cảnh báo, chưa xác nhận 116 câu trùng thật.
- **Nội dung.** Rà và soạn lại 15 nhận định bị NLI từ chối, ảnh hưởng 26 mẫu đơn và đa căn cứ. Chấm lại cả 15 bằng mDeBERTa, giữ ngưỡng Ngày 24. Sáu nhận định được hỗ trợ sau sửa, giúp 8 mẫu qua thêm bước ngữ nghĩa. Còn 9/52 nhận định riêng biệt chưa đủ hỗ trợ. Việc chỉnh câu trên cùng bộ kiểm tra không chứng minh độ đúng pháp lý tăng.
- **Điều kiện.** Hai mẫu về nhận nuôi con được bổ sung khoản 2 Điều 50 và điểm đ khoản 1 Điều 50 từ cùng ảnh chụp nguồn. Kiểm tra lại nội dung, hiệu lực và quan hệ dẫn chiếu trên tập căn cứ mở rộng. Giữ chẩn đoán đồ thị trước bổ sung trong `primary_graph`. Cả hai vẫn bị cách ly.
- **Bài tính.** Chạy lại bốn bài bằng Calculator Ngày 24. Đủ bốn kết quả khớp, cả bốn có cờ Ngày 17. Không dùng kết quả do mô hình ngôn ngữ tự tính.

| Bước kiểm tra | Ngày 31 | Sau sửa | Tỷ lệ sau sửa |
|---|---:|---:|---:|
| Cấu trúc ChatML | 160/160 | 160/160 | 100% |
| Ngân sách token | 160/160 | 160/160 | 100% |
| Đúng trạng thái hiệu lực theo kịch bản | 134/134 | 134/134 | 100% |
| Nguồn và phiên bản | 82/82 | 82/82 | 100% |
| Hỗ trợ ngữ nghĩa cho toàn bộ nhận định | 52/78 | 60/78 | 76,92% |
| Điều kiện theo đồ thị | 80/82 | 82/82 | 100% |
| Khớp Calculator | 4/4 | 4/4 | 100% |
| Qua kiểm tra trùng lặp theo nhóm | 44/160 | 44/160 | 27,50% |
| Qua các bước trước khi xét trùng | 134/160 | 142/160 | 88,75% |
| **Qua tất cả bước áp dụng** | **42/160** | **42/160** | **26,25%** |

Trong 118 mẫu còn cách ly có 100 mẫu chỉ bị cảnh báo gần trùng, 16 mẫu có thêm lỗi ngữ nghĩa và 2 mẫu chỉ thiếu hỗ trợ ngữ nghĩa. Các câu không phát biểu quy tắc không được chấm NLI. Với 9 câu sai thời điểm, bước ngày tháng chỉ kiểm tra việc phiên bản được cấp chưa có hiệu lực. Mẫu số 134 không bao gồm 26 câu không có ngữ cảnh.

## 3. Chia thử và rà phân tầng

Chỉ ghi danh sách mã vào `outputs/day32/split_preview.json`. Chọn tỷ lệ tham khảo 80/20, seed 20261222. Nối nhóm theo tình huống, họ diễn đạt, nhóm kịch bản, câu chuẩn hóa và điều khoản trước khi loại các mẫu cách ly, để giữ cả quan hệ bắc cầu. Chọn phương án bao phủ các hành động còn lại ở cả hai phía, gần kích thước mong muốn rồi cân đối phân bố.

| Phần thử | Trả lời | Hỏi thêm | Từ chối | Chuyển chuyên gia | Ngoài phạm vi | Tính | Tổng |
|---|---:|---:|---:|---:|---:|---:|---:|
| Train | 9 | 3 | 3 | 9 | 10 | 0 | 34 |
| Validation | 1 | 1 | 1 | 2 | 3 | 0 | 8 |

Có 23 nhóm còn mẫu sau khi nối. Không có khóa chung hoặc cặp nội bộ bị gắn cờ nằm ở hai phía. Vẫn có thể bỏ sót diễn đạt tương đương. Với 24/42 câu chỉ liên quan đến phạm vi hoặc tranh chấp, không có bài tính hay ca sai thời điểm nào và chỉ một câu trả lời trong phần validation, không nên dùng bản chia này để ước lượng chất lượng mô hình.

**Phiếu cục bộ** ở `outputs/day32/review.html` sắp xếp đủ 160 câu theo chủ đề, hành động và trạng thái. Ưu tiên bài tính, câu đa căn cứ, ca sai thời điểm và nguồn bổ sung. Người rà có thể ghi lý do, tải phiếu JSON rồi mở lại trên máy. Phiếu gắn với mã băm bộ mẫu và không tự mở quyền huấn luyện. Hiện có 0 phiếu xác nhận từ con người.

## 4. Chi phí và tái lập

Xét duyệt tự động chặn tải kernel Kaggle vì chưa xác minh toàn bộ nội dung được gửi đi. Dữ liệu được giữ tại máy, không tải lên Colab. Đã đối chiếu SHA-256 của trọng số Qwen. RTX 3050 Laptop xử lý 69.095 token vào và 6.650 token ra trong 138,76 giây bao gồm khởi động, trung bình 47,92 token ra/giây. Bộ nhớ GPU toàn thiết bị cao nhất quan sát được 2.977 MiB. NLI dùng 2.516 token trong 14,63 giây, đỉnh cấp phát PyTorch 1.104 MiB. Hai phiên dùng 0 CU. Số dư trên sổ không phải số dư vừa tra trực tuyến.

Từ thư mục gốc cần dữ liệu Ngày 31 đã khóa, công cụ Ngày 10–12, mô hình NLI Ngày 24, đầu ra và phiếu AI Ngày 32. Phát lại trên máy bằng PowerShell trong một phiên riêng.

```powershell
$env:PYTHONPATH = "outputs/day10/vendor"
$env:OPENBLAS_NUM_THREADS = "1"
$py = ".\.venv\Scripts\python.exe"
& $py -X utf8 -m src.utils.freeze_splits --before-training
if ($LASTEXITCODE) { throw "Snapshot mismatch" }
& $py -X utf8 -m src.training.sft_quality_d32
if ($LASTEXITCODE) { throw "Quality replay failed" }
Get-FileHash outputs/day32/quality.json, docs/data_quality_d32.json
```

Để đo mới, dùng bản sao có thư mục Ngày 32 riêng, đặt `Qwen3-4B-Q4_K_M.gguf` trong `outputs/day32`. Chạy module `src.training.sft_teacher_d32` với `generate` rồi `report`. Rà các đầu ra hợp lệ trong `worksheet.json` theo [quy ước Ngày 26](teacher_selection.md), lưu `marks.json` với `reviewer` là `codex_ai` cho lượt chấm AI, `sheet_sha256` và `marks` hai chữ số cho từng chỉ số hợp lệ. Cần chấm lại khi đầu ra thay đổi. Sau đó chạy kiểm tra chất lượng. Nếu teacher mới vượt mọi ngưỡng, phải đánh giá lại quyết định thay vì phát lại biên bản giữ nguyên này.

**Hệ quả cho Ngày 33.** Chưa dùng dữ liệu dự thảo để chạy 50 bước QLoRA. Có thể kiểm tra riêng định dạng ChatML, mặt nạ loss và khôi phục checkpoint bằng dữ liệu kỹ thuật giả lập, tách khỏi tập SFT pháp lý.

## Cập nhật sau Ngày 33

[Lượt kiểm định tiếp theo](sft_recovery.md) dùng bản sao của 160 mẫu đã khóa. Có 44 mẫu qua kiểm tra tự động, 116 mẫu vẫn bị cách ly. Bộ tra cứu dự thảo 1.500 mẫu được kiểm tra riêng. Chưa có mẫu nào được cấp phép huấn luyện.
