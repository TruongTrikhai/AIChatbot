# Ngày 23 · So sánh truy xuất trên Dev

**Quyết định ngày 21/12/2026.** Giữ BM25 whitespace và bộ lọc hiệu lực. Mỗi nhánh lấy 40 ứng viên, hợp nhất với RRF 20, xếp hạng lại 25 đoạn bằng BGE. Dùng tối đa 5 đoạn đầu làm điểm xuất phát để thêm điều khoản cha và dẫn chiếu một bước. [Cấu hình mặc định](../configs/settings.py) đã cập nhật. Ngày 30 mới chốt retriever cuối cùng.

**Kết quả chính.** Sau mở rộng, 65/93 câu tìm đủ căn cứ trong 10 đoạn đầu (69,89%). Mục tiêu 85% cần ít nhất 80 câu, còn thiếu 15. Nếu xét tất cả đoạn vừa ngân sách 2.400 token thì 69/93 câu đủ căn cứ (74,19%). [Dữ liệu tổng hợp](ablation_d23.json) lưu cả kết quả bất lợi, cấu hình bộ tách từ, mã băm và khoảng tin cậy.

## Phạm vi và cách tính

- [Dev v1](../configs/split_manifest.json) có 120 câu. Tính điểm trên 93 câu có căn cứ bắt buộc, trong đó 47 câu cần nhiều căn cứ. Loại 27 câu không yêu cầu căn cứ khỏi mẫu số. Cả 93 câu đều có ít nhất một bộ căn cứ còn hiệu lực theo kho. Chỉ dùng nhãn Dev. Kiểm tra khóa tập còn lại bằng mã băm.
- Truy xuất trực tiếp với ngày áp dụng trong nhãn để cô lập ảnh hưởng của từng thành phần. Không gọi bộ định tuyến, tra cứu chính xác, mô hình sinh hay trình kiểm chứng câu trả lời. Kết quả chưa bao gồm lỗi suy ra ngày hoặc chất lượng tư vấn.
- Cùng 7.584 đoạn, 7.540 phiên bản của 7.540 mã điều khoản trong 14 văn bản. Có 23 câu sinh thêm truy vấn viết lại. Giữ cả hai dạng, bỏ truy vấn trùng. Từng thứ hạng là một đoạn. Nhiều đoạn của cùng phiên bản vẫn chiếm nhiều vị trí.
- [Bộ chấm](../src/training/evaluator.py) so đúng mã phiên bản. Hit chỉ cần một căn cứ. Recall là tỷ lệ tìm thấy của bộ hợp lệ có độ phủ cao nhất. Đủ bộ yêu cầu tìm trọn ít nhất một bộ. Không gộp các bộ thay thế. MRR lấy nghịch đảo vị trí đúng đầu tiên, ngoài ngưỡng tính 0. Riêng E5a đo thêm lượng nguyên văn thực sự lấy được.
- Ưu tiên tỷ lệ đủ bộ ở top 10, sau đó Recall@5 và MRR@5. Nếu bằng nhau, giữ cấu hình gặp trước trong lưới tăng dần. Chọn tuần tự bộ tách từ, tham số hợp nhất và số đoạn xếp hạng lại. Đây là lựa chọn trên Dev. Các khoảng tin cậy 95% mô tả biến thiên từ 10.000 lần lấy mẫu ghép cặp theo 85 nhóm tình huống, seed 20261217, chưa hiệu chỉnh việc thử nhiều cấu hình.

## E1–E4 · Xếp hạng

| Phương án | Hit@5 | Recall@5 | MRR@5 | Recall@10 | Đủ bộ @10 |
|---|---:|---:|---:|---:|---:|
| E1 whitespace | 74,19% | 59,23% | 0,632 | 64,78% | 49/93 |
| E1 underthesea | 75,27% | 59,59% | 0,609 | 61,74% | 43/93 |
| E1 n-gram từ và ký tự | 78,49% | 62,54% | 0,669 | 64,70% | 48/93 |
| E2 Dense BGE-M3 | 86,02% | 69,09% | 0,723 | 74,46% | 52/93 |
| E3 Hybrid RRF | 84,95% | 66,85% | 0,727 | 74,64% | 56/93 |
| E4 BGE reranker | 89,25% | 71,33% | 0,786 | 76,52% | 56/93 |

**Bộ tách từ.** Whitespace hơn n-gram đúng 1 câu theo tiêu chí chính. N-gram có Recall@5 cao hơn. Chênh lệch đủ bộ của whitespace so với n-gram là +1,08 điểm phần trăm, khoảng 95% từ 0 đến +3,37. Giữ chỉ mục `v1_whitespace_eb86b87e168aa48b.sqlite` với chuẩn hóa NFC, giữ dấu, k1 1,2 và b 0,75. BM25 là bộ truy xuất từ khóa độc lập. Không dùng đầu ra sparse của BGE.

