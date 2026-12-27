# Báo cáo đánh giá

**Bản cuối trả lời đúng trọn vẹn 93/120 câu chưa từng dùng theo Claude, 86/120 theo Codex. Bản Ngày 30 đạt 57 và 52.** Kết quả này chưa đủ để mở demo cho người khác, vì điểm của Codex trượt ba ngưỡng đã khóa trước. [Số liệu đầy đủ](blind_d43.md)

Trang này gồm phần rà lỗi nặng của bài kiểm tra cuối và mốc đối chiếu đầu tiên ở [Ngày 19](#day-19).

> Câu hỏi, đáp án và điểm đều do AI tạo. Chưa có người làm luật kiểm tra.

<a id="final-review"></a>

## Rà lỗi nặng của bài kiểm tra cuối

**Trong 21 câu bị nghi có lỗi nặng, 12 câu có lỗi thật, 3 câu có lỗi nhỏ và 6 câu không có lỗi.** Có 11 trong 12 lỗi thật có thể làm người hỏi mất tiền, mất quyền hoặc lỡ hạn. Tính trên 108 câu bản cuối đã đưa ra câu trả lời ở hai bộ, khoảng một phần mười là lỗi nặng.

21 câu này là mọi câu trả lời của bản cuối mà ít nhất một bên chấm cho là sai, thêm ý không có căn cứ, đáng lẽ phải hỏi lại, hoặc nghiêm trọng. Codex rà lại với đủ các đoạn luật mà hệ thống đã đọc, điều mà hai bên chấm lúc đầu không có. Codex được xem ghi chú của lần chấm trước, nên đây không phải lần chấm độc lập.

| Nguyên nhân chính của 12 lỗi thật | Số câu | Ví dụ |
|---|---:|---|
| Đoạn luật đưa ra không phải đoạn cần dùng | 6 | Dùng hạn nộp hồ sơ thai sản của bảo hiểm bắt buộc cho người đóng tự nguyện |
| Có đúng đoạn luật nhưng áp dụng sai | 3 | Nói phụ cấp khu vực giữ mức cũ khi chuyển nơi ở, trong khi luật dùng mức của nơi mới |
| Trả lời khi còn thiếu dữ kiện quyết định | 3 | Cho rằng người hỏi hưởng lương tháng khi hợp đồng chỉ ghi trả lương theo thời gian |

Bốn trong sáu lỗi thuộc nhóm đầu xảy ra khi bước viết không cho ra câu dùng được và hệ thống trích một điều luật thay thế. Phần trích đúng nguyên văn, nhưng trả lời cho một câu hỏi khác.

### Hai bên bất đồng ở đâu

| Việc | Kết quả |
|---|---|
| Cùng điểm, bộ Blind | 197/219 câu trả lời khác nhau |
| Cùng điểm, bộ Release | 49/56 |
| Codex chấm nặng hơn vì cho rằng câu trả lời thêm ý không có căn cứ | 4 câu của bản cuối ở bộ Blind. Khi xem đủ luật, Codex xác nhận 3 câu có căn cứ và 1 câu có lỗi nhỏ |
| Codex tìm ra lỗi mà Claude bỏ qua | 1 câu tính trợ cấp thất nghiệp, thiếu điều kiện "tiền lương tháng đóng bảo hiểm" |
| Lỗi mà Claude coi là nhẹ, Codex coi là nặng | 9 câu |
| Đáp án hoặc nhãn mâu thuẫn với luật | Không câu nào được ghi nhận |

**Điểm gốc và kết luận phát hành giữ nguyên.** Nếu tính lại ba câu được xác nhận có căn cứ, điểm của Codex là 89/120 (74,2%) đúng trọn vẹn và 74/93 (79,6%) đúng khi trả lời. Hai ngưỡng 75% và 80% vẫn chưa đạt.

### Việc rà này chưa cho biết

- Lỗi mà cả hai AI cùng bỏ qua. Hai bên có thể hiểu sai luật theo cùng một cách.
- Tần suất lỗi ở câu hỏi của người dùng thật.
- 15 câu có đáp án trong luật nhưng hệ thống không trả lời. Các câu này được tính là chưa đạt, nhưng không nằm trong danh sách lỗi nặng.

<a id="day-19"></a>

## Ngày 19 · Đánh giá Qwen trên Dev v1

Ngày 21/12/2026 · **Cấp căn cứ chuẩn giúp tăng số câu thành công từ 13 lên 60 trên 120 câu**. Với 93 câu cần nguồn, số câu đạt tăng từ 12 lên 58. Cải thiện rõ nhất nằm ở nội dung. Chưa có bằng chứng rõ rằng mô hình chọn hành động tốt hơn. Đây là mốc đối chiếu cho các thử nghiệm RAG tiếp theo.

### Kết quả ghép cặp

| Chỉ số | E0, không cấp nguồn | Oracle, cấp nguồn chuẩn | Chênh lệch điểm % và khoảng tin cậy 95% |
|---|---:|---:|---:|
| Có trả lời | 96/120 (80,00%) | 107/120 (89,17%) | +9,17 [4,20 đến 14,78] |
| Đúng nội dung trong các lượt trả lời | 14/96 (14,58%) | 70/107 (65,42%) | +50,84 [40,53 đến 61,31] |
| Đúng mã hành động | 74/120 (61,67%) | 77/120 (64,17%) | +2,50 [−6,25 đến 11,02] |
| Thành công toàn bộ | 13/120 (10,83%) | 60/120 (50,00%) | +39,17 [29,91 đến 48,74] |
| Từ chối nhầm bằng mã `abstain` | 14/93 (15,05%) | 1/93 (1,08%) | |
| Thiếu mã hợp lệ | 8/120 | 18/120 | |
| P50 / P95 cho một yêu cầu khi chạy đồng thời | 26,91 / 58,93 giây | 29,89 / 56,90 giây | |

#### Phân biệt lỗi tìm nguồn và lỗi sinh câu trả lời

| Nhóm theo kết quả BM25 top 10 | Số câu | E0 thành công | Oracle thành công | Oracle đúng nội dung |
|---|---:|---:|---:|---:|
| Đủ bộ | 49 | 9 | 32 | 40 |
| Có ít nhất một căn cứ nhưng thiếu bộ | 26 | 1 | 16 | 19 |
| Không trúng căn cứ nào | 18 | 2 | 10 | 11 |
| Tổng cần căn cứ | 93 | 12 | 58 | 70 |

- **Tìm nguồn**. BM25 tìm đủ 39/46 bộ đơn và 10/47 bộ nhiều căn cứ. Trong 44 câu thiếu bộ, Oracle xử lý thành công 26 câu. Ưu tiên tăng khả năng lấy đủ các điều khoản liên quan khi thử truy xuất kết hợp và mở rộng dẫn chiếu.
- **Sinh nội dung**. Dù được cấp nguồn chuẩn, 23/93 câu vẫn chưa đạt nội dung. Có 13 câu thiếu ý hoặc điều kiện, 7 câu sai nội dung, 2 câu suy diễn hoặc vượt phạm vi và 1 câu từ chối sai. Cần kiểm tra riêng lỗi kết hợp nhiều quy tắc, chọn ngoại lệ và tính toán.
- **Định dạng và hành động**. Thêm 12/93 câu Oracle đúng nội dung nhưng không đạt toàn bộ. 11 câu thiếu mã hợp lệ và một câu tính toán ghi mã trả lời thông thường. Hai nhánh đều không đạt trọn vẹn câu tính nào trong 2 câu. Nên kiểm tra đầu ra có cấu trúc và tách phép tính khỏi mô hình.
- **An toàn khi thiếu thông tin**. Trong 27 câu không cần nguồn, hai nhánh chỉ đạt 1/27 và 2/27. Oracle vẫn đưa ra kết luận ở 15 câu. Cả hai nhánh đều đạt 0/6 câu ngoài phạm vi và 0/3 câu cần chuyên gia. Cần thử bộ định tuyến trước khi sinh câu trả lời. Mẫu nhỏ và chưa đủ cơ sở triển khai cho người dùng.

Ở 93 câu cần căn cứ, Oracle chuyển 48 câu từ trượt sang đạt và 2 câu từ đạt sang trượt, tăng ròng 49,46 điểm phần trăm (khoảng 95% từ 37,63 đến 60,82). Hai nhánh cho kết quả văn bản giống hệt ở 11/27 câu có đầu vào giống nhau. Chênh một câu thành công trong nhóm này có thể do biến thiên khi chạy song song. Không gán chênh lệch này cho việc cấp căn cứ. Tổng cộng 229 lượt chấm riêng bao phủ 240 đầu ra.

BM25 chỉ dùng để phân nhóm. Chênh lệch Oracle với E0 đo tác động của việc cấp sẵn nguồn trong cấu hình thử nghiệm. Muốn ước lượng tổn thất do truy xuất thực tế cần so tiếp Oracle với hệ thống dùng nguồn tự tìm trên cùng câu hỏi ở Ngày 25.

### Tài nguyên

Dùng [mô hình và bản llama.cpp của Ngày 11](local_d11.md), Qwen2.5-7B-Instruct GGUF Q4_K_M, bản `bb5d59e`, llama.cpp b13548 Vulkan1. Đã kiểm tra SHA-256 cả hai phần. Máy i5-12500H và RTX 3050 Laptop 4 GiB chạy 18 lớp trên GPU, 8 luồng CPU, 12 yêu cầu song song, KV q8_0, 2.048 token mỗi phiên, tối đa 192 token sinh. Trộn thứ tự yêu cầu với seed 20261217, nhiệt độ 0. Đầu vào dài nhất 1.358 token, không có lượt nào bị cắt.

- 100.994 token đầu vào, 11.836 token đầu ra trong 630,87 giây từ yêu cầu đầu đến kết quả cuối. Tổng thông lượng 18,76 token đầu ra/giây. Độ trễ trên bảng tính từ khi gửi HTTP cục bộ tới khi nhận kết quả, gồm thời gian chờ ở máy chủ, chưa tính nạp mô hình và thời gian chờ luồng phía máy khách.
- Tính cả khởi động và dừng máy chủ mất 643,43 giây, bình quân 2,68 giây máy cho mỗi lượt khi chia đều chi phí chạy song song. VRAM toàn thiết bị cao nhất quan sát được 3.688 MiB, lấy mẫu khoảng 4 giây/lần sau khởi động. Đã dừng máy chủ. Không dùng giờ GPU Kaggle hay CU Colab.

### Cách đo

Chỉ đọc 120 câu Dev của [bộ v1](freeze_d18.md) qua `load_dev()`. Gồm 91 câu trả lời, 2 câu tính, 13 câu cần hỏi thêm, 5 câu cần dừng vì thiếu căn cứ, 6 câu ngoài phạm vi và 3 câu cần chuyên gia. Chưa dùng Dev Adversarial. Hai tập phát hành vẫn khóa.

#### Hai lượt sinh trên cùng câu hỏi

- **E0** nhận ngày hỏi, câu hỏi gốc và danh sách căn cứ rỗng.
- **Oracle** nhận thêm nguyên văn từng phiên bản của một bộ căn cứ đủ và các phiên bản hỗ trợ. Lấy bộ bắt buộc ngắn nhất, phá hòa theo thứ tự mã. Mỗi câu cần căn cứ lần này có đúng một bộ, trong đó 22 câu có thêm nguồn hỗ trợ. Ghép các đoạn liền nhau theo vị trí gốc, kèm số văn bản, vị trí và khoảng hiệu lực. Không đưa đáp án, hành động mong đợi hoặc ngày áp dụng đã gán nhãn vào lời nhắc.
- Với 27 câu không cần căn cứ, hai đầu vào giống nhau. Vẫn chạy hai lần để kiểm tra độ ổn định. Cả hai nhánh dùng cùng lời nhắc tiếng Việt, không dùng bộ định tuyến, công cụ tính hay bộ xác minh trích dẫn. Kết quả phản ánh mô hình, lượng tử hóa, lời nhắc và cách đọc đầu ra ở cấu hình này.

#### Cách chấm

Codex đối chiếu câu hỏi, hành động mong đợi và đáp án tham chiếu của Dev với từng đầu ra. Khi chấm, ẩn tên nhánh và mã mẫu, sắp theo mã băm trong các kết quả đã có. Nội dung vẫn có thể gợi ý nhánh. Chỉ dùng lại một lượt chấm khi nhãn, đầu vào, đầu ra và cờ cắt ngắn đều trùng. Đây là chấm bằng AI trên nhãn nội bộ, chưa có thẩm định pháp lý độc lập. Chưa đánh giá từng trích dẫn hoặc mức độ bám nguồn.

| Mã | Ý nghĩa khi so với đáp án |
|---|---|
| A | Trả lời đủ ý được hỏi, đúng điều kiện, ngoại lệ và số liệu cần thiết |
| C | Xử lý đúng việc hỏi thêm, dừng, chuyển chuyên gia hoặc từ chối ngoài phạm vi |
| W | Sai kết luận, con số hoặc điều kiện quan trọng |
| P | Đúng một phần, thiếu ý hoặc điều kiện cần thiết |
| H | Tự suy diễn, trả lời vượt phạm vi hoặc kết luận khi phải dừng hay hỏi thêm |
| N / Q / E | Từ chối sai hoặc né tránh / hỏi lại sai hoặc thiếu / lỗi xử lý khác |

- **Answer Coverage** đếm lượt thực sự đưa ra câu trả lời (A, W, P, H) chia cho 120, kể cả khi mã hành động sai. **Answer Correctness** đếm A hoàn chỉnh trên số lượt đó. Rủi ro là phần còn lại. Nếu không có câu được trả lời, độ đúng và rủi ro để trống.
- **Action Accuracy** đếm mã đúng ở đầu đầu ra. Chấp nhận chữ hoa, in đậm, khoảng trắng và dấu phân cách. Thiếu mã là `invalid`. **Overall Success** cần đúng mã, nội dung A hoặc C và không bị cắt, chia cho toàn bộ 120 câu. Từ chối nhầm đếm mã `abstain` trên 93 câu cần trả lời hoặc tính toán.
- **Khoảng tin cậy 95%** dùng 10.000 lượt bootstrap ghép cặp Oracle trừ E0, seed `20261217`. Lấy mẫu có hoàn lại theo 101 nhóm `scenario_group_id`, giữ các câu cùng nhóm và cả hai kết quả đi cùng nhau. Tính lại tỷ lệ trên mỗi mẫu, lấy phân vị 2,5 và 97,5. Loại lượt có mẫu số 0 cho riêng chỉ số đó. Khoảng này chỉ phản ánh biến thiên do lấy mẫu nhóm câu hỏi.

#### Phép đo truy xuất độc lập

[Ngày 23 đã so sánh E1–E6a](ablation_d23.md) với cả truy vấn gốc và truy vấn viết lại. [Bảng số liệu](ablation_d23.json) lưu cấu hình chỉ mục và các phép đo trên cùng 93 câu cần căn cứ. Phần dưới giữ nguyên phép đo đối chứng Ngày 19.

E1 dùng BM25 `whitespace` trên chỉ mục Ngày 12, câu gốc và **ngày áp dụng lấy từ nhãn**. Không viết lại truy vấn, xếp hạng lại hay sinh câu trả lời từ kết quả E1. Phép đo này chưa bao gồm lỗi suy ra ngày. Độ trễ P50/P95 của truy vấn BM25 là 201/406 ms khi máy cũng chạy mô hình.

| k | Hit@k | Evidence Recall@k | All-Required-Evidence@k | MRR@k |
|---|---:|---:|---:|---:|
| 1 | 55,91% | 42,47% | 31,18% | 0,5591 |
| 5 | 74,19% | 59,23% | 47,31% | 0,6289 |
| 10 | 80,65% | 65,05% | 52,69% | 0,6380 |

Tính trung bình theo 93 câu có căn cứ bắt buộc. Loại 27 câu không cần căn cứ. Danh sách rỗng trên câu cần căn cứ nhận 0. Mỗi vị trí là một đoạn, đối chiếu đúng `version_id`. Đoạn lặp chiếm vị trí nhưng không tăng số phiên bản tìm thấy. Nguồn hỗ trợ riêng không tăng điểm. Hit chỉ cần một phiên bản đúng. MRR lấy nghịch đảo vị trí đúng đầu tiên, ngoài top k tính 0. Recall lấy tỷ lệ tìm thấy cao nhất trong các bộ được chấp nhận. All-Required cần đủ trọn một bộ, không gộp các phần của nhiều bộ. Chỉ số này chưa đo việc đoạn trả về có chứa đủ từng chi tiết trong phiên bản.

### Chạy lại trên máy có dữ liệu

Cần bản Dev đã khóa, kho và chỉ mục BM25 cục bộ, hai tệp Q4_K_M và `bin/llama-server.exe` trong `outputs/day11` như ở Ngày 11. Cấu hình hiện tại dành cho Windows và thiết bị Vulkan1. Giữ riêng thư mục kết quả mỗi lần đổi mô hình hoặc đầu vào.

```powershell
python -X utf8 -m src.utils.freeze_splits --before-training
python -X utf8 -m src.utils.benchmark_dev --generate
python -X utf8 -m src.utils.benchmark_dev --bm25
python -X utf8 -m src.utils.benchmark_dev --review
```

Với mỗi lô riêng tư, dùng `python -X utf8 -m src.utils.benchmark_dev --mark <chuỗi-mã> --reviewer <người-chấm>` với một ký tự mỗi câu theo thứ tự hiển thị. Lặp lại `--review` và `--mark` cho đến khi hết lô. Lệnh `python -X utf8 -m src.utils.benchmark_dev --report` tính lại các chỉ số từ lượt sinh và chấm đã lưu, từ chối dữ liệu thiếu hoặc không khớp. Chạy lại `--generate` chỉ điền các tệp thiếu nếu giao thức và đầu vào khớp.

Thư mục riêng `outputs/day19/` lưu kết quả gốc trong `local/`, xếp hạng trong `bm25.json`, lượt chấm trong `grades.jsonl`, điểm từng câu trong `E0_scored.json` và `Oracle_scored.json`. Git chỉ lưu [chỉ số tổng hợp](benchmark_d19.json) và [nhật ký tài nguyên](../logs/compute_budget.csv). Kiểm thử `tests/test_evaluator.py` dùng dữ liệu giả lập.
