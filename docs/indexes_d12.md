# Ngày 12 · Chỉ mục truy xuất cho corpus v1

**Kết quả.** Đã lập chỉ mục đủ 7.584 đoạn cho Qdrant và ba biến thể BM25. Giữ nguyên cả 76 đoạn được đánh dấu [giữ riêng khi sinh dữ liệu huấn luyện](local_d11.md). Các phép thử dưới đây dùng cụm từ độc lập với tập đánh giá. Chưa chọn bộ tách từ thắng cuộc. Việc đó cần kết quả trên Dev ở D23.

## BGE-M3 và Qdrant

Dữ liệu đưa lên Kaggle riêng tư chỉ gồm `qdrant_point_id` và `embedding_text`. Đã kiểm tra lại cờ riêng tư của dataset và script. Tác vụ T4 có giới hạn 1.800 giây, chuyển từ trạng thái xếp hàng sang `CANCEL_ACKNOWLEDGED` với thông báo `Canceled by request`. Không xác định được bên gửi yêu cầu hủy. Lần kiểm tra sau đó cho thấy còn 30/30 giờ GPU. Kết quả chạy lại ngày 21/12 được ghi ở phần tiếp theo.

Bản dùng cho chỉ mục được tạo trên **RTX 3050 Laptop** tại máy. Đã đối chiếu SHA-256 trọng số của [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3/tree/5617a9f61b028005a4858fdac845db406aefb181). Dùng PyTorch 2.7.1+cu128, Transformers 4.52.4, FP16, lô 12, xếp theo độ dài và trả về thứ tự gốc. Lấy vector CLS, chuẩn hóa L2 bằng FP32, lưu 1.024 chiều và dùng cosine. Không cắt đoạn. Thời gian mã hóa 56,48 giây, đỉnh bộ nhớ do PyTorch cấp phát 1.220 MiB. [Sổ tài nguyên](../logs/compute_budget.csv) tính 872.098 token gồm 3 câu thử, 0 CU Colab.

- Tệp `outputs/day12/local/bge_v1.npz` có SHA-256 `116cc81b76595b210e3d353fc263d0b39559acc2325a842d02e3d0e2d5c38836`.
- Collection `vn_labor_corpus_v1_bge_m3` trong `data/qdrant_storage` có 7.584 điểm UUIDv5. Ba câu thử không nằm trong collection. Mỗi điểm có ID đoạn, ID phiên bản, nguồn, chủ đề, khoảng hiệu lực và mã băm. Tra nguyên văn từ [corpus v1](corpus_d10.md) bằng ID đoạn.
- Đã đóng và mở lại Qdrant, so sánh từng vector và toàn bộ dữ liệu đi kèm với đầu vào, rồi thử chạy lại mà không ghi đè. Nếu đã có collection khác nội dung, trình dựng dừng để tránh thay thế dữ liệu.

### Đối chiếu trên Colab ngày 21/12/2026

Lượt Kaggle thứ hai dùng T4, giới hạn 1.800 giây chạy. Khi chuyển sang Colab, phiên bản 2 vẫn xếp hàng. Kết quả đối chiếu dưới đây được tạo trên một Tesla T4 của Colab. Chỉ chuyển dữ liệu đầu vào của bộ mã hóa, không gửi câu hỏi đánh giá. Số dư hiển thị giảm từ 199,76 xuống 199,73 CU cho cả phiên. Đã xác nhận 0 phiên Colab đang hoạt động sau khi dừng. Sổ tài nguyên gộp hai lượt vào một dòng, ghi thời gian từ lúc chạy script đầu đến khi hoàn tất script thứ hai.

| Lượt mã hóa FP16 | Token gồm ba câu thử | Giây mã hóa | Cosine trung bình với bản máy | Số kết quả chung trong 12 lượt lấy top 20 |
| --- | ---: | ---: | ---: | ---: |
| Colab với AutoTokenizer của Transformers 5.24.1 | 864.514 | 35,30 | 0,99913235 | 237/240 |
| Colab với dãy token từ máy | 872.098 | 30,65 | 0,99999948 | 240/240 |

Cả hai tệp đều có 7.584 vector 1.024 chiều, đúng thứ tự ID, đủ giá trị hữu hạn và chuẩn L2 bằng 1 trong sai số kiểm tra. Lượt thứ hai có cosine nhỏ nhất 0,99981017. Thứ tự top 20 khớp ở cả 12 phép thử dùng ba câu kiểm tra và bốn ngày bên dưới. Chưa đánh giá trên Dev hoặc blind. Giữ nguyên Qdrant tại máy. Tệp đối chiếu được lưu riêng tại `outputs/day12/colab/aligned/`.

Để tránh sai lệch khi môi trường đổi bộ tách token, [script](../notebooks/d12_bge.py) kiểm tra mã băm toàn bộ dãy ID token theo đúng thứ tự đoạn trước khi gọi mô hình. Nó dùng `tokenizer.json` đã ghim hoặc đọc `ids.gz` đã kiểm tra trong thư mục đầu vào. Cả hai cách đã cho cùng dãy trên máy. Với Colab, đặt tệp đầu vào trong `/content/d12/input`, tải `bge_v1.json` và `bge_v1.npz` từ `/content/d12/working` rồi ngắt runtime.

## Ba chỉ mục BM25

| Biến thể | Cách tách | Số khóa từ điển | Dung lượng SQLite |
| --- | --- | ---: | ---: |
| `whitespace` | Tách theo khoảng trắng sau chuẩn hóa | 2.064 | 13.856.768 byte |
| `word` | Ghép từ tiếng Việt bằng Underthesea 8.3.0 | 4.457 | 12.218.368 byte |
| `ngrams` | Từ đơn, cặp từ liền nhau và cụm ba ký tự có mốc biên | 36.632 | 78.495.744 byte |

