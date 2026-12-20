# Corpus v1 và hướng dẫn gán nhãn ngày 10

Ngày 20/12/2026, bản xuất `data/processed/corpus_v1.jsonl` có 7.584 đoạn, 7.540 phiên bản và 14 văn bản nguồn. Dung lượng 15.849.896 byte, UTF-8, mỗi dòng kết thúc bằng LF. SHA-256 của toàn tệp là `354c2160abf0d3d9d5f687b7e1c42b1b006adb137f5673baf3094d52fefeb3c1`.

Đã tái tạo cùng mã băm trên CPU. Kho Hugging Face Dataset riêng tư chứa tệp JSONL và `corpus_v1.sha256`. Đã tải lại cả hai theo mã commit và so khớp từng byte. Biên nhận nằm tại `outputs/day10/receipt.json`. Câu hỏi, nhãn, nhật ký duyệt và bản OCR nằm ngoài gói tải lên.

## Phạm vi sử dụng

- Giữ nguyên ID, trang, vị trí, `verbatim_text`, SHA-256 từng đoạn và từng đơn vị nguồn của [Ngày 7](chunker_d7.md). Ghép lại 34 đơn vị dài theo thứ tự vị trí, kiểm tra UUID và đối chiếu toàn bộ nút với [đồ thị sau rà soát](backlog_review_d8.md). Có 72 đơn vị địa bàn lương.
- Từ danh mục 17 nguồn, tách riêng bản hợp nhất và hai luật chỉ có bản OCR. Cả 13 khối OCR đã được AI rà ảnh và giữ ngoài truy xuất, gồm 8 điều tương lai, 4 khối siêu dữ liệu và 1 biểu mẫu.
- Tất cả dòng hiện có `temporal_scope=document`. Phải lọc theo ngày áp dụng trong khoảng nửa mở trước khi truy xuất. Tại 20/12/2026 có 1.334 đoạn đã hết hiệu lực theo mốc văn bản, 63 đoạn chưa đến ngày áp dụng và 6.187 đoạn trong khoảng. Vẫn phải xét sửa đổi cấp điều khoản và 43 nguồn chuyển tiếp. Không dùng cạnh `located` để tự xác nhận hiệu lực.
- Có 7.300 mã băm nội dung khác nhau nhưng 7.584 mã băm văn bản kèm tiêu đề khác nhau. Giữ các câu trùng chữ ở vị trí pháp lý riêng biệt.

## Kiểm tra chữ và độ dài

Có 263 đoạn từ `nd_374_2025` chứa dấu tách rời. Chỉ chuẩn hóa NFC cho `embedding_text`, lưu `embedding_hash` mới. Không phát hiện ký tự thay thế, ký tự điều khiển bất thường, ký tự vùng dùng riêng hoặc các mẫu lỗi giải mã được kiểm tra. Phép quét không phát hiện được mọi lỗi nhận dạng có hình thức giống chữ hợp lệ.

| Tokenizer và đầu vào | Ít nhất | P50 | P95 | P99 | Dài nhất | Tổng token |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BGE-M3, văn bản kèm tiêu đề và token đặc biệt | 45 | 105 | 204 | 332 | 477 | 872.079 |
| Qwen2.5-7B-Instruct, nguyên văn từng đoạn | 6 | 47 | 162 | 306 | 461 | 463.346 |

Đếm bằng `tokenizers==0.21.4`, tắt cắt ngắn và đệm, lấy phân vị theo thứ hạng làm tròn lên. Cả hai lượt đều có 0 token lạ và 0 đoạn vượt 512 token. Số của Qwen chưa tính mẫu chat, câu hỏi hay nhiều đoạn ghép lại. Chi tiết từng nguồn có trong `data/processed/corpus_v1.eda.json`.

## Nhãn và giới hạn

[Hướng dẫn v1.0](annotation_guideline.md) áp dụng trước khi khóa tập. Sáu khối có 155 mẫu, gồm 132 trả lời, 5 tính toán, 12 hỏi lại và 6 từ chối vì ngoài khoảng hỗ trợ. 137 mẫu cần truy xuất. Đã đối chiếu 175 mã bắt buộc và 64 mã bổ trợ, với một mã có hai vai trò ở các câu khác nhau. Tất cả 238 mã phân biệt khớp bản xuất và nằm trong khoảng hiệu lực theo ngày áp dụng.

Giữ nguyên nháp và lượt rà Ngày 9. Bản `data/eval/review_d10/labels_v1.jsonl` kèm nhật ký thay đổi phân loại lại hai câu chuyển tiếp và một câu thiếu ngày. Phân bố sau rà gồm 138 hiện hành, 8 lịch sử, 6 ngoài khoảng, 2 chuyển tiếp và 1 thiếu ngày. Không có câu nào được con người phê duyệt độc lập. Hai hành động chuyển chuyên gia và ngoài phạm vi còn thiếu trong sáu khối. D11 chốt phân tầng tối thiểu và các điều khoản giữ riêng.

Gemini qua Antigravity đã rà nguyên tắc chung về chứng cứ thay thế và mốc thời gian. Không gửi dữ liệu nhãn trong lượt này. Chạy EDA trên CPU, dùng 0 CU Colab và 0 giờ GPU Kaggle.

## Chạy lại

Dùng môi trường CPU đã cài `requirements-lock.txt`. Cần các tệp cục bộ của Ngày 5, 7, đồ thị sau rà soát, sáu khối gốc, bản nhận xét Ngày 9 và quyết định `data/eval/review_d10/temporal_review.json`. Kho Git chỉ chứa mã, tài liệu và thống kê. Kiểm thử với dữ liệu mô phỏng chạy bằng `python -m pytest tests/test_corpus.py`.

```powershell
python -m pip install --target outputs/day10/vendor --no-deps --only-binary=:all: tokenizers==0.21.4 huggingface-hub==0.36.0
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day10/vendor"
    python -m pip check
    python -m src.ingestion.corpus
} finally {
    $env:PYTHONPATH = $previous
}
```

Trước khi chạy đoạn lệnh trên, lưu đúng tệp [BGE-M3](https://huggingface.co/BAAI/bge-m3/resolve/5617a9f61b028005a4858fdac845db406aefb181/tokenizer.json) vào `outputs/day10/bge/tokenizer.json` và [Qwen](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct/resolve/a09a35458c702b33eeacc393d103063234e8bc28/tokenizer.json) vào `outputs/day10/qwen/tokenizer.json`. Mã kiểm tra SHA-256 trước khi đọc. Chạy lại không ghi đè tệp khác nội dung.

Bước mạng dùng phiên bản Hub trong môi trường chính sau khi khôi phục `PYTHONPATH`. Chỉ khi đã đăng nhập đúng tài khoản và có dataset riêng tư `vn-labor-corpus-v1`, dùng `python -m src.ingestion.publish_corpus`. Lệnh chỉ ghi vào kho trống, kiểm tra phiên bản cha khi ghi, từ chối kho công khai hoặc có tệp lạ. Nếu đã có đúng tên hai tệp, lệnh chỉ tải lại để so sánh.
