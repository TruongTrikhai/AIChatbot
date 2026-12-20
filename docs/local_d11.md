# Ngày 11 · Khả năng chạy Qwen trên máy và quy tắc chia tập

**Kết quả ngày 20/12/2026.** Máy chạy được Qwen2.5-7B-Instruct gốc dạng GGUF Q4_K_M. Với 18 lớp trên RTX 3050, tốc độ sinh trung bình trong phép đo riêng đạt 13,10 token/giây. Trong hai lần trả lời cùng một câu tiếng Việt, tốc độ sinh đạt 6,97 và 7,29 token/giây. Nên dùng cấu hình này để thử từng câu, đo lại khi có ngữ cảnh truy xuất thật.

## Phần cứng và phép đo

- Windows 11, Intel Core i5-12500H, 12 nhân và 16 luồng. RAM hệ điều hành nhìn thấy 15,71 GiB, còn khoảng 5,74 GiB lúc đo. Ổ D còn 113,85 GiB trước khi tải.
- NVIDIA GeForce RTX 3050 Laptop, driver 621.47, VRAM 4.096 MiB, còn 3.962 MiB. Trên máy này Vulkan0 là Intel, Vulkan1 là NVIDIA.
- [Qwen chính chủ](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/tree/bb5d59e06d9551d752d08b292a50eb208b07ab1f) gồm hai phần Q4_K_M tổng cộng 4.683.073.632 byte. Đã đối chiếu SHA-256 của từng phần. [llama.cpp b13548 Windows Vulkan x64](https://github.com/ggml-org/llama.cpp/releases/tag/b13548) chạy từ thư mục dự án. Không cài dịch vụ nền.

| Cấu hình, 8 luồng | Xử lý đầu vào 512 token | Sinh 128 token | Khoảng tốc độ sinh | Đỉnh VRAM quan sát |
| --- | ---: | ---: | ---: | ---: |
| CPU | 37,74 token/s | 7,07 token/s | 7,04–7,09 | Không dùng GPU |
| CPU và 18 lớp trên GPU | 841,72 token/s | 13,10 token/s | 12,66–13,65 | 3.076 MiB |

Mỗi ô tốc độ là trung bình 3 lần chạy của `llama-bench`. [Số liệu từng lần](benchmark_d11.csv) tách xử lý đầu vào và sinh token. VRAM đo bằng `nvidia-smi` trên toàn GPU trong mỗi cấu hình. [Sổ tài nguyên](../logs/compute_budget.csv) ghi tổng 1.536 token vào và 384 token sinh của các lượt đo cho từng cấu hình, không tính khởi động. Giờ GPU cục bộ ước tính từ thời gian chạy tiến trình. Không dùng Colab hoặc Kaggle.

**Kiểm tra tiếng Việt.** Chạy `llama-completion` hai lần riêng với ChatML, nhiệt độ 0, ngữ cảnh 2.048 và tối đa 96 token sinh. Thông báo giả lập nêu phòng đọc chỉ mở 8–11 giờ thứ Bảy. Cả hai lần mô hình đều trả lời đúng rằng 14 giờ đã đóng cửa. Mỗi lần mất 28,6–28,9 giây tính cả khởi động. Xử lý 144 token đầu vào ở 9,96–10,16 token/s. Nhật ký lần hai xác nhận 18/29 lớp trên GPU và 3.078 MiB cấp phát cho mô hình, ngữ cảnh và tính toán. Chênh lệch tốc độ đầu vào với phép thử tổng hợp rất lớn. Khi triển khai cần đo lại thời gian đến token đầu tiên với mô hình đã nạp và bằng chứng thật. Phép thử này chưa đo độ chính xác pháp lý hoặc tốc độ toàn bộ RAG.

### Chạy lại tại thư mục dự án

Giữ hai phần GGUF cùng thư mục. Kiểm tra thiết bị trước khi chọn Vulkan1. Các tệp thực thi, trọng số, câu thử và log nằm ở `outputs/day11`, được Git bỏ qua.

```powershell
$bin = ".\outputs\day11\bin"
$model = ".\outputs\day11\qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf"
& "$bin\llama-bench.exe" --list-devices
& "$bin\llama-bench.exe" -m $model -dev none -ngl 0 -t 8 -p 512 -n 128 -r 3 -o json
& "$bin\llama-bench.exe" -m $model -dev Vulkan1 -ngl 18 -t 8 -p 512 -n 128 -r 3 -o json
& "$bin\llama-completion.exe" -m $model -dev Vulkan1 -ngl 18 --fit off -t 8 -c 2048 -n 96 --temp 0 --no-conversation --no-display-prompt -f outputs/day11/smoke.txt
```

## Khối 7 và nguồn kiểm tra

Thêm 25 câu nhiều căn cứ, gồm 5 câu hợp đồng và 4 câu cho mỗi chủ đề lõi còn lại. Có 13 câu trung bình, 12 câu khó, 2 câu lịch sử. Hai câu cần kết hợp nhiều văn bản. Các câu còn lại kết hợp các phần trong cùng văn bản. Cả 64 mã bắt buộc và 4 mã bổ trợ khớp [corpus v1](corpus_d10.md) tại ngày áp dụng.

Gemini và Claude qua Antigravity rà riêng từng tình huống giả lập với trích đoạn kèm theo. Trong 9 câu bị đánh dấu, Codex sửa 6 đáp án, bổ sung căn cứ cho 3 câu và gửi cả 9 câu qua hai mô hình kiểm tra lại. Các nhóm này có giao nhau. Gemini chấp nhận cả 9. Claude còn 4 nhận xét. Codex đối chiếu lại dữ kiện đã cho, câu dẫn và điều kiện tại [Điều 29](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=11), [Điều 34 và 45](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=18), [Điều 115](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=43) và [Điều 123](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=46). Nhật ký cục bộ giữ nguyên các nhận xét và lý do xử lý. Trạng thái là `ai_reviewed`, chưa có người duyệt độc lập.

Các nguồn khác gồm [Nghị định 145/2020](https://vanban.chinhphu.vn/?pageid=27160&docid=201967), [Luật BHXH 2024](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-so-41-2024-qh15-bao-hiem-xa-hoi-119240723163650489.htm), [Luật Việc làm 2013](https://vanban.chinhphu.vn/?pageid=27160&docid=171410) và [Luật Việc làm 2025](https://xaydungchinhsach.chinhphu.vn/toan-van-luat-viec-lam-119250711173403835.htm). Hiệu lực trong corpus đang ở cấp văn bản.

## Giữ riêng điều khoản và phân tầng

[Quy tắc D11](../configs/heldout_provisions.json) chọn 15 điều thuộc sáu chủ đề, tránh các điều đã dùng trong pilot và giữ tối thiểu 2 mẫu mỗi chủ đề có toàn bộ căn cứ thuộc danh sách. Tính cả khoản, điểm, các phiên bản và mảnh con. Dùng `training_pool` trước khi sinh dữ liệu, lấy mẫu âm và tạo đầu vào SFT. Từ 7.584 đoạn, 76 đoạn bị loại khỏi nguồn huấn luyện, còn 7.508 đoạn trước các bộ lọc khác. Vẫn lập chỉ mục truy xuất đủ 7.584 đoạn.

Trong 180 câu có 163 nhóm tình huống và 291 mã căn cứ khác nhau. Có 19 câu chỉ được vào blind, trong đó 16 câu có toàn bộ căn cứ được giữ riêng, 3 câu kết hợp với nguồn khác. Cần báo riêng hai nhóm này khi đánh giá. Mọi phương án chứng minh, căn cứ bổ trợ, nhóm tình huống và họ diễn đạt đều tham gia kiểm tra. Tất cả nhãn vẫn là `unassigned`. D17 cần rà các biến thể gần nghĩa với pilot và ví dụ công khai trước khi chia tập. D18 mới khóa các tập bằng mã băm.

| Mức tối thiểu cho từng tập | Dev hoặc blind, 120 câu mỗi tập | Dev hoặc release adversarial, 30 câu mỗi tập |
| --- | --- | --- |
| Chủ đề | Mỗi chủ đề lõi 10, đa chủ đề 1, ngoài phạm vi 3 | Mỗi nhóm 1 |
| Dễ / trung bình / khó | 15 / 30 / 12 | 0 / 4 / 10 |
| Một / nhiều / không căn cứ | 25 / 30 / 12 | 2 / 5 / 6 |
| Hiện hành / lịch sử / chuyển tiếp / sắp hiệu lực / thiếu ngày / ngoài khoảng / không áp dụng | 60 / 4 / 2 / 1 / 1 / 2 / 3 | 3 / 2 / 2 / 1 / 2 / 1 / 1 |
| Trả lời / tính / hỏi lại / từ chối / ngoài phạm vi / chuyển chuyên gia | 65 / 2 / 5 / 3 / 3 / 2 | 5 / 0 / 2 / 2 / 1 / 1 |

Các ngưỡng trên là lựa chọn thiết kế D11 để bảo đảm có mẫu đại diện, chưa đủ để suy luận thống kê cho từng nhóm nhỏ. Một câu được tính trên cả năm trục. Trong 120 câu còn cần soạn, ưu tiên ít nhất 8 câu ngoài phạm vi, 6 câu chuyển chuyên gia, 4 câu từ chối và 2 câu hỏi lại. Về thời gian cần thêm ít nhất 2 câu lịch sử, 6 chuyển tiếp, 4 sắp hiệu lực, 5 thiếu ngày và 8 không áp dụng. Đây là thiếu hụt cộng gộp. Đạt tổng vẫn phải kiểm tra từng tập sau khi chia theo nhóm.

Chạy `python -m src.utils.check_holdout` với các tệp riêng trên máy để kiểm tra lại. Nháp ở `data/eval/block_07_multi_evidence.jsonl`. Thư mục `data/eval/review_d11` lưu bản rà khối 7, `labels_v1.jsonl` ghép nguyên bản D10 với khối mới và `blind_constraints.jsonl` ghi ràng buộc từng câu. GitHub chỉ chứa số liệu tổng hợp, quy tắc và kiểm thử mô phỏng.