Từng tệp trong `data/processed/bm25` có cấu hình riêng. Tên tệp gắn với mã băm của cấu hình và corpus. Cả ba dùng `embedding_text`, chuẩn hóa NFC và chữ hoa thường, giữ dấu, mở rộng các chữ viết tắt như HĐLĐ và BHTN, bảo toàn số hiệu văn bản thành một token. Không biến cách nói đời thường thành kết luận pháp lý. Dùng cùng bộ phân tích cho cả câu truy vấn và dữ liệu. BM25 dùng k1 = 1,2, b = 0,75, IDF dương theo log1p và thống kê toàn kho. Chỉ chấm điểm những đoạn hợp lệ tại ngày hỏi hoặc ngày sự kiện đã xác định.

## Kiểm tra hiệu lực trước khi lấy 20 kết quả

| Ngày áp dụng | Số đoạn đủ điều kiện theo hiệu lực văn bản |
| --- | ---: |
| 31/12/2025 | 5.534 |
| 01/01/2026 | 5.988 |
| 20/12/2026 | 6.187 |
| 01/01/2027 | 6.186 |

Cả hai hướng truy xuất lọc theo `valid_from <= ngày < valid_to`, chấp nhận ngày kết thúc trống. Đã chạy 60 lượt BM25 (5 cụm từ × 4 ngày × 3 biến thể) và 12 lượt dense (3 cụm từ × 4 ngày). Không có kết quả ngoài khoảng. Điểm của 20 kết quả dense đầu tiên khớp phép tính trực tiếp trên toàn bộ vector đủ điều kiện. Phép thử này kiểm tra hoạt động của chỉ mục. Chưa đo Recall@k, chưa xác định hiệu lực từng điều khoản sửa đổi và chưa xử lý ngoại lệ chuyển tiếp.

## Khối 8 và ràng buộc chia tập

Thêm 15 câu cần hỏi lại, gồm 5 câu thiếu ngày và 10 câu hỏi hiện hành thiếu dữ kiện khác. Thêm 10 câu ngoài phạm vi. Cả 25 dùng `evidence_cardinality=none`, không tính vào mẫu số truy xuất. Gemini và Claude qua Antigravity đã rà 25 tình huống giả lập. Codex kiểm tra lại 7 câu có nhận xét, sửa 6 câu trả lời và ghi riêng một thay đổi về trường dữ kiện cần hỏi. Năm câu vẫn có ý kiến khác nhau ở lượt cuối, đã ghi lý do xử lý trong nhật ký. Ví dụ, khi hỏi về thời gian đi đường cần biết đã áp dụng trong năm hay chưa theo [khoản 6 Điều 113](https://datafiles.chinhphu.vn/cpp/files/vbpq/2019/12/45.signed.pdf#page=42).

Tổng cộng 205 câu thuộc 176 nhóm tình huống. Hai câu mới thừa hưởng ràng buộc cùng nhóm, nâng số câu chỉ dành cho blind lên 21. Nhãn vẫn chưa chia tập và chưa có người duyệt độc lập. Các tệp `data/eval/block_08_clarify_scope.jsonl` và `data/eval/review_d12/` nằm tại máy. Trong 95 câu tiếp theo, mức thiếu cộng gộp gồm 4 câu từ chối, 6 chuyển chuyên gia, 4 đa chủ đề, 2 lịch sử, 6 chuyển tiếp và 4 sắp có hiệu lực. Một câu có thể bù nhiều trục.

## Chạy lại

Dùng PowerShell tại thư mục gốc. Môi trường chính cài theo `requirements-lock.txt`. Chỉ cần cài các thư viện tách từ một lần. Lệnh sau dùng kho vector đã tạo tại máy.

```powershell
.\.venv\Scripts\python.exe -m pip install --target outputs/day12/segment --only-binary=:all: --no-deps -r requirements-d12.txt
$previous = $env:PYTHONPATH
try {
    $env:PYTHONPATH = "outputs/day12/segment"
    .\.venv\Scripts\python.exe -m pip check
    .\.venv\Scripts\python.exe -m src.rag.bm25
    .\.venv\Scripts\python.exe -m src.rag.dense --source local
    .\.venv\Scripts\python.exe -m src.utils.check_indexes --source local
    .\.venv\Scripts\python.exe -m src.utils.check_routing
} finally {
    $env:PYTHONPATH = $previous
}
```

Để tạo lại vector ở máy có CUDA, chạy `python -m src.rag.dense --export` từ môi trường chính trước. Dùng môi trường CUDA riêng ở `outputs/day12/cuda` với phiên bản PyTorch và Transformers nêu trên cùng NumPy 1.26.4. Thư mục `outputs/day12/bge` chứa `config.json`, `tokenizer.json`, `tokenizer_config.json`, `special_tokens_map.json` và `pytorch_model.bin` theo bản đã ghim. Đặt `$env:D12_LOCAL="1"` cho tiến trình chạy [d12_bge.py](../notebooks/d12_bge.py). Trên Kaggle, dùng script với dataset riêng tư chỉ chứa `bge_inputs_v1.jsonl.gz`, không đặt biến này. Nếu chọn đầu ra Kaggle cho một kho mới, đặt hai tệp `bge_v1.json` và `bge_v1.npz` trong `outputs/day12/result` rồi dùng `--source result`. Không trộn hai lần mã hóa trong cùng một collection.