**Hợp nhất.** Với E1 và E2, cùng đoạn có nhiều điểm thì lấy điểm lớn nhất. E3 cộng `1 / (k + vị trí)` cho từng danh sách gốc hoặc viết lại có đoạn đó. Mỗi danh sách bỏ trùng trước khi đánh số từ 1. Bảng dưới là số câu đủ bộ trong top 10.

| Độ sâu mỗi danh sách | k 10 | k 20 | k 40 | k 60 | k 100 |
|---|---:|---:|---:|---:|---:|
| 10 | 54 | 54 | 54 | 54 | 54 |
| 20 | 55 | 55 | 55 | 55 | 55 |
| 40 | 55 | **56** | 55 | 54 | 54 |

Chia 5 phần theo nhóm tình huống, chọn lại bộ tách từ và RRF trên 4 phần rồi đo trên phần còn lại. E3 đạt 54/93 câu đủ bộ ngoài phần dùng để chọn. Ba lần chọn cùng cấu hình như toàn bộ Dev. Chênh lệch nhỏ cho thấy lựa chọn còn nhạy với mẫu. Kiểm tra chéo này chỉ áp dụng đến E3.

**Xếp hạng lại.** Khi chấm 10, 15 hoặc 25 ứng viên, E4 lần lượt tìm đủ bộ trong top 10 cho 56, 55 và 56 câu. Chọn 25 vì Recall@5 đạt 71,33% so với 71,06% khi dùng 10. So với E3, có 3 câu được cải thiện và 3 câu bị mất bộ căn cứ. Trong 25 ứng viên E3 đã có đủ căn cứ cho 62 câu. Có 31 câu thiếu căn cứ ngay trước bước xếp lại. Chỉ thay đổi thứ tự 25 ứng viên sẽ không khắc phục được 31 câu này.

## RQ1 · E6a và hiệu lực theo ngày

Cố định chỉ mục, trọng số, câu hỏi và tham số E3. Đối chứng OFF chỉ chạy ngoại tuyến. Khi bật, cả BM25 và Dense lọc trước top K, áp dụng các mốc hiệu chỉnh của Ngày 21. Đếm số đoạn đúng khoảng hiệu lực trong 10 kết quả đầu của từng câu.

| Nhóm | Đoạn đúng ngày OFF → ON | Câu đủ bộ @10 OFF → ON |
|---|---:|---:|
| Tất cả | 815/930 → 930/930 | 55/93 → 56/93 |
| Lịch sử | 17/40 → 40/40 | 3/4 → 3/4 |
| Chuyển tiếp | 29/30 → 30/30 | 1/3 → 1/3 |
| Văn bản sắp có hiệu lực | 4/20 → 20/20 | 1/2 → 2/2 |

Tỷ lệ đoạn đúng ngày tăng 12,37 điểm phần trăm (khoảng 95% từ +7,93 đến +17,63). Có 46 câu được loại hết kết quả sai ngày. Tỷ lệ đủ căn cứ chỉ tăng 1 câu. Bốn câu lịch sử quá ít để suy rộng. Các mốc phản ánh dữ liệu trong kho, chưa xác nhận độc lập nội dung pháp lý hoặc tính đúng của điều khoản chuyển tiếp.

## RQ2 · E5a và ranh giới đoạn

Cả ba nhánh dùng BM25 whitespace trên nguyên văn, không thêm tiêu đề phân cấp. Hai nhánh cố định cắt liên tiếp mỗi 200 hoặc 400 ký tự, không chồng lấn. Dừng ở ranh giới văn bản và khi khoảng hiệu lực thay đổi. Đối chiếu lại toàn chuỗi và tổng ký tự từng phiên bản. Mã điều khoản và phiên bản tương ứng một đối một ở v1. Nhánh theo cấu trúc giữ ranh giới đoạn của kho v1.

Một căn cứ chỉ được tính đủ khi đã thu về toàn bộ ký tự ngoài khoảng trắng của phiên bản, kể cả khi cần ghép nhiều đoạn. Đo riêng tỷ lệ ký tự thu về để phản ánh trường hợp chỉ khớp một phần. Cột ngân sách lấy tiền tố gồm các đoạn nguyên vẹn trong 2.400 token Qwen, gồm dấu phân cách, không giới hạn ở top 10.

| Ranh giới | Số đoạn | Recall@10 nguyên vẹn | Đủ bộ @10 | Đủ bộ theo ngân sách | Đủ bộ nhiều căn cứ theo ngân sách | Tỷ lệ ký tự theo ngân sách |
|---|---:|---:|---:|---:|---:|---:|
| 200 ký tự | 7.729 | 33,51% | 22/93 | 36/93 | 6/47 | 73,26% |
| 400 ký tự | 3.926 | 54,39% | 36/93 | 45/93 | 11/47 | 78,35% |
| Theo cấu trúc | 7.584 | 68,28% | 51/93 | 56/93 | 15/47 | 74,10% |

Theo cấu trúc tăng 11,83 điểm phần trăm tỷ lệ đủ bộ so với 400 ký tự ở cùng trần token (khoảng 95% từ +1,08 đến +22,83). Đoạn 400 ký tự lại thu về tỷ lệ ký tự cao hơn. Kết luận phụ thuộc mục tiêu lấy trọn điều khoản. Phép đo này dùng nguyên văn nên không so trực tiếp với E1 có tiêu đề và E4 có mô hình xếp hạng lại.

## RQ2 · E5b và E5c

Giữ cùng tối đa 5 đoạn E4, dành 1.200 token cho đoạn gốc và 1.200 cho phần thêm. Chỉ đi một bước. Bỏ trùng, kiểm tra hiệu lực và tính lại chi phí toàn chuỗi. Không tính đích vượt ngân sách, liên kết đọc thêm hay nội dung chưa đưa vào ngữ cảnh. Hai cột đủ bộ cuối dùng toàn bộ ngữ cảnh thực tế.

| Cha | Dẫn chiếu | Đủ bộ @10 | Đủ bộ trong ngữ cảnh | Nhiều căn cứ | Token TB | Mở rộng P50 / P95 (ms) |
|---|---|---:|---:|---:|---:|---:|
| Tắt | Tắt | 51/93 | 51/93 | 9/47 | 822 | 0,05 / 0,09 |
| Bật | Tắt | 62/93 | 62/93 | 17/47 | 1.060 | 1,21 / 2,65 |
| Tắt | Bật | 58/93 | 59/93 | 17/47 | 1.101 | 0,53 / 11,07 |
| Bật | Bật | 65/93 | 69/93 | 24/47 | 1.310 | 1,82 / 17,07 |

Ở nhóm nhiều căn cứ, thêm cha tăng 8 câu, sau đó thêm dẫn chiếu tăng tiếp 7 câu. Vẫn còn 23/47 câu thiếu ít nhất một căn cứ trong ngữ cảnh. Khi dùng cả 2.400 token chỉ để lấy thêm đoạn từ 25 ứng viên E4, trung bình lấy được 13,46 đoạn và 2.284 token, đủ bộ cho 60/93 câu và 18/47 câu nhiều căn cứ. Mở rộng cả hai loại tăng ròng 9 câu so với đối chứng này (11 tăng, 2 giảm, chênh lệch +9,68 điểm phần trăm, khoảng 95% từ +2,97 đến +17,58).

## Chi phí và tái lập

- RTX 3050 Laptop tại máy. BGE-M3 mã hóa 116 chuỗi, 5.036 token. So khớp toàn bộ thứ tự top 40 từ cosine trực tiếp với Qdrant cho 116/116 chuỗi. BGE reranker FP16 chấm 2.325 cặp, 453.206 token, 34,78 giây cho cả lô, đỉnh 1.130 MiB. Tái chạy E3 và E4 bằng VectorStore với điểm mô hình đã lưu khớp 93/93 câu. [Sổ tài nguyên](../logs/compute_budget.csv) gồm cả thời gian khởi động. Phát sinh 0 CU Colab và 0 giờ GPU Kaggle.
- P50/P95 cho tìm kiếm BM25 top 40 trên các dạng truy vấn mỗi câu lần lượt là 186/458 ms với whitespace, 93/299 ms với underthesea và 1.971/4.754 ms với n-gram. Thời gian mở rộng trong bảng chỉ tính lời gọi mở rộng. Các số đo trên máy này chưa đại diện độ trễ của một lượt hỏi đáp.
- Claude Sonnet và Gemini qua Antigravity rà phương pháp, gồm kiểm tra theo nhóm, trường hợp cắt ngang căn cứ và đối chứng cùng ngân sách. Claude rà lại số học từ số đếm tổng hợp. Dữ liệu từng câu, nhãn và thứ hạng chi tiết chỉ lưu tại máy.

Cần Dev đã khóa, chỉ mục và môi trường GPU ngoại tuyến của [Ngày 12](indexes_d12.md), tokenizer Qwen [Ngày 10](corpus_d10.md), reranker [Ngày 14](reranker_d14.md) và đồ thị Ngày 21. Chạy từ thư mục dự án.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m src.utils.freeze_splits --before-training
$prev = $env:PYTHONPATH
$threads = $env:OPENBLAS_NUM_THREADS
try {
    $env:PYTHONPATH = "outputs/day10/vendor;outputs/day12/segment"
    $env:OPENBLAS_NUM_THREADS = "1"
    .\.venv\Scripts\python.exe -X utf8 -m src.utils.ablation_dev
} finally {
    $env:PYTHONPATH = $prev
    $env:OPENBLAS_NUM_THREADS = $threads
}
```

[Chương trình](../src/utils/ablation_dev.py) lưu các kết quả trung gian trong `outputs/day23`. Dùng thư mục kết quả trống khi cần đo lại thời gian hoặc thay đổi chỉ mục. Lệnh chạy lại dùng kết quả trung gian nếu đầu vào khớp. Chỉ công bố bản tổng hợp `report.json`. [Các phép đối chứng](../src/training/retrieval_controls.py) và [kiểm thử](../tests/test_ablation_dev.py) không cung cấp đường truy xuất bỏ lọc thời gian cho chatbot.
